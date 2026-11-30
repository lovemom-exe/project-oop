"""Tỉ lệ mét từ marker ArUco có kích thước đã biết. Người A, giai đoạn 2.

Phần đã có: sinh marker để in, phát hiện marker trong ảnh 2D.
Phần cần làm (`ArucoScaleEstimator.estimate`):
1. Với mỗi ảnh, phát hiện 4 góc của từng marker (pixel).
2. Nâng 4 góc lên 3D bằng độ sâu `reconstruction.depths[i]` và `intrinsics[i]`
   (nhớ: ảnh mô hình dùng có thể đã bị thu nhỏ, phải đổi toạ độ pixel cho khớp),
   rồi đưa sang hệ thế giới bằng `poses[i]`.
3. Độ dài 4 cạnh 3D / độ dài cạnh thật = 1 / s cho từng lần nhìn thấy marker.
4. Lấy trung vị qua mọi lần nhìn thấy, bỏ ngoại lai; báo lỗi nếu độ lệch chuẩn tương đối > 5 %.
"""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from office3d.capture.frames import imwrite_unicode
from office3d.reconstruct.base import Reconstruction
from office3d.scale.base import ScaleEstimator

DICTIONARY = cv2.aruco.DICT_4X4_50


def _dictionary() -> cv2.aruco.Dictionary:
    return cv2.aruco.getPredefinedDictionary(DICTIONARY)


def generate_marker(
    marker_id: int, side_mm: float, dpi: int = 300, margin_mm: float = 10
) -> np.ndarray:
    """Ảnh marker để in đúng kích thước `side_mm` ở độ phân giải `dpi`, kèm viền trắng."""
    px_per_mm = dpi / 25.4
    side_px = round(side_mm * px_per_mm)
    margin_px = round(margin_mm * px_per_mm)
    marker = cv2.aruco.generateImageMarker(_dictionary(), marker_id, side_px)
    return cv2.copyMakeBorder(marker, *[margin_px] * 4, cv2.BORDER_CONSTANT, value=255)


def save_markers(out_dir: str | Path, ids: list[int], side_mm: float, dpi: int = 300) -> list[Path]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for marker_id in ids:
        path = out_dir / f"aruco_4x4_{marker_id:02d}_{side_mm:g}mm_{dpi}dpi.png"
        imwrite_unicode(path, generate_marker(marker_id, side_mm, dpi))
        paths.append(path)
    return paths


def detect_markers(image_bgr: np.ndarray) -> dict[int, np.ndarray]:
    """Trả về {id marker: 4 góc (4, 2) theo pixel}, thứ tự góc theo OpenCV (bắt đầu trên-trái)."""
    gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY) if image_bgr.ndim == 3 else image_bgr
    detector = cv2.aruco.ArucoDetector(_dictionary(), cv2.aruco.DetectorParameters())
    corners, ids, _ = detector.detectMarkers(gray)
    if ids is None:
        return {}
    return {int(i): c.reshape(4, 2) for i, c in zip(ids.ravel(), corners, strict=True)}


class ArucoScaleEstimator(ScaleEstimator):
    name = "aruco"

    def __init__(self, marker_side_m: float, min_observations: int = 3) -> None:
        if marker_side_m <= 0:
            raise ValueError("cạnh marker phải dương")
        self.marker_side_m = marker_side_m
        self.min_observations = min_observations

    def estimate(self, reconstruction: Reconstruction) -> float:
        raise NotImplementedError("Người A: nâng góc marker lên 3D, xem docstring của module")
