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
