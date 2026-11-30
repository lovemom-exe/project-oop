"""Kiểm thử máy chủ Web API kết nối giao diện với pipeline Python trên dữ liệu tổng hợp."""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

import cv2
import numpy as np
import pytest

from office3d.scale.aruco import generate_marker
from office3d.web import create_server


@pytest.fixture
def web_api(tmp_path: Path):
    scenes_dir = tmp_path / "scenes"
    static_dir = tmp_path / "static"
    static_dir.mkdir()
    (static_dir / "index.html").write_text("<html>office3d</html>", encoding="utf-8")

    server = create_server("127.0.0.1", 0, scenes_dir=scenes_dir, static_dir=static_dir)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}", scenes_dir
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


def _http_json(
    url: str,
    method: str = "GET",
    payload: dict | bytes | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict]:
    req_headers = dict(headers or {})
    body: bytes | None
    if isinstance(payload, dict):
        body = json.dumps(payload).encode("utf-8")
        req_headers.setdefault("Content-Type", "application/json")
    else:
        body = payload
    req = urllib.request.Request(url, data=body, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))


def test_health_and_marker_png(web_api):
    base_url, _ = web_api
    status, health = _http_json(f"{base_url}/api/health")
    assert status == 200
    assert health["ok"] is True
    assert health["schema_version"] == "0.1"

    with urllib.request.urlopen(f"{base_url}/api/markers/2.png?side_mm=120&dpi=150") as resp:
        png_bytes = resp.read()
        assert resp.status == 200
        assert png_bytes.startswith(b"\x89PNG")


def test_synth_rect_and_l_shape_evaluate_and_save_layout(web_api):
    base_url, scenes_dir = web_api

    status, created = _http_json(
        f"{base_url}/api/scenes/office-demo/synth",
        method="POST",
        payload={"width": 5.2, "depth": 3.8, "height": 2.7, "shape": "rect", "seed": 0},
    )
    assert status == 200
    assert created["scene"]["has_layout"] is True
    assert created["scene"]["has_glb"] is True
    assert (scenes_dir / "office-demo" / "scene.glb").stat().st_size > 0

    status, report = _http_json(f"{base_url}/api/scenes/office-demo/evaluate", method="POST")
    assert status == 200
    assert report["gate2_passed"] is True
    assert report["max_relative"] < 0.03

    status, cloud = _http_json(f"{base_url}/api/scenes/office-demo/pointcloud?max_points=1000")
    assert status == 200
    assert len(cloud["points"]) == 1000

    # Sửa đồ vật và lưu lại qua PUT /layout; kiểm tra từ chối dữ liệu sai lược đồ.
    layout = created["layout"]
    layout["objects"][0]["yaw_deg"] = 45.0
    status, saved = _http_json(
        f"{base_url}/api/scenes/office-demo/layout", method="PUT", payload=layout
    )
    assert status == 200
    assert saved["ok"] is True

    bad_layout = dict(layout, version="9.9")
    status, err = _http_json(
        f"{base_url}/api/scenes/office-demo/layout", method="PUT", payload=bad_layout
    )
    assert status == 400
    assert "error" in err

    # Sinh thêm phòng chữ L đa giác lõm rồi kiểm thử xoá mục phòng trên Server.
    status, l_res = _http_json(
        f"{base_url}/api/scenes/office-l/synth",
        method="POST",
        payload={"width": 5.6, "depth": 4.2, "height": 2.8, "shape": "l_shape", "seed": 1},
    )
    assert status == 200
    assert len(l_res["layout"]["room"]["floor_polygon"]) == 6

    status, scenes_before = _http_json(f"{base_url}/api/scenes")
    assert status == 200
    assert {s["id"] for s in scenes_before["scenes"]} >= {"office-demo", "office-l"}

    status, del_scene = _http_json(f"{base_url}/api/scenes/office-l", method="DELETE")
    assert status == 200
    assert del_scene["ok"] is True
    assert not (scenes_dir / "office-l").exists()

    status, scenes_after = _http_json(f"{base_url}/api/scenes")
    assert "office-l" not in {s["id"] for s in scenes_after["scenes"]}


