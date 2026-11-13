"""Bố cục phòng bằng khớp mặt phẳng, cho phòng có tường vuông góc (chữ nhật, chữ L, chữ U...).

Đầu vào đã căn trục (`ManhattanAligner`): sàn ở z ≈ 0, tường song song trục x hoặc y.

Thuật toán:
1. Sàn và trần: hai đỉnh thấp nhất và cao nhất của histogram độ cao (mặt ngang lớn nhất phòng).
   Không thấy trần (đỉnh cao nhất thấp hơn sàn + 2 m) thì lấy phân vị 99,5 % độ cao.
2. Dải tường: chỉ giữ điểm có độ cao trong [trần − 0,7 m, trần − 0,12 m]. Dải sát trần tránh gần
   hết đồ đạc (thường thấp hơn 2 m) và vẫn liền mạch phía trên cửa ra vào.
3. RANSAC tuần tự tìm các mặt phẳng đứng có pháp tuyến gần trục x hoặc y; mỗi mặt đủ điểm và
   đủ dài là một đường tường x = c hoặc y = c. Các đường gần nhau (< 5 cm) được gộp.
4. Các đường tường chia mặt sàn thành lưới ô chữ nhật. Ô nằm trong phòng nếu phần lớn diện tích
   của nó có điểm sàn hoặc điểm trần phủ lên (ô ngoài phòng không có điểm nào).
5. Hợp các ô trong phòng thành một đa giác (shapely), bỏ đỉnh thẳng hàng, xếp ngược chiều kim
   đồng hồ, bắt đầu từ đỉnh gần gốc nhất. Mỗi cạnh là một bức tường.

Giới hạn: tường xiên (không song song trục) bị bỏ qua; cột hoặc lỗ bên trong phòng bị bỏ qua.
"""

from __future__ import annotations

import numpy as np
import shapely
import shapely.geometry
import shapely.ops

from office3d.core import LayoutError, PlaneRansac, PointCloud, Room, walls_from_polygon
from office3d.core.ransac import histogram_peaks
from office3d.layout.base import LayoutEstimator

_AXES = (np.array([1.0, 0.0, 0.0]), np.array([0.0, 1.0, 0.0]))


