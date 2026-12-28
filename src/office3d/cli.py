"""Dòng lệnh `office3d`. Chạy `office3d <lệnh> --help` để xem tham số."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path


def _make_layout(name: str):
    from office3d.layout import AxisAlignedBoxLayoutEstimator, PlaneFitLayoutEstimator

    return AxisAlignedBoxLayoutEstimator() if name == "box" else PlaneFitLayoutEstimator()


def _make_aligner(name: str, up_hint: list[float] | None = None):
    from office3d.scale import IdentityAligner, ManhattanAligner

    return IdentityAligner() if name == "identity" else ManhattanAligner(up_hint=up_hint)


def _make_scale(name: str, marker_side_m: float):
    from office3d.scale import ArucoScaleEstimator, ModelMetricScaleEstimator

    return ModelMetricScaleEstimator() if name == "model" else ArucoScaleEstimator(marker_side_m)


def _cmd_frames(args: argparse.Namespace) -> None:
    from office3d.capture import extract_frames

    frames = extract_frames(args.video, args.out, args.fps, args.max_side, args.drop_blurriest)
    print(f"Đã ghi {len(frames)} khung hình vào {args.out}")


def _cmd_markers(args: argparse.Namespace) -> None:
    from office3d.scale import save_markers

    paths = save_markers(args.out, args.ids, args.side_mm, args.dpi)
    print(f"Đã ghi {len(paths)} marker vào {args.out}. In ở {args.dpi} dpi, tỉ lệ 100 %,")
    print(f"rồi đo lại cạnh ô đen bằng thước: phải đúng {args.side_mm} mm.")


def _cmd_synth(args: argparse.Namespace) -> None:
    from office3d.export import JsonExporter
    from office3d.pipeline import SceneDir
    from office3d.synth import SyntheticRoomSpec, make_synthetic_room

    spec = SyntheticRoomSpec(args.width, args.depth, args.height, seed=args.seed)
    cloud, truth = make_synthetic_room(spec)
    sd = SceneDir(args.scene_dir)
    cloud.save(sd.points_metric)
    JsonExporter().export(truth, sd.ground_truth)
    print(f"Phòng tổng hợp {spec.width} x {spec.depth} x {spec.height} m, {len(cloud)} điểm")
    print(f"  {sd.points_metric}\n  {sd.ground_truth}")


def _cmd_reconstruct(args: argparse.Namespace) -> None:
    from office3d.pipeline import Pipeline, SceneDir
    from office3d.reconstruct import MapAnythingReconstructor

    pipeline = Pipeline(
        _make_layout("box"),
        reconstructor=MapAnythingReconstructor(model_id=args.model, minibatch_size=args.minibatch),
    )
    start = time.perf_counter()
    recon = pipeline.reconstruct(SceneDir(args.scene_dir), args.max_images, force=args.force)
    print(
        f"{len(recon.image_paths)} ảnh, {len(recon.cloud)} điểm,"
        f" {time.perf_counter() - start:.0f} giây, nguồn {recon.source}"
    )


def _cmd_align(args: argparse.Namespace) -> None:
    from office3d.pipeline import Pipeline, SceneDir
    from office3d.reconstruct import Reconstruction

    pipeline = Pipeline(
        _make_layout("box"),
        scale_estimator=_make_scale(args.scale, args.marker_side_m),
        aligner=_make_aligner(args.aligner),
    )
    sd = SceneDir(args.scene_dir)
    cloud, transform = pipeline.to_room_frame(sd, Reconstruction.load(sd.recon), force=True)
    if args.scale == "aruco":
        estimator = pipeline.scale_estimator
        print(
            f"ArUco: {len(estimator.observations())} lần đo, độ lệch {estimator.relative_std:.2%}"
        )
    lo, hi = cloud.bounds(0.5)
    print(f"Hệ số tỉ lệ {transform.scale:.4f}; hộp bao (m): {(hi - lo).round(3).tolist()}")


def _cmd_build(args: argparse.Namespace) -> None:
    from office3d.export import default_exporters
    from office3d.pipeline import Pipeline, SceneDir

    exporters = default_exporters(glb=args.formats != "2d", asset_root=args.assets)
    pipeline = Pipeline(_make_layout(args.layout), exporters=exporters)
    scene = pipeline.run_from_metric_cloud(SceneDir(args.scene_dir))
    x, y, z = scene.room.dimensions()
    print(f"Phòng {x:.3f} x {y:.3f} x {z:.3f} m, {len(scene.objects)} đồ vật")


def _cmd_floorplan(args: argparse.Namespace) -> None:
    from office3d.export import default_exporters, load_scene
    from office3d.pipeline import Pipeline, SceneDir

    sd = SceneDir(args.scene_dir)
    sd.root.mkdir(parents=True, exist_ok=True)
    pipeline = Pipeline(
        _make_layout("plane"),
        aligner=None if args.layout_json else _make_aligner(args.aligner, args.up),
        exporters=default_exporters(args.glb, args.pixels_per_meter),
    )
    if args.layout_json:
        scene = load_scene(args.layout_json)
        pipeline.export(scene, sd)
    else:
        if args.input:
            pipeline.import_cloud(sd, args.input, args.scale_factor)
        scene = pipeline.run_from_metric_cloud(sd)
    print(f"Mặt bằng: {scene.room.area:.3f} m2, {len(scene.room.walls)} tường")
    print(f"  {sd.floorplan_svg}\n  {sd.floorplan_png}\n  {sd.layout}")
    if not scene.objects:
        print("Chưa phát hiện đồ vật; mặt bằng hiện chỉ có cấu trúc phòng.")


def _cmd_download(args: argparse.Namespace) -> None:
    from office3d.datasets import BUNDLEFUSION_OFFICE3, DatasetDownloader

    if args.sample:
        print(DatasetDownloader().sample(args.out, args.max_images))
        return
    files = BUNDLEFUSION_OFFICE3
    if args.mesh_only:
        files = tuple(source for source in files if source.name.endswith(".ply"))
    print(DatasetDownloader().download(args.out, files))


def _cmd_evaluate(args: argparse.Namespace) -> None:
    from office3d.evaluate import compare_rooms, format_report
    from office3d.export import load_scene

    estimated, truth = load_scene(args.layout), load_scene(args.ground_truth)
    print(format_report(estimated, truth))
    error = compare_rooms(estimated.room, truth.room).max_relative
    if args.max_room_error is not None and error > args.max_room_error:
        print(f"KHÔNG ĐẠT: sai số phòng {error:.2%} > {args.max_room_error:.2%}")
        sys.exit(1)


def _cmd_schema(args: argparse.Namespace) -> None:
    from office3d.export import load_scene

    scene = load_scene(args.layout)
    print(json.dumps({"ok": True, "objects": len(scene.objects)}, ensure_ascii=False))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="office3d", description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("frames", help="bước 1: tách khung hình từ video")
    s.add_argument("video", type=Path)
    s.add_argument("out", type=Path)
    s.add_argument("--fps", type=float, default=2.0)
    s.add_argument("--max-side", type=int, default=1024)
    s.add_argument("--drop-blurriest", type=float, default=0.2)
    s.set_defaults(func=_cmd_frames)

    s = sub.add_parser("markers", help="sinh marker ArUco để in")
    s.add_argument("out", type=Path)
    s.add_argument("--ids", type=int, nargs="+", default=[0, 1, 2, 3])
    s.add_argument("--side-mm", type=float, default=150.0)
    s.add_argument("--dpi", type=int, default=300)
    s.set_defaults(func=_cmd_markers)

    s = sub.add_parser("synth", help="sinh phòng tổng hợp có đáp án")
    s.add_argument("scene_dir", type=Path)
    s.add_argument("--width", type=float, default=5.2)
    s.add_argument("--depth", type=float, default=3.8)
    s.add_argument("--height", type=float, default=2.7)
    s.add_argument("--seed", type=int, default=0)
    s.set_defaults(func=_cmd_synth)

    s = sub.add_parser("reconstruct", help="bước 2: MapAnything (cần GPU và extra recon)")
    s.add_argument("scene_dir", type=Path)
    s.add_argument("--max-images", type=int, default=None)
    s.add_argument("--model", default="facebook/map-anything-apache")
    s.add_argument("--minibatch", type=int, default=1)
    s.add_argument("--force", action="store_true")
    s.set_defaults(func=_cmd_reconstruct)

    s = sub.add_parser("align", help="bước 3: quy về mét và căn trục phòng")
    s.add_argument("scene_dir", type=Path)
    s.add_argument("--scale", choices=["model", "aruco"], default="model")
    s.add_argument("--marker-side-m", type=float, default=0.15)
    s.add_argument("--aligner", choices=["identity", "manhattan"], default="identity")
    s.set_defaults(func=_cmd_align)

    s = sub.add_parser("build", help="bước 4-7 từ points_metric.ply: ra layout.json và scene.glb")
    s.add_argument("scene_dir", type=Path)
    s.add_argument("--layout", choices=["box", "plane"], default="box")
    s.add_argument("--assets", type=Path, default=None)
    s.add_argument("--formats", choices=["2d", "all"], default="all")
    s.set_defaults(func=_cmd_build)

    s = sub.add_parser("floorplan", help="xuất mặt bằng SVG/PNG/JSON, thêm GLB nếu cần")
    s.add_argument("scene_dir", type=Path)
    source = s.add_mutually_exclusive_group()
    source.add_argument("--input", type=Path, help="PLY đầu vào, mặc định đơn vị mét")
    source.add_argument("--layout-json", type=Path, help="vẽ từ layout đã có, giữ đồ vật")
    s.add_argument("--scale-factor", type=float, default=1.0, help="đổi đơn vị PLY sang mét")
    s.add_argument("--aligner", choices=["manhattan", "identity"], default="manhattan")
    s.add_argument("--up", type=float, nargs=3, help="vector hướng lên trong hệ PLY đầu vào")
    s.add_argument("--pixels-per-meter", type=float, default=120)
    s.add_argument("--glb", action="store_true")
    s.set_defaults(func=_cmd_floorplan)

    s = sub.add_parser("download-data", help="tải BundleFusion office3 và ghi nguồn/hash")
    s.add_argument("out", type=Path, nargs="?", default=Path("data/raw/bundlefusion"))
    selection = s.add_mutually_exclusive_group()
    selection.add_argument("--mesh-only", action="store_true")
    selection.add_argument("--sample", action="store_true", help="chỉ lấy RGB mẫu và đỉnh 3D")
    s.add_argument("--max-images", type=int, default=30)
    s.set_defaults(func=_cmd_download)

    s = sub.add_parser("evaluate", help="so layout.json với đáp án")
    s.add_argument("layout", type=Path)
    s.add_argument("ground_truth", type=Path)
    s.add_argument("--max-room-error", type=float, default=None, help="ví dụ 0.03 cho 3 %%")
    s.set_defaults(func=_cmd_evaluate)

    s = sub.add_parser("check", help="kiểm tra một file layout.json có hợp lệ không")
    s.add_argument("layout", type=Path)
    s.set_defaults(func=_cmd_schema)
    return p


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    try:
        args.func(args)
    except NotImplementedError as exc:
        print(f"Chưa cài đặt: {exc}", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
