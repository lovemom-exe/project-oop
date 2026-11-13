"""Căn đám mây điểm về hệ trục phòng theo giả thiết Manhattan (sàn, trần, tường vuông góc nhau).

Thuật toán (đám mây đầu vào đã là mét, hướng và vị trí tuỳ ý):
1. Giảm mẫu theo voxel, ước lượng pháp tuyến (Open3D, láng giềng trong bán kính).
2. Tìm ba hướng chính của pháp tuyến: hướng d1 có nhiều pháp tuyến song song nhất, rồi hướng d2
   trong mặt phẳng vuông góc d1, d3 = d1 x d2. Mỗi hướng được tinh chỉnh bằng vector riêng lớn
   nhất của ma trận tán xạ Σ n nᵀ trên các pháp tuyến gần nó (không phụ thuộc dấu pháp tuyến).
3. Chọn trục lên trong ba hướng:
   - Có gợi ý (`up_hint` hoặc tư thế camera trong `reconstruction`): hướng gần gợi ý nhất,
     dấu theo gợi ý. Camera OpenCV có trục y hướng xuống, nên gợi ý = trung bình trục −y của
     các camera trong hệ thế giới (điện thoại được cầm gần thẳng đứng khi quay).
   - Không có gợi ý: hướng có nhiều pháp tuyến song song nhất. Lý do: sàn + trần có tổng diện
     tích 2·dài·rộng, lớn hơn mỗi cặp tường đối diện (2·dài·cao hoặc 2·rộng·cao) khi cả hai cạnh
     sàn dài hơn chiều cao trần, đúng với hầu hết văn phòng; mặt bàn, mặt tủ còn cộng thêm.
     Dấu (đâu là sàn, đâu là trần): mặt nằm ngang của đồ đạc (bàn, ghế, tủ) nằm gần sàn hơn trần,
     nên phía có độ cao trung bình của các mặt ngang bên trong gần hơn là sàn. Phòng trống không
     có mặt ngang bên trong thì giữ dấu ban đầu và độ chính xác của dấu không được đảm bảo.
4. Tinh chỉnh trục lên bằng RANSAC mặt sàn (pháp tuyến gần trục lên) rồi khớp lại bằng SVD;
   tinh chỉnh hướng tường bằng trung bình vòng của 4·góc pháp tuyến tường (đối xứng 90°).
5. Trục x là hướng tường mà phòng dài hơn theo nó; y = z x x để hệ thuận.
6. Tịnh tiến: sàn về z = 0 (đỉnh thấp nhất của histogram độ cao các mặt ngang), bức tường có toạ
   độ nhỏ nhất theo x và theo y về 0 (đỉnh nhỏ nhất của histogram toạ độ các điểm tường).
"""

from __future__ import annotations

import math

import numpy as np

from office3d.core import PlaneRansac, PointCloud, Similarity, histogram_peaks
from office3d.reconstruct.base import Reconstruction
from office3d.scale.base import FrameAligner


class AlignmentError(ValueError):
    """Không tìm được hệ trục Manhattan (quá ít điểm, không có sàn hay tường rõ ràng)."""


