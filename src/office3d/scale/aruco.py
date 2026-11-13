"""Tỉ lệ mét từ marker ArUco có kích thước đã biết.

Thuật toán của `ArucoScaleEstimator`:
1. Với mỗi ảnh, phát hiện 4 góc của từng marker (pixel ảnh gốc, tinh chỉnh dưới pixel).
2. Đổi toạ độ pixel ảnh gốc sang ảnh mà bộ tái tạo đã dùng (`model_pixel_coords`), lấy độ sâu
   tại 4 góc bằng nội suy song tuyến, nâng lên 3D bằng `intrinsics[i]` và đưa sang hệ thế giới
   bằng `poses[i]`.
3. Mỗi lần thấy marker cho một tỉ lệ = cạnh thật / trung bình 4 cạnh 3D. Lần thấy có 4 cạnh lệch
   nhau quá `max_edge_spread` (độ sâu sai, thường do marker nghiêng mạnh hoặc sát mép vật) bị loại.
4. Bỏ ngoại lai theo độ lệch tuyệt đối trung vị (MAD), kết quả là trung vị. Báo `ScaleError` khi
   còn ít hơn `min_observations` lần thấy hoặc độ lệch chuẩn tương đối vượt `max_relative_std`.

Cách MapAnything đổi kích thước ảnh (`mapanything/utils/image.py` hàm `load_images` và
`mapanything/utils/cropping.py` hàm `crop_resize_if_necessary`, commit 3d10cf7): thu nhỏ đều hai
chiều với hệ số s = max(W_đích / W, H_đích / H) sao cho ảnh phủ kín khung đích (chỉ thu nhỏ, không
phóng to), làm tròn xuống kích thước, rồi cắt giữa. Không có đệm viền.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from office3d.reconstruct.base import Reconstruction
from office3d.scale.base import ScaleEstimator

DICTIONARY = cv2.aruco.DICT_4X4_50

# Hệ số đổi MAD sang độ lệch chuẩn cho phân phối chuẩn.
_MAD_TO_STD = 1.4826


class ScaleError(ValueError):
    """Không ước lượng được tỉ lệ đủ tin cậy (thiếu marker, kết quả phân tán)."""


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
    """Trả về {id marker: 4 góc (4, 2) theo pixel}, thứ tự góc theo OpenCV (bắt đầu trên-trái).

    Góc được tinh chỉnh dưới pixel (`CORNER_REFINE_SUBPIX`) vì sai 1 pixel trên marker rộng
    100 pixel đã là sai 1 % tỉ lệ.
    """
    gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY) if image_bgr.ndim == 3 else image_bgr
    params = cv2.aruco.DetectorParameters()
    params.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    detector = cv2.aruco.ArucoDetector(_dictionary(), params)
    corners, ids, _ = detector.detectMarkers(gray)
    if ids is None:
        return {}
    return {int(i): c.reshape(4, 2) for i, c in zip(ids.ravel(), corners, strict=True)}


def model_pixel_coords(
    uv: np.ndarray, original_size: tuple[int, int], model_size: tuple[int, int]
) -> np.ndarray:
    """Đổi pixel ảnh gốc (W, H) sang pixel ảnh mà MapAnything dùng (W_m, H_m).

    Lặp lại đúng phép thu nhỏ rồi cắt giữa của `crop_resize_if_necessary`, theo quy ước tâm
    pixel ở toạ độ nguyên (như OpenCV): u_m = (u + 0.5) * W_r / W - 0.5 - lề_trái.
    """
    w0, h0 = original_size
    wm, hm = model_size
    uv = np.asarray(uv, dtype=np.float64).reshape(-1, 2)
    scale = max(wm / w0, hm / h0) + 1e-8
    if scale >= 1:  # MapAnything không phóng to ảnh nhỏ hơn khung đích
        wr, hr = w0, h0
    else:
        wr, hr = math.floor(w0 * scale), math.floor(h0 * scale)
    left, top = (wr - wm) // 2, (hr - hm) // 2
    u = (uv[:, 0] + 0.5) * wr / w0 - 0.5 - left
    v = (uv[:, 1] + 0.5) * hr / h0 - 0.5 - top
    return np.stack([u, v], axis=1)


def bilinear_sample(image: np.ndarray, uv: np.ndarray) -> np.ndarray:
    """Nội suy song tuyến `image` (H, W) tại các điểm (N, 2); ngoài ảnh hoặc giá trị không hữu
    hạn ở một trong bốn điểm lân cận cho NaN."""
    h, w = image.shape
    uv = np.asarray(uv, dtype=np.float64).reshape(-1, 2)
    out = np.full(len(uv), np.nan)
    for k, (u, v) in enumerate(uv):
        if not (0 <= u <= w - 1 and 0 <= v <= h - 1):
            continue
        u0, v0 = min(int(u), w - 2), min(int(v), h - 2)
        du, dv = u - u0, v - v0
        patch = image[v0 : v0 + 2, u0 : u0 + 2].astype(np.float64)
        if not np.all(np.isfinite(patch)):
            continue
        out[k] = (
            patch[0, 0] * (1 - du) * (1 - dv)
            + patch[0, 1] * du * (1 - dv)
            + patch[1, 0] * (1 - du) * dv
            + patch[1, 1] * du * dv
        )
    return out


@dataclass(frozen=True)
class MarkerObservation:
    """Một lần thấy marker trong một ảnh, cùng tỉ lệ suy ra và lý do bị loại (nếu có)."""

    image_index: int
    image_path: Path
    marker_id: int
    edge_lengths: tuple[float, ...]
    true_side_m: float
    rejected: str | None = None

    @property
    def scale(self) -> float:
        """Tỉ lệ mét / đơn vị tái tạo từ lần thấy này (NaN nếu không đo được cạnh)."""
        mean = float(np.mean(self.edge_lengths)) if self.edge_lengths else 0.0
        return self.true_side_m / mean if mean > 0 else float("nan")

    @property
    def edge_spread(self) -> float:
        """(cạnh dài nhất - cạnh ngắn nhất) / cạnh trung bình."""
        if not self.edge_lengths:
            return float("nan")
        e = np.asarray(self.edge_lengths)
        return float((e.max() - e.min()) / e.mean())

    @property
    def accepted(self) -> bool:
        return self.rejected is None


class ArucoScaleEstimator(ScaleEstimator):
    name = "aruco"

    def __init__(
        self,
        marker_side_m: float | Mapping[int, float],
        min_observations: int = 3,
        max_edge_spread: float = 0.10,
        max_relative_std: float = 0.05,
        outlier_mads: float = 3.0,
        min_outlier_gap: float = 0.01,
    ) -> None:
        """`marker_side_m`: cạnh ô đen (mét), một số cho mọi marker hoặc {id: cạnh} khi đo lại
        từng tờ in. Với dạng dict, marker có id không trong dict bị bỏ qua."""
        sides = marker_side_m.values() if isinstance(marker_side_m, Mapping) else [marker_side_m]
        if not sides or any(s <= 0 for s in sides):
            raise ValueError("cạnh marker phải dương")
        self.marker_side_m = marker_side_m
        self.min_observations = min_observations
        self.max_edge_spread = max_edge_spread
        self.max_relative_std = max_relative_std
        self.outlier_mads = outlier_mads
        self.min_outlier_gap = min_outlier_gap
        self._observations: list[MarkerObservation] = []

    def side_for(self, marker_id: int) -> float | None:
        if isinstance(self.marker_side_m, Mapping):
            side = self.marker_side_m.get(marker_id)
            return None if side is None else float(side)
        return float(self.marker_side_m)

    def observations(self) -> list[MarkerObservation]:
        """Các lần thấy marker của lần `estimate` gần nhất, kể cả lần bị loại."""
        return list(self._observations)

    def _observe_image(self, index: int, recon: Reconstruction) -> list[MarkerObservation]:
        path = Path(recon.image_paths[index])
        image = cv2.imread(str(path))
        if image is None:
            return []
        k = recon.intrinsics[index]
        pose = recon.poses[index]
        depth = recon.depths[index]
        h0, w0 = image.shape[:2]
        found = []
        for marker_id, corners in sorted(detect_markers(image).items()):
            side = self.side_for(marker_id)
            if side is None:
                continue
            uv = model_pixel_coords(corners, (w0, h0), (k.width, k.height))
            z = bilinear_sample(depth, uv)
            if not np.all(np.isfinite(z) & (z > 0)):
                reason = "độ sâu không hợp lệ tại góc"
                found.append(MarkerObservation(index, path, marker_id, (), side, reason))
                continue
            world = pose.transform_points(k.backproject(uv, z))
            edges = tuple(float(np.linalg.norm(world[(i + 1) % 4] - world[i])) for i in range(4))
            o = MarkerObservation(index, path, marker_id, edges, side)
            if o.edge_spread > self.max_edge_spread:
                reason = f"4 cạnh lệch nhau {o.edge_spread:.0%}"
                o = MarkerObservation(index, path, marker_id, edges, side, reason)
            found.append(o)
        return found

    def estimate(self, reconstruction: Reconstruction) -> float:
        if reconstruction.depths is None:
            raise ScaleError("kết quả tái tạo không có bản đồ độ sâu, không nâng góc marker lên 3D")
        self._observations = []
        observations = []
        for i in range(len(reconstruction.image_paths)):
            observations.extend(self._observe_image(i, reconstruction))

        good = [o for o in observations if o.accepted]
        if good:
            scales = np.array([o.scale for o in good])
            median = float(np.median(scales))
            mad = float(np.median(np.abs(scales - median)))
            # Mức sàn 1 % để không loại các lần thấy chỉ lệch nhau vì nhiễu rất nhỏ.
            limit = max(self.outlier_mads * _MAD_TO_STD * mad, self.min_outlier_gap * median)
            observations = [
                o
                if not o.accepted or abs(o.scale - median) <= limit
                else MarkerObservation(
                    o.image_index,
                    o.image_path,
                    o.marker_id,
                    o.edge_lengths,
                    o.true_side_m,
                    f"ngoại lai: tỉ lệ {o.scale:.4f}, trung vị {median:.4f}",
                )
                for o in observations
            ]
        self._observations = observations

        good = [o for o in observations if o.accepted]
        if len(good) < self.min_observations:
            raise ScaleError(
                f"chỉ có {len(good)} lần thấy marker hợp lệ (trên {len(observations)} lần thấy),"
                f" cần ít nhất {self.min_observations}"
            )
        scales = np.array([o.scale for o in good])
        result = float(np.median(scales))
        rel_std = float(scales.std() / result)
        if rel_std > self.max_relative_std:
            raise ScaleError(
                f"tỉ lệ phân tán: độ lệch chuẩn tương đối {rel_std:.1%}"
                f" > {self.max_relative_std:.0%}"
            )
        return result

    def summary(self) -> str:
        """Tóm tắt lần `estimate` gần nhất để in ra dòng lệnh và ghi báo cáo."""
        obs = self._observations
        good = [o for o in obs if o.accepted]
        lines = [f"Marker ArUco: {len(good)}/{len(obs)} lần thấy được dùng"]
        if good:
            scales = np.array([o.scale for o in good])
            med = float(np.median(scales))
            lines.append(
                f"  tỉ lệ trung vị {med:.4f}, độ lệch chuẩn tương đối {scales.std() / med:.2%}"
            )
            for marker_id in sorted({o.marker_id for o in good}):
                s = np.array([o.scale for o in good if o.marker_id == marker_id])
                lines.append(f"  marker {marker_id}: {len(s)} lần thấy, tỉ lệ {np.median(s):.4f}")
        reasons: dict[str, int] = {}
        for o in obs:
            if o.rejected:
                key = o.rejected.split(":")[0]
                reasons[key] = reasons.get(key, 0) + 1
        for reason, count in sorted(reasons.items()):
            lines.append(f"  bị loại ({reason}): {count}")
        return "\n".join(lines)
