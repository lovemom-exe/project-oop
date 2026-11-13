"""Bộ sinh phòng tổng hợp có đáp án: kiểm thử bước 3-7 mà không cần GPU hay video thật.

Sinh đám mây điểm của một phòng (chữ nhật, hoặc đa giác vuông góc bất kỳ như chữ L) gồm sàn,
trần, tường và vài hộp đồ vật, thêm nhiễu Gauss, kèm `Scene` đáp án. `scramble` làm mất tỉ lệ và
hướng để giả lập đầu ra của SfM; `scramble(..., keep_scale=True)` chỉ xoay và dời, giữ đơn vị mét.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
import shapely
import shapely.geometry

from office3d.core import (
    FurnitureItem,
    OrientedBox,
    PointCloud,
    Room,
    Scene,
    Similarity,
    walls_from_polygon,
)
from office3d.core.geometry import rotation_z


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


# Phòng chữ L 6 x 4.5 m, khuyết góc trên-phải 2.5 x 2 m. Đỉnh ngược chiều kim đồng hồ.
L_SHAPED_FOOTPRINT = ((0.0, 0.0), (6.0, 0.0), (6.0, 2.5), (3.5, 2.5), (3.5, 4.5), (0.0, 4.5))

L_SHAPED_FURNITURE = (
    FurnitureSpec("desk", (1.2, 0.6), (1.4, 0.7, 0.75)),
    FurnitureSpec("chair", (1.2, 1.25), (0.55, 0.55, 0.9), 180),
    FurnitureSpec("desk", (4.6, 0.6), (1.4, 0.7, 0.75)),
    FurnitureSpec("cabinet", (5.6, 1.8), (0.5, 1.0, 1.8)),
    FurnitureSpec("sofa", (1.5, 4.0), (2.0, 0.85, 0.8)),
    FurnitureSpec("table", (2.5, 2.6), (1.2, 0.8, 0.74), 30),
)


@dataclass(frozen=True)
class SyntheticRoomSpec:
    """`footprint` (đa giác sàn ngược chiều kim đồng hồ) thay cho `width` x `depth` nếu có."""

    width: float = 5.2
    depth: float = 3.8
    height: float = 2.7
    furniture: tuple[FurnitureSpec, ...] = field(default=DEFAULT_FURNITURE)
    spacing: float = 0.03
    noise_std: float = 0.005
    seed: int = 0
    footprint: tuple[tuple[float, float], ...] | None = None

    def polygon(self) -> list[tuple[float, float]]:
        if self.footprint is not None:
            return [tuple(map(float, p)) for p in self.footprint]
        w, d = self.width, self.depth
        return [(0.0, 0.0), (w, 0.0), (w, d), (0.0, d)]


def l_shaped_spec(seed: int = 0, **overrides) -> SyntheticRoomSpec:
    """Phòng chữ L chuẩn dùng cho kiểm thử bố cục không chữ nhật."""
    return SyntheticRoomSpec(
        footprint=L_SHAPED_FOOTPRINT, furniture=L_SHAPED_FURNITURE, seed=seed, **overrides
    )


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


def _sample_polygon(polygon: list[tuple[float, float]], z: float, spacing: float) -> np.ndarray:
    """Lưới điểm đều trên mặt phẳng z, chỉ giữ điểm nằm trong (hoặc trên biên) đa giác."""
    poly = shapely.geometry.Polygon(polygon)
    x0, y0, x1, y1 = poly.bounds
    ex, ey = np.array([x1 - x0, 0.0, 0.0]), np.array([0.0, y1 - y0, 0.0])
    grid = _sample_rect(np.array([x0, y0, z]), ex, ey, spacing)
    inside = shapely.intersects_xy(poly, grid[:, 0], grid[:, 1])
    return grid[inside]


def make_synthetic_room(spec: SyntheticRoomSpec = SyntheticRoomSpec()) -> tuple[PointCloud, Scene]:
    """Trả về (đám mây điểm trong hệ phòng, cảnh đáp án)."""
    rng = np.random.default_rng(spec.seed)
    h, s = spec.height, spec.spacing
    polygon = spec.polygon()
    ez = np.array([0.0, 0.0, h])
    shell = [
        (_sample_polygon(polygon, 0.0, s), (0.80, 0.78, 0.74)),  # sàn
        (_sample_polygon(polygon, h, s), (0.95, 0.95, 0.95)),  # trần
    ]
    for i, start in enumerate(polygon):
        end = polygon[(i + 1) % len(polygon)]
        origin = np.array([start[0], start[1], 0.0])
        along = np.array([end[0] - start[0], end[1] - start[1], 0.0])
        shell.append((_sample_rect(origin, along, ez, s), (0.91, 0.91, 0.89)))
    items = []
    parts, colors = [], []
    for pts, color in shell:
        parts.append(pts)
        colors.append(np.tile(color, (len(pts), 1)))
    for i, f in enumerate(spec.furniture):
        center = np.array([*f.center_xy, f.size[2] / 2])
        box = OrientedBox(center, np.array(f.size), math.radians(f.yaw_deg))
        items.append(FurnitureItem(f"o{i}", f.category, box))
        pts = _sample_box(box, s)
        parts.append(pts)
        colors.append(np.tile(rng.uniform(0.2, 0.7, 3), (len(pts), 1)))
    points = np.vstack(parts)
    points += rng.normal(0.0, spec.noise_std, points.shape)
    cloud = PointCloud(points, np.vstack(colors))
    if spec.footprint is None:
        room = Room.rectangle(spec.width, spec.depth, h)
    else:
        room = Room(h, polygon, walls_from_polygon(polygon))
    scene = Scene(
        room,
        items,
        {"source": "synthetic", "seed": spec.seed, "noise_std": spec.noise_std},
    )
    return cloud, scene


def random_rotation(rng: np.random.Generator) -> np.ndarray:
    """Ma trận xoay đều ngẫu nhiên, sinh từ quaternion đơn vị."""
    q = rng.normal(size=4)
    q /= np.linalg.norm(q)
    a, b, c, dq = q
    return np.array(
        [
            [a * a + b * b - c * c - dq * dq, 2 * (b * c - a * dq), 2 * (b * dq + a * c)],
            [2 * (b * c + a * dq), a * a - b * b + c * c - dq * dq, 2 * (c * dq - a * b)],
            [2 * (b * dq - a * c), 2 * (c * dq + a * b), a * a - b * b - c * c + dq * dq],
        ]
    )


def random_similarity(rng: np.random.Generator, keep_scale: bool = False) -> Similarity:
    """Phép đồng dạng ngẫu nhiên: tỉ lệ 0.2-5 (1 nếu `keep_scale`), xoay bất kỳ, dời vài mét."""
    rotation = random_rotation(rng)
    scale = float(np.exp(rng.uniform(np.log(0.2), np.log(5.0))))
    return Similarity(1.0 if keep_scale else scale, rotation, rng.uniform(-3, 3, 3))


def scramble(
    cloud: PointCloud, seed: int = 0, keep_scale: bool = False
) -> tuple[PointCloud, Similarity]:
    """Giả lập đầu ra tái tạo: trả về đám mây đã bị biến đổi và phép biến đổi đã dùng.

    `keep_scale=True` giả lập đám mây đã đúng mét nhưng hướng tuỳ ý (đầu vào của bước căn trục).
    """
    transform = random_similarity(np.random.default_rng(seed), keep_scale)
    return cloud.transformed(transform), transform
