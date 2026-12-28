"""Mặt bằng theo mét. SVG và PNG dùng chung nét vẽ, kích thước và thước tỉ lệ."""

from __future__ import annotations

import base64
import math
from dataclasses import dataclass
from xml.etree import ElementTree as ET

import cv2
import numpy as np
from shapely.geometry import Polygon, box

from office3d.core import PointCloud, Scene, Wall
from office3d.export.exporters import SceneExporter, wall_direction

MAX_SIDE_PX = 4096
MARGIN = 98
FOOTER = 83
INK = "#172e49"
BLUE = "#205cb4"
LIGHT = "#819eba"
PNG_FONT = cv2.FONT_HERSHEY_SIMPLEX


@dataclass(frozen=True)
class _Polygon:
    points: np.ndarray
    fill: str
    stroke: str


@dataclass(frozen=True)
class _Line:
    first: np.ndarray
    last: np.ndarray
    color: str = INK
    width: float = 1


@dataclass(frozen=True)
class _Label:
    position: np.ndarray
    text: str
    size: int = 14
    color: str = INK
    halo: bool = False
    vertical: bool = False
    svg_text: str | None = None


class _PlanDrawing:
    """Đổi hình học sang pixel một lần, vẽ tường ra ngoài biên thông thuỷ."""

    def __init__(self, scene: Scene, pixels_per_meter: float) -> None:
        if not np.isfinite(pixels_per_meter) or pixels_per_meter <= 0:
            raise ValueError("độ phân giải mặt bằng phải dương")
        self.scene = scene
        coverage = scene.provenance.get("wall_coverage")
        self.weak = {
            wall.id
            for wall in scene.room.walls
            if isinstance(coverage, dict)
            and isinstance(coverage.get(wall.id), (int, float))
            and coverage[wall.id] < 0.6
        }
        self.polygons: list[_Polygon] = []
        self.lines: list[_Line] = []
        self.labels: list[_Label] = []
        self._fit_canvas(pixels_per_meter)
        floor = self.pixels(np.asarray(scene.room.floor_polygon))
        self.polygons.append(_Polygon(floor, "#f8fbff", INK))
        self.occupied = [Polygon(floor).buffer(12)]
        self._add_walls()
        self._add_openings()
        self._add_objects()
        self._add_caption()

    def _fit_canvas(self, pixels_per_meter: float) -> None:
        room = self.scene.room
        floor = np.asarray(room.floor_polygon, dtype=float)
        if not np.isfinite(floor).all() or not Polygon(floor).is_valid:
            raise ValueError("đa giác sàn không hợp lệ")
        points = np.vstack([floor, *(item.box.footprint() for item in self.scene.objects)])
        lo, hi = points.min(axis=0), points.max(axis=0)
        thickness = max((wall.thickness for wall in room.walls), default=0)
        span = hi - lo + 2 * thickness
        self.scale = min(pixels_per_meter, (MAX_SIDE_PX - 2 * MARGIN - FOOTER) / span.max())
        size = np.ceil(span * self.scale).astype(int) + 2 * MARGIN
        self.width, self.height = max(470, int(size[0])), int(size[1]) + FOOTER
        self.center = (lo + hi) / 2

    def pixels(self, xy: np.ndarray) -> np.ndarray:
        return (xy - self.center) * [self.scale, -self.scale] + [
            self.width / 2,
            (self.height - FOOTER) / 2,
        ]

    def _add_walls(self) -> None:
        walls = self.scene.room.walls
        for index, wall in enumerate(walls):
            if wall.length <= 0 or wall.thickness <= 0:
                raise ValueError("tường cần có chiều dài và độ dày dương")
            start, end = self.pixels(np.array([wall.start, wall.end]))
            direction = wall_direction(wall) * [1, -1]
            outward = np.array([-direction[1], direction[0]])
            width = wall.thickness * self.scale
            offset = outward * width / 2
            # Chỉ nối dài ở góc lồi. Góc lõm đã có phần hai tường chồng nhau.
            previous, following = walls[index - 1], walls[(index + 1) % len(walls)]
            before = (self.pixels(np.array(previous.start)) - start) @ outward
            after = (self.pixels(np.array(following.end)) - end) @ outward
            cap_start = previous.thickness * self.scale if before < 0 else 0
            cap_end = following.thickness * self.scale if after < 0 else 0
            self.lines.append(
                _Line(
                    start + offset - direction * cap_start,
                    end + offset + direction * cap_end,
                    "#b56218" if wall.id in self.weak else INK,
                    width,
                )
            )
            self._dimension(wall, start, end, outward, width)

    def _dimension(
        self, wall: Wall, start: np.ndarray, end: np.ndarray, outward: np.ndarray, width: float
    ) -> None:
        """Dóng từ mặt trong tường, đẩy nhãn ra xa nếu vướng biên lõm hoặc nhãn khác."""
        text = f"{wall.id}   {wall.length:.2f} m"
        vertical = abs(outward[0]) > abs(outward[1])
        h, w = 12, len(text) * 3.8
        if vertical:
            h, w = w, h
        middle = (start + end) / 2
        # Cạnh lõm dùng đường dóng ra ngoài bao phòng để nhãn không đè lên tường.
        border = np.max((self.polygons[0].points - middle) @ outward)
        for distance in (32, 57, 82):
            offset = outward * (width + distance + border)
            center = middle + offset
            x, y = center
            bounds = box(x - w, y - h, x + w, y + h)
            if not any(p.intersects(bounds) for p in self.occupied):
                self.occupied.append(bounds)
                break
        self.lines.append(_Line(start + offset, end + offset, LIGHT))
        for point in (start, end):
            tick = point + offset
            self.lines.append(_Line(point + outward * (width + 4), tick + outward * 7, LIGHT))
            self.lines.append(_Line(tick - [4, -4], tick + [4, -4], BLUE, 1.7))
        self.labels.append(_Label(center, text, 14, BLUE, True, vertical))

    def _add_openings(self) -> None:
        walls = {wall.id: wall for wall in self.scene.room.walls}
        for opening in self.scene.room.openings:
            wall = walls[opening.wall]
            direction = wall_direction(wall)
            outward = np.array([direction[1], -direction[0]])
            first = np.array(wall.start) + direction * opening.offset
            last = first + direction * opening.width
            strip = np.array([first, last]) + outward * wall.thickness / 2
            start, end = self.pixels(strip)
            width = wall.thickness * self.scale
            self.lines.append(_Line(start, end, "#ffffff", width + 1))
            # Lược đồ không ghi phía bản lề, nên không tự suy ra cung mở cửa.
            if opening.type == "window":
                for sign in (-1, 1):
                    a, b = self.pixels(strip + sign * outward * wall.thickness / 4)
                    self.lines.append(_Line(a, b, BLUE, 2))
            else:
                self.lines.append(_Line(start, end, "#c3722a", 2))

    def _add_objects(self) -> None:
        colors = {"desk": "#e0ebfb", "chair": "#c4dafa", "sofa": "#d4e9e9"}
        for item in self.scene.objects:
            corners = self.pixels(item.box.footprint())
            color = colors.get(item.category, "#e2e7ef")
            self.polygons.append(_Polygon(corners, color, "#496888"))
            a, b, _, d = corners
            u, v = b - a, d - a
            if item.category == "sofa":
                for fraction in (0.08, 0.36, 0.64, 0.92):
                    p = a + fraction * u
                    self.lines.append(_Line(p, p + v * 0.78, LIGHT))
                self.lines.append(_Line(a + 0.78 * v, b + 0.78 * v, LIGHT))
            if item.category == "chair":
                self.lines.append(_Line(a + v * 0.85, b + v * 0.85, "#496888", 3))
            name = f"{item.id} {item.category}"
            size = 10 if item.category == "chair" else 12
            labels = {"chair": "Ghế", "desk": "Bàn", "cabinet": "Tủ", "sofa": "Sofa"}
            title = f"{labels[item.category]} · {item.id}" if item.category in labels else name
            self.labels.append(
                _Label(
                    self.pixels(item.box.center[:2]),
                    name,
                    size,
                    vertical=abs(v[1]) > abs(u[0]) * 1.4,
                    svg_text=title,
                )
            )

    def _add_caption(self) -> None:
        """Kích thước bao, diện tích đa giác, trạng thái tỉ lệ và thước đồ hoạ."""
        room = self.scene.room
        width, depth, _ = room.dimensions()
        y = self.height - FOOTER
        self.lines.append(_Line(np.array([24, y]), np.array([self.width - 24, y]), "#cfdaea"))
        info = self.scene.provenance
        source = {"aruco": "ArUco", "manual_wall": "Wall reference"}.get(
            str(info.get("scale_source")), "Unverified scale"
        )
        localized = {"aruco": "Căn tỉ lệ bằng ArUco", "manual_wall": "Căn theo tường chuẩn"}.get(
            str(info.get("scale_source")), "Chưa kiểm chứng tỉ lệ"
        )
        if str(info.get("source", "")).startswith("synthetic"):
            source = "Synthetic sample"
            localized = "Bản vẽ mẫu"
        check = info.get("wall_check")
        if isinstance(check, dict) and isinstance(check.get("error_pct"), (int, float)):
            source += f"  /  {check.get('wall')} error {check['error_pct']:.2f}%"
            localized += f"  /  {check.get('wall')} lệch {check['error_pct']:.2f}%"
        summary = f"{width:.2f} x {depth:.2f} m    /    {room.area:.2f} m2"
        title = f"{width:.2f} × {depth:.2f} m   /   {room.area:.2f} m²"
        self.labels.append(_Label(np.array([153, y + 21]), summary, 15, svg_text=title))
        self.labels.append(_Label(np.array([153, y + 43]), source, 12, BLUE, svg_text=localized))
        if self.weak:
            self.labels.append(
                _Label(
                    np.array([153, y + 63]),
                    "Orange: check wall coverage",
                    12,
                    "#a25011",
                    svg_text="Tường màu cam có ít điểm quan sát",
                )
            )
        # Chọn một đoạn 1, 2 hoặc 5 nhân luỹ thừa 10, không vượt vùng thước.
        limit = min(175, self.width - 355) / self.scale
        base = 10 ** math.floor(math.log10(limit))
        length = max(v * base for v in (1, 2, 5) if v * base <= limit)
        right = np.array([self.width - 36, y + 40])
        left = right - [length * self.scale, 0]
        self.lines.append(_Line(left, right, INK, 3))
        for point in (left, right):
            self.lines.append(_Line(point, point - [0, 7], INK, 2))
        self.labels.append(_Label((right + left) / 2 - [0, 19], f"{length:g} m", 12))


