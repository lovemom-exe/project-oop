import math
import time

import numpy as np
import pytest

from office3d.core import Intrinsics, PlaneRansac, PointCloud, Pose, Similarity, histogram_peaks
from office3d.reconstruct import Reconstruction
from office3d.scale import IdentityAligner, ManhattanAligner
from office3d.scale.manhattan import AlignmentError
from office3d.synth import (
    SyntheticRoomSpec,
    l_shaped_spec,
    make_synthetic_room,
    random_rotation,
    scramble,
)

SEEDS = range(6)


def _alignment_errors(spec, aligner_factory):
    """(góc lệch trục lên, góc lệch hướng tường, |z sàn| lớn nhất, góc phòng xa gốc nhất)."""
    cloud, truth = make_synthetic_room(spec)
    scrambled, transform = scramble(cloud, spec.seed + 100, keep_scale=True)
    aligned = aligner_factory(transform).align(scrambled)
    total = aligned.compose(transform)  # hệ phòng đáp án -> hệ phòng ước lượng
    up_err = math.degrees(math.acos(np.clip(total.rotation[2] @ [0.0, 0.0, 1.0], -1, 1)))
    x_img = total.rotation @ np.array([1.0, 0.0, 0.0])
    wall_err = math.degrees(math.acos(np.clip(abs(x_img[0]), -1, 1)))  # modulo 180° quanh z
    corners = np.array([[x, y, 0.0] for x, y in truth.room.floor_polygon])
    mapped = total.apply(corners)
    floor_err = float(np.abs(mapped[:, 2]).max())
    origin_err = float(np.abs(mapped[:, :2].min(axis=0)).max())
    return up_err, wall_err, floor_err, origin_err


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("room", ["rect", "L"])
@pytest.mark.parametrize("hint", [True, False])
def test_manhattan_alignment_meets_t04_criteria(seed, room, hint):
    spec = SyntheticRoomSpec(seed=seed) if room == "rect" else l_shaped_spec(seed)

    def factory(transform: Similarity) -> ManhattanAligner:
        if not hint:
            return ManhattanAligner()
        # Gợi ý lệch 15° so với hướng lên thật, như trung bình tư thế camera cầm tay.
        tilt = random_rotation(np.random.default_rng(seed))
        noisy = np.array([0.0, 0.0, 1.0]) + math.tan(math.radians(15)) * _unit_perp(tilt[0])
        return ManhattanAligner(up_hint=transform.rotation @ (noisy / np.linalg.norm(noisy)))

    up_err, wall_err, floor_err, origin_err = _alignment_errors(spec, factory)
    assert up_err <= 1.0
    assert wall_err <= 1.0
    assert floor_err <= 0.01
    assert origin_err <= 0.02


def _unit_perp(v: np.ndarray) -> np.ndarray:
    p = np.array([v[0], v[1], 0.0])
    return p / np.linalg.norm(p)


def test_longer_room_side_becomes_x_axis():
    cloud, _ = make_synthetic_room(SyntheticRoomSpec(width=3.6, depth=6.0, furniture=()))
    scrambled, _ = scramble(cloud, 3, keep_scale=True)
    aligned = scrambled.transformed(ManhattanAligner().align(scrambled))
    lo, hi = aligned.bounds(0.5)
    assert hi[0] - lo[0] == pytest.approx(6.0, abs=0.05)
    assert hi[1] - lo[1] == pytest.approx(3.6, abs=0.05)