def test_upload_video_extract_frames_and_detect_aruco(web_api, tmp_path: Path):
    base_url, _ = web_api
    status, _ = _http_json(f"{base_url}/api/scenes", method="POST", payload={"name": "video-room"})
    assert status == 201

    # Dựng video mẫu có gắn marker ArUco ID #3 để kiểm thử upload -> tách khung -> nhận diện.
    video_path = tmp_path / "sample.avi"
    writer = cv2.VideoWriter(str(video_path), cv2.VideoWriter_fourcc(*"MJPG"), 10.0, (480, 360))
    marker = generate_marker(3, side_mm=40, dpi=100)
    marker_bgr = cv2.cvtColor(marker, cv2.COLOR_GRAY2BGR)
    mh, mw = marker_bgr.shape[:2]
    for idx in range(12):
        frame = np.full((360, 480, 3), 220, dtype=np.uint8)
        cv2.rectangle(frame, (30 + idx * 3, 30), (440, 330), (80, 110, 150), 3)
        frame[40 : 40 + mh, 60 : 60 + mw] = marker_bgr
        writer.write(frame)
    writer.release()

    status, up = _http_json(
        f"{base_url}/api/scenes/video-room/upload",
        method="POST",
        payload=video_path.read_bytes(),
        headers={"Content-Type": "application/octet-stream", "X-Filename": "sample.avi"},
    )
    assert status == 200
    assert up["scene"]["has_video"] is True

    status, extracted = _http_json(
        f"{base_url}/api/scenes/video-room/frames",
        method="POST",
        payload={"fps": 3.0, "max_side": 480, "drop_blurriest": 0.1},
    )
    assert status == 200
    assert extracted["extracted_count"] >= 2
    assert 3 in extracted["markers"]["detected_marker_ids"]

    # Kiểm thử xoá video đã tải lên kèm xoá khung hình.
    status, deleted = _http_json(
        f"{base_url}/api/scenes/video-room/video?clear_frames=1",
        method="DELETE",
    )
    assert status == 200
    assert "sample.avi" in deleted["removed_videos"]
    assert deleted["scene"]["has_video"] is False
    assert deleted["scene"]["frame_count"] == 0

    # Gọi xoá lần nữa khi không còn video phải trả về 404 rõ ràng.
    status, _ = _http_json(f"{base_url}/api/scenes/video-room/video", method="DELETE")
    assert status == 404


def test_upload_photos_preserved_and_reconstruct_3d_on_unicode_path(tmp_path: Path):
    # Đặt scenes_dir trên đường dẫn chứa ký tự tiếng Việt (Đ, ư, ộ) để kiểm thử lỗi OpenCV/Open3D.
    vn_scenes = tmp_path / "Dữ liệu LTHĐT Văn Phòng" / "scenes"
    server = create_server("127.0.0.1", 0, scenes_dir=vn_scenes)
    port = server.server_address[1]
    base_url = f"http://127.0.0.1:{port}"
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        status, _ = _http_json(
            f"{base_url}/api/scenes", method="POST", payload={"name": "phong-hop"}
        )
        assert status == 201

        # 1. Tải trước 2 ảnh chụp phòng có cửa sổ sáng và Marker ArUco ID #1.
        marker = cv2.cvtColor(generate_marker(1, side_mm=45, dpi=100), cv2.COLOR_GRAY2BGR)
        mh, mw = marker.shape[:2]
        for idx, fname in enumerate(["anh_chup_1.jpg", "anh_chup_2.png"]):
            canvas = np.full((480, 640, 3), 205, dtype=np.uint8)
            # Ô cửa sổ sáng phía trên
            cv2.rectangle(canvas, (360 - idx * 20, 60), (540 - idx * 20, 210), (250, 252, 255), -1)
            # Bàn gỗ màu ấm phía dưới
            cv2.rectangle(canvas, (90, 300), (340, 430), (70, 120, 175), -1)
            canvas[120 : 120 + mh, 140 + idx * 12 : 140 + idx * 12 + mw] = marker
            ext = ".png" if fname.endswith(".png") else ".jpg"
            ok, buf = cv2.imencode(ext, canvas)
            assert ok
            st, _ = _http_json(
                f"{base_url}/api/scenes/phong-hop/upload",
                method="POST",
                payload=bytes(buf),
                headers={"Content-Type": "application/octet-stream", "X-Filename": fname},
            )
            assert st == 200

        # 2. Tải thêm video rồi bấm Tách khung hình -> 2 ảnh đã tải KHÔNG được biến mất.
        video_path = tmp_path / "walkthrough.avi"
        writer = cv2.VideoWriter(str(video_path), cv2.VideoWriter_fourcc(*"MJPG"), 10.0, (640, 480))
        for i in range(15):
            vf = np.full((480, 640, 3), 210, dtype=np.uint8)
            cv2.rectangle(vf, (380 - i * 6, 70), (550 - i * 6, 215), (248, 250, 255), -1)
            cv2.line(vf, (40, 90), (600, 90), (140, 140, 140), 2)
            cv2.line(vf, (40, 380), (600, 380), (120, 110, 100), 2)
            vf[150 : 150 + mh, 200 - i * 5 : 200 - i * 5 + mw] = marker
            writer.write(vf)
        writer.release()

        st, _ = _http_json(
            f"{base_url}/api/scenes/phong-hop/upload",
            method="POST",
            payload=video_path.read_bytes(),
            headers={"Content-Type": "application/octet-stream", "X-Filename": "walkthrough.avi"},
        )
        assert st == 200

        st, ext_res = _http_json(
            f"{base_url}/api/scenes/phong-hop/frames",
            method="POST",
            payload={"fps": 2.0, "max_side": 640, "drop_blurriest": 0.1},
        )
        assert st == 200
        assert ext_res["extracted_count"] >= 2
        frame_names = {f["name"] for f in ext_res["scene"]["frames"]}
        assert {"anh_chup_1.jpg", "anh_chup_2.png"} <= frame_names
        assert ext_res["scene"]["frame_count"] == 2 + ext_res["extracted_count"]

        # 3. Gọi API mô phỏng và dựng phòng 3D trực tiếp từ ảnh + khung hình video.
        st, recon_res = _http_json(
            f"{base_url}/api/scenes/phong-hop/reconstruct",
            method="POST",
            payload={
                "reference_height_m": 2.8,
                "marker_side_mm": 150.0,
                "detect_openings": True,
                "detect_objects": True,
            },
        )
        assert st == 200
        sc_meta = recon_res["scene"]
        assert sc_meta["has_recon"] is True
        assert sc_meta["has_points_metric"] is True
        assert sc_meta["has_layout"] is True
        assert sc_meta["has_glb"] is True

        layout = recon_res["layout"]
        assert layout["version"] == "0.1"
        assert abs(layout["room"]["height"] - 2.8) / 2.8 <= 0.03
        assert len(layout["room"]["walls"]) == 4
        assert any(op["type"] == "window" for op in layout["room"]["openings"])
        assert len(layout["objects"]) >= 2

        st, cloud = _http_json(f"{base_url}/api/scenes/phong-hop/pointcloud?max_points=800")
        assert st == 200
        assert len(cloud["points"]) == 800
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


