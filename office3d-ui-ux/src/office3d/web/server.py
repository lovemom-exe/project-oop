"""Máy chủ HTTP chuẩn (không thêm phụ thuộc ngoài) phục vụ Web Studio và REST API."""

from __future__ import annotations

import datetime as dt
import email.parser
import importlib.util
import json
import math
import mimetypes
import re
import shutil
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import numpy as np

from office3d.capture.frames import IMAGE_SUFFIXES, extract_frames, imread_unicode, list_images
from office3d.core import FurnitureItem, OrientedBox, PointCloud, Room, Scene
from office3d.core.scene import SCHEMA_VERSION, LayoutError, walls_from_polygon
from office3d.evaluate import compare_objects, compare_rooms, format_report
from office3d.layout import AxisAlignedBoxLayoutEstimator, PlaneFitLayoutEstimator
from office3d.objects import ImageCueObjectDetector
from office3d.pipeline import VIDEO_SUFFIXES, Pipeline, SceneDir
from office3d.reconstruct import OpenCvReconstructor
from office3d.scale import IdentityAligner, ModelMetricScaleEstimator
from office3d.synth import SyntheticRoomSpec, make_synthetic_room

WEB_VIDEO_SUFFIXES = {*VIDEO_SUFFIXES, ".webm"}
SCENE_ID_PATTERN = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$")


