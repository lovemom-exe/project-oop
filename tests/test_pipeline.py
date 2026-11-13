import numpy as np
import pytest
import trimesh

from office3d.cli import main
from office3d.core import PointCloud, Pose, Similarity
from office3d.core.geometry import Intrinsics
from office3d.evaluate import compare_objects, compare_rooms
from office3d.export import GltfExporter, load_scene
from office3d.layout import AxisAlignedBoxLayoutEstimator
from office3d.pipeline import Pipeline, SceneDir
from office3d.reconstruct import Reconstruction
from office3d.scale import IdentityAligner, ManualDistanceScaleEstimator
from office3d.synth import make_synthetic_room, scramble


def test_baseline_layout_on_synthetic_room_within_gate():
    cloud, truth = make_synthetic_room()
    room = AxisAlignedBoxLayoutEstimator().estimate(cloud)
    assert compare_rooms(room, truth.room).max_relative < 0.03  # cổng 2 của lộ trình


def test_scramble_then_known_transform_restores_scale():
    cloud, truth = make_synthetic_room()
    scrambled, transform = scramble(cloud, seed=5)
    restored = scrambled.transformed(transform.inverse())
    room = AxisAlignedBoxLayoutEstimator().estimate(restored)
    assert compare_rooms(room, truth.room).max_relative < 0.03


def test_object_matching_report():
    _, truth = make_synthetic_room()
    report = compare_objects(truth.objects[:4], truth.objects)
    assert report.matched == 4 and report.recall == pytest.approx(4 / 6) and report.precision == 1.0
    assert report.mean_center_error_m == pytest.approx(0.0)


def test_gltf_export_is_y_up_with_named_nodes(tmp_path):
    _, truth = make_synthetic_room()
    path = GltfExporter().export(truth, tmp_path / "scene.glb")
    loaded = trimesh.load(path)
    names = set(loaded.graph.nodes_geometry)
    assert {"floor", "wall_w0", "o0_desk", "o4_cabinet"} <= names
    lo, hi = loaded.bounds
    # Trục Y của glTF là chiều cao phòng 2.7 m; trục Z là -y của phòng (độ sâu 3.8 m).
    assert hi[1] == pytest.approx(2.7, abs=1e-6)
    assert hi[2] - lo[2] == pytest.approx(3.8 + 2 * 0.10, abs=1e-6)


def test_pipeline_steps_3_to_7_with_manual_scale(tmp_path):
    cloud, truth = make_synthetic_room()
    # Giả lập đầu ra tái tạo: chỉ mất tỉ lệ (hệ trục đúng), tỉ lệ 1/2.5.
    raw = cloud.transformed(Similarity(scale=0.4))
    recon = Reconstruction(
        [tmp_path / "frame_00000.jpg"],
        [Pose(np.eye(4))],
        [Intrinsics(500, 500, 320, 240, 640, 480)],
        raw,
    )
    # Hai đỉnh sàn đối diện trong hệ tái tạo, khoảng cách thật đo bằng thước.
    a, b = np.array([0, 0, 0]) * 0.4, np.array([5.2, 0, 0]) * 0.4
    pipeline = Pipeline(
        AxisAlignedBoxLayoutEstimator(),
        scale_estimator=ManualDistanceScaleEstimator(a, b, 5.2),
        aligner=IdentityAligner(),
    )
    sd = SceneDir(tmp_path)
    recon.save(sd.recon)
    loaded = Reconstruction.load(sd.recon)
    metric, transform = pipeline.to_room_frame(sd, loaded)
    assert transform.scale == pytest.approx(2.5)
    assert sd.points_metric.exists() and sd.to_room.exists()
    scene = pipeline.build_scene(metric)
    pipeline.export(scene, sd)
    assert compare_rooms(load_scene(sd.layout).room, truth.room).max_relative < 0.03
    assert (tmp_path / "scene.glb").stat().st_size > 0


def test_cli_synth_build_evaluate(tmp_path, capsys):
    main(["synth", str(tmp_path)])
    main(["build", str(tmp_path)])
    main(
        [
            "evaluate",
            str(tmp_path / "layout.json"),
            str(tmp_path / "ground_truth.json"),
            "--max-room-error",
            "0.03",
        ]
    )
    out = capsys.readouterr().out
    assert "sai" in out and "KHÔNG ĐẠT" not in out


def test_unimplemented_steps_fail_clearly(tmp_path, monkeypatch):
    # Bước "plane" đã được cài (T04); giả lập một bước chưa cài để giữ ý nghĩa kiểm thử.
    from office3d.layout import PlaneFitLayoutEstimator

    def not_ready(self, cloud):
        raise NotImplementedError("bước giả lập chưa cài")

    monkeypatch.setattr(PlaneFitLayoutEstimator, "estimate", not_ready)
    main(["synth", str(tmp_path)])
    with pytest.raises(SystemExit) as exc:
        main(["build", str(tmp_path), "--layout", "plane"])
    assert exc.value.code == 2


def test_point_cloud_ply_roundtrip(tmp_path):
    cloud = PointCloud(np.random.default_rng(0).uniform(size=(100, 3)), np.full((100, 3), 0.5))
    cloud.save(tmp_path / "c.ply")
    loaded = PointCloud.load(tmp_path / "c.ply")
    np.testing.assert_allclose(loaded.points, cloud.points, atol=1e-6)
    np.testing.assert_allclose(loaded.colors, cloud.colors, atol=1e-2)
