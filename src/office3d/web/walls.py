"""Ước lượng đường bao phòng chữ nhật (B1 histogram, B2 lặp gán cạnh và lọc ngoại lai).

Chỉ dùng thư viện chuẩn, NumPy và gói miền chung `office3d.core`. Không phụ thuộc HTTP, UI hay
thư viện dựng hình như OpenCV/SciPy.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator

import numpy as np

MIN_POINTS = 20
MIN_WALL_POINTS = 16
MIN_ROOM_SPAN_M = 0.25
MIN_ROOM_HEIGHT_M = 0.30
MAX_ROOM_HEIGHT_M = 50.0
MAX_COORD_M = 1000.0
MAX_SPAN_M = 200.0
MIN_WALL_GAP_M = 0.30
MAX_ALLOWED_ITER = 5000
EDGE_NAMES = ("xmin", "xmax", "ymin", "ymax")


def _validate_params(epsilon_m: float, max_iter: int) -> tuple[float, int]:
    if isinstance(epsilon_m, bool) or not isinstance(epsilon_m, (int, float)):
        raise ValueError("epsilon_m phải là số thực hữu hạn dương.")
    eps = float(epsilon_m)
    if not np.isfinite(eps) or eps <= 0.0 or eps > 1.0:
        raise ValueError("epsilon_m phải nằm trong khoảng (0, 1] mét.")
    if isinstance(max_iter, bool) or not isinstance(max_iter, int):
        raise ValueError("max_iter phải là số nguyên dương.")
    if max_iter < 1 or max_iter > MAX_ALLOWED_ITER:
        raise ValueError(f"max_iter phải nằm trong khoảng [1, {MAX_ALLOWED_ITER}].")
    return eps, max_iter


def _validate_points(aligned_points: np.ndarray) -> np.ndarray:
    """Kiểm tra đầu vào (N, 3) float64 hữu hạn và trả bản sao để không sửa mảng gốc."""
    try:
        arr = np.array(aligned_points, dtype=np.float64, copy=True)
    except (TypeError, ValueError) as exc:
        raise ValueError("Đám mây điểm không hợp lệ, cần mảng số thực (N, 3).") from exc
    if arr.ndim != 2 or arr.shape[1] != 3:
        raise ValueError(f"Cần mảng (N, 3), nhận được hình dạng {arr.shape}.")
    if len(arr) < MIN_POINTS:
        raise ValueError(f"Đám mây điểm quá ít ({len(arr)} < {MIN_POINTS}).")
    if not np.isfinite(arr).all():
        raise ValueError("Đám mây điểm chứa giá trị NaN hoặc vô hạn.")
    if float(np.max(np.abs(arr))) > MAX_COORD_M:
        raise ValueError("Kích thước toạ độ vượt phạm vi hợp lý của văn phòng.")
    lo, hi = np.percentile(arr, [1.0, 99.0], axis=0)
    if float(np.max(hi - lo)) > MAX_SPAN_M:
        raise ValueError("Kích thước phòng vượt phạm vi hợp lý.")
    span = arr.max(axis=0) - arr.min(axis=0)
    if span[2] < MIN_ROOM_HEIGHT_M:
        raise ValueError("Phòng phẳng hoàn toàn hoặc thiếu chiều cao tối thiểu.")
    if span[0] < MIN_ROOM_SPAN_M or span[1] < MIN_ROOM_SPAN_M:
        raise ValueError("Đám mây điểm thẳng hàng hoặc suy biến trên mặt phẳng XY.")
    return arr


def _find_floor_ceiling_z(z: np.ndarray) -> tuple[float, float]:
    """Tách cao độ sàn/trần bằng histogram trục Z để chịu ngoại lai."""
    z_min, z_max = float(z.min()), float(z.max())
    step = max(0.03, (z_max - z_min) / 300.0)
    edges = np.arange(z_min, z_max + step, step)
    if len(edges) >= 4:
        counts, edges = np.histogram(z, bins=edges)
        smooth = np.convolve(counts.astype(np.float64), np.array([0.25, 0.5, 0.25]), mode="same")
        peak_max = float(smooth.max())
        strong = np.flatnonzero(smooth >= 0.25 * peak_max)
        if len(strong) >= 2:
            centers = (edges[:-1] + edges[1:]) / 2.0
            floor_c = float(centers[strong[0]])
            ceil_c = float(centers[strong[-1]])
            floor_near = z[np.abs(z - floor_c) <= max(0.06, step * 1.5)]
            ceil_near = z[np.abs(z - ceil_c) <= max(0.06, step * 1.5)]
            floor_z = float(np.median(floor_near)) if len(floor_near) else floor_c
            ceil_z = float(np.median(ceil_near)) if len(ceil_near) else ceil_c
            if ceil_z - floor_z >= MIN_ROOM_HEIGHT_M:
                return floor_z, ceil_z
    floor_z, ceil_z = (float(v) for v in np.percentile(z, [5.0, 95.0]))
    if ceil_z - floor_z < MIN_ROOM_HEIGHT_M:
        raise ValueError("Phòng phẳng hoàn toàn hoặc không tách được sàn và trần.")
    return floor_z, ceil_z


def _extract_wall_xy(points: np.ndarray) -> np.ndarray:
    """Lọc lát điểm tường ở dải giữa theo Z để giảm ảnh hưởng sàn và trần."""
    z = points[:, 2]
    floor_z, ceil_z = _find_floor_ceiling_z(z)
    height = ceil_z - floor_z
    if height < MIN_ROOM_HEIGHT_M or height > MAX_ROOM_HEIGHT_M:
        raise ValueError(f"Chiều cao phòng không hợp lý ({height:.2f} m).")
    margin = min(0.25, 0.15 * height)
    wall = points[(z > floor_z + margin) & (z < ceil_z - margin), :2]
    if len(wall) < MIN_WALL_POINTS:
        raise ValueError("Không đủ điểm ở lát giữa của tường để ước lượng.")
    span_xy = wall.max(axis=0) - wall.min(axis=0)
    if span_xy[0] < MIN_ROOM_SPAN_M or span_xy[1] < MIN_ROOM_SPAN_M:
        raise ValueError("Lát điểm tường thẳng hàng hoặc suy biến.")
    return np.ascontiguousarray(wall, dtype=np.float64)


def _validate_bounds(bounds: np.ndarray) -> None:
    if not np.isfinite(bounds).all():
        raise ValueError("Đường bao ước lượng chứa giá trị không hữu hạn.")
    width = float(bounds[1] - bounds[0])
    depth = float(bounds[3] - bounds[2])
    if width < MIN_ROOM_SPAN_M or depth < MIN_ROOM_SPAN_M:
        raise ValueError("Phòng suy biến: kích thước đường bao quá nhỏ.")
    if width > MAX_SPAN_M or depth > MAX_SPAN_M:
        raise ValueError("Phòng suy biến: kích thước đường bao quá lớn.")


class WallEstimator(ABC):
    """Giao diện chung cho các bộ ước lượng biên tường trên đám mây đã căn trục."""

    name: str

    def __init__(self, *, epsilon_m: float = 0.001, max_iter: int = 50) -> None:
        self.epsilon_m, self.max_iter = _validate_params(epsilon_m, max_iter)

    @abstractmethod
    def steps(self, aligned_points: np.ndarray) -> Iterator[dict]:
        """Trả từng bước thực thi gồm k, bounds_m, done, delta_m."""

    def estimate(self, aligned_points: np.ndarray) -> dict:
        """Chạy hết các bước và trả về kết quả cuối cùng."""
        last: dict | None = None
        for step in self.steps(aligned_points):
            last = step
        if last is None:
            raise ValueError("Bộ ước lượng không tạo ra bước kết quả nào.")
        return last


class HistogramWallEstimator(WallEstimator):
    """B1: Tự lập histogram hai trục trên lát tường, chọn hai cực đại đối diện rồi tinh chỉnh."""

    name = "B1"

    @staticmethod
    def _local_peaks(smooth: np.ndarray) -> list[int]:
        n = len(smooth)
        if n == 0:
            return []
        peaks: list[int] = []
        i = 0
        while i < n:
            left_ok = i == 0 or smooth[i] >= smooth[i - 1]
            if not left_ok or smooth[i] <= 0:
                i += 1
                continue
            j = i
            while j + 1 < n and smooth[j + 1] == smooth[i]:
                j += 1
            right_ok = j == n - 1 or smooth[j] > smooth[j + 1]
            if right_ok:
                peaks.append((i + j) // 2)
            i = j + 1
        return peaks

    @staticmethod
    def _refine_median(
        values: np.ndarray, center: float, bands: tuple[float, ...]
    ) -> tuple[float, int]:
        current = center
        support = 0
        for band in bands:
            near = values[np.abs(values - current) <= band]
            if len(near) >= 3:
                current = float(np.median(near))
                support = len(near)
        return current, support

    def _axis_bounds(self, values: np.ndarray, axis_name: str) -> tuple[float, float]:
        lo, hi = (float(v) for v in np.percentile(values, [1.0, 99.0]))
        if not np.isfinite(lo) or not np.isfinite(hi) or hi - lo < MIN_ROOM_SPAN_M:
            raise ValueError(f"Dữ liệu trục {axis_name} suy biến.")
        pad = 0.06
        step = max(0.025, (hi - lo) / 800.0)
        edges = np.arange(lo - pad, hi + pad + step, step)
        counts, edges = np.histogram(values, bins=edges)
        smooth = np.convolve(counts.astype(np.float64), np.array([0.25, 0.5, 0.25]), mode="same")
        peak_max = float(smooth.max())
        if peak_max <= 0:
            raise ValueError(f"Histogram trục {axis_name} rỗng.")
        min_height = max(3.0, 0.15 * peak_max)
        candidates = [idx for idx in self._local_peaks(smooth) if smooth[idx] >= min_height]
        candidates.sort(key=lambda idx: smooth[idx], reverse=True)
        if len(candidates) < 2:
            raise ValueError(f"Thiếu cạnh tường đối diện trên trục {axis_name}.")
        centers = (edges[:-1] + edges[1:]) / 2.0
        first = candidates[0]
        second = next(
            (idx for idx in candidates[1:] if abs(centers[idx] - centers[first]) >= MIN_WALL_GAP_M),
            None,
        )
        if second is None:
            raise ValueError(f"Thiếu cạnh tường đối diện trên trục {axis_name}.")
        c_low, c_high = sorted((float(centers[first]), float(centers[second])))
        min_support = max(3, int(0.015 * len(values)))
        r_low, s_low = self._refine_median(values, c_low, (max(0.06, step * 2.0), 0.045))
        r_high, s_high = self._refine_median(values, c_high, (max(0.06, step * 2.0), 0.045))
        if s_low < min_support or s_high < min_support:
            raise ValueError(f"Thiếu điểm hỗ trợ cho cạnh tường trên trục {axis_name}.")
        if r_high - r_low < MIN_ROOM_SPAN_M:
            raise ValueError(f"Hai tường đối diện trên trục {axis_name} quá gần nhau.")
        return r_low, r_high

    def steps(self, aligned_points: np.ndarray) -> Iterator[dict]:
        points = _validate_points(aligned_points)
        xy = _extract_wall_xy(points)
        xmin, xmax = self._axis_bounds(xy[:, 0], "X")
        ymin, ymax = self._axis_bounds(xy[:, 1], "Y")
        bounds = np.array([xmin, xmax, ymin, ymax], dtype=np.float64)
        _validate_bounds(bounds)
        # B1 tất định 1 bước nên delta_m là None (không gán delta giả).
        yield {
            "k": 1,
            "bounds_m": [float(v) for v in bounds],
            "done": True,
            "delta_m": None,
            "converged": True,
        }


class IterativeWallEstimator(WallEstimator):
    """B2: Khởi tạo phân vị biên độc lập B1, lặp gán cạnh, lọc ngoại lai và trung vị."""

    name = "B2"

    def __init__(
        self,
        *,
        epsilon_m: float = 0.001,
        max_iter: int = 50,
        init_percentile: float = 2.0,
    ) -> None:
        super().__init__(epsilon_m=epsilon_m, max_iter=max_iter)
        if not np.isfinite(init_percentile) or not (0.0 < init_percentile < 25.0):
            raise ValueError("init_percentile phải nằm trong khoảng (0, 25).")
        self.init_percentile = float(init_percentile)

    def steps(self, aligned_points: np.ndarray) -> Iterator[dict]:
        points = _validate_points(aligned_points)
        xy = _extract_wall_xy(points)
        wx, wy = xy[:, 0], xy[:, 1]
        p = self.init_percentile
        xmin, xmax = (float(v) for v in np.percentile(wx, [p, 100.0 - p]))
        ymin, ymax = (float(v) for v in np.percentile(wy, [p, 100.0 - p]))
        bounds = np.array([xmin, xmax, ymin, ymax], dtype=np.float64)
        _validate_bounds(bounds)

        min_edge_points = max(6, int(0.025 * len(xy)))
        for k in range(1, self.max_iter + 1):
            dists = np.column_stack(
                [
                    np.abs(wx - bounds[0]),
                    np.abs(wx - bounds[1]),
                    np.abs(wy - bounds[2]),
                    np.abs(wy - bounds[3]),
                ]
            )
            labels = np.argmin(dists, axis=1)
            new_bounds = np.empty(4, dtype=np.float64)
            for edge_idx in range(4):
                mask = labels == edge_idx
                vals = wx[mask] if edge_idx < 2 else wy[mask]
                if len(vals) < min_edge_points:
                    raise ValueError(
                        f"Thiếu cạnh tường ({EDGE_NAMES[edge_idx]}) khi lặp ước lượng."
                    )
                med = float(np.median(vals))
                mad = float(np.median(np.abs(vals - med)))
                sigma = 1.4826 * mad
                gate = max(0.05, min(0.25, 3.0 * sigma))
                inliers = vals[np.abs(vals - med) <= gate]
                if len(inliers) < min_edge_points:
                    raise ValueError(f"Thiếu điểm nội lai cho cạnh tường ({EDGE_NAMES[edge_idx]}).")
                new_bounds[edge_idx] = float(np.median(inliers))
            _validate_bounds(new_bounds)
            delta_m = float(np.max(np.abs(new_bounds - bounds)))
            converged = delta_m <= self.epsilon_m
            done = converged or k == self.max_iter
            bounds = new_bounds
            yield {
                "k": k,
                "bounds_m": [float(v) for v in bounds],
                "done": done,
                "delta_m": delta_m,
                "converged": converged,
            }
            if done:
                return


def make_wall_estimator(
    method: str, *, epsilon_m: float = 0.001, max_iter: int = 50
) -> WallEstimator:
    """Tạo bộ ước lượng tường B1 hoặc B2 theo hợp đồng chung."""
    if method == "B1":
        return HistogramWallEstimator(epsilon_m=epsilon_m, max_iter=max_iter)
    if method == "B2":
        return IterativeWallEstimator(epsilon_m=epsilon_m, max_iter=max_iter)
    raise ValueError(
        f"Phương pháp ước lượng tường không hợp lệ: {method!r}. Chỉ nhận 'B1' hoặc 'B2'."
    )