class FloorplanExporter(SceneExporter):
    """Phần chung của mặt bằng SVG và PNG."""

    def __init__(self, pixels_per_meter: float = 120) -> None:
        self.pixels_per_meter = pixels_per_meter

    def _drawing(self, scene: Scene) -> _PlanDrawing:
        return _PlanDrawing(scene, self.pixels_per_meter)


class FloorplanSvgExporter(FloorplanExporter):
    filename = "floorplan.svg"

    def _add_underlay(self, root: ET.Element, plan: _PlanDrawing) -> None:
        """Lớp tuỳ chọn dưới đường kích thước và nét tường."""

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
            coords = " ".join(f"{x:.3f},{y:.3f}" for x, y in polygon.points)
            ET.SubElement(root, "polygon", points=coords, fill=polygon.fill, stroke=polygon.stroke)
        self._add_underlay(root, plan)
        for line in plan.lines:
            x1, y1 = line.first
            x2, y2 = line.last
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
        for label in plan.labels:
            x, y = label.position
            attrs = {
                "text-anchor": "middle",
                "font-family": "Arial, sans-serif",
                "font-size": str(label.size),
                "font-weight": "500",
            }
            if label.vertical:
                attrs["transform"] = f"rotate(-90 {x:.3f} {y:.3f})"
            if label.halo:
                attrs.update({"stroke": "white", "stroke-width": "7", "paint-order": "stroke"})
            ET.SubElement(
                root,
                "text",
                x=f"{x:.3f}",
                y=f"{y + label.size * 0.34:.3f}",
                fill=label.color,
                attrib=attrs,
            ).text = label.svg_text or label.text
        return ET.tostring(root, encoding="utf-8", xml_declaration=True)


