import numpy as np
import pytest

from office3d.core.ransac import PlaneRansac


def test_plane_ransac_rejects_outliers_and_is_repeatable():
    rng = np.random.default_rng(17)
    xy = rng.uniform(-2, 2, (1000, 2))
    plane = np.column_stack([xy, rng.normal(0, 0.005, len(xy))])
    points = np.vstack([plane, rng.uniform(-2, 2, (300, 3))])
    first = PlaneRansac(seed=7).fit(points)
    second = PlaneRansac(seed=7).fit(points)
    assert first.inliers[:1000].mean() > 0.99
    assert first.inliers[1000:].mean() < 0.03
    assert abs(first.plane.offset) < 0.001
    assert abs(first.plane.normal[2]) > np.cos(np.deg2rad(0.1))
    np.testing.assert_array_equal(first.inliers, second.inliers)


@pytest.mark.parametrize(
    "points", [np.zeros((2, 3)), np.zeros((100, 3)), np.full((100, 3), np.nan)]
)
def test_plane_ransac_rejects_degenerate_input(points):
    with pytest.raises(ValueError):
        PlaneRansac().fit(points)
