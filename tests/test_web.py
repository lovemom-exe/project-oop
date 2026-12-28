import json

import pytest

from office3d.export import load_scene
from office3d.synth import SyntheticRoomSpec, make_synthetic_room
from office3d.web import WebApplication
from office3d.web.app import _parse_multipart


def multipart(files: list[tuple[str, bytes]], boundary: str = "unit-test-boundary") -> bytes:
    chunks = []
    for name, content in files:
        chunks.extend(
            [
                f"--{boundary}\r\n".encode(),
                (f'Content-Disposition: form-data; name="files"; filename="{name}"\r\n').encode(),
                b"Content-Type: application/octet-stream\r\n\r\n",
                content,
                b"\r\n",
            ]
        )
    chunks.append(f"--{boundary}--\r\n".encode())
    return b"".join(chunks)


def test_health_and_demo_job_return_valid_layout_and_artifacts(tmp_path):
    app = WebApplication(tmp_path / "data")

    status, health = app.request_json("GET", "/api/health")
    assert status == 200
    assert health == {"ok": True, "service": "office3d-web", "gpu_local": False}

    status, created = app.request_json("POST", "/api/jobs", b'{"demo":true}', "application/json")
    assert status == 201
    assert created["status"] == "completed"
    assert created["mode"] == "demo"
    assert created["layout_url"] == f"/api/jobs/{created['id']}/layout"
    assert created["artifact_urls"]["layout.json"].endswith("/files/layout.json")
    assert created["stages"][-1]["state"] == "done"

    layout_status, layout = app.request_json("GET", created["layout_url"])
    assert layout_status == 200
    assert layout["version"] == "0.1"
    assert layout["units"] == "meter"
    assert layout["up_axis"] == "z"
    assert {"layout.json", "floorplan.svg", "floorplan.png", "scene.glb"} <= set(
        created["artifacts"]
    )
    assert app.store.get(created["id"])["status"] == "completed"
    assert (tmp_path / "data" / "jobs.sqlite3").is_file()


def test_image_video_upload_is_safe_and_requires_gpu(tmp_path):
    app = WebApplication(tmp_path / "data")
    body = multipart([("../../../../evil.mp4", b"video-bytes")])

    status, job = app.request_json(
        "POST",
        "/api/jobs",
        body,
        "multipart/form-data; boundary=unit-test-boundary",
    )
    assert status == 201
    assert job["status"] == "requires_gpu"
    assert job["mode"] == "gpu_input"
    assert "layout_url" not in job
    assert job["artifacts"] == []
    assert "Colab" in job["message"] and "Kaggle" in job["message"]
    assert job["stages"][1]["state"] == "requires_gpu"
    assert job["files"][0]["original_name"] == "evil.mp4"
    assert job["files"][0]["stored_name"] == "evil.mp4"
    assert job["files"][0]["kind"] == "video"
    assert job["files"][0]["size_bytes"] == len(b"video-bytes")
    payload, content_type = app.read_artifact(job["id"], "evil.mp4")
    assert payload == b"video-bytes"
    assert content_type == "video/mp4"
    assert not (tmp_path / "evil.mp4").exists()
    status, payload, content_type = app.artifact_response(f"/api/jobs/{job['id']}/files/evil.mp4")
    assert status == 200 and payload == b"video-bytes" and content_type == "video/mp4"
    status, _, _ = app.artifact_response(f"/api/jobs/{job['id']}/files/../evil.mp4")
    assert status == 404


def test_unknown_extension_and_oversized_file_are_rejected(tmp_path):
    app = WebApplication(tmp_path / "data", max_upload_bytes=4)
    with pytest.raises(ValueError, match="định dạng chưa hỗ trợ"):
        app.create_upload([("notes.txt", b"text")])
    with pytest.raises(ValueError, match="vượt giới hạn"):
        app.create_upload([("photo.png", b"12345")])


def test_multipart_parser_returns_all_named_files():
    body = multipart([("frame 1.jpg", b"image-one"), ("frame-2.png", b"image-two")])
    files = _parse_multipart(body, "multipart/form-data; boundary=unit-test-boundary")
    assert files == [("frame 1.jpg", b"image-one"), ("frame-2.png", b"image-two")]


