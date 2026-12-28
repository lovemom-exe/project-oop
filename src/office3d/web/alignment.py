"""Phân hệ A: ước lượng góc hướng phòng chữ nhật quanh trục Z (mẫu thiết kế Strategy).

Cài đặt hai thuật toán độc lập về bản chất (chỉ dùng Python, NumPy và `office3d.core`):
- `A1` (`CoarseToFineBoxAligner`): quét góc từ thô đến tinh có xét chu kỳ 90° nhằm cực tiểu hoá
  diện tích hộp bao hình chiếu XY đã cắt biên ngoại lai.
- `A2` (`WallPairVotingAligner`): lấy mẫu có seed các cặp điểm trên dải tường, loại cặp trùng/ngắn,
  bỏ phiếu hướng modulo 90° rồi chấm điểm hỗ trợ trên 4 dải tường trực giao.
"""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

import numpy as np

from office3d.core import rotation_z
from office3d.web.errors import ExperimentError

HALF_PI = math.pi / 2.0
MIN_TOTAL_POINTS = 16
MIN_WALL_BAND_POINTS = 16
MIN_ROOM_HEIGHT_M = 1.0
MAX_ROOM_HEIGHT_M = 30.0
MIN_HORIZONTAL_SPAN_M = 0.5
MAX_HORIZONTAL_SPAN_M = 250.0
MIN_ORTHOGONAL_SPREAD_M = 0.25


class AlignmentError(ExperimentError):
    """Lỗi miền cơ sở của phân hệ căn trục phòng A."""


class AlignmentConfigError(AlignmentError):
    """Tham số cấu hình thuật toán căn trục không hợp lệ."""


class AlignmentInputError(AlignmentError):
    """Đám mây điểm đầu vào rỗng, không hữu hạn hoặc suy biến hình học."""


class AlignmentConvergenceError(AlignmentError):
    """Thuật toán không tìm được nghiệm hướng tường đủ độ tin cậy."""


@dataclass(frozen=True)
class AlignmentResult:
    """DTO bất biến chứa kết quả căn trục và đám mây điểm đã xoay ngược về hệ trục phòng."""

    method: str
    theta_rad: float
    cost: float
    iterations: int
    aligned_points: np.ndarray


def normalize_theta_rad(theta_rad: float) -> float:
    """Chuẩn hoá góc hướng (radian) vào nửa khoảng chu kỳ `[0, π/2)`."""
    if not math.isfinite(theta_rad):
        raise AlignmentConfigError("Góc theta_rad phải là số thực hữu hạn.")
    wrapped = float(theta_rad) % HALF_PI
    if wrapped >= HALF_PI - 1e-12:
        return 0.0
    return wrapped


def angle_error_rad(estimated_rad: float, truth_rad: float) -> float:
    """Sai số góc theo chu kỳ 90°: `min(d, π/2 - d)` với `d = |a - b| mod (π/2)`."""
    diff = abs(float(estimated_rad) - float(truth_rad)) % HALF_PI
    return float(min(diff, HALF_PI - diff))


def angle_error_deg(estimated_rad: float, truth_deg: float) -> float:
    """Sai số góc tính bằng độ theo chu kỳ 90°."""
    return math.degrees(angle_error_rad(estimated_rad, math.radians(truth_deg)))


def _validate_common_params(seed: int, step_deg: float) -> tuple[int, float]:
    if isinstance(seed, bool) or not isinstance(seed, int | np.integer):
        raise AlignmentConfigError("Tham số seed phải là số nguyên.")
    if isinstance(step_deg, bool) or not isinstance(step_deg, int | float | np.number):
        raise AlignmentConfigError("Tham số step_deg phải là số thực dương.")
    step_val = float(step_deg)
    if not math.isfinite(step_val) or step_val <= 0.0 or step_val > 45.0:
        raise AlignmentConfigError("Bước góc step_deg phải hữu hạn và nằm trong (0, 45] độ.")
    return int(seed), step_val


