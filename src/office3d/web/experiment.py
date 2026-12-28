"""Điều phối thí nghiệm A × B theo DI, Observer và bước chạy thật bằng iterator.

Chỉ dùng thư viện chuẩn, NumPy, `office3d.core` và `office3d.web.walls`.
Không import trực tiếp module của Chính trong thân thuật toán hay runner; chỉ dò tại điểm
lắp ráp duy nhất `probe_subsystem_a()` để khi thiếu A, Office3D và test B vẫn chạy bình thường.
"""

from __future__ import annotations

import copy
import csv
import importlib
import io
import math
import threading
import time
import uuid
from abc import ABC, abstractmethod
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field

import numpy as np

from office3d.core import rotation_z
from office3d.web.errors import ExperimentError
from office3d.web.walls import make_wall_estimator

SUPPORTED_PRESETS = ("P01", "P02", "P03", "P04", "P05", "P06")
SUPPORTED_A = ("A1", "A2")
SUPPORTED_B = ("B1", "B2")
TERMINAL_STATES = frozenset({"completed", "not_converged", "failed", "cancelled"})
MAX_EXPERIMENT_N = 100_000
MIN_EXPERIMENT_N = 100
MAX_EXPERIMENT_ITER = 500
MAX_STORED_SESSIONS = 32
PREVIEW_POINTS_LIMIT = 2000

CSV_COLUMNS = (
    "preset",
    "n",
    "seed",
    "a",
    "b",
    "angle_error_deg",
    "width_m",
    "depth_m",
    "edge_long_error_pct",
    "edge_short_error_pct",
    "max_edge_error_pct",
    "area_m2",
    "area_error_pct",
    "elapsed_ms",
    "iterations_a",
    "iterations_b",
    "iterations",
    "delta_m",
    "status",
)

AlignerFactory = Callable[..., object]
WallFactory = Callable[..., object]
CaseProvider = Callable[..., tuple[np.ndarray, dict]]


class SubsystemUnavailableError(RuntimeError):
    """Báo khi phân hệ A (alignment/presets) chưa được lắp ghép."""


def _finite_or_none(value: object) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    num = float(value)
    return num if math.isfinite(num) else None


def _require_finite(value: float, label: str) -> float:
    num = float(value)
    if not math.isfinite(num):
        raise ExperimentError(f"Giá trị {label} không hữu hạn.")
    return num


def _normalize_half_pi(rad: float) -> float:
    quarter_turn = math.pi / 2.0
    return float(rad) % quarter_turn


def angle_error_deg(estimated_rad: float, truth_deg: float) -> float:
    """Góc lệch modulo 90° theo hợp đồng: min(d, pi/2 - d) với d = |a - b| mod (pi/2)."""
    quarter_turn = math.pi / 2.0
    a = _normalize_half_pi(estimated_rad)
    b = _normalize_half_pi(math.radians(truth_deg))
    d = abs(a - b) % quarter_turn
    return math.degrees(min(d, quarter_turn - d))


def validate_config(raw: dict) -> dict:
    """Kiểm tra và chuẩn hoá cấu hình thí nghiệm JSON v1."""
    if not isinstance(raw, dict):
        raise ExperimentError("Cấu hình thí nghiệm phải là đối tượng JSON.")
    version = raw.get("version", 1)
    if isinstance(version, bool) or version != 1:
        raise ExperimentError("Cấu hình thí nghiệm chỉ hỗ trợ version = 1.")
    preset = raw.get("preset", "P01")
    if preset not in SUPPORTED_PRESETS:
        raise ExperimentError(f"Preset không hợp lệ: {preset!r}. Chọn P01..P06.")
    n = raw.get("n", 20000)
    if (
        isinstance(n, bool)
        or not isinstance(n, int)
        or not (MIN_EXPERIMENT_N <= n <= MAX_EXPERIMENT_N)
    ):
        raise ExperimentError(
            f"Số điểm n phải là số nguyên trong [{MIN_EXPERIMENT_N}, {MAX_EXPERIMENT_N}]."
        )
    seed = raw.get("seed", 42)
    if isinstance(seed, bool) or not isinstance(seed, int) or not (0 <= seed <= 2**31 - 1):
        raise ExperimentError("seed phải là số nguyên không âm (<= 2^31 - 1).")
    a = raw.get("a", "A1")
    if a not in SUPPORTED_A:
        raise ExperimentError(f"Phương pháp A không hợp lệ: {a!r}. Chọn A1 hoặc A2.")
    b = raw.get("b", "B1")
    if b not in SUPPORTED_B:
        raise ExperimentError(f"Phương pháp B không hợp lệ: {b!r}. Chọn B1 hoặc B2.")
    step_deg = raw.get("step_deg", 1.0)
    if isinstance(step_deg, bool) or not isinstance(step_deg, (int, float)):
        raise ExperimentError("step_deg phải là số thực hữu hạn.")
    step_deg = float(step_deg)
    if not math.isfinite(step_deg) or not (0.05 <= step_deg <= 45.0):
        raise ExperimentError("step_deg phải nằm trong [0.05, 45.0] độ.")
    epsilon_m = raw.get("epsilon_m", 0.001)
    if isinstance(epsilon_m, bool) or not isinstance(epsilon_m, (int, float)):
        raise ExperimentError("epsilon_m phải là số thực hữu hạn dương.")
    epsilon_m = float(epsilon_m)
    if not math.isfinite(epsilon_m) or not (0.0 < epsilon_m <= 1.0):
        raise ExperimentError("epsilon_m phải nằm trong (0, 1] mét.")
    max_iter = raw.get("max_iter", 50)
    if (
        isinstance(max_iter, bool)
        or not isinstance(max_iter, int)
        or not (1 <= max_iter <= MAX_EXPERIMENT_ITER)
    ):
        raise ExperimentError(f"max_iter phải là số nguyên trong [1, {MAX_EXPERIMENT_ITER}].")
    return {
        "version": 1,
        "preset": preset,
        "n": n,
        "seed": seed,
        "a": a,
        "b": b,
        "step_deg": step_deg,
        "epsilon_m": epsilon_m,
        "max_iter": max_iter,
    }