def test_metric_ply_runs_layout_pipeline_and_exports_files(tmp_path):
    cloud, _ = make_synthetic_room(SyntheticRoomSpec(seed=4))
    source = tmp_path / "input.ply"
    cloud.save(source)
    app = WebApplication(tmp_path / "data")

    job = app.create_upload([("room.ply", source.read_bytes())])

    assert job["status"] == "completed"
    assert job["mode"] == "ply"
    assert {"layout.json", "floorplan.svg", "floorplan.png", "scene.glb"} <= set(job["artifacts"])
    result = load_scene(app.store.job_dir(job["id"]) / "layout.json")
    assert result.room.height == pytest.approx(2.7, abs=0.03)
    layout_status, layout = app.request_json("GET", f"/api/jobs/{job['id']}/layout")
    assert layout_status == 200
    assert json.loads(json.dumps(layout))["version"] == "0.1"
    assert (app.store.job_dir(job["id"]) / "scene.glb").stat().st_size > 0


def test_static_root_falls_back_to_editor_index(tmp_path):
    static_dir = tmp_path / "dist"
    static_dir.mkdir()
    (static_dir / "index.html").write_text("<main>Office3D</main>", encoding="utf-8")
    app = WebApplication(tmp_path / "data", static_dir=static_dir)
    assert app.static_file("/").read_text(encoding="utf-8") == "<main>Office3D</main>"
    assert app.static_file("/../../etc/passwd") is None


def test_result_zip_only_imports_geometry_and_rebuilds_drawings(tmp_path):
    import io
    import zipfile

    app = WebApplication(tmp_path)
    _, truth = make_synthetic_room()
    payload = io.BytesIO()
    with zipfile.ZipFile(payload, "w") as archive:
        archive.writestr("layout.json", json.dumps(truth.to_dict()))
        archive.writestr("floorplan.svg", b"wrong picture")
        archive.writestr("../escaped.txt", b"outside")
    job = app.create_upload([("room_plan.zip", payload.getvalue())])
    assert job["mode"] == "notebook"
    assert job["status"] == "completed"
    assert b"<svg" in app.read_artifact(job["id"], "floorplan.svg")[0]
    assert not list(tmp_path.rglob("escaped.txt"))
    assert json.loads(app.read_artifact(job["id"], "layout.json")[0]) == truth.to_dict()


def test_sources_are_preserved_and_mixed_jobs_rejected(tmp_path):
    import io
    import zipfile

    app = WebApplication(tmp_path)
    files = [("a_2.png", b"A"), ("a.png", b"B"), ("a.png", b"C")]
    job = app.create_upload(files)
    assert job["status"] == "requires_gpu"
    status, data, _ = app.artifact_response(job["input_url"])
    assert status == 200
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        assert {archive.read(name) for name in archive.namelist()} == {b"A", b"B", b"C"}
    with pytest.raises(ValueError, match="một video"):
        app.create_upload([("raw.mp4", b""), ("results.json", b"")])
    _, scene = make_synthetic_room()
    raw = json.dumps(scene.to_dict()).encode()
    job = app.create_upload([("layout.json", raw)])
    assert app.read_artifact(job["id"], job["files"][0]["stored_name"])[0] == raw
    assert {"floorplan.svg", "floorplan.png", "scene.glb"} <= set(job["artifacts"])


def test_rotated_metric_ply_preserves_input_and_dimensions(tmp_path):
    from office3d.core import Similarity, rotation_z

    app = WebApplication(tmp_path / "web")
    cloud, truth = make_synthetic_room()
    source = tmp_path / "points_metric.ply"
    cloud.transformed(Similarity(rotation=rotation_z(0.37))).save(source)
    job = app.create_upload([(source.name, source.read_bytes())])
    assert job["status"] == "completed"
    original = app.read_artifact(job["id"], job["files"][0]["stored_name"])[0]
    assert original == source.read_bytes()
    layout = load_scene(app.store.job_dir(job["id"]) / "layout.json")
    assert layout.room.area == pytest.approx(truth.room.area, rel=0.01)


def test_mismatched_wall_and_floor_cannot_be_exported(tmp_path):
    app = WebApplication(tmp_path)
    _, scene = make_synthetic_room()
    data = scene.to_dict()
    data["room"]["walls"][0]["end"][0] += 0.1
    job = app.create_upload([("layout.json", json.dumps(data).encode())])
    assert job["status"] == "failed"
    assert "đường bao" in job["message"]
    assert not job["artifacts"]


