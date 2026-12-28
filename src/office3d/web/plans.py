"""Nhận kết quả Kaggle và chuẩn bị mặt bằng để xuất lại từ dữ liệu hình học."""

from __future__ import annotations

import json
import math
import zipfile
from pathlib import Path

import numpy as np
import trimesh
from shapely.geometry import Polygon

from office3d.core import PointCloud, Scene, walls_from_polygon
from office3d.export import GltfExporter
from office3d.export.floorplan import ScanSectionExporter
from office3d.layout import PlaneFitLayoutEstimator
from office3d.pipeline import Pipeline, SceneDir
from office3d.scale import ManhattanAligner

MAX_LAYOUT_BYTES = 8 * 1024 * 1024
UP_DIRECTIONS = {"z": [0, 0, 1], "y": [0, 1, 0], "auto": None}


class ScanExporter(GltfExporter):
    """Giữ điểm quét trong cùng hệ mét với khung phòng, không suy diễn đồ vật."""

    filename = "scan.glb"

    def __init__(self, cloud: PointCloud) -> None:
        super().__init__()
        self.cloud = cloud.subsample(750_000)

    def build(self, scene: Scene) -> trimesh.Scene:
        colors = self.cloud.colors
        if colors is not None:
            # glTF đọc màu đỉnh tuyến tính. PLY từ máy quét dùng sRGB.
            rgb = np.clip(colors, 0, 1)
            linear = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
            colors = np.rint(linear * 255).astype(np.uint8)
        points = trimesh.points.PointCloud(self.cloud.points.copy(), colors=colors)
        result = trimesh.Scene()
        self._add(result, points, "scan", None)
        return result


def notebook_layout(path: Path) -> bytes | None:
    """Chỉ đọc layout ở gốc ZIP. Không giải nén đường dẫn hay dùng SVG từ bên ngoài."""
    try:
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
            if "layout.json" not in names:
                return None
            if names.count("layout.json") != 1:
                raise ValueError("ZIP có nhiều layout.json")
            if archive.getinfo("layout.json").file_size > MAX_LAYOUT_BYTES:
                raise ValueError("layout.json trong ZIP vượt 8 MB")
            return archive.read("layout.json")
    except zipfile.BadZipFile as exc:
        raise ValueError("ZIP không đọc được, hãy tải lại gói Kaggle") from exc


def prepare_scene(content: bytes) -> Scene:
    if len(content) > MAX_LAYOUT_BYTES:
        raise ValueError("layout.json vượt 8 MB")
    try:
        data = json.loads(content)
        json.dumps(data, allow_nan=False)
    except ValueError as exc:
        raise ValueError("lỗi cú pháp JSON hoặc có số không hữu hạn") from exc
    scene = Scene.from_dict(data)
    room = scene.room
    polygon = Polygon(room.floor_polygon)
    if not polygon.is_valid or not polygon.exterior.is_ccw or polygon.area <= 0:
        raise ValueError("đường bao sàn phải đơn, ngược chiều kim đồng hồ và có diện tích")
    if not room.walls:
        room.walls = walls_from_polygon(room.floor_polygon)
    if len(room.walls) != len(room.floor_polygon):
        raise ValueError("số tường không khớp với đường bao")
    for index, wall in enumerate(room.walls):
        start = room.floor_polygon[index]
        end = room.floor_polygon[(index + 1) % len(room.walls)]
        if math.dist(start, wall.start) > 0.001 or math.dist(end, wall.end) > 0.001:
            raise ValueError(f"tường {wall.id} lệch khỏi đường bao sàn")
        if wall.length <= 0 or not math.isfinite(wall.thickness) or wall.thickness <= 0:
            raise ValueError("cạnh tường và độ dày phải dương")
    if not isinstance(scene.provenance, dict):
        raise ValueError("provenance phải là một object")
    return scene


def export_cloud(source: Path, up: str) -> Scene:
    """Căn trục từ PLY gốc rồi dựng cảnh và xuất đầy đủ các định dạng."""
    if up not in UP_DIRECTIONS:
        raise ValueError("chọn trục z, y hoặc auto")
    sd = SceneDir(source.parent)
    pipeline = Pipeline(
        PlaneFitLayoutEstimator(), aligner=ManhattanAligner(up_hint=UP_DIRECTIONS[up])
    )
    cloud, _ = pipeline.import_cloud(sd, source)
    scan = ScanExporter(cloud)
    scene = pipeline.build_scene(
        cloud,
        provenance={
            "scale_source": "provided",
            "metric_scale_verified": False,
            "aligner": "manhattan",
            "up_hint": up,
            "scan_points": len(scan.cloud),
            "source_points": len(cloud),
            "scan_rgb": cloud.colors is not None,
        },
    )
    height = round(min(1.45, scene.room.height * 0.75), 2)
    scene.provenance["cut_height_m"] = height
    pipeline.export(scene, sd)
    section = ScanSectionExporter(scan.cloud, height)
    section.export(scene, sd.root / section.filename)
    scan.export(scene, sd.root / scan.filename)
    return scene
