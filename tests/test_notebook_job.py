import json
import zipfile
from pathlib import Path

import cv2
import numpy as np
import pytest

from office3d.core import Intrinsics, Pose, Similarity
from office3d.notebook import NotebookJob
from office3d.reconstruct import Reconstruction, Reconstructor
from office3d.synth import SyntheticRoomSpec, make_synthetic_room


class SyntheticReconstructor(Reconstructor):
    name = "synthetic_fake"

    def __init__(self):
        self.calls = 0

    def reconstruct(self, image_paths):
        self.calls += 1
        cloud, _ = make_synthetic_room(SyntheticRoomSpec(spacing=0.1))
        count = len(image_paths)
        return Reconstruction(
            image_paths,
            [Pose(np.eye(4)) for _ in range(count)],
            [Intrinsics(30, 30, 16, 12, 32, 24)] * count,
            cloud,
            depths=np.ones((count, 24, 32)),
            is_metric=True,
            source=self.name,
        )


def test_notebook_job_exports_and_can_resume_without_running_model(tmp_path):
    source = tmp_path / "images"
    source.mkdir()
    for index in range(5):
        cv2.imwrite(str(source / f"{index}.jpg"), np.zeros((24, 32, 3), np.uint8))
    fake = SyntheticReconstructor()
    job = NotebookJob(
        source,
        tmp_path / "scene",
        max_images=3,
        up_hint=[0, 0, 1],
        reconstructor=fake,
        export_glb=True,
    )
    result = job.run()
    assert fake.calls == 1
    assert result.metrics["n_images"] == 3
    assert result.metrics["n_objects"] == 0
    assert result.scene.provenance["objects_status"] == "not_detected"
    assert result.metrics["metric_scale_verified"] is False
    with zipfile.ZipFile(result.archive) as archive:
        names = set(archive.namelist())
        assert {
            "layout.json",
            "floorplan.svg",
            "floorplan.png",
            "scene.glb",
            "recon/cameras.json",
            "recon/depths.npz",
            "metrics.json",
        } <= names
        assert "frames/frame_00000.jpg" in names
        unpacked = tmp_path / "restored"
        archive.extractall(unpacked)
    restored = Reconstruction.load(unpacked / "recon")
    assert all(Path(path).exists() for path in restored.image_paths)
    assert restored.depths.shape == (3, 24, 32)
    again = job.run()
    assert fake.calls == 1
    assert again.metrics["reconstruction_cached"] is True
    assert "| 3 |" in again.markdown_row()
    assert json.loads((result.directory / "metrics.json").read_text())["n_walls"] == 4
    with pytest.raises(ValueError, match="thay đổi"):
        NotebookJob(source, tmp_path / "scene", max_images=2, reconstructor=fake).run()


def test_ply_job_needs_no_model(tmp_path):
    cloud, _ = make_synthetic_room(SyntheticRoomSpec(spacing=0.1))
    source = tmp_path / "input.ply"
    cloud.save(source)
    result = NotebookJob(source, tmp_path / "ply_scene", up_hint=[0, 0, 1]).run()
    assert result.metrics["gpu"] == "CPU"
    assert result.metrics["n_images"] == 0
    assert (result.directory / "floorplan.png").is_file()
    assert result.archive.is_file()


def test_notebook_archive_excludes_unrelated_input_files(tmp_path):
    cloud, _ = make_synthetic_room(SyntheticRoomSpec(spacing=0.1))
    source = tmp_path / "input.ply"
    cloud.save(source)
    directory = tmp_path / "scene"
    directory.mkdir()
    (directory / "unrelated-video.mp4").write_bytes(b"not a result")
    (directory / "recon").mkdir()
    (directory / "recon/stale.json").write_text("{}")
    result = NotebookJob(source, directory, up_hint=[0, 0, 1]).run()
    with zipfile.ZipFile(result.archive) as archive:
        assert "unrelated-video.mp4" not in archive.namelist()
        assert "recon/stale.json" not in archive.namelist()
        assert "floorplan.svg" in archive.namelist()


def make_rgb_source(tmp_path):
    source = tmp_path / "images"
    (source / "rgb").mkdir(parents=True)
    for index in range(3):
        cv2.imwrite(str(source / "rgb" / f"{index}.jpg"), np.zeros((24, 32, 3), np.uint8))
    return source


