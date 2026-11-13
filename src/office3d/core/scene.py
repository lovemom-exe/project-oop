"""Mô hình cảnh: phòng, tường, cửa, đồ vật. Đây là nội dung của `layout.json`.

Lược đồ có số phiên bản `SCHEMA_VERSION`. Mọi thay đổi lược đồ phải tăng số này và được
cả hai thành viên đồng ý, vì trình chỉnh sửa JavaScript đọc cùng file.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Literal

import numpy as np

from office3d.core.geometry import OrientedBox

SCHEMA_VERSION = "0.1"

OpeningType = Literal["door", "window"]


class LayoutError(ValueError):
    """Bố cục không hợp lệ (id trùng, tường không tồn tại, kích thước âm...)."""


@dataclass
class Wall:
    """Đoạn tường trên mặt sàn, từ `start` đến `end` (mét). Phía trong phòng nằm bên trái."""

    id: str
    start: tuple[float, float]
    end: tuple[float, float]
    thickness: float = 0.10

    @property
    def length(self) -> float:
        return math.dist(self.start, self.end)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "start": [round(v, 4) for v in self.start],
            "end": [round(v, 4) for v in self.end],
            "thickness": self.thickness,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Wall:
        return cls(d["id"], tuple(d["start"]), tuple(d["end"]), d.get("thickness", 0.10))


@dataclass
class Opening:
    """Cửa ra vào hoặc cửa sổ trên một bức tường; `offset` tính từ điểm đầu của tường."""

    id: str
    type: OpeningType
    wall: str
    offset: float
    width: float
    height: float
    sill: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return dict(self.__dict__)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Opening:
        return cls(**d)


@dataclass
class Room:
    height: float
    floor_polygon: list[tuple[float, float]]
    walls: list[Wall] = field(default_factory=list)
    openings: list[Opening] = field(default_factory=list)

    @classmethod
    def rectangle(
        cls,
        width: float,
        depth: float,
        height: float,
        origin: tuple[float, float] = (0.0, 0.0),
        wall_thickness: float = 0.10,
    ) -> Room:
        """Phòng chữ nhật: rộng theo x, sâu theo y, đa giác ngược chiều kim đồng hồ."""
        x0, y0 = origin
        poly = [(x0, y0), (x0 + width, y0), (x0 + width, y0 + depth), (x0, y0 + depth)]
        return cls(height, poly, walls_from_polygon(poly, wall_thickness))

    @property
    def area(self) -> float:
        """Diện tích sàn theo công thức shoelace."""
        p = np.asarray(self.floor_polygon)
        x, y = p[:, 0], p[:, 1]
        return float(abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))) / 2)

    def dimensions(self) -> tuple[float, float, float]:
        """Kích thước hộp bao của phòng: (theo x, theo y, cao)."""
        p = np.asarray(self.floor_polygon)
        ext = p.max(axis=0) - p.min(axis=0)
        return float(ext[0]), float(ext[1]), float(self.height)

    def to_dict(self) -> dict[str, Any]:
        return {
            "height": round(self.height, 4),
            "floor_polygon": [[round(x, 4), round(y, 4)] for x, y in self.floor_polygon],
            "walls": [w.to_dict() for w in self.walls],
            "openings": [o.to_dict() for o in self.openings],
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Room:
        return cls(
            d["height"],
            [tuple(p) for p in d["floor_polygon"]],
            [Wall.from_dict(w) for w in d.get("walls", [])],
            [Opening.from_dict(o) for o in d.get("openings", [])],
        )


def walls_from_polygon(polygon: list[tuple[float, float]], thickness: float = 0.10) -> list[Wall]:
    """Mỗi cạnh của đa giác sàn thành một bức tường w0, w1, ..."""
    n = len(polygon)
    return [Wall(f"w{i}", polygon[i], polygon[(i + 1) % n], thickness) for i in range(n)]


@dataclass
class FurnitureItem:
    id: str
    category: str
    box: OrientedBox
    asset: str | None = None
    confidence: float = 1.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "category": self.category,
            "center": [round(float(v), 4) for v in self.box.center],
            "size": [round(float(v), 4) for v in self.box.size],
            "yaw_deg": round(math.degrees(self.box.yaw), 2),
            "asset": self.asset,
            "confidence": round(self.confidence, 3),
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> FurnitureItem:
        box = OrientedBox(np.array(d["center"]), np.array(d["size"]), math.radians(d["yaw_deg"]))
        return cls(d["id"], d["category"], box, d.get("asset"), d.get("confidence", 1.0))


@dataclass
class Scene:
    room: Room
    objects: list[FurnitureItem] = field(default_factory=list)
    provenance: dict[str, Any] = field(default_factory=dict)

    def validate(self) -> None:
        """Kiểm tra tính nhất quán; báo `LayoutError` với thông điệp cụ thể."""
        room = self.room
        if room.height <= 0:
            raise LayoutError(f"chiều cao phòng phải dương: {room.height}")
        if len(room.floor_polygon) < 3:
            raise LayoutError("đa giác sàn cần ít nhất 3 đỉnh")
        wall_ids = [w.id for w in room.walls]
        _check_unique(wall_ids, "tường")
        _check_unique([o.id for o in room.openings], "cửa")
        _check_unique([o.id for o in self.objects], "đồ vật")
        walls = {w.id: w for w in room.walls}
        for o in room.openings:
            if o.wall not in walls:
                raise LayoutError(f"cửa {o.id} gắn vào tường không tồn tại: {o.wall}")
            if o.offset < 0 or o.offset + o.width > walls[o.wall].length + 1e-6:
                raise LayoutError(f"cửa {o.id} vượt ra ngoài tường {o.wall}")
        for item in self.objects:
            if not 0.0 <= item.confidence <= 1.0:
                raise LayoutError(f"độ tin cậy của {item.id} phải trong [0, 1]")

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": SCHEMA_VERSION,
            "units": "meter",
            "up_axis": "z",
            "room": self.room.to_dict(),
            "objects": [o.to_dict() for o in self.objects],
            "provenance": self.provenance,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Scene:
        version = d.get("version")
        if version != SCHEMA_VERSION:
            raise LayoutError(f"lược đồ phiên bản {version}, chương trình hỗ trợ {SCHEMA_VERSION}")
        if d.get("units", "meter") != "meter" or d.get("up_axis", "z") != "z":
            raise LayoutError("chỉ hỗ trợ đơn vị mét và trục z hướng lên")
        scene = cls(
            Room.from_dict(d["room"]),
            [FurnitureItem.from_dict(o) for o in d.get("objects", [])],
            d.get("provenance", {}),
        )
        scene.validate()
        return scene


def _check_unique(ids: list[str], what: str) -> None:
    seen: set[str] = set()
    for i in ids:
        if i in seen:
            raise LayoutError(f"id {what} bị trùng: {i}")
        seen.add(i)
