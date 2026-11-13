import json

import numpy as np
import pytest

from office3d.core import FurnitureItem, LayoutError, Opening, OrientedBox, Room, Scene
from office3d.export import JsonExporter, load_scene


def _scene() -> Scene:
    room = Room.rectangle(5.2, 3.8, 2.7)
    room.openings.append(Opening("d0", "door", "w0", 1.1, 0.9, 2.05))
    box = OrientedBox(np.array([1.4, 0.6, 0.375]), np.array([1.4, 0.7, 0.75]), np.pi / 2)
    return Scene(room, [FurnitureItem("o0", "desk", box, "desk_01.glb", 0.82)], {"k": "v"})


def test_rectangle_room_geometry():
    room = Room.rectangle(5.2, 3.8, 2.7)
    assert room.area == pytest.approx(5.2 * 3.8)
    assert room.dimensions() == pytest.approx((5.2, 3.8, 2.7))
    assert [w.id for w in room.walls] == ["w0", "w1", "w2", "w3"]
    assert sum(w.length for w in room.walls) == pytest.approx(2 * (5.2 + 3.8))


def test_json_roundtrip(tmp_path):
    scene = _scene()
    path = JsonExporter().export(scene, tmp_path / "layout.json")
    data = json.loads(path.read_text())
    assert data["version"] == "0.1" and data["units"] == "meter" and data["up_axis"] == "z"
    assert data["objects"][0]["yaw_deg"] == pytest.approx(90)
    loaded = load_scene(path)
    assert loaded.to_dict() == scene.to_dict()


@pytest.mark.parametrize(
    "mutate, message",
    [
        (lambda d: d.update(version="9.9"), "phiên bản"),
        (lambda d: d["room"]["openings"][0].update(wall="w9"), "không tồn tại"),
        (lambda d: d["room"]["openings"][0].update(offset=5.0), "vượt ra ngoài"),
        (lambda d: d["objects"].append(dict(d["objects"][0])), "trùng"),
        (lambda d: d["room"].update(height=0), "chiều cao"),
    ],
)
def test_invalid_layouts_are_rejected(mutate, message):
    data = _scene().to_dict()
    mutate(data)
    with pytest.raises(LayoutError, match=message):
        Scene.from_dict(data)