def _has_module(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


def _safe_float(value: Any, default: float) -> float:
    try:
        res = float(value)
    except (TypeError, ValueError):
        return default
    return res if math.isfinite(res) else default


def _read_scene_json(path: Path) -> Scene:
    return Scene.from_dict(json.loads(path.read_text(encoding="utf-8")))


def _write_scene_files(scene: Scene, sd: SceneDir) -> list[str]:
    """Lưu `layout.json` và xuất thêm `scene.glb` nếu môi trường có `trimesh`."""
    scene.validate()
    sd.root.mkdir(parents=True, exist_ok=True)
    text = json.dumps(scene.to_dict(), indent=2, ensure_ascii=False) + "\n"
    sd.layout.write_text(text, encoding="utf-8")
    written = ["layout.json"]
    if _has_module("trimesh") and _has_module("shapely"):
        from office3d.export import GltfExporter

        GltfExporter().export(scene, sd.root / GltfExporter.filename)
        written.append(GltfExporter.filename)
    return written


def _make_l_shape_room(
    width: float, depth: float, height: float, seed: int = 0
) -> tuple[PointCloud, Scene]:
    """Sinh phòng chữ L tổng hợp (đa giác lõm 6 đỉnh) để kiểm thử bố cục và va chạm tường."""
    w = max(3.6, width)
    d = max(3.2, depth)
    h = max(2.2, height)
    cut_x = round(w * 0.52, 2)
    cut_y = round(d * 0.50, 2)
    poly = [(0.0, 0.0), (w, 0.0), (w, cut_y), (cut_x, cut_y), (cut_x, d), (0.0, d)]
    room = Room(height=h, floor_polygon=poly, walls=walls_from_polygon(poly, 0.10))
    items = [
        FurnitureItem(
            "o0",
            "desk",
            OrientedBox(np.array([1.1, 0.65, 0.375]), np.array([1.4, 0.7, 0.75]), 0.0),
        ),
        FurnitureItem(
            "o1",
            "chair",
            OrientedBox(np.array([1.1, 1.35, 0.45]), np.array([0.55, 0.55, 0.9]), math.pi),
        ),
        FurnitureItem(
            "o2",
            "desk",
            OrientedBox(
                np.array([w - 1.1, 0.65, 0.375]),
                np.array([1.3, 0.65, 0.75]),
                0.0,
            ),
        ),
        FurnitureItem(
            "o3",
            "cabinet",
            OrientedBox(
                np.array([0.4, d - 0.8, 0.9]),
                np.array([0.5, 1.0, 1.8]),
                0.0,
            ),
        ),
        FurnitureItem(
            "o4",
            "sofa",
            OrientedBox(
                np.array([min(cut_x - 0.7, 1.5), d - 0.65, 0.4]),
                np.array([1.6, 0.8, 0.8]),
                0.0,
            ),
        ),
    ]
    rng = np.random.default_rng(seed)
    xs = rng.uniform(0.0, w, 6500)
    ys = rng.uniform(0.0, d, 6500)
    mask = ~((xs > cut_x) & (ys > cut_y))
    xs, ys = xs[mask], ys[mask]
    floor_pts = np.column_stack([xs, ys, np.zeros_like(xs)])
    ceil_pts = np.column_stack([xs, ys, np.full_like(xs, h)])
    wall_parts = []
    for wall in room.walls:
        n_u = max(20, round(wall.length / 0.05))
        n_v = max(15, round(h / 0.06))
        u = np.linspace(0.0, 1.0, n_u)
        v = np.linspace(0.0, h, n_v)
        uu, vv = np.meshgrid(u, v, indexing="ij")
        wx = wall.start[0] + uu.ravel() * (wall.end[0] - wall.start[0])
        wy = wall.start[1] + uu.ravel() * (wall.end[1] - wall.start[1])
        wall_parts.append(np.column_stack([wx, wy, vv.ravel()]))
    pts = np.vstack([floor_pts, ceil_pts, *wall_parts])
    pts += rng.normal(0.0, 0.005, pts.shape)
    colors = np.full((len(pts), 3), 0.82)
    scene = Scene(
        room=room,
        objects=items,
        provenance={"source": "synthetic_l_shape", "seed": seed, "noise_std": 0.005},
    )
    return PointCloud(pts, colors), scene


class Office3dService:
    """Điều phối thư mục cảnh và các bước xử lý cho giao diện web."""

    def __init__(self, scenes_dir: str | Path = "data/scenes") -> None:
        self.scenes_dir = Path(scenes_dir).resolve()
        self.scenes_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def sanitize_scene_id(raw: str) -> str:
        cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "-", raw.strip()).strip("-")
        if not cleaned or not SCENE_ID_PATTERN.match(cleaned):
            raise ValueError("tên cảnh không hợp lệ (chỉ dùng chữ cái, số, gạch ngang, gạch dưới)")
        return cleaned

    def resolve_scene_dir(self, scene_id: str, must_exist: bool = True) -> SceneDir:
        safe_id = self.sanitize_scene_id(scene_id)
        target = (self.scenes_dir / safe_id).resolve()
        if target.parent != self.scenes_dir:
            raise ValueError("đường dẫn cảnh vượt ngoài thư mục cho phép")
        if must_exist and not target.is_dir():
            raise FileNotFoundError(f"không tìm thấy cảnh: {safe_id}")
        return SceneDir(target)

    def health(self) -> dict[str, Any]:
        return {
            "ok": True,
            "schema_version": SCHEMA_VERSION,
            "scenes_dir": str(self.scenes_dir),
            "capabilities": {
                "cv2": _has_module("cv2"),
                "open3d": _has_module("open3d"),
                "trimesh": _has_module("trimesh") and _has_module("shapely"),
                "mapanything": _has_module("mapanything"),
            },
        }

    def _find_video(self, sd: SceneDir) -> Path | None:
        videos = sorted(
            p for p in sd.root.iterdir() if p.is_file() and p.suffix.lower() in WEB_VIDEO_SUFFIXES
        )
        return videos[0] if videos else None

    def describe_scene(self, scene_id: str) -> dict[str, Any]:
        sd = self.resolve_scene_dir(scene_id, must_exist=True)
        video = self._find_video(sd)
        frames = list_images(sd.frames) if sd.frames.is_dir() else []
        meta_path = sd.root / "frames_meta.json"
        frames_meta: dict[str, Any] = {}
        if meta_path.is_file():
            try:
                frames_meta = json.loads(meta_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                frames_meta = {}

        summary: dict[str, Any] | None = None
        if sd.layout.is_file():
            try:
                scene = _read_scene_json(sd.layout)
                dims = scene.room.dimensions()
                summary = {
                    "dimensions": [round(v, 3) for v in dims],
                    "area": round(scene.room.area, 2),
                    "wall_count": len(scene.room.walls),
                    "object_count": len(scene.objects),
                    "provenance": scene.provenance,
                }
            except (OSError, ValueError, KeyError, json.JSONDecodeError):
                summary = None

        frame_items = []
        per_frame = frames_meta.get("frames", {})
        for idx, path in enumerate(frames):
            info = per_frame.get(path.name, {})
            frame_items.append(
                {
                    "index": idx,
                    "name": path.name,
                    "url": f"/api/scenes/{sd.root.name}/files/frames/{path.name}",
                    "timestamp_s": info.get("timestamp_s"),
                    "sharpness": info.get("sharpness"),
                    "markers": info.get("markers", []),
                }
            )

        glb_path = sd.root / "scene.glb"
        return {
            "id": sd.root.name,
            "has_video": video is not None,
            "video_name": video.name if video else None,
            "video_url": f"/api/scenes/{sd.root.name}/files/{video.name}" if video else None,
            "frame_count": len(frames),
            "frames": frame_items,
            "detected_marker_ids": frames_meta.get("detected_marker_ids", []),
            "has_recon": (sd.recon / "cameras.json").is_file(),
            "has_points_metric": sd.points_metric.is_file(),
            "has_layout": sd.layout.is_file(),
            "has_glb": glb_path.is_file(),
            "glb_url": f"/api/scenes/{sd.root.name}/files/scene.glb"
            if glb_path.is_file()
            else None,
            "has_ground_truth": sd.ground_truth.is_file(),
            "summary": summary,
        }

    def list_scenes(self) -> list[dict[str, Any]]:
        scenes = []
        for entry in sorted(self.scenes_dir.iterdir()):
            if entry.is_dir() and SCENE_ID_PATTERN.match(entry.name):
                scenes.append(self.describe_scene(entry.name))
        return scenes

    def create_scene(self, name: str) -> dict[str, Any]:
        sd = self.resolve_scene_dir(name, must_exist=False)
        sd.root.mkdir(parents=True, exist_ok=True)
        return self.describe_scene(sd.root.name)

    def delete_scene(self, scene_id: str) -> None:
        sd = self.resolve_scene_dir(scene_id, must_exist=True)
        shutil.rmtree(sd.root)

    def delete_scene_video(self, scene_id: str, clear_frames: bool = False) -> dict[str, Any]:
        """Xoá video đầu vào đã tải lên của cảnh (tuỳ chọn xoá kèm thư mục frames/)."""
        sd = self.resolve_scene_dir(scene_id, must_exist=True)
        removed: list[str] = []
        for entry in list(sd.root.iterdir()):
            if entry.is_file() and entry.suffix.lower() in WEB_VIDEO_SUFFIXES:
                removed.append(entry.name)
                entry.unlink()
        if not removed:
            raise FileNotFoundError("cảnh hiện không có video nào để xoá")
        if clear_frames:
            self.delete_scene_frames(scene_id)
        return {"removed_videos": removed, "scene": self.describe_scene(sd.root.name)}

    def delete_scene_frames(self, scene_id: str) -> dict[str, Any]:
        """Xoá toàn bộ khung hình đã tách và metadata marker của cảnh."""
        sd = self.resolve_scene_dir(scene_id, must_exist=True)
        removed_count = 0
        if sd.frames.is_dir():
            removed_count = len(list_images(sd.frames))
            shutil.rmtree(sd.frames)
        meta_path = sd.root / "frames_meta.json"
        if meta_path.is_file():
            meta_path.unlink()
        return {"removed_frames": removed_count, "scene": self.describe_scene(sd.root.name)}

    def save_uploaded_file(
        self, scene_id: str, filename: str, data: bytes, clear_frames: bool = False
    ) -> dict[str, Any]:
        sd = self.resolve_scene_dir(scene_id, must_exist=False)
        sd.root.mkdir(parents=True, exist_ok=True)
        clean_name = Path(filename).name
        if not clean_name or clean_name in {".", ".."}:
            raise ValueError("tên file tải lên không hợp lệ")
        suffix = Path(clean_name).suffix.lower()

        if suffix in WEB_VIDEO_SUFFIXES:
            for old_video in sd.root.iterdir():
                if old_video.is_file() and old_video.suffix.lower() in WEB_VIDEO_SUFFIXES:
                    old_video.unlink()
            dest = sd.root / clean_name
            dest.write_bytes(data)
            return {"kind": "video", "filename": clean_name, "size_bytes": len(data)}

        if suffix in IMAGE_SUFFIXES:
            if clear_frames and sd.frames.is_dir():
                shutil.rmtree(sd.frames)
            sd.frames.mkdir(parents=True, exist_ok=True)
            dest = sd.frames / clean_name
            dest.write_bytes(data)
            return {"kind": "image", "filename": clean_name, "size_bytes": len(data)}

        if clean_name == "layout.json" or suffix == ".json":
            parsed = Scene.from_dict(json.loads(data.decode("utf-8")))
            if clean_name == "ground_truth.json":
                sd.ground_truth.write_text(
                    json.dumps(parsed.to_dict(), indent=2, ensure_ascii=False) + "\n",
                    encoding="utf-8",
                )
                return {"kind": "ground_truth", "filename": clean_name, "size_bytes": len(data)}
            _write_scene_files(parsed, sd)
            return {"kind": "layout", "filename": "layout.json", "size_bytes": len(data)}

        if suffix == ".ply":
            sd.points_metric.write_bytes(data)
            return {"kind": "pointcloud", "filename": "points_metric.ply", "size_bytes": len(data)}

        raise ValueError(f"định dạng file chưa hỗ trợ: {suffix or clean_name}")

    def extract_scene_frames(
        self,
        scene_id: str,
        fps: float = 2.0,
        max_side: int = 1024,
        drop_blurriest: float = 0.2,
    ) -> dict[str, Any]:
        sd = self.resolve_scene_dir(scene_id, must_exist=True)
        video = self._find_video(sd)
        if video is None:
            raise FileNotFoundError("cảnh chưa có video đầu vào để tách khung hình")
        if fps <= 0 or fps > 30:
            raise ValueError("fps phải nằm trong khoảng (0, 30]")
        if max_side < 128 or max_side > 4096:
            raise ValueError("max_side phải nằm trong [128, 4096]")
        if not 0.0 <= drop_blurriest < 1.0:
            raise ValueError("drop_blurriest phải nằm trong [0, 1)")

        if sd.frames.is_dir():
            for old_frame in sd.frames.glob("frame_*.jpg"):
                old_frame.unlink()
        extracted = extract_frames(
            video, sd.frames, fps=fps, max_side=max_side, drop_blurriest=drop_blurriest
        )
        marker_summary = self._annotate_frame_markers(sd, extracted)
        return {
            "scene": self.describe_scene(sd.root.name),
            "extracted_count": len(extracted),
            "markers": marker_summary,
        }

    def _annotate_frame_markers(
        self, sd: SceneDir, extracted_frames: list[Any] | None = None
    ) -> dict[str, Any]:
        from office3d.scale.aruco import detect_markers

        frames_info: dict[str, Any] = {}
        by_index = {f.path.name: f for f in (extracted_frames or [])}
        unique_ids: set[int] = set()
        observations = 0

        images = list_images(sd.frames) if sd.frames.is_dir() else []
        for path in images:
            img = imread_unicode(path)
            found = detect_markers(img) if img is not None else {}
            ids = sorted(found.keys())
            unique_ids.update(ids)
            observations += len(ids)
            f_obj = by_index.get(path.name)
            sharp = round(f_obj.sharpness, 1) if f_obj else None
            if sharp is None and img is not None:
                from office3d.capture.frames import sharpness

                sharp = round(sharpness(img), 1)
            frames_info[path.name] = {
                "timestamp_s": round(f_obj.timestamp_s, 2) if f_obj else None,
                "sharpness": sharp,
                "markers": ids,
            }

        meta = {
            "updated": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
            "detected_marker_ids": sorted(unique_ids),
            "total_observations": observations,
            "frames": frames_info,
        }
        (sd.root / "frames_meta.json").write_text(
            json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        return {
            "detected_marker_ids": sorted(unique_ids),
            "total_observations": observations,
            "frame_count": len(images),
        }

    def scan_markers(self, scene_id: str) -> dict[str, Any]:
        sd = self.resolve_scene_dir(scene_id, must_exist=True)
        summary = self._annotate_frame_markers(sd)
        return {"scene": self.describe_scene(sd.root.name), "markers": summary}

    @staticmethod
    def generate_marker_png(marker_id: int, side_mm: float = 150.0, dpi: int = 300) -> bytes:
        import cv2

        from office3d.scale.aruco import generate_marker

        if not 0 <= marker_id < 50:
            raise ValueError("id marker DICT_4X4_50 phải nằm trong [0, 49]")
        if not 20.0 <= side_mm <= 500.0:
            raise ValueError("side_mm phải nằm trong [20, 500]")
        if not 72 <= dpi <= 600:
            raise ValueError("dpi phải nằm trong [72, 600]")
        img = generate_marker(marker_id, side_mm=side_mm, dpi=dpi)
        ok, buf = cv2.imencode(".png", img)
        if not ok:
            raise RuntimeError("không mã hoá được ảnh PNG cho marker")
        return bytes(buf)

    def generate_synthetic(
        self,
        scene_id: str,
        width: float = 5.2,
        depth: float = 3.8,
        height: float = 2.7,
        shape: str = "rect",
        seed: int = 0,
        include_truth_objects: bool = True,
    ) -> dict[str, Any]:
        if width <= 1.5 or depth <= 1.5 or height <= 1.8:
            raise ValueError("kích thước phòng tối thiểu là 1.5 x 1.5 x 1.8 m")
        sd = self.resolve_scene_dir(scene_id, must_exist=False)
        sd.root.mkdir(parents=True, exist_ok=True)

        if shape == "l_shape":
            cloud, truth = _make_l_shape_room(width, depth, height, seed=seed)
        else:
            spec = SyntheticRoomSpec(width=width, depth=depth, height=height, seed=seed)
            cloud, truth = make_synthetic_room(spec)

        if _has_module("open3d"):
            cloud.save(sd.points_metric)
        else:
            np.savez_compressed(
                sd.root / "points_metric_fallback.npz",
                points=cloud.points,
                colors=cloud.colors if cloud.colors is not None else np.empty((0, 3)),
            )

        sd.ground_truth.write_text(
            json.dumps(truth.to_dict(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )

        if shape == "l_shape":
            built_room = truth.room
            layout_name = "synthetic_l_polygon"
        else:
            built_room = AxisAlignedBoxLayoutEstimator().estimate(cloud)
            layout_name = AxisAlignedBoxLayoutEstimator.name

        objects = list(truth.objects) if include_truth_objects else []
        built_scene = Scene(
            room=built_room,
            objects=objects,
            provenance={
                "created": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
                "layout": layout_name,
                "source": "synthetic",
                "shape": shape,
                "seed": seed,
            },
        )
        written = _write_scene_files(built_scene, sd)
        return {
            "scene": self.describe_scene(sd.root.name),
            "layout": built_scene.to_dict(),
            "point_count": len(cloud),
            "written_files": written,
        }

    def _load_metric_cloud(self, sd: SceneDir) -> PointCloud:
        if sd.points_metric.is_file() and _has_module("open3d"):
            return PointCloud.load(sd.points_metric)
        fallback = sd.root / "points_metric_fallback.npz"
        if fallback.is_file():
            arr = np.load(fallback)
            colors = arr["colors"] if len(arr["colors"]) else None
            return PointCloud(arr["points"], colors)
        raise FileNotFoundError("chưa có points_metric.ply (cần chạy bước 2-3 hoặc sinh phòng mẫu)")

    def build_scene(self, scene_id: str, layout_mode: str = "box") -> dict[str, Any]:
        sd = self.resolve_scene_dir(scene_id, must_exist=True)
        cloud = self._load_metric_cloud(sd)
        estimator = (
            AxisAlignedBoxLayoutEstimator() if layout_mode == "box" else PlaneFitLayoutEstimator()
        )
        room = estimator.estimate(cloud)
        existing_objects: list[FurnitureItem] = []
        if sd.layout.is_file():
            try:
                existing_objects = _read_scene_json(sd.layout).objects
            except (OSError, ValueError, KeyError, json.JSONDecodeError):
                existing_objects = []
        scene = Scene(
            room=room,
            objects=existing_objects,
            provenance={
                "created": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
                "layout": estimator.name,
            },
        )
        written = _write_scene_files(scene, sd)
        return {
            "scene": self.describe_scene(sd.root.name),
            "layout": scene.to_dict(),
            "written_files": written,
        }

    def reconstruct_scene(
        self,
        scene_id: str,
        reference_height_m: float = 2.8,
        marker_side_mm: float = 150.0,
        detect_openings: bool = True,
        detect_objects: bool = True,
        fps: float = 2.0,
    ) -> dict[str, Any]:
        """Mô phỏng và dựng phòng 3D trực tiếp từ bộ ảnh và/hoặc video đã tải lên."""
        if not 1.8 <= reference_height_m <= 8.0:
            raise ValueError("chiều cao trần tham chiếu phải nằm trong [1.8, 8.0] m")
        if not 20.0 <= marker_side_mm <= 500.0:
            raise ValueError("kích thước cạnh marker phải nằm trong [20, 500] mm")

        sd = self.resolve_scene_dir(scene_id, must_exist=True)
        has_extracted = sd.frames.is_dir() and any(sd.frames.glob("frame_*.jpg"))
        if self._find_video(sd) is not None and not has_extracted:
            self.extract_scene_frames(scene_id, fps=fps)

        images = list_images(sd.frames) if sd.frames.is_dir() else []
        if not images:
            raise ValueError("cần tải lên ít nhất 1 ảnh hoặc video trước khi dựng phòng 3D")

        marker_summary = self._annotate_frame_markers(sd)
        reconstructor = OpenCvReconstructor(
            reference_height_m=reference_height_m,
            marker_side_m=marker_side_mm / 1000.0,
        )
        detector = ImageCueObjectDetector() if detect_objects else None
        pipe = Pipeline(
            layout_estimator=AxisAlignedBoxLayoutEstimator(),
            reconstructor=reconstructor,
            scale_estimator=ModelMetricScaleEstimator(),
            aligner=IdentityAligner(),
            detector=detector,
            exporters=[],
        )

        if _has_module("open3d"):
            recon = pipe.reconstruct(sd, force=True)
            cloud, to_room = pipe.to_room_frame(sd, recon, force=True)
        else:
            recon = reconstructor.reconstruct(images)
            cloud = recon.cloud
            to_room = IdentityAligner().align(cloud)
            np.savez_compressed(
                sd.root / "points_metric_fallback.npz",
                points=cloud.points,
                colors=cloud.colors if cloud.colors is not None else np.empty((0, 3)),
            )

        scene = pipe.build_scene(
            cloud,
            recon,
            to_room,
            provenance={
                "source": "image_video_reconstruction",
                "reconstructor": recon.source,
                "scale_source": reconstructor.last_scale_source,
                "frame_count": len(images),
                "detected_markers": reconstructor.last_detected_markers,
            },
        )
        if detect_openings:
            scene.room.openings = reconstructor.detect_wall_openings(images, scene.room)

        written = _write_scene_files(scene, sd)
        return {
            "scene": self.describe_scene(sd.root.name),
            "layout": scene.to_dict(),
            "point_count": len(cloud),
            "frame_count": len(images),
            "scale_source": reconstructor.last_scale_source,
            "markers": marker_summary,
            "written_files": written,
        }

    def get_layout(self, scene_id: str) -> dict[str, Any]:
        sd = self.resolve_scene_dir(scene_id, must_exist=True)
        if not sd.layout.is_file():
            raise FileNotFoundError(f"cảnh {sd.root.name} chưa có layout.json")
        return _read_scene_json(sd.layout).to_dict()

    def save_layout(self, scene_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        sd = self.resolve_scene_dir(scene_id, must_exist=False)
        scene = Scene.from_dict(payload)
        written = _write_scene_files(scene, sd)
        return {
            "ok": True,
            "written_files": written,
            "scene": self.describe_scene(sd.root.name),
            "layout": scene.to_dict(),
        }

    def get_pointcloud_preview(self, scene_id: str, max_points: int = 12000) -> dict[str, Any]:
        sd = self.resolve_scene_dir(scene_id, must_exist=True)
        cloud = self._load_metric_cloud(sd)
        sampled = cloud.subsample(max(500, min(max_points, 50000)), seed=0)
        pts = np.round(sampled.points, 4).tolist()
        cols = (
            np.round(np.clip(sampled.colors, 0.0, 1.0), 3).tolist()
            if sampled.colors is not None
            else None
        )
        return {"total_points": len(cloud), "points": pts, "colors": cols}

    def evaluate_scene(self, scene_id: str) -> dict[str, Any]:
        sd = self.resolve_scene_dir(scene_id, must_exist=True)
        if not sd.layout.is_file() or not sd.ground_truth.is_file():
            raise FileNotFoundError("cần có cả layout.json và ground_truth.json để đánh giá sai số")
        estimated = _read_scene_json(sd.layout)
        truth = _read_scene_json(sd.ground_truth)
        room_err = compare_rooms(estimated.room, truth.room)
        obj_rep = compare_objects(estimated.objects, truth.objects)
        return {
            "estimated_dims": [round(v, 4) for v in room_err.estimated],
            "truth_dims": [round(v, 4) for v in room_err.truth],
            "relative_errors": [round(v, 5) for v in room_err.relative],
            "max_relative": round(room_err.max_relative, 5),
            "gate2_passed": room_err.max_relative <= 0.03,
            "objects": {
                "matched": obj_rep.matched,
                "truth_count": obj_rep.truth_count,
                "estimated_count": obj_rep.estimated_count,
                "recall": round(obj_rep.recall, 4),
                "precision": None if math.isnan(obj_rep.precision) else round(obj_rep.precision, 4),
                "mean_center_error_m": (
                    None
                    if math.isnan(obj_rep.mean_center_error_m)
                    else round(obj_rep.mean_center_error_m, 4)
                ),
                "mean_size_error_m": (
                    None
                    if math.isnan(obj_rep.mean_size_error_m)
                    else round(obj_rep.mean_size_error_m, 4)
                ),
            },
            "report_text": format_report(estimated, truth),
        }

    def resolve_scene_file(self, scene_id: str, rel_path: str) -> Path:
        sd = self.resolve_scene_dir(scene_id, must_exist=True)
        candidate = (sd.root / rel_path).resolve()
        if sd.root not in candidate.parents and candidate != sd.root:
            raise ValueError("đường dẫn file không hợp lệ")
        if not candidate.is_file():
            raise FileNotFoundError(rel_path)
        return candidate


def _parse_multipart_files(content_type: str, body: bytes) -> list[tuple[str, bytes]]:
    """Tách danh sách `(filename, payload)` từ gói `multipart/form-data` bằng thư viện chuẩn."""
    raw_msg = f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode() + body
    msg = email.parser.BytesParser().parsebytes(raw_msg)
    if not msg.is_multipart():
        raise ValueError("gói dữ liệu tải lên không đúng chuẩn multipart/form-data")
    files: list[tuple[str, bytes]] = []
    for part in msg.iter_parts():
        filename = part.get_filename()
        payload = part.get_payload(decode=True)
        if filename and payload is not None:
            files.append((filename, payload))
    return files


class Office3dRequestHandler(BaseHTTPRequestHandler):
    """Xử lý REST API `/api/...` và phục vụ tệp tĩnh của trình chỉnh sửa nếu có."""

    service: Office3dService
    static_dir: Path | None = None

    def log_message(self, fmt: str, *args: Any) -> None:
        return

    def _send_cors(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Filename")

    def _send_json(self, status: int, data: Any) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self._send_cors()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_bytes(
        self, status: int, data: bytes, content_type: str, download_name: str | None = None
    ) -> None:
        self.send_response(status)
        self._send_cors()
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        if download_name:
            self.send_header("Content-Disposition", f'inline; filename="{download_name}"')
        self.end_headers()
        self.wfile.write(data)

    def _read_body(self) -> bytes:
        length = int(self.headers.get("Content-Length", "0"))
        return self.rfile.read(length) if length > 0 else b""

    def _read_json_body(self) -> dict[str, Any]:
        raw = self._read_body()
        if not raw:
            return {}
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("dữ liệu JSON gửi lên phải là một object")
        return data

    def do_OPTIONS(self) -> None:
        self.send_response(HTTPStatus.NO_CONTENT)
        self._send_cors()
        self.end_headers()

    def do_GET(self) -> None:
        self._dispatch("GET")

    def do_POST(self) -> None:
        self._dispatch("POST")

    def do_PUT(self) -> None:
        self._dispatch("PUT")

    def do_DELETE(self) -> None:
        self._dispatch("DELETE")

    def _dispatch(self, method: str) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)
        try:
            if path.startswith("/api/"):
                self._handle_api(method, path, query)
            elif method == "GET":
                self._handle_static(path)
            else:
                self._send_json(
                    HTTPStatus.METHOD_NOT_ALLOWED, {"error": "phương thức không hỗ trợ"}
                )
        except FileNotFoundError as exc:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": str(exc)})
        except (LayoutError, ValueError, json.JSONDecodeError) as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        except NotImplementedError as exc:
            self._send_json(HTTPStatus.NOT_IMPLEMENTED, {"error": f"Chưa cài đặt: {exc}"})
        except Exception as exc:
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})

    def _handle_api(self, method: str, path: str, query: dict[str, list[str]]) -> None:
        parts = [urllib.parse.unquote(p) for p in path.strip("/").split("/") if p]
        # parts[0] == "api"
        if parts == ["api", "health"] and method == "GET":
            self._send_json(HTTPStatus.OK, self.service.health())
            return

        if len(parts) == 3 and parts[:2] == ["api", "markers"] and method == "GET":
            name = parts[2]
            marker_id = int(name.removesuffix(".png"))
            side_mm = _safe_float(query.get("side_mm", ["150"])[0], 150.0)
            dpi = int(_safe_float(query.get("dpi", ["300"])[0], 300.0))
            png = self.service.generate_marker_png(marker_id, side_mm=side_mm, dpi=dpi)
            dl = f"aruco_4x4_{marker_id:02d}_{side_mm:g}mm.png"
            self._send_bytes(HTTPStatus.OK, png, "image/png", download_name=dl)
            return

        if parts == ["api", "scenes"]:
            if method == "GET":
                self._send_json(HTTPStatus.OK, {"scenes": self.service.list_scenes()})
                return
            if method == "POST":
                body = self._read_json_body()
                created = self.service.create_scene(str(body.get("name", "")))
                self._send_json(HTTPStatus.CREATED, {"scene": created})
                return

        if len(parts) >= 3 and parts[1] == "scenes":
            scene_id = parts[2]
            tail = parts[3:]

            if not tail:
                if method == "GET":
                    self._send_json(HTTPStatus.OK, {"scene": self.service.describe_scene(scene_id)})
                    return
                if method == "DELETE":
                    self.service.delete_scene(scene_id)
                    self._send_json(HTTPStatus.OK, {"ok": True})
                    return

            if tail == ["upload"] and method == "POST":
                self._handle_upload(scene_id, query)
                return

            if tail == ["video"] and method == "DELETE":
                clear_frames = query.get("clear_frames", ["0"])[0] in {"1", "true"}
                res = self.service.delete_scene_video(scene_id, clear_frames=clear_frames)
                self._send_json(HTTPStatus.OK, res)
                return

            if tail == ["frames"] and method == "DELETE":
                self._send_json(HTTPStatus.OK, self.service.delete_scene_frames(scene_id))
                return

            if tail == ["frames"] and method == "POST":
                body = self._read_json_body()
                res = self.service.extract_scene_frames(
                    scene_id,
                    fps=_safe_float(body.get("fps"), 2.0),
                    max_side=int(_safe_float(body.get("max_side"), 1024)),
                    drop_blurriest=_safe_float(body.get("drop_blurriest"), 0.2),
                )
                self._send_json(HTTPStatus.OK, res)
                return

            if tail == ["detect-markers"] and method == "POST":
                self._send_json(HTTPStatus.OK, self.service.scan_markers(scene_id))
                return

            if tail == ["synth"] and method == "POST":
                body = self._read_json_body()
                res = self.service.generate_synthetic(
                    scene_id,
                    width=_safe_float(body.get("width"), 5.2),
                    depth=_safe_float(body.get("depth"), 3.8),
                    height=_safe_float(body.get("height"), 2.7),
                    shape=str(body.get("shape", "rect")),
                    seed=int(_safe_float(body.get("seed"), 0)),
                    include_truth_objects=bool(body.get("include_objects", True)),
                )
                self._send_json(HTTPStatus.OK, res)
                return

            if tail == ["build"] and method == "POST":
                body = self._read_json_body()
                mode = str(body.get("layout", "box"))
                self._send_json(HTTPStatus.OK, self.service.build_scene(scene_id, mode))
                return

            if tail == ["reconstruct"] and method == "POST":
                body = self._read_json_body()
                res = self.service.reconstruct_scene(
                    scene_id,
                    reference_height_m=_safe_float(body.get("reference_height_m"), 2.8),
                    marker_side_mm=_safe_float(body.get("marker_side_mm"), 150.0),
                    detect_openings=bool(body.get("detect_openings", True)),
                    detect_objects=bool(body.get("detect_objects", True)),
                    fps=_safe_float(body.get("fps"), 2.0),
                )
                self._send_json(HTTPStatus.OK, res)
                return

            if tail == ["layout"]:
                if method == "GET":
                    self._send_json(HTTPStatus.OK, self.service.get_layout(scene_id))
                    return
                if method == "PUT":
                    body = self._read_json_body()
                    self._send_json(HTTPStatus.OK, self.service.save_layout(scene_id, body))
                    return

            if tail == ["pointcloud"] and method == "GET":
                max_pts = int(_safe_float(query.get("max_points", ["12000"])[0], 12000))
                self._send_json(
                    HTTPStatus.OK, self.service.get_pointcloud_preview(scene_id, max_pts)
                )
                return

            if tail == ["evaluate"] and method == "POST":
                self._send_json(HTTPStatus.OK, self.service.evaluate_scene(scene_id))
                return

            if len(tail) >= 2 and tail[0] == "files" and method == "GET":
                rel = "/".join(tail[1:])
                file_path = self.service.resolve_scene_file(scene_id, rel)
                mime = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
                if file_path.suffix.lower() == ".glb":
                    mime = "model/gltf-binary"
                self._send_bytes(
                    HTTPStatus.OK,
                    file_path.read_bytes(),
                    mime,
                    download_name=file_path.name,
                )
                return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": f"không tìm thấy endpoint {path}"})

    def _handle_upload(self, scene_id: str, query: dict[str, list[str]]) -> None:
        content_type = self.headers.get("Content-Type", "")
        raw_body = self._read_body()
        clear_first = query.get("clear_frames", ["0"])[0] in {"1", "true"}
        uploaded = []
        if content_type.startswith("multipart/form-data"):
            files = _parse_multipart_files(content_type, raw_body)
            if not files:
                raise ValueError("không tìm thấy file nào trong gói tải lên")
            for idx, (fname, payload) in enumerate(files):
                uploaded.append(
                    self.service.save_uploaded_file(
                        scene_id, fname, payload, clear_frames=clear_first and idx == 0
                    )
                )
        else:
            raw_name = urllib.parse.unquote(self.headers.get("X-Filename", ""))
            if not raw_name:
                raise ValueError("thiếu header X-Filename hoặc multipart/form-data")
            uploaded.append(
                self.service.save_uploaded_file(
                    scene_id, raw_name, raw_body, clear_frames=clear_first
                )
            )
        self._send_json(
            HTTPStatus.OK,
            {"uploaded": uploaded, "scene": self.service.describe_scene(scene_id)},
        )

    def _handle_static(self, path: str) -> None:
        if self.static_dir is None or not self.static_dir.is_dir():
            self._send_json(
                HTTPStatus.OK,
                {
                    "service": "office3d-api",
                    "message": "Máy chủ API đang chạy. Mở Vite dev server hoặc build editor/dist.",
                },
            )
            return
        rel = path.lstrip("/") or "index.html"
        target = (self.static_dir / rel).resolve()
        if self.static_dir not in target.parents and target != self.static_dir:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "đường dẫn không hợp lệ"})
            return
        if not target.is_file():
            target = self.static_dir / "index.html"
        if not target.is_file():
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "chưa có bản build giao diện"})
            return
        mime = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        self._send_bytes(HTTPStatus.OK, target.read_bytes(), mime)


