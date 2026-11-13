"""Bước 5 và 6: giao diện phát hiện đồ vật 3D và ghép mô hình nội thất."""

from __future__ import annotations

from abc import ABC, abstractmethod

from office3d.core import FurnitureItem, Similarity
from office3d.reconstruct.base import Reconstruction


class ObjectDetector3D(ABC):
    """Tìm đồ vật và trả về hộp bao trong hệ phòng (mét, z lên).

    `to_room` là phép biến đổi từ hệ của `reconstruction` sang hệ phòng (kết quả bước 3).
    """

    name: str = "base"

    @abstractmethod
    def detect(
        self, reconstruction: Reconstruction, to_room: Similarity
    ) -> list[FurnitureItem]: ...


class AssetMatcher(ABC):
    """Gán một mô hình nội thất (đường dẫn file .glb) cho mỗi đồ vật."""

    name: str = "base"

    @abstractmethod
    def match(self, item: FurnitureItem) -> FurnitureItem: ...