# --- Pattern DI: ErrorMetric ---


class ErrorMetric(ABC):
    """Chiến lược chấm sai số tách biệt khỏi solver; nhận truth sau khi solver chạy xong."""

    name: str

    @abstractmethod
    def compute(self, result: dict, truth: dict) -> dict:
        """Tính các chỉ số sai số hữu hạn từ kết quả solver và đáp án."""


class RoomAreaMetric(ErrorMetric):
    """Chỉ số diện tích và góc lệch chuẩn hoá theo hợp đồng."""

    name = "room_area"

    def compute(self, result: dict, truth: dict) -> dict:
        xmin, xmax, ymin, ymax = result["bounds_m"]
        width = abs(float(xmax) - float(xmin))
        depth = abs(float(ymax) - float(ymin))
        area = width * depth
        truth_area = float(truth["area_m2"])
        if not math.isfinite(truth_area) or truth_area <= 0:
            raise ExperimentError("Diện tích đáp án không hợp lệ.")
        area_err_pct = 100.0 * abs(area - truth_area) / truth_area
        return {
            "width_m": _require_finite(width, "width_m"),
            "depth_m": _require_finite(depth, "depth_m"),
            "area_m2": _require_finite(area, "area_m2"),
            "area_error_pct": _require_finite(area_err_pct, "area_error_pct"),
            "angle_error_deg": _require_finite(
                angle_error_deg(result["theta_rad"], float(truth["rotation_deg"])),
                "angle_error_deg",
            ),
        }


class EdgeErrorMetric(ErrorMetric):
    """Chỉ số sai số từng cạnh sau khi sắp thứ tự (cạnh dài, cạnh ngắn)."""

    name = "edge_error"

    def compute(self, result: dict, truth: dict) -> dict:
        xmin, xmax, ymin, ymax = result["bounds_m"]
        est_long, est_short = sorted([abs(xmax - xmin), abs(ymax - ymin)], reverse=True)
        true_long, true_short = sorted(
            [float(truth["width_m"]), float(truth["depth_m"])], reverse=True
        )
        if true_long <= 0 or true_short <= 0:
            raise ExperimentError("Kích thước đáp án phải dương.")
        err_long_m = abs(est_long - true_long)
        err_short_m = abs(est_short - true_short)
        err_long_pct = 100.0 * err_long_m / true_long
        err_short_pct = 100.0 * err_short_m / true_short
        return {
            "edge_long_m": _require_finite(est_long, "edge_long_m"),
            "edge_short_m": _require_finite(est_short, "edge_short_m"),
            "edge_long_error_m": _require_finite(err_long_m, "edge_long_error_m"),
            "edge_short_error_m": _require_finite(err_short_m, "edge_short_error_m"),
            "edge_long_error_pct": _require_finite(err_long_pct, "edge_long_error_pct"),
            "edge_short_error_pct": _require_finite(err_short_pct, "edge_short_error_pct"),
            "max_edge_error_pct": _require_finite(
                max(err_long_pct, err_short_pct), "max_edge_error_pct"
            ),
        }


def default_metrics() -> list[ErrorMetric]:
    return [RoomAreaMetric(), EdgeErrorMetric()]


# --- Pattern Observer ---


class ExperimentObserver(ABC):
    """Nhận sự kiện tiến độ của cả phân hệ A, phân hệ B và phiên thí nghiệm."""

    @abstractmethod
    def on_event(self, event: dict) -> None:
        """Xử lý sự kiện từ ExperimentRunner hoặc ExperimentSession."""


def _validate_a_step(raw: object, expected_k: int) -> dict:
    if not isinstance(raw, dict):
        raise ExperimentError("Bước của phân hệ A phải là dict.")
    k = raw.get("k")
    if isinstance(k, bool) or k != expected_k:
        raise ExperimentError(f"Chỉ số bước A không hợp lệ: nhận {k!r}, mong đợi {expected_k}.")
    theta_rad = _require_finite(raw["theta_rad"], "theta_rad")
    cost = _require_finite(raw["cost"], "cost")
    done = bool(raw.get("done", False))
    return {"k": k, "theta_rad": theta_rad, "cost": cost, "done": done}


