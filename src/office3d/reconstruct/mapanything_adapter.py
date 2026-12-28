"""Lớp bọc MapAnything (facebookresearch/map-anything, Apache-2.0).

Cần cài extra `recon` và chạy trên GPU (Colab). Mặc định dùng checkpoint
`facebook/map-anything-apache`; checkpoint `facebook/map-anything` là CC-BY-NC, không dùng.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2
import numpy as np

from office3d.core import Intrinsics, PointCloud, Pose
from office3d.reconstruct.base import Reconstruction, Reconstructor

DEFAULT_MODEL = "facebook/map-anything-apache"


class MapAnythingReconstructor(Reconstructor):
    name = "mapanything"

    def __init__(
        self,
        model_id: str = DEFAULT_MODEL,
        device: str | None = None,
        memory_efficient: bool = True,
        minibatch_size: int | None = 1,
        confidence_percentile: float = 10.0,
        max_points: int = 2_000_000,
        keep_depths: bool = True,
        seed: int = 0,
    ) -> None:
        if max_points < 1 or not 0 <= confidence_percentile <= 100:
            raise ValueError("max_points phải dương, confidence_percentile trong [0, 100]")
        if minibatch_size is not None and minibatch_size < 1:
            raise ValueError("minibatch_size phải dương")
        self.model_id = model_id
        self.device = device
        self.memory_efficient = memory_efficient
        self.minibatch_size = minibatch_size
        self.confidence_percentile = confidence_percentile
        self.max_points = max_points
        self.keep_depths = keep_depths
        self.seed = seed

    def reconstruct(self, image_paths: list[Path]) -> Reconstruction:
        if not image_paths:
            raise ValueError("không có ảnh đầu vào")
        os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")
        try:
            import torch
            from mapanything.models import MapAnything
            from mapanything.utils.image import load_images
        except ImportError as exc:
            raise ImportError("thiếu MapAnything: chạy `pip install -e '.[recon]'`") from exc

        device = self.device or ("cuda" if torch.cuda.is_available() else "cpu")
        with TemporaryDirectory() as directory:
            paths = self._model_inputs(image_paths, Path(directory))
            images = load_images(paths)
        if len(images) != len(image_paths):
            raise ValueError("MapAnything đã bỏ qua ảnh; kiểm tra định dạng và tệp hỏng")
        model = MapAnything.from_pretrained(self.model_id).to(device)
        with torch.no_grad():
            predictions = model.infer(
                images,
                memory_efficient_inference=self.memory_efficient,
                minibatch_size=self.minibatch_size,
                use_amp=device.startswith("cuda"),
                amp_dtype="bf16",
                apply_mask=True,
                mask_edges=True,
                apply_confidence_mask=self.confidence_percentile > 0,
                confidence_percentile=self.confidence_percentile,
            )
        views = [_View.decode(prediction, self.keep_depths) for prediction in predictions]
        del model
        if device == "cuda":
            torch.cuda.empty_cache()
        return self._assemble(image_paths, views)

    @staticmethod
    def _model_inputs(image_paths: list[Path], folder: Path) -> list[str]:
        """Bộ đọc MapAnything bỏ qua WebP. Đổi sang PNG tạm, giữ thứ tự ảnh và camera."""
        inputs = []
        for index, path in enumerate(image_paths):
            if path.suffix.lower() == ".webp":
                image = cv2.imread(str(path))
                path = folder / f"frame_{index:05d}.png"
                if image is None or not cv2.imwrite(str(path), image):
                    raise ValueError("không chuyển được ảnh WebP sang PNG")
            inputs.append(str(path))
        return inputs

    def _assemble(self, image_paths: list[Path], views: list[_View]) -> Reconstruction:
        if not any(len(view.points) for view in views):
            raise ValueError("mô hình không trả về điểm 3D hữu hạn; hãy kiểm tra ảnh đầu vào")
        depths = [view.depth for view in views if view.depth is not None]
        if len({depth.shape for depth in depths}) > 1:
            raise ValueError("ảnh có tỉ lệ khung khác nhau; hãy dùng cùng tỉ lệ khung hình")
        colors = np.vstack([view.colors for view in views])
        cloud = PointCloud(np.vstack([view.points for view in views]), np.clip(colors, 0, 1))
        scale = np.median([view.metric_scale for view in views])
        return Reconstruction(
            image_paths=list(image_paths),
            poses=[view.pose for view in views],
            intrinsics=[view.intrinsics for view in views],
            cloud=cloud.subsample(self.max_points, self.seed),
            depths=np.stack(depths) if depths else None,
            is_metric=True,
            source=f"{self.name}:{self.model_id}:scale={scale:.4f}",
        )


@dataclass(frozen=True)
class _View:
    """Dự đoán của mô hình cho một ảnh, đã đổi sang NumPy và bỏ điểm không hợp lệ."""

    intrinsics: Intrinsics
    pose: Pose
    points: np.ndarray
    colors: np.ndarray
    depth: np.ndarray | None
    metric_scale: float

    @classmethod
    def decode(cls, prediction: dict, keep_depth: bool) -> _View:
        points = _to_numpy(prediction["pts3d"])[0]  # (H, W, 3), hệ thế giới
        mask = _to_numpy(prediction["mask"])[0, ..., 0] > 0.5
        rgb = _to_numpy(prediction["img_no_norm"])[0]
        h, w = points.shape[:2]
        if rgb.shape != (h, w, 3) and rgb.shape == (3, h, w):
            rgb = np.moveaxis(rgb, 0, -1)
        if rgb.shape != points.shape:
            raise ValueError("kích thước ảnh màu không khớp pointmap của mô hình")
        mask &= np.isfinite(points).all(axis=-1) & np.isfinite(rgb).all(axis=-1)
        if mask.any() and rgb[mask].max() > 1.5:
            rgb = rgb / 255.0
        return cls(
            intrinsics=Intrinsics.from_matrix(_to_numpy(prediction["intrinsics"])[0], w, h),
            pose=Pose(_to_numpy(prediction["camera_poses"])[0]),
            points=points[mask],
            colors=rgb[mask],
            depth=_to_numpy(prediction["depth_z"])[0, ..., 0] if keep_depth else None,
            metric_scale=float(_to_numpy(prediction["metric_scaling_factor"]).reshape(-1)[0]),
        )


def _to_numpy(tensor) -> np.ndarray:
    return tensor.detach().float().cpu().numpy()
