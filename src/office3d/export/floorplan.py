"""Mặt bằng nhìn từ trên xuống: SVG và PNG dùng chung hình học, đơn vị mét."""

from __future__ import annotations

import math
from dataclasses import dataclass
from xml.etree import ElementTree as ET

import cv2
import numpy as np

from office3d.core import Scene
from office3d.export.exporters import SceneExporter, category_color, wall_direction

MARGIN_PX = 64
MAX_SIDE_PX = 4096
WALL_LABEL_OFFSET_M = 0.23
PNG_FONT = cv2.FONT_HERSHEY_SIMPLEX
PNG_TEXT_COLOR = (30, 30, 30)


@dataclass(frozen=True)
class _Polygon:
    points: np.ndarray
    fill: str
    stroke: str


@dataclass(frozen=True)
class _Line:
    first: np.ndarray
    last: np.ndarray
    color: str
    width: float


@dataclass(frozen=True)
class _Label:
    position: np.ndarray
    text: str


class _PlanDrawing:
    """Danh sách hình cần vẽ theo mét, và phép đổi mét sang pixel."""

    def __init__(self, scene: Scene, pixels_per_meter: float) -> None:
        if not np.isfinite(pixels_per_meter) or pixels_per_meter <= 0:
            raise ValueError("độ phân giải mặt bằng phải dương")
        self.scene = scene
        self.polygons: list[_Polygon] = []
        self.lines: list[_Line] = []
        self.labels: list[_Label] = []
        self._fit_canvas(pixels_per_meter)
        self._add_floor()
        self._add_walls()
        self._add_openings()
        self._add_objects()

    def _fit_canvas(self, pixels_per_meter: float) -> None:
        """Chọn tỉ lệ để cả phòng và đồ vật nằm gọn trong ảnh tối đa `MAX_SIDE_PX`."""
        floor = self._floor()
        if not np.isfinite(floor).all():
            raise ValueError("toạ độ sàn phải hữu hạn")
        points = np.vstack([floor, *(item.box.footprint() for item in self.scene.objects)])
        self.lo, self.hi = points.min(axis=0), points.max(axis=0)
        span = self.hi - self.lo
        if np.any(span <= 0):
            raise ValueError("mặt bằng phải có diện tích dương")
        self.scale = min(pixels_per_meter, (MAX_SIDE_PX - 2 * MARGIN_PX) / span.max())
        self.width, self.height = np.ceil(span * self.scale).astype(int) + 2 * MARGIN_PX

    def _floor(self) -> np.ndarray:
        return np.asarray(self.scene.room.floor_polygon, dtype=float)

    def _add_floor(self) -> None:
        self.polygons.append(_Polygon(self._floor(), "#f4f2ed", "#555555"))

    def _add_walls(self) -> None:
        for wall in self.scene.room.walls:
            start, end = np.asarray(wall.start), np.asarray(wall.end)
            width = max(1, wall.thickness * self.scale)
            self.lines.append(_Line(start, end, "#444444", width))
            if wall.length > 0:
                direction = wall_direction(wall)
                outward = np.array([direction[1], -direction[0]])
                position = (start + end) / 2 + outward * WALL_LABEL_OFFSET_M
                self.labels.append(_Label(position, f"{wall.length:.2f} m"))

    def _add_openings(self) -> None:
        walls = {wall.id: wall for wall in self.scene.room.walls}
        for opening in self.scene.room.openings:
            wall = walls[opening.wall]
            direction = wall_direction(wall)
            first = np.asarray(wall.start) + direction * opening.offset
            last = first + direction * opening.width
            # Nét trắng xoá đoạn tường, nét màu phía trên là cửa.
            self.lines.append(_Line(first, last, "#ffffff", wall.thickness * self.scale + 2))
            color = "#8c5b30" if opening.type == "door" else "#287bb5"
            self.lines.append(_Line(first, last, color, 2))

    def _add_objects(self) -> None:
        for item in self.scene.objects:
            color = "#" + "".join(f"{value:02x}" for value in category_color(item.category)[:3])
            self.polygons.append(_Polygon(item.box.footprint(), color, "#333333"))
            self.labels.append(_Label(item.box.center[:2], f"{item.id}: {item.category}"))

    def point(self, point: np.ndarray) -> tuple[float, float]:
        """Đổi (x, y) mét sang pixel; trục y của ảnh hướng xuống."""
        x, y = point
        return (
            MARGIN_PX + (x - self.lo[0]) * self.scale,
            MARGIN_PX + (self.hi[1] - y) * self.scale,
        )

    @property
    def caption(self) -> str:
        width, depth, _ = self.scene.room.dimensions()
        return f"{width:.2f} x {depth:.2f} m | {self.scene.room.area:.2f} m2"


