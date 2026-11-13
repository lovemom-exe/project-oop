"""Kiểm thử điều phối Colab mà không dùng mạng hoặc phiên thật."""

from __future__ import annotations

import ast
import hashlib
import io
import os
import sys
import zipfile
from pathlib import Path

import pytest

from office3d.remote.archive import join_files, split_file
from office3d.remote.colab import (
    GPU_UNAVAILABLE_MESSAGE,
    ColabGPUUnavailable,
    ColabSession,
)
from office3d.remote.job import RemoteReconstructJob
from office3d.remote.runner import CommandError, CommandRunner
from office3d.remote.script import generate_reconstruct_script


class FakeRunner(CommandRunner):
    def __init__(
        self,
        fail_on: str | None = None,
        failure: str = "",
        create_wheels: bool = True,
    ) -> None:
        self.commands: list[list[str]] = []
        self.fail_on = fail_on
        self.failure = failure
        self.create_wheels = create_wheels

    def run(
        self,
        command: list[str] | tuple[str, ...],
        *,
        cwd: Path | None = None,
        timeout: float | None = None,
    ) -> str:
        command = list(command)
        self.commands.append(command)
        if self.fail_on and self.fail_on in command:
            raise CommandError(command, 1, self.failure)
        if command[:2] == ["uv", "build"] and self.create_wheels:
            assert cwd is not None
            dist = cwd / "dist"
            dist.mkdir(parents=True, exist_ok=True)
            older = dist / "office3d-older.whl"
            newer = dist / "office3d-newer.whl"
            older.write_bytes(b"old wheel")
            newer.write_bytes(b"new wheel")
            os.utime(older, ns=(1_000_000_000, 1_000_000_000))
            os.utime(newer, ns=(2_000_000_000, 2_000_000_000))
        if command[1] == "download":
            destination = Path(command[-1])
            destination.parent.mkdir(parents=True, exist_ok=True)
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w") as archive:
                archive.writestr("cameras.json", "{}")
                archive.writestr("points.ply", "ply\n")
                archive.writestr("depths.npz", "data")
                archive.writestr("remote_metrics.json", "{}")
            destination.write_bytes(buffer.getvalue())
        return ""


def _make_scene(tmp_path: Path) -> Path:
    scene = tmp_path / "scene"
    frames = scene / "frames"
    frames.mkdir(parents=True)
    (frames / "frame_00000.jpg").write_bytes(b"image bytes")
    return scene


