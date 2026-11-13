"""Chia và ghép các tệp tải lên Colab."""

from __future__ import annotations

from pathlib import Path


def split_file(source: Path, chunk_size: int, output_dir: Path | None = None) -> list[Path]:
    """Chia tệp thành các phần tối đa `chunk_size` byte."""
    source = Path(source)
    if chunk_size <= 0:
        raise ValueError("chunk_size phải lớn hơn 0")
    output_dir = Path(output_dir) if output_dir is not None else source.parent
    output_dir.mkdir(parents=True, exist_ok=True)
    parts = []
    with source.open("rb") as stream:
        index = 0
        while chunk := stream.read(chunk_size):
            part = output_dir / f"{source.name}.part{index:05d}"
            part.write_bytes(chunk)
            parts.append(part)
            index += 1
    if not parts:
        part = output_dir / f"{source.name}.part00000"
        part.write_bytes(b"")
        parts.append(part)
    return parts


def join_files(parts: list[Path], destination: Path) -> Path:
    """Ghép các phần theo thứ tự danh sách."""
    if not parts:
        raise ValueError("cần ít nhất một phần để ghép")
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("wb") as output:
        for part in parts:
            with Path(part).open("rb") as chunk:
                while data := chunk.read(1024 * 1024):
                    output.write(data)
    return destination