class PlaneFitLayoutEstimator(LayoutEstimator):
    name = "plane_fit"

    def __init__(
        self,
        cell_size_m: float = 0.02,
        ransac_distance_m: float = 0.02,
        band_below_ceiling_m: tuple[float, float] = (0.12, 0.7),
        min_wall_length_m: float = 0.4,
        merge_distance_m: float = 0.05,
        coverage_cell_m: float = 0.05,
        min_coverage: float = 0.5,
        wall_thickness: float = 0.10,
        max_walls: int = 24,
        seed: int = 0,
    ) -> None:
        self.cell_size_m = cell_size_m
        self.ransac_distance_m = ransac_distance_m
        self.band_below_ceiling_m = band_below_ceiling_m
        self.min_wall_length_m = min_wall_length_m
        self.merge_distance_m = merge_distance_m
        self.coverage_cell_m = coverage_cell_m
        self.min_coverage = min_coverage
        self.wall_thickness = wall_thickness
        self.max_walls = max_walls
        self.seed = seed

    def estimate(self, cloud: PointCloud) -> Room:
        if len(cloud) < 100:
            raise LayoutError(f"đám mây quá ít điểm ({len(cloud)})")
        pts = cloud.voxel_downsample(self.cell_size_m).points
        floor_z, ceiling_z = self._floor_and_ceiling(pts[:, 2])
        xs, ys = self._wall_lines(pts, ceiling_z)
        polygon = self._footprint(pts, floor_z, ceiling_z, xs, ys)
        return Room(
            float(ceiling_z - floor_z), polygon, walls_from_polygon(polygon, self.wall_thickness)
        )

    # --- các bước -------------------------------------------------------------------------

    @staticmethod
    def _floor_and_ceiling(z: np.ndarray) -> tuple[float, float]:
        peaks = histogram_peaks(z)
        if not peaks:
            raise LayoutError("không tìm thấy mặt sàn")
        floor_z, ceiling_z = peaks[0], peaks[-1]
        if ceiling_z < floor_z + 2.0:
            ceiling_z = float(np.percentile(z, 99.5))
        return floor_z, ceiling_z

    def _wall_lines(self, pts: np.ndarray, ceiling_z: float) -> tuple[list[float], list[float]]:
        lo, hi = self.band_below_ceiling_m
        band = pts[(pts[:, 2] > ceiling_z - hi) & (pts[:, 2] < ceiling_z - lo)]
        if len(band) < 50:
            raise LayoutError("dải sát trần có quá ít điểm để tìm tường")
        min_inliers = max(30, int(0.01 * len(band)))
        lines: tuple[list[float], list[float]] = ([], [])
        remaining = np.arange(len(band))
        for i in range(self.max_walls):
            if len(remaining) < min_inliers:
                break
            best = None
            for k, axis in enumerate(_AXES):
                result = PlaneRansac(
                    threshold=self.ransac_distance_m,
                    seed=self.seed + 2 * i + k,
                    normal_near=axis,
                    max_angle_deg=5.0,
                ).fit(band[remaining])
                if result is not None and (best is None or len(result.inliers) > len(best[1])):
                    best = (k, result.inliers)
            if best is None or len(best[1]) < min_inliers:
                break
            k, inliers = best
            members = band[remaining[inliers]]
            along = members[:, 1 - k]
            if np.ptp(along) >= self.min_wall_length_m:
                lines[k].append(float(np.median(members[:, k])))
            remaining = np.delete(remaining, inliers)
        xs, ys = (_merge(sorted(v), self.merge_distance_m) for v in lines)
        if len(xs) < 2 or len(ys) < 2:
            raise LayoutError(f"không đủ tường: {len(xs)} theo x, {len(ys)} theo y (cần ≥ 2)")
        return xs, ys

    def _footprint(
        self,
        pts: np.ndarray,
        floor_z: float,
        ceiling_z: float,
        xs: list[float],
        ys: list[float],
    ) -> list[tuple[float, float]]:
        near = (np.abs(pts[:, 2] - floor_z) < 0.05) | (np.abs(pts[:, 2] - ceiling_z) < 0.05)
        flat = pts[near, :2]
        c = self.coverage_cell_m
        x0, y0 = xs[0], ys[0]
        nx = int(np.ceil((xs[-1] - x0) / c)) + 1
        ny = int(np.ceil((ys[-1] - y0) / c)) + 1
        occ = np.zeros((nx, ny), dtype=bool)
        ix = np.floor((flat[:, 0] - x0) / c).astype(np.int64)
        iy = np.floor((flat[:, 1] - y0) / c).astype(np.int64)
        ok = (ix >= 0) & (ix < nx) & (iy >= 0) & (iy < ny)
        occ[ix[ok], iy[ok]] = True

        boxes = []
        for i in range(len(xs) - 1):
            for j in range(len(ys) - 1):
                # Bỏ một ô phủ ở mỗi mép để mép tường không kéo lệch tỉ lệ phủ.
                a0, a1 = int((xs[i] - x0) / c) + 1, int((xs[i + 1] - x0) / c) - 1
                b0, b1 = int((ys[j] - y0) / c) + 1, int((ys[j + 1] - y0) / c) - 1
                cells = occ[a0 : max(a1, a0 + 1), b0 : max(b1, b0 + 1)]
                if cells.size and cells.mean() >= self.min_coverage:
                    boxes.append(shapely.geometry.box(xs[i], ys[j], xs[i + 1], ys[j + 1]))
        if not boxes:
            raise LayoutError("không có ô nào của lưới tường được phủ bởi sàn hoặc trần")
        shape = shapely.ops.unary_union(boxes)
        if shape.geom_type == "MultiPolygon":
            shape = max(shape.geoms, key=lambda g: g.area)
        shape = shapely.geometry.polygon.orient(shape.simplify(1e-6), sign=1.0)
        coords = [(float(x), float(y)) for x, y in shape.exterior.coords[:-1]]
        start = min(range(len(coords)), key=lambda k: (coords[k][0] + coords[k][1], coords[k][1]))
        return coords[start:] + coords[:start]


def _merge(values: list[float], distance: float) -> list[float]:
    """Gộp các giá trị cách nhau ít hơn `distance` thành trung bình của nhóm."""
    groups: list[list[float]] = []
    for v in values:
        if groups and v - groups[-1][-1] < distance:
            groups[-1].append(v)
        else:
            groups.append([v])
    return [float(np.mean(g)) for g in groups]
