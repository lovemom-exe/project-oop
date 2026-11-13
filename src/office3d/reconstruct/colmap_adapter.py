"""Lớp bọc COLMAP để đối chứng với MapAnything. Người A, giai đoạn 2.

Gợi ý: dùng `pycolmap` (cài cùng extra `colmap` của MapAnything, hoặc `pip install pycolmap`).
1. `pycolmap.extract_features` và `pycolmap.match_sequential` (ảnh từ video nên khớp tuần tự).
2. `pycolmap.incremental_mapping` lấy mô hình lớn nhất.
3. Đổi tư thế world2cam của COLMAP sang `Pose` cam2world; điểm thưa lấy từ `points3D`.
4. `is_metric=False`: COLMAP không biết tỉ lệ, bước 3 bắt buộc phải có marker.
"""

from __future__ import annotations

from pathlib import Path

from office3d.reconstruct.base import Reconstruction, Reconstructor


class ColmapReconstructor(Reconstructor):
    name = "colmap"

    def reconstruct(self, image_paths: list[Path]) -> Reconstruction:
        raise NotImplementedError("Người A: tích hợp pycolmap, xem docstring của module")