def _validate_b_step(raw: object, expected_k: int) -> dict:
    if not isinstance(raw, dict):
        raise ExperimentError("Bước của phân hệ B phải là dict.")
    k = raw.get("k")
    if isinstance(k, bool) or k != expected_k:
        raise ExperimentError(f"Chỉ số bước B không hợp lệ: nhận {k!r}, mong đợi {expected_k}.")
    bounds = raw.get("bounds_m")
    if not isinstance(bounds, (list, tuple)) or len(bounds) != 4:
        raise ExperimentError("bounds_m của phân hệ B phải có đúng 4 phần tử.")
    clean_bounds = [_require_finite(v, "bounds_m") for v in bounds]
    delta = _finite_or_none(raw.get("delta_m"))
    if raw.get("delta_m") is not None and delta is None:
        raise ExperimentError("delta_m của phân hệ B không hữu hạn.")
    done = bool(raw.get("done", False))
    step: dict = {"k": k, "bounds_m": clean_bounds, "delta_m": delta, "done": done}
    if "converged" in raw:
        step["converged"] = bool(raw["converged"])
    return step


def _subsample_xy(
    points: np.ndarray, seed: int, limit: int = PREVIEW_POINTS_LIMIT
) -> list[list[float]]:
    if len(points) <= limit:
        chosen = points[:, :2]
    else:
        rng = np.random.default_rng(seed)
        idx = rng.choice(len(points), size=limit, replace=False)
        chosen = points[idx, :2]
    return [[round(float(x), 4), round(float(y), 4)] for x, y in chosen]


def _align_points(points: np.ndarray, theta_rad: float) -> np.ndarray:
    """Giữ bản sao điểm gốc và xoay bằng rotation_z(-theta_rad).T."""
    return np.ascontiguousarray(points.copy() @ rotation_z(-float(theta_rad)).T, dtype=np.float64)


def _bounds_to_display_polygon(
    bounds_m: Sequence[float], theta_rad: float, ref_theta_rad: float
) -> list[list[float]]:
    """Chiếu 4 góc của bounds_m từ hệ góc theta_rad sang hệ hiển thị ref_theta_rad.

    Bảo toàn vị trí tuyệt đối kể cả khi phòng tịnh tiến khỏi gốc vì cả preview và
    các góc đều quay quanh cùng gốc thế giới. Không làm thay đổi bounds_m hay metrics.
    """
    xmin, xmax, ymin, ymax = (float(v) for v in bounds_m)
    corners = np.array(
        [
            [xmin, ymin, 0.0],
            [xmax, ymin, 0.0],
            [xmax, ymax, 0.0],
            [xmin, ymax, 0.0],
        ],
        dtype=np.float64,
    )
    delta = float(theta_rad) - float(ref_theta_rad)
    projected = corners @ rotation_z(delta).T
    return [[round(float(x), 6), round(float(y), 6)] for x, y in projected[:, :2]]


def comparable_record(record: dict) -> dict:
    """Loại bỏ thời gian và mã phiên khi so tính tái lập giữa hai lần chạy cùng seed."""
    ignored = {"elapsed_ms", "session_id", "created_at", "preview_xy"}
    return {key: value for key, value in record.items() if key not in ignored}


def records_to_csv(records: Sequence[dict]) -> str:
    """Xuất danh sách kết quả thí nghiệm thành chuỗi CSV hữu hạn."""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=CSV_COLUMNS, extrasaction="ignore")
    writer.writeheader()
    for row in records:
        clean = {}
        for col in CSV_COLUMNS:
            val = row.get(col)
            if isinstance(val, float) and not math.isfinite(val):
                clean[col] = ""
            elif val is None:
                clean[col] = ""
            else:
                clean[col] = val
        writer.writerow(clean)
    return buf.getvalue()


