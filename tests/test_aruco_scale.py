"""Kiểm thử tỉ lệ mét từ marker ArUco trên cảnh tổng hợp có đáp án.

Cảnh: hai marker dán trên bức tường y = 3 m, sáu camera nhìn vào tường. Ảnh được vẽ ở độ phân giải
gốc (lớn hơn `Intrinsics`, giả lập MapAnything thu nhỏ và cắt ảnh), độ sâu ở độ phân giải mô hình.
Sau đó cả cảnh nhân với hệ số k (đơn vị tái tạo = k mét), nên tỉ lệ đúng là 1 / k.
"""

import math
from dataclasses import dataclass

import cv2
import numpy as np
import pytest

from office3d.cli import main
from office3d.core import Intrinsics, PointCloud, Pose
from office3d.reconstruct import Reconstruction
from office3d.scale import ArucoScaleEstimator, ScaleError, model_pixel_coords
from office3d.scale.aruco import _dictionary

WALL_Y = 3.0
K_MODEL = Intrinsics(300.0, 300.0, 159.5, 119.5, 320, 240)
TARGET = np.array([1.16, WALL_Y, 1.2])
CAMERA_POSITIONS = [
    (0.80, 2.00, 1.05),
    (1.15, 1.90, 1.25),
    (1.50, 2.05, 1.10),
    (0.95, 2.10, 1.40),
    (1.35, 1.95, 1.35),
    (1.20, 2.15, 1.00),
]


@dataclass(frozen=True)
class Marker:
    marker_id: int
    center: tuple[float, float, float]
    side_m: float


MARKERS = (Marker(0, (1.00, WALL_Y, 1.2), 0.200), Marker(1, (1.32, WALL_Y, 1.2), 0.190))


def _look_at(position: np.ndarray, target: np.ndarray) -> Pose:
    """Camera OpenCV (x phải, y xuống, z tới) ở `position` nhìn về `target`, thế giới z lên."""
    z = target - position
    z /= np.linalg.norm(z)
    x = np.cross(z, [0.0, 0.0, 1.0])
    x /= np.linalg.norm(x)
    y = np.cross(z, x)
    return Pose.from_rt(np.column_stack([x, y, z]), position)


def _original_intrinsics(original_size: tuple[int, int]) -> np.ndarray:
    """Ma trận K của ảnh gốc sao cho thu nhỏ + cắt giữa kiểu MapAnything cho đúng `K_MODEL`."""
    w0, h0 = original_size
    s = max(K_MODEL.width / w0, K_MODEL.height / h0) + 1e-8
    wr, hr = (w0, h0) if s >= 1 else (math.floor(w0 * s), math.floor(h0 * s))
    left, top = (wr - K_MODEL.width) // 2, (hr - K_MODEL.height) // 2
    sx, sy = w0 / wr, h0 / hr
    return np.array(
        [
            [K_MODEL.fx * sx, 0.0, (K_MODEL.cx + 0.5 + left) * sx - 0.5],
            [0.0, K_MODEL.fy * sy, (K_MODEL.cy + 0.5 + top) * sy - 0.5],
            [0.0, 0.0, 1.0],
        ]
    )


def _project(k: np.ndarray, pose: Pose, world: np.ndarray) -> np.ndarray:
    cam = (world - pose.translation) @ pose.rotation
    assert np.all(cam[:, 2] > 0)
    uvw = cam @ k.T
    return uvw[:, :2] / uvw[:, 2:]


def _render(pose: Pose, original_size: tuple[int, int], markers=MARKERS) -> np.ndarray:
    """Vẽ marker lên ảnh gốc bằng phép chiếu phối cảnh của mặt phẳng tường."""
    w0, h0 = original_size
    k0 = _original_intrinsics(original_size)
    image = np.full((h0, w0), 110, np.uint8)
    side_px, margin = 200, 40
    size = side_px + 2 * margin
    a1, a2 = np.array([1.0, 0.0, 0.0]), np.array([0.0, 0.0, -1.0])
    for m in markers:
        texture = np.full((size, size), 255, np.uint8)
        texture[margin : margin + side_px, margin : margin + side_px] = (
            cv2.aruco.generateImageMarker(_dictionary(), m.marker_id, side_px)
        )
        # Toạ độ tâm pixel t của texture -> điểm trên tường; mép ô đen (t = margin - 0.5)
        # rơi đúng vào ±side_m / 2.
        tex = np.array([[0, 0], [size - 1, 0], [size - 1, size - 1], [0, size - 1]], float)
        offset = (tex - (size - 1) / 2) * m.side_m / side_px
        world = np.asarray(m.center) + offset[:, :1] * a1 + offset[:, 1:] * a2
        h = cv2.getPerspectiveTransform(
            tex.astype(np.float32), _project(k0, pose, world).astype(np.float32)
        )
        warped = cv2.warpPerspective(texture, h, (w0, h0), flags=cv2.INTER_LINEAR)
        mask = cv2.warpPerspective(np.ones_like(texture), h, (w0, h0), flags=cv2.INTER_NEAREST)
        image[mask > 0] = warped[mask > 0]
    return cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)


