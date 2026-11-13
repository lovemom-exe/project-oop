"""Ghép các bước thành pipeline. Mỗi bước đọc và ghi file trong một thư mục cảnh, nên mất
kết nối Colab giữa chừng thì chạy lại sẽ tiếp tục từ bước còn dở.

Thư mục cảnh:
    video.mp4            đầu vào (hoặc thư mục frames/ có sẵn ảnh)
    frames/              bước 1
    recon/               bước 2: cameras.json, points.ply, depths.npz
    points_metric.ply    bước 3: đám mây điểm đơn vị mét trong hệ phòng
    to_room.json         bước 3: phép biến đổi từ recon/ sang hệ phòng
    layout.json          bước 7
    scene.glb            bước 7
    ground_truth.json    đáp án (phòng tổng hợp hoặc số đo tay), nếu có
"""

from __future__ import annotations

import datetime as dt
import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from office3d.capture import extract_frames, list_images
from office3d.core import PointCloud, Scene, Similarity
from office3d.export import GltfExporter, JsonExporter, SceneExporter
from office3d.layout import LayoutEstimator
from office3d.objects import AssetMatcher, ObjectDetector3D
from office3d.reconstruct import Reconstruction, Reconstructor
from office3d.scale import FrameAligner, ScaleEstimator

VIDEO_SUFFIXES = (".mp4", ".mov", ".m4v", ".avi", ".mkv")


@dataclass(frozen=True)
class SceneDir:
    root: Path

    def __post_init__(self) -> None:
        object.__setattr__(self, "root", Path(self.root))

    frames = property(lambda self: self.root / "frames")
    recon = property(lambda self: self.root / "recon")
    points_metric = property(lambda self: self.root / "points_metric.ply")
    to_room = property(lambda self: self.root / "to_room.json")
    layout = property(lambda self: self.root / "layout.json")
    ground_truth = property(lambda self: self.root / "ground_truth.json")

    def video(self) -> Path | None:
        videos = sorted(p for p in self.root.glob("*") if p.suffix.lower() in VIDEO_SUFFIXES)
        return videos[0] if videos else None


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
        self.exporters = (
            list(exporters) if exporters is not None else [JsonExporter(), GltfExporter()]
        )

    # --- Bước 1-2 -------------------------------------------------------------------------

    def frames(self, sd: SceneDir, fps: float = 2.0, max_images: int | None = None) -> list[Path]:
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
        if (sd.recon / "cameras.json").exists() and not force:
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
        scaled = Similarity(scale=self.scale_estimator.estimate(recon))
        aligned = (
            self.aligner.align(recon.cloud.transformed(scaled), recon)
            if self.aligner
            else Similarity()
        )
        transform = aligned.compose(scaled)
        cloud = recon.cloud.transformed(transform)
        cloud.save(sd.points_metric)
        sd.to_room.write_text(
            json.dumps(
                {
                    "transform": transform.to_dict(),
                    "scale_source": self.scale_estimator.name,
                    "aligner": self.aligner.name if self.aligner else None,
                },
                indent=2,
            )
        )
        return cloud, transform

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
            "detector": self.detector.name if self.detector else None,
            **(provenance or {}),
        }
        return Scene(room, objects, info)

    def export(self, scene: Scene, sd: SceneDir) -> list[Path]:
        return [e.export(scene, sd.root / e.filename) for e in self.exporters]

    # --- Chạy trọn -----------------------------------------------------------------------

    def run(self, sd: SceneDir, max_images: int | None = None) -> Scene:
        recon = self.reconstruct(sd, max_images=max_images)
        cloud, transform = self.to_room_frame(sd, recon)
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
        scene = self.build_scene(PointCloud.load(sd.points_metric))
        self.export(scene, sd)
        return scene
