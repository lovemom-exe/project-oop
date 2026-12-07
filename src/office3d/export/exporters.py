"""Bước 7: xuất `Scene` ra `layout.json` và `scene.glb` (glTF 2.0 dạng nhị phân)."""

from __future__ import annotations

import json
import zlib
from abc import ABC, abstractmethod
from pathlib import Path

import numpy as np
import shapely.geometry
import trimesh

from office3d.core import FurnitureItem, Opening, Scene, Wall, rotation_z

# glTF quy định trục Y hướng lên; dự án dùng Z hướng lên. Đổi trục chỉ ở đúng chỗ này:
# (x, y, z) -> (x, z, -y).
Z_UP_TO_Y_UP = np.array(
    [[1.0, 0.0, 0.0, 0.0], [0.0, 0.0, 1.0, 0.0], [0.0, -1.0, 0.0, 0.0], [0.0, 0.0, 0.0, 1.0]]
)

FLOOR_COLOR = (205, 200, 190, 255)
WALL_COLOR = (235, 235, 230, 255)
DOOR_COLOR = (150, 110, 70, 255)
WINDOW_COLOR = (140, 190, 230, 255)
PALETTE = [
    (78, 121, 167),
    (242, 142, 43),
    (225, 87, 89),
    (118, 183, 178),
    (89, 161, 79),
    (237, 201, 72),
    (176, 122, 161),
    (255, 157, 167),
    (156, 117, 95),
    (186, 176, 172),
]


def category_color(category: str) -> tuple[int, int, int, int]:
    """Màu cố định cho mỗi loại đồ vật (cùng loại luôn cùng màu giữa các lần chạy)."""
    return (*PALETTE[zlib.crc32(category.encode()) % len(PALETTE)], 255)


def _placement(center: np.ndarray, yaw: float) -> np.ndarray:
    m = np.eye(4)
    m[:3, :3] = rotation_z(yaw)
    m[:3, 3] = center
    return m


def wall_direction(wall: Wall) -> np.ndarray:
    """Vector đơn vị (x, y) từ đầu đến cuối tường; bên trái là phía trong phòng."""
    return (np.asarray(wall.end) - np.asarray(wall.start)) / wall.length


class SceneExporter(ABC):
    """Template Method: `export` kiểm tra cảnh rồi ghi file, lớp con chỉ cài `render`."""

    filename: str

    @abstractmethod
    def render(self, scene: Scene) -> bytes:
        """Nội dung file của một cảnh đã hợp lệ."""

    def export(self, scene: Scene, path: str | Path) -> Path:
        scene.validate()
        content = self.render(scene)
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return path


class JsonExporter(SceneExporter):
    filename = "layout.json"

    def render(self, scene: Scene) -> bytes:
        text = json.dumps(scene.to_dict(), indent=2, ensure_ascii=False) + "\n"
        return text.encode("utf-8")


def load_scene(path: str | Path) -> Scene:
    return Scene.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


class GltfExporter(SceneExporter):
    """Mỗi phần (sàn, từng tường, từng cửa, từng đồ vật) là một node glTF có tên riêng."""

    filename = "scene.glb"

    def __init__(self, asset_root: str | Path | None = None, floor_thickness: float = 0.02) -> None:
        self.asset_root = Path(asset_root) if asset_root else None
        self.floor_thickness = floor_thickness

    def build(self, scene: Scene) -> trimesh.Scene:
        out = trimesh.Scene()
        room = scene.room
        floor = trimesh.creation.extrude_polygon(
            shapely.geometry.Polygon(room.floor_polygon), height=self.floor_thickness
        )
        floor.apply_translation([0.0, 0.0, -self.floor_thickness])
        self._add(out, floor, "floor", FLOOR_COLOR)
        walls = {w.id: w for w in room.walls}
        for wall in room.walls:
            self._add(out, self._wall_mesh(wall, room.height), f"wall_{wall.id}", WALL_COLOR)
        for opening in room.openings:
            color = DOOR_COLOR if opening.type == "door" else WINDOW_COLOR
            mesh = self._opening_mesh(opening, walls[opening.wall])
            self._add(out, mesh, f"{opening.type}_{opening.id}", color)
        for item in scene.objects:
            asset = self._asset_mesh(item)
            if asset is not None:
                self._add(out, asset, f"{item.id}_{item.category}", None)
            else:
                box = trimesh.creation.box(
                    extents=item.box.size, transform=_placement(item.box.center, item.box.yaw)
                )
                self._add(out, box, f"{item.id}_{item.category}", category_color(item.category))
        return out

    def render(self, scene: Scene) -> bytes:
        return self.build(scene).export(file_type="glb")

    @staticmethod
    def _add(out: trimesh.Scene, mesh: trimesh.Trimesh, name: str, color) -> None:
        if color is not None:
            mesh.visual.face_colors = color
        mesh.apply_transform(Z_UP_TO_Y_UP)
        out.add_geometry(mesh, node_name=name, geom_name=name)

    @staticmethod
    def _wall_mesh(wall: Wall, height: float) -> trimesh.Trimesh:
        start, end = np.asarray(wall.start), np.asarray(wall.end)
        direction = wall_direction(wall)
        outward = np.array([direction[1], -direction[0]])  # đa giác ngược chiều kim đồng hồ
        mid = (start + end) / 2 + outward * wall.thickness / 2
        yaw = float(np.arctan2(direction[1], direction[0]))
        # Kéo dài mỗi đầu một độ dày tường để các góc phòng kín.
        extents = [wall.length + 2 * wall.thickness, wall.thickness, height]
        return trimesh.creation.box(extents=extents, transform=_placement([*mid, height / 2], yaw))

    @staticmethod
    def _opening_mesh(opening: Opening, wall: Wall) -> trimesh.Trimesh:
        direction = wall_direction(wall)
        inward = np.array([-direction[1], direction[0]])
        xy = (
            np.asarray(wall.start)
            + direction * (opening.offset + opening.width / 2)
            + inward * 0.01
        )
        center = [*xy, opening.sill + opening.height / 2]
        yaw = float(np.arctan2(direction[1], direction[0]))
        extents = [opening.width, 0.02, opening.height]
        return trimesh.creation.box(extents=extents, transform=_placement(center, yaw))

    def _asset_mesh(self, item: FurnitureItem) -> trimesh.Trimesh | None:
        """Co giãn asset (glTF, Y lên) cho vừa đúng hộp của đồ vật."""
        if not item.asset or self.asset_root is None:
            return None
        path = self.asset_root / item.asset
        if not path.exists():
            return None
        mesh = trimesh.load(path, force="mesh")
        mesh.apply_transform(np.linalg.inv(Z_UP_TO_Y_UP))
        lo, hi = mesh.bounds
        mesh.apply_translation(-(lo + hi) / 2)
        mesh.vertices *= item.box.size / np.maximum(hi - lo, 1e-9)
        mesh.apply_transform(_placement(item.box.center, item.box.yaw))
        return mesh
