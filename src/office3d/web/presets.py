"""Bộ sinh 6 kịch bản đám mây điểm phòng tổng hợp P01..P06 có đáp án và lấy mẫu không hoàn lại."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np

from office3d.core import rotation_z
from office3d.synth import SyntheticRoomSpec, make_synthetic_room
from office3d.web.errors import ExperimentError

ROOM_WIDTH_M = 5.0
ROOM_DEPTH_M = 4.0
ROOM_HEIGHT_M = 2.8
ROOM_AREA_M2 = ROOM_WIDTH_M * ROOM_DEPTH_M
BASE_SPACING_M = 0.055
MIN_SAMPLE_POINTS = 32
MAX_SAMPLE_POINTS = 1_000_000


class PresetConfigError(ExperimentError):
    """Tham số cấu hình kịch bản mẫu không hợp lệ."""


@dataclass(frozen=True)
class PresetDefinition:
    """Đặc tả bất biến cho một kịch bản đám mây điểm phòng chữ nhật không nội thất."""

    preset_id: str
    rotation_deg: float = 0.0
    translation_m: tuple[float, float, float] = (0.0, 0.0, 0.0)
    noise_std_m: float = 0.0
    outlier_ratio: float = 0.0
    wall_gap: bool = False
    disturbance: str = "none"


PRESET_DEFINITIONS: dict[str, PresetDefinition] = {
    "P01": PresetDefinition("P01"),
    "P02": PresetDefinition("P02", rotation_deg=27.0),
    "P03": PresetDefinition("P03", translation_m=(2.0, -3.0, 0.0)),
    "P04": PresetDefinition("P04", noise_std_m=0.01),
    "P05": PresetDefinition("P05", outlier_ratio=0.10, disturbance="replace_10_percent"),
    "P06": PresetDefinition("P06", wall_gap=True, disturbance="gap_x0_y1.4_to_2.6"),
}


def _validate_preset_args(preset: str, n: int, seed: int) -> PresetDefinition:
    if not isinstance(preset, str) or preset not in PRESET_DEFINITIONS:
        valid = ", ".join(sorted(PRESET_DEFINITIONS))
        raise PresetConfigError(f"Mã preset '{preset}' không hợp lệ (chỉ nhận: {valid}).")
    if isinstance(n, bool) or not isinstance(n, int | np.integer):
        raise PresetConfigError("Số lượng điểm n phải là số nguyên.")
    if n < MIN_SAMPLE_POINTS or n > MAX_SAMPLE_POINTS:
        raise PresetConfigError(
            f"Số lượng điểm n phải nằm trong đoạn [{MIN_SAMPLE_POINTS}, {MAX_SAMPLE_POINTS}]."
        )
    if isinstance(seed, bool) or not isinstance(seed, int | np.integer):
        raise PresetConfigError("Tham số seed phải là số nguyên.")
    return PRESET_DEFINITIONS[preset]


def _choose_spacing_for_count(target_n: int) -> float:
    """Chọn bước lưới bề mặt đủ mịn để tổng số điểm gốc luôn lớn hơn n trước khi lấy mẫu."""
    usable_area_m2 = 86.0
    adaptive = math.sqrt(usable_area_m2 / (1.20 * float(target_n)))
    return min(BASE_SPACING_M, adaptive)


def make_case(preset: str, *, n: int = 20_000, seed: int = 42) -> tuple[np.ndarray, dict[str, Any]]:
    """Sinh đúng `n` điểm (N, 3) float64 không hoàn lại và từ điển đáp án `truth` cho P01..P06."""
    defn = _validate_preset_args(preset, n, seed)
    target_n = int(n)
    seed_int = int(seed)

    spacing = _choose_spacing_for_count(target_n)
    while True:
        cloud, _ = make_synthetic_room(
            SyntheticRoomSpec(
                width=ROOM_WIDTH_M,
                depth=ROOM_DEPTH_M,
                height=ROOM_HEIGHT_M,
                furniture=(),
                spacing=spacing,
                noise_std=defn.noise_std_m,
                seed=seed_int,
            )
        )
        raw_xyz = np.array(cloud.points, dtype=np.float64, copy=True)
        if defn.wall_gap:
            # Khoét khoảng 30% chiều dài bức tường x = 0 (đoạn y từ 1.4 m đến 2.6 m trên 4.0 m)
            gap_mask = (
                (np.abs(raw_xyz[:, 0]) < 1e-6) & (raw_xyz[:, 1] > 1.4) & (raw_xyz[:, 1] < 2.6)
            )
            raw_xyz = raw_xyz[~gap_mask]
        # Loại bỏ các đỉnh trùng nhau tại giao tuyến cạnh sàn–tường–trần trước khi lấy mẫu
        _, uniq_idx = np.unique(np.round(raw_xyz, 9), axis=0, return_index=True)
        raw_xyz = raw_xyz[np.sort(uniq_idx)]
        if len(raw_xyz) >= target_n:
            break
        spacing *= 0.82

    rng = np.random.default_rng(seed_int)
    chosen_idx = rng.choice(len(raw_xyz), size=target_n, replace=False)
    sampled = raw_xyz[chosen_idx].copy()

    if defn.outlier_ratio > 0.0:
        outlier_count = round(defn.outlier_ratio * target_n)
        if outlier_count > 0:
            out_idx = rng.choice(target_n, size=outlier_count, replace=False)
            sampled[out_idx] = rng.uniform(
                [-0.5, -0.5, 0.0],
                [ROOM_WIDTH_M + 0.5, ROOM_DEPTH_M + 0.5, ROOM_HEIGHT_M],
                size=(outlier_count, 3),
            )

    angle_rad = math.radians(defn.rotation_deg)
    offset = np.asarray(defn.translation_m, dtype=np.float64)
    points = np.array(sampled @ rotation_z(angle_rad).T + offset, dtype=np.float64, copy=True)

    truth: dict[str, Any] = {
        "id": defn.preset_id,
        "preset": defn.preset_id,
        "seed": seed_int,
        "n": target_n,
        "width_m": ROOM_WIDTH_M,
        "depth_m": ROOM_DEPTH_M,
        "height_m": ROOM_HEIGHT_M,
        "area_m2": ROOM_AREA_M2,
        "rotation_deg": float(defn.rotation_deg),
        "translation_m": list(defn.translation_m),
        "noise_std_m": float(defn.noise_std_m),
        "disturbance": defn.disturbance,
    }
    return points, truth
