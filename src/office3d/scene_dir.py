"""Đường dẫn chuẩn trong một thư mục cảnh.

Thư mục cảnh:
    video.mp4            đầu vào (hoặc thư mục frames/ có sẵn ảnh)
    frames/              bước 1
    recon/               bước 2: cameras.json, points.ply, depths.npz
    points_metric.ply    bước 3: đám mây điểm đơn vị mét trong hệ phòng
    to_room.json         bước 3: phép biến đổi từ recon/ sang hệ phòng
    layout.json          bước 7
    floorplan.svg/.png   bước 7
    scene.glb            bước 7
    ground_truth.json    đáp án (phòng tổng hợp hoặc số đo tay), nếu có
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from office3d.capture import VIDEO_SUFFIXES


@dataclass(frozen=True)
class SceneDir:
    root: Path

    def __post_init__(self) -> None:
        object.__setattr__(self, "root", Path(self.root))

    frames = property(lambda self: self.root / "frames")
    recon = property(lambda self: self.root / "recon")
    cameras = property(lambda self: self.recon / "cameras.json")
    points_metric = property(lambda self: self.root / "points_metric.ply")
    to_room = property(lambda self: self.root / "to_room.json")
    layout = property(lambda self: self.root / "layout.json")
    ground_truth = property(lambda self: self.root / "ground_truth.json")
    floorplan_svg = property(lambda self: self.root / "floorplan.svg")
    floorplan_png = property(lambda self: self.root / "floorplan.png")
    glb = property(lambda self: self.root / "scene.glb")
    input_manifest = property(lambda self: self.root / "input_manifest.json")

    def video(self) -> Path | None:
        videos = sorted(p for p in self.root.glob("*") if p.suffix.lower() in VIDEO_SUFFIXES)
        return videos[0] if videos else None
