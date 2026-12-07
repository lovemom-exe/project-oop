"""Chuẩn bị ảnh màu cho bước tái tạo từ video, thư mục ảnh hoặc ZIP; không cần GPU."""

from __future__ import annotations

import hashlib
import json
import shutil
import zipfile
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import TypeVar

import numpy as np

from office3d.capture import IMAGE_SUFFIXES, VIDEO_SUFFIXES, extract_frames, list_images
from office3d.files import write_json_atomic
from office3d.scene_dir import SceneDir

NON_COLOR_FOLDERS = {
    "depth",
    "depths",
    "normal",
    "normals",
    "mask",
    "masks",
    "semantic",
    "instance",
}
NON_COLOR_TAGS = (".depth", ".normal", ".mask")

T = TypeVar("T")


def evenly_spaced(items: Sequence[T], limit: int) -> list[T]:
    """Chọn tối đa `limit` phần tử trải đều, luôn giữ phần tử đầu và cuối."""
    indices = np.linspace(0, len(items) - 1, min(limit, len(items)), dtype=int)
    return [items[index] for index in indices]


def color_image_names(names: list[str]) -> list[str]:
    """Lọc ảnh màu: ưu tiên `*.color.jpg`, rồi thư mục `rgb/`, rồi ảnh không phải depth/mask."""
    images = sorted(name for name in names if Path(name).suffix.lower() in IMAGE_SUFFIXES)
    color = [name for name in images if name.lower().endswith(".color.jpg")]
    if color:
        return color
    rgb = [name for name in images if "rgb" in _folders(name)]
    if rgb:
        return rgb
    return [
        name
        for name in images
        if NON_COLOR_FOLDERS.isdisjoint(_folders(name))
        and not any(tag in Path(name).stem.lower() for tag in NON_COLOR_TAGS)
    ]


def _folders(name: str) -> list[str]:
    return [part.lower() for part in Path(name).parts[:-1]]


def _color_names_in_folder(folder: Path) -> list[str]:
    return color_image_names(
        [str(path.relative_to(folder)) for path in folder.rglob("*") if path.is_file()]
    )


class SceneInputPreparer:
    """Chỉ chép ảnh màu vào frames; lưu ánh xạ tên gốc, không giải nén đường dẫn ZIP."""

    @classmethod
    def source_identity(cls, source: Path, max_images: int) -> dict:
        """Theo dõi cả ảnh trong thư mục con; mtime thư mục gốc không đủ."""
        source = source.resolve()
        stat = source.stat()
        identity = {
            "source": str(source),
            "max_images": max_images,
            "mtime_ns": stat.st_mtime_ns,
        }
        if source.is_file():
            identity["size"] = stat.st_size
        else:
            images = []
            for name in _color_names_in_folder(source):
                stat = (source / name).stat()
                images.append((name, stat.st_size, stat.st_mtime_ns))
            identity["images_signature"] = hashlib.sha256(json.dumps(images).encode()).hexdigest()
        return identity

    def prepare(
        self, source: str | Path, sd: SceneDir, max_images: int = 30, force: bool = False
    ) -> list[Path]:
        source = Path(source).resolve()
        if not source.exists():
            raise FileNotFoundError(source)
        if max_images < 2:
            raise ValueError("cần ít nhất 2 ảnh cho tái tạo nhiều góc")
        sd.root.mkdir(parents=True, exist_ok=True)
        identity = self.source_identity(source, max_images)
        if not force:
            prepared = self._prepared_frames(sd, identity)
            if prepared:
                return prepared
        self._clear_frames(source, sd, force)
        if source.suffix.lower() in VIDEO_SUFFIXES:
            mapping = self._from_video(source, sd.frames, max_images)
        elif source.suffix.lower() == ".zip":
            mapping = self._from_zip(source, sd.frames, max_images)
        else:
            mapping = self._from_folder(source, sd.frames, max_images)
        if len(mapping) < 2:
            raise ValueError("video không đủ 2 khung hình dùng được")
        write_json_atomic(sd.input_manifest, {**identity, "images": mapping})
        return [sd.frames / item["frame"] for item in mapping]

    @staticmethod
    def _prepared_frames(sd: SceneDir, identity: dict) -> list[Path]:
        """Khung hình của lượt trước nếu còn đủ; báo lỗi khi đầu vào đã đổi."""
        if not sd.input_manifest.exists():
            return []
        previous = json.loads(sd.input_manifest.read_text())
        if any(previous.get(key) != value for key, value in identity.items()):
            raise ValueError("đầu vào thay đổi; dùng force=True hoặc thư mục cảnh mới")
        paths = [sd.frames / item["frame"] for item in previous["images"]]
        return paths if all(path.is_file() for path in paths) else []

    @staticmethod
    def _clear_frames(source: Path, sd: SceneDir, force: bool) -> None:
        existing = list_images(sd.frames) if sd.frames.exists() else []
        if source == sd.frames.resolve():
            raise ValueError("đầu vào phải khác frames/ của cảnh đầu ra")
        if existing and not force:
            raise FileExistsError("frames/ đã có dữ liệu; dùng force=True hoặc cảnh mới")
        for path in existing:
            path.unlink()
        sd.frames.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _from_video(source: Path, out: Path, max_images: int) -> list[dict]:
        frames = extract_frames(source, out)
        kept = {frame.path for frame in evenly_spaced(frames, max_images)}
        mapping = []
        for frame in frames:
            if frame.path in kept:
                mapping.append({"source": f"{frame.timestamp_s:.6f}s", "frame": frame.path.name})
            else:
                frame.path.unlink()
        return mapping

    @classmethod
    def _from_zip(cls, source: Path, out: Path, max_images: int) -> list[dict]:
        with zipfile.ZipFile(source) as archive:

            def copy(name: str, target: Path) -> None:
                with archive.open(name) as src, target.open("wb") as dst:
                    shutil.copyfileobj(src, dst)

            names = color_image_names(archive.namelist())
            return cls._copy_images(names, out, max_images, copy)

    @classmethod
    def _from_folder(cls, source: Path, out: Path, max_images: int) -> list[dict]:
        def copy(name: str, target: Path) -> None:
            shutil.copyfile(source / name, target)

        return cls._copy_images(_color_names_in_folder(source), out, max_images, copy)

    @staticmethod
    def _copy_images(
        names: list[str], out: Path, max_images: int, copy: Callable[[str, Path], None]
    ) -> list[dict]:
        if len(names) < 2:
            raise ValueError("không tìm đủ 2 ảnh màu trong đầu vào")
        mapping = []
        for index, name in enumerate(evenly_spaced(names, max_images)):
            target = out / f"frame_{index:05d}{Path(name).suffix.lower()}"
            copy(name, target)
            mapping.append({"source": name, "frame": target.name})
        return mapping
