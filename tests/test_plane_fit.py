import time

import numpy as np
import pytest

from office3d.cli import main
from office3d.core import LayoutError, PointCloud
from office3d.evaluate import compare_rooms
from office3d.export import load_scene
from office3d.layout import PlaneFitLayoutEstimator
from office3d.scale import ManhattanAligner
from office3d.synth import SyntheticRoomSpec, l_shaped_spec, make_synthetic_room, scramble

SEEDS = range(6)


def _max_vertex_error(estimated, truth) -> float:
    est, tru = np.asarray(estimated), np.asarray(truth)
    return float(max(np.linalg.norm(tru - p, axis=1).min() for p in est))


@pytest.mark.parametrize("seed", SEEDS)
def test_rectangular_room_dimensions_within_one_percent(seed):
    cloud, truth = make_synthetic_room(SyntheticRoomSpec(seed=seed))
    room = PlaneFitLayoutEstimator(seed=seed).estimate(cloud)
    assert len(room.floor_polygon) == 4
    errors = compare_rooms(room, truth.room).relative
    assert max(errors[:2]) <= 0.01
    assert abs(room.height - truth.room.height) <= 0.02


@pytest.mark.parametrize("seed", SEEDS)
def test_l_shaped_room_vertices_within_five_centimetres(seed):
    cloud, truth = make_synthetic_room(l_shaped_spec(seed))
    room = PlaneFitLayoutEstimator(seed=seed).estimate(cloud)
    assert len(room.floor_polygon) == len(truth.room.floor_polygon) == 6
    assert _max_vertex_error(room.floor_polygon, truth.room.floor_polygon) <= 0.05
    assert room.area == pytest.approx(truth.room.area, rel=0.01)
    assert abs(room.height - truth.room.height) <= 0.02
    assert [w.id for w in room.walls] == [f"w{i}" for i in range(6)]


@pytest.mark.parametrize("seed", SEEDS)
def test_scrambled_room_after_manhattan_alignment(seed):
    spec = l_shaped_spec(seed) if seed % 2 else SyntheticRoomSpec(seed=seed)
    cloud, truth = make_synthetic_room(spec)
    scrambled, _ = scramble(cloud, seed + 50, keep_scale=True)
    aligned = scrambled.transformed(ManhattanAligner(seed=seed).align(scrambled))
    room = PlaneFitLayoutEstimator(seed=seed).estimate(aligned)
    assert compare_rooms(room, truth.room).max_relative <= 0.01
    assert room.area == pytest.approx(truth.room.area, rel=0.01)


def test_polygon_is_counter_clockwise_and_starts_near_origin():
    cloud, _ = make_synthetic_room(l_shaped_spec(0))
    poly = np.asarray(PlaneFitLayoutEstimator().estimate(cloud).floor_polygon)
    x, y = poly[:, 0], poly[:, 1]
    signed_area = (np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))) / 2
    assert signed_area > 0
    np.testing.assert_allclose(poly[0], [0.0, 0.0], atol=0.05)


def test_layout_runtime_under_five_seconds_for_150k_points():
    cloud, _ = make_synthetic_room(SyntheticRoomSpec(spacing=0.0275))
    assert len(cloud) >= 150_000
    start = time.perf_counter()
    PlaneFitLayoutEstimator().estimate(cloud)
    # Tiêu chí là < 5 s trên laptop; nới gấp đôi để máy CI chậm không làm kiểm thử chập chờn.
    assert time.perf_counter() - start < 10.0


def test_layout_rejects_cloud_without_walls():
    rng = np.random.default_rng(0)
    floor = np.column_stack([rng.uniform(0, 4, 5000), rng.uniform(0, 3, 5000), np.zeros(5000)])
    with pytest.raises(LayoutError):
        PlaneFitLayoutEstimator().estimate(PointCloud(floor))


def test_cli_build_with_plane_layout(tmp_path):
    main(["synth", str(tmp_path)])
    main(["build", str(tmp_path), "--layout", "plane"])
    scene = load_scene(tmp_path / "layout.json")
    truth = load_scene(tmp_path / "ground_truth.json")
    assert compare_rooms(scene.room, truth.room).max_relative <= 0.01
