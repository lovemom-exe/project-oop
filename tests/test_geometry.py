import math

import numpy as np
import pytest

from office3d.core import Intrinsics, OrientedBox, Plane, Pose, Similarity, rotation_z
from office3d.synth import random_similarity


def test_umeyama_recovers_random_similarity():
    rng = np.random.default_rng(1)
    truth = random_similarity(rng)
    src = rng.uniform(-2, 2, (50, 3))
    est = Similarity.estimate(src, truth.apply(src))
    assert est.scale == pytest.approx(truth.scale, rel=1e-9)
    np.testing.assert_allclose(est.rotation, truth.rotation, atol=1e-9)
    np.testing.assert_allclose(est.translation, truth.translation, atol=1e-9)
    assert np.linalg.det(est.rotation) == pytest.approx(1.0)


def test_umeyama_rejects_degenerate_input():
    with pytest.raises(ValueError):
        Similarity.estimate(np.zeros((5, 3)), np.ones((5, 3)))


def test_similarity_compose_and_inverse():
    rng = np.random.default_rng(2)
    a, b = random_similarity(rng), random_similarity(rng)
    p = rng.normal(size=(10, 3))
    np.testing.assert_allclose(a.compose(b).apply(p), a.apply(b.apply(p)), atol=1e-9)
    np.testing.assert_allclose(a.inverse().apply(a.apply(p)), p, atol=1e-9)


def test_similarity_moves_camera_pose_consistently():
    rng = np.random.default_rng(3)
    sim = random_similarity(rng)
    pose = Pose.from_rt(rotation_z(0.3), np.array([1.0, 2.0, 3.0]))
    p_cam = rng.normal(size=(5, 3))
    moved = sim.apply_to_pose(pose)
    # Điểm 3D nhìn từ camera mới phải trùng với điểm cũ sau khi biến đổi (tỉ lệ nằm ở chiều sâu).
    np.testing.assert_allclose(
        moved.transform_points(p_cam * sim.scale),
        sim.apply(pose.transform_points(p_cam)),
        atol=1e-9,
    )


def test_intrinsics_project_backproject_roundtrip():
    k = Intrinsics(500, 510, 320, 240, 640, 480)
    p = np.array([[0.1, -0.2, 2.0], [0.5, 0.3, 4.0]])
    uv = k.project(p)
    np.testing.assert_allclose(k.backproject(uv, p[:, 2]), p, atol=1e-12)


def test_plane_fit_on_noisy_floor():
    rng = np.random.default_rng(4)
    pts = np.column_stack(
        [rng.uniform(0, 5, 500), rng.uniform(0, 4, 500), rng.normal(0, 0.003, 500)]
    )
    plane = Plane.from_points(pts).flipped_towards(np.array([0, 0, 1.0]))
    np.testing.assert_allclose(plane.normal, [0, 0, 1], atol=0.01)
    assert abs(plane.offset) < 0.01


def test_oriented_box_corners_and_contains():
    box = OrientedBox(np.array([1.0, 1.0, 0.5]), np.array([2.0, 1.0, 1.0]), math.radians(90))
    corners = box.corners()
    assert corners.shape == (8, 3)
    np.testing.assert_allclose(corners[:, 2].min(), 0.0)
    # Xoay 90 độ: cạnh dài 2 m nằm theo trục y.
    np.testing.assert_allclose(np.ptp(corners[:, 1]), 2.0)
    assert box.contains(np.array([[1.0, 1.9, 0.5]]))[0]
    assert not box.contains(np.array([[1.9, 1.0, 0.5]]))[0]


def test_oriented_box_rejects_non_positive_size():
    with pytest.raises(ValueError):
        OrientedBox(np.zeros(3), np.array([1.0, 0.0, 1.0]))