def test_uploaded_scan_stays_aligned_with_floor_and_keeps_distinct_inputs(tmp_path):
    import numpy as np
    import trimesh

    from office3d.core import PointCloud
    from office3d.export import Z_UP_TO_Y_UP

    app = WebApplication(tmp_path / "demo")
    for width in (5.2, 6.7):
        cloud, _ = make_synthetic_room(SyntheticRoomSpec(width=width, seed=42))
        source = tmp_path / "office.ply"
        cloud.save(source)
        job = app.create_upload([(source.name, source.read_bytes())])
        assert job["status"] == "completed"
        assert {"scan.glb", "section.svg"} <= set(job["artifacts"])
        root = app.store.job_dir(job["id"])
        room = load_scene(root / "layout.json").room
        assert len(room.walls) == 4
        assert max(room.dimensions()) == pytest.approx(width, abs=0.05)
        aligned = PointCloud.load(root / "points_metric.ply")
        points = trimesh.load(root / "scan.glb", force="scene").geometry["scan"]
        expected = trimesh.transform_points(aligned.points, Z_UP_TO_Y_UP)
        assert len(points.vertices) == len(cloud)
        np.testing.assert_allclose(points.vertices, expected, atol=1e-5)
        assert len(points.colors) == len(cloud)
        assert b'data-cut-height-m="1.45"' in app.read_artifact(job["id"], "section.svg")[0]
        # Mở riêng JSON không được gắn nhầm điểm từ phiên khác.
        saved = app.create_upload([("layout.json", (root / "layout.json").read_bytes())])
        assert {"scan.glb", "section.svg"}.isdisjoint(saved["artifacts"])


def test_batch_requires_opt_in_and_only_one_to_three_ply(tmp_path):
    app = WebApplication(tmp_path)
    ply = ("input.ply", b"ply\n")
    with pytest.raises(ValueError, match="kaggle"):
        app.create_batch([ply], "z", "kaggle")
    for files in [[], [ply] * 4, [ply, ("x.mp4", b"video")], [("bad.ply", b"json")]]:
        with pytest.raises(ValueError):
            app.create_batch(files, "z", "local")
    with pytest.raises(ValueError):
        app.create_batch([ply], "unknown", "local")
    assert not list((tmp_path / "jobs").iterdir())


def test_private_cpu_batch_roundtrip(tmp_path, monkeypatch):
    from pathlib import Path

    from office3d.web import kaggle_batch, kaggle_worker

    app = WebApplication(tmp_path / "web", kaggle=True)
    wheel = tmp_path / "office3d-test.whl"
    wheel.write_bytes(b"test")
    monkeypatch.setattr(kaggle_batch, "WHEEL", wheel)
    monkeypatch.setattr("shutil.which", lambda name: name)
    cloud, truth = make_synthetic_room(SyntheticRoomSpec(seed=4))
    source = tmp_path / "room.ply"
    cloud.save(source)
    payload = source.read_bytes()
    # Giả lập duy nhất giao tiếp CLI. Dựng phòng bằng đúng mã chạy trên Kaggle.
    dataset = None
    waiting = iter(["pending", "ready"])
    running = iter(["QUEUED", "RUNNING", "COMPLETE"])
    calls = []

    def cli(kind, action, *args):
        nonlocal dataset
        calls.append((kind, action))
        if action == "status":
            if kind == "datasets":
                return next(waiting)
            return f'kernel has status "KernelWorkerStatus.{next(running)}"'
        folder = Path(args[args.index("-p") + 1])
        if action == "init":
            (folder / "dataset-metadata.json").write_text('{"id":"tester/INSERT_SLUG_HERE"}')
        elif action == "create":
            dataset = folder
            assert "--public" not in args and "-u" not in args
            assert json.loads((folder / "dataset-metadata.json").read_text())["isPrivate"]
            assert (folder / "room-0.ply").read_bytes() == payload
            assert json.loads((folder / "batch.json").read_text()) == {"count": 3, "up": "z"}
        elif action == "push":
            meta = json.loads((folder / "kernel-metadata.json").read_text())
            assert meta["is_private"] and not meta["enable_gpu"]
            assert meta["dataset_sources"] == [meta["id"].replace("-rooms-", "-input-")]
            return "Kernel version 1 successfully pushed."
        elif action == "output":
            kaggle_worker.render_batch(dataset, folder / "rooms.zip")
        return ""

    monkeypatch.setattr(kaggle_batch, "_cli", cli)
    monkeypatch.setattr(kaggle_batch.time, "sleep", lambda _: None)
    status, batch = app.request_json(
        "POST",
        "/api/ply-batches?engine=kaggle&up=z",
        multipart([("../a.ply", payload), ("bad.ply", b"ply\n"), ("a.ply", payload)]),
        "multipart/form-data; boundary=unit-test-boundary",
    )
    assert status == 202 and len(set(batch["ids"])) == 3
    assert app._batch_lock.acquire(timeout=45)
    app._batch_lock.release()
    jobs = [app.get_job(key) for key in batch["ids"]]
    assert [job["status"] for job in jobs] == ["completed", "failed", "completed"]
    assert not jobs[1]["artifacts"]
    for job in (jobs[0], jobs[2]):
        assert job["mode"] == "ply_kaggle"
        assert {"section.svg", "scan.glb", "floorplan.png", "scene.glb"} <= set(job["artifacts"])
        scene = load_scene(app.store.job_dir(job["id"]) / "layout.json")
        assert scene.room.area == pytest.approx(truth.room.area, rel=0.01)
    assert calls.count(("kernels", "push")) == 1
    assert calls.count(("datasets", "create")) == 1