def test_reconstruct_mixed_aspect_ratios_portrait_landscape_and_video(web_api, tmp_path: Path):
    """Kiểm thử hồi quy lỗi lkpyramid khi trộn ảnh dọc 3:4, ảnh ngang 4:3 và video dọc 9:16."""
    base_url, _ = web_api
    st, _ = _http_json(f"{base_url}/api/scenes", method="POST", payload={"name": "phong-tro"})
    assert st == 201

    # Ảnh 1: dọc 3:4 (800x600), Ảnh 2: ngang 4:3 (600x800) có nhiều góc cạnh đặc trưng ORB
    rng = np.random.default_rng(7)
    for fname, shape in [("doc_3_4.jpg", (800, 600, 3)), ("ngang_4_3.jpg", (600, 800, 3))]:
        img = (rng.integers(170, 220, size=shape, dtype=np.uint8)).copy()
        cv2.rectangle(img, (80, 60), (260, 200), (250, 252, 255), -1)
        cv2.rectangle(img, (60, shape[0] - 200), (280, shape[0] - 60), (45, 130, 60), -1)
        ok, buf = cv2.imencode(".jpg", img)
        assert ok
        st, _ = _http_json(
            f"{base_url}/api/scenes/phong-tro/upload",
            method="POST",
            payload=bytes(buf),
            headers={"Content-Type": "application/octet-stream", "X-Filename": fname},
        )
        assert st == 200

    # Video 9:16 (360x640 -> sau resize 640x360 khác hoàn toàn 640x480 và 480x640)
    vid = tmp_path / "portrait_9_16.avi"
    writer = cv2.VideoWriter(str(vid), cv2.VideoWriter_fourcc(*"MJPG"), 10.0, (360, 640))
    for i in range(12):
        vf = np.full((640, 360, 3), 205, dtype=np.uint8)
        cv2.rectangle(vf, (120 - i * 4, 80), (280 - i * 4, 240), (252, 252, 255), -1)
        cv2.line(vf, (20, 420), (340, 420), (90, 80, 70), 3)
        writer.write(vf)
    writer.release()

    st, _ = _http_json(
        f"{base_url}/api/scenes/phong-tro/upload",
        method="POST",
        payload=vid.read_bytes(),
        headers={"Content-Type": "application/octet-stream", "X-Filename": "portrait_9_16.avi"},
    )
    assert st == 200

    st, recon = _http_json(
        f"{base_url}/api/scenes/phong-tro/reconstruct",
        method="POST",
        payload={"reference_height_m": 2.8, "detect_openings": True, "detect_objects": True},
    )
    assert st == 200
    assert recon["scene"]["has_layout"] is True
    assert recon["scene"]["has_points_metric"] is True
    assert abs(recon["layout"]["room"]["height"] - 2.8) / 2.8 <= 0.03