def _depth(pose: Pose) -> np.ndarray:
    """Độ sâu z của bức tường y = WALL_Y tại từng pixel ở độ phân giải mô hình."""
    u, v = np.meshgrid(np.arange(K_MODEL.width), np.arange(K_MODEL.height))
    rays = np.stack(
        [(u - K_MODEL.cx) / K_MODEL.fx, (v - K_MODEL.cy) / K_MODEL.fy, np.ones(u.shape)]
    )
    world_dir_y = np.tensordot(pose.rotation[1], rays, axes=1)
    return ((WALL_Y - pose.translation[1]) / world_dir_y).astype(np.float32)


def _scene(tmp_path, k=0.37, original_size=(640, 480), markers=MARKERS) -> Reconstruction:
    """Kết quả tái tạo giả: đơn vị tái tạo = k mét, nên tỉ lệ đúng là 1 / k."""
    frames = tmp_path / "frames"
    frames.mkdir(parents=True, exist_ok=True)
    paths, poses, depths = [], [], []
    for i, position in enumerate(CAMERA_POSITIONS):
        pose = _look_at(np.array(position), TARGET)
        path = frames / f"frame_{i:05d}.png"
        cv2.imwrite(str(path), _render(pose, original_size, markers))
        paths.append(path)
        poses.append(Pose.from_rt(pose.rotation, pose.translation * k))
        depths.append(_depth(pose) * k)
    cloud = PointCloud(np.array([[0.0, 0, 0], [1, 0, 0], [0, 1, 0]]) * k)
    return Reconstruction(
        paths, poses, [K_MODEL] * len(paths), cloud, np.stack(depths), True, "synthetic"
    )


SIDES = {m.marker_id: m.side_m for m in MARKERS}


def test_model_pixel_coords_matches_mapanything_resize_and_center_crop():
    # 1024x576 (16:9) -> khung 518x294: thu nhỏ còn 522x294 rồi cắt 2 pixel mỗi bên.
    center = model_pixel_coords([[511.5, 287.5]], (1024, 576), (518, 294))
    np.testing.assert_allclose(center, [[258.5, 146.5]], atol=1e-6)
    left_edge = model_pixel_coords([[-0.5, 0.0]], (1024, 576), (518, 294))
    assert left_edge[0, 0] == pytest.approx(-0.5 - 2, abs=1e-6)
    # Thu nhỏ đúng một nửa, không cắt.
    np.testing.assert_allclose(
        model_pixel_coords([[0, 0], [639, 479]], (640, 480), (320, 240)),
        [[-0.25, -0.25], [319.25, 239.25]],
        atol=1e-6,
    )
    # Ảnh nhỏ hơn khung: MapAnything không phóng to, ô cắt giữa có lề âm (-10, -20).
    np.testing.assert_allclose(model_pixel_coords([[10, 20]], (300, 200), (320, 240)), [[20, 40]])


def test_scale_recovered_from_images_twice_the_model_size(tmp_path):
    k = 0.37
    estimator = ArucoScaleEstimator(SIDES)
    scale = estimator.estimate(_scene(tmp_path, k=k))
    assert scale == pytest.approx(1 / k, rel=0.01)
    obs = estimator.observations()
    assert len(obs) == len(CAMERA_POSITIONS) * len(MARKERS)
    assert all(o.accepted for o in obs)
    assert max(abs(o.scale * k - 1) for o in obs) < 0.01
    summary = estimator.summary()
    assert "12/12" in summary and "marker 1" in summary


def test_scale_recovered_when_mapanything_crops_the_image(tmp_path):
    # 660x480 -> thu nhỏ còn 330x240 rồi cắt 5 pixel mỗi bên để ra 320x240.
    k = 2.6
    scale = ArucoScaleEstimator(SIDES).estimate(_scene(tmp_path, k=k, original_size=(660, 480)))
    assert scale == pytest.approx(1 / k, rel=0.01)


