import json
from xml.etree import ElementTree as ET

import cv2
import numpy as np
import pytest
import trimesh

from office3d.cli import main
from office3d.core import Opening
from office3d.export import FloorplanPngExporter, FloorplanSvgExporter
from office3d.synth import make_l_shaped_room, make_synthetic_room


def test_svg_png_share_dimensions_and_preserve_scene(tmp_path):
    _, scene = make_l_shaped_room()
    scene.room.openings.append(Opening("d0", "door", "w0", 1.1, 0.9, 2.05))
    scene.objects[0].category = 'desk <& "name"'
    before = json.dumps(scene.to_dict())
    svg = FloorplanSvgExporter().export(scene, tmp_path / "plan.svg")
    png = FloorplanPngExporter().export(scene, tmp_path / "plan.png")
    root = ET.parse(svg).getroot()
    image = cv2.imread(str(png))
    assert image.shape[:2] == (int(root.attrib["height"]), int(root.attrib["width"]))
    assert root.attrib["data-units"] == "meter"
    assert root.attrib["data-pixels-per-meter"] == "120.00000000"
    ns = {"svg": "http://www.w3.org/2000/svg"}
    assert len(root.findall("svg:polygon", ns)) == len(scene.objects) + 1
    labels = [node.text for node in root.findall("svg:text", ns)]
    assert any('desk <& "name"' in label for label in labels)
    assert json.dumps(scene.to_dict()) == before
    assert np.count_nonzero(np.any(image != 255, axis=2)) > 1000


def test_cli_ply_and_existing_layout_export_2d_and_3d(tmp_path, capsys):
    cloud, _ = make_synthetic_room()
    raw = tmp_path / "source.ply"
    cloud.save(raw)
    scene_dir = tmp_path / "scene"
    main(["floorplan", str(scene_dir), "--input", str(raw), "--up", "0", "0", "1", "--glb"])
    assert (scene_dir / "floorplan.svg").exists()
    assert cv2.imread(str(scene_dir / "floorplan.png")) is not None
    assert json.loads((scene_dir / "layout.json").read_text())["version"] == "0.1"
    assert len(trimesh.load(scene_dir / "scene.glb").geometry) >= 5
    main(["check", str(scene_dir / "layout.json")])
    another = tmp_path / "another"
    main(["floorplan", str(another), "--layout-json", str(scene_dir / "layout.json")])
    assert (another / "floorplan.svg").exists()
    assert "Chưa phát hiện đồ vật" in capsys.readouterr().out


def test_resolution_is_validated_and_image_size_is_bounded(tmp_path):
    _, scene = make_synthetic_room()
    with pytest.raises(ValueError):
        FloorplanSvgExporter(pixels_per_meter=-1).export(scene, tmp_path / "bad.svg")
    path = FloorplanPngExporter(pixels_per_meter=10000).export(scene, tmp_path / "big.png")
    assert max(cv2.imread(str(path)).shape[:2]) <= 4096


def test_inner_dimensions_and_ruler_use_same_scale_as_walls(tmp_path):
    _, scene = make_synthetic_room()
    path = FloorplanSvgExporter().export(scene, tmp_path / "plan.svg")
    svg = ET.parse(path).getroot()
    scale = float(svg.attrib["data-pixels-per-meter"])
    floor = svg.find("{*}polygon")
    vertices = np.array([[float(x) for x in p.split(",")] for p in floor.get("points").split()])
    assert np.linalg.norm(vertices[1] - vertices[0]) / scale == pytest.approx(5.2)
    lines = svg.findall("{*}line")
    first = lines[0]
    inside = float(first.get("y1")) - float(first.get("stroke-width")) / 2
    assert inside == pytest.approx(vertices[0, 1], abs=0.001)
    ruler = lines[-3]
    assert (float(ruler.get("x2")) - float(ruler.get("x1"))) / scale == pytest.approx(1.0)
    labels = [" ".join(node.text.split()) for node in svg.findall("{*}text")]
    assert "w0 5.20 m" in labels
    assert "w1 3.80 m" in labels
    assert "1 m" in labels


def test_low_coverage_is_visible_in_both_output_files(tmp_path):
    _, scene = make_synthetic_room()
    scene.provenance["wall_coverage"] = {"w0": 0.25, "w1": 0.95}
    path = FloorplanSvgExporter().export(scene, tmp_path / "plan.svg")
    svg = ET.parse(path).getroot()
    assert svg.find("{*}line").get("stroke") == "#b56218"
    assert any("ít điểm" in node.text for node in svg.findall("{*}text"))
    png = FloorplanPngExporter().export(scene, tmp_path / "plan.png")
    assert np.count_nonzero((cv2.imread(str(png)) == [24, 98, 181]).all(axis=2)) > 500


def test_scan_section_projects_highest_visible_point_in_metric_coordinates():
    import base64

    from office3d.core import PointCloud
    from office3d.export.floorplan import ScanSectionExporter

    _, scene = make_synthetic_room()
    scene.objects.clear()
    cloud = PointCloud(
        np.array([[1.2, 0.6, 0.0], [1.2, 0.6, 0.75], [1.2, 0.6, 2.7], [4.0, 3.0, 1.8]]),
        np.eye(4, 3),
    )
    section = ScanSectionExporter(cloud, 1.45)
    root = ET.fromstring(section.render(scene))
    texture = root.find("{*}image")
    assert texture.attrib["clip-path"] == "url(#floor)"
    buffer = base64.b64decode(texture.attrib["href"].split(",")[1])
    image = cv2.imdecode(np.frombuffer(buffer, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
    y, x = np.nonzero(image[:, :, 3])
    # Dùng góc dưới trái của đa giác đã xuất để kiểm tra sai số phép chiếu.
    corner = root.find("{*}polygon").attrib["points"].split()[0]
    left, bottom = map(float, corner.split(","))
    assert (x.mean() - left) / 120 == pytest.approx(1.2, abs=0.005)
    assert (bottom - y.mean()) / 120 == pytest.approx(0.6, abs=0.005)
    assert np.all(image[y, x] == [0, 255, 0, 255])
    assert len(x) == 9