def test_kaggle_does_not_publish_another_rooms_results(tmp_path):
    from zipfile import ZipFile

    from office3d.web.kaggle_batch import _receive

    source = tmp_path / "in.ply"
    source.write_bytes(b"ply\n")
    with ZipFile(tmp_path / "rooms.zip", "w") as archive:
        archive.writestr("0/sha256", "0" * 64)
        archive.writestr("0/layout.json", "{}")
        archive.writestr("../outside", b"bad")
        with pytest.raises(ValueError, match="Sai mã"):
            _receive(archive, 0, source, ("layout.json",))
    assert not (tmp_path / "layout.json").exists()
    assert not (tmp_path.parent / "outside").exists()


def test_kaggle_retries_status_without_creating_another_dataset(monkeypatch):
    from office3d.web import kaggle_batch

    calls = []

    def cli(*args):
        calls.append(args)
        if len(calls) == 1:
            raise kaggle_batch.KaggleDenied("Chưa đồng bộ quyền")
        return "ready"

    monkeypatch.setattr(kaggle_batch, "_cli", cli)
    monkeypatch.setattr(kaggle_batch.time, "sleep", lambda _: None)
    kaggle_batch._wait("tester/office", "datasets", lambda _: None)
    assert calls == [("datasets", "status", "tester/office")] * 2


def test_kaggle_failure_never_substitutes_sample_or_local_job(tmp_path, monkeypatch):
    from office3d.web import kaggle_batch

    app = WebApplication(tmp_path, kaggle=True)
    monkeypatch.setattr("shutil.which", lambda name: name)
    monkeypatch.setattr(kaggle_batch, "WHEEL", tmp_path / "fake.whl")
    kaggle_batch.WHEEL.touch()

    def fail(*args):
        raise kaggle_batch.KaggleError("Không truy cập được Kaggle.")

    monkeypatch.setattr(kaggle_batch, "run_batch", fail)
    result = app.create_batch([("office_9.ply", b"ply\n")], "z", "kaggle")
    assert app._batch_lock.acquire(timeout=5)
    app._batch_lock.release()
    job = app.get_job(result["ids"][0])
    assert job["status"] == "failed"
    assert "Kaggle" in job["message"] and not job["artifacts"]


# --- Phân hệ A (Chu Đức Chính): Kiểm thử P0 & P1 căn trục phòng và 6 preset ---


class _StubWallEstimatorB1:
    """Stub phân hệ B1 (1 bước tất định) tuân thủ đúng hợp đồng make_wall_estimator."""

    def steps(self, aligned_points):
        import numpy as np

        from office3d.web.alignment import extract_wall_band_xy

        wall_xy = extract_wall_band_xy(aligned_points)
        xmin, xmax = np.quantile(wall_xy[:, 0], [0.02, 0.98])
        ymin, ymax = np.quantile(wall_xy[:, 1], [0.02, 0.98])
        yield {
            "k": 1,
            "bounds_m": [float(xmin), float(xmax), float(ymin), float(ymax)],
            "done": True,
            "delta_m": None,
        }


