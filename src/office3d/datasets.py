"""Tải dữ liệu mẫu có ghi nguồn, kích thước và SHA-256."""

from __future__ import annotations

import io
import json
import re
import shutil
import urllib.request
import zipfile
from dataclasses import asdict, dataclass
from pathlib import Path

from office3d.files import file_sha256, partial_path, write_json_atomic
from office3d.inputs import SceneInputPreparer, color_image_names, evenly_spaced

__all__ = [
    "BUNDLEFUSION_OFFICE3",
    "DatasetDownloader",
    "DatasetFile",
    "SceneInputPreparer",
    "file_sha256",
    "write_json_atomic",
]

USER_AGENT = "office3d/0.1"


@dataclass(frozen=True)
class DatasetFile:
    name: str
    url: str
    size: int


BUNDLEFUSION_OFFICE3 = (
    DatasetFile(
        "office3.zip",
        "https://graphics.stanford.edu/projects/bundlefusion/data/office3/office3.zip",
        480464454,
    ),
    DatasetFile(
        "office3.ply",
        "https://graphics.stanford.edu/projects/bundlefusion/data/office3/office3.ply",
        265565377,
    ),
)
DATASET_PAGE = "https://graphics.stanford.edu/projects/bundlefusion/"
DATASET_LICENSE = "CC-BY-NC-SA-4.0"

# Mesh của BundleFusion: mỗi đỉnh 3 float toạ độ + 4 byte màu = 16 byte.
PLY_VERTEX_PROPERTIES = [
    "property float x",
    "property float y",
    "property float z",
    "property uchar red",
    "property uchar green",
    "property uchar blue",
    "property uchar alpha",
]
PLY_VERTEX_BYTES = 16


class _RangeReader(io.RawIOBase):
    """Đọc ngẫu nhiên qua HTTP Range; có thể dùng lại prefix đã tải."""

    def __init__(self, source: DatasetFile, opener, prefix: Path | None = None) -> None:
        self.source, self.opener, self.prefix = source, opener, prefix
        self.position = 0
        self.cache_start, self.cache = 0, b""

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.position

    def seek(self, offset, whence=0):
        position = offset + (
            self.position if whence == 1 else self.source.size if whence == 2 else 0
        )
        if position < 0:
            raise ValueError("vị trí đọc âm")
        self.position = position
        return position

    def read(self, size=-1):
        size = min(size if size >= 0 else self.source.size, self.source.size - self.position)
        if size <= 0:
            return b""
        if self._in_prefix(size):
            with self.prefix.open("rb") as stream:
                stream.seek(self.position)
                data = stream.read(size)
        else:
            if not self._in_cache(size):
                self._fill_cache(size)
            start = self.position - self.cache_start
            data = self.cache[start : start + size]
        self.position += len(data)
        return data

    def _in_prefix(self, size: int) -> bool:
        return (
            self.prefix is not None
            and self.prefix.exists()
            and self.position + size <= self.prefix.stat().st_size
        )

    def _in_cache(self, size: int) -> bool:
        start = self.position - self.cache_start
        return start >= 0 and start + size <= len(self.cache)

    def _fill_cache(self, size: int) -> None:
        length = min(max(size, 65536), self.source.size - self.position)
        request = urllib.request.Request(
            self.source.url,
            headers={
                "Range": f"bytes={self.position}-{self.position + length - 1}",
                "User-Agent": USER_AGENT,
            },
        )
        with self.opener(request, timeout=60) as response:
            if getattr(response, "status", 206) != 206:
                raise OSError("máy chủ không hỗ trợ tải theo dải byte")
            self.cache = response.read(length + 1)
        if len(self.cache) != length:
            raise OSError("dải byte tải về thiếu hoặc sai kích thước")
        self.cache_start = self.position


