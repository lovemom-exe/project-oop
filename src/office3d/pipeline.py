"""Ghép các bước thành pipeline. Mỗi bước đọc và ghi file trong một thư mục cảnh, nên mất
kết nối Colab giữa chừng thì chạy lại sẽ tiếp tục từ bước còn dở.
Các đường dẫn trong thư mục cảnh: xem `office3d.scene_dir`.
"""

from __future__ import annotations

import datetime as dt
import json
from collections.abc import Sequence
from pathlib import Path

import numpy as np

from office3d.capture import extract_frames, list_images
from office3d.core import PointCloud, Scene, Similarity
from office3d.export import SceneExporter, default_exporters
from office3d.layout import LayoutEstimator
from office3d.layout.plane_fit import WallCoverage
from office3d.objects import AssetMatcher, ObjectDetector3D
from office3d.reconstruct import Reconstruction, Reconstructor
from office3d.scale import FrameAligner, ScaleEstimator
from office3d.scene_dir import SceneDir

__all__ = ["Pipeline", "SceneDir"]


class Pipeline:
    def __init__(
        self,
        layout_estimator: LayoutEstimator,
        reconstructor: Reconstructor | None = None,
        scale_estimator: ScaleEstimator | None = None,
        aligner: FrameAligner | None = None,
        detector: ObjectDetector3D | None = None,
        asset_matcher: AssetMatcher | None = None,
        exporters: Sequence[SceneExporter] | None = None,
    ) -> None:
        self.layout_estimator = layout_estimator
        self.reconstructor = reconstructor
        self.scale_estimator = scale_estimator
        self.aligner = aligner
        self.detector = detector
        self.asset_matcher = asset_matcher
        self.exporters = list(exporters) if exporters is not None else default_exporters(glb=True)

    # --- Bước 1-2 -------------------------------------------------------------------------

    def frames(self, sd: SceneDir, fps: float = 2.0, max_images: int | None = None) -> list[Path]:
        if max_images is not None and max_images < 1:
            raise ValueError("max_images phải dương")
        if not (sd.frames.is_dir() and list_images(sd.frames)):
            video = sd.video()
            if video is None:
                raise FileNotFoundError(f"không có video hay thư mục frames/ trong {sd.root}")
            extract_frames(video, sd.frames, fps=fps)
        images = list_images(sd.frames)
        if max_images and len(images) > max_images:
            step = len(images) / max_images
            images = [images[int(i * step)] for i in range(max_images)]
        return images

    def reconstruct(
        self, sd: SceneDir, max_images: int | None = None, force: bool = False
    ) -> Reconstruction:
        if sd.cameras.exists() and not force:
            return Reconstruction.load(sd.recon)
        if self.reconstructor is None:
            raise ValueError("chưa cấu hình bộ tái tạo (bước 2)")
        recon = self.reconstructor.reconstruct(self.frames(sd, max_images=max_images))
        recon.save(sd.recon)
        return recon

    # --- Bước 3 ---------------------------------------------------------------------------

    def to_room_frame(
        self, sd: SceneDir, recon: Reconstruction, force: bool = False
    ) -> tuple[PointCloud, Similarity]:
        if sd.points_metric.exists() and sd.to_room.exists() and not force:
            transform = Similarity.from_dict(json.loads(sd.to_room.read_text())["transform"])
            return PointCloud.load(sd.points_metric), transform
        if self.scale_estimator is None:
            raise ValueError("chưa cấu hình bộ ước lượng tỉ lệ (bước 3)")
        scale = self.scale_estimator.estimate(recon)
        return self._place_in_room(sd, recon.cloud, scale, self.scale_estimator.name, recon)

    def import_cloud(
        self, sd: SceneDir, path: str | Path, scale: float = 1.0
    ) -> tuple[PointCloud, Similarity]:
        """Nhập PLY với hệ số đổi đơn vị do người dùng cung cấp, rồi căn hệ phòng."""
        cloud = PointCloud.load(path)
        finite = np.isfinite(cloud.points).all(axis=1)
        if not finite.all():
            cloud = cloud.select(finite)
        if not np.isfinite(scale):
            raise ValueError("hệ số đổi đơn vị phải hữu hạn")
        if len(cloud) < 100:
            raise ValueError("PLY cần ít nhất 100 điểm hữu hạn")
        return self._place_in_room(sd, cloud, scale, "provided", source=path)

    def _place_in_room(
        self,
        sd: SceneDir,
        cloud: PointCloud,
        scale: float,
        scale_source: str,
        recon: Reconstruction | None = None,
        source: str | Path | None = None,
    ) -> tuple[PointCloud, Similarity]:
        """Quy về mét, căn trục, rồi lưu `points_metric.ply` và `to_room.json`."""
        scaled = Similarity(scale=scale)
        aligned = (
            self.aligner.align(cloud.transformed(scaled), reconstruction=recon)
            if self.aligner
            else Similarity()
        )
        transform = aligned.compose(scaled)
        metric = cloud.transformed(transform)
        metric.save(sd.points_metric)
        record = {
            "transform": transform.to_dict(),
            "scale_source": scale_source,
            "aligner": self.aligner.name if self.aligner else None,
        }
        if source is not None:
            record["input"] = str(Path(source))
        sd.to_room.write_text(json.dumps(record, indent=2) + "\n")
        return metric, transform

    # --- Bước 4-7 -------------------------------------------------------------------------

    def build_scene(
        self,
        cloud: PointCloud,
        recon: Reconstruction | None = None,
        to_room: Similarity | None = None,
        provenance: dict | None = None,
    ) -> Scene:
        room = self.layout_estimator.estimate(cloud)
        objects = []
        if self.detector is not None:
            if recon is None or to_room is None:
                raise ValueError("bộ phát hiện đồ vật cần kết quả tái tạo và phép biến đổi bước 3")
            objects = self.detector.detect(recon, to_room)
        if self.asset_matcher is not None:
            objects = [self.asset_matcher.match(o) for o in objects]
        info = {
            "created": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
            "layout": self.layout_estimator.name,
            "wall_coverage": WallCoverage().measure(cloud, room),
            "detector": self.detector.name if self.detector else None,
            **(provenance or {}),
        }
        if not objects:
            info["objects_status"] = "not_detected" if self.detector is None else "empty"
        return Scene(room, objects, info)

    def export(self, scene: Scene, sd: SceneDir) -> list[Path]:
        return [e.export(scene, sd.root / e.filename) for e in self.exporters]

    # --- Chạy trọn -----------------------------------------------------------------------

    def run(self, sd: SceneDir, max_images: int | None = None, force: bool = False) -> Scene:
        recon = self.reconstruct(sd, max_images=max_images, force=force)
        cloud, transform = self.to_room_frame(sd, recon, force=force)
        scene = self.build_scene(
            cloud,
            recon,
            transform,
            {"reconstructor": recon.source, "scale_factor": transform.scale},
        )
        self.export(scene, sd)
        return scene

    def run_from_metric_cloud(self, sd: SceneDir) -> Scene:
        """Bước 4-7 từ `points_metric.ply` có sẵn: không cần GPU."""
        provenance = {}
        if sd.to_room.exists():
            alignment = json.loads(sd.to_room.read_text())
            provenance = {
                "aligner": alignment.get("aligner"),
                "scale_source": alignment.get("scale_source"),
                "scale_factor": alignment.get("transform", {}).get("scale"),
            }
        scene = self.build_scene(PointCloud.load(sd.points_metric), provenance=provenance)
        self.export(scene, sd)
        return scene