class _SpyIterativeWallEstimatorB2:
    """Spy/Mock phân hệ B2 lặp cập nhật trung vị 4 tường theo epsilon_m và max_iter."""

    def __init__(self, *, epsilon_m: float = 0.001, max_iter: int = 20):
        self.epsilon_m = epsilon_m
        self.max_iter = max_iter
        self.received_shapes: list[tuple[int, int]] = []

    def steps(self, aligned_points):
        import numpy as np

        from office3d.web.alignment import extract_wall_band_xy

        if self.max_iter <= 0:
            raise ValueError("max_iter phải dương để B2 hội tụ.")
        self.received_shapes.append(aligned_points.shape)
        wall_xy = extract_wall_band_xy(aligned_points)
        bounds = np.array(
            [
                np.quantile(wall_xy[:, 0], 0.05),
                np.quantile(wall_xy[:, 0], 0.95),
                np.quantile(wall_xy[:, 1], 0.05),
                np.quantile(wall_xy[:, 1], 0.95),
            ],
            dtype=float,
        )

        def _gen():
            nonlocal bounds
            for idx in range(1, self.max_iter + 1):
                d0 = np.abs(wall_xy[:, 0] - bounds[0])
                d1 = np.abs(wall_xy[:, 0] - bounds[1])
                d2 = np.abs(wall_xy[:, 1] - bounds[2])
                d3 = np.abs(wall_xy[:, 1] - bounds[3])
                nearest = np.argmin(np.column_stack([d0, d1, d2, d3]), axis=1)
                updated = bounds.copy()
                for side, axis in ((0, 0), (1, 0), (2, 1), (3, 1)):
                    pts_side = wall_xy[nearest == side, axis]
                    if len(pts_side) == 0:
                        raise ValueError("Cạnh tường không có điểm hỗ trợ.")
                    updated[side] = float(np.median(pts_side))
                delta = None if idx == 1 else float(np.max(np.abs(updated - bounds)))
                bounds = updated
                converged = delta is not None and delta <= self.epsilon_m
                if idx == self.max_iter and not converged:
                    raise ValueError("B2 không hội tụ trong giới hạn max_iter.")
                yield {
                    "k": idx,
                    "bounds_m": [float(v) for v in bounds],
                    "done": bool(converged),
                    "delta_m": delta,
                }
                if converged:
                    return

        return _gen()


def _run_ab_contract_harness(points, aligner, wall_estimator):
    """Harness kiểm tra hợp đồng thật xuyên suốt A -> B mà không phụ thuộc tệp của Hoàng."""
    import math

    import numpy as np

    from office3d.core import rotation_z

    a_steps = list(aligner.steps(points))
    assert len(a_steps) >= 1
    for idx, step in enumerate(a_steps, start=1):
        assert set(step) == {"k", "theta_rad", "cost", "done"}
        assert step["k"] == idx
        assert 0.0 <= step["theta_rad"] < (math.pi / 2.0)
        assert isinstance(step["cost"], float) and math.isfinite(step["cost"])
        assert step["done"] is (idx == len(a_steps))
        assert not any(isinstance(v, np.ndarray) for v in step.values())

    theta_rad = a_steps[-1]["theta_rad"]
    aligned = points.copy() @ rotation_z(-theta_rad).T

    b_steps = list(wall_estimator.steps(aligned))
    assert len(b_steps) >= 1
    for idx, step in enumerate(b_steps, start=1):
        assert set(step) == {"k", "bounds_m", "done", "delta_m"}
        assert step["k"] == idx
        assert len(step["bounds_m"]) == 4
        assert all(math.isfinite(v) for v in step["bounds_m"])
        assert step["done"] is (idx == len(b_steps))
        if step["delta_m"] is not None:
            assert math.isfinite(step["delta_m"]) and step["delta_m"] >= 0.0

    xmin, xmax, ymin, ymax = b_steps[-1]["bounds_m"]
    sides = sorted([xmax - xmin, ymax - ymin])
    return {
        "theta_rad": theta_rad,
        "a_iterations": len(a_steps),
        "b_iterations": len(b_steps),
        "sides_m": sides,
        "area_m2": sides[0] * sides[1],
    }