def _job(
    scene: Path,
    runner: CommandRunner,
    tmp_path: Path,
    **options,
) -> RemoteReconstructJob:
    which = options.pop("which", lambda _: "/usr/bin/colab")
    root = tmp_path / "project"
    root.mkdir(parents=True, exist_ok=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    job = RemoteReconstructJob(
        scene,
        runner=runner,
        project_root=root,
        which=which,
        **options,
    )
    return job


def test_remote_job_orders_commands_and_downloads_outputs(tmp_path: Path) -> None:
    runner = FakeRunner()
    scene = _make_scene(tmp_path)

    recon = _job(scene, runner, tmp_path, chunk_mb=1).run()

    operations = [command[1] for command in runner.commands]
    assert operations[:2] == ["build", "new"]
    assert operations.count("upload") == 2
    assert operations[4:7] == ["exec", "download", "stop"]
    uploaded_wheel = next(
        command[4]
        for command in runner.commands
        if command[:2] == ["colab", "upload"] and command[4].endswith(".whl")
    )
    assert Path(uploaded_wheel).name == "office3d-newer.whl"
    assert (recon / "cameras.json").exists()
    assert (recon / "points.ply").exists()
    assert (recon / "depths.npz").exists()
    assert (recon / "remote_metrics.json").exists()


def test_remote_job_stops_after_exec_error(tmp_path: Path) -> None:
    runner = FakeRunner(fail_on="exec", failure="kernel error")
    job = _job(_make_scene(tmp_path), runner, tmp_path)

    with pytest.raises(CommandError):
        job.run()

    assert [command[1] for command in runner.commands][-1] == "stop"


def test_keep_skips_stop_command(tmp_path: Path) -> None:
    runner = FakeRunner()
    _job(_make_scene(tmp_path), runner, tmp_path, keep=True).run()

    assert [command[1] for command in runner.commands][-1] == "download"
    assert "stop" not in [command[1] for command in runner.commands]


@pytest.mark.parametrize("failure", ["HTTP 412", "TooManyAssignmentsError"])
def test_gpu_allocation_errors_are_recognized(failure: str) -> None:
    runner = FakeRunner(fail_on="new", failure=failure)

    with pytest.raises(ColabGPUUnavailable, match="GPU không khả dụng"):
        with ColabSession("test-session", runner):
            pytest.fail("phiên không thể được tạo")


def test_gpu_allocation_error_message_and_exit_code(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import office3d.remote
    from office3d.cli import main

    class FailedJob:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def run(self) -> Path:
            raise ColabGPUUnavailable(GPU_UNAVAILABLE_MESSAGE)

    monkeypatch.setattr(office3d.remote, "RemoteReconstructJob", FailedJob)
    with pytest.raises(SystemExit) as error:
        main(["remote-reconstruct", str(tmp_path)])

    assert error.value.code != 0
    assert GPU_UNAVAILABLE_MESSAGE in capsys.readouterr().err


def test_split_and_join_preserve_bytes_with_small_chunks(tmp_path: Path) -> None:
    source = tmp_path / "input.zip"
    payload = bytes(range(251)) * 13
    source.write_bytes(payload)

    parts = split_file(source, chunk_size=7, output_dir=tmp_path / "parts")
    joined = join_files(parts, tmp_path / "joined.zip")

    assert all(part.stat().st_size <= 7 for part in parts)
    assert hashlib.sha256(joined.read_bytes()).digest() == hashlib.sha256(payload).digest()


def test_remote_script_is_valid_and_embeds_arguments() -> None:
    script = generate_reconstruct_script(
        ["frames.zip.part00000", "frames.zip.part00001"],
        "office3d-0.1.0-py3-none-any.whl",
        23,
        "T4",
    )

    ast.parse(script)
    assert '"frames.zip.part00001"' in script
    assert '"office3d-0.1.0-py3-none-any.whl"' in script
    assert "MAX_IMAGES = 23" in script
    assert 'REQUESTED_GPU = "T4"' in script


def test_dry_run_needs_no_colab_on_path(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    runner = FakeRunner()
    job = _job(
        _make_scene(tmp_path),
        runner,
        tmp_path,
        dry_run=True,
        which=lambda _: None,
    )

    job.run()

    output = capsys.readouterr().out
    assert "colab new" in output
    assert "colab upload" in output
    assert "colab exec" in output
    assert "colab download" in output
    assert "colab stop" in output
    assert "uv build --wheel" in output
    assert runner.commands == []


def test_build_wheel_reports_missing_output(tmp_path: Path) -> None:
    runner = FakeRunner(create_wheels=False)
    job = _job(_make_scene(tmp_path), runner, tmp_path)

    with pytest.raises(FileNotFoundError, match="không tạo dist/office3d-\\*\\.whl"):
        job.run()

    assert runner.commands == [["uv", "build", "--wheel"]]


def test_project_root_must_be_a_cloned_repository(tmp_path: Path) -> None:
    runner = FakeRunner()
    scene = _make_scene(tmp_path)
    missing_root = tmp_path / "not-a-repository"
    job = RemoteReconstructJob(scene, runner=runner, project_root=missing_root)

    with pytest.raises(FileNotFoundError, match="lệnh phải chạy từ repo đã clone"):
        job.run()

    assert runner.commands == []


def test_subprocess_runner_streams_combined_output_and_returns_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import office3d.remote.runner as runner_module
    from office3d.remote.runner import SubprocessRunner

    marker = tmp_path / "first-line-was-streamed"
    script = "\n".join(
        [
            "import time",
            "from pathlib import Path",
            "print('dòng một', flush=True)",
            f"marker = Path({str(marker)!r})",
            "deadline = time.monotonic() + 1.5",
            "while not marker.exists() and time.monotonic() < deadline:",
            "    time.sleep(0.01)",
            "print('dòng hai' if marker.exists() else 'chưa stream')",
        ]
    )

    class StreamingCapture:
        def __init__(self) -> None:
            self.output = ""

        def write(self, value: str) -> int:
            self.output += value
            if "dòng một\n" in self.output:
                marker.touch()
            return len(value)

        def flush(self) -> None:
            pass

    capture = StreamingCapture()
    monkeypatch.setattr(runner_module.sys, "stdout", capture)
    command = [
        sys.executable,
        "-u",
        "-c",
        "import sys; "
        + script.replace(
            "print('dòng một', flush=True)",
            "print('dòng một', flush=True); print('dòng lỗi', file=sys.stderr, flush=True)",
        ),
    ]

    output = SubprocessRunner().run(command)

    assert output == "dòng một\ndòng lỗi\ndòng hai\n"
    assert capture.output == output


def test_subprocess_runner_timeout_keeps_streamed_output() -> None:
    from office3d.remote.runner import SubprocessRunner

    command = [sys.executable, "-u", "-c", "print('đang chạy'); import time; time.sleep(2)"]

    with pytest.raises(CommandError) as error:
        SubprocessRunner().run(command, timeout=0.1)

    assert error.value.returncode == 124
    assert error.value.output == "đang chạy\n"
