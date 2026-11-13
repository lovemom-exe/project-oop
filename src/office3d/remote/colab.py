"""Quản lý vòng đời và lệnh của một phiên Colab CLI."""

from __future__ import annotations

import re
from pathlib import Path

from office3d.remote.runner import CommandError, CommandRunner

GPU_UNAVAILABLE_MESSAGE = (
    "GPU không khả dụng (hết hạn mức miễn phí hoặc hết máy). "
    "Thử lại sau hoặc dùng Kaggle (docs/KAGGLE.md)"
)


class ColabGPUUnavailable(RuntimeError):
    """Colab không cấp được phiên GPU."""


class ColabSession:
    """Bọc các lệnh Colab CLI cho một phiên."""

    def __init__(
        self,
        name: str,
        runner: CommandRunner,
        gpu: str = "T4",
        keep: bool = False,
        timeout: int = 0,
    ) -> None:
        self.name = name
        self.runner = runner
        self.gpu = gpu
        self.keep = keep
        self.timeout = timeout
        self.started = False

    def __enter__(self) -> ColabSession:
        try:
            self.runner.run(["colab", "new", "-s", self.name, "--gpu", self.gpu])
        except CommandError as exc:
            if _is_gpu_unavailable(exc):
                raise ColabGPUUnavailable(GPU_UNAVAILABLE_MESSAGE) from exc
            raise
        self.started = True
        return self

    def __exit__(self, exc_type, exc, traceback) -> bool:
        if self.started and not self.keep:
            try:
                self.stop()
            except Exception:
                if exc is None:
                    raise
        return False

    def upload(self, local_path: Path, remote_path: str) -> None:
        self.runner.run(["colab", "upload", "-s", self.name, str(local_path), remote_path])

    def exec(self, script_path: Path) -> None:
        self.runner.run(
            [
                "colab",
                "exec",
                "-s",
                self.name,
                "-f",
                str(script_path),
                "--timeout",
                str(self.timeout),
            ]
        )

    def download(self, remote_path: str, local_path: Path) -> None:
        self.runner.run(["colab", "download", "-s", self.name, remote_path, str(local_path)])

    def stop(self) -> None:
        if self.started:
            self.runner.run(["colab", "stop", "-s", self.name])
            self.started = False


def _is_gpu_unavailable(error: CommandError) -> bool:
    output = f"{error.output} {error}"
    return bool(re.search(r"\b412\b|TooManyAssignmentsError", output, re.IGNORECASE))