def create_server(
    host: str = "127.0.0.1",
    port: int = 8000,
    scenes_dir: str | Path = "data/scenes",
    static_dir: str | Path | None = None,
) -> ThreadingHTTPServer:
    """Tạo `ThreadingHTTPServer` gắn sẵn `Office3dService` và thư mục giao diện tĩnh."""
    service = Office3dService(scenes_dir=scenes_dir)
    resolved_static = Path(static_dir).resolve() if static_dir else None

    class BoundHandler(Office3dRequestHandler):
        pass

    BoundHandler.service = service
    BoundHandler.static_dir = resolved_static
    return ThreadingHTTPServer((host, port), BoundHandler)


def run_server(
    host: str = "127.0.0.1",
    port: int = 8000,
    scenes_dir: str | Path = "data/scenes",
    static_dir: str | Path | None = "editor/dist",
) -> None:
    """Khởi chạy vòng lặp phục vụ HTTP cho Web Studio."""
    static_path = Path(static_dir) if static_dir and Path(static_dir).is_dir() else None
    server = create_server(host=host, port=port, scenes_dir=scenes_dir, static_dir=static_path)
    actual_host, actual_port = server.server_address[:2]
    print(f"office3d Web API đang chạy tại http://{actual_host}:{actual_port}")
    print(f"  Thư mục cảnh: {Path(scenes_dir).resolve()}")
    if static_path:
        print(f"  Giao diện tĩnh: {static_path.resolve()}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nĐã dừng máy chủ office3d.")
    finally:
        server.server_close()
