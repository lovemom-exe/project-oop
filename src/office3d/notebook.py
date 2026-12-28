"""Điều phối notebook GPU: chuẩn bị ảnh, tiếp tục từng bước, xuất và đóng gói kết quả."""

from __future__ import annotations

import datetime as dt
import json
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path

from office3d.core import PointCloud, Scene, Similarity
from office3d.export import default_exporters
from office3d.files import write_json_atomic
from office3d.inputs import SceneInputPreparer
from office3d.layout import PlaneFitLayoutEstimator
from office3d.pipeline import Pipeline
from office3d.reconstruct import MapAnythingReconstructor, Reconstruction, Reconstructor
from office3d.scale import ArucoScaleEstimator, ManhattanAligner, ModelMetricScaleEstimator
from office3d.scene_dir import SceneDir


@dataclass(frozen=True)
class NotebookResult:
    scene: Scene
    directory: Path
    archive: Path
    metrics: dict

    @property
    def plan_archive(self) -> Path:
        return self.directory.parent / f"{self.directory.name}_plan.zip"

    def markdown_row(self) -> str:
        metrics = self.metrics
        date = dt.datetime.now(dt.UTC).strftime("%d/%m/%Y")
        return (
            f"| {date} | {self.directory.name} | {metrics['gpu']} | {metrics['n_images']} | "
            f"{metrics['reconstruct_seconds']:.2f} | {metrics['peak_vram_gb']:.2f} | "
            f"{metrics['n_points']} | cached={metrics['reconstruction_cached']} |"
        )


