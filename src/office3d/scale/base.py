"""Bước 3: giao diện cho việc quy về mét và căn hệ trục phòng."""

from __future__ import annotations

from abc import ABC, abstractmethod

from office3d.core import PointCloud, Similarity
from office3d.reconstruct.base import Reconstruction


class ScaleEstimator(ABC):
    """Tìm hệ số s sao cho (khoảng cách tái tạo) x s = (khoảng cách thật, tính bằng mét)."""

    name: str = "base"

    @abstractmethod
    def estimate(self, reconstruction: Reconstruction) -> float: ...


class FrameAligner(ABC):
    """Tìm phép xoay và tịnh tiến đưa đám mây điểm (đã là mét) về hệ phòng.

    Hệ phòng: sàn nằm trên z = 0, trục z hướng lên, tường song song với trục x hoặc y,
    và mọi điểm của phòng có x, y không âm.
    """

    name: str = "base"

    @abstractmethod
    def align(self, cloud: PointCloud, reconstruction: Reconstruction | None = None) -> Similarity:
        """`reconstruction` (tuỳ chọn) cho thêm gợi ý, ví dụ hướng lên suy từ tư thế camera.

        Chỉ dùng hướng của camera, không dùng vị trí, nên không phụ thuộc tỉ lệ của `cloud`.
        """


class IdentityAligner(FrameAligner):
    """Không xoay gì. Dùng khi dữ liệu đã được căn trục sẵn (ví dụ phòng tổng hợp)."""

    name = "identity"

    def align(self, cloud: PointCloud, reconstruction: Reconstruction | None = None) -> Similarity:
        return Similarity()