@dataclass
class ExperimentSession:
    """Phiên chạy từng bước thật (gọi next() trên iterator của A rồi B)."""

    session_id: str
    config: dict
    points: np.ndarray
    truth: dict
    aligner_factory: AlignerFactory
    wall_factory: WallFactory
    metrics: Sequence[ErrorMetric]
    notify: Callable[[dict], None]
    state: str = "ready"
    error: str | None = None
    history_a: list[dict] = field(default_factory=list)
    history_b: list[dict] = field(default_factory=list)
    elapsed_ms: float = 0.0
    result: dict | None = None
    preview_xy: list[list[float]] = field(default_factory=list)
    _align_iter: Iterator[dict] | None = None
    _wall_iter: Iterator[dict] | None = None
    _aligned_points: np.ndarray | None = None
    _cancelled: bool = False
    _op_lock: threading.Lock = field(default_factory=threading.Lock, init=False, repr=False)
    _state_lock: threading.Lock = field(default_factory=threading.Lock, init=False, repr=False)
    _cancel_requested: threading.Event = field(
        default_factory=threading.Event, init=False, repr=False
    )
    _revision: int = field(default=0, init=False, repr=False)

    def __post_init__(self) -> None:
        self.points = np.array(self.points, dtype=np.float64, copy=True)
        self.preview_xy = _subsample_xy(self.points, int(self.config["seed"]))

    def _emit(self, subsystem: str, event_type: str, **data: object) -> None:
        self.notify(
            {
                "session_id": self.session_id,
                "subsystem": subsystem,
                "event": event_type,
                "state": self.state,
                **data,
            }
        )

    def _close_iterators(self) -> None:
        """Chỉ gọi khi đang giữ `_op_lock` để không bao giờ close generator đang chạy."""
        for it in (self._align_iter, self._wall_iter):
            close = getattr(it, "close", None)
            if callable(close):
                close()
        self._align_iter = None
        self._wall_iter = None

    def _mark_cancelled_locked(self) -> bool:
        """Đánh dấu hủy an toàn dưới `_op_lock`; trả True nếu vừa chuyển trạng thái."""
        with self._state_lock:
            if self.state in TERMINAL_STATES:
                return False
            self._cancelled = True
            self.state = "cancelled"
            self.result = None
            self._revision += 1
        self._close_iterators()
        return True

    def cancel(self) -> None:
        """Đặt cờ hủy ngay nếu chưa kết thúc; không bao giờ close generator đang chạy."""
        with self._state_lock:
            if self.state in TERMINAL_STATES:
                return
            self._cancel_requested.set()
        if not self._op_lock.acquire(blocking=False):
            return
        try:
            changed = self._mark_cancelled_locked()
        finally:
            self._op_lock.release()
        if changed:
            self._emit("session", "cancelled")

    def step(self) -> dict:
        """Thực hiện đúng một lệnh next() thật, đồng bộ riêng theo từng session."""
        if self._cancel_requested.is_set() or self.state == "cancelled":
            raise RuntimeError("Phiên thí nghiệm đã bị hủy.")
        pending_events: list[tuple[str, str, dict]] = []
        with self._op_lock:
            if self._cancel_requested.is_set() or self.state == "cancelled":
                if self._mark_cancelled_locked():
                    pending_events.append(("session", "cancelled", {}))
                snap = self.snapshot()
            elif self.state in {"completed", "not_converged", "failed"}:
                snap = self.snapshot()
            else:
                try:
                    if self.state == "ready":
                        aligner = self.aligner_factory(
                            self.config["a"],
                            seed=self.config["seed"],
                            step_deg=self.config["step_deg"],
                        )
                        self._align_iter = iter(aligner.steps(self.points.copy()))
                        self.state = "running_a"
                        pending_events.append(("A", "started", {"method": self.config["a"]}))

                    if self.state == "running_a":
                        assert self._align_iter is not None
                        t0 = time.perf_counter()
                        raw = next(self._align_iter)
                        self.elapsed_ms += (time.perf_counter() - t0) * 1000.0
                        if self._cancel_requested.is_set():
                            self._mark_cancelled_locked()
                            pending_events.append(("session", "cancelled", {}))
                        else:
                            clean = _validate_a_step(raw, len(self.history_a) + 1)
                            self.history_a.append(clean)
                            self._revision += 1
                            pending_events.append(("A", "step", {"step": clean}))
                            if clean["done"]:
                                self._aligned_points = _align_points(
                                    self.points, clean["theta_rad"]
                                )
                                self.preview_xy = _subsample_xy(
                                    self._aligned_points, int(self.config["seed"])
                                )
                                estimator = self.wall_factory(
                                    self.config["b"],
                                    epsilon_m=self.config["epsilon_m"],
                                    max_iter=self.config["max_iter"],
                                )
                                self._wall_iter = iter(estimator.steps(self._aligned_points.copy()))
                                self.state = "running_b"
                                pending_events.append(
                                    ("B", "started", {"method": self.config["b"]})
                                )
                    elif self.state == "running_b":
                        assert self._wall_iter is not None
                        t0 = time.perf_counter()
                        raw = next(self._wall_iter)
                        self.elapsed_ms += (time.perf_counter() - t0) * 1000.0
                        if self._cancel_requested.is_set():
                            self._mark_cancelled_locked()
                            pending_events.append(("session", "cancelled", {}))
                        else:
                            clean = _validate_b_step(raw, len(self.history_b) + 1)
                            self.history_b.append(clean)
                            self._revision += 1
                            pending_events.append(("B", "step", {"step": clean}))
                            if clean["done"]:
                                if self._finalize(clean, emit=False):
                                    assert self.result is not None
                                    pending_events.append(
                                        (
                                            "session",
                                            "completed",
                                            {"status": self.state, "result": self.result},
                                        )
                                    )
                                else:
                                    pending_events.append(("session", "cancelled", {}))
                except StopIteration:
                    if self._cancel_requested.is_set():
                        self._mark_cancelled_locked()
                        pending_events.append(("session", "cancelled", {}))
                    else:
                        with self._state_lock:
                            if self._cancel_requested.is_set():
                                self._cancelled = True
                                self.state = "cancelled"
                                self.result = None
                                self._revision += 1
                                cancelled_now = True
                            else:
                                self.state = "failed"
                                self.error = "Iterator kết thúc trước khi trả done=True."
                                self._revision += 1
                                cancelled_now = False
                        self._close_iterators()
                        if cancelled_now:
                            pending_events.append(("session", "cancelled", {}))
                        else:
                            pending_events.append(("session", "failed", {"error": self.error}))
                except Exception as exc:
                    if self._cancel_requested.is_set():
                        self._mark_cancelled_locked()
                        pending_events.append(("session", "cancelled", {}))
                    else:
                        with self._state_lock:
                            if self._cancel_requested.is_set():
                                self._cancelled = True
                                self.state = "cancelled"
                                self.result = None
                                self._revision += 1
                                cancelled_now = True
                            else:
                                self.state = "failed"
                                self.error = str(exc)
                                self._revision += 1
                                cancelled_now = False
                        self._close_iterators()
                        if cancelled_now:
                            pending_events.append(("session", "cancelled", {}))
                        else:
                            pending_events.append(("session", "failed", {"error": self.error}))
                snap = self.snapshot()
        for subsystem, event_type, data in pending_events:
            self._emit(subsystem, event_type, **data)
        return snap

    def _finalize(self, last_b: dict, *, emit: bool = True) -> bool:
        last_a = self.history_a[-1]
        converged = last_b.get("converged", True)
        if (
            self.config["b"] == "B2"
            and last_b["delta_m"] is not None
            and last_b["delta_m"] > self.config["epsilon_m"]
        ):
            converged = False
        status = "completed" if converged else "not_converged"
        raw_result = {
            "theta_rad": last_a["theta_rad"],
            "bounds_m": last_b["bounds_m"],
            "delta_m": last_b["delta_m"],
            "iterations_a": len(self.history_a),
            "iterations_b": len(self.history_b),
        }
        # Chỉ đưa truth cho ErrorMetric sau khi cả A và B đã hoàn tất.
        computed: dict = {}
        for metric in self.metrics:
            computed.update(metric.compute(raw_result, self.truth))
        final_result = {
            "preset": self.config["preset"],
            "n": self.config["n"],
            "seed": self.config["seed"],
            "a": self.config["a"],
            "b": self.config["b"],
            "theta_rad": last_a["theta_rad"],
            "bounds_m": last_b["bounds_m"],
            "delta_m": last_b["delta_m"],
            "elapsed_ms": round(_require_finite(self.elapsed_ms, "elapsed_ms"), 4),
            "iterations_a": len(self.history_a),
            "iterations_b": len(self.history_b),
            "iterations": len(self.history_a) + len(self.history_b),
            "status": status,
            **computed,
        }
        # Điểm tuyến tính hoá duy nhất giữa finalize và cancel đồng thời.
        with self._state_lock:
            if self._cancel_requested.is_set():
                self._cancelled = True
                self.state = "cancelled"
                self.result = None
                self._revision += 1
                committed = False
            else:
                self.result = final_result
                self.state = status
                self._revision += 1
                committed = True
        self._close_iterators()
        if emit:
            if committed:
                self._emit("session", "completed", status=status, result=final_result)
            else:
                self._emit("session", "cancelled")
        return committed

    def run_all(self) -> dict:
        while (
            self.state in {"ready", "running_a", "running_b"}
            and not self._cancel_requested.is_set()
        ):
            self.step()
        if self._cancel_requested.is_set():
            self.cancel()
        return self.snapshot()

    def snapshot(self) -> dict:
        with self._state_lock:
            state = self.state
            revision = self._revision
            error = self.error
            result = copy.deepcopy(self.result) if self.result is not None else None
            history_a = list(self.history_a)
            history_b = list(self.history_b)
            preview_xy = list(self.preview_xy)
            elapsed_ms = round(self.elapsed_ms, 4)
        return {
            "session_id": self.session_id,
            "state": state,
            "revision": revision,
            "error": error,
            "config": self.config,
            "step_mode": "live_iterator",
            "elapsed_ms": elapsed_ms,
            "history_a": history_a,
            "history_b": history_b,
            "result": result,
            "preview_xy": preview_xy,
            "truth": dict(self.truth) if state in {"completed", "not_converged"} else None,
        }


