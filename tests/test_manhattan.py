import numpy as np
import pytest

from office3d.core import PointCloud, Pose, Similarity
from office3d.reconstruct import Reconstruction
from office3d.scale import ManhattanAligner
from office3d.synth import SyntheticRoomSpec, make_synthetic_room, random_similarity


@pytest.mark.parametrize("seed", range(5))
def test_alignment_on_rotated_furnished_room(seed):
    cloud, truth = make_synthetic_room(SyntheticRoomSpec(seed=seed))
    raw_transform = random_similarity(np.random.default_rng(seed))
    raw_transform = Similarity(
        rotation=raw_transform.rotation, translation=raw_transform.translation
    )
    raw = cloud.transformed(raw_transform)
    result = ManhattanAligner(up_hint=raw_transform.rotation[:, 2], seed=seed).align(raw)
    rotation = result.rotation @ raw_transform.rotation
    assert rotation[2, 2] > np.cos(np.deg2rad(1))
    assert np.max(np.abs(rotation[:2, :2]), axis=1).min() > np.cos(np.deg2rad(1))
    assert result.scale == 1
    transformed = cloud.transformed(result.compose(raw_transform)).points
    floor = np.abs(cloud.points[:, 2]) < 0.01
    assert abs(np.median(transformed[floor, 2])) < 0.01
    np.testing.assert_allclose(np.percentile(transformed[:, :2], 0.5, axis=0), 0, atol=0.02)
    assert truth.room.height == 2.7


def test_camera_up_hint_is_used_and_small_cloud_fails():
    cloud, _ = make_synthetic_room()
    # Camera OpenCV nhìn ngang: -y camera trùng +z phòng.
    rotation = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], dtype=float)
    recon = Reconstruction([], [], [], cloud)
    recon.poses = [Pose.from_rt(rotation, np.zeros(3))]
    transform = ManhattanAligner().align(cloud, reconstruction=recon)
    assert transform.rotation[2, 2] > 0.99
    with pytest.raises(ValueError, match="100"):
        ManhattanAligner().align(PointCloud(np.zeros((10, 3))))
    with pytest.raises(ValueError, match="hướng lên"):
        ManhattanAligner(up_hint=[0, 0, 0])


def test_boundary_origin_ignores_small_points_outside_walls():
    cloud, _ = make_synthetic_room()
    rng = np.random.default_rng(8)
    outside = rng.uniform([-0.1, -0.1, 0.3], [0, 0, 2.3], (5000, 3))
    noisy = PointCloud(np.vstack([cloud.points, outside]))
    transform = ManhattanAligner(up_hint=[0, 0, 1]).align(noisy)
    corners = np.array([[0, 0, 0], [5.2, 0, 0], [5.2, 3.8, 0], [0, 3.8, 0]])
    origin = transform.apply(corners).min(axis=0)
    np.testing.assert_allclose(origin, 0, atol=0.02)


def test_floor_origin_when_ransac_finds_only_ceiling_and_walls(monkeypatch):
    cloud, _ = make_synthetic_room(SyntheticRoomSpec(seed=6))
    aligner = ManhattanAligner(up_hint=[0, 0, 1])
    points = aligner._usable_points(cloud)
    fits = [
        fit
        for fit in aligner.ransac.extract(points)
        if abs(fit.plane.normal[2]) < 0.1 or np.median(points[fit.inliers, 2]) > 2.6
    ]
    monkeypatch.setattr(aligner.ransac, "extract", lambda _: fits)
    result = aligner.align(cloud)
    assert abs(result.translation[2]) < 0.01


def test_sloping_ceiling_cannot_tilt_floor_with_gravity_or_camera():
    cloud, _ = make_synthetic_room()
    ceiling = cloud.points[:, 2] > 2.68
    cloud.points[ceiling, 2] += (cloud.points[ceiling, 0] - 2.6) * 0.15
    rotation = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], dtype=float)
    recon = Reconstruction([], [], [], cloud)
    recon.poses = [Pose.from_rt(rotation, np.zeros(3))]
    for up in ([0, 0, 1], None):
        result = ManhattanAligner(up_hint=up).align(cloud, recon)
        assert result.rotation[2, 2] > np.cos(np.deg2rad(1))
        assert abs(result.translation[2]) < 0.01
