"""Chuẩn bị tệp cục bộ và điều phối tái tạo trên Colab."""

from __future__ import annotations

import shlex
import shutil
import tempfile
import uuid
import zipfile
from collections.abc import Callable
from pathlib import Path

from office3d.layout import AxisAlignedBoxLayoutEstimator
from office3d.pipeline import Pipeline, SceneDir
from office3d.remote.archive import split_file
from office3d.remote.colab import ColabSession
from office3d.remote.runner import CommandRunner, SubprocessRunner
from office3d.remote.script import generate_reconstruct_script

MAX_CHUNK_MB = 50
REMOTE_ROOT = "/content/office3d_remote"
REMOTE_FRAMES_ARCHIVE = "/content/office3d_frames.zip"
REMOTE_RECON_ARCHIVE = "/content/recon.zip"


class RemoteReconstructJob:
    """Chạy bước 2 trên Colab rồi tải thư mục `recon/` về máy."""

    def __init__(
        self,
        scene_dir: Path,
        gpu: str = "T4",
        max_images: int | None = None,
        keep: bool = False,
        dry_run: bool = False,
        chunk_mb: int = MAX_CHUNK_MB,
        timeout: int = 0,
        runner: CommandRunner | None = None,
        project_root: Path | None = None,
        which: Callable[[str], str | None] = shutil.which,
    ) -> None:
        self.scene_dir = Path(scene_dir)
        self.gpu = gpu
        self.max_images = max_images
        self.keep = keep
        self.dry_run = dry_run
        self.chunk_mb = chunk_mb
        self.timeout = timeout
        self.runner = runner or SubprocessRunner()
        self.project_root = (
            Path(project_root) if project_root is not None else Path(__file__).resolve().parents[3]
        )
        self.which = which

    def run(self) -> Path:
        self._validate()
        if not (self.project_root / "pyproject.toml").is_file():
            raise FileNotFoundError(
                "không tìm thấy pyproject.toml; lệnh phải chạy từ repo đã clone"
            )
        if not self.dry_run and self.which("colab") is None:
            raise FileNotFoundError(
                "không tìm thấy `colab`; cài bằng `uv tool install google-colab-cli`"
            )

        sd = SceneDir(self.scene_dir)
        with tempfile.TemporaryDirectory(prefix="office3d-colab-") as temporary:
            stage = Path(temporary)
            images = Pipeline(AxisAlignedBoxLayoutEstimator()).frames(
                sd, max_images=self.max_images
            )
            if not images:
                raise ValueError("không có ảnh trong frames/")
            frame_archive = stage / "frames.zip"
            self._archive_frames(images, frame_archive)
            parts = split_file(frame_archive, self.chunk_mb * 1024 * 1024, stage)
            wheel = (
                self._build_wheel()
                if not self.dry_run
                else self.project_root / "dist" / "office3d-dry-run.whl"
            )
            script = stage / "remote_reconstruct.py"
            script.write_text(
                generate_reconstruct_script(
                    [part.name for part in parts],
                    wheel.name,
                    self.max_images,
                    self.gpu,
                ),
                encoding="utf-8",
            )
            session_name = self._session_name()
            commands = self._commands(session_name, parts, wheel, script, stage)
            if self.dry_run:
                for command in commands:
                    print(shlex.join(command))
                return sd.recon

            session = ColabSession(
                session_name,
                self.runner,
                gpu=self.gpu,
                keep=self.keep,
                timeout=self.timeout,
            )
            with session:
                for part in parts:
                    session.upload(part, f"/content/{part.name}")
                session.upload(wheel, f"/content/{wheel.name}")
                session.exec(script)
                downloaded = stage / "recon.zip"
                session.download(REMOTE_RECON_ARCHIVE, downloaded)
                self._extract_reconstruction(downloaded, sd.recon)
        return sd.recon

    def _validate(self) -> None:
        if self.max_images is not None and self.max_images <= 0:
            raise ValueError("--max-images phải lớn hơn 0")
        if not 1 <= self.chunk_mb <= MAX_CHUNK_MB:
            raise ValueError(f"--chunk-mb phải nằm trong [1, {MAX_CHUNK_MB}]")
        if self.timeout < 0:
            raise ValueError("--timeout không được âm")

    def _build_wheel(self) -> Path:
        self.runner.run(["uv", "build", "--wheel"], cwd=self.project_root)
        wheels = list((self.project_root / "dist").glob("office3d-*.whl"))
        if not wheels:
            raise FileNotFoundError("`uv build --wheel` không tạo dist/office3d-*.whl")
        return max(wheels, key=lambda path: path.stat().st_mtime_ns)

    @staticmethod
    def _archive_frames(images: list[Path], destination: Path) -> None:
        with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED) as archive:
            for path in images:
                archive.write(path, f"frames/{path.name}")

    @staticmethod
    def _extract_reconstruction(archive_path: Path, destination: Path) -> None:
        destination.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(archive_path) as archive:
            for member in archive.infolist():
                target = (destination / member.filename).resolve()
                if destination.resolve() not in target.parents and target != destination.resolve():
                    raise ValueError("recon.zip chứa đường dẫn không an toàn")
            archive.extractall(destination)

    @staticmethod
    def _session_name() -> str:
        return f"office3d-{uuid.uuid4().hex[:10]}"

    def _commands(
        self,
        session_name: str,
        parts: list[Path],
        wheel: Path,
        script: Path,
        stage: Path,
    ) -> list[list[str]]:
        commands = [["uv", "build", "--wheel"]]
        commands.append(["colab", "new", "-s", session_name, "--gpu", self.gpu])
        commands.extend(
            ["colab", "upload", "-s", session_name, str(part), f"/content/{part.name}"]
            for part in parts
        )
        commands.append(
            ["colab", "upload", "-s", session_name, str(wheel), f"/content/{wheel.name}"]
        )
        commands.append(
            [
                "colab",
                "exec",
                "-s",
                session_name,
                "-f",
                str(script),
                "--timeout",
                str(self.timeout),
            ]
        )
        commands.append(
            [
                "colab",
                "download",
                "-s",
                session_name,
                REMOTE_RECON_ARCHIVE,
                str(stage / "recon.zip"),
            ]
        )
        if not self.keep:
            commands.append(["colab", "stop", "-s", session_name])
        return commands