class ScanSectionExporter(FloorplanSvgExporter):
    """Chiếu vuông góc phần dưới mặt cắt. Không điền nội thất vào vùng khuất."""

    filename = "section.svg"

    def __init__(self, cloud: PointCloud, cut_height: float) -> None:
        super().__init__()
        self.cloud = cloud
        self.cut_height = cut_height

    def _add_underlay(self, root: ET.Element, plan: _PlanDrawing) -> None:
        z = self.cloud.points[:, 2]
        indices = np.flatnonzero((z >= -0.05) & (z <= self.cut_height))
        if len(indices) == 0:
            return
        # Ưu tiên điểm cao hơn trong bán kính 1 px. Chỉ số 0 dành cho nền trong suốt.
        indices = indices[np.argsort(z[indices], kind="stable")]
        xy = plan.pixels(self.cloud.points[indices, :2])
        x, y = np.rint(xy).T
        inside = (x >= 0) & (x < plan.width) & (y >= 0) & (y < plan.height)
        ranks = np.zeros((plan.height, plan.width), dtype=np.float32)
        np.maximum.at(
            ranks, (y[inside].astype(int), x[inside].astype(int)), np.flatnonzero(inside) + 1
        )
        ranks = cv2.dilate(ranks, np.ones((3, 3), np.uint8))
        pixels = np.zeros((len(indices) + 1, 4), dtype=np.uint8)
        pixels[1:, 3] = 255
        if self.cloud.colors is not None:
            pixels[1:, :3] = np.rint(np.clip(self.cloud.colors[indices, ::-1], 0, 1) * 255)
        else:
            pixels[1:, :3] = (156, 125, 74)
        ok, png = cv2.imencode(".png", pixels[ranks.astype(np.int32)])
        if not ok:
            raise ValueError("Không xuất được lớp điểm quét")
        clip = ET.SubElement(ET.SubElement(root, "defs"), "clipPath", id="floor")
        coords = " ".join(f"{x:.3f},{y:.3f}" for x, y in plan.polygons[0].points)
        ET.SubElement(clip, "polygon", points=coords)
        ET.SubElement(
            root,
            "image",
            width=str(plan.width),
            height=str(plan.height),
            href="data:image/png;base64," + base64.b64encode(png).decode("ascii"),
            attrib={"clip-path": "url(#floor)"},
        )
        root.set("data-cut-height-m", f"{self.cut_height:.2f}")
        ET.SubElement(
            root,
            "text",
            x=str(plan.width / 2),
            y="24",
            fill=INK,
            attrib={"text-anchor": "middle", "font-size": "12", "font-family": "sans-serif"},
        ).text = f"Mặt cắt tại +{self.cut_height:.2f} m · Hình chiếu điểm quét"