def test_chinh_tc01_make_case_six_presets_variable_n_and_no_duplicates():
    import numpy as np

    from office3d.web.presets import PresetConfigError, make_case

    # Arrange & Act: kiểm tra đủ P01..P06 ở nhiều cỡ mẫu N (5000 và 24000)
    for preset in ("P01", "P02", "P03", "P04", "P05", "P06"):
        pts, truth = make_case(preset, n=5_000, seed=42)
        # Assert
        assert pts.shape == (5_000, 3) and pts.dtype == np.float64
        assert np.isfinite(pts).all()
        assert {"width_m", "depth_m", "height_m", "area_m2", "rotation_deg"} <= set(truth)
        assert (truth["width_m"], truth["depth_m"], truth["height_m"]) == (5.0, 4.0, 2.8)
        assert truth["area_m2"] == 20.0
        # Đảm bảo lấy mẫu không hoàn lại (không nhân bản điểm để giả N lớn)
        assert len(np.unique(np.round(pts, 7), axis=0)) == 5_000

    large_pts, _ = make_case("P06", n=45_000, seed=42)
    assert large_pts.shape == (45_000, 3)
    assert len(np.unique(np.round(large_pts, 7), axis=0)) == 45_000

    with pytest.raises(PresetConfigError):
        make_case("P99", n=1_000, seed=42)
    with pytest.raises(PresetConfigError):
        make_case("P01", n=10, seed=42)


def test_chinh_tc02_aligner_steps_contract_and_input_immutability():
    import math

    import numpy as np

    from office3d.web.alignment import make_aligner
    from office3d.web.presets import make_case

    # Arrange
    points, _ = make_case("P02", n=8_000, seed=42)
    snapshot = points.copy()

    # Act & Assert
    for method in ("A1", "A2"):
        aligner = make_aligner(method, seed=42, step_deg=1.0)
        history = list(aligner.steps(points))
        assert len(history) >= 2
        assert [s["k"] for s in history] == list(range(1, len(history) + 1))
        assert all(not s["done"] for s in history[:-1]) and history[-1]["done"] is True
        assert all(0.0 <= s["theta_rad"] < math.pi / 2.0 for s in history)
        costs = [s["cost"] for s in history]
        assert all(math.isfinite(c) for c in costs)
        # Dãy cost tốt nhất không tăng qua các bước
        assert all(costs[i + 1] <= costs[i] + 1e-12 for i in range(len(costs) - 1))
        np.testing.assert_array_equal(points, snapshot)


def test_chinh_tc03_a1_and_a2_accuracy_on_p01_to_p06():
    from office3d.web.alignment import angle_error_deg, make_aligner
    from office3d.web.presets import make_case

    # Arrange, Act & Assert: kiểm chứng cả 6 preset P01..P06 ở N=20000, seed=42
    for preset in ("P01", "P02", "P03", "P04", "P05", "P06"):
        points, truth = make_case(preset, n=20_000, seed=42)
        for method in ("A1", "A2"):
            res = make_aligner(method, seed=42, step_deg=1.0).align(points)
            err_deg = angle_error_deg(res.theta_rad, truth["rotation_deg"])
            assert err_deg <= 1.0, f"{method} trượt ngưỡng hướng trên {preset}: {err_deg:.4f}°"


def test_chinh_tc04_rejects_invalid_configs_and_degenerate_clouds():
    import numpy as np

    from office3d.web.alignment import (
        AlignmentConfigError,
        AlignmentInputError,
        make_aligner,
    )

    # Arrange: kiểm tra tham số cấu hình sai
    with pytest.raises(AlignmentConfigError):
        make_aligner("A3", seed=42, step_deg=1.0)
    with pytest.raises(AlignmentConfigError):
        make_aligner("A1", seed=42, step_deg=0.0)
    with pytest.raises(AlignmentConfigError):
        make_aligner("A2", seed=True, step_deg=1.0)

    # Act & Assert: kiểm tra dữ liệu bệnh lý (rỗng, sai chiều, NaN/Inf, phẳng Z, thẳng hàng XY)
    aligner = make_aligner("A1", seed=42, step_deg=1.0)
    bad_clouds = [
        np.empty((0, 3), dtype=np.float64),
        np.ones((50, 2), dtype=np.float64),
        np.vstack([np.ones((40, 3)), [[np.nan, 0.0, 1.0]]]),
        np.vstack([np.ones((40, 3)), [[np.inf, 0.0, 1.0]]]),
        np.column_stack([np.linspace(0, 5, 80), np.linspace(0, 4, 80), np.zeros(80)]),
        np.column_stack([np.linspace(0, 5, 80), np.linspace(0, 5, 80), np.linspace(0, 2.8, 80)]),
    ]
    for bad in bad_clouds:
        with pytest.raises(AlignmentInputError):
            list(aligner.steps(bad))


