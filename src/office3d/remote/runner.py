"""Chạy lệnh ngoài tiến trình, có thể thay bằng bản giả khi kiểm thử."""

from __future__ import annotations

import subprocess
import sys
from abc import ABC, abstractmethod
from collections.abc import Sequence
from pathlib import Path
from queue import Empty, Queue
from threading import Thread
from time import monotonic


class CommandError(RuntimeError):
    """Lệnh ngoài tiến trình thất bại."""

    def __init__(self, command: Sequence[str], returncode: int, output: str = "") -> None:
        self.command = tuple(command)
        self.returncode = returncode
        self.output = output
        super().__init__(f"lệnh {' '.join(command)} thất bại (mã {returncode})")


class CommandRunner(ABC):
    """Giao diện chạy lệnh ngoài tiến trình."""

    @abstractmethod
    def run(
        self,
        command: Sequence[str],
        *,
        cwd: Path | None = None,
        timeout: float | None = None,
    ) -> str:
        """Chạy lệnh và trả stdout; ném `CommandError` nếu thất bại."""


class SubprocessRunner(CommandRunner):
    """Bản chạy lệnh bằng `subprocess`."""

    def run(
        self,
        command: Sequence[str],
        *,
        cwd: Path | None = None,
        timeout: float | None = None,
    ) -> str:
        process = subprocess.Popen(
            list(command),
            cwd=cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        if process.stdout is None:
            raise RuntimeError("không mở được luồng output của tiến trình")

        lines: Queue[str | None] = Queue()

        def read_output() -> None:
            try:
                for line in process.stdout:
                    lines.put(line)
            finally:
                lines.put(None)

        reader = Thread(target=read_output, daemon=True)
        reader.start()
        output: list[str] = []
        deadline = monotonic() + timeout if timeout is not None else None
        timed_out = False

        while True:
            try:
                if deadline is None:
                    line = lines.get()
                else:
                    remaining = deadline - monotonic()
                    if remaining <= 0:
                        raise Empty
                    line = lines.get(timeout=remaining)
            except Empty:
                if process.poll() is None:
                    try:
                        process.kill()
                    except ProcessLookupError:
                        pass
                    timed_out = True
                deadline = None
                continue
            if line is None:
                break
            output.append(line)
            sys.stdout.write(line)
            sys.stdout.flush()

        reader.join()
        process.stdout.close()
        returncode = process.wait()
        captured_output = "".join(output)
        if timed_out:
            raise CommandError(command, 124, captured_output)
        if returncode:
            raise CommandError(command, returncode, captured_output)
        return captured_output