class NotebookJob:
    """Không chạy phát hiện đồ vật; JSON chung vẫn dùng được cho GLB và editor."""

    def __init__(
        self,
        source: str | Path,
        scene_dir: str | Path,
        max_images: int = 30,
        up_hint: list[float] | None = None,
        scale_factor: float = 1.0,
        export_glb: bool = False,
        force: bool = False,
        reconstructor: Reconstructor | None = None,
        marker_side_m: float | dict[int, float] | None = None,
    ) -> None:
        self.source = Path(source).resolve()
        self.sd = SceneDir(scene_dir)
        self.max_images = max_images
        self.up_hint = up_hint
        self.scale_factor = scale_factor
        self.export_glb = export_glb
        self.force = force
        self.reconstructor = reconstructor
        self.marker_side_m = marker_side_m

        self.is_ply = self.source.suffix.lower() == ".ply"
        if self.is_ply and marker_side_m is not None:
            raise ValueError("ArUco cần ảnh và độ sâu, không dùng cho PLY")
        if not self.is_ply and scale_factor != 1:
            raise ValueError("scale_factor chỉ đổi đơn vị PLY; dùng marker_side_m cho ảnh/video")
        self.config_path = self.sd.root / "job_config.json"
        self.metrics_path = self.sd.root / "metrics.json"
        self.remote_metrics_path = self.sd.recon / "remote_metrics.json"
        # Cờ của bước đang dở: lượt bị ngắt không được dùng lại checkpoint cũ.
        self.reconstruction_pending = self.sd.root / ".reconstruction.pending"
        self.alignment_pending = self.sd.root / ".alignment.pending"

    def run(self) -> NotebookResult:
        if not self.source.exists():
            raise FileNotFoundError(self.source)
        self.sd.root.mkdir(parents=True, exist_ok=True)
        config = self._checked_config()
        cached = self._has_reconstruction()
        if not self.is_ply and not cached:
            # Đánh dấu trước khi đổi cấu hình/ảnh để lượt bị ngắt không dùng checkpoint cũ.
            self.reconstruction_pending.touch()
            self.alignment_pending.touch()
        write_json_atomic(self.config_path, config)
        pipeline = self._make_pipeline()
        metrics = {
            "gpu": "CPU",
            "n_images": 0,
            "reconstruct_seconds": 0.0,
            "reconstruction_load_seconds": 0.0,
            "peak_vram_gb": 0.0,
            "reconstruction_cached": cached,
            "metric_scale_verified": False,
        }
        start = time.perf_counter()
        if self.is_ply:
            cloud, transform = pipeline.import_cloud(self.sd, self.source, self.scale_factor)
            metrics["scale_source"] = "provided"
        else:
            cloud, transform = self._cloud_from_images(pipeline, cached, metrics)
        metrics["scale_factor"] = transform.scale
        scene = pipeline.build_scene(
            cloud,
            provenance={
                "input": self.source.name,
                "scale_source": metrics["scale_source"],
                "scale_factor": transform.scale,
                "n_images": metrics["n_images"],
                **({"aruco": metrics["aruco"]} if "aruco" in metrics else {}),
                "metric_scale_verified": False,
            },
        )
        pipeline.export(scene, self.sd)
        metrics.update(
            {
                "n_points": len(cloud),
                "room_dimensions_m": scene.room.dimensions(),
                "room_area_m2": scene.room.area,
                "n_walls": len(scene.room.walls),
                "wall_coverage": scene.provenance["wall_coverage"],
                "n_objects": len(scene.objects),
                "total_seconds": time.perf_counter() - start,
            }
        )
        if not self.is_ply and not cached:
            write_json_atomic(self.remote_metrics_path, metrics)
        if not self.export_glb:
            self.sd.glb.unlink(missing_ok=True)  # GLB của lượt trước không còn khớp cảnh.
        write_json_atomic(self.metrics_path, metrics)
        result = NotebookResult(scene, self.sd.root, self._pack(), metrics)
        self._write_archive(
            result.plan_archive,
            [
                self.sd.layout,
                self.sd.floorplan_svg,
                self.sd.floorplan_png,
                self.metrics_path,
            ],
        )
        return result

    # --- Chuẩn bị -------------------------------------------------------------------------

    def _checked_config(self) -> dict:
        """Cấu hình của lượt này; báo lỗi nếu khác lượt trước mà không `force`."""
        config = {
            **SceneInputPreparer.source_identity(self.source, self.max_images),
            "up_hint": self.up_hint,
            "scale_factor": self.scale_factor,
            "reconstructor": getattr(self.reconstructor, "name", "mapanything"),
        }
        if self.config_path.exists() and not self.force:
            if json.loads(self.config_path.read_text()) != config:
                raise ValueError("cấu hình cảnh thay đổi; dùng force=True hoặc thư mục cảnh mới")
        return config

    def _has_reconstruction(self) -> bool:
        return (
            not self.is_ply
            and self.sd.cameras.exists()
            and (self.sd.recon / "points.ply").exists()
            and not self.reconstruction_pending.exists()
            and not self.force
        )

    def _make_pipeline(self) -> Pipeline:
        return Pipeline(
            PlaneFitLayoutEstimator(),
            reconstructor=self.reconstructor,
            aligner=ManhattanAligner(up_hint=self.up_hint),
            scale_estimator=(
                ArucoScaleEstimator(self.marker_side_m)
                if self.marker_side_m is not None
                else ModelMetricScaleEstimator()
            ),
            exporters=default_exporters(glb=self.export_glb),
        )

    # --- Ảnh/video -> đám mây điểm trong hệ phòng -------------------------------------------

    def _cloud_from_images(
        self, pipeline: Pipeline, cached: bool, metrics: dict
    ) -> tuple[PointCloud, Similarity]:
        SceneInputPreparer().prepare(self.source, self.sd, self.max_images, self.force)
        recon = self._reconstruct(pipeline, cached, metrics)
        metrics["n_images"] = len(recon.image_paths)
        metrics["scale_source"] = "model_prediction"
        if not cached:
            write_json_atomic(self.remote_metrics_path, metrics)
        self.reconstruction_pending.unlink(missing_ok=True)
        # Thay marker chỉ tính lại tỉ lệ và căn trục, không phải chạy lại GPU.
        estimator = pipeline.scale_estimator
        last = json.loads(self.sd.to_room.read_text()) if self.sd.to_room.exists() else {}
        redo = (
            self.force
            or self.alignment_pending.exists()
            or isinstance(estimator, ArucoScaleEstimator)
            or last.get("scale_source") != estimator.name
        )
        self.alignment_pending.touch()
        cloud, transform = pipeline.to_room_frame(self.sd, recon, force=redo)
        if isinstance(estimator, ArucoScaleEstimator):
            metrics["scale_source"] = "aruco"
            metrics["aruco"] = {
                "marker_side_m": self.marker_side_m,
                "observations": len(estimator.observations()),
                "relative_std": estimator.relative_std,
            }
        self.alignment_pending.unlink(missing_ok=True)
        return cloud, transform

    def _reconstruct(self, pipeline: Pipeline, cached: bool, metrics: dict) -> Reconstruction:
        """Chạy mô hình hoặc nạp checkpoint, ghi thời gian và VRAM vào `metrics`."""
        torch = None
        if self.reconstructor is None and not cached:
            import torch

            if not torch.cuda.is_available():
                raise RuntimeError("hãy bật GPU trong Kaggle/Colab trước khi chạy MapAnything")
            torch.cuda.reset_peak_memory_stats()
            torch.cuda.synchronize()
            metrics["gpu"] = torch.cuda.get_device_name()
        pipeline.reconstructor = self.reconstructor or MapAnythingReconstructor()
        start = time.perf_counter()
        recon = pipeline.reconstruct(self.sd, self.max_images, force=not cached)
        if torch is not None:
            torch.cuda.synchronize()
            metrics["peak_vram_gb"] = torch.cuda.max_memory_allocated() / 1024**3
        elapsed = time.perf_counter() - start
        if cached:
            metrics["reconstruction_load_seconds"] = elapsed
            self._restore_inference_metrics(metrics)
        else:
            metrics["reconstruct_seconds"] = elapsed
        return recon

    def _restore_inference_metrics(self, metrics: dict) -> None:
        """Lượt dùng lại checkpoint giữ số đo của lần chạy mô hình thật."""
        if self.remote_metrics_path.exists():
            previous = json.loads(self.remote_metrics_path.read_text())
            for key in ("gpu", "peak_vram_gb", "reconstruct_seconds"):
                metrics[key] = previous.get(key, metrics[key])

    # --- Đóng gói -------------------------------------------------------------------------

    def _pack(self) -> Path:
        """Chỉ gói kết quả của lượt hiện tại, tránh kéo theo video hoặc checkpoint cũ."""
        paths = [
            self.sd.points_metric,
            self.sd.to_room,
            self.sd.layout,
            self.sd.floorplan_svg,
            self.sd.floorplan_png,
            self.metrics_path,
            self.config_path,
        ]
        if not self.is_ply:
            paths.extend(self.sd.frames.iterdir())
            paths.extend(self.sd.recon.iterdir())
            paths.append(self.sd.input_manifest)
        if self.export_glb:
            paths.append(self.sd.glb)
        archive = self.sd.root.parent / f"{self.sd.root.name}_recon.zip"
        self._write_archive(archive, paths)
        return archive

    def _write_archive(self, archive: Path, paths: list[Path]) -> None:
        temporary = archive.with_suffix(".zip.part")
        with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED) as zipped:
            for path in paths:
                if path.is_file():
                    zipped.write(path, path.relative_to(self.sd.root))
        temporary.replace(archive)