class ManhattanAligner(FrameAligner):
    name = "manhattan"

    def __init__(
        self,
        ransac_distance_m: float = 0.02,
        voxel_size_m: float = 0.05,
        normal_radius_m: float = 0.15,
        angle_tolerance_deg: float = 10.0,
        up_hint: np.ndarray | None = None,
        seed: int = 0,
    ) -> None:
        self.ransac_distance_m = ransac_distance_m
        self.voxel_size_m = voxel_size_m
        self.normal_radius_m = normal_radius_m
        self.angle_tolerance_deg = angle_tolerance_deg
        self.up_hint = None if up_hint is None else _unit(np.asarray(up_hint, dtype=np.float64))
        self.seed = seed

    def align(self, cloud: PointCloud, reconstruction: Reconstruction | None = None) -> Similarity:
        points, normals = self._points_with_normals(cloud)
        cos_tol = math.cos(math.radians(self.angle_tolerance_deg))
        axes, counts = self._manhattan_axes(normals, cos_tol)

        hint = self.up_hint if self.up_hint is not None else _camera_up(reconstruction)
        if hint is not None:
            k = int(np.argmax(np.abs(axes @ hint)))
            up = axes[k] * np.sign(axes[k] @ hint)
        else:
            k = int(np.argmax(counts))
            up = axes[k]
        horizontal = [axes[i] for i in range(3) if i != k]

        up = self._refine_up(points, normals, up, cos_tol)
        if hint is None:
            up = self._orient_up_by_furniture(points, normals, up, cos_tol)
        x_axis = _unit(horizontal[0] - (horizontal[0] @ up) * up)
        x_axis = self._refine_wall_direction(normals, up, x_axis, cos_tol)
        y_axis = np.cross(up, x_axis)

        # Trục x theo chiều dài hơn của phòng.
        x_walls = _peaks_along(points, normals, x_axis, cos_tol)
        y_walls = _peaks_along(points, normals, y_axis, cos_tol)
        if len(x_walls) < 2 or len(y_walls) < 2:
            raise AlignmentError("không tìm đủ hai bức tường đối diện theo mỗi hướng")
        if (y_walls[-1] - y_walls[0]) > (x_walls[-1] - x_walls[0]):
            # Trục x mới = y cũ, trục y mới = −x cũ (vẫn là hệ thuận).
            x_axis, y_axis = y_axis, -x_axis
            x_walls, y_walls = y_walls, [-v for v in reversed(x_walls)]

        floor = self._floor_height(points, normals, up, cos_tol)
        rotation = np.stack([x_axis, y_axis, up])
        translation = -np.array([x_walls[0], y_walls[0], floor])
        return Similarity(1.0, rotation, translation)

    # --- các bước -------------------------------------------------------------------------

    def _points_with_normals(self, cloud: PointCloud) -> tuple[np.ndarray, np.ndarray]:
        import open3d as o3d

        if len(cloud) < 100:
            raise AlignmentError(f"đám mây quá ít điểm ({len(cloud)})")
        pcd = cloud.to_open3d().voxel_down_sample(self.voxel_size_m)
        pcd.estimate_normals(
            o3d.geometry.KDTreeSearchParamHybrid(radius=self.normal_radius_m, max_nn=30)
        )
        return np.asarray(pcd.points), np.asarray(pcd.normals)

    def _manhattan_axes(self, normals: np.ndarray, cos_tol: float) -> tuple[np.ndarray, np.ndarray]:
        rng = np.random.default_rng(self.seed)
        d1 = _dominant_direction(normals, cos_tol, rng)
        sin_tol = math.sin(math.radians(self.angle_tolerance_deg))
        side = normals[np.abs(normals @ d1) < sin_tol]
        if len(side) < 10:
            raise AlignmentError("không tìm được hướng thứ hai vuông góc hướng chính")
        side = side - np.outer(side @ d1, d1)
        side /= np.linalg.norm(side, axis=1, keepdims=True)
        d2 = _dominant_direction(side, cos_tol, rng)
        d2 = _unit(d2 - (d2 @ d1) * d1)
        axes = np.stack([d1, d2, np.cross(d1, d2)])
        counts = (np.abs(normals @ axes.T) >= cos_tol).sum(axis=0)
        return axes, counts

    def _refine_up(
        self, points: np.ndarray, normals: np.ndarray, up: np.ndarray, cos_tol: float
    ) -> np.ndarray:
        """Khớp mặt sàn (hoặc trần) lớn nhất bằng RANSAC; pháp tuyến của nó là trục lên mới."""
        horizontal = points[np.abs(normals @ up) >= cos_tol]
        result = PlaneRansac(
            threshold=self.ransac_distance_m,
            seed=self.seed,
            normal_near=up,
            max_angle_deg=self.angle_tolerance_deg,
        ).fit(horizontal)
        if result is None:
            return up
        n = result.plane.normal
        return n if n @ up > 0 else -n

    def _orient_up_by_furniture(
        self, points: np.ndarray, normals: np.ndarray, up: np.ndarray, cos_tol: float
    ) -> np.ndarray:
        z = points[np.abs(normals @ up) >= cos_tol] @ up
        peaks = histogram_peaks(z)
        if len(peaks) < 2:
            return up
        low, high = peaks[0], peaks[-1]
        interior = z[(z > low + 0.1) & (z < high - 0.1)]
        if len(interior) == 0:
            return up
        return up if abs(interior.mean() - low) <= abs(interior.mean() - high) else -up

    def _refine_wall_direction(
        self, normals: np.ndarray, up: np.ndarray, x_axis: np.ndarray, cos_tol: float
    ) -> np.ndarray:
        """Trung bình vòng của 4φ (φ: góc pháp tuyến tường so với x), sai lệch theo modulo 90°."""
        y_axis = np.cross(up, x_axis)
        walls = normals[np.abs(normals @ up) < math.sin(math.radians(self.angle_tolerance_deg))]
        if len(walls) == 0:
            return x_axis
        phi = np.arctan2(walls @ y_axis, walls @ x_axis)
        near = np.cos(4 * phi) >= cos_tol  # chỉ giữ pháp tuyến gần một trong 4 hướng tường
        if not np.any(near):
            return x_axis
        delta = np.angle(np.mean(np.exp(4j * phi[near]))) / 4
        return _unit(math.cos(delta) * x_axis + math.sin(delta) * y_axis)

    def _floor_height(
        self, points: np.ndarray, normals: np.ndarray, up: np.ndarray, cos_tol: float
    ) -> float:
        z = points[np.abs(normals @ up) >= cos_tol] @ up
        peaks = histogram_peaks(z)
        if not peaks:
            raise AlignmentError("không tìm thấy mặt sàn")
        return peaks[0]


def _unit(v: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(v)
    if n < 1e-12:
        raise AlignmentError("vector hướng suy biến")
    return v / n


def _dominant_direction(
    normals: np.ndarray, cos_tol: float, rng: np.random.Generator, candidates: int = 300
) -> np.ndarray:
    """Hướng có nhiều pháp tuyến song song (bất kể dấu) nhất, tinh chỉnh bằng ma trận tán xạ."""
    score_set = normals if len(normals) <= 20_000 else normals[rng.choice(len(normals), 20_000)]
    cand = normals[rng.choice(len(normals), min(candidates, len(normals)), replace=False)]
    counts = (np.abs(score_set @ cand.T) >= cos_tol).sum(axis=0)
    best = cand[int(np.argmax(counts))]
    for tol in (cos_tol, math.cos(math.radians(5.0))):
        members = normals[np.abs(normals @ best) >= tol]
        if len(members) < 3:
            break
        _, vecs = np.linalg.eigh(members.T @ members)
        best = vecs[:, -1]
    return _unit(best)


def _peaks_along(
    points: np.ndarray, normals: np.ndarray, axis: np.ndarray, cos_tol: float
) -> list[float]:
    """Toạ độ theo `axis` của các mặt có pháp tuyến song song `axis` (tường), tăng dần."""
    return histogram_peaks(points[np.abs(normals @ axis) >= cos_tol] @ axis)


def _camera_up(reconstruction: Reconstruction | None) -> np.ndarray | None:
    if reconstruction is None or not reconstruction.poses:
        return None
    down = np.mean([pose.rotation[:, 1] for pose in reconstruction.poses], axis=0)
    norm = np.linalg.norm(down)
    return None if norm < 1e-6 else -down / norm
