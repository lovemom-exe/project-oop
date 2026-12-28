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
