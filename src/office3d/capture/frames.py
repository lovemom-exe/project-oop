"""Bước 1: tách khung hình từ video và bỏ khung bị nhoè."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".heic", ".webp"}
VIDEO_SUFFIXES = (".mp4", ".mov", ".m4v", ".avi", ".mkv")


@dataclass(frozen=True)
class Frame:
    index: int
    path: Path
    timestamp_s: float
    sharpness: float


def sharpness(image_bgr: np.ndarray) -> float:
    """Độ nét = phương sai của toán tử Laplace trên ảnh xám. Ảnh nhoè cho giá trị nhỏ."""
    gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY) if image_bgr.ndim == 3 else image_bgr
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def resize_max_side(image: np.ndarray, max_side: int) -> np.ndarray:
    h, w = image.shape[:2]
    scale = max_side / max(h, w)
    if scale >= 1.0:
        return image
    return cv2.resize(image, (round(w * scale), round(h * scale)), interpolation=cv2.INTER_AREA)


def extract_frames(
    video_path: str | Path,
    out_dir: str | Path,
    fps: float = 2.0,
    max_side: int = 1024,
    drop_blurriest: float = 0.2,
) -> list[Frame]:
    """Lấy khoảng `fps` khung mỗi giây, thu nhỏ cạnh dài về `max_side` pixel.

    Trong mỗi cửa sổ 1/fps giây, giữ khung nét nhất thay vì khung đầu tiên. Sau đó bỏ
    `drop_blurriest` (tỉ lệ) số khung nhoè nhất. Ảnh ghi ra `frame_00000.jpg`, ...
    """
    video_path, out_dir = Path(video_path), Path(out_dir)
    if not video_path.exists():
        raise FileNotFoundError(video_path)
    if not 0.0 <= drop_blurriest < 1.0:
        raise ValueError("drop_blurriest phải trong [0, 1)")
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise OSError(f"OpenCV không mở được video {video_path}")
    video_fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    window = max(1, round(video_fps / fps))

    candidates: list[tuple[int, float, float, np.ndarray]] = []
    best: tuple[int, float, float, np.ndarray] | None = None
    i = 0
    while True:
        ok, img = cap.read()
        if not ok:
            break
        img = resize_max_side(img, max_side)
        s = sharpness(img)
        if best is None or s > best[2]:
            best = (i, i / video_fps, s, img)
        i += 1
        if i % window == 0:
            candidates.append(best)
            best = None
    if best is not None:
        candidates.append(best)
    cap.release()
    if not candidates:
        raise ValueError(f"không đọc được khung hình nào từ {video_path}")

    threshold = np.quantile([c[2] for c in candidates], drop_blurriest) if drop_blurriest else -1
    kept = [c for c in candidates if c[2] >= threshold]

    out_dir.mkdir(parents=True, exist_ok=True)
    frames = []
    for n, (_, t, s, img) in enumerate(kept):
        path = out_dir / f"frame_{n:05d}.jpg"
        cv2.imwrite(str(path), img, [cv2.IMWRITE_JPEG_QUALITY, 95])
        frames.append(Frame(n, path, t, s))
    return frames


def list_images(folder: str | Path) -> list[Path]:
    """Ảnh trong thư mục, sắp xếp theo tên."""
    folder = Path(folder)
    if not folder.is_dir():
        raise NotADirectoryError(folder)
    return sorted(p for p in folder.iterdir() if p.suffix.lower() in IMAGE_SUFFIXES)
