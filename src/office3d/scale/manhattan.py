"""Căn phòng Manhattan bằng các mặt phẳng chính, không thay đổi tỉ lệ mét."""

from __future__ import annotations

import numpy as np

from office3d.core import PointCloud, Similarity
from office3d.core.ransac import PlaneFit, PlaneRansac
from office3d.reconstruct.base import Reconstruction
from office3d.scale.base import FrameAligner


class ManhattanAligner(FrameAligner):
    """Ưu tiên vector up hoặc trung bình trục -y của camera OpenCV.

    Không có gợi ý: chọn pháp tuyến mặt phẳng lớn nhất, hướng thành phần lớn nhất
    về phía dương. Quy tắc này tái lập được nhưng không phân biệt tuyệt đối sàn/trần.
    """

    name = "manhattan"

    def __init__(
        self,
        ransac_distance_m: float = 0.02,
        angle_bins: int = 90,
        up_hint: np.ndarray | None = None,
        seed: int = 0,
        max_points: int = 10000,
    ) -> None:
        self.ransac = PlaneRansac(ransac_distance_m, seed=seed)
        self.angle_bins = angle_bins
        self.up_hint = None if up_hint is None else self._unit(up_hint)
        self.seed = seed
        self.max_points = max_points

    @staticmethod
    def _unit(vector: np.ndarray) -> np.ndarray:
        vector = np.asarray(vector, dtype=float).reshape(3)
        length = np.linalg.norm(vector)
        if not np.isfinite(vector).all() or length < 1e-9:
            raise ValueError("vector hướng lên phải hữu hạn và khác 0")
        return vector / length

    def _boundary_origin(self, values: np.ndarray) -> float:
        """Dùng đỉnh mật độ gần biên, tránh lấy gờ nhỏ/điểm ngoài tường làm gốc."""
        low = float(np.percentile(values, 0.5))
        step = self.ransac.distance
        edges = np.arange(low - step * 2, low + 0.25 + step, step)
        counts, edges = np.histogram(values, edges)
        peak = int(counts.argmax())
        center = (edges[peak] + edges[peak + 1]) / 2
        near = values[np.abs(values - center) <= step * 1.5]
        return float(np.median(near)) if len(near) else low

    def align(self, cloud: PointCloud, reconstruction: Reconstruction | None = None) -> Similarity:
        points = self._usable_points(cloud)
        fits = self.ransac.extract(points)
        if len(fits) < 3:
            raise ValueError("không tìm đủ mặt phẳng sàn/tường để căn phòng")
        up = self._up_direction(fits, reconstruction)
        horizontal = [fit for fit in fits if abs(fit.plane.normal @ up) > np.cos(np.deg2rad(25))]
        if not horizontal:
            raise ValueError("không có mặt sàn phù hợp hướng lên; hãy kiểm tra --up")
        rotation = self._rotation(fits, horizontal, up)
        rotated = points @ rotation.T
        # RANSAC có thể chỉ giữ trần hoặc mặt bàn. Tìm sàn trong dải thấp của toàn cảnh.
        floor = self._boundary_origin(rotated[:, 2])
        origin = [self._boundary_origin(rotated[:, axis]) for axis in (0, 1)]
        return Similarity(rotation=rotation, translation=-np.array([*origin, floor]))

    def _usable_points(self, cloud: PointCloud) -> np.ndarray:
        points = cloud.points
        finite = np.isfinite(points).all(axis=1)
        if not finite.all():
            points = points[finite]
        points = PointCloud(points).subsample(self.max_points, self.seed).points
        if len(points) < 100:
            raise ValueError("cần ít nhất 100 điểm hữu hạn để căn phòng")
        return points

    def _up_direction(
        self, fits: list[PlaneFit], reconstruction: Reconstruction | None
    ) -> np.ndarray:
        """Thứ tự ưu tiên: gợi ý người dùng, camera, pháp tuyến mặt phẳng lớn nhất."""
        if self.up_hint is not None:
            return self.up_hint
        if reconstruction is not None and reconstruction.poses:
            hint = np.mean([-pose.rotation[:, 1] for pose in reconstruction.poses], axis=0)
            if np.linalg.norm(hint) > 0.1:
                return self._unit(hint)
        return self._positive_direction(self._largest_normal(fits))

    def _rotation(
        self, fits: list[PlaneFit], horizontal: list[PlaneFit], up: np.ndarray
    ) -> np.ndarray:
        """Hàng của ma trận là trục phòng: z từ mặt ngang, x từ bức tường lớn nhất."""
        # --up là trục trọng lực đã biết. Với camera, chỉ gộp các mặt đồng hướng
        # với mặt ngang có nhiều điểm nhất để trần nghiêng không kéo lệch sàn.
        z_axis = up
        if self.up_hint is None:
            dominant = self._largest_normal(horizontal)
            consistent = [
                fit
                for fit in horizontal
                if abs(fit.plane.normal @ dominant) >= np.cos(np.deg2rad(3))
            ]
            z_axis = self._unit(
                sum(
                    fit.plane.normal * np.sign(fit.plane.normal @ up) * fit.support
                    for fit in consistent
                )
            )
        walls = [fit for fit in fits if abs(fit.plane.normal @ z_axis) < 0.15]
        if not walls:
            raise ValueError("không tìm được tường đứng")
        x_axis = self._largest_normal(walls)
        x_axis -= (x_axis @ z_axis) * z_axis
        x_axis = self._positive_direction(self._unit(x_axis))
        return np.vstack([x_axis, np.cross(z_axis, x_axis), z_axis])

    @staticmethod
    def _largest_normal(fits: list[PlaneFit]) -> np.ndarray:
        return max(fits, key=lambda fit: fit.support).plane.normal.copy()

    @staticmethod
    def _positive_direction(vector: np.ndarray) -> np.ndarray:
        """Đổi dấu để thành phần lớn nhất dương, cho kết quả tái lập được."""
        return -vector if vector[np.abs(vector).argmax()] < 0 else vector
