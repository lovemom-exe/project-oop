"""RANSAC khớp mặt phẳng, dùng chung cho căn trục (bước 3) và bố cục phòng (bước 4).

Mẫu 3 điểm được lấy cục bộ: điểm đầu ngẫu nhiên, hai điểm còn lại trong số láng giềng gần
của nó. Lấy mẫu cục bộ cho xác suất trúng cùng một mặt phẳng cao hơn nhiều so với lấy 3 điểm
bất kỳ trong cả phòng (nơi mỗi bức tường chỉ chiếm khoảng 10 % số điểm). Điểm số của mỗi giả
thuyết được tính trên một tập con cố định để giữ thời gian chạy ổn định; giả thuyết tốt nhất
được khớp lại bằng SVD trên toàn bộ điểm trong ngưỡng.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from scipy.spatial import cKDTree

from office3d.core.geometry import Plane, as_points


@dataclass(frozen=True)
class RansacResult:
    plane: Plane
    inliers: np.ndarray  # chỉ số (int64) các điểm cách mặt phẳng không quá ngưỡng


class PlaneRansac:
    """Tìm mặt phẳng có nhiều điểm trong ngưỡng nhất, tuỳ chọn ràng buộc hướng pháp tuyến.

    - `normal_near`: pháp tuyến phải lệch không quá `max_angle_deg` so với trục này (dùng tìm sàn).
    - `normal_perpendicular_to`: pháp tuyến phải gần vuông góc với trục này (dùng tìm tường).
    """

    def __init__(
        self,
        threshold: float = 0.02,
        iterations: int = 300,
        seed: int = 0,
        max_eval_points: int = 20_000,
        neighbors: int = 200,
        normal_near: np.ndarray | None = None,
        normal_perpendicular_to: np.ndarray | None = None,
        max_angle_deg: float = 10.0,
    ) -> None:
        if threshold <= 0:
            raise ValueError("ngưỡng RANSAC phải dương")
        self.threshold = threshold
        self.iterations = iterations
        self.seed = seed
        self.max_eval_points = max_eval_points
        self.neighbors = neighbors
        self.normal_near = _unit_or_none(normal_near)
        self.normal_perpendicular_to = _unit_or_none(normal_perpendicular_to)
        self.max_angle_deg = max_angle_deg

    def fit(self, points: np.ndarray) -> RansacResult | None:
        """Trả về mặt phẳng tốt nhất, hoặc None nếu không có giả thuyết nào thoả ràng buộc."""
        p = as_points(points)
        n = len(p)
        if n < 3:
            return None
        rng = np.random.default_rng(self.seed)
        eval_idx = (
            rng.choice(n, self.max_eval_points, replace=False)
            if n > self.max_eval_points
            else np.arange(n)
        )
        q = p[eval_idx]
        k = min(self.neighbors, len(q))
        _, nn = cKDTree(q).query(q, k=k)
        nn = np.asarray(nn).reshape(len(q), k)

        best_count, best = -1, None
        batch = 64
        for start in range(0, self.iterations, batch):
            m = min(batch, self.iterations - start)
            first = rng.integers(0, len(q), m)
            pick = nn[first[:, None], rng.integers(1, max(k, 2), (m, 2)) % k]
            a, b, c = q[first], q[pick[:, 0]], q[pick[:, 1]]
            normals = np.cross(b - a, c - a)
            norms = np.linalg.norm(normals, axis=1)
            ok = norms > 1e-12
            normals = normals[ok] / norms[ok, None]
            a = a[ok]
            keep = self._allowed(normals)
            normals, a = normals[keep], a[keep]
            if len(normals) == 0:
                continue
            offsets = -np.einsum("ij,ij->i", normals, a)
            counts = (np.abs(q @ normals.T + offsets) < self.threshold).sum(axis=0)
            j = int(np.argmax(counts))
            if counts[j] > best_count:
                best_count, best = int(counts[j]), (normals[j], float(offsets[j]))
        if best is None:
            return None

        normal, offset = best
        for _ in range(3):  # khớp lại bằng SVD trên toàn bộ điểm trong ngưỡng
            inliers = np.flatnonzero(np.abs(p @ normal + offset) < self.threshold)
            if len(inliers) < 3:
                break
            refit = Plane.from_points(p[inliers])
            if not self._allowed(refit.normal[None, :])[0]:
                break
            normal, offset = refit.normal, refit.offset
        inliers = np.flatnonzero(np.abs(p @ normal + offset) < self.threshold)
        return RansacResult(Plane(normal, offset), inliers)

    def extract(self, points: np.ndarray, max_planes: int, min_inliers: int) -> list[RansacResult]:
        """RANSAC tuần tự: tìm một mặt phẳng, bỏ các điểm của nó, lặp lại.

        Chỉ số trong kết quả tham chiếu tới mảng `points` ban đầu.
        """
        p = as_points(points)
        remaining = np.arange(len(p))
        found: list[RansacResult] = []
        for i in range(max_planes):
            if len(remaining) < max(3, min_inliers):
                break
            runner = PlaneRansac(
                self.threshold,
                self.iterations,
                self.seed + i,
                self.max_eval_points,
                self.neighbors,
                self.normal_near,
                self.normal_perpendicular_to,
                self.max_angle_deg,
            )
            result = runner.fit(p[remaining])
            if result is None or len(result.inliers) < min_inliers:
                break
            found.append(RansacResult(result.plane, remaining[result.inliers]))
            remaining = np.delete(remaining, result.inliers)
        return found

    def _allowed(self, normals: np.ndarray) -> np.ndarray:
        ok = np.ones(len(normals), dtype=bool)
        if self.normal_near is not None:
            ok &= np.abs(normals @ self.normal_near) >= math.cos(math.radians(self.max_angle_deg))
        if self.normal_perpendicular_to is not None:
            cos_to_axis = np.abs(normals @ self.normal_perpendicular_to)
            ok &= cos_to_axis <= math.sin(math.radians(self.max_angle_deg))
        return ok


def _unit_or_none(v: np.ndarray | None) -> np.ndarray | None:
    if v is None:
        return None
    v = np.asarray(v, dtype=np.float64).reshape(3)
    norm = np.linalg.norm(v)
    if norm < 1e-12:
        raise ValueError("trục ràng buộc không được bằng 0")
    return v / norm


def histogram_peaks(
    values: np.ndarray, bin_size: float = 0.02, min_relative: float = 0.3
) -> list[float]:
    """Vị trí các đỉnh của histogram 1D, sắp tăng dần.

    Các ô liên tiếp có số đếm ≥ `min_relative` × ô cao nhất gộp thành một đỉnh; vị trí đỉnh là
    trung vị các giá trị rơi vào cụm ô đó (chính xác hơn tâm ô).
    """
    v = np.asarray(values, dtype=np.float64).reshape(-1)
    if len(v) == 0:
        return []
    lo = v.min()
    idx = np.floor((v - lo) / bin_size).astype(np.int64)
    counts = np.bincount(idx)
    strong = counts >= min_relative * counts.max()
    peaks = []
    i = 0
    while i < len(counts):
        if not strong[i]:
            i += 1
            continue
        j = i
        while j + 1 < len(counts) and strong[j + 1]:
            j += 1
        members = v[(idx >= i) & (idx <= j)]
        peaks.append(float(np.median(members)))
        i = j + 1
    return peaks
