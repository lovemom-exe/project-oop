import hashlib
import io
import json
import zipfile
from pathlib import Path

import cv2
import numpy as np
import pytest

from office3d.datasets import DatasetDownloader, DatasetFile, SceneInputPreparer
from office3d.pipeline import SceneDir


def test_downloader_records_source_hash_and_reuses_complete_file(tmp_path):
    payload = b"ply\nformat ascii 1.0\nend_header\n"
    calls = []

    def opener(request, timeout):
        calls.append(request.full_url)
        return io.BytesIO(payload)

    source = DatasetFile("test.ply", "https://example.test/test.ply", len(payload))
    downloader = DatasetDownloader(opener)
    manifest = downloader.download(tmp_path, (source,))
    downloader.download(tmp_path, (source,))
    record = json.loads(manifest.read_text())["files"][0]
    assert record["sha256"] == hashlib.sha256(payload).hexdigest()
    assert record["url"] == source.url
    assert len(calls) == 1


def test_short_download_is_not_promoted_to_complete_file(tmp_path):
    downloader = DatasetDownloader(lambda request, timeout: io.BytesIO(b"short"))
    with pytest.raises(OSError, match="thiếu"):
        downloader.download(tmp_path, (DatasetFile("test.ply", "https://example.test", 100),))
    assert not (tmp_path / "test.ply").exists()


def test_bundlefusion_zip_selects_only_rgb_and_spans_whole_sequence(tmp_path):
    source = tmp_path / "office.zip"
    with zipfile.ZipFile(source, "w") as archive:
        for index in range(10):
            archive.writestr(f"office/frame-{index:06d}.color.jpg", b"rgb")
            archive.writestr(f"office/frame-{index:06d}.depth.png", b"depth")
        archive.writestr("../ignored.txt", b"outside")
    sd = SceneDir(tmp_path / "scene")
    paths = SceneInputPreparer().prepare(source, sd, max_images=3)
    assert len(paths) == 3
    mapping = json.loads((sd.root / "input_manifest.json").read_text())["images"]
    assert mapping[0]["source"].endswith("000000.color.jpg")
    assert mapping[-1]["source"].endswith("000009.color.jpg")
    assert all(path.read_bytes() == b"rgb" for path in paths)
    assert not (tmp_path / "ignored.txt").exists()
    assert SceneInputPreparer().prepare(source, sd, max_images=3) == paths
    with pytest.raises(ValueError, match="thay đổi"):
        SceneInputPreparer().prepare(source, sd, max_images=2)


def test_rgb_directory_and_video_inputs(tmp_path):
    source = tmp_path / "input"
    for kind in ("rgb", "depth"):
        (source / kind).mkdir(parents=True)
        for index in range(4):
            cv2.imwrite(str(source / kind / f"{index}.png"), np.full((24, 32, 3), index, np.uint8))
    paths = SceneInputPreparer().prepare(source, SceneDir(tmp_path / "images"), max_images=3)
    assert len(paths) == 3
    assert all(
        "rgb" in item["source"]
        for item in json.loads((tmp_path / "images/input_manifest.json").read_text())["images"]
    )
    video = tmp_path / "video.avi"
    writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"MJPG"), 10, (32, 24))
    for index in range(30):
        writer.write(np.full((24, 32, 3), index * 5, np.uint8))
    writer.release()
    paths = SceneInputPreparer().prepare(video, SceneDir(tmp_path / "video_scene"), max_images=3)
    assert len(paths) == 3
    assert all(Path(path).is_file() for path in paths)


@pytest.mark.parametrize("change", ["edit", "add", "remove"])
def test_nested_rgb_changes_invalidate_prepared_frames(tmp_path, change):
    source = tmp_path / "input"
    rgb = source / "rgb"
    rgb.mkdir(parents=True)
    for index in range(3):
        (rgb / f"{index}.jpg").write_bytes(b"original")
    sd = SceneDir(tmp_path / "scene")
    preparer = SceneInputPreparer()
    preparer.prepare(source, sd, max_images=2)
    original_mtime = source.stat().st_mtime_ns
    if change == "edit":
        (rgb / "0.jpg").write_bytes(b"changed image")
    elif change == "add":
        (rgb / "3.jpg").write_bytes(b"new image")
    else:
        (rgb / "0.jpg").unlink()
    assert source.stat().st_mtime_ns == original_mtime
    with pytest.raises(ValueError, match="thay đổi"):
        preparer.prepare(source, sd, max_images=2)


def test_sample_download_uses_ranges_and_preserves_all_mesh_vertices(tmp_path, monkeypatch):
    import re
    import struct

    import office3d.datasets as datasets

    zipped = io.BytesIO()
    with zipfile.ZipFile(zipped, "w") as archive:
        for index in range(5):
            archive.writestr(f"frame-{index:06d}.color.jpg", b"rgb")
            archive.writestr(f"frame-{index:06d}.depth.png", b"depth")
    header = (
        b"ply\nformat binary_little_endian 1.0\nelement vertex 3\n"
        b"property float x\nproperty float y\nproperty float z\nproperty uchar red\n"
        b"property uchar green\nproperty uchar blue\nproperty uchar alpha\n"
        b"element face 0\nproperty list uchar int vertex_indices\nend_header\n"
    )
    vertices = b"".join(struct.pack("<fffBBBB", i, i + 1, i + 2, 1, 2, 3, 255) for i in range(3))
    payloads = {"office3.zip": zipped.getvalue(), "office3.ply": header + vertices}
    sources = tuple(
        DatasetFile(name, "https://example.test/" + name, len(data))
        for name, data in payloads.items()
    )
    monkeypatch.setattr(datasets, "BUNDLEFUSION_OFFICE3", sources)

    def opener(request, timeout):
        first, last = map(
            int, re.fullmatch(r"bytes=(\d+)-(\d+)", request.get_header("Range")).groups()
        )
        data = payloads[request.full_url.rsplit("/", 1)[1]]
        response = io.BytesIO(data[first : last + 1])
        response.status = 206
        return response

    manifest = DatasetDownloader(opener).sample(tmp_path, max_images=2)
    records = json.loads(manifest.read_text())["files"]
    assert records[1]["n_vertices"] == 3
    with zipfile.ZipFile(tmp_path / "office3_rgb2.zip") as archive:
        assert archive.testzip() is None
        assert archive.namelist() == ["frame-000000.color.jpg", "frame-000004.color.jpg"]
    converted = (tmp_path / "office3_points.ply").read_bytes()
    assert b"element face" not in converted
    assert converted.endswith(vertices)
