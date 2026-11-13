"""Phát hiện đồ vật bằng phân vùng ảnh 2D rồi nâng lên 3D.

Chia việc: người A làm nửa 2D (bước 5a, Colab GPU), người B làm nửa 3D (bước 5b, laptop).

5a. Phân vùng (người A), dùng transformers, không cần build CUDA:
    - Grounding DINO `IDEA-Research/grounding-dino-tiny` với `AutoProcessor` và
      `AutoModelForZeroShotObjectDetection`; câu lệnh dạng "desk. chair. cabinet. sofa."
    - SAM 2 `facebook/sam2.1-hiera-small` (các lớp `Sam2Processor`, `Sam2Model` trong
      transformers; kiểm tra lại tên lớp trong tài liệu của phiên bản đã cài) lấy mặt nạ từ hộp 2D.
    - Chỉ chạy trên 20-40 ảnh khoá, ảnh phải đúng kích thước mà `intrinsics` mô tả.
    - Nâng mỗi mặt nạ lên 3D bằng `depths[i]`, `intrinsics[i]`, `poses[i]`, rồi `to_room`.
5b. Gộp và khớp hộp (người B):
    - Gộp các đám điểm cùng nhãn chồng lấn nhau giữa các ảnh (IoU 3D theo voxel hoặc DBSCAN).
    - Lọc ngoại lai, khớp `OrientedBox` chỉ xoay quanh z: thử góc yaw theo bước 1 độ,
      chọn góc cho diện tích chân hộp nhỏ nhất; đáy hộp đặt ở z = 0.
"""

from __future__ import annotations

from office3d.core import FurnitureItem, Similarity
from office3d.objects.base import ObjectDetector3D
from office3d.reconstruct.base import Reconstruction

DEFAULT_CATEGORIES = [
    "desk",
    "chair",
    "office chair",
    "cabinet",
    "bookshelf",
    "sofa",
    "table",
    "monitor",
    "whiteboard",
    "plant",
    "printer",
    "trash can",
]


class MaskLiftingDetector(ObjectDetector3D):
    name = "mask_lifting"

    def __init__(
        self,
        categories: list[str] | None = None,
        detector_model: str = "IDEA-Research/grounding-dino-tiny",
        segmenter_model: str = "facebook/sam2.1-hiera-small",
        keyframes: int = 30,
    ) -> None:
        self.categories = categories or DEFAULT_CATEGORIES
        self.detector_model = detector_model
        self.segmenter_model = segmenter_model
        self.keyframes = keyframes

    def detect(self, reconstruction: Reconstruction, to_room: Similarity) -> list[FurnitureItem]:
        raise NotImplementedError("Người A (5a) và người B (5b): xem docstring của module")
