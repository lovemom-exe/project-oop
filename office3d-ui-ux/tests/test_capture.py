import cv2
import numpy as np

from office3d.capture import extract_frames, list_images, sharpness
from office3d.scale import detect_markers, generate_marker


def _write_video(path, frames=60, fps=30):
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), fps, (320, 240))
    rng = np.random.default_rng(0)
    for i in range(frames):
        img = (rng.uniform(size=(240, 320, 3)) * 255).astype(np.uint8)
        if i % 3 == 0:
            img = cv2.GaussianBlur(img, (21, 21), 8)  # khung nhoè
        writer.write(img)
    writer.release()


def test_extract_frames_keeps_sharpest_per_window(tmp_path):
    video = tmp_path / "v.avi"
    _write_video(video)
    frames = extract_frames(video, tmp_path / "frames", fps=2, drop_blurriest=0.0)
    assert len(frames) == 4  # 2 giây x 2 khung/giây
    assert len(list_images(tmp_path / "frames")) == 4
    blurred = cv2.GaussianBlur(cv2.imread(str(frames[0].path)), (21, 21), 8)
    assert all(f.sharpness > sharpness(blurred) for f in frames)


def test_marker_roundtrip_through_perspective():
    marker = generate_marker(3, side_mm=50, dpi=150)
    h, w = marker.shape
    src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    dst = np.float32([[40, 30], [w + 10, 50], [w - 20, h + 40], [20, h + 20]])
    warped = cv2.warpPerspective(
        marker, cv2.getPerspectiveTransform(src, dst), (w + 80, h + 80), borderValue=255
    )
    assert list(detect_markers(warped)) == [3]


def test_extract_frames_and_pointcloud_unicode_vietnamese_path(tmp_path):
    from office3d.capture import imread_unicode
    from office3d.core import PointCloud

    vn_dir = tmp_path / "Thư mục LTHĐT Tiếng Việt"
    vn_dir.mkdir(parents=True)
    video = vn_dir / "video_mẫu.avi"
    _write_video(video, frames=30, fps=15)

    frames = extract_frames(video, vn_dir / "frames", fps=2, drop_blurriest=0.0)
    assert len(frames) == 4
    saved_imgs = list_images(vn_dir / "frames")
    assert len(saved_imgs) == 4
    img0 = imread_unicode(saved_imgs[0])
    assert img0 is not None and img0.shape == (240, 320, 3)

    pts = np.array([[0.0, 0.0, 0.0], [4.2, 3.1, 2.7], [2.1, 1.5, 0.8]])
    cols = np.array([[0.9, 0.8, 0.7], [0.2, 0.5, 0.6], [0.4, 0.4, 0.4]])
    ply_path = vn_dir / "points_metric.ply"
    PointCloud(pts, cols).save(ply_path)
    loaded = PointCloud.load(ply_path)
    assert np.max(np.abs(loaded.points - pts)) < 1e-5
