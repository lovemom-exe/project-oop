"""Bố cục phòng bằng khớp mặt phẳng. Người B, giai đoạn 2.

Gợi ý thuật toán:
1. Chiều cao trần: histogram toạ độ z, đỉnh cao nhất phía trên cùng (bỏ đèn, quạt treo).
2. Lấy các điểm trong dải z từ 0.3 m đến (trần - 0.3 m) để bỏ sàn, trần và phần lớn đồ đạc.
3. Chiếu xuống mặt sàn thành ảnh mật độ (ô 2 cm); tường là các đường có mật độ cao.
4. RANSAC lặp nhiều lần (`Plane.from_points` cho bước khớp) tìm các mặt phẳng đứng;
   giữ mặt có pháp tuyến gần trục x hoặc y (giả thiết Manhattan).
5. Giao các đường tường liên tiếp để ra đỉnh đa giác sàn, sắp ngược chiều kim đồng hồ.
6. Kiểm thử với `office3d.synth.make_synthetic_room`: so với `AxisAlignedBoxLayoutEstimator`.
"""

from __future__ import annotations

from office3d.core import PointCloud, Room
from office3d.layout.base import LayoutEstimator


class PlaneFitLayoutEstimator(LayoutEstimator):
    name = "plane_fit"

    def __init__(self, cell_size_m: float = 0.02, ransac_distance_m: float = 0.02) -> None:
        self.cell_size_m = cell_size_m
        self.ransac_distance_m = ransac_distance_m

    def estimate(self, cloud: PointCloud) -> Room:
        raise NotImplementedError("Người B: khớp mặt phẳng tường, xem docstring của module")
