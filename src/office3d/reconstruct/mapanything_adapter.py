"""Lớp bọc MapAnything (facebookresearch/map-anything, Apache-2.0).

Cần cài extra `recon` và chạy trên GPU (Colab). Mặc định dùng checkpoint
`facebook/map-anything-apache`; checkpoint `facebook/map-anything` là CC-BY-NC, không dùng.
"""

from __future__ import annotations

import os
from pathlib import Path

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
        model = MapAnything.from_pretrained(self.model_id).to(device)
        views = load_images([str(p) for p in image_paths])
        with torch.no_grad():
            predictions = model.infer(
                views,
                memory_efficient_inference=self.memory_efficient,
                minibatch_size=self.minibatch_size,
                use_amp=True,
                amp_dtype="bf16",
                apply_mask=True,
                mask_edges=True,
                apply_confidence_mask=self.confidence_percentile > 0,
                confidence_percentile=self.confidence_percentile,
            )

        def np_(t) -> np.ndarray:
            return t.detach().float().cpu().numpy()

        poses, intrinsics, points, colors, depths, scales = [], [], [], [], [], []
        for pred in predictions:
            pts = np_(pred["pts3d"])[0]  # (H, W, 3), hệ thế giới
            mask = np_(pred["mask"])[0, ..., 0] > 0.5
            rgb = np_(pred["img_no_norm"])[0]
            if rgb.max() > 1.5:
                rgb = rgb / 255.0
            h, w = pts.shape[:2]
            intrinsics.append(Intrinsics.from_matrix(np_(pred["intrinsics"])[0], w, h))
            poses.append(Pose(np_(pred["camera_poses"])[0]))
            points.append(pts[mask])
            colors.append(rgb[mask])
            if self.keep_depths:
                depths.append(np_(pred["depth_z"])[0, ..., 0])
            scales.append(float(np_(pred["metric_scaling_factor"]).reshape(-1)[0]))

        del model
        if device == "cuda":
            torch.cuda.empty_cache()

        cloud = PointCloud(np.vstack(points), np.clip(np.vstack(colors), 0, 1))
        return Reconstruction(
            image_paths=list(image_paths),
            poses=poses,
            intrinsics=intrinsics,
            cloud=cloud.subsample(self.max_points, self.seed),
            depths=np.stack(depths) if depths else None,
            is_metric=True,
            source=f"{self.name}:{self.model_id}:scale={np.median(scales):.4f}",
        )