class ExperimentRunner:
    """Chạy đơn lẻ, từng bước thật hoặc ma trận 4 cặp A×B qua Dependency Injection."""

    def __init__(
        self,
        *,
        aligner_factory: AlignerFactory | None,
        wall_factory: WallFactory = make_wall_estimator,
        case_provider: CaseProvider | None,
        metrics: Sequence[ErrorMetric] | None = None,
        observers: Sequence[ExperimentObserver] | None = None,
    ) -> None:
        self.aligner_factory = aligner_factory
        self.wall_factory = wall_factory
        self.case_provider = case_provider
        self.metrics: list[ErrorMetric] = (
            list(metrics) if metrics is not None else default_metrics()
        )
        self._observers: list[ExperimentObserver] = list(observers) if observers else []
        self._obs_lock = threading.Lock()

    def subscribe(self, observer: ExperimentObserver) -> None:
        with self._obs_lock:
            if observer not in self._observers:
                self._observers.append(observer)

    def unsubscribe(self, observer: ExperimentObserver) -> None:
        with self._obs_lock:
            if observer in self._observers:
                self._observers.remove(observer)

    def _notify(self, event: dict) -> None:
        with self._obs_lock:
            snapshot = list(self._observers)
        for obs in snapshot:
            obs.on_event(event)

    def _require_dependencies(self) -> tuple[AlignerFactory, CaseProvider]:
        missing: list[str] = []
        if self.aligner_factory is None:
            missing.append("office3d.web.alignment.make_aligner")
        if self.case_provider is None:
            missing.append("office3d.web.presets.make_case")
        if missing:
            raise SubsystemUnavailableError(f"Chưa lắp ghép phân hệ A: {', '.join(missing)}.")
        return self.aligner_factory, self.case_provider

    def start_session(
        self,
        config: dict,
        *,
        case_data: tuple[np.ndarray, dict] | None = None,
        session_id: str | None = None,
    ) -> ExperimentSession:
        clean_cfg = validate_config(config)
        aligner_factory, case_provider = self._require_dependencies()
        if case_data is None:
            points, truth = case_provider(
                clean_cfg["preset"], n=clean_cfg["n"], seed=clean_cfg["seed"]
            )
        else:
            points, truth = case_data
        return ExperimentSession(
            session_id=session_id or uuid.uuid4().hex[:12],
            config=clean_cfg,
            points=np.array(points, dtype=np.float64, copy=True),
            truth=dict(truth),
            aligner_factory=aligner_factory,
            wall_factory=self.wall_factory,
            metrics=self.metrics,
            notify=self._notify,
        )

    def run_once(
        self,
        config: dict,
        *,
        case_data: tuple[np.ndarray, dict] | None = None,
    ) -> dict:
        session = self.start_session(config, case_data=case_data)
        session.run_all()
        if session.state == "failed":
            raise ExperimentError(session.error or "Thí nghiệm thất bại.")
        assert session.result is not None
        return session.result

    def compare_matrix(
        self,
        *,
        preset: str,
        n: int,
        seed: int,
        step_deg: float = 1.0,
        epsilon_m: float = 0.001,
        max_iter: int = 50,
        cancel_event: threading.Event | None = None,
        on_record: Callable[[dict], None] | None = None,
        case_data: tuple[np.ndarray, dict] | None = None,
    ) -> list[dict]:
        """Gọi make_case đúng 1 lần rồi chạy 4 cặp A1B1..A2B2 trên bản sao cùng tập điểm."""
        _, case_provider = self._require_dependencies()
        base_cfg = validate_config(
            {
                "version": 1,
                "preset": preset,
                "n": n,
                "seed": seed,
                "a": "A1",
                "b": "B1",
                "step_deg": step_deg,
                "epsilon_m": epsilon_m,
                "max_iter": max_iter,
            }
        )
        if case_data is None:
            points, truth = case_provider(
                base_cfg["preset"], n=base_cfg["n"], seed=base_cfg["seed"]
            )
        else:
            points, truth = case_data
        points_copy = np.array(points, dtype=np.float64, copy=True)
        records: list[dict] = []
        for a in SUPPORTED_A:
            for b in SUPPORTED_B:
                if cancel_event and cancel_event.is_set():
                    break
                cfg = {**base_cfg, "a": a, "b": b}
                session = self.start_session(cfg, case_data=(points_copy, truth))
                session.run_all()
                if session.state == "failed":
                    rec = {
                        "preset": cfg["preset"],
                        "n": cfg["n"],
                        "seed": cfg["seed"],
                        "a": a,
                        "b": b,
                        "angle_error_deg": None,
                        "width_m": None,
                        "depth_m": None,
                        "edge_long_error_pct": None,
                        "edge_short_error_pct": None,
                        "max_edge_error_pct": None,
                        "area_m2": None,
                        "area_error_pct": None,
                        "bounds_m": None,
                        "theta_rad": None,
                        "elapsed_ms": round(session.elapsed_ms, 4),
                        "iterations_a": len(session.history_a),
                        "iterations_b": len(session.history_b),
                        "iterations": len(session.history_a) + len(session.history_b),
                        "delta_m": None,
                        "status": "failed",
                        "error": session.error,
                    }
                else:
                    assert session.result is not None
                    rec = session.result
                records.append(rec)
                if on_record:
                    on_record(rec)
        return records


