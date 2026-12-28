import numpy as np
import pytest
from scipy.spatial.distance import cdist
from shapely.geometry import Polygon

from office3d.core import PointCloud
from office3d.layout import PlaneFitLayoutEstimator
from office3d.synth import SyntheticRoomSpec, make_l_shaped_room, make_synthetic_room


@pytest.mark.parametrize("seed", range(5))
def test_rectangle_dimensions_and_height(seed):
    cloud, truth = make_synthetic_room(SyntheticRoomSpec(seed=seed))
    room = PlaneFitLayoutEstimator().estimate(cloud)
    actual, expected = np.array(room.dimensions()), np.array(truth.room.dimensions())
    assert np.max(np.abs(actual[:2] / expected[:2] - 1)) < 0.01
    assert abs(actual[2] - expected[2]) < 0.02
    assert len(room.floor_polygon) == 4


@pytest.mark.parametrize("seed", range(5))
def test_l_room_vertices_and_height(seed):
    cloud, truth = make_l_shaped_room(seed=seed)
    room = PlaneFitLayoutEstimator().estimate(cloud)
    assert len(room.floor_polygon) == 6
    distances = cdist(room.floor_polygon, truth.room.floor_polygon)
    assert distances.min(axis=0).max() < 0.05
    assert distances.min(axis=1).max() < 0.05
    assert abs(room.height - truth.room.height) < 0.02
    actual, expected = Polygon(room.floor_polygon), Polygon(truth.room.floor_polygon)
    assert actual.intersection(expected).area / actual.union(expected).area > 0.99
    assert actual.exterior.is_ccw


def test_invalid_cloud_and_resolution_are_rejected():
    with pytest.raises(ValueError):
        PlaneFitLayoutEstimator(cell_size_m=0)
    with pytest.raises(ValueError):
        PlaneFitLayoutEstimator().estimate(PointCloud(np.zeros((100, 3))))


def test_small_scan_protrusions_do_not_become_extra_walls():
    cloud, truth = make_synthetic_room()
    rng = np.random.default_rng(11)
    protrusion = np.column_stack(
        [rng.uniform(-0.05, -0.02, 1500), rng.uniform(1.8, 2.0, 1500), rng.uniform(0.2, 2.5, 1500)]
    )
    noisy = PointCloud(np.vstack([cloud.points, protrusion]))
    room = PlaneFitLayoutEstimator().estimate(noisy)
    assert len(room.floor_polygon) == 4
    assert np.max(np.abs(np.array(room.dimensions()) / truth.room.dimensions() - 1)) < 0.01


def test_raised_strip_does_not_set_room_height():
    cloud, truth = make_synthetic_room()
    strip = (cloud.points[:, 2] > 2.68) & (cloud.points[:, 0] < 0.9)
    cloud.points[strip, 2] += 0.10
    room = PlaneFitLayoutEstimator().estimate(cloud)
    assert abs(room.height - truth.room.height) < 0.02
    assert abs(room.area / truth.room.area - 1) < 0.01


def test_wall_coverage_flags_unobserved_edge_despite_intact_floor():
    from office3d.layout.plane_fit import WallCoverage

    cloud, truth = make_synthetic_room()
    coverage = WallCoverage().measure(cloud, truth.room)
    assert min(coverage.values()) > 0.95
    points = cloud.points
    occluded = (points[:, 1] < 0.08) & (points[:, 2] > 0.1) & (points[:, 2] < 2.6)
    partial = WallCoverage().measure(cloud.select(~occluded), truth.room)
    assert partial["w0"] < 0.1
    assert partial["w2"] > 0.95