class FloorplanExporter(SceneExporter):
    """Phần chung của mặt bằng SVG và PNG."""

    def __init__(self, pixels_per_meter: float = 120) -> None:
        self.pixels_per_meter = pixels_per_meter

    def _drawing(self, scene: Scene) -> _PlanDrawing:
        return _PlanDrawing(scene, self.pixels_per_meter)


class FloorplanSvgExporter(FloorplanExporter):
    filename = "floorplan.svg"

    def render(self, scene: Scene) -> bytes:
        plan = self._drawing(scene)
        root = ET.Element(
            "svg",
            xmlns="http://www.w3.org/2000/svg",
            width=str(plan.width),
            height=str(plan.height),
            viewBox=f"0 0 {plan.width} {plan.height}",
            attrib={"data-units": "meter", "data-pixels-per-meter": f"{plan.scale:.8f}"},
        )
        ET.SubElement(root, "title").text = "Mặt bằng văn phòng, nhìn từ trên xuống"
        ET.SubElement(root, "rect", width="100%", height="100%", fill="white")
        for polygon in plan.polygons:
            self._draw_polygon(root, plan, polygon)
        for line in plan.lines:
            self._draw_line(root, plan, line)
        for label in plan.labels:
            self._draw_label(root, plan, label)
        ET.SubElement(
            root,
            "text",
            x="12",
            y=str(plan.height - 14),
            attrib={"font-family": "sans-serif", "font-size": "14"},
        ).text = plan.caption
        return ET.tostring(root, encoding="utf-8", xml_declaration=True)

    @staticmethod
    def _draw_polygon(root: ET.Element, plan: _PlanDrawing, polygon: _Polygon) -> None:
        coordinates = " ".join(f"{x:.3f},{y:.3f}" for x, y in map(plan.point, polygon.points))
        ET.SubElement(root, "polygon", points=coordinates, fill=polygon.fill, stroke=polygon.stroke)

    @staticmethod
    def _draw_line(root: ET.Element, plan: _PlanDrawing, line: _Line) -> None:
        x1, y1 = plan.point(line.first)
        x2, y2 = plan.point(line.last)
        ET.SubElement(
            root,
            "line",
            x1=f"{x1:.3f}",
            y1=f"{y1:.3f}",
            x2=f"{x2:.3f}",
            y2=f"{y2:.3f}",
            stroke=line.color,
            attrib={"stroke-width": f"{line.width:.3f}"},
        )

    @staticmethod
    def _draw_label(root: ET.Element, plan: _PlanDrawing, label: _Label) -> None:
        x, y = plan.point(label.position)
        ET.SubElement(
            root,
            "text",
            x=f"{x:.3f}",
            y=f"{y:.3f}",
            fill="#222222",
            attrib={"text-anchor": "middle", "font-family": "sans-serif", "font-size": "12"},
        ).text = label.text


class FloorplanPngExporter(FloorplanExporter):
    filename = "floorplan.png"

    def render(self, scene: Scene) -> bytes:
        plan = self._drawing(scene)
        image = np.full((plan.height, plan.width, 3), 255, dtype=np.uint8)

        def pixel(point: np.ndarray) -> tuple[int, int]:
            return tuple(round(value) for value in plan.point(point))

        for polygon in plan.polygons:
            vertices = np.array([pixel(point) for point in polygon.points], dtype=np.int32)
            cv2.fillPoly(image, [vertices], _bgr(polygon.fill))
            cv2.polylines(image, [vertices], True, _bgr(polygon.stroke), 1, cv2.LINE_AA)
        for line in plan.lines:
            first, last, width = pixel(line.first), pixel(line.last), math.ceil(line.width)
            cv2.line(image, first, last, _bgr(line.color), width, cv2.LINE_AA)
        for label in plan.labels:
            x, y = pixel(label.position)
            (width, _), _ = cv2.getTextSize(label.text, PNG_FONT, 0.35, 1)
            _put_text(image, label.text, (x - width // 2, y), 0.35)
        _put_text(image, plan.caption, (12, plan.height - 14), 0.45)
        ok, encoded = cv2.imencode(".png", image)
        if not ok:
            raise OSError("không mã hoá được ảnh PNG")
        return encoded.tobytes()


def _bgr(hex_color: str) -> tuple[int, int, int]:
    return tuple(int(hex_color[index : index + 2], 16) for index in (5, 3, 1))


def _put_text(image: np.ndarray, text: str, origin: tuple[int, int], size: float) -> None:
    cv2.putText(image, text, origin, PNG_FONT, size, PNG_TEXT_COLOR, 1, cv2.LINE_AA)
