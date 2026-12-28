import cv2
import numpy as np
import pytest

from office3d.core import Intrinsics, Pose
from office3d.reconstruct import Reconstruction
from office3d.scale import ArucoScaleEstimator, ScaleError, generate_marker
from office3d.synth import make_synthetic_room


def marker_scene(tmp_path, *, factor=2, crop=0, tilts=None):
    cloud, _ = make_synthetic_room()
    camera = Intrinsics(600, 600, 160, 120, 320, 240)
    marker = generate_marker(2, 150, dpi=100, margin_mm=0)
    square = np.float32([[0, 0], [1, 0], [1, 1], [0, 1]])
    images, depths = [], []
    # Mặt trước ở z=1 m, toàn cảnh bị phóng 2,5 lần. Mô phỏng ảnh gốc rộng hơn.
    for i, tilt in enumerate(tilts or [0] * 4):
        points = np.column_stack([(square - 0.5) * 0.15, np.zeros(4)])
        points[:, 0] *= np.cos(tilt)
        points[:, 2] = 1 + (square[:, 0] - 0.5) * 0.15 * np.sin(tilt)
        uv = (camera.project(points) + 0.5) * factor - 0.5 + [crop, 0]
        transform = cv2.getPerspectiveTransform(square * (len(marker) - 1), uv.astype("f"))
        frame = cv2.warpPerspective(
            marker, transform, (320 * factor + crop * 2, 240 * factor), borderValue=255
        )
        images.append(tmp_path / f"image{i}.png")
        cv2.imwrite(str(images[-1]), frame)
        # Cố tình cho độ sâu phẳng trên marker nghiêng để kiểm tra loại ngoại lai.
        depths.append(np.full((240, 320), 2.5))
    n = len(images)
    return Reconstruction(images, [Pose(np.eye(4))] * n, [camera] * n, cloud, np.stack(depths))


@pytest.mark.parametrize(("factor", "crop"), [(1, 0), (2, 0), (2, 128)])
def test_known_scale_and_center_crop(tmp_path, factor, crop):
    recon = marker_scene(tmp_path, factor=factor, crop=crop)
    recon.depths[:, :, :100] = np.nan
    estimator = ArucoScaleEstimator({1: 0.148, 2: 0.15})
    assert estimator.estimate(recon) == pytest.approx(0.4, rel=0.01)
    assert len(estimator.observations()) == 4


def test_bad_marker_views_and_invalid_depth_are_excluded(tmp_path):
    recon = marker_scene(tmp_path, tilts=[0, 0, 0, 0, 0, 1.1])
    recon.depths[:3] += np.random.default_rng(0).normal(0, 0.001, recon.depths[:3].shape)
    recon.depths[3, :120, :160] = 0
    recon.depths[4, :120, :160] = 8
    estimator = ArucoScaleEstimator(0.15)
    assert estimator.estimate(recon) == pytest.approx(0.4, rel=0.01)
    assert [obs.image for obs in estimator.observations()] == recon.image_paths[:3]
    recon.depths[0] *= 1.5
    with pytest.raises(ScaleError, match="5%"):
        estimator.estimate(recon)


def test_missing_markers_never_fall_back_to_model_scale(tmp_path):
    recon = marker_scene(tmp_path)
    for path in recon.image_paths:
        cv2.imwrite(str(path), np.zeros((240, 320), np.uint8))
    with pytest.raises(ScaleError, match="0/3"):
        ArucoScaleEstimator(0.15).estimate(recon)


def test_marker_calibrates_notebook_and_switching_source_reuses_gpu(tmp_path):
    from office3d.core import Similarity
    from office3d.notebook import NotebookJob
    from office3d.reconstruct import Reconstructor

    source = tmp_path / "images"
    source.mkdir()
    recon = marker_scene(source)
    recon.cloud = recon.cloud.transformed(Similarity(scale=2.5))
    recon.is_metric = True  # MapAnything đánh dấu dự đoán ở đơn vị mét.

    class MarkerReconstructor(Reconstructor):
        calls = 0

        def reconstruct(self, image_paths):
            self.calls += 1
            recon.image_paths = image_paths
            return recon

    model = MarkerReconstructor()
    kwargs = dict(
        source=source, scene_dir=tmp_path / "scene", up_hint=[0, 0, 1], reconstructor=model
    )
    result = NotebookJob(**kwargs, marker_side_m={2: 0.15}).run()
    assert result.scene.provenance["scale_source"] == "aruco"
    assert result.metrics["aruco"]["observations"] == 4
    assert result.scene.room.height == pytest.approx(2.7, rel=0.01)
    assert result.metrics["metric_scale_verified"] is False
    second = NotebookJob(**kwargs, marker_side_m=0.16).run()
    assert second.scene.room.height == pytest.approx(2.7 * 16 / 15, rel=0.01)
    unscaled = NotebookJob(**kwargs).run()
    assert unscaled.scene.room.height == pytest.approx(2.7 * 2.5, rel=0.01)
    assert model.calls == 1
