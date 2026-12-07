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