def test_ignoring_the_crop_would_bias_the_scale(tmp_path):
    # Đối chứng: nếu coi ảnh 660x480 như thu nhỏ hai chiều độc lập (không cắt) thì góc lệch.
    recon = _scene(tmp_path, k=1.0, original_size=(660, 480))
    corners = model_pixel_coords([[0.0, 0.0]], (660, 480), (320, 240))
    naive = np.array([[(0 + 0.5) * 320 / 660 - 0.5, (0 + 0.5) * 240 / 480 - 0.5]])
    assert abs(corners[0, 0] - naive[0, 0]) > 4
    assert ArucoScaleEstimator(SIDES).estimate(recon) == pytest.approx(1.0, rel=0.01)


def test_marker_ids_without_known_side_are_skipped(tmp_path):
    estimator = ArucoScaleEstimator({0: 0.200})
    estimator.estimate(_scene(tmp_path))
    assert {o.marker_id for o in estimator.observations()} == {0}


def test_no_markers_raises(tmp_path):
    with pytest.raises(ScaleError, match="0 lần thấy"):
        ArucoScaleEstimator(0.2).estimate(_scene(tmp_path, markers=()))


def test_missing_depths_raises(tmp_path):
    recon = _scene(tmp_path)
    recon.depths = None
    with pytest.raises(ScaleError, match="độ sâu"):
        ArucoScaleEstimator(SIDES).estimate(recon)


def test_depth_outliers_and_inconsistent_corners_are_rejected(tmp_path):
    k = 0.37
    recon = _scene(tmp_path, k=k)
    # Ảnh 0: cả bản đồ độ sâu sai 25 % -> hai lần thấy là ngoại lai.
    recon.depths[0] *= 1.25
    # Ảnh 1: độ sâu sai ở một góc của marker 0 (như marker nghiêng sát mép vật) -> cạnh lệch.
    estimator = ArucoScaleEstimator(SIDES)
    estimator.estimate(recon)
    corner = next(o for o in estimator.observations() if o.image_index == 1 and o.marker_id == 0)
    assert corner.accepted
    u, v = _corner_model_pixel(tmp_path, 1, marker_id=0)
    recon.depths[1, v - 3 : v + 4, u - 3 : u + 4] *= 1.4

    scale = estimator.estimate(recon)
    assert scale == pytest.approx(1 / k, rel=0.01)
    by_key = {(o.image_index, o.marker_id): o for o in estimator.observations()}
    assert by_key[(0, 0)].rejected.startswith("ngoại lai")
    assert by_key[(0, 1)].rejected.startswith("ngoại lai")
    assert by_key[(1, 0)].rejected.startswith("4 cạnh lệch")
    assert sum(o.accepted for o in by_key.values()) == 9


def _corner_model_pixel(tmp_path, image_index: int, marker_id: int) -> tuple[int, int]:
    from office3d.scale import detect_markers

    image = cv2.imread(str(tmp_path / "frames" / f"frame_{image_index:05d}.png"))
    corner = detect_markers(image)[marker_id][0]
    u, v = model_pixel_coords([corner], (image.shape[1], image.shape[0]), (320, 240))[0]
    return round(u), round(v)


def test_dispersed_scales_raise(tmp_path):
    recon = _scene(tmp_path)
    for i, factor in enumerate([0.85, 0.9, 1.0, 1.1, 1.15, 0.95]):
        recon.depths[i] *= factor
    with pytest.raises(ScaleError, match="phân tán"):
        ArucoScaleEstimator(SIDES).estimate(recon)


def test_cli_align_prints_marker_summary(tmp_path, capsys):
    k = 0.5
    recon = _scene(tmp_path, k=k, markers=MARKERS[:1])
    recon.save(tmp_path / "recon")
    main(["align", str(tmp_path), "--scale", "aruco", "--marker-side-m", "0.2"])
    out = capsys.readouterr().out
    assert "6/6 lần thấy được dùng" in out
    assert f"Hệ số tỉ lệ {1 / k:.2f}" in out


def test_cli_align_reports_failure_without_traceback(tmp_path, capsys):
    _scene(tmp_path, markers=()).save(tmp_path / "recon")
    with pytest.raises(SystemExit) as exc:
        main(["align", str(tmp_path), "--scale", "aruco", "--marker-side-m", "0.2"])
    assert exc.value.code == 1
    assert "Không ước lượng được tỉ lệ" in capsys.readouterr().err
