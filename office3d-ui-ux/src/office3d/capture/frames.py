"""Bước 1: tách khung hình từ video và bỏ khung bị nhoè (an toàn với đường dẫn Unicode)."""

from __future__ import annotations

import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".heic", ".webp"}


@dataclass(frozen=True)
class Frame:
    index: int
    path: Path
    timestamp_s: float
    sharpness: float


def imread_unicode(path: str | Path, flags: int = cv2.IMREAD_COLOR) -> np.ndarray | None:
    """Đọc ảnh từ đường dẫn có dấu tiếng Việt (tránh lỗi ANSI `fopen` của OpenCV Windows)."""
    p = Path(path)
    if not p.is_file():
        return None
    raw = np.frombuffer(p.read_bytes(), dtype=np.uint8)
    if raw.size == 0:
        return None
    return cv2.imdecode(raw, flags)


def imwrite_unicode(path: str | Path, image: np.ndarray, params: list[int] | None = None) -> Path:
    """Ghi ảnh ra đường dẫn có dấu tiếng Việt, báo `OSError` nếu mã hoá thất bại."""
    dest = Path(path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    ext = dest.suffix.lower() or ".jpg"
    ok, buf = cv2.imencode(ext, image, params or [])
    if not ok:
        raise OSError(f"OpenCV không mã hoá được ảnh {dest}")
    dest.write_bytes(bytes(buf))
    return dest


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


def _open_video_unicode(video_path: Path) -> tuple[cv2.VideoCapture, Path | None]:
    """Mở video an toàn ngay cả khi đường dẫn chứa ký tự ngoài bảng mã ANSI."""
    cap = cv2.VideoCapture(str(video_path))
    if cap.isOpened():
        return cap, None
    cap.release()
    tmp = tempfile.NamedTemporaryFile(suffix=video_path.suffix or ".mp4", delete=False)
    tmp_path = Path(tmp.name)
    tmp.close()
    shutil.copy2(video_path, tmp_path)
    cap = cv2.VideoCapture(str(tmp_path))
    if not cap.isOpened():
        cap.release()
        tmp_path.unlink(missing_ok=True)
        raise OSError(f"OpenCV không mở được video {video_path}")
    return cap, tmp_path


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
    cap, tmp_video = _open_video_unicode(video_path)
    try:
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
            if i % window == 0 and best is not None:
                candidates.append(best)
                best = None
        if best is not None:
            candidates.append(best)
    finally:
        cap.release()
        if tmp_video is not None:
            tmp_video.unlink(missing_ok=True)

    if not candidates:
        raise ValueError(f"không đọc được khung hình nào từ {video_path}")

    threshold = np.quantile([c[2] for c in candidates], drop_blurriest) if drop_blurriest else -1
    kept = [c for c in candidates if c[2] >= threshold]

    out_dir.mkdir(parents=True, exist_ok=True)
    frames = []
    for n, (_, t, s, img) in enumerate(kept):
        path = out_dir / f"frame_{n:05d}.jpg"
        imwrite_unicode(path, img, [cv2.IMWRITE_JPEG_QUALITY, 95])
        frames.append(Frame(n, path, t, s))
    return frames


def list_images(folder: str | Path) -> list[Path]:
    """Ảnh trong thư mục, sắp xếp theo tên."""
    folder = Path(folder)
    if not folder.is_dir():
        raise NotADirectoryError(folder)
    return sorted(p for p in folder.iterdir() if p.suffix.lower() in IMAGE_SUFFIXES)