def _check_non_collinear_xy(xy: np.ndarray, label: str) -> None:
    """Kiểm tra điểm XY không suy biến thành một điểm hay một đường thẳng duy nhất (O(N))."""
    anchor = xy[0]
    deltas = xy - anchor
    dist_sq = deltas[:, 0] ** 2 + deltas[:, 1] ** 2
    far_idx = int(np.argmax(dist_sq))
    max_dist = math.sqrt(float(dist_sq[far_idx]))
    if max_dist < MIN_HORIZONTAL_SPAN_M:
        raise AlignmentInputError(f"Kích thước ngang của {label} quá nhỏ (< 0.5 m).")
    ux = float(deltas[far_idx, 0]) / max_dist
    uy = float(deltas[far_idx, 1]) / max_dist
    perp_dist = np.abs(deltas[:, 0] * (-uy) + deltas[:, 1] * ux)
    if float(np.max(perp_dist)) < MIN_ORTHOGONAL_SPREAD_M:
        raise AlignmentInputError(f"Hình chiếu XY của {label} suy biến thẳng hàng.")


def extract_wall_band_xy(points: np.ndarray) -> np.ndarray:
    """Kiểm tra phòng vệ mảng `(N, 3)` và trích hình chiếu XY của dải tường giữa theo trục Z.

    Không sửa đổi mảng đầu vào của bên gọi.
    """
    if not isinstance(points, np.ndarray):
        raise AlignmentInputError("Đầu vào points phải là numpy.ndarray.")
    if points.dtype == np.bool_ or not np.issubdtype(points.dtype, np.number):
        raise AlignmentInputError("Đầu vào points phải chứa kiểu số thực hoặc số nguyên.")
    if points.ndim != 2 or points.shape[1] != 3:
        raise AlignmentInputError("Đám mây điểm phải có kích thước mảng 2 chiều (N, 3).")
    if len(points) == 0:
        raise AlignmentInputError("Đám mây điểm rỗng.")
    if len(points) < MIN_TOTAL_POINTS:
        raise AlignmentInputError("Số lượng điểm quá ít để ước lượng hướng phòng.")

    xyz = np.asarray(points, dtype=np.float64)
    if not np.isfinite(xyz).all():
        raise AlignmentInputError("Đám mây điểm chứa giá trị NaN hoặc Inf không hữu hạn.")

    mins = xyz.min(axis=0)
    maxs = xyz.max(axis=0)
    spans = maxs - mins
    z_span = float(spans[2])
    if z_span < 1e-3:
        raise AlignmentInputError("Đám mây điểm phẳng hoàn toàn theo trục Z.")
    if z_span < MIN_ROOM_HEIGHT_M or z_span > MAX_ROOM_HEIGHT_M:
        raise AlignmentInputError("Chiều cao theo trục Z nằm ngoài phạm vi phòng hợp lệ.")
    if float(max(spans[0], spans[1])) > MAX_HORIZONTAL_SPAN_M:
        raise AlignmentInputError("Kích thước ngang của đám mây điểm vượt ngưỡng hợp lệ.")

    _check_non_collinear_xy(xyz[:, :2], "đám mây điểm")

    # Lọc dải giữa [20%, 80%] theo phân vị Z để loại mặt sàn và mặt trần
    z_vals = xyz[:, 2]
    z_lo = float(np.percentile(z_vals, 2.0))
    z_hi = float(np.percentile(z_vals, 98.0))
    if z_hi - z_lo < 0.5:
        z_lo, z_hi = float(mins[2]), float(maxs[2])
    band_low = z_lo + 0.20 * (z_hi - z_lo)
    band_high = z_lo + 0.80 * (z_hi - z_lo)
    mask = (z_vals >= band_low) & (z_vals <= band_high)
    wall_xy = np.array(xyz[mask, :2], dtype=np.float64, copy=True)

    if len(wall_xy) < MIN_WALL_BAND_POINTS:
        raise AlignmentInputError("Dải giữa theo trục Z không có đủ điểm tường.")
    _check_non_collinear_xy(wall_xy, "dải tường giữa")
    return wall_xy