class DatasetDownloader:
    """Kiểm tra độ dài, lưu hash cục bộ; hash không thay checksum do tác giả công bố."""

    def __init__(self, opener=None) -> None:
        self.opener = opener or urllib.request.urlopen

    def download(self, directory: str | Path, files=BUNDLEFUSION_OFFICE3) -> Path:
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        records = []
        for source in files:
            path = directory / source.name
            if not path.exists() or path.stat().st_size != source.size:
                self._fetch(source, path)
            if path.suffix == ".zip":
                self._check_zip(path)
            records.append({**asdict(source), "sha256": file_sha256(path)})
        manifest = directory / "sources.json"
        content = {
            "dataset": "BundleFusion office3",
            "source": DATASET_PAGE,
            "license": DATASET_LICENSE,
            "files": records,
            "checksum_note": "SHA-256 cục bộ sau tải; tác giả không công bố checksum.",
        }
        manifest.write_text(json.dumps(content, indent=2, ensure_ascii=False) + "\n")
        return manifest

    def _fetch(self, source: DatasetFile, path: Path) -> None:
        temporary = partial_path(path)
        request = urllib.request.Request(source.url, headers={"User-Agent": USER_AGENT})
        with self.opener(request, timeout=60) as response, temporary.open("wb") as stream:
            shutil.copyfileobj(response, stream, length=1024 * 1024)
        if temporary.stat().st_size != source.size:
            raise OSError(f"{source.name}: tải thiếu dữ liệu, hãy chạy lại")
        temporary.replace(path)

    @staticmethod
    def _check_zip(path: Path) -> None:
        with zipfile.ZipFile(path) as archive:
            if archive.testzip() is not None:
                raise OSError(f"ZIP bị hỏng: {path}")

    def sample(self, directory: str | Path, max_images: int = 30) -> Path:
        """Lấy ảnh màu cần dùng và toàn bộ đỉnh mesh, không tải depth/mặt tam giác."""
        if max_images < 2:
            raise ValueError("cần ít nhất 2 ảnh màu")
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        manifest = directory / "sources-sample.json"
        if self._sample_is_complete(manifest, max_images):
            return manifest
        records = []
        for source in BUNDLEFUSION_OFFICE3:
            prefix = directory / "download-parts" / (source.name + ".prefix")
            reader = _RangeReader(source, self.opener, prefix)
            if source.name.endswith(".zip"):
                path, details = self._sample_images(reader, directory, max_images)
            else:
                path, details = self._sample_vertices(reader, directory)
            records.append(
                {
                    "name": path.name,
                    "size": path.stat().st_size,
                    "sha256": file_sha256(path),
                    "source": asdict(source),
                    **details,
                }
            )
        content = {
            "dataset": "BundleFusion office3 sample",
            "max_images": max_images,
            "license": DATASET_LICENSE,
            "source": DATASET_PAGE,
            "files": records,
        }
        manifest.write_text(json.dumps(content, indent=2) + "\n")
        return manifest

    @staticmethod
    def _sample_is_complete(manifest: Path, max_images: int) -> bool:
        """Mẫu đã tải đủ khi mọi file còn nguyên kích thước và hash."""
        if not manifest.exists():
            return False
        saved = json.loads(manifest.read_text())
        records = saved.get("files", [])
        if saved.get("max_images") != max_images or not records:
            return False
        for record in records:
            path = manifest.parent / record["name"]
            if not path.is_file() or path.stat().st_size != record["size"]:
                return False
            if file_sha256(path) != record["sha256"]:
                return False
        return True

    @staticmethod
    def _sample_images(reader: _RangeReader, directory: Path, max_images: int) -> tuple[Path, dict]:
        path = directory / f"office3_rgb{max_images}.zip"
        temporary = partial_path(path)
        images = []
        with (
            zipfile.ZipFile(reader) as original,
            zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_STORED) as target,
        ):
            names = color_image_names(original.namelist())
            if len(names) < 2:
                raise ValueError("ZIP nguồn không có đủ ảnh màu")
            for name in evenly_spaced(names, max_images):
                data = original.read(name)  # ZipFile kiểm CRC của từng ảnh nguồn.
                target.writestr(Path(name).name, data)
                images.append({"source": name, "crc32": original.getinfo(name).CRC})
        temporary.replace(path)
        return path, {"images": images, "original_rgb_count": len(names)}

    @staticmethod
    def _sample_vertices(reader: _RangeReader, directory: Path) -> tuple[Path, dict]:
        beginning = reader.read(65536)
        header_end = beginning.index(b"end_header\n") + len(b"end_header\n")
        header = beginning[:header_end].decode("ascii")
        vertex_header = header.split("element face")[0]
        properties = [line for line in vertex_header.splitlines() if line.startswith("property ")]
        if "binary_little_endian" not in header or properties != PLY_VERTEX_PROPERTIES:
            raise ValueError("định dạng mesh nguồn đã thay đổi; cần kiểm tra lại")
        count = int(re.search(r"element vertex (\d+)", header)[1])
        remaining = count * PLY_VERTEX_BYTES
        if remaining <= 0 or header_end + remaining > reader.source.size:
            raise ValueError("số đỉnh trong header nguồn không hợp lệ")
        details = {
            "n_vertices": count,
            "source_bytes": [header_end, header_end + remaining],
            "conversion": "all vertices preserved, triangle faces omitted",
        }
        new_header = vertex_header + "comment vertices only, source BundleFusion\nend_header\n"
        reader.seek(header_end)
        path = directory / "office3_points.ply"
        temporary = partial_path(path)
        with temporary.open("wb") as target:
            target.write(new_header.encode("ascii"))
            while remaining:
                data = reader.read(min(remaining, 1024 * 1024))
                target.write(data)
                remaining -= len(data)
        temporary.replace(path)
        return path, details
