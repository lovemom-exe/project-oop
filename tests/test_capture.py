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