class RoomAligner(ABC):
    """Giao diện chiến lược (Strategy) cho các bộ ước lượng hướng phòng quanh trục Z."""

    method: str = "base"

    @abstractmethod
    def steps(self, points: np.ndarray) -> Iterator[dict[str, Any]]:
        """Trả iterator thực hiện từng bước thật, yield `{k, theta_rad, cost, done}`."""

    def align(self, points: np.ndarray) -> AlignmentResult:
        """Chạy đến bước cuối và trả DTO `AlignmentResult` kèm đám mây đã xoay ngược."""
        last_step: dict[str, Any] | None = None
        for step in self.steps(points):
            last_step = step
        if last_step is None or not last_step.get("done", False):
            raise AlignmentConvergenceError("Bộ căn trục kết thúc nhưng chưa có bước hoàn tất.")
        theta_rad = float(last_step["theta_rad"])
        src = np.array(points, dtype=np.float64, copy=True)
        aligned = src @ rotation_z(-theta_rad).T
        return AlignmentResult(
            method=self.method,
            theta_rad=theta_rad,
            cost=float(last_step["cost"]),
            iterations=int(last_step["k"]),
            aligned_points=aligned,
        )


class CoarseToFineBoxAligner(RoomAligner):
    """Chiến lược A1: quét góc thô–tinh có xét chu kỳ 90° nhằm tối thiểu diện tích hộp bao XY."""

    method = "A1"

    def __init__(self, *, seed: int = 42, step_deg: float = 1.0, trim_quantile: float = 0.02):
        self.seed, self.step_deg = _validate_common_params(seed, step_deg)
        if not 0.0 <= trim_quantile < 0.15:
            raise AlignmentConfigError("trim_quantile phải nằm trong nửa khoảng [0.0, 0.15).")
        self.trim_quantile = float(trim_quantile)

    def _rotated_box_area(self, wall_xy: np.ndarray, theta_rad: float) -> float:
        """Tính diện tích hộp bao XY khi xoay ngược đám mây tường một góc `-theta_rad`."""
        cos_t = math.cos(theta_rad)
        sin_t = math.sin(theta_rad)
        # Xoay ngược (-theta_rad): u = x cos(t) + y sin(t), v = -x sin(t) + y cos(t)
        u = wall_xy[:, 0] * cos_t + wall_xy[:, 1] * sin_t
        v = -wall_xy[:, 0] * sin_t + wall_xy[:, 1] * cos_t
        if self.trim_quantile > 0.0 and len(u) >= 50:
            q_lo = self.trim_quantile
            q_hi = 1.0 - self.trim_quantile
            u_min, u_max = np.quantile(u, [q_lo, q_hi])
            v_min, v_max = np.quantile(v, [q_lo, q_hi])
        else:
            u_min, u_max = float(np.min(u)), float(np.max(u))
            v_min, v_max = float(np.min(v)), float(np.max(v))
        width = max(1e-9, float(u_max - u_min))
        depth = max(1e-9, float(v_max - v_min))
        return width * depth

    def steps(self, points: np.ndarray) -> Iterator[dict[str, Any]]:
        wall_xy = extract_wall_band_xy(points)
        fine_deg = self.step_deg
        coarse_deg = min(15.0, max(fine_deg, 4.0 * fine_deg))
        sub_deg = fine_deg * 0.25

        # Chuẩn bị lịch quét 3 tầng: Thô toàn miền [0, 90°) -> Tinh theo step_deg -> Vi tinh chu kỳ
        n_coarse = max(2, round(90.0 / coarse_deg))
        coarse_step_actual = 90.0 / float(n_coarse)
        coarse_angles = [
            normalize_theta_rad(math.radians(i * coarse_step_actual)) for i in range(n_coarse)
        ]

        def _generate() -> Iterator[dict[str, Any]]:
            evaluated_keys: set[int] = set()
            best_theta = 0.0
            best_cost = math.inf
            step_idx = 0

            def _consider(theta_cand: float) -> tuple[float, float]:
                nonlocal best_theta, best_cost
                norm_t = normalize_theta_rad(theta_cand)
                area = self._rotated_box_area(wall_xy, norm_t)
                # Phá hoà tất định: ưu tiên góc chuẩn hoá nhỏ hơn khi diện tích chênh <= 1e-12
                if area < best_cost - 1e-12 or (
                    abs(area - best_cost) <= 1e-12 and norm_t < best_theta
                ):
                    best_cost = area
                    best_theta = norm_t
                return best_theta, best_cost

            # Tầng 1: Quét thô trên vòng tròn chu kỳ [0, π/2)
            for cand in coarse_angles:
                key = round(cand * 1e9)
                evaluated_keys.add(key)
                _consider(cand)
                step_idx += 1
                yield {
                    "k": step_idx,
                    "theta_rad": float(best_theta),
                    "cost": float(best_cost),
                    "done": False,
                }

            # Tầng 2: Quét tinh quanh nghiệm thô tốt nhất (có bọc chu kỳ qua biên 0° ≡ 90°)
            center_deg = math.degrees(best_theta)
            half_count = max(1, math.ceil(coarse_step_actual / fine_deg))
            stage2_cands: list[float] = []
            for offset_i in range(-half_count, half_count + 1):
                cand = normalize_theta_rad(math.radians(center_deg + offset_i * fine_deg))
                key = round(cand * 1e9)
                if key not in evaluated_keys:
                    evaluated_keys.add(key)
                    stage2_cands.append(cand)

            for cand in stage2_cands:
                _consider(cand)
                step_idx += 1
                yield {
                    "k": step_idx,
                    "theta_rad": float(best_theta),
                    "cost": float(best_cost),
                    "done": False,
                }

            # Tầng 3: Tinh chỉnh cục bộ quanh cực tiểu tầng 2 (xét đối xứng hai phía biên 0° và 90°)
            center2_deg = math.degrees(best_theta)
            stage3_cands: list[float] = []
            for offset_i in range(-4, 5):
                cand = normalize_theta_rad(math.radians(center2_deg + offset_i * sub_deg))
                key = round(cand * 1e9)
                if key not in evaluated_keys:
                    evaluated_keys.add(key)
                    stage3_cands.append(cand)

            if not stage3_cands:
                # Dự phòng khi step_deg rất lớn khiến lưới con trùng điểm đã xét
                fallback = normalize_theta_rad(best_theta + math.radians(sub_deg * 0.5))
                stage3_cands.append(fallback)

            last_idx = len(stage3_cands) - 1
            for idx, cand in enumerate(stage3_cands):
                _consider(cand)
                step_idx += 1
                yield {
                    "k": step_idx,
                    "theta_rad": float(best_theta),
                    "cost": float(best_cost),
                    "done": idx == last_idx,
                }

        return _generate()


