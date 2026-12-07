"""Bộ sinh phòng tổng hợp có đáp án: kiểm thử bước 3-7 mà không cần GPU hay video thật.

Sinh đám mây điểm của một phòng chữ nhật (sàn, trần, 4 tường) và vài hộp đồ vật, thêm nhiễu
Gauss, kèm `Scene` đáp án. `scramble` làm mất tỉ lệ và hướng để giả lập đầu ra của SfM.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from office3d.core import (
    FurnitureItem,
    OrientedBox,
    PointCloud,
    Room,
    Scene,
    Similarity,
    rotation_z,
    walls_from_polygon,
)


@dataclass(frozen=True)
class FurnitureSpec:
    category: str
    center_xy: tuple[float, float]
    size: tuple[float, float, float]
    yaw_deg: float = 0.0


DEFAULT_FURNITURE = (
    FurnitureSpec("desk", (1.2, 0.6), (1.4, 0.7, 0.75)),
    FurnitureSpec("chair", (1.2, 1.25), (0.55, 0.55, 0.9), 180),
    FurnitureSpec("desk", (3.8, 0.6), (1.4, 0.7, 0.75)),
    FurnitureSpec("chair", (3.8, 1.25), (0.55, 0.55, 0.9), 165),
    FurnitureSpec("cabinet", (4.85, 3.2), (0.5, 1.0, 1.8)),
    FurnitureSpec("sofa", (1.5, 3.3), (2.0, 0.85, 0.8)),
)


@dataclass(frozen=True)
class SyntheticRoomSpec:
    width: float = 5.2
    depth: float = 3.8
    height: float = 2.7
    furniture: tuple[FurnitureSpec, ...] = field(default=DEFAULT_FURNITURE)
    spacing: float = 0.03
    noise_std: float = 0.005
    seed: int = 0


def _sample_rect(origin: np.ndarray, u: np.ndarray, v: np.ndarray, spacing: float) -> np.ndarray:
    nu = max(2, math.ceil(np.linalg.norm(u) / spacing) + 1)
    nv = max(2, math.ceil(np.linalg.norm(v) / spacing) + 1)
    a, b = np.meshgrid(np.linspace(0, 1, nu), np.linspace(0, 1, nv), indexing="ij")
    return origin + a.reshape(-1, 1) * u + b.reshape(-1, 1) * v


def _sample_box(box: OrientedBox, spacing: float) -> np.ndarray:
    """Lấy mẫu 5 mặt (trừ đáy) của hộp trong hệ cục bộ đã co giãn, rồi xoay và đặt vào phòng."""
    sx, sy, sz = box.size
    h = box.size / 2
    faces = [
        (np.array([-h[0], -h[1], h[2]]), np.array([sx, 0, 0]), np.array([0, sy, 0])),  # nóc
        (np.array([-h[0], -h[1], -h[2]]), np.array([sx, 0, 0]), np.array([0, 0, sz])),
        (np.array([-h[0], h[1], -h[2]]), np.array([sx, 0, 0]), np.array([0, 0, sz])),
        (np.array([-h[0], -h[1], -h[2]]), np.array([0, sy, 0]), np.array([0, 0, sz])),
        (np.array([h[0], -h[1], -h[2]]), np.array([0, sy, 0]), np.array([0, 0, sz])),
    ]
    local = np.vstack([_sample_rect(o, u, v, spacing) for o, u, v in faces])
    return local @ rotation_z(box.yaw).T + box.center


def _furniture_item(index: int, spec: FurnitureSpec) -> FurnitureItem:
    center = np.array([*spec.center_xy, spec.size[2] / 2])
    box = OrientedBox(center, np.array(spec.size), math.radians(spec.yaw_deg))
    return FurnitureItem(f"o{index}", spec.category, box)


def make_synthetic_room(spec: SyntheticRoomSpec = SyntheticRoomSpec()) -> tuple[PointCloud, Scene]:
    """Trả về (đám mây điểm trong hệ phòng, cảnh đáp án)."""
    rng = np.random.default_rng(spec.seed)
    w, d, h, s = spec.width, spec.depth, spec.height, spec.spacing
    ex, ey, ez = np.eye(3) * np.array([w, d, h])
    o = np.zeros(3)
    shell = [
        (_sample_rect(o, ex, ey, s), (0.80, 0.78, 0.74)),  # sàn
        (_sample_rect(o + ez, ex, ey, s), (0.95, 0.95, 0.95)),  # trần
        (_sample_rect(o, ex, ez, s), (0.92, 0.92, 0.90)),
        (_sample_rect(o + ey, ex, ez, s), (0.92, 0.92, 0.90)),
        (_sample_rect(o, ey, ez, s), (0.90, 0.90, 0.88)),
        (_sample_rect(o + ex, ey, ez, s), (0.90, 0.90, 0.88)),
    ]
    items = []
    parts, colors = [], []
    for pts, color in shell:
        parts.append(pts)
        colors.append(np.tile(color, (len(pts), 1)))
    for i, f in enumerate(spec.furniture):
        item = _furniture_item(i, f)
        items.append(item)
        pts = _sample_box(item.box, s)
        parts.append(pts)
        colors.append(np.tile(rng.uniform(0.2, 0.7, 3), (len(pts), 1)))
    points = np.vstack(parts)
    points += rng.normal(0.0, spec.noise_std, points.shape)
    cloud = PointCloud(points, np.vstack(colors))
    scene = Scene(
        Room.rectangle(w, d, h),
        items,
        {"source": "synthetic", "seed": spec.seed, "noise_std": spec.noise_std},
    )
    return cloud, scene


def random_similarity(rng: np.random.Generator) -> Similarity:
    """Phép đồng dạng ngẫu nhiên: tỉ lệ 0.2-5, xoay bất kỳ, tịnh tiến vài đơn vị."""
    q = rng.normal(size=4)
    q /= np.linalg.norm(q)
    a, b, c, dq = q
    rotation = np.array(
        [
            [a * a + b * b - c * c - dq * dq, 2 * (b * c - a * dq), 2 * (b * dq + a * c)],
            [2 * (b * c + a * dq), a * a - b * b + c * c - dq * dq, 2 * (c * dq - a * b)],
            [2 * (b * dq - a * c), 2 * (c * dq + a * b), a * a - b * b - c * c + dq * dq],
        ]
    )
    scale = float(np.exp(rng.uniform(np.log(0.2), np.log(5.0))))
    return Similarity(scale, rotation, rng.uniform(-3, 3, 3))


def scramble(cloud: PointCloud, seed: int = 0) -> tuple[PointCloud, Similarity]:
    """Giả lập đầu ra SfM: trả về đám mây đã bị biến đổi và phép biến đổi đã dùng."""
    transform = random_similarity(np.random.default_rng(seed))
    return cloud.transformed(transform), transform


def make_l_shaped_room(
    seed: int = 0, spacing: float = 0.03, noise_std: float = 0.005
) -> tuple[PointCloud, Scene]:
    """Phòng chữ L có đáp án, đồ đạc ở hai nhánh và nhiễu có seed."""
    from shapely import contains_xy
    from shapely.geometry import Polygon

    rng = np.random.default_rng(seed)
    polygon = [(0, 0), (5.2, 0), (5.2, 2.0), (2.4, 2.0), (2.4, 3.8), (0, 3.8)]
    height = 2.7
    x, y = np.meshgrid(
        np.arange(0, 5.2 + spacing / 2, spacing), np.arange(0, 3.8 + spacing / 2, spacing)
    )
    xy = np.column_stack([x.ravel(), y.ravel()])
    xy = xy[contains_xy(Polygon(polygon).buffer(1e-8), xy)]
    parts = [np.column_stack([xy, np.full(len(xy), z)]) for z in (0, height)]
    for start, end in zip(polygon, polygon[1:] + polygon[:1], strict=True):
        origin = np.array([*start, 0.0])
        direction = np.array([end[0] - start[0], end[1] - start[1], 0.0])
        parts.append(_sample_rect(origin, direction, np.array([0, 0, height]), spacing))
    furniture = (
        DEFAULT_FURNITURE[0],
        DEFAULT_FURNITURE[1],
        FurnitureSpec("cabinet", (1.0, 3.1), (0.6, 0.8, 1.8)),
    )
    items = [_furniture_item(index, spec) for index, spec in enumerate(furniture)]
    parts.extend(_sample_box(item.box, spacing) for item in items)
    points = np.vstack(parts)
    points += rng.normal(0, noise_std, points.shape)
    return PointCloud(points), Scene(
        Room(height, polygon, walls_from_polygon(polygon)),
        items,
        {"source": "synthetic_l", "seed": seed},
    )