def test_notebook_detects_edited_nested_rgb_before_reusing_reconstruction(tmp_path):
    source = make_rgb_source(tmp_path)
    fake = SyntheticReconstructor()
    job = NotebookJob(source, tmp_path / "scene", up_hint=[0, 0, 1], reconstructor=fake)
    job.run()
    with (source / "rgb/0.jpg").open("ab") as image:
        image.write(b"changed")
    with pytest.raises(ValueError, match="thay đổi"):
        job.run()
    assert fake.calls == 1


def test_failed_forced_reconstruction_does_not_reuse_previous_checkpoint(tmp_path, monkeypatch):
    source = make_rgb_source(tmp_path)
    fake = SyntheticReconstructor()
    directory = tmp_path / "scene"
    NotebookJob(source, directory, up_hint=[0, 0, 1], reconstructor=fake).run()

    def interrupted(image_paths):
        raise RuntimeError("interrupted reconstruction")

    with monkeypatch.context() as patch:
        patch.setattr(fake, "reconstruct", interrupted)
        with pytest.raises(RuntimeError, match="interrupted"):
            NotebookJob(
                source,
                directory,
                max_images=2,
                up_hint=[0, 0, 1],
                reconstructor=fake,
                force=True,
            ).run()
    result = NotebookJob(
        source,
        directory,
        max_images=2,
        up_hint=[0, 0, 1],
        reconstructor=fake,
    ).run()
    assert fake.calls == 2
    assert result.metrics["n_images"] == 2
    assert result.metrics["reconstruction_cached"] is False


def test_alignment_failure_resumes_new_reconstruction_and_discards_old_alignment(
    tmp_path,
    monkeypatch,
):
    from office3d.scale import ManhattanAligner

    source = make_rgb_source(tmp_path)
    fake = SyntheticReconstructor()
    directory = tmp_path / "scene"
    original = NotebookJob(source, directory, up_hint=[0, 0, 1], reconstructor=fake).run()
    reconstruct = fake.reconstruct
    monkeypatch.setattr(
        fake,
        "reconstruct",
        lambda paths: reconstruct(paths).transformed(Similarity(scale=0.5)),
    )

    def interrupted(*args, **kwargs):
        raise RuntimeError("interrupted alignment")

    with monkeypatch.context() as patch:
        patch.setattr(ManhattanAligner, "align", interrupted)
        with pytest.raises(RuntimeError, match="interrupted"):
            NotebookJob(
                source,
                directory,
                up_hint=[0, 0, 1],
                reconstructor=fake,
                force=True,
            ).run()
    result = NotebookJob(source, directory, up_hint=[0, 0, 1], reconstructor=fake).run()
    assert fake.calls == 2
    assert result.metrics["reconstruction_cached"] is True
    np.testing.assert_allclose(
        result.scene.room.dimensions(),
        np.array(original.scene.room.dimensions()) * 0.5,
        rtol=0.01,
    )


def test_cached_notebook_preserves_original_inference_measurements(tmp_path):
    source = make_rgb_source(tmp_path)
    job = NotebookJob(
        source,
        tmp_path / "scene",
        up_hint=[0, 0, 1],
        reconstructor=SyntheticReconstructor(),
    )
    result = job.run()
    metrics_path = result.directory / "recon/remote_metrics.json"
    recorded = json.loads(metrics_path.read_text())
    recorded.update(gpu="Test GPU", peak_vram_gb=7.5, reconstruct_seconds=123.0)
    metrics_path.write_text(json.dumps(recorded))
    resumed = job.run()
    assert resumed.metrics["gpu"] == "Test GPU"
    assert resumed.metrics["peak_vram_gb"] == 7.5
    assert resumed.metrics["reconstruct_seconds"] == 123.0
    assert json.loads(metrics_path.read_text()) == recorded


def test_missing_reconstruction_cloud_restarts_inference(tmp_path):
    source = make_rgb_source(tmp_path)
    fake = SyntheticReconstructor()
    job = NotebookJob(source, tmp_path / "scene", up_hint=[0, 0, 1], reconstructor=fake)
    result = job.run()
    (result.directory / "recon/points.ply").unlink()
    resumed = job.run()
    assert fake.calls == 2
    assert resumed.metrics["reconstruction_cached"] is False