class WallPairVotingAligner(RoomAligner):
    """Chiến lược A2: lấy cặp điểm tường, bỏ phiếu hướng mod 90° và chấm điểm hỗ trợ 4 mặt tường."""

    method = "A2"

    def __init__(
        self,
        *,
        seed: int = 42,
        step_deg: float = 1.0,
        max_pair_trials: int = 16_000,
        min_pair_dist_m: float = 0.35,
        max_pair_dist_m: float = 3.20,
        wall_band_tol_m: float = 0.045,
        min_support_ratio: float = 0.28,
        max_candidates: int = 24,
    ):
        self.seed, self.step_deg = _validate_common_params(seed, step_deg)
        if max_pair_trials < 64 or max_candidates < 1:
            raise AlignmentConfigError("Giới hạn vòng lặp của A2 phải dương.")
        self.max_pair_trials = int(max_pair_trials)
        self.min_pair_dist_m = float(min_pair_dist_m)
        self.max_pair_dist_m = float(max_pair_dist_m)
        self.wall_band_tol_m = float(wall_band_tol_m)
        self.min_support_ratio = float(min_support_ratio)
        self.max_candidates = int(max_candidates)

    def _vote_candidate_angles(self, wall_xy: np.ndarray) -> list[float]:
        """Bước 1-2 của A2: lấy cặp điểm có seed, lọc cặp trùng/quá ngắn và bỏ phiếu modulo 90°."""
        rng = np.random.default_rng(self.seed)
        m = len(wall_xy)
        idx_a = rng.integers(0, m, size=self.max_pair_trials)
        idx_b = rng.integers(0, m, size=self.max_pair_trials)

        non_dup = idx_a != idx_b
        idx_a, idx_b = idx_a[non_dup], idx_b[non_dup]
        deltas = wall_xy[idx_b] - wall_xy[idx_a]
        lengths = np.hypot(deltas[:, 0], deltas[:, 1])

        valid = (lengths >= self.min_pair_dist_m) & (lengths <= self.max_pair_dist_m)
        if int(np.count_nonzero(valid)) < 16:
            raise AlignmentConvergenceError(
                "Không lấy mẫu được đủ cặp điểm tường hợp lệ (quá nhiều cặp trùng hoặc quá ngắn)."
            )

        v_deltas = deltas[valid]
        v_lengths = lengths[valid]
        raw_angles = np.mod(np.arctan2(v_deltas[:, 1], v_deltas[:, 0]), HALF_PI)

        bin_deg = min(1.0, max(0.25, self.step_deg * 0.5))
        num_bins = max(36, round(90.0 / bin_deg))
        bin_width = HALF_PI / float(num_bins)
        bin_indices = np.clip((raw_angles / bin_width).astype(np.int64), 0, num_bins - 1)
        hist = np.bincount(bin_indices, weights=v_lengths, minlength=num_bins).astype(np.float64)

        # Làm mượt tuần hoàn qua biên 0° ≡ 90° để không tách đôi đỉnh nằm sát 0° hoặc 90°
        smooth = 0.25 * np.roll(hist, 1) + 0.50 * hist + 0.25 * np.roll(hist, -1)
        if float(np.max(smooth)) <= 0.0:
            raise AlignmentConvergenceError("Biểu đồ bỏ phiếu hướng modulo 90° không có cực đại.")

        peaks: list[tuple[float, int]] = []
        for b in range(num_bins):
            prev_v = smooth[(b - 1) % num_bins]
            curr_v = smooth[b]
            next_v = smooth[(b + 1) % num_bins]
            if curr_v >= prev_v and curr_v >= next_v and curr_v > 0.0:
                peaks.append((float(curr_v), b))
        peaks.sort(key=lambda item: (-item[0], item[1]))

        candidates: list[float] = []
        seen_keys: set[int] = set()
        top_peaks = peaks[:4]
        sub_offsets = (0.0, -0.5, 0.5, -0.25, 0.25, -0.125, 0.125)
        for offset in sub_offsets:
            for _, bin_idx in top_peaks:
                center = (bin_idx + 0.5 + offset) * bin_width
                norm_c = normalize_theta_rad(center)
                key = round(norm_c * 1e9)
                if key not in seen_keys:
                    seen_keys.add(key)
                    candidates.append(norm_c)
                    if len(candidates) >= self.max_candidates:
                        return candidates
        return candidates

    @staticmethod
    def _estimate_axis_walls_1d(coords: np.ndarray, bin_size: float = 0.04) -> tuple[float, float]:
        """Tìm toạ độ 2 dải tường đối diện trên một trục bằng đỉnh mật độ ở nửa trái và nửa phải."""
        c_lo = float(np.percentile(coords, 1.0))
        c_hi = float(np.percentile(coords, 99.0))
        span = max(0.2, c_hi - c_lo)
        n_bins = max(12, min(400, round(span / bin_size)))
        edges = np.linspace(c_lo - bin_size, c_hi + bin_size, n_bins + 1)
        counts, _ = np.histogram(coords, bins=edges)
        mid_bin = max(1, min(n_bins - 1, n_bins // 2))

        left_idx = int(np.argmax(counts[:mid_bin]))
        right_idx = mid_bin + int(np.argmax(counts[mid_bin:]))
        left_center = 0.5 * float(edges[left_idx] + edges[left_idx + 1])
        right_center = 0.5 * float(edges[right_idx] + edges[right_idx + 1])

        left_inliers = coords[np.abs(coords - left_center) <= bin_size * 1.5]
        right_inliers = coords[np.abs(coords - right_center) <= bin_size * 1.5]
        w_left = float(np.mean(left_inliers)) if len(left_inliers) > 0 else left_center
        w_right = float(np.mean(right_inliers)) if len(right_inliers) > 0 else right_center
        return w_left, w_right

    def _wall_support_cost(self, wall_xy: np.ndarray, theta_rad: float) -> tuple[float, float]:
        """Đếm tỷ lệ điểm thuộc 4 dải tường trực giao và trả về `(support_ratio, cost)`."""
        cos_t = math.cos(theta_rad)
        sin_t = math.sin(theta_rad)
        u = wall_xy[:, 0] * cos_t + wall_xy[:, 1] * sin_t
        v = -wall_xy[:, 0] * sin_t + wall_xy[:, 1] * cos_t

        u_left, u_right = self._estimate_axis_walls_1d(u, bin_size=self.wall_band_tol_m)
        v_bot, v_top = self._estimate_axis_walls_1d(v, bin_size=self.wall_band_tol_m)
        if (u_right - u_left) < MIN_HORIZONTAL_SPAN_M or (v_top - v_bot) < MIN_HORIZONTAL_SPAN_M:
            return 0.0, 1.0

        dist_u = np.minimum(np.abs(u - u_left), np.abs(u - u_right))
        dist_v = np.minimum(np.abs(v - v_bot), np.abs(v - v_top))
        nearest_wall_dist = np.minimum(dist_u, dist_v)

        inliers = nearest_wall_dist <= self.wall_band_tol_m
        support_count = int(np.count_nonzero(inliers))
        support_ratio = support_count / float(len(wall_xy))
        if support_count == 0:
            return 0.0, 1.0

        mean_residual = float(np.mean(nearest_wall_dist[inliers]))
        # cost càng thấp khi số điểm hỗ trợ tường càng cao và độ lệch tới mặt tường càng nhỏ
        cost = (1.0 - support_ratio) + 0.10 * (mean_residual / self.wall_band_tol_m)
        return support_ratio, float(cost)

    def steps(self, points: np.ndarray) -> Iterator[dict[str, Any]]:
        wall_xy = extract_wall_band_xy(points)
        candidates = self._vote_candidate_angles(wall_xy)
        if not candidates:
            raise AlignmentConvergenceError(
                "Không trích được góc ứng viên nào từ biểu đồ bỏ phiếu."
            )

        def _generate() -> Iterator[dict[str, Any]]:
            best_theta = candidates[0]
            best_cost = math.inf
            best_support = 0.0
            last_idx = len(candidates) - 1

            for idx, cand in enumerate(candidates):
                # Breakpoint bảo vệ: quan sát `idx`, `cand`, `support_ratio`, `cost`
                support_ratio, cost = self._wall_support_cost(wall_xy, cand)
                if cost < best_cost - 1e-12 or (
                    abs(cost - best_cost) <= 1e-12 and cand < best_theta
                ):
                    best_cost = cost
                    best_theta = cand
                    best_support = max(best_support, support_ratio)
                else:
                    best_support = max(best_support, support_ratio)

                is_last = idx == last_idx
                if is_last and best_support < self.min_support_ratio:
                    raise AlignmentConvergenceError(
                        "Không có hướng ứng viên nào đạt đủ số điểm hỗ trợ trên 4 mặt tường."
                    )
                yield {
                    "k": idx + 1,
                    "theta_rad": float(best_theta),
                    "cost": float(best_cost),
                    "done": is_last,
                }

        return _generate()


class WallDistanceMetric(ABC):
    """Giao diện chiến lược chấm sai số khoảng cách từ điểm tường đã căn tới 4 biên."""

    name: str = "base"

    @abstractmethod
    def score(self, aligned_points: np.ndarray, bounds_m: list[float] | tuple[float, ...]) -> float:
        """Trả sai số không âm (mét) trên dải điểm tường giữa."""


class MaeWallDistanceMetric(WallDistanceMetric):
    """Thước đo sai số tuyệt đối trung bình (MAE) từ điểm dải tường tới cạnh gần nhất."""

    name = "mae_wall_m"

    def score(self, aligned_points: np.ndarray, bounds_m: list[float] | tuple[float, ...]) -> float:
        if len(bounds_m) != 4:
            raise AlignmentConfigError("bounds_m phải gồm đúng 4 giá trị [xmin, xmax, ymin, ymax].")
        xmin, xmax, ymin, ymax = (float(v) for v in bounds_m)
        if not all(math.isfinite(v) for v in (xmin, xmax, ymin, ymax)):
            raise AlignmentConfigError("bounds_m phải chứa các số thực hữu hạn.")
        if xmax <= xmin or ymax <= ymin:
            raise AlignmentConfigError("bounds_m không hợp lệ (xmax <= xmin hoặc ymax <= ymin).")
        wall_xy = extract_wall_band_xy(aligned_points)
        dx = np.minimum(np.abs(wall_xy[:, 0] - xmin), np.abs(wall_xy[:, 0] - xmax))
        dy = np.minimum(np.abs(wall_xy[:, 1] - ymin), np.abs(wall_xy[:, 1] - ymax))
        return float(np.mean(np.minimum(dx, dy)))


AlignerFactory = Callable[..., RoomAligner]

ALIGNER_REGISTRY: dict[str, AlignerFactory] = {
    "A1": lambda *, seed, step_deg: CoarseToFineBoxAligner(seed=seed, step_deg=step_deg),
    "A2": lambda *, seed, step_deg: WallPairVotingAligner(seed=seed, step_deg=step_deg),
}


def register_aligner(method: str, factory: AlignerFactory) -> None:
    """Đăng ký thêm chiến lược căn trục tại điểm lắp ráp theo nguyên lý Đóng–Mở (OCP)."""
    if not isinstance(method, str) or not method.strip():
        raise AlignmentConfigError("Tên phương pháp đăng ký không được rỗng.")
    if not callable(factory):
        raise AlignmentConfigError("factory đăng ký phải là hàm hoặc lớp khả gọi.")
    ALIGNER_REGISTRY[method.strip()] = factory


def make_aligner(method: str, *, seed: int = 42, step_deg: float = 1.0) -> RoomAligner:
    """Khởi tạo bộ căn trục theo mã phương pháp (`"A1"` hoặc `"A2"`) đúng hợp đồng A → B."""
    seed_int, step_val = _validate_common_params(seed, step_deg)
    if not isinstance(method, str) or method not in ALIGNER_REGISTRY:
        supported = ", ".join(sorted(ALIGNER_REGISTRY))
        raise AlignmentConfigError(
            f"Phương pháp căn trục '{method}' không được hỗ trợ (chỉ nhận: {supported})."
        )
    return ALIGNER_REGISTRY[method](seed=seed_int, step_deg=step_val)
