"""Quy tắc cho file tải lên: định dạng, tên file an toàn và đọc multipart."""

from __future__ import annotations

import re
from email import policy
from email.parser import BytesParser
from pathlib import Path

from office3d.capture import IMAGE_SUFFIXES, VIDEO_SUFFIXES

# Định dạng web nhận theo đặc tả T07; HEIC chỉ dùng ở bước tái tạo.
IMAGE_EXTENSIONS = IMAGE_SUFFIXES - {".heic"}

FILE_KINDS = {
    **dict.fromkeys(VIDEO_SUFFIXES, "video"),
    **dict.fromkeys(IMAGE_EXTENSIONS, "image"),
    ".zip": "image_archive",
    ".ply": "point_cloud",
    ".json": "layout",
}
GPU_KINDS = {"video", "image", "image_archive"}


def extension(name: str) -> str:
    return Path(name).suffix.lower()


def is_supported(name: str) -> bool:
    return extension(name) in FILE_KINDS


def file_kind(name: str) -> str:
    return FILE_KINDS[extension(name)]


def needs_gpu(name: str) -> bool:
    return file_kind(name) in GPU_KINDS


def base_name(name: str) -> str:
    """Tên file người dùng thấy, bỏ đường dẫn kiểu Unix và Windows."""
    return name.replace("\\", "/").rsplit("/", 1)[-1] or "upload"


def safe_filename(name: str) -> str:
    """Loại bỏ đường dẫn và ký tự điều khiển khỏi tên file tải lên."""
    candidate = Path(name.replace("\\", "/")).name
    candidate = re.sub(r"[^A-Za-z0-9._-]+", "_", candidate).strip("._")
    return candidate or "upload"


def parse_multipart(body: bytes, content_type: str) -> list[tuple[str, bytes]]:
    """Đọc các phần file từ multipart bằng parser chuẩn của Python."""
    if not content_type.startswith("multipart/form-data"):
        raise ValueError("POST /api/jobs cần multipart/form-data hoặc application/json")
    message = BytesParser(policy=policy.default).parsebytes(
        f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode() + body
    )
    if not message.is_multipart():
        raise ValueError("multipart không hợp lệ")
    result: list[tuple[str, bytes]] = []
    for part in message.iter_parts():
        filename = part.get_filename()
        field_name = part.get_param("name", header="content-disposition")
        if filename and field_name == "files":
            result.append((filename, part.get_payload(decode=True) or b""))
    return result