def test_chinh_tc05_a2_fails_clearly_on_unsupported_isotropic_noise():
    import numpy as np

    from office3d.web.alignment import AlignmentConvergenceError, WallPairVotingAligner

    # Arrange: đám mây cầu/hộp đặc ngẫu nhiên đều không có mặt tường phẳng
    rng = np.random.default_rng(123)
    blob = rng.uniform([0.0, 0.0, 0.0], [5.0, 5.0, 2.8], size=(4_000, 3))
    aligner = WallPairVotingAligner(seed=42, step_deg=1.0, min_support_ratio=0.45)

    # Act & Assert
    with pytest.raises(AlignmentConvergenceError, match="điểm hỗ trợ"):
        list(aligner.steps(blob))


def test_chinh_tc06_harness_with_stub_b1_recovers_p02_dimensions_and_area():
    from office3d.web.alignment import angle_error_deg, make_aligner
    from office3d.web.presets import make_case

    # Arrange: kiểm thử A -> Stub B1 trên P02 xoay 27° (N=20000, seed=42)
    points, truth = make_case("P02", n=20_000, seed=42)
    stub_b1 = _StubWallEstimatorB1()

    # Act & Assert
    for method in ("A1", "A2"):
        out = _run_ab_contract_harness(points, make_aligner(method, seed=42, step_deg=1.0), stub_b1)
        assert angle_error_deg(out["theta_rad"], truth["rotation_deg"]) <= 1.0
        assert abs(out["sides_m"][0] - 4.0) / 4.0 <= 0.01
        assert abs(out["sides_m"][1] - 5.0) / 5.0 <= 0.01
        assert abs(out["area_m2"] - 20.0) / 20.0 <= 0.02


def test_chinh_tc07_harness_with_spy_b2_tracks_iterations_and_max_iter_error():
    from office3d.web.alignment import make_aligner
    from office3d.web.presets import make_case

    # Arrange: kiểm thử A -> Spy B2 nhiều vòng lặp và trường hợp max_iter=0 báo lỗi
    points, _ = make_case("P04", n=12_000, seed=42)
    spy_b2 = _SpyIterativeWallEstimatorB2(epsilon_m=0.001, max_iter=15)

    # Act
    out = _run_ab_contract_harness(points, make_aligner("A2", seed=42, step_deg=1.0), spy_b2)

    # Assert
    assert spy_b2.received_shapes == [(12_000, 3)]
    assert out["b_iterations"] >= 2
    assert abs(out["area_m2"] - 20.0) / 20.0 <= 0.02

    failing_b2 = _SpyIterativeWallEstimatorB2(epsilon_m=0.001, max_iter=0)
    with pytest.raises(ValueError, match="max_iter"):
        _run_ab_contract_harness(points, make_aligner("A1", seed=42, step_deg=1.0), failing_b2)


def test_chinh_tc08_invariant_translation_invariance_xy_and_z():
    import numpy as np

    from office3d.web.alignment import angle_error_rad, make_aligner
    from office3d.web.presets import make_case

    # Arrange: dịch chuyển đám mây đã xoay đi vector lớn không làm đổi hướng phòng
    base_pts, _ = make_case("P02", n=10_000, seed=7)
    shifted_pts = base_pts + np.array([37.5, -64.25, 11.2])

    # Act & Assert
    for method, tol_rad in (("A1", 1e-9), ("A2", 1e-3)):
        r_base = make_aligner(method, seed=7, step_deg=1.0).align(base_pts)
        r_shift = make_aligner(method, seed=7, step_deg=1.0).align(shifted_pts)
        assert angle_error_rad(r_base.theta_rad, r_shift.theta_rad) <= tol_rad


def test_chinh_tc09_invariant_quarter_turn_periodicity_mod_90():
    import math

    from office3d.core import rotation_z
    from office3d.web.alignment import angle_error_deg, make_aligner
    from office3d.web.presets import make_case

    # Arrange: cùng một phòng quay 19.4°, 109.4° (+90°) và 199.4° (+180°) có cùng hướng mod 90°
    clean_pts, _ = make_case("P01", n=10_000, seed=42)
    stub_b1 = _StubWallEstimatorB1()

    # Act & Assert
    for angle_deg in (19.4, 109.4, 199.4):
        rotated = clean_pts @ rotation_z(math.radians(angle_deg)).T
        for method in ("A1", "A2"):
            out = _run_ab_contract_harness(
                rotated, make_aligner(method, seed=42, step_deg=1.0), stub_b1
            )
            assert angle_error_deg(out["theta_rad"], 19.4) <= 0.5
            assert abs(out["sides_m"][0] - 4.0) <= 0.04
            assert abs(out["sides_m"][1] - 5.0) <= 0.04


