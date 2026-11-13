"""Sinh script Python tự chứa để chạy bộ tái tạo trên Colab."""

from __future__ import annotations

import json


def generate_reconstruct_script(
    chunk_names: list[str], wheel_name: str, max_images: int | None, requested_gpu: str
) -> str:
    """Sinh script máy ảo với tham số đã mã hoá bằng JSON."""
    chunks = json.dumps(chunk_names)
    wheel = json.dumps(wheel_name)
    images = json.dumps(max_images)
    gpu = json.dumps(requested_gpu)
    return f"""from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import torch

CHUNK_NAMES = {chunks}
WHEEL_NAME = {wheel}
MAX_IMAGES = {images}
REQUESTED_GPU = {gpu}
ROOT = Path("/content/office3d_remote")
FRAME_ARCHIVE = Path("/content/office3d_frames.zip")
RECON_ARCHIVE = Path("/content/recon.zip")
WHEEL_PATH = Path("/content") / WHEEL_NAME

with FRAME_ARCHIVE.open("wb") as output:
    for name in CHUNK_NAMES:
        with (Path("/content") / name).open("rb") as chunk:
            shutil.copyfileobj(chunk, output)

ROOT.mkdir(parents=True, exist_ok=True)
with zipfile.ZipFile(FRAME_ARCHIVE) as archive:
    archive.extractall(ROOT)

subprocess.run(
    [sys.executable, "-m", "pip", "install", f"{{WHEEL_PATH}}[recon]"],
    check=True,
)

from office3d.layout import AxisAlignedBoxLayoutEstimator
from office3d.pipeline import Pipeline, SceneDir
from office3d.reconstruct import MapAnythingReconstructor

if not torch.cuda.is_available():
    raise RuntimeError("Colab không cung cấp CUDA cho phiên này")
torch.cuda.reset_peak_memory_stats()
started = time.perf_counter()
pipeline = Pipeline(
    AxisAlignedBoxLayoutEstimator(),
    reconstructor=MapAnythingReconstructor(device="cuda"),
)
reconstruction = pipeline.reconstruct(
    SceneDir(ROOT), max_images=MAX_IMAGES, force=True
)
torch.cuda.synchronize()
elapsed = time.perf_counter() - started
metrics = {{
    "gpu": torch.cuda.get_device_name(0),
    "requested_gpu": REQUESTED_GPU,
    "images": len(reconstruction.image_paths),
    "elapsed_seconds": elapsed,
    "peak_vram_mb": torch.cuda.max_memory_allocated() / (1024 * 1024),
}}
(ROOT / "recon" / "remote_metrics.json").write_text(
    json.dumps(metrics, indent=2), encoding="utf-8"
)
with zipfile.ZipFile(RECON_ARCHIVE, "w", zipfile.ZIP_DEFLATED) as archive:
    recon_dir = ROOT / "recon"
    for path in sorted(recon_dir.rglob("*")):
        if path.is_file():
            archive.write(path, path.relative_to(recon_dir))
print(json.dumps(metrics, ensure_ascii=False))
"""