# --- Điểm lắp ráp duy nhất cho phân hệ A (của Chính) ---


def probe_subsystem_a() -> tuple[AlignerFactory | None, CaseProvider | None, list[str]]:
    """Dò động module A tại biên lắp ráp; không ném lỗi khi nhánh Chính chưa ghép."""
    missing: list[str] = []
    aligner_factory: AlignerFactory | None = None
    case_provider: CaseProvider | None = None
    try:
        mod_align = importlib.import_module("office3d.web.alignment")
        fn = getattr(mod_align, "make_aligner", None)
        if callable(fn):
            aligner_factory = fn
        else:
            missing.append("office3d.web.alignment.make_aligner")
    except ModuleNotFoundError:
        missing.append("office3d.web.alignment")
    try:
        mod_presets = importlib.import_module("office3d.web.presets")
        fn = getattr(mod_presets, "make_case", None)
        if callable(fn):
            case_provider = fn
        else:
            missing.append("office3d.web.presets.make_case")
    except ModuleNotFoundError:
        missing.append("office3d.web.presets")
    return aligner_factory, case_provider, missing


class ExperimentManager:
    """Quản lý các phiên thí nghiệm cho lớp API `/api/experiments` (không treo HTTP)."""

    def __init__(self, runner: ExperimentRunner | None = None) -> None:
        self._lock = threading.RLock()
        self._records: dict[str, dict] = {}
        self._sessions: dict[str, ExperimentSession] = {}
        self._cancels: dict[str, threading.Event] = {}
        self._revisions: dict[str, int] = {}
        self._order: list[str] = []
        if runner is not None:
            self._runner = runner
            self._missing = []
            if runner.aligner_factory is None:
                self._missing.append("office3d.web.alignment")
            if runner.case_provider is None:
                self._missing.append("office3d.web.presets")
        else:
            aligner_factory, case_provider, missing = probe_subsystem_a()
            self._missing = missing
            self._runner = ExperimentRunner(
                aligner_factory=aligner_factory,
                wall_factory=make_wall_estimator,
                case_provider=case_provider,
            )

    def availability(self) -> dict:
        available = not self._missing
        reason = (
            None
            if available
            else "Chưa lắp ghép module phân hệ A (" + ", ".join(self._missing) + ")."
        )
        return {
            "available": available,
            "missing": list(self._missing),
            "reason": reason,
            "presets": list(SUPPORTED_PRESETS),
            "methods_a": list(SUPPORTED_A),
            "methods_b": list(SUPPORTED_B),
            "limits": {
                "min_n": MIN_EXPERIMENT_N,
                "max_n": MAX_EXPERIMENT_N,
                "max_iter": MAX_EXPERIMENT_ITER,
            },
        }

    def _evict_if_needed(self) -> None:
        while len(self._order) > MAX_STORED_SESSIONS:
            old_id = self._order.pop(0)
            self._records.pop(old_id, None)
            self._sessions.pop(old_id, None)
            self._cancels.pop(old_id, None)
            self._revisions.pop(old_id, None)

    def create(self, payload: dict) -> dict:
        if not self.availability()["available"]:
            raise SubsystemUnavailableError(self.availability()["reason"] or "Thiếu phân hệ A.")
        mode = payload.get("mode", "compare")
        if mode not in {"compare", "step", "run"}:
            raise ExperimentError("Chế độ thí nghiệm chỉ nhận 'compare', 'step' hoặc 'run'.")
        raw_cfg = payload.get("config", payload)
        config = validate_config(raw_cfg)
        exp_id = uuid.uuid4().hex[:16]
        cancel_event = threading.Event()

        with self._lock:
            self._order.append(exp_id)
            self._cancels[exp_id] = cancel_event
            self._evict_if_needed()

        if mode == "step":
            session = self._runner.start_session(config, session_id=exp_id)
            with self._lock:
                self._sessions[exp_id] = session
                self._revisions[exp_id] = session._revision
                self._records[exp_id] = {
                    "id": exp_id,
                    "mode": "step",
                    "status": session.state,
                    "config": config,
                    "step_mode": "live_iterator",
                    "session": session.snapshot(),
                    "records": [],
                    "preview_xy": session.preview_xy,
                    "truth": None,
                    "error": None,
                }
            return self.get(exp_id)

        with self._lock:
            self._records[exp_id] = {
                "id": exp_id,
                "mode": mode,
                "status": "running",
                "config": config,
                "step_mode": "live_iterator",
                "records": [],
                "preview_xy": [],
                "truth": None,
                "error": None,
            }

        thread = threading.Thread(
            target=self._run_worker,
            args=(exp_id, mode, config, cancel_event),
            daemon=True,
        )
        thread.start()
        return self.get(exp_id)

    def _run_worker(
        self, exp_id: str, mode: str, config: dict, cancel_event: threading.Event
    ) -> None:
        try:
            _, case_provider = self._runner._require_dependencies()
            points, truth = case_provider(config["preset"], n=config["n"], seed=config["seed"])
            if cancel_event.is_set():
                with self._lock:
                    entry = self._records.get(exp_id)
                    if entry is not None:
                        entry["status"] = "cancelled"
                return
            points_arr = np.array(points, dtype=np.float64, copy=True)
            preview = _subsample_xy(points_arr, config["seed"])
            with self._lock:
                if exp_id in self._records:
                    self._records[exp_id]["preview_xy"] = preview
            if mode == "compare":
                ref_theta: float | None = None
                decorated: list[dict] = []

                def on_rec(rec: dict) -> None:
                    nonlocal ref_theta
                    if cancel_event.is_set():
                        return
                    aligned_preview = None
                    theta = rec.get("theta_rad")
                    bounds = rec.get("bounds_m")
                    if (
                        ref_theta is None
                        and isinstance(theta, (int, float))
                        and math.isfinite(theta)
                    ):
                        ref_theta = float(theta)
                        aligned_preview = _subsample_xy(
                            _align_points(points_arr, ref_theta), config["seed"]
                        )
                    rec_out = dict(rec)
                    if (
                        ref_theta is not None
                        and isinstance(theta, (int, float))
                        and math.isfinite(theta)
                        and isinstance(bounds, (list, tuple))
                        and len(bounds) == 4
                        and all(isinstance(v, (int, float)) and math.isfinite(v) for v in bounds)
                    ):
                        rec_out["overlay_polygon_xy"] = _bounds_to_display_polygon(
                            bounds, float(theta), ref_theta
                        )
                    decorated.append(rec_out)
                    with self._lock:
                        entry = self._records.get(exp_id)
                        if entry is not None and not cancel_event.is_set():
                            entry["records"].append(rec_out)
                            if aligned_preview is not None:
                                entry["preview_xy"] = aligned_preview
                                entry["preview_frame_theta_rad"] = ref_theta

                self._runner.compare_matrix(
                    preset=config["preset"],
                    n=config["n"],
                    seed=config["seed"],
                    step_deg=config["step_deg"],
                    epsilon_m=config["epsilon_m"],
                    max_iter=config["max_iter"],
                    cancel_event=cancel_event,
                    on_record=on_rec,
                    case_data=(points_arr, truth),
                )
                with self._lock:
                    entry = self._records.get(exp_id)
                    if entry is not None and entry["status"] not in TERMINAL_STATES:
                        if cancel_event.is_set():
                            entry["status"] = "cancelled"
                            entry["truth"] = None
                            entry["records"] = []
                        else:
                            entry["records"] = decorated
                            entry["truth"] = dict(truth)
                            entry["status"] = "completed"
            else:
                session = self._runner.start_session(
                    config, case_data=(points_arr, truth), session_id=exp_id
                )
                with self._lock:
                    entry = self._records.get(exp_id)
                    if entry is None:
                        return
                    self._sessions[exp_id] = session
                    self._revisions[exp_id] = session._revision
                    if cancel_event.is_set() or entry["status"] == "cancelled":
                        session.cancel()
                        self._publish_session_snapshot_locked(
                            exp_id, session.snapshot(), cancel_event
                        )
                        return
                while session.state in {"ready", "running_a", "running_b"}:
                    if cancel_event.is_set():
                        session.cancel()
                        break
                    snap = session.step()
                    with self._lock:
                        self._publish_session_snapshot_locked(exp_id, snap, cancel_event)
                final_snap = session.snapshot()
                with self._lock:
                    self._publish_session_snapshot_locked(exp_id, final_snap, cancel_event)
        except Exception as exc:
            with self._lock:
                entry = self._records.get(exp_id)
                if entry is not None and entry["status"] not in TERMINAL_STATES:
                    entry["status"] = "failed"
                    entry["error"] = str(exc)

    def _publish_session_snapshot_locked(
        self, exp_id: str, snap: dict, ev: threading.Event | None
    ) -> None:
        """Chỉ công bố snapshot khi revision mới hơn bản đã công bố; giữ nguyên phiên kết thúc."""
        entry = self._records.get(exp_id)
        if entry is None:
            return
        rev = int(snap.get("revision", 0))
        latest_rev = self._revisions.get(exp_id, -1)
        if entry["status"] in TERMINAL_STATES:
            # Nếu phiên đã được đánh dấu cancelled trong lúc next() đang chạy, chỉ đồng bộ
            # trường session khi snap cũng đã chuyển sang cancelled với revision mới hơn.
            if entry["status"] == "cancelled" and snap.get("state") == "cancelled":
                if rev > latest_rev:
                    entry["session"] = snap
                    self._revisions[exp_id] = rev
            return
        if rev <= latest_rev:
            return
        if snap["state"] == "cancelled":
            self._revisions[exp_id] = rev
            entry["session"] = snap
            entry["status"] = "cancelled"
            entry["truth"] = None
            entry["records"] = []
            return
        if ev is not None and ev.is_set() and snap["state"] not in TERMINAL_STATES:
            self._revisions[exp_id] = rev
            entry["session"] = snap
            entry["status"] = "cancelled"
            entry["truth"] = None
            entry["records"] = []
            return
        self._revisions[exp_id] = rev
        entry["session"] = snap
        entry["status"] = snap["state"]
        entry["preview_xy"] = snap["preview_xy"]
        entry["error"] = snap["error"]
        if snap["result"] is not None:
            entry["records"] = [snap["result"]]
            entry["truth"] = snap["truth"]

    def step(self, exp_id: str) -> dict:
        with self._lock:
            session = self._sessions.get(exp_id)
            entry = self._records.get(exp_id)
            ev = self._cancels.get(exp_id)
            if entry is None:
                raise KeyError(exp_id)
            if session is None:
                raise ExperimentError("Phiên này không ở chế độ chạy từng bước.")
            if entry["status"] == "cancelled" or (ev is not None and ev.is_set()):
                raise RuntimeError("Phiên thí nghiệm đã bị hủy.")
        # Không giữ global lock trong suốt lệnh next().
        snap = session.step()
        with self._lock:
            self._publish_session_snapshot_locked(exp_id, snap, ev)
        return self.get(exp_id)

    def cancel(self, exp_id: str) -> dict:
        with self._lock:
            entry = self._records.get(exp_id)
            if entry is None:
                raise KeyError(exp_id)
            # Idempotent: phiên đã kết thúc thì giữ nguyên toàn bộ kết quả đã công bố.
            if entry["status"] in TERMINAL_STATES:
                return copy.deepcopy(entry)
            ev = self._cancels.get(exp_id)
            session = self._sessions.get(exp_id)
            if session is None:
                if ev is not None:
                    ev.set()
                entry["status"] = "cancelled"
                entry["truth"] = None
                entry["records"] = []
                return copy.deepcopy(entry)

        # Có session (step/run): gọi cancel non-blocking trên session trước khi đổi entry
        # để nếu _finalize() vừa hoàn tất xong thì vẫn bảo toàn kết quả completed.
        session.cancel()
        snap = session.snapshot()
        with self._lock:
            entry = self._records.get(exp_id)
            if entry is None:
                raise KeyError(exp_id)
            if entry["status"] in TERMINAL_STATES:
                return copy.deepcopy(entry)
            if snap["state"] in {"completed", "not_converged", "failed"}:
                self._publish_session_snapshot_locked(exp_id, snap, ev)
            elif snap["state"] == "cancelled":
                if ev is not None:
                    ev.set()
                self._publish_session_snapshot_locked(exp_id, snap, ev)
            else:
                # Session đang chạy next()/metric và đã nhận _cancel_requested dưới _state_lock.
                if ev is not None:
                    ev.set()
                entry["status"] = "cancelled"
                entry["truth"] = None
                entry["records"] = []
            return copy.deepcopy(entry)

    def get(self, exp_id: str) -> dict:
        with self._lock:
            entry = self._records.get(exp_id)
            if entry is None:
                raise KeyError(exp_id)
            return copy.deepcopy(entry)

    def csv(self, exp_id: str) -> str:
        entry = self.get(exp_id)
        return records_to_csv(entry.get("records", []))
