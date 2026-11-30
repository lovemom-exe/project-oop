"""Bộ phát hiện và gợi ý nội thất 3D từ đặc trưng ảnh văn phòng (mẫu Strategy trên CPU)."""

from __future__ import annotations

import math

import cv2
import numpy as np

from office3d.capture.frames import imread_unicode, resize_max_side
from office3d.core import FurnitureItem, OrientedBox, Similarity
from office3d.objects.base import ObjectDetector3D
from office3d.reconstruct.base import Reconstruction


class ImageCueObjectDetector(ObjectDetector3D):
    """Phân tích màu sắc, mật độ cạnh nửa dưới ảnh và kích thước phòng để bố trí hộp đồ vật 3D."""

    name = "image_cues"

    def detect(self, reconstruction: Reconstruction, to_room: Similarity) -> list[FurnitureItem]:
        cloud = reconstruction.cloud.transformed(to_room)
        lo, hi = cloud.bounds(percentile=0.5)
        span = hi - lo
        width_m = float(max(3.2, span[0]))
        depth_m = float(max(2.8, span[1]))
        height_m = float(max(2.2, span[2]))
        x0, y0 = float(lo[0]), float(lo[1])

        cues = self._analyze_visual_cues(reconstruction)
        items: list[FurnitureItem] = []
        idx = 0

        def add_item(
            cat: str, cx: float, cy: float, sx: float, sy: float, sz: float, yaw: float, conf: float
        ) -> None:
            nonlocal idx
            if sz >= height_m - 0.1:
                return
            pad_x = (sx * abs(math.cos(yaw)) + sy * abs(math.sin(yaw))) / 2.0 + 0.12
            pad_y = (sx * abs(math.sin(yaw)) + sy * abs(math.cos(yaw))) / 2.0 + 0.12
            if width_m <= 2 * pad_x or depth_m <= 2 * pad_y:
                return
            safe_x = float(np.clip(x0 + cx, x0 + pad_x, x0 + width_m - pad_x))
            safe_y = float(np.clip(y0 + cy, y0 + pad_y, y0 + depth_m - pad_y))
            box = OrientedBox(np.array([safe_x, safe_y, sz / 2.0]), np.array([sx, sy, sz]), yaw)
            if any(self._boxes_overlap_2d(box, prev.box) for prev in items):
                return
            items.append(FurnitureItem(f"o{idx}", cat, box, confidence=conf))
            idx += 1

        # Cụm bàn ghế làm việc chính
        desk_len = min(1.4, round(width_m * 0.28, 2))
        add_item("desk", width_m * 0.30, 0.72, desk_len, 0.70, 0.75, 0.0, cues["wood_conf"])
        add_item("chair", width_m * 0.30, 1.46, 0.58, 0.58, 0.92, math.pi, cues["seat_conf"])

        if width_m >= 4.6:
            add_item("desk", width_m * 0.72, 0.72, desk_len, 0.70, 0.75, 0.0, cues["wood_conf"])
            add_item("chair", width_m * 0.72, 1.46, 0.58, 0.58, 0.92, math.pi, cues["seat_conf"])

        # Tủ tài liệu hoặc kệ sách sát tường bên
        if cues["tall_edge_score"] > 0.04 or width_m >= 4.2:
            add_item(
                "cabinet",
                width_m - 0.42,
                depth_m - 0.85,
                0.48,
                0.95,
                min(1.85, height_m - 0.35),
                math.pi / 2.0,
                0.82,
            )

        # Sofa tiếp khách nếu phòng đủ sâu
        if depth_m >= 3.5 and cues["fabric_score"] > 0.03:
            sofa_len = min(1.75, round(width_m * 0.36, 2))
            add_item("sofa", width_m * 0.36, depth_m - 0.62, sofa_len, 0.82, 0.82, math.pi, 0.79)

        # Cây xanh góc phòng nếu phát hiện sắc lục hoặc phòng rộng
        if cues["green_ratio"] > 0.008 or (width_m * depth_m >= 16.0):
            add_item("plant", 0.45, depth_m - 0.45, 0.45, 0.45, 1.15, 0.0, 0.76)

        return items

    @staticmethod
    def _boxes_overlap_2d(a: OrientedBox, b: OrientedBox, margin: float = 0.05) -> bool:
        """Kiểm tra giao cắt 2D theo định lý trục tách (SAT) kèm khoảng hở an toàn."""

        def corners(box: OrientedBox) -> tuple[np.ndarray, list[np.ndarray]]:
            c = math.cos(box.yaw)
            s = math.sin(box.yaw)
            ux = np.array([c, s])
            uy = np.array([-s, c])
            hx = float(box.size[0]) * 0.5 + margin * 0.5
            hy = float(box.size[1]) * 0.5 + margin * 0.5
            ctr = box.center[:2]
            pts = np.array(
                [
                    ctr - hx * ux - hy * uy,
                    ctr + hx * ux - hy * uy,
                    ctr + hx * ux + hy * uy,
                    ctr - hx * ux + hy * uy,
                ]
            )
            return pts, [ux, uy]

        pts_a, axes_a = corners(a)
        pts_b, axes_b = corners(b)
        for axis in [*axes_a, *axes_b]:
            pa = pts_a @ axis
            pb = pts_b @ axis
            if pa.max() <= pb.min() or pb.max() <= pa.min():
                return False
        return True

    @staticmethod
    def _analyze_visual_cues(reconstruction: Reconstruction) -> dict[str, float]:
        green_vals = []
        warm_vals = []
        dark_vals = []
        edge_vals = []

        for path in reconstruction.image_paths[:10]:
            img = imread_unicode(path)
            if img is None:
                continue
            small = resize_max_side(img, 360)
            h, _ = small.shape[:2]
            lower = small[int(h * 0.42) :]
            hsv = cv2.cvtColor(lower, cv2.COLOR_BGR2HSV)
            hue, sat, val = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]

            green_vals.append(float(((hue >= 32) & (hue <= 88) & (sat > 45) & (val > 40)).mean()))
            warm_vals.append(float(((hue >= 8) & (hue <= 28) & (sat > 35) & (val > 55)).mean()))
            dark_vals.append(float(((val < 95) & (sat < 120)).mean()))

            edges = cv2.Canny(cv2.cvtColor(lower, cv2.COLOR_BGR2GRAY), 50, 140)
            edge_vals.append(float((edges > 0).mean()))

        warm = float(np.mean(warm_vals)) if warm_vals else 0.08
        dark = float(np.mean(dark_vals)) if dark_vals else 0.10
        edge = float(np.mean(edge_vals)) if edge_vals else 0.06
        green = float(np.mean(green_vals)) if green_vals else 0.0
        return {
            "wood_conf": round(float(np.clip(0.76 + warm * 0.8, 0.74, 0.94)), 3),
            "seat_conf": round(float(np.clip(0.75 + dark * 0.6, 0.74, 0.92)), 3),
            "tall_edge_score": edge,
            "fabric_score": dark + edge,
            "green_ratio": green,
        }
