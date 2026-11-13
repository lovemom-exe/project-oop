"""Bước 4: ước lượng bố cục phòng (sàn, tường, chiều cao) từ đám mây điểm đã căn trục."""

from __future__ import annotations

from abc import ABC, abstractmethod

from office3d.core import PointCloud, Room


class LayoutEstimator(ABC):
    """Đầu vào: đám mây điểm đơn vị mét, sàn ở z = 0, tường song song trục x hoặc y."""

    name: str = "base"

    @abstractmethod
    def estimate(self, cloud: PointCloud) -> Room: ...


class AxisAlignedBoxLayoutEstimator(LayoutEstimator):
    """Mốc so sánh đơn giản nhất: phòng = hộp bao của đám mây điểm, bỏ `percentile` % điểm
    ở mỗi đầu để chống nhiễu. Chỉ đúng với phòng chữ nhật đã căn trục."""

    name = "axis_aligned_box"

    def __init__(self, percentile: float = 0.5, wall_thickness: float = 0.10) -> None:
        self.percentile = percentile
        self.wall_thickness = wall_thickness

    def estimate(self, cloud: PointCloud) -> Room:
        lo, hi = cloud.bounds(self.percentile)
        size = hi - lo
        return Room.rectangle(
            width=float(size[0]),
            depth=float(size[1]),
            height=float(size[2]),
            origin=(float(lo[0]), float(lo[1])),
            wall_thickness=self.wall_thickness,
        )
