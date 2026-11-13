"""Bước 2: giao diện chung cho mọi bộ tái tạo (MapAnything, COLMAP, ...)."""

from __future__ import annotations

import json
import os
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from office3d.core import Intrinsics, PointCloud, Pose, Similarity


@dataclass
class Reconstruction:
    """Kết quả tái tạo: camera của từng ảnh và đám mây điểm, trong hệ toạ độ của bộ tái tạo.

    Lưu ý: `intrinsics` ứng với kích thước ảnh mà mô hình đã dùng (có thể đã bị thu nhỏ),
    không phải kích thước ảnh gốc. `depths[i]` là độ sâu z của ảnh i ở cùng kích thước đó.
    """

    image_paths: list[Path]
    poses: list[Pose]
    intrinsics: list[Intrinsics]
    cloud: PointCloud
    depths: np.ndarray | None = None
    is_metric: bool = False
    source: str = "unknown"

    def __post_init__(self) -> None:
        n = len(self.image_paths)
        if len(self.poses) != n or len(self.intrinsics) != n:
            raise ValueError("số ảnh, số tư thế camera và số tham số nội phải bằng nhau")
        if self.depths is not None and len(self.depths) != n:
            raise ValueError("số bản đồ độ sâu phải bằng số ảnh")

    def transformed(self, transform: Similarity) -> Reconstruction:
        """Đưa toàn bộ kết quả sang hệ toạ độ mới (ví dụ hệ phòng tính bằng mét)."""
        return Reconstruction(
            self.image_paths,
            [transform.apply_to_pose(p) for p in self.poses],
            self.intrinsics,
            self.cloud.transformed(transform),
            None if self.depths is None else self.depths * transform.scale,
            self.is_metric,
            self.source,
        )

    def save(self, directory: str | Path) -> None:
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        cameras = {
            "source": self.source,
            "is_metric": self.is_metric,
            "views": [
                {
                    "image": os.path.relpath(p, directory),
                    "intrinsics": k.__dict__,
                    "cam2world": pose.matrix.tolist(),
                }
                for p, k, pose in zip(self.image_paths, self.intrinsics, self.poses, strict=True)
            ],
        }
        (directory / "cameras.json").write_text(json.dumps(cameras, indent=2))
        self.cloud.save(directory / "points.ply")
        if self.depths is not None:
            np.savez_compressed(directory / "depths.npz", depths=self.depths.astype(np.float16))

    @classmethod
    def load(cls, directory: str | Path) -> Reconstruction:
        directory = Path(directory)
        cameras = json.loads((directory / "cameras.json").read_text())
        views = cameras["views"]
        depth_file = directory / "depths.npz"
        depths = np.load(depth_file)["depths"].astype(np.float32) if depth_file.exists() else None
        return cls(
            [(directory / v["image"]).resolve() for v in views],
            [Pose(np.array(v["cam2world"])) for v in views],
            [Intrinsics(**v["intrinsics"]) for v in views],
            PointCloud.load(directory / "points.ply"),
            depths,
            cameras["is_metric"],
            cameras["source"],
        )


class Reconstructor(ABC):
    """Từ danh sách ảnh, ước lượng camera và đám mây điểm."""

    name: str = "base"

    @abstractmethod
    def reconstruct(self, image_paths: list[Path]) -> Reconstruction: ...
