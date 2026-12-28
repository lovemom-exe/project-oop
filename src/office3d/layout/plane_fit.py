"""Khớp biên phòng Manhattan từ ảnh mật độ và các đỉnh mật độ tường."""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np
from scipy.signal import find_peaks
from shapely.geometry import Polygon
from shapely.geometry.polygon import orient

from office3d.core import PointCloud, Room
from office3d.core.scene import walls_from_polygon
from office3d.layout.base import LayoutEstimator


@dataclass(frozen=True)
class _AxisLine:
    """Đường thẳng toạ độ `axis` = `value` (axis 0: x, axis 1: y), có trọng số là chiều dài."""

    axis: int
    value: float
    length: float

    def merged(self, other: _AxisLine) -> _AxisLine:
        """Trung bình có trọng số của hai đường song song."""
        length = self.length + other.length
        value = (self.value * self.length + other.value * other.length) / length
        return _AxisLine(self.axis, value, length)


class PlaneFitLayoutEstimator(LayoutEstimator):
    """Đầu vào đã căn sàn và trục; giữ đường biên lõm thay vì lấy hộp bao.

    Raster chỉ tìm topology. Toạ độ cạnh được khớp lại bằng trung vị các điểm tường
    để giảm sai số lượng tử. Không đủ biên kín thì kết quả cần kiểm tra bằng ảnh mật độ.
    """

    name = "plane_fit"

    def __init__(
        self,
        cell_size_m: float = 0.02,
        ransac_distance_m: float = 0.02,
        min_wall_length_m: float = 0.3,
    ) -> None:
        if not np.isfinite(cell_size_m) or cell_size_m <= 0:
            raise ValueError("kích thước ô phải dương")
        if not np.isfinite(ransac_distance_m) or ransac_distance_m <= 0:
            raise ValueError("ngưỡng khớp tường phải dương")
        if not np.isfinite(min_wall_length_m) or min_wall_length_m <= 0:
            raise ValueError("chiều dài cạnh tường tối thiểu phải dương")
        self.cell_size_m = cell_size_m
        self.ransac_distance_m = ransac_distance_m
        self.min_wall_length_m = min_wall_length_m

    def estimate(self, cloud: PointCloud) -> Room:
        points = self._usable_points(cloud)
        floor, ceiling = self._floor_and_ceiling(points)
        structural = self._structural_points(points, floor, ceiling)
        cell, vertices = self._raster_boundary(structural[:, :2])
        wall_points = points[(points[:, 2] > floor + 0.25) & (points[:, 2] < ceiling - 0.25)]
        vertices = self._orthogonal_boundary(vertices, wall_points)
        polygon = self._clean_polygon(vertices, cell)
        return Room(ceiling - floor, polygon, walls_from_polygon(polygon))

    @staticmethod
    def _usable_points(cloud: PointCloud) -> np.ndarray:
        points = cloud.points
        finite = np.isfinite(points).all(axis=1)
        if not finite.all():
            points = points[finite]
        if len(points) < 100:
            raise ValueError("cần ít nhất 100 điểm hữu hạn để khớp phòng")
        return PointCloud(points).subsample(150000).points

    @property
    def _slab_tolerance_m(self) -> float:
        """Nửa bề dày dải điểm được coi là thuộc sàn hoặc trần."""
        return max(0.03, self.ransac_distance_m * 2)

    def _floor_and_ceiling(self, points: np.ndarray) -> tuple[float, float]:
        z = points[:, 2]
        tolerance = self._slab_tolerance_m
        low_z, high_z = np.percentile(z, [1, 99])
        # Dải rộng ở phía trên để lấy trung vị trần nhiều mức, tránh chỉ đo gờ cao nhất.
        low_band = z[np.abs(z - low_z) < tolerance]
        high_band = z[np.abs(z - high_z) < max(tolerance, 0.15)]
        if not len(low_band) or not len(high_band):
            raise ValueError("không đủ điểm để xác định sàn và trần")
        floor = float(np.median(low_band))
        ceiling = float(np.median(high_band))
        if ceiling - floor < 0.5:
            raise ValueError(
                "không xác định được chiều cao phòng; cần thấy sàn và phần cao của tường"
            )
        return floor, ceiling

    def _structural_points(self, points: np.ndarray, floor: float, ceiling: float) -> np.ndarray:
        """Sàn, trần và phần cao của tường: ít bị đồ đạc che."""
        z = points[:, 2]
        tolerance = self._slab_tolerance_m
        structural = points[
            (np.abs(z - floor) < tolerance)
            | (np.abs(z - ceiling) < tolerance)
            | ((z > floor + 0.7 * (ceiling - floor)) & (z < ceiling - 0.15))
        ]
        if len(structural) < 100:
            raise ValueError("không đủ quan sát sàn, trần hoặc phần cao của tường")
        return structural

    def _raster_boundary(self, xy: np.ndarray) -> tuple[float, np.ndarray]:
        """Biên thô của phòng từ ảnh chiếm chỗ; trả về (cạnh ô thực dùng, đỉnh theo mét)."""
        lo, hi = np.percentile(xy, [0.1, 99.9], axis=0)
        cell = max(self.cell_size_m, float(np.max(hi - lo)) / 2040)
        origin = lo - 4 * cell
        shape = np.ceil((hi - lo) / cell).astype(int) + 9
        if np.any(shape < 10):
            raise ValueError("đám mây không đủ diện tích sàn")
        pixels = np.floor((xy - origin) / cell).astype(int)
        valid = np.all((pixels >= 0) & (pixels < shape), axis=1)
        mask = np.zeros((shape[1], shape[0]), dtype=np.uint8)
        mask[pixels[valid, 1], pixels[valid, 0]] = 255
        kernel = np.ones((3, 3), dtype=np.uint8)
        mask = cv2.dilate(mask, kernel)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel, iterations=2)
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not contours:
            raise ValueError("không tìm được biên phòng")
        contour = max(contours, key=cv2.contourArea)
        approximation = cv2.approxPolyDP(contour, max(2.5, 0.1 / cell), True).reshape(-1, 2)
        return cell, origin + (approximation + 0.5) * cell

    def _orthogonal_boundary(self, vertices: np.ndarray, wall_points: np.ndarray) -> np.ndarray:
        """Gom cạnh ngắn/nhiễu rồi giao các đường ngang-dọc, giữ các góc lõm lớn."""
        lines = self._merged_lines(vertices)
        coordinates = [self._wall_coordinates(wall_points[:, axis]) for axis in (0, 1)]
        tolerance = max(self.ransac_distance_m * 5, self.cell_size_m * 4)
        # Nếu không thấy đỉnh mật độ tương ứng, không kéo biên vượt quá phần
        # tường quan sát được chỉ vì một gờ trên trần hoặc phép giãn raster.
        limits = np.percentile(wall_points[:, :2], [1, 99], axis=0) if len(wall_points) else None
        fitted = []
        for line in lines:
            value, peaks = line.value, coordinates[line.axis]
            if limits is not None:
                low, high = limits[:, line.axis]
                if 0 < low - value < self.min_wall_length_m:
                    value = low
                elif 0 < value - high < self.min_wall_length_m:
                    value = high
            if len(peaks):
                nearest = peaks[np.abs(peaks - value).argmin()]
                if abs(nearest - value) < tolerance:
                    value = nearest
            fitted.append((line.axis, value))
        result = []
        for previous, current in zip(fitted[-1:] + fitted[:-1], fitted, strict=True):
            vertex = np.empty(2)
            vertex[previous[0]], vertex[current[0]] = previous[1], current[1]
            result.append(vertex)
        return np.asarray(result)

    def _merged_lines(self, vertices: np.ndarray) -> list[_AxisLine]:
        """Cạnh đa giác thành đường ngang/dọc; các cạnh liền nhau cùng hướng gộp làm một."""
        lines: list[_AxisLine] = []
        for first, last in zip(vertices, np.roll(vertices, -1, axis=0), strict=True):
            direction = last - first
            length = np.linalg.norm(direction)
            if length < self.min_wall_length_m:
                continue
            axis = 1 if abs(direction[0]) >= abs(direction[1]) else 0
            line = _AxisLine(axis, (first[axis] + last[axis]) / 2, length)
            if lines and lines[-1].axis == axis:
                line = line.merged(lines.pop())
            lines.append(line)
        if len(lines) > 1 and lines[0].axis == lines[-1].axis:
            lines[0] = lines[0].merged(lines.pop())
        if len(lines) < 4:
            raise ValueError("không tìm được ít nhất 4 cạnh phòng đủ dài")
        return lines

    def _wall_coordinates(self, values: np.ndarray) -> np.ndarray:
        if len(values) < 20:
            return np.array([])
        low, high = np.percentile(values, [0.2, 99.8])
        step = max(self.ransac_distance_m, (high - low) / 2048)
        edges = np.arange(low - step, high + 2 * step, step)
        counts, edges = np.histogram(values, edges)
        peaks, _ = find_peaks(counts, distance=3, prominence=max(3, counts.max() * 0.08))
        coordinates = []
        for peak in peaks:
            center = (edges[peak] + edges[peak + 1]) / 2
            for _ in range(2):
                near = values[np.abs(values - center) <= self.ransac_distance_m * 1.5]
                if len(near):
                    center = float(np.median(near))
            coordinates.append(center)
        return np.asarray(coordinates)

    @staticmethod
    def _clean_polygon(vertices: np.ndarray, cell: float) -> list[tuple[float, float]]:
        """Bỏ điểm trùng và thẳng hàng sau khi khớp lại cạnh tường, sắp ngược kim đồng hồ."""
        polygon = Polygon(vertices).simplify(cell * 0.5, preserve_topology=True)
        if not polygon.is_valid or polygon.area < 0.1:
            raise ValueError("biên phòng không hợp lệ; cần thêm quan sát hoặc kiểm tra hướng trục")
        polygon = orient(polygon, sign=1.0)
        return [tuple(map(float, vertex)) for vertex in list(polygon.exterior.coords)[:-1]]


class WallCoverage:
    """Tỉ lệ chiều dài có điểm ở ít nhất hai dải cao, không phải độ chính xác đo đạc."""

    def measure(self, cloud: PointCloud, room: Room) -> dict[str, float]:
        points = cloud.subsample(150_000).points
        z = points[:, 2] / room.height
        body = points[(z > 0.1) & (z < 0.9)]
        coverage = {}
        for wall in room.walls:
            if wall.length <= 0:
                coverage[wall.id] = 0.0
                continue
            along = (np.asarray(wall.end) - wall.start) / wall.length
            across = np.array([-along[1], along[0]])
            xy = body[:, :2] - wall.start
            near = np.abs(xy @ across) <= 0.05
            counts, _, _ = np.histogram2d(
                xy[near] @ along,
                body[near, 2],
                bins=(min(4096, int(np.ceil(wall.length / 0.25))), 3),
                range=((0, wall.length), (0.1 * room.height, 0.9 * room.height)),
            )
            observed = (counts >= 2).sum(axis=1) >= 2
            coverage[wall.id] = round(float(observed.mean()), 4)
        return coverage
