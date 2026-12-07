"""Tiện ích file dùng chung cho bước tải dữ liệu và notebook."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_json_atomic(path: Path, data: dict) -> None:
    """Chỉ thay metadata cũ sau khi ghi xong, tránh JSON dở khi phiên bị ngắt."""
    temporary = partial_path(path)
    temporary.write_text(json.dumps(data, indent=2) + "\n")
    temporary.replace(path)


def partial_path(path: Path) -> Path:
    """Tên file tạm cạnh `path`; ghi xong mới đổi sang tên thật."""
    return path.with_suffix(path.suffix + ".part")