def test_chinh_tc10_invariant_inverse_rotation_and_periodic_boundary_seam():
    import math

    from office3d.core import rotation_z
    from office3d.web.alignment import MaeWallDistanceMetric, angle_error_deg, make_aligner
    from office3d.web.presets import make_case

    # Arrange: kiểm tra sát mép chu kỳ 0° và 90° (0.25° và 89.75°) không bị lệch biên
    clean_pts, _ = make_case("P01", n=10_000, seed=42)
    metric = MaeWallDistanceMetric()

    # Act & Assert
    for seam_deg in (0.25, 89.75):
        rotated = clean_pts @ rotation_z(math.radians(seam_deg)).T
        for method in ("A1", "A2"):
            res = make_aligner(method, seed=42, step_deg=1.0).align(rotated)
            assert angle_error_deg(res.theta_rad, seam_deg) <= 0.5
            bounds = next(_StubWallEstimatorB1().steps(res.aligned_points))["bounds_m"]
            assert metric.score(res.aligned_points, bounds) <= 0.025


def test_chinh_tc11_a1_grid_step_study_4_2_1_05_and_seed_repeatability():
    import math

    from office3d.core import rotation_z
    from office3d.web.alignment import angle_error_deg, make_aligner
    from office3d.web.presets import make_case

    # Arrange: khảo sát lưới bước góc 4°, 2°, 1°, 0.5° trên nhóm góc lệch lưới để tránh trùng nút
    base_pts, _ = make_case("P01", n=8_000, seed=42)
    test_angles = (11.33, 23.67, 38.91, 64.18, 81.63)
    mean_errors: dict[float, float] = {}

    # Act
    for step_h in (4.0, 2.0, 1.0, 0.5):
        errs = []
        for ang in test_angles:
            rot = base_pts @ rotation_z(math.radians(ang)).T
            est = make_aligner("A1", seed=42, step_deg=step_h).align(rot)
            errs.append(angle_error_deg(est.theta_rad, ang))
        mean_errors[step_h] = sum(errs) / len(errs)

    # Assert: bước lưới mịn hơn cho sai số trung bình giảm rõ rệt; không ép bậc hội tụ giả tạo
    assert mean_errors[0.5] <= mean_errors[4.0]
    assert mean_errors[1.0] <= 0.30 and mean_errors[0.5] <= 0.15

    # Kiểm chứng tái lập số học 100% khi chạy lặp cùng cấu hình (preset, n, seed)
    p_a, _ = make_case("P05", n=10_000, seed=99)
    p_b, _ = make_case("P05", n=10_000, seed=99)
    r1 = list(make_aligner("A2", seed=99, step_deg=1.0).steps(p_a))
    r2 = list(make_aligner("A2", seed=99, step_deg=1.0).steps(p_b))
    assert r1 == r2


def test_chinh_tc12_ocp_register_known_axis_strategy_and_mae_metric():
    from office3d.web.alignment import (
        ALIGNER_REGISTRY,
        RoomAligner,
        make_aligner,
        normalize_theta_rad,
        register_aligner,
    )
    from office3d.web.presets import make_case

    # Arrange: minh hoạ bài thi Live OCP — thêm chiến lược trục đã biết mà không sửa Runner/Factory
    class _KnownAxisAligner(RoomAligner):
        method = "KNOWN_AXIS"

        def __init__(self, *, fixed_rad: float = 0.0):
            self.fixed_rad = normalize_theta_rad(fixed_rad)

        def steps(self, points):
            from office3d.web.alignment import extract_wall_band_xy

            _ = extract_wall_band_xy(points)
            yield {"k": 1, "theta_rad": self.fixed_rad, "cost": 0.0, "done": True}

    register_aligner("KNOWN_AXIS", lambda *, seed, step_deg: _KnownAxisAligner(fixed_rad=0.0))
    try:
        pts, _ = make_case("P01", n=4_000, seed=42)
        out = _run_ab_contract_harness(
            pts, make_aligner("KNOWN_AXIS", seed=42, step_deg=1.0), _StubWallEstimatorB1()
        )
        assert out["a_iterations"] == 1
        assert abs(out["area_m2"] - 20.0) <= 0.05
    finally:
        ALIGNER_REGISTRY.pop("KNOWN_AXIS", None)
