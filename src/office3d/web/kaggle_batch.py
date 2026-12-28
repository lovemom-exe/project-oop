"""Gửi một nhóm PLY lên Kaggle riêng tư qua CLI đã đăng nhập trên máy."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import time
import zipfile
from collections.abc import Callable
from pathlib import Path
from tempfile import TemporaryDirectory

from office3d.web.plans import prepare_scene

WHEEL = Path(__file__).resolve().parents[3] / "outputs/kaggle/office3d-0.1.0-py3-none-any.whl"


class KaggleError(RuntimeError):
    """Thông báo an toàn để trả cho web, không kèm log xác thực của CLI."""


class KaggleDenied(KaggleError):
    """Tài nguyên chưa được cấp quyền đọc hoặc tài khoản chưa xác thực."""


def _cli(*args: str) -> str:
    try:
        result = subprocess.run(
            ["kaggle", *args], capture_output=True, text=True, timeout=600, check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        raise KaggleError("Không chạy được Kaggle CLI hoặc kết nối đã quá hạn.") from None
    if result.returncode:
        message = (result.stderr + result.stdout).lower()
        if any(key in message for key in ("401", "403", "unauthorized", "login")):
            raise KaggleDenied(
                f"Kaggle từ chối {args[0]} {args[1]}. Kiểm tra quyền và kaggle auth login."
            )
        raise KaggleError(f"Kaggle không thực hiện được lệnh {args[0]} {args[1]}.")
    return result.stdout.strip()


def _wait(ref: str, kind: str, stage: Callable[[str], None]) -> None:
    deadline = time.monotonic() + 1800
    previous = ""
    retries = 0
    while time.monotonic() < deadline:
        try:
            response = _cli(kind, "status", ref).lower()
        except KaggleError:
            # Tài nguyên mới có thể chưa đọc được ngay sau khi tạo.
            retries += 1
            if retries > 4:
                raise
            time.sleep(8)
            continue
        retries = 0
        if kind == "datasets":
            status = response.splitlines()[-1]
            if status == "ready":
                return
            if status in {"failed", "deleted"}:
                raise KaggleError("Kaggle không tạo được bộ dữ liệu riêng tư.")
        else:
            match = re.search(r'has status "(?:kernelworkerstatus\.)?([a-z_]+)"', response)
            if not match:
                raise KaggleError("Không đọc được trạng thái xử lý trên Kaggle.")
            status = match[1]
            if status == "complete":
                return
            if status not in {"queued", "new_script", "running"}:
                raise KaggleError(f"Kaggle đã dừng. Kiểm tra nhật ký tại kaggle.com/code/{ref}.")
            if status != previous:
                stage(
                    "Kaggle đang dựng mặt bằng 2D và mô hình 3D…"
                    if status == "running"
                    else "Đang chờ máy chạy trên Kaggle…"
                )
                previous = status
        time.sleep(8)
    raise KaggleError(f"Quá 30 phút chờ Kaggle. Kiểm tra {ref} trên tài khoản của bạn.")


def _submit(root: Path, sources: list[Path], up: str, stage: Callable[[str], None]) -> str:
    data = root / "dataset"
    data.mkdir()
    _cli("datasets", "init", "-p", str(data))
    metadata = data / "dataset-metadata.json"
    owner = json.loads(metadata.read_text())["id"].split("/")[0]
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", owner) or owner.startswith("INSERT"):
        raise KaggleError("Hãy đăng nhập bằng kaggle auth login trước khi gửi PLY.")
    batch = sources[0].parent.name
    dataset = f"{owner}/office3d-input-{batch}"
    kernel = f"{owner}/office3d-rooms-{batch}"
    metadata.write_text(
        json.dumps(
            {
                "id": dataset,
                "title": f"Office3D Input {batch}",
                "isPrivate": True,
                "licenses": [{"name": "other"}],
                "description": "Original licenses apply. No redistribution.",
            }
        )
    )
    for index, source in enumerate(sources):
        shutil.copyfile(source, data / f"room-{index}.ply")
    shutil.copyfile(WHEEL, data / WHEEL.name)
    (data / "batch.json").write_text(json.dumps({"up": up, "count": len(sources)}))
    stage("Đang gửi dữ liệu PLY lên Kaggle riêng tư…")
    response = _cli("datasets", "create", "-p", str(data), "-q", "-t")
    if "creation error" in response.lower():
        raise KaggleError("Không tạo được bộ dữ liệu trên Kaggle.")
    stage("Kaggle đang chuẩn bị dữ liệu…")
    _wait(dataset, "datasets", stage)
    return _launch(root, dataset, kernel, stage)


def _launch(root: Path, dataset: str, kernel: str, stage: Callable[[str], None]) -> str:
    script = root / "script"
    script.mkdir()
    batch = kernel.rsplit("-", 1)[1]
    shutil.copyfile(Path(__file__).with_name("kaggle_worker.py"), script / "run.py")
    (script / "kernel-metadata.json").write_text(
        json.dumps(
            {
                "id": kernel,
                "title": f"Office3D Rooms {batch}",
                "code_file": "run.py",
                "language": "python",
                "kernel_type": "script",
                "is_private": True,
                "enable_gpu": False,
                "enable_internet": True,
                "dataset_sources": [dataset],
            }
        )
    )
    stage("Đang khởi chạy Office3D trên Kaggle…")
    # Quyền gắn dataset mới vào script đôi khi cập nhật sau trạng thái ready.
    for attempt in range(3):
        try:
            response = _cli("kernels", "push", "-p", str(script), "-t", "1500")
            break
        except KaggleDenied:
            if attempt == 2:
                raise
            stage("Đang chờ Kaggle cấp quyền đọc bộ dữ liệu mới…")
            time.sleep(10)
    if "successfully pushed" not in response.lower() or "not valid" in response.lower():
        raise KaggleError("Kaggle chưa nhận được script hoặc dữ liệu. Kiểm tra tài khoản.")
    return kernel


def _receive(archive: zipfile.ZipFile, index: int, source: Path, names: tuple[str, ...]) -> None:
    """Chỉ nhận đúng bộ kết quả của tệp gốc. Không giải nén đường dẫn từ xa."""
    prefix = f"{index}/"
    with source.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if archive.getinfo(prefix + "sha256").file_size != 64 or (
        archive.read(prefix + "sha256") != digest.encode()
    ):
        raise ValueError("Sai mã kiểm tra PLY")
    for name in names:
        info = archive.getinfo(prefix + name)
        if not 0 < info.file_size <= 64 * 1024 * 1024:
            raise ValueError("Kích thước kết quả không hợp lệ")
        content = archive.read(info)
        if name == "layout.json":
            prepare_scene(content)
        if name.endswith(".glb") and not content.startswith(b"glTF"):
            raise ValueError("GLB không hợp lệ")
        (source.parent / name).write_bytes(content)


def run_batch(
    sources: list[Path], up: str, names: tuple[str, ...], stage: Callable[[str], None]
) -> list[bool]:
    with TemporaryDirectory(prefix="office3d-") as directory:
        root = Path(directory)
        kernel = _submit(root, sources, up, stage)
        _wait(kernel, "kernels", stage)
        stage("Đang tải và kiểm tra bản vẽ từ Kaggle…")
        _cli("kernels", "output", kernel, "-p", str(root), "-q", "--file-pattern", r"^rooms\.zip$")
        results = []
        with zipfile.ZipFile(root / "rooms.zip") as archive:
            for index, source in enumerate(sources):
                try:
                    _receive(archive, index, source, names)
                except (KeyError, ValueError, zipfile.BadZipFile):
                    results.append(False)
                else:
                    results.append(True)
        return results
