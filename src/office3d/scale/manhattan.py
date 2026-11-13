"""Căn đám mây điểm về hệ trục phòng theo giả thiết Manhattan. Người A, giai đoạn 2.

Gợi ý thuật toán:
1. Ước lượng pháp tuyến (`PointCloud.to_open3d().estimate_normals`).
2. RANSAC tìm mặt phẳng lớn nhất có pháp tuyến gần hướng "lên" của camera
   (trung bình trục -y của các camera OpenCV) -> mặt sàn. Pháp tuyến sàn = trục z mới.
3. Chiếu pháp tuyến các điểm còn lại lên mặt sàn, lập histogram góc theo modulo 90 độ;
   đỉnh histogram cho hướng tường -> trục x mới.
4. Tịnh tiến để sàn ở z = 0 và góc nhỏ nhất của phòng ở x = y = 0.
"""

from __future__ import annotations

from office3d.core import PointCloud, Similarity
from office3d.scale.base import FrameAligner


class ManhattanAligner(FrameAligner):
    name = "manhattan"

    def __init__(self, ransac_distance_m: float = 0.02, angle_bins: int = 90) -> None:
        self.ransac_distance_m = ransac_distance_m
        self.angle_bins = angle_bins

    def align(self, cloud: PointCloud) -> Similarity:
        raise NotImplementedError("Người A: RANSAC mặt sàn và histogram hướng tường")