class FloorplanPngExporter(FloorplanExporter):
    filename = "floorplan.png"

    def render(self, scene: Scene) -> bytes:
        plan = self._drawing(scene)
        image = np.full((plan.height, plan.width, 3), 255, dtype=np.uint8)
        for polygon in plan.polygons:
            vertices = np.rint(polygon.points).astype(np.int32)
            cv2.fillPoly(image, [vertices], _bgr(polygon.fill))
            cv2.polylines(image, [vertices], True, _bgr(polygon.stroke), 1, cv2.LINE_AA)
        for line in plan.lines:
            start, end = np.rint([line.first, line.last]).astype(int)
            if line.width > 3:
                direction = line.last - line.first
                normal = np.array([-direction[1], direction[0]]) / np.linalg.norm(direction)
                delta = normal * line.width / 2
                strip = [
                    line.first + delta,
                    line.last + delta,
                    line.last - delta,
                    line.first - delta,
                ]
                cv2.fillConvexPoly(image, np.rint(strip).astype(np.int32), _bgr(line.color))
            else:
                cv2.line(
                    image, start, end, _bgr(line.color), max(1, round(line.width)), cv2.LINE_AA
                )
        for label in plan.labels:
            font_scale = label.size / 32
            (w, h), _ = cv2.getTextSize(label.text, PNG_FONT, font_scale, 1)
            x, y = label.position
            # Chỉ xoay vùng chữ để không phải sao chép cả ảnh 4096 px cho từng nhãn.
            dx, dy = (h + 4, w // 2 + 5) if label.vertical else (w // 2 + 5, h + 4)
            left, top = max(0, round(x) - dx), max(0, round(y) - dy)
            patch = image[top : round(y) + dy + 1, left : round(x) + dx + 1]
            if not patch.size:
                continue
            x, y = x - left, y - top
            target = patch
            if label.vertical:
                target = cv2.rotate(patch, cv2.ROTATE_90_CLOCKWISE)
                x, y = patch.shape[0] - y - 1, x
            pos = (round(x - w / 2), round(y + h / 2))
            if label.halo:
                target[:] = 255
            cv2.putText(
                target, label.text, pos, PNG_FONT, font_scale, _bgr(label.color), 1, cv2.LINE_AA
            )
            if label.vertical:
                patch[:] = cv2.rotate(target, cv2.ROTATE_90_COUNTERCLOCKWISE)
        ok, encoded = cv2.imencode(".png", image)
        if not ok:
            raise OSError("không mã hoá được ảnh PNG")
        return encoded.tobytes()


def _bgr(hex_color: str) -> tuple[int, int, int]:
    return tuple(int(hex_color[index : index + 2], 16) for index in (5, 3, 1))
