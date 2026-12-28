"""Ước lượng tỉ lệ mét từ góc ArUco và bản đồ độ sâu của từng ảnh."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from office3d.core import Intrinsics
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
        cv2.imwrite(str(path), generate_marker(marker_id, side_mm, dpi))
        paths.append(path)
    return paths


def detect_markers(image_bgr: np.ndarray) -> dict[int, np.ndarray]:
    """Trả về {id marker: 4 góc (4, 2) theo pixel}, thứ tự góc theo OpenCV (bắt đầu trên-trái)."""
    gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY) if image_bgr.ndim == 3 else image_bgr
    params = cv2.aruco.DetectorParameters()
    params.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    detector = cv2.aruco.ArucoDetector(_dictionary(), params)
    corners, ids, _ = detector.detectMarkers(gray)
    if ids is None:
        return {}
    return {int(i): c.reshape(4, 2) for i, c in zip(ids.ravel(), corners, strict=True)}


class ScaleError(ValueError):
    """Không đủ bằng chứng để đổi tỉ lệ an toàn."""


@dataclass(frozen=True)
class MarkerObservation:
    image: Path
    marker_id: int
    scale: float


class ArucoScaleEstimator(ScaleEstimator):
    name = "aruco"

    def __init__(self, marker_side_m: float | dict[int, float], min_observations: int = 3) -> None:
        sides = marker_side_m.values() if isinstance(marker_side_m, dict) else [marker_side_m]
        if not sides or any(not np.isfinite(s) or s <= 0 for s in sides):
            raise ValueError("cạnh marker phải hữu hạn và dương")
        if min_observations < 1:
            raise ValueError("cần ít nhất một lần quan sát marker")
        self.marker_side_m = marker_side_m
        self.min_observations = min_observations
        self._observations: list[MarkerObservation] = []

    def observations(self) -> list[MarkerObservation]:
        return self._observations.copy()

    @property
    def relative_std(self) -> float:
        scales = [obs.scale for obs in self._observations]
        return float(np.std(scales) / np.mean(scales)) if scales else 0.0

    def estimate(self, reconstruction: Reconstruction) -> float:
        self._observations.clear()
        if reconstruction.depths is None:
            raise ScaleError("thiếu bản đồ độ sâu để đo ArUco")
        for i, path in enumerate(reconstruction.image_paths):
            image = cv2.imread(str(path))
            if image is None:
                raise ScaleError(f"không đọc được ảnh {path.name}")
            camera = reconstruction.intrinsics[i]
            depth = reconstruction.depths[i]
            if depth.shape != (camera.height, camera.width):
                raise ScaleError("độ sâu không cùng kích thước với tham số camera")
            for marker_id, corners in detect_markers(image).items():
                side = self.marker_side_m
                if isinstance(side, dict):
                    if marker_id not in side:
                        continue
                    side = side[marker_id]
                uv = self._model_pixels(corners, image.shape, camera)
                z = self._depth_at(uv, depth)
                if z is None:
                    continue
                points = reconstruction.poses[i].transform_points(camera.backproject(uv, z))
                edges = np.linalg.norm(np.roll(points, -1, axis=0) - points, axis=1)
                if not np.isfinite(edges).all() or edges.min() <= 0:
                    continue
                if edges.max() > 1.10 * edges.min():
                    continue
                scale = float(side / edges.mean())
                self._observations.append(MarkerObservation(path, marker_id, scale))
        count = len(self._observations)
        if count < self.min_observations:
            raise ScaleError(
                f"chỉ có {count}/{self.min_observations} lần đo ArUco hợp lệ; "
                "cần ảnh rõ đủ bốn góc và độ sâu"
            )
        if self.relative_std > 0.05:
            raise ScaleError(f"độ lệch tỉ lệ ArUco {self.relative_std:.2%} vượt 5%")
        return float(np.median([obs.scale for obs in self._observations]))

    @staticmethod
    def _model_pixels(corners: np.ndarray, shape: tuple, camera: Intrinsics) -> np.ndarray:
        """MapAnything co đều để phủ khung, sau đó cắt giữa theo pixel nguyên."""
        source = np.array([shape[1], shape[0]])
        target = np.array([camera.width, camera.height])
        resized = np.floor(source * np.max(target / source) + 1e-6).astype(int)
        offset = (resized - target) // 2
        return (corners + 0.5) * (resized / source) - 0.5 - offset

    @staticmethod
    def _depth_at(uv: np.ndarray, depth: np.ndarray) -> np.ndarray | None:
        """Nội suy song tuyến, loại marker bị cắt hoặc chạm vùng thiếu độ sâu."""
        x, y = np.floor(uv).astype(int).T
        if np.any(uv < 0) or np.any(x + 1 >= depth.shape[1]) or np.any(y + 1 >= depth.shape[0]):
            return None
        samples = np.array([depth[y, x], depth[y, x + 1], depth[y + 1, x], depth[y + 1, x + 1]])
        if not np.isfinite(samples).all() or np.any(samples <= 0):
            return None
        u, v = (uv - np.floor(uv)).T
        weights = np.array([(1 - u) * (1 - v), u * (1 - v), (1 - u) * v, u * v])
        return np.sum(samples * weights, axis=0)