def test_up_hint_from_camera_poses():
    cloud, _ = make_synthetic_room(SyntheticRoomSpec(seed=2, furniture=()))
    scrambled, transform = scramble(cloud, 9, keep_scale=True)
    # Camera OpenCV nhìn ngang, trục y (xuống) ngược hướng lên của phòng.
    cam = np.column_stack([[1.0, 0.0, 0.0], [0.0, 0.0, -1.0], [0.0, 1.0, 0.0]])  # x, y, z
    pose = Pose.from_rt(transform.rotation @ cam, np.zeros(3))
    recon = Reconstruction([], [], [], scrambled)  # không có camera: rơi về quy tắc không gợi ý
    recon_with_cam = Reconstruction(
        ["f.jpg"], [pose], [Intrinsics(500, 500, 320, 240, 640, 480)], scrambled
    )
    # Phòng trống: không có đồ đạc để phân biệt sàn/trần, nên chỉ gợi ý camera bảo đảm đúng dấu.
    total = ManhattanAligner().align(scrambled, recon_with_cam).compose(transform)
    assert total.rotation[2] @ [0.0, 0.0, 1.0] > math.cos(math.radians(1.0))
    ManhattanAligner().align(scrambled, recon)  # không lỗi khi không có camera


def test_aligner_runtime_under_five_seconds_for_150k_points():
    cloud, _ = make_synthetic_room(SyntheticRoomSpec(spacing=0.0275))
    assert len(cloud) >= 150_000
    scrambled, _ = scramble(cloud, 1, keep_scale=True)
    start = time.perf_counter()
    ManhattanAligner().align(scrambled)
    # Tiêu chí là < 5 s trên laptop; nới gấp đôi để máy CI chậm không làm kiểm thử chập chờn.
    assert time.perf_counter() - start < 10.0


def test_aligner_rejects_tiny_cloud():
    with pytest.raises(AlignmentError):
        ManhattanAligner().align(PointCloud(np.random.default_rng(0).uniform(size=(20, 3))))


def test_identity_aligner_accepts_reconstruction_argument():
    cloud = PointCloud(np.zeros((3, 3)))
    assert IdentityAligner().align(cloud, None).scale == 1.0


def test_plane_ransac_finds_constrained_plane_among_outliers():
    rng = np.random.default_rng(0)
    plane_pts = np.column_stack([rng.uniform(0, 4, 3000), rng.uniform(0, 3, 3000), np.zeros(3000)])
    plane_pts[:, 2] += rng.normal(0, 0.003, 3000)
    wall_pts = np.column_stack([np.zeros(4000), rng.uniform(0, 3, 4000), rng.uniform(0, 3, 4000)])
    noise = rng.uniform(-1, 4, (1000, 3))
    pts = np.vstack([plane_pts, wall_pts, noise])
    # Không ràng buộc: tường có nhiều điểm hơn nên được chọn.
    free = PlaneRansac(threshold=0.02, seed=1).fit(pts)
    assert abs(free.plane.normal[0]) > 0.999
    # Ràng buộc pháp tuyến gần trục z: phải ra mặt sàn.
    floor = PlaneRansac(threshold=0.02, seed=1, normal_near=np.array([0, 0, 1.0])).fit(pts)
    assert abs(floor.plane.normal[2]) > 0.999
    assert abs(floor.plane.offset) < 0.005
    assert len(floor.inliers) >= 2900


def test_plane_ransac_extract_is_sequential_and_indexes_original_points():
    rng = np.random.default_rng(1)
    planes = [
        np.column_stack([np.full(2000, x), rng.uniform(0, 3, 2000), rng.uniform(0, 2, 2000)])
        for x in (0.0, 2.0, 5.0)
    ]
    pts = np.vstack(planes)
    found = PlaneRansac(threshold=0.02, normal_near=np.array([1.0, 0, 0])).extract(
        pts, max_planes=5, min_inliers=500
    )
    offsets = sorted(float(np.median(pts[r.inliers, 0])) for r in found)
    assert offsets == pytest.approx([0.0, 2.0, 5.0], abs=1e-6)


def test_histogram_peaks_merges_adjacent_bins():
    rng = np.random.default_rng(2)
    values = np.concatenate([rng.normal(0.0, 0.004, 5000), rng.normal(2.7, 0.004, 5000)])
    values = np.concatenate([values, rng.uniform(0, 2.7, 2000)])
    peaks = histogram_peaks(values)
    assert peaks == pytest.approx([0.0, 2.7], abs=0.005)