def test_mapanything_adapter_decodes_channel_first_rgb_and_filters_invalid_points(
    tmp_path, monkeypatch
):
    import sys
    import types
    from contextlib import nullcontext

    from office3d.reconstruct import MapAnythingReconstructor

    class Tensor:
        def __init__(self, value):
            self.value = np.asarray(value, dtype=float)

        def detach(self):
            return self

        def float(self):
            return self

        def cpu(self):
            return self

        def numpy(self):
            return self.value

    points = np.ones((1, 4, 5, 3))
    points[0, 0, 0] = np.nan
    prediction = {
        "pts3d": Tensor(points),
        "mask": Tensor(np.ones((1, 4, 5, 1))),
        "img_no_norm": Tensor(np.full((1, 3, 4, 5), 255)),
        "intrinsics": Tensor(np.eye(3)[None]),
        "camera_poses": Tensor(np.eye(4)[None]),
        "depth_z": Tensor(np.ones((1, 4, 5, 1))),
        "metric_scaling_factor": Tensor([1]),
    }

    class Model:
        @classmethod
        def from_pretrained(cls, name):
            assert name == "facebook/map-anything-apache"
            return cls()

        def to(self, device):
            return self

        def infer(self, views, **kwargs):
            assert kwargs["use_amp"] is False
            return [prediction]

    torch = types.ModuleType("torch")
    torch.no_grad = nullcontext
    torch.cuda = types.SimpleNamespace(is_available=lambda: False)
    models = types.ModuleType("mapanything.models")
    models.MapAnything = Model
    images = types.ModuleType("mapanything.utils.image")
    images.load_images = lambda paths: paths
    monkeypatch.setitem(sys.modules, "torch", torch)
    monkeypatch.setitem(sys.modules, "mapanything.models", models)
    monkeypatch.setitem(sys.modules, "mapanything.utils.image", images)
    result = MapAnythingReconstructor().reconstruct([tmp_path / "frame.jpg"])
    assert len(result.cloud) == 19
    assert np.isfinite(result.cloud.points).all()
    np.testing.assert_allclose(result.cloud.colors, 1)
    assert result.depths.shape == (1, 4, 5)
    prediction["pts3d"] = Tensor(np.full((1, 4, 5, 3), np.nan))
    with pytest.raises(ValueError, match="hữu hạn"):
        MapAnythingReconstructor().reconstruct([tmp_path / "frame.jpg"])


def test_video_to_plan_archive_and_web_with_synthetic_reconstruction(tmp_path):
    from office3d.web import WebApplication

    path = tmp_path / "office.avi"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10, (64, 48))
    rng = np.random.default_rng(5)
    for _ in range(30):
        writer.write(rng.integers(0, 256, (48, 64, 3), dtype=np.uint8))
    writer.release()
    fake = SyntheticReconstructor()
    result = NotebookJob(path, tmp_path / "scene", up_hint=[0, 0, 1], reconstructor=fake).run()
    assert result.metrics["n_images"] >= 2
    with zipfile.ZipFile(result.plan_archive) as archive:
        assert set(archive.namelist()) == {
            "layout.json",
            "metrics.json",
            "floorplan.svg",
            "floorplan.png",
        }
    app = WebApplication(tmp_path / "web")
    for archive in (result.plan_archive, result.archive):
        job = app.create_upload([(archive.name, archive.read_bytes())])
        assert job["mode"] == "notebook"
        assert job["status"] == "completed"
        _, layout = app.request_json("GET", job["layout_url"])
        assert layout["provenance"]["metric_scale_verified"] is False
        assert layout["room"] == result.scene.to_dict()["room"]
        assert layout["room"]["height"] == pytest.approx(2.7, abs=0.02)
        assert "floorplan.svg" in job["artifact_urls"]


def test_marker_failure_keeps_reconstruction_for_manual_review(tmp_path):
    from office3d.scale import ScaleError

    fake = SyntheticReconstructor()
    kwargs = dict(
        source=make_rgb_source(tmp_path),
        scene_dir=tmp_path / "scene",
        up_hint=[0, 0, 1],
        reconstructor=fake,
    )
    with pytest.raises(ScaleError, match="ArUco"):
        NotebookJob(**kwargs, marker_side_m=0.15).run()
    result = NotebookJob(**kwargs).run()
    assert fake.calls == 1
    assert result.metrics["reconstruction_cached"]
    assert result.metrics["scale_source"] == "model_prediction"


def test_webp_conversion_for_model_preserves_order_and_pixels(tmp_path):
    from office3d.reconstruct import MapAnythingReconstructor

    path = tmp_path / "photo.webp"
    cv2.imwrite(str(path), np.full((40, 52, 3), 123, np.uint8))
    jpeg = tmp_path / "original.jpg"
    inputs = MapAnythingReconstructor._model_inputs([jpeg, path], tmp_path)
    assert inputs[0] == str(jpeg)
    assert inputs[1].endswith(".png")
    np.testing.assert_array_equal(cv2.imread(inputs[1]), cv2.imread(str(path)))
