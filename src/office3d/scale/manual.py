"""Tỉ lệ từ một khoảng cách đo tay: người dùng chọn hai điểm 3D và nhập độ dài thật."""

from __future__ import annotations

import numpy as np

from office3d.reconstruct.base import Reconstruction
from office3d.scale.base import ScaleEstimator


class ManualDistanceScaleEstimator(ScaleEstimator):
    name = "manual"

    def __init__(self, point_a: np.ndarray, point_b: np.ndarray, true_distance_m: float) -> None:
        if true_distance_m <= 0:
            raise ValueError("khoảng cách thật phải dương")
        self.point_a = np.asarray(point_a, dtype=np.float64).reshape(3)
        self.point_b = np.asarray(point_b, dtype=np.float64).reshape(3)
        self.true_distance_m = float(true_distance_m)

    def estimate(self, reconstruction: Reconstruction | None = None) -> float:
        measured = float(np.linalg.norm(self.point_a - self.point_b))
        if measured < 1e-9:
            raise ValueError("hai điểm trùng nhau")
        return self.true_distance_m / measured


class ModelMetricScaleEstimator(ScaleEstimator):
    """Tin tỉ lệ mét mà mô hình (MapAnything) đã dự đoán: s = 1. Chỉ dùng làm nguồn phụ."""

    name = "model"

    def estimate(self, reconstruction: Reconstruction) -> float:
        if not reconstruction.is_metric:
            raise ValueError(f"bộ tái tạo {reconstruction.source} không cho tỉ lệ mét")
        return 1.0
