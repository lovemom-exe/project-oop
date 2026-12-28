import json

import pytest

from office3d.export import load_scene
from office3d.synth import SyntheticRoomSpec, make_synthetic_room
from office3d.web import WebApplication
from office3d.web.app import _parse_multipart


def multipart(files: list[tuple[str, bytes]], boundary: str = "unit-test-boundary") -> bytes:
    chunks = []
    for name, content in files:
        chunks.extend(
            [
                f"--{boundary}\r\n".encode(),
                (f'Content-Disposition: form-data; name="files"; filename="{name}"\r\n').encode(),
                b"Content-Type: application/octet-stream\r\n\r\n",
                content,
                b"\r\n",
            ]
        )
    chunks.append(f"--{boundary}--\r\n".encode())
    return b"".join(chunks)


# --- Hoàng: P0/P1 smoke test, thuật toán B1/B2 và ExperimentRunner ---


def _make_rect_room_5x4(
    *,
    width: float = 5.0,
    depth: float = 4.0,
    height: float = 2.8,
    spacing: float = 0.08,
    noise_std: float = 0.0,
    outlier_ratio: float = 0.0,
    occlude_wall: str | None = None,
    occlude_fraction: float = 0.3,
    seed: int = 42,
):
    import numpy as np

    rng = np.random.default_rng(seed)

    def grid(origin, u, v):
        nu = max(3, int(round(np.linalg.norm(u) / spacing)) + 1)
        nv = max(3, int(round(np.linalg.norm(v) / spacing)) + 1)
        a, b = np.meshgrid(np.linspace(0, 1, nu), np.linspace(0, 1, nv), indexing="ij")
        return origin + a.reshape(-1, 1) * u + b.reshape(-1, 1) * v

    ex = np.array([width, 0.0, 0.0])
    ey = np.array([0.0, depth, 0.0])
    ez = np.array([0.0, 0.0, height])
    o = np.zeros(3)
    parts = [
        grid(o, ex, ey),
        grid(o + ez, ex, ey),
        grid(o, ex, ez),  # y = 0
        grid(o + ey, ex, ez),  # y = depth
        grid(o, ey, ez),  # x = 0
        grid(o + ex, ey, ez),  # x = width
    ]
    if occlude_wall == "x_max":
        pts_w = parts[-1]
        parts[-1] = pts_w[pts_w[:, 1] >= depth * occlude_fraction]
    elif occlude_wall == "missing_x_max":
        parts = parts[:-1]
    elif occlude_wall == "missing_y_min":
        parts.pop(2)
    points = np.vstack(parts).astype(np.float64)
    if noise_std > 0:
        points = points + rng.normal(0.0, noise_std, points.shape)
    if outlier_ratio > 0:
        n_out = max(1, int(len(points) * outlier_ratio))
        lo = np.array([-1.0, -1.0, -0.5])
        hi = np.array([width + 1.0, depth + 1.0, height + 0.5])
        keep = rng.choice(len(points), size=len(points) - n_out, replace=False)
        outliers = rng.uniform(lo, hi, size=(n_out, 3))
        points = np.vstack([points[keep], outliers])
    return points


def test_smoke_old_demo_ply_2d_3d_json_export(tmp_path):
    # Arrange
    cloud, truth = make_synthetic_room(SyntheticRoomSpec(width=5.0, depth=4.0, height=2.8, seed=42))
    ply_path = tmp_path / "p01_smoke.ply"
    cloud.save(ply_path)
    app = WebApplication(tmp_path / "defense_smoke")

    # Act
    job = app.create_upload([("p01_smoke.ply", ply_path.read_bytes())], up="z")
    layout_status, layout = app.request_json("GET", f"/api/jobs/{job['id']}/layout")
    svg_status, svg_bytes, _ = app.artifact_response(job["artifact_urls"]["floorplan.svg"])
    glb_status, glb_bytes, _ = app.artifact_response(job["artifact_urls"]["scene.glb"])

    # Assert
    assert job["status"] == "completed"
    assert layout_status == 200 and layout["version"] == "0.1"
    assert layout["units"] == "meter" and layout["up_axis"] == "z"
    assert svg_status == 200 and b"<svg" in svg_bytes
    assert glb_status == 200 and len(glb_bytes) > 0
    area = load_scene(app.store.job_dir(job["id"]) / "layout.json").room.area
    assert abs(area - truth.room.area) / truth.room.area <= 0.02


def test_wall_b1_histogram_5x4x28_contract_and_immutability():
    # Arrange
    import numpy as np

    from office3d.web.walls import make_wall_estimator

    points = _make_rect_room_5x4(width=5.0, depth=4.0, height=2.8, spacing=0.06)
    snapshot = points.copy()
    estimator = make_wall_estimator("B1", epsilon_m=0.001, max_iter=50)

    # Act
    steps = list(estimator.steps(points))

    # Assert
    np.testing.assert_array_equal(points, snapshot)
    assert len(steps) == 1
    step = steps[0]
    assert step["k"] == 1
    assert step["done"] is True
    assert step["delta_m"] is None
    xmin, xmax, ymin, ymax = step["bounds_m"]
    w, d = sorted([xmax - xmin, ymax - ymin], reverse=True)
    assert abs(w - 5.0) / 5.0 <= 0.01
    assert abs(d - 4.0) / 4.0 <= 0.01
    assert abs(w * d - 20.0) / 20.0 <= 0.02


def test_wall_b2_iterative_5x4x28_converges_and_checks_accuracy():
    # Arrange
    import numpy as np

    from office3d.web.walls import make_wall_estimator

    points = _make_rect_room_5x4(
        width=5.0, depth=4.0, height=2.8, spacing=0.06, noise_std=0.01, seed=42
    )
    snapshot = points.copy()
    estimator = make_wall_estimator("B2", epsilon_m=0.001, max_iter=50)

    # Act
    steps = list(estimator.steps(points))

    # Assert
    np.testing.assert_array_equal(points, snapshot)
    assert 1 <= len(steps) <= 50
    assert [s["k"] for s in steps] == list(range(1, len(steps) + 1))
    assert all(s["done"] is False for s in steps[:-1])
    assert steps[-1]["done"] is True
    assert all(s["delta_m"] is not None and np.isfinite(s["delta_m"]) for s in steps)
    assert steps[-1]["delta_m"] <= 0.001
    xmin, xmax, ymin, ymax = steps[-1]["bounds_m"]
    w, d = sorted([xmax - xmin, ymax - ymin], reverse=True)
    assert abs(w - 5.0) / 5.0 <= 0.01
    assert abs(d - 4.0) / 4.0 <= 0.01
    assert abs(w * d - 20.0) / 20.0 <= 0.02


def test_wall_b2_outliers_and_occlusion_5x4x28():
    # Arrange
    from office3d.web.walls import make_wall_estimator

    noisy_outliers = _make_rect_room_5x4(
        width=5.0, depth=4.0, height=2.8, spacing=0.06, outlier_ratio=0.10, seed=42
    )
    occluded = _make_rect_room_5x4(
        width=5.0, depth=4.0, height=2.8, spacing=0.06, occlude_wall="x_max", seed=42
    )
    b1 = make_wall_estimator("B1", epsilon_m=0.001, max_iter=50)
    b2 = make_wall_estimator("B2", epsilon_m=0.001, max_iter=50)

    # Act
    b1_out = list(b1.steps(noisy_outliers))[-1]
    b2_out = list(b2.steps(noisy_outliers))[-1]
    b1_occ = list(b1.steps(occluded))[-1]
    b2_occ = list(b2.steps(occluded))[-1]

    # Assert
    for res in (b1_out, b2_out, b1_occ, b2_occ):
        xmin, xmax, ymin, ymax = res["bounds_m"]
        w, d = sorted([xmax - xmin, ymax - ymin], reverse=True)
        assert abs(w - 5.0) / 5.0 <= 0.02
        assert abs(d - 4.0) / 4.0 <= 0.02
        assert abs(w * d - 20.0) / 20.0 <= 0.03


def test_wall_b2_reports_non_convergence_when_max_iter_exhausted():
    # Arrange: dịch phân vị biên bằng ngoại lai để vòng 1 chưa hội tụ ngay
    from office3d.web.walls import make_wall_estimator

    points = _make_rect_room_5x4(
        width=5.0, depth=4.0, height=2.8, spacing=0.06, outlier_ratio=0.12, seed=7
    )
    estimator = make_wall_estimator("B2", epsilon_m=1e-9, max_iter=1)

    # Act
    steps = list(estimator.steps(points))

    # Assert
    assert len(steps) == 1
    assert steps[0]["k"] == 1
    assert steps[0]["done"] is True
    assert steps[0]["delta_m"] is not None
    assert steps[0]["delta_m"] > 1e-9
    assert steps[0]["converged"] is False


def test_wall_estimators_reject_invalid_and_degenerate_inputs():
    # Arrange
    import numpy as np

    from office3d.web.walls import make_wall_estimator

    with pytest.raises(ValueError):
        make_wall_estimator("B9", epsilon_m=0.001, max_iter=10)
    with pytest.raises(ValueError):
        make_wall_estimator("B2", epsilon_m=0.0, max_iter=10)
    with pytest.raises(ValueError):
        make_wall_estimator("B2", epsilon_m=float("nan"), max_iter=10)
    with pytest.raises(ValueError):
        make_wall_estimator("B2", epsilon_m=0.001, max_iter=0)

    good = _make_rect_room_5x4(spacing=0.1)
    bad_nan = good.copy()
    bad_nan[0, 0] = np.nan
    bad_inf = good.copy()
    bad_inf[0, 1] = np.inf
    flat = good.copy()
    flat[:, 2] = 1.0
    collinear = np.column_stack([np.linspace(0, 5, 200), np.zeros(200), np.linspace(0, 2.8, 200)])
    huge = good * 500.0
    missing_wall = _make_rect_room_5x4(spacing=0.08, occlude_wall="missing_x_max")
    tiny_room = _make_rect_room_5x4(width=0.15, depth=0.15, height=2.8, spacing=0.02)

    for method in ("B1", "B2"):
        est = make_wall_estimator(method, epsilon_m=0.001, max_iter=50)
        for bad in (
            np.empty((0, 3)),
            bad_nan,
            bad_inf,
            flat,
            collinear,
            huge,
            missing_wall,
            tiny_room,
        ):
            with pytest.raises(ValueError):
                list(est.steps(bad))


class _StubAligner:
    """Stub phân hệ A cho kiểm thử độc lập khi nhánh Chính chưa ghép."""

    def __init__(self, method: str, *, seed: int, step_deg: float, truth_deg: float = 0.0):
        self.method = method
        self.seed = seed
        self.step_deg = step_deg
        self.truth_rad = __import__("math").radians(truth_deg)

    def steps(self, points):
        if self.method == "A1":
            yield {"k": 1, "theta_rad": self.truth_rad + 0.05, "cost": 1.2, "done": False}
            yield {"k": 2, "theta_rad": self.truth_rad, "cost": 0.1, "done": True}
        else:
            yield {"k": 1, "theta_rad": self.truth_rad + 0.02, "cost": 0.5, "done": False}
            yield {"k": 2, "theta_rad": self.truth_rad + 0.002, "cost": 0.04, "done": True}


class _RecordingObserver:
    def __init__(self):
        self.events: list[dict] = []

    def on_event(self, event: dict) -> None:
        self.events.append(event)


def _stub_case_provider(rotation_deg: float = 0.0):
    import numpy as np

    from office3d.core import rotation_z

    def make_case(preset: str, *, n: int, seed: int):
        pts = _make_rect_room_5x4(
            width=5.0,
            depth=4.0,
            height=2.8,
            spacing=0.05,
            noise_std=0.01 if preset == "P04" else 0.0,
            outlier_ratio=0.10 if preset == "P05" else 0.0,
            occlude_wall="x_max" if preset == "P06" else None,
            seed=seed,
        )
        rng = np.random.default_rng(seed)
        idx = rng.choice(len(pts), size=min(n, len(pts)), replace=False)
        chosen = pts[idx]
        angle = rotation_deg if preset == "P02" else 0.0
        if angle:
            chosen = chosen @ rotation_z(__import__("math").radians(angle)).T
        if preset == "P03":
            chosen = chosen + np.array([2.0, -3.0, 0.0])
        truth = {
            "width_m": 5.0,
            "depth_m": 4.0,
            "height_m": 2.8,
            "area_m2": 20.0,
            "rotation_deg": angle,
        }
        return chosen, truth

    return make_case


def test_experiment_runner_with_stub_a_compares_same_points_and_observes_both():
    # Arrange
    from office3d.web.experiment import ExperimentRunner
    from office3d.web.walls import make_wall_estimator

    call_count = {"cases": 0}
    base_provider = _stub_case_provider(rotation_deg=27.0)

    def counting_provider(preset: str, *, n: int, seed: int):
        call_count["cases"] += 1
        return base_provider(preset, n=n, seed=seed)

    observer = _RecordingObserver()
    runner = ExperimentRunner(
        aligner_factory=lambda method, *, seed, step_deg: _StubAligner(
            method, seed=seed, step_deg=step_deg, truth_deg=27.0
        ),
        wall_factory=make_wall_estimator,
        case_provider=counting_provider,
        observers=[observer],
    )

    # Act
    records = runner.compare_matrix(preset="P02", n=3000, seed=42, step_deg=1.0)

    # Assert
    assert call_count["cases"] == 1
    assert [(r["a"], r["b"]) for r in records] == [
        ("A1", "B1"),
        ("A1", "B2"),
        ("A2", "B1"),
        ("A2", "B2"),
    ]
    for rec in records:
        assert rec["status"] == "completed"
        assert rec["angle_error_deg"] <= 1.0
        assert rec["max_edge_error_pct"] <= 1.0
        assert rec["area_error_pct"] <= 2.0
    subsystems = {ev["subsystem"] for ev in observer.events}
    assert {"A", "B", "session"} <= subsystems
    runner.unsubscribe(observer)
    prev = len(observer.events)
    runner.run_once(
        {
            "version": 1,
            "preset": "P02",
            "n": 3000,
            "seed": 42,
            "a": "A1",
            "b": "B1",
            "step_deg": 1.0,
            "epsilon_m": 0.001,
            "max_iter": 50,
        }
    )
    assert len(observer.events) == prev


def test_experiment_runner_seed_reproducibility_excludes_time():
    # Arrange
    from office3d.web.experiment import ExperimentRunner, comparable_record

    runner = ExperimentRunner(
        aligner_factory=lambda method, *, seed, step_deg: _StubAligner(
            method, seed=seed, step_deg=step_deg, truth_deg=0.0
        ),
        case_provider=_stub_case_provider(),
    )
    cfg = {
        "version": 1,
        "preset": "P04",
        "n": 4000,
        "seed": 42,
        "a": "A2",
        "b": "B2",
        "step_deg": 1.0,
        "epsilon_m": 0.001,
        "max_iter": 50,
    }

    # Act
    r1 = runner.run_once(cfg)
    r2 = runner.run_once(cfg)

    # Assert
    assert comparable_record(r1) == comparable_record(r2)


def test_experiment_runner_supports_custom_error_metric_via_di():
    # Arrange
    from office3d.web.experiment import ErrorMetric, ExperimentRunner, default_metrics

    class DiagonalMetric(ErrorMetric):
        name = "diagonal"

        def compute(self, result: dict, truth: dict) -> dict:
            xmin, xmax, ymin, ymax = result["bounds_m"]
            est = ((xmax - xmin) ** 2 + (ymax - ymin) ** 2) ** 0.5
            true_d = (truth["width_m"] ** 2 + truth["depth_m"] ** 2) ** 0.5
            return {"diagonal_error_m": abs(est - true_d)}

    runner = ExperimentRunner(
        aligner_factory=lambda method, *, seed, step_deg: _StubAligner(
            method, seed=seed, step_deg=step_deg, truth_deg=0.0
        ),
        case_provider=_stub_case_provider(),
        metrics=[*default_metrics(), DiagonalMetric()],
    )

    # Act
    rec = runner.run_once(
        {
            "version": 1,
            "preset": "P01",
            "n": 3000,
            "seed": 42,
            "a": "A1",
            "b": "B1",
            "step_deg": 1.0,
            "epsilon_m": 0.001,
            "max_iter": 50,
        }
    )

    # Assert
    assert "diagonal_error_m" in rec
    assert rec["diagonal_error_m"] <= 0.05


def test_experiment_api_unavailable_without_a_and_live_step_with_injected_stub(
    tmp_path, monkeypatch
):
    from office3d.web import experiment as exp_mod

    # Arrange: khi thiếu module A phải báo 503 trung thực, không giả stub
    with monkeypatch.context() as mp:
        mp.setattr(
            exp_mod,
            "probe_subsystem_a",
            lambda: (None, None, ["office3d.web.alignment", "office3d.web.presets"]),
        )
        missing_app = WebApplication(tmp_path / "no_a")
    st_caps, caps = missing_app.request_json("GET", "/api/experiments/capabilities")
    assert st_caps == 200 and caps["available"] is False
    st_post, err = missing_app.request_json("POST", "/api/experiments", b"{}", "application/json")
    assert st_post == 503 and "error" in err

    # Arrange: tiêm stub vào ExperimentManager để test luồng step/cancel/csv thật
    from office3d.web.experiment import ExperimentManager, ExperimentRunner

    runner = ExperimentRunner(
        aligner_factory=lambda method, *, seed, step_deg: _StubAligner(
            method, seed=seed, step_deg=step_deg, truth_deg=27.0
        ),
        case_provider=_stub_case_provider(rotation_deg=27.0),
    )
    app = WebApplication(tmp_path / "with_stub", experiment_manager=ExperimentManager(runner))
    body = json.dumps(
        {
            "mode": "step",
            "config": {
                "version": 1,
                "preset": "P02",
                "n": 3000,
                "seed": 42,
                "a": "A1",
                "b": "B1",
                "step_deg": 1.0,
                "epsilon_m": 0.001,
                "max_iter": 50,
            },
        }
    ).encode()

    # Act
    st_create, created = app.request_json("POST", "/api/experiments", body, "application/json")
    assert st_create == 201 and created["step_mode"] == "live_iterator"
    exp_id = created["id"]
    st1, s1 = app.request_json("POST", f"/api/experiments/{exp_id}/step")
    st2, s2 = app.request_json("POST", f"/api/experiments/{exp_id}/step")
    st3, s3 = app.request_json("POST", f"/api/experiments/{exp_id}/step")

    # Assert
    assert st1 == 200 and s1["status"] == "running_a"
    assert st2 == 200 and s2["status"] == "running_b"
    assert st3 == 200 and s3["status"] == "completed"
    assert s3["records"][0]["area_error_pct"] <= 2.0
    csv_text = app.experiments.csv(exp_id)
    assert "preset,n,seed,a,b" in csv_text and "P02,3000,42,A1,B1" in csv_text

    # Test cancel
    st_cancel_init, c0 = app.request_json("POST", "/api/experiments", body, "application/json")
    assert st_cancel_init == 201
    st_cancel, c1 = app.request_json("POST", f"/api/experiments/{c0['id']}/cancel")
    assert st_cancel == 200 and c1["status"] == "cancelled"


def test_wall_b2_edge_fault_injection_is_detected():
    # Arrange: tiêm lỗi cắt bỏ 1 cạnh tường (y_min) phải bị phát hiện, không im lặng trả sai số giả
    from office3d.web.walls import make_wall_estimator

    faulty = _make_rect_room_5x4(spacing=0.06, occlude_wall="missing_y_min")
    b1 = make_wall_estimator("B1", epsilon_m=0.001, max_iter=50)
    b2 = make_wall_estimator("B2", epsilon_m=0.001, max_iter=50)

    # Act & Assert
    with pytest.raises(ValueError, match="Thiếu cạnh"):
        list(b1.steps(faulty))
    with pytest.raises(ValueError, match="Thiếu cạnh"):
        list(b2.steps(faulty))


def test_experiment_compare_aligns_preview_xy_with_overlay_frame():
    # Arrange: regression test cho lỗi #2 (preview_xy phải xoay sang hệ đã căn khi compare P02)
    import time

    import numpy as np

    from office3d.web.experiment import ExperimentManager, ExperimentRunner

    runner = ExperimentRunner(
        aligner_factory=lambda method, *, seed, step_deg: _StubAligner(
            method, seed=seed, step_deg=step_deg, truth_deg=27.0
        ),
        case_provider=_stub_case_provider(rotation_deg=27.0),
    )
    mgr = ExperimentManager(runner)
    created = mgr.create(
        {
            "mode": "compare",
            "config": {
                "version": 1,
                "preset": "P02",
                "n": 3000,
                "seed": 42,
                "a": "A1",
                "b": "B1",
                "step_deg": 1.0,
                "epsilon_m": 0.001,
                "max_iter": 50,
            },
        }
    )
    exp_id = created["id"]

    # Act
    deadline = time.monotonic() + 10.0
    state = mgr.get(exp_id)
    while state["status"] == "running" and time.monotonic() < deadline:
        time.sleep(0.05)
        state = mgr.get(exp_id)

    # Assert: các điểm preview sau căn góc phải nằm gọn trong [0, 5] × [0, 4] ± dung sai nhỏ
    assert state["status"] == "completed"
    pts = np.asarray(state["preview_xy"], dtype=np.float64)
    assert len(pts) > 0
    assert pts[:, 0].min() >= -0.05 and pts[:, 0].max() <= 5.05
    assert pts[:, 1].min() >= -0.05 and pts[:, 1].max() <= 4.05


def test_experiment_compare_does_not_expose_truth_when_cancelled():
    # Arrange: regression test cho lỗi #3 (không cập nhật truth sau khi cancel)
    import threading

    from office3d.web.experiment import ExperimentManager, ExperimentRunner

    entered = threading.Event()
    release = threading.Event()
    base_provider = _stub_case_provider(rotation_deg=27.0)

    def slow_provider(preset: str, *, n: int, seed: int):
        entered.set()
        release.wait(timeout=5.0)
        return base_provider(preset, n=n, seed=seed)

    runner = ExperimentRunner(
        aligner_factory=lambda method, *, seed, step_deg: _StubAligner(
            method, seed=seed, step_deg=step_deg, truth_deg=27.0
        ),
        case_provider=slow_provider,
    )
    mgr = ExperimentManager(runner)
    created = mgr.create(
        {
            "mode": "compare",
            "config": {
                "version": 1,
                "preset": "P02",
                "n": 3000,
                "seed": 42,
                "a": "A1",
                "b": "B1",
                "step_deg": 1.0,
                "epsilon_m": 0.001,
                "max_iter": 50,
            },
        }
    )
    exp_id = created["id"]

    # Act
    assert entered.wait(timeout=5.0)
    mgr.cancel(exp_id)
    release.set()
    import time

    time.sleep(0.15)
    after = mgr.get(exp_id)

    # Assert
    assert after["status"] == "cancelled"
    assert after["truth"] is None
    assert after["records"] == []


def test_experiment_manager_get_returns_independent_deep_snapshot():
    # Arrange: regression test cho lỗi #4 (get() trả snapshot độc lập của dữ liệu mutable)
    from office3d.web.experiment import ExperimentManager, ExperimentRunner

    runner = ExperimentRunner(
        aligner_factory=lambda method, *, seed, step_deg: _StubAligner(
            method, seed=seed, step_deg=step_deg, truth_deg=0.0
        ),
        case_provider=_stub_case_provider(),
    )
    mgr = ExperimentManager(runner)
    created = mgr.create(
        {
            "mode": "step",
            "config": {
                "version": 1,
                "preset": "P01",
                "n": 3000,
                "seed": 42,
                "a": "A1",
                "b": "B1",
                "step_deg": 1.0,
                "epsilon_m": 0.001,
                "max_iter": 50,
            },
        }
    )
    exp_id = created["id"]

    # Act
    snap = mgr.get(exp_id)
    snap["records"].append({"tampered": True})
    snap["preview_xy"].append([999.0, 999.0])
    snap["config"]["preset"] = "P06"
    fresh = mgr.get(exp_id)

    # Assert
    assert fresh["records"] == []
    assert [999.0, 999.0] not in fresh["preview_xy"]
    assert fresh["config"]["preset"] == "P01"


def test_experiment_step_and_cancel_concurrent_no_generator_error():
    # Arrange: regression test P0 — Step và Cancel đồng thời không gây "generator already executing"
    import math
    import threading

    from office3d.web.experiment import ExperimentManager, ExperimentRunner

    entered = threading.Event()
    release = threading.Event()
    step_errors: list[BaseException] = []
    closed = {"flag": False}

    class _BlockingAligner:
        def __init__(self, method: str, *, seed: int, step_deg: float):
            self.method = method

        def steps(self, points):
            try:
                entered.set()
                release.wait(timeout=5.0)
                yield {"k": 1, "theta_rad": math.radians(27.0), "cost": 0.2, "done": False}
                yield {"k": 2, "theta_rad": math.radians(27.0), "cost": 0.05, "done": True}
            finally:
                closed["flag"] = True

    runner = ExperimentRunner(
        aligner_factory=_BlockingAligner,
        case_provider=_stub_case_provider(rotation_deg=27.0),
    )
    mgr = ExperimentManager(runner)
    created = mgr.create(
        {
            "mode": "step",
            "config": {
                "version": 1,
                "preset": "P02",
                "n": 3000,
                "seed": 42,
                "a": "A1",
                "b": "B1",
                "step_deg": 1.0,
                "epsilon_m": 0.001,
                "max_iter": 50,
            },
        }
    )
    exp_id = created["id"]

    def run_step(catch_cancel: bool = False):
        try:
            mgr.step(exp_id)
        except RuntimeError:
            if not catch_cancel:
                raise
        except BaseException as exc:
            step_errors.append(exc)

    # Act: Thread 1 đang đứng TRONG generator; gọi get() (không bị chặn bởi global lock),
    # gọi cancel() và Thread 2 gọi step() đồng thời.
    t1 = threading.Thread(target=run_step, args=(True,))
    t1.start()
    assert entered.wait(timeout=5.0)
    # global lock không bị giữ trong khi next() đang chạy
    snapshot = mgr.get(exp_id)
    assert snapshot["status"] == "ready"
    cancelled = mgr.cancel(exp_id)
    t2 = threading.Thread(target=run_step, args=(True,))
    t2.start()
    release.set()
    t1.join(timeout=5.0)
    t2.join(timeout=5.0)

    # Assert
    assert step_errors == []
    assert cancelled["status"] == "cancelled"
    final = mgr.get(exp_id)
    assert final["status"] == "cancelled"
    assert final["truth"] is None
    assert final["records"] == []
    assert closed["flag"] is True


def test_experiment_two_concurrent_steps_serialize_without_generator_error():
    # Arrange: hai lệnh step() đồng thời trên cùng session phải tuần tự hoá qua lock riêng
    import math
    import threading

    from office3d.web.experiment import ExperimentManager, ExperimentRunner

    entered = threading.Event()
    release = threading.Event()
    errors: list[BaseException] = []

    class _TwoStepBlockingAligner:
        def __init__(self, method: str, *, seed: int, step_deg: float):
            pass

        def steps(self, points):
            entered.set()
            release.wait(timeout=5.0)
            yield {"k": 1, "theta_rad": math.radians(10.0), "cost": 0.4, "done": False}
            yield {"k": 2, "theta_rad": math.radians(0.0), "cost": 0.01, "done": True}

    runner = ExperimentRunner(
        aligner_factory=_TwoStepBlockingAligner,
        case_provider=_stub_case_provider(rotation_deg=0.0),
    )
    mgr = ExperimentManager(runner)
    exp_id = mgr.create(
        {
            "mode": "step",
            "config": {
                "version": 1,
                "preset": "P01",
                "n": 3000,
                "seed": 42,
                "a": "A1",
                "b": "B1",
                "step_deg": 1.0,
                "epsilon_m": 0.001,
                "max_iter": 50,
            },
        }
    )["id"]

    def call_step():
        try:
            mgr.step(exp_id)
        except BaseException as exc:
            errors.append(exc)

    # Act
    t1 = threading.Thread(target=call_step)
    t1.start()
    assert entered.wait(timeout=5.0)
    t2 = threading.Thread(target=call_step)
    t2.start()
    release.set()
    t1.join(timeout=5.0)
    t2.join(timeout=5.0)

    # Assert
    assert errors == []
    state = mgr.get(exp_id)
    assert state["status"] == "running_b"
    assert [s["k"] for s in state["session"]["history_a"]] == [1, 2]


def test_experiment_compare_overlay_polygons_match_translated_rotated_frames():
    # Arrange: regression test P1 — A1=27°, A2=28.5° trên phòng đã tịnh tiến (2, -3, 0) m
    import math
    import threading

    import numpy as np

    from office3d.core import rotation_z
    from office3d.web.experiment import ExperimentManager, ExperimentRunner

    done_event = threading.Event()
    truth_deg = 27.0
    offset = np.array([2.0, -3.0, 0.0])

    def translated_rotated_case(preset: str, *, n: int, seed: int):
        pts = _make_rect_room_5x4(width=5.0, depth=4.0, height=2.8, spacing=0.05, seed=seed)
        pts = (pts + offset) @ rotation_z(math.radians(truth_deg)).T
        rng = np.random.default_rng(seed)
        idx = rng.choice(len(pts), size=min(n, len(pts)), replace=False)
        truth = {
            "width_m": 5.0,
            "depth_m": 4.0,
            "height_m": 2.8,
            "area_m2": 20.0,
            "rotation_deg": truth_deg,
        }
        return pts[idx], truth

    class _AngleAligner:
        def __init__(self, method: str, *, seed: int, step_deg: float):
            self.angle_deg = 27.0 if method == "A1" else 28.5

        def steps(self, points):
            yield {"k": 1, "theta_rad": math.radians(self.angle_deg), "cost": 0.05, "done": True}

    class _DoneObserver:
        def __init__(self):
            self.count = 0

        def on_event(self, event: dict):
            if event.get("subsystem") == "session" and event.get("event") == "completed":
                self.count += 1
                if self.count == 4:
                    done_event.set()

    runner = ExperimentRunner(
        aligner_factory=_AngleAligner,
        case_provider=translated_rotated_case,
        observers=[_DoneObserver()],
    )
    mgr = ExperimentManager(runner)
    exp_id = mgr.create(
        {
            "mode": "compare",
            "config": {
                "version": 1,
                "preset": "P03",
                "n": 4000,
                "seed": 42,
                "a": "A1",
                "b": "B1",
                "step_deg": 1.0,
                "epsilon_m": 0.001,
                "max_iter": 50,
            },
        }
    )["id"]

    # Act: chờ đồng bộ qua Event; lấy lại state sau khi worker ghi xong trạng thái cuối
    assert done_event.wait(timeout=10.0)
    state = mgr.get(exp_id)
    while state["status"] == "running":
        threading.Event().wait(0.01)
        state = mgr.get(exp_id)

    # Assert: frame chuẩn là theta của A1 (27°); polygon A2 lệch đúng +1.5° và không lệch tâm
    assert state["status"] == "completed"
    assert state["preview_frame_theta_rad"] == pytest.approx(math.radians(27.0), abs=1e-9)
    by_pair = {f"{r['a']}{r['b']}": r for r in state["records"]}
    assert by_pair["A1B1"]["angle_error_deg"] == pytest.approx(0.0, abs=1e-6)
    assert by_pair["A2B1"]["angle_error_deg"] == pytest.approx(1.5, abs=1e-6)

    p1 = np.asarray(by_pair["A1B1"]["overlay_polygon_xy"], dtype=np.float64)
    p2 = np.asarray(by_pair["A2B1"]["overlay_polygon_xy"], dtype=np.float64)
    assert p1.shape == (4, 2) and p2.shape == (4, 2)
    # Cạnh dưới A1 song song trục X (0°); cạnh dưới A2 nghiêng +1.5° trong hệ hiển thị A1
    v1 = p1[1] - p1[0]
    v2 = p2[1] - p2[0]
    ang1 = math.degrees(math.atan2(v1[1], v1[0]))
    ang2 = math.degrees(math.atan2(v2[1], v2[0]))
    assert ang1 == pytest.approx(0.0, abs=1e-4)
    assert ang2 == pytest.approx(1.5, abs=1e-4)
    # Tâm polygon khớp vị trí phòng sau khi đã tịnh tiến (4.5, -1.0)
    np.testing.assert_allclose(p1.mean(axis=0), [4.5, -1.0], atol=0.05)
    np.testing.assert_allclose(p2.mean(axis=0), p1.mean(axis=0), atol=0.08)
    # Kiểm chứng metrics gốc KHÔNG bị sửa bởi phép chiếu polygon hiển thị
    assert by_pair["A1B1"]["bounds_m"][0] == pytest.approx(2.0, abs=0.02)
    assert by_pair["A1B1"]["bounds_m"][2] == pytest.approx(-3.0, abs=0.02)


def test_experiment_step_snapshot_revision_prevents_stale_overwrite():
    # Arrange: tái hiện đúng race publication khi Observer bước 1 bị giữ lại,
    # bước 2 chạy xong trước và công bố running_b, sau đó bước 1 mới thoát Observer.
    import math
    import threading

    from office3d.web.experiment import ExperimentManager, ExperimentRunner

    obs1_entered = threading.Event()
    obs1_release = threading.Event()
    step1_errors: list[BaseException] = []

    class _DelayedFirstStepObserver:
        def on_event(self, event: dict) -> None:
            if (
                event.get("subsystem") == "A"
                and event.get("event") == "step"
                and event["step"]["k"] == 1
            ):
                obs1_entered.set()
                obs1_release.wait(timeout=5.0)

    class _TwoStepAligner:
        def __init__(self, method: str, *, seed: int, step_deg: float):
            pass

        def steps(self, points):
            yield {"k": 1, "theta_rad": math.radians(10.0), "cost": 0.4, "done": False}
            yield {"k": 2, "theta_rad": math.radians(0.0), "cost": 0.01, "done": True}

    runner = ExperimentRunner(
        aligner_factory=_TwoStepAligner,
        case_provider=_stub_case_provider(rotation_deg=0.0),
        observers=[_DelayedFirstStepObserver()],
    )
    mgr = ExperimentManager(runner)
    exp_id = mgr.create(
        {
            "mode": "step",
            "config": {
                "version": 1,
                "preset": "P01",
                "n": 3000,
                "seed": 42,
                "a": "A1",
                "b": "B1",
                "step_deg": 1.0,
                "epsilon_m": 0.001,
                "max_iter": 50,
            },
        }
    )["id"]

    def call_step1():
        try:
            mgr.step(exp_id)
        except BaseException as exc:
            step1_errors.append(exc)

    # Act
    t1 = threading.Thread(target=call_step1)
    t1.start()
    # Đợi chắc chắn step 1 đã nhả _op_lock và đang đứng trong Observer.
    assert obs1_entered.wait(timeout=5.0)
    # Step 2 phải chạy xong trước và công bố running_b (Observer không chặn k=2).
    after_step2 = mgr.step(exp_id)
    assert after_step2["status"] == "running_b"
    assert len(after_step2["session"]["history_a"]) == 2
    # Giờ thả step 1 ra — snapshot cũ (running_a) không được ghi đè running_b.
    obs1_release.set()
    t1.join(timeout=5.0)

    # Assert
    assert step1_errors == []
    final = mgr.get(exp_id)
    assert final["status"] == "running_b"
    assert len(final["session"]["history_a"]) == 2
    assert [s["k"] for s in final["session"]["history_a"]] == [1, 2]


def test_experiment_cancel_after_completed_step_is_idempotent_and_preserves_csv():
    # Arrange: phiên step chạy đến completed, sau đó cancel nhiều lần không được xóa kết quả
    from office3d.web.experiment import ExperimentManager, ExperimentRunner

    runner = ExperimentRunner(
        aligner_factory=lambda method, *, seed, step_deg: _StubAligner(
            method, seed=seed, step_deg=step_deg, truth_deg=27.0
        ),
        case_provider=_stub_case_provider(rotation_deg=27.0),
    )
    mgr = ExperimentManager(runner)
    exp_id = mgr.create(
        {
            "mode": "step",
            "config": {
                "version": 1,
                "preset": "P02",
                "n": 3000,
                "seed": 42,
                "a": "A1",
                "b": "B1",
                "step_deg": 1.0,
                "epsilon_m": 0.001,
                "max_iter": 50,
            },
        }
    )["id"]
    for _ in range(3):
        mgr.step(exp_id)
    before = mgr.get(exp_id)
    csv_before = mgr.csv(exp_id)
    assert before["status"] == "completed" and len(before["records"]) == 1

    # Act: gọi cancel hai lần liên tiếp
    after_1 = mgr.cancel(exp_id)
    after_2 = mgr.cancel(exp_id)
    csv_after = mgr.csv(exp_id)

    # Assert
    assert after_1 == before
    assert after_2 == before
    assert after_1["status"] == "completed"
    assert after_1["session"]["state"] == "completed"
    assert len(after_1["records"]) == 1
    assert after_1["truth"] == before["truth"]
    assert csv_after == csv_before


def test_experiment_cancel_after_not_converged_and_failed_preserves_state():
    # Arrange 1: B2 không hội tụ khi max_iter=1 trên dữ liệu có ngoại lai
    from office3d.web.experiment import ExperimentManager, ExperimentRunner

    runner_nc = ExperimentRunner(
        aligner_factory=lambda method, *, seed, step_deg: _StubAligner(
            method, seed=seed, step_deg=step_deg, truth_deg=0.0
        ),
        case_provider=_stub_case_provider(),
    )
    mgr_nc = ExperimentManager(runner_nc)
    exp_nc = mgr_nc.create(
        {
            "mode": "step",
            "config": {
                "version": 1,
                "preset": "P05",
                "n": 3000,
                "seed": 7,
                "a": "A1",
                "b": "B2",
                "step_deg": 1.0,
                "epsilon_m": 1e-9,
                "max_iter": 1,
            },
        }
    )["id"]
    for _ in range(3):
        mgr_nc.step(exp_nc)
    before_nc = mgr_nc.get(exp_nc)
    csv_nc_before = mgr_nc.csv(exp_nc)
    assert before_nc["status"] == "not_converged" and len(before_nc["records"]) == 1

    # Arrange 2: phiên failed khi iterator ném ValueError
    class _FailingAligner:
        def __init__(self, method: str, *, seed: int, step_deg: float):
            pass

        def steps(self, points):
            raise ValueError("Lỗi giả lập trong aligner.")
            yield  # pragma: no cover

    mgr_fail = ExperimentManager(
        ExperimentRunner(
            aligner_factory=_FailingAligner,
            case_provider=_stub_case_provider(),
        )
    )
    exp_fail = mgr_fail.create(
        {
            "mode": "step",
            "config": {
                "version": 1,
                "preset": "P01",
                "n": 3000,
                "seed": 42,
                "a": "A1",
                "b": "B1",
                "step_deg": 1.0,
                "epsilon_m": 0.001,
                "max_iter": 50,
            },
        }
    )["id"]
    mgr_fail.step(exp_fail)
    before_fail = mgr_fail.get(exp_fail)
    assert before_fail["status"] == "failed" and "Lỗi giả lập" in (before_fail["error"] or "")

    # Act
    after_nc = mgr_nc.cancel(exp_nc)
    after_fail_1 = mgr_fail.cancel(exp_fail)
    after_fail_2 = mgr_fail.cancel(exp_fail)

    # Assert
    assert after_nc == before_nc
    assert mgr_nc.csv(exp_nc) == csv_nc_before
    assert after_fail_1 == before_fail
    assert after_fail_2 == before_fail
    assert after_fail_1["error"] == before_fail["error"]


def test_experiment_cancel_after_compare_and_run_completed_preserves_records_and_csv():
    # Arrange
    import threading

    from office3d.web.experiment import ExperimentManager, ExperimentRunner

    compare_done = threading.Event()
    run_done = threading.Event()

    class _CountObserver:
        def __init__(self, target: int, ev: threading.Event):
            self.target = target
            self.ev = ev
            self.n = 0

        def on_event(self, event: dict) -> None:
            if event.get("subsystem") == "session" and event.get("event") == "completed":
                self.n += 1
                if self.n >= self.target:
                    self.ev.set()

    cfg = {
        "version": 1,
        "preset": "P02",
        "n": 3000,
        "seed": 42,
        "a": "A1",
        "b": "B1",
        "step_deg": 1.0,
        "epsilon_m": 0.001,
        "max_iter": 50,
    }
    mgr_cmp = ExperimentManager(
        ExperimentRunner(
            aligner_factory=lambda method, *, seed, step_deg: _StubAligner(
                method, seed=seed, step_deg=step_deg, truth_deg=27.0
            ),
            case_provider=_stub_case_provider(rotation_deg=27.0),
            observers=[_CountObserver(4, compare_done)],
        )
    )
    mgr_run = ExperimentManager(
        ExperimentRunner(
            aligner_factory=lambda method, *, seed, step_deg: _StubAligner(
                method, seed=seed, step_deg=step_deg, truth_deg=27.0
            ),
            case_provider=_stub_case_provider(rotation_deg=27.0),
            observers=[_CountObserver(1, run_done)],
        )
    )

    exp_cmp = mgr_cmp.create({"mode": "compare", "config": cfg})["id"]
    exp_run = mgr_run.create({"mode": "run", "config": cfg})["id"]
    assert compare_done.wait(timeout=10.0)
    assert run_done.wait(timeout=10.0)
    while mgr_cmp.get(exp_cmp)["status"] == "running":
        threading.Event().wait(0.01)
    while mgr_run.get(exp_run)["status"] == "running":
        threading.Event().wait(0.01)

    cmp_before = mgr_cmp.get(exp_cmp)
    cmp_csv_before = mgr_cmp.csv(exp_cmp)
    run_before = mgr_run.get(exp_run)
    run_csv_before = mgr_run.csv(exp_run)
    assert cmp_before["status"] == "completed" and len(cmp_before["records"]) == 4
    assert run_before["status"] == "completed" and len(run_before["records"]) == 1

    # Act: cancel nhiều lần sau khi đã hoàn tất
    cmp_after_1 = mgr_cmp.cancel(exp_cmp)
    cmp_after_2 = mgr_cmp.cancel(exp_cmp)
    run_after_1 = mgr_run.cancel(exp_run)
    run_after_2 = mgr_run.cancel(exp_run)

    # Assert
    assert cmp_after_1 == cmp_before and cmp_after_2 == cmp_before
    assert mgr_cmp.csv(exp_cmp) == cmp_csv_before
    assert run_after_1 == run_before and run_after_2 == run_before
    assert mgr_run.csv(exp_run) == run_csv_before


def test_experiment_cancel_concurrent_with_finalize_is_consistent():
    # Arrange: hai tình huống đồng thời bằng threading.Event (không sleep):
    # (A) cancel đến khi metric.compute() đang chạy -> cả entry lẫn session đều cancelled.
    # (B) cancel đến ngay sau _finalize() (khi Observer completed đang chạy) -> giữ completed.
    import threading

    from office3d.web.experiment import (
        ErrorMetric,
        ExperimentManager,
        ExperimentRunner,
        default_metrics,
    )

    # --- Tình huống A: cancel trong lúc metric.compute() của _finalize() đang chạy ---
    metric_entered = threading.Event()
    metric_release = threading.Event()

    class _BlockingMetric(ErrorMetric):
        name = "blocking_probe"

        def compute(self, result: dict, truth: dict) -> dict:
            metric_entered.set()
            metric_release.wait(timeout=5.0)
            return {"probe": 1.0}

    mgr_a = ExperimentManager(
        ExperimentRunner(
            aligner_factory=lambda method, *, seed, step_deg: _StubAligner(
                method, seed=seed, step_deg=step_deg, truth_deg=0.0
            ),
            case_provider=_stub_case_provider(),
            metrics=[*default_metrics(), _BlockingMetric()],
        )
    )
    cfg = {
        "version": 1,
        "preset": "P01",
        "n": 3000,
        "seed": 42,
        "a": "A1",
        "b": "B1",
        "step_deg": 1.0,
        "epsilon_m": 0.001,
        "max_iter": 50,
    }
    exp_a = mgr_a.create({"mode": "step", "config": cfg})["id"]
    mgr_a.step(exp_a)
    mgr_a.step(exp_a)
    err_a: list[BaseException] = []

    def final_step_a():
        try:
            mgr_a.step(exp_a)
        except BaseException as exc:
            err_a.append(exc)

    ta = threading.Thread(target=final_step_a)
    ta.start()
    assert metric_entered.wait(timeout=5.0)
    res_cancel_a = mgr_a.cancel(exp_a)
    metric_release.set()
    ta.join(timeout=5.0)

    assert err_a == []
    final_a = mgr_a.get(exp_a)
    assert res_cancel_a["status"] == "cancelled"
    assert final_a["status"] == "cancelled"
    assert final_a["session"]["state"] == "cancelled"
    assert final_a["records"] == [] and final_a["truth"] is None

    # --- Tình huống B: cancel đến ngay sau _finalize() khi Observer completed đang giữ luồng ---
    obs_entered = threading.Event()
    obs_release = threading.Event()

    class _BlockingCompletedObserver:
        def on_event(self, event: dict) -> None:
            if event.get("subsystem") == "session" and event.get("event") == "completed":
                obs_entered.set()
                obs_release.wait(timeout=5.0)

    mgr_b = ExperimentManager(
        ExperimentRunner(
            aligner_factory=lambda method, *, seed, step_deg: _StubAligner(
                method, seed=seed, step_deg=step_deg, truth_deg=0.0
            ),
            case_provider=_stub_case_provider(),
            observers=[_BlockingCompletedObserver()],
        )
    )
    exp_b = mgr_b.create({"mode": "step", "config": cfg})["id"]
    mgr_b.step(exp_b)
    mgr_b.step(exp_b)
    err_b: list[BaseException] = []

    def final_step_b():
        try:
            mgr_b.step(exp_b)
        except BaseException as exc:
            err_b.append(exc)

    tb = threading.Thread(target=final_step_b)
    tb.start()
    assert obs_entered.wait(timeout=5.0)
    res_cancel_b = mgr_b.cancel(exp_b)
    obs_release.set()
    tb.join(timeout=5.0)

    assert err_b == []
    final_b = mgr_b.get(exp_b)
    assert res_cancel_b["status"] == "completed"
    assert final_b["status"] == "completed"
    assert final_b["session"]["state"] == "completed"
    assert len(final_b["records"]) == 1
    assert final_b["truth"] is not None


def test_health_and_demo_job_return_valid_layout_and_artifacts(tmp_path):
    app = WebApplication(tmp_path / "data")

    status, health = app.request_json("GET", "/api/health")
    assert status == 200
    assert health == {"ok": True, "service": "office3d-web", "gpu_local": False}

    status, created = app.request_json("POST", "/api/jobs", b'{"demo":true}', "application/json")
    assert status == 201
    assert created["status"] == "completed"
    assert created["mode"] == "demo"
    assert created["layout_url"] == f"/api/jobs/{created['id']}/layout"
    assert created["artifact_urls"]["layout.json"].endswith("/files/layout.json")
    assert created["stages"][-1]["state"] == "done"

    layout_status, layout = app.request_json("GET", created["layout_url"])
    assert layout_status == 200
    assert layout["version"] == "0.1"
    assert layout["units"] == "meter"
    assert layout["up_axis"] == "z"
    assert {"layout.json", "floorplan.svg", "floorplan.png", "scene.glb"} <= set(
        created["artifacts"]
    )
    assert app.store.get(created["id"])["status"] == "completed"
    assert (tmp_path / "data" / "jobs.sqlite3").is_file()


def test_image_video_upload_is_safe_and_requires_gpu(tmp_path):
    app = WebApplication(tmp_path / "data")
    body = multipart([("../../../../evil.mp4", b"video-bytes")])

    status, job = app.request_json(
        "POST",
        "/api/jobs",
        body,
        "multipart/form-data; boundary=unit-test-boundary",
    )
    assert status == 201
    assert job["status"] == "requires_gpu"
    assert job["mode"] == "gpu_input"
    assert "layout_url" not in job
    assert job["artifacts"] == []
    assert "Colab" in job["message"] and "Kaggle" in job["message"]
    assert job["stages"][1]["state"] == "requires_gpu"
    assert job["files"][0]["original_name"] == "evil.mp4"
    assert job["files"][0]["stored_name"] == "evil.mp4"
    assert job["files"][0]["kind"] == "video"
    assert job["files"][0]["size_bytes"] == len(b"video-bytes")
    payload, content_type = app.read_artifact(job["id"], "evil.mp4")
    assert payload == b"video-bytes"
    assert content_type == "video/mp4"
    assert not (tmp_path / "evil.mp4").exists()
    status, payload, content_type = app.artifact_response(f"/api/jobs/{job['id']}/files/evil.mp4")
    assert status == 200 and payload == b"video-bytes" and content_type == "video/mp4"
    status, _, _ = app.artifact_response(f"/api/jobs/{job['id']}/files/../evil.mp4")
    assert status == 404


def test_unknown_extension_and_oversized_file_are_rejected(tmp_path):
    app = WebApplication(tmp_path / "data", max_upload_bytes=4)
    with pytest.raises(ValueError, match="định dạng chưa hỗ trợ"):
        app.create_upload([("notes.txt", b"text")])
    with pytest.raises(ValueError, match="vượt giới hạn"):
        app.create_upload([("photo.png", b"12345")])


def test_multipart_parser_returns_all_named_files():
    body = multipart([("frame 1.jpg", b"image-one"), ("frame-2.png", b"image-two")])
    files = _parse_multipart(body, "multipart/form-data; boundary=unit-test-boundary")
    assert files == [("frame 1.jpg", b"image-one"), ("frame-2.png", b"image-two")]


def test_metric_ply_runs_layout_pipeline_and_exports_files(tmp_path):
    cloud, _ = make_synthetic_room(SyntheticRoomSpec(seed=4))
    source = tmp_path / "input.ply"
    cloud.save(source)
    app = WebApplication(tmp_path / "data")

    job = app.create_upload([("room.ply", source.read_bytes())])

    assert job["status"] == "completed"
    assert job["mode"] == "ply"
    assert {"layout.json", "floorplan.svg", "floorplan.png", "scene.glb"} <= set(job["artifacts"])
    result = load_scene(app.store.job_dir(job["id"]) / "layout.json")
    assert result.room.height == pytest.approx(2.7, abs=0.03)
    layout_status, layout = app.request_json("GET", f"/api/jobs/{job['id']}/layout")
    assert layout_status == 200
    assert json.loads(json.dumps(layout))["version"] == "0.1"
    assert (app.store.job_dir(job["id"]) / "scene.glb").stat().st_size > 0


def test_static_root_falls_back_to_editor_index(tmp_path):
    static_dir = tmp_path / "dist"
    static_dir.mkdir()
    (static_dir / "index.html").write_text("<main>Office3D</main>", encoding="utf-8")
    app = WebApplication(tmp_path / "data", static_dir=static_dir)
    assert app.static_file("/").read_text(encoding="utf-8") == "<main>Office3D</main>"
    assert app.static_file("/../../etc/passwd") is None


def test_result_zip_only_imports_geometry_and_rebuilds_drawings(tmp_path):
    import io
    import zipfile

    app = WebApplication(tmp_path)
    _, truth = make_synthetic_room()
    payload = io.BytesIO()
    with zipfile.ZipFile(payload, "w") as archive:
        archive.writestr("layout.json", json.dumps(truth.to_dict()))
        archive.writestr("floorplan.svg", b"wrong picture")
        archive.writestr("../escaped.txt", b"outside")
    job = app.create_upload([("room_plan.zip", payload.getvalue())])
    assert job["mode"] == "notebook"
    assert job["status"] == "completed"
    assert b"<svg" in app.read_artifact(job["id"], "floorplan.svg")[0]
    assert not list(tmp_path.rglob("escaped.txt"))
    assert json.loads(app.read_artifact(job["id"], "layout.json")[0]) == truth.to_dict()


def test_sources_are_preserved_and_mixed_jobs_rejected(tmp_path):
    import io
    import zipfile

    app = WebApplication(tmp_path)
    files = [("a_2.png", b"A"), ("a.png", b"B"), ("a.png", b"C")]
    job = app.create_upload(files)
    assert job["status"] == "requires_gpu"
    status, data, _ = app.artifact_response(job["input_url"])
    assert status == 200
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        assert {archive.read(name) for name in archive.namelist()} == {b"A", b"B", b"C"}
    with pytest.raises(ValueError, match="một video"):
        app.create_upload([("raw.mp4", b""), ("results.json", b"")])
    _, scene = make_synthetic_room()
    raw = json.dumps(scene.to_dict()).encode()
    job = app.create_upload([("layout.json", raw)])
    assert app.read_artifact(job["id"], job["files"][0]["stored_name"])[0] == raw
    assert {"floorplan.svg", "floorplan.png", "scene.glb"} <= set(job["artifacts"])


def test_rotated_metric_ply_preserves_input_and_dimensions(tmp_path):
    from office3d.core import Similarity, rotation_z

    app = WebApplication(tmp_path / "web")
    cloud, truth = make_synthetic_room()
    source = tmp_path / "points_metric.ply"
    cloud.transformed(Similarity(rotation=rotation_z(0.37))).save(source)
    job = app.create_upload([(source.name, source.read_bytes())])
    assert job["status"] == "completed"
    original = app.read_artifact(job["id"], job["files"][0]["stored_name"])[0]
    assert original == source.read_bytes()
    layout = load_scene(app.store.job_dir(job["id"]) / "layout.json")
    assert layout.room.area == pytest.approx(truth.room.area, rel=0.01)


def test_mismatched_wall_and_floor_cannot_be_exported(tmp_path):
    app = WebApplication(tmp_path)
    _, scene = make_synthetic_room()
    data = scene.to_dict()
    data["room"]["walls"][0]["end"][0] += 0.1
    job = app.create_upload([("layout.json", json.dumps(data).encode())])
    assert job["status"] == "failed"
    assert "đường bao" in job["message"]
    assert not job["artifacts"]


def test_uploaded_scan_stays_aligned_with_floor_and_keeps_distinct_inputs(tmp_path):
    import numpy as np
    import trimesh

    from office3d.core import PointCloud
    from office3d.export import Z_UP_TO_Y_UP

    app = WebApplication(tmp_path / "demo")
    for width in (5.2, 6.7):
        cloud, _ = make_synthetic_room(SyntheticRoomSpec(width=width, seed=42))
        source = tmp_path / "office.ply"
        cloud.save(source)
        job = app.create_upload([(source.name, source.read_bytes())])
        assert job["status"] == "completed"
        assert {"scan.glb", "section.svg"} <= set(job["artifacts"])
        root = app.store.job_dir(job["id"])
        room = load_scene(root / "layout.json").room
        assert len(room.walls) == 4
        assert max(room.dimensions()) == pytest.approx(width, abs=0.05)
        aligned = PointCloud.load(root / "points_metric.ply")
        points = trimesh.load(root / "scan.glb", force="scene").geometry["scan"]
        expected = trimesh.transform_points(aligned.points, Z_UP_TO_Y_UP)
        assert len(points.vertices) == len(cloud)
        np.testing.assert_allclose(points.vertices, expected, atol=1e-5)
        assert len(points.colors) == len(cloud)
        assert b'data-cut-height-m="1.45"' in app.read_artifact(job["id"], "section.svg")[0]
        # Mở riêng JSON không được gắn nhầm điểm từ phiên khác.
        saved = app.create_upload([("layout.json", (root / "layout.json").read_bytes())])
        assert {"scan.glb", "section.svg"}.isdisjoint(saved["artifacts"])


def test_batch_requires_opt_in_and_only_one_to_three_ply(tmp_path):
    app = WebApplication(tmp_path)
    ply = ("input.ply", b"ply\n")
    with pytest.raises(ValueError, match="kaggle"):
        app.create_batch([ply], "z", "kaggle")
    for files in [[], [ply] * 4, [ply, ("x.mp4", b"video")], [("bad.ply", b"json")]]:
        with pytest.raises(ValueError):
            app.create_batch(files, "z", "local")
    with pytest.raises(ValueError):
        app.create_batch([ply], "unknown", "local")
    assert not list((tmp_path / "jobs").iterdir())


def test_private_cpu_batch_roundtrip(tmp_path, monkeypatch):
    from pathlib import Path

    from office3d.web import kaggle_batch, kaggle_worker

    app = WebApplication(tmp_path / "web", kaggle=True)
    wheel = tmp_path / "office3d-test.whl"
    wheel.write_bytes(b"test")
    monkeypatch.setattr(kaggle_batch, "WHEEL", wheel)
    monkeypatch.setattr("shutil.which", lambda name: name)
    cloud, truth = make_synthetic_room(SyntheticRoomSpec(seed=4))
    source = tmp_path / "room.ply"
    cloud.save(source)
    payload = source.read_bytes()
    # Giả lập duy nhất giao tiếp CLI. Dựng phòng bằng đúng mã chạy trên Kaggle.
    dataset = None
    waiting = iter(["pending", "ready"])
    running = iter(["QUEUED", "RUNNING", "COMPLETE"])
    calls = []

    def cli(kind, action, *args):
        nonlocal dataset
        calls.append((kind, action))
        if action == "status":
            if kind == "datasets":
                return next(waiting)
            return f'kernel has status "KernelWorkerStatus.{next(running)}"'
        folder = Path(args[args.index("-p") + 1])
        if action == "init":
            (folder / "dataset-metadata.json").write_text('{"id":"tester/INSERT_SLUG_HERE"}')
        elif action == "create":
            dataset = folder
            assert "--public" not in args and "-u" not in args
            assert json.loads((folder / "dataset-metadata.json").read_text())["isPrivate"]
            assert (folder / "room-0.ply").read_bytes() == payload
            assert json.loads((folder / "batch.json").read_text()) == {"count": 3, "up": "z"}
        elif action == "push":
            meta = json.loads((folder / "kernel-metadata.json").read_text())
            assert meta["is_private"] and not meta["enable_gpu"]
            assert meta["dataset_sources"] == [meta["id"].replace("-rooms-", "-input-")]
            return "Kernel version 1 successfully pushed."
        elif action == "output":
            kaggle_worker.render_batch(dataset, folder / "rooms.zip")
        return ""

    monkeypatch.setattr(kaggle_batch, "_cli", cli)
    monkeypatch.setattr(kaggle_batch.time, "sleep", lambda _: None)
    status, batch = app.request_json(
        "POST",
        "/api/ply-batches?engine=kaggle&up=z",
        multipart([("../a.ply", payload), ("bad.ply", b"ply\n"), ("a.ply", payload)]),
        "multipart/form-data; boundary=unit-test-boundary",
    )
    assert status == 202 and len(set(batch["ids"])) == 3
    assert app._batch_lock.acquire(timeout=45)
    app._batch_lock.release()
    jobs = [app.get_job(key) for key in batch["ids"]]
    assert [job["status"] for job in jobs] == ["completed", "failed", "completed"]
    assert not jobs[1]["artifacts"]
    for job in (jobs[0], jobs[2]):
        assert job["mode"] == "ply_kaggle"
        assert {"section.svg", "scan.glb", "floorplan.png", "scene.glb"} <= set(job["artifacts"])
        scene = load_scene(app.store.job_dir(job["id"]) / "layout.json")
        assert scene.room.area == pytest.approx(truth.room.area, rel=0.01)
    assert calls.count(("kernels", "push")) == 1
    assert calls.count(("datasets", "create")) == 1


def test_kaggle_does_not_publish_another_rooms_results(tmp_path):
    from zipfile import ZipFile

    from office3d.web.kaggle_batch import _receive

    source = tmp_path / "in.ply"
    source.write_bytes(b"ply\n")
    with ZipFile(tmp_path / "rooms.zip", "w") as archive:
        archive.writestr("0/sha256", "0" * 64)
        archive.writestr("0/layout.json", "{}")
        archive.writestr("../outside", b"bad")
        with pytest.raises(ValueError, match="Sai mã"):
            _receive(archive, 0, source, ("layout.json",))
    assert not (tmp_path / "layout.json").exists()
    assert not (tmp_path.parent / "outside").exists()


def test_kaggle_retries_status_without_creating_another_dataset(monkeypatch):
    from office3d.web import kaggle_batch

    calls = []

    def cli(*args):
        calls.append(args)
        if len(calls) == 1:
            raise kaggle_batch.KaggleDenied("Chưa đồng bộ quyền")
        return "ready"

    monkeypatch.setattr(kaggle_batch, "_cli", cli)
    monkeypatch.setattr(kaggle_batch.time, "sleep", lambda _: None)
    kaggle_batch._wait("tester/office", "datasets", lambda _: None)
    assert calls == [("datasets", "status", "tester/office")] * 2


def test_kaggle_failure_never_substitutes_sample_or_local_job(tmp_path, monkeypatch):
    from office3d.web import kaggle_batch

    app = WebApplication(tmp_path, kaggle=True)
    monkeypatch.setattr("shutil.which", lambda name: name)
    monkeypatch.setattr(kaggle_batch, "WHEEL", tmp_path / "fake.whl")
    kaggle_batch.WHEEL.touch()

    def fail(*args):
        raise kaggle_batch.KaggleError("Không truy cập được Kaggle.")

    monkeypatch.setattr(kaggle_batch, "run_batch", fail)
    result = app.create_batch([("office_9.ply", b"ply\n")], "z", "kaggle")
    assert app._batch_lock.acquire(timeout=5)
    app._batch_lock.release()
    job = app.get_job(result["ids"][0])
    assert job["status"] == "failed"
    assert "Kaggle" in job["message"] and not job["artifacts"]


# --- Phân hệ A (Chu Đức Chính): Kiểm thử P0 & P1 căn trục phòng và 6 preset ---


class _StubWallEstimatorB1:
    """Stub phân hệ B1 (1 bước tất định) tuân thủ đúng hợp đồng make_wall_estimator."""

    def steps(self, aligned_points):
        import numpy as np

        from office3d.web.alignment import extract_wall_band_xy

        wall_xy = extract_wall_band_xy(aligned_points)
        xmin, xmax = np.quantile(wall_xy[:, 0], [0.02, 0.98])
        ymin, ymax = np.quantile(wall_xy[:, 1], [0.02, 0.98])
        yield {
            "k": 1,
            "bounds_m": [float(xmin), float(xmax), float(ymin), float(ymax)],
            "done": True,
            "delta_m": None,
        }


class _SpyIterativeWallEstimatorB2:
    """Spy/Mock phân hệ B2 lặp cập nhật trung vị 4 tường theo epsilon_m và max_iter."""

    def __init__(self, *, epsilon_m: float = 0.001, max_iter: int = 20):
        self.epsilon_m = epsilon_m
        self.max_iter = max_iter
        self.received_shapes: list[tuple[int, int]] = []

    def steps(self, aligned_points):
        import numpy as np

        from office3d.web.alignment import extract_wall_band_xy

        if self.max_iter <= 0:
            raise ValueError("max_iter phải dương để B2 hội tụ.")
        self.received_shapes.append(aligned_points.shape)
        wall_xy = extract_wall_band_xy(aligned_points)
        bounds = np.array(
            [
                np.quantile(wall_xy[:, 0], 0.05),
                np.quantile(wall_xy[:, 0], 0.95),
                np.quantile(wall_xy[:, 1], 0.05),
                np.quantile(wall_xy[:, 1], 0.95),
            ],
            dtype=float,
        )

        def _gen():
            nonlocal bounds
            for idx in range(1, self.max_iter + 1):
                d0 = np.abs(wall_xy[:, 0] - bounds[0])
                d1 = np.abs(wall_xy[:, 0] - bounds[1])
                d2 = np.abs(wall_xy[:, 1] - bounds[2])
                d3 = np.abs(wall_xy[:, 1] - bounds[3])
                nearest = np.argmin(np.column_stack([d0, d1, d2, d3]), axis=1)
                updated = bounds.copy()
                for side, axis in ((0, 0), (1, 0), (2, 1), (3, 1)):
                    pts_side = wall_xy[nearest == side, axis]
                    if len(pts_side) == 0:
                        raise ValueError("Cạnh tường không có điểm hỗ trợ.")
                    updated[side] = float(np.median(pts_side))
                delta = None if idx == 1 else float(np.max(np.abs(updated - bounds)))
                bounds = updated
                converged = delta is not None and delta <= self.epsilon_m
                if idx == self.max_iter and not converged:
                    raise ValueError("B2 không hội tụ trong giới hạn max_iter.")
                yield {
                    "k": idx,
                    "bounds_m": [float(v) for v in bounds],
                    "done": bool(converged),
                    "delta_m": delta,
                }
                if converged:
                    return

        return _gen()


def _run_ab_contract_harness(points, aligner, wall_estimator):
    """Harness kiểm tra hợp đồng thật xuyên suốt A -> B mà không phụ thuộc tệp của Hoàng."""
    import math

    import numpy as np

    from office3d.core import rotation_z

    a_steps = list(aligner.steps(points))
    assert len(a_steps) >= 1
    for idx, step in enumerate(a_steps, start=1):
        assert set(step) == {"k", "theta_rad", "cost", "done"}
        assert step["k"] == idx
        assert 0.0 <= step["theta_rad"] < (math.pi / 2.0)
        assert isinstance(step["cost"], float) and math.isfinite(step["cost"])
        assert step["done"] is (idx == len(a_steps))
        assert not any(isinstance(v, np.ndarray) for v in step.values())

    theta_rad = a_steps[-1]["theta_rad"]
    aligned = points.copy() @ rotation_z(-theta_rad).T

    b_steps = list(wall_estimator.steps(aligned))
    assert len(b_steps) >= 1
    for idx, step in enumerate(b_steps, start=1):
        assert set(step) == {"k", "bounds_m", "done", "delta_m"}
        assert step["k"] == idx
        assert len(step["bounds_m"]) == 4
        assert all(math.isfinite(v) for v in step["bounds_m"])
        assert step["done"] is (idx == len(b_steps))
        if step["delta_m"] is not None:
            assert math.isfinite(step["delta_m"]) and step["delta_m"] >= 0.0

    xmin, xmax, ymin, ymax = b_steps[-1]["bounds_m"]
    sides = sorted([xmax - xmin, ymax - ymin])
    return {
        "theta_rad": theta_rad,
        "a_iterations": len(a_steps),
        "b_iterations": len(b_steps),
        "sides_m": sides,
        "area_m2": sides[0] * sides[1],
    }


def test_chinh_tc01_make_case_six_presets_variable_n_and_no_duplicates():
    import numpy as np

    from office3d.web.presets import PresetConfigError, make_case

    # Arrange & Act: kiểm tra đủ P01..P06 ở nhiều cỡ mẫu N (5000 và 24000)
    for preset in ("P01", "P02", "P03", "P04", "P05", "P06"):
        pts, truth = make_case(preset, n=5_000, seed=42)
        # Assert
        assert pts.shape == (5_000, 3) and pts.dtype == np.float64
        assert np.isfinite(pts).all()
        assert {"width_m", "depth_m", "height_m", "area_m2", "rotation_deg"} <= set(truth)
        assert (truth["width_m"], truth["depth_m"], truth["height_m"]) == (5.0, 4.0, 2.8)
        assert truth["area_m2"] == 20.0
        # Đảm bảo lấy mẫu không hoàn lại (không nhân bản điểm để giả N lớn)
        assert len(np.unique(np.round(pts, 7), axis=0)) == 5_000

    large_pts, _ = make_case("P06", n=45_000, seed=42)
    assert large_pts.shape == (45_000, 3)
    assert len(np.unique(np.round(large_pts, 7), axis=0)) == 45_000

    with pytest.raises(PresetConfigError):
        make_case("P99", n=1_000, seed=42)
    with pytest.raises(PresetConfigError):
        make_case("P01", n=10, seed=42)


def test_chinh_tc02_aligner_steps_contract_and_input_immutability():
    import math

    import numpy as np

    from office3d.web.alignment import make_aligner
    from office3d.web.presets import make_case

    # Arrange
    points, _ = make_case("P02", n=8_000, seed=42)
    snapshot = points.copy()

    # Act & Assert
    for method in ("A1", "A2"):
        aligner = make_aligner(method, seed=42, step_deg=1.0)
        history = list(aligner.steps(points))
        assert len(history) >= 2
        assert [s["k"] for s in history] == list(range(1, len(history) + 1))
        assert all(not s["done"] for s in history[:-1]) and history[-1]["done"] is True
        assert all(0.0 <= s["theta_rad"] < math.pi / 2.0 for s in history)
        costs = [s["cost"] for s in history]
        assert all(math.isfinite(c) for c in costs)
        # Dãy cost tốt nhất không tăng qua các bước
        assert all(costs[i + 1] <= costs[i] + 1e-12 for i in range(len(costs) - 1))
        np.testing.assert_array_equal(points, snapshot)


def test_chinh_tc03_a1_and_a2_accuracy_on_p01_to_p06():
    from office3d.web.alignment import angle_error_deg, make_aligner
    from office3d.web.presets import make_case

    # Arrange, Act & Assert: kiểm chứng cả 6 preset P01..P06 ở N=20000, seed=42
    for preset in ("P01", "P02", "P03", "P04", "P05", "P06"):
        points, truth = make_case(preset, n=20_000, seed=42)
        for method in ("A1", "A2"):
            res = make_aligner(method, seed=42, step_deg=1.0).align(points)
            err_deg = angle_error_deg(res.theta_rad, truth["rotation_deg"])
            assert err_deg <= 1.0, f"{method} trượt ngưỡng hướng trên {preset}: {err_deg:.4f}°"


def test_chinh_tc04_rejects_invalid_configs_and_degenerate_clouds():
    import numpy as np

    from office3d.web.alignment import (
        AlignmentConfigError,
        AlignmentInputError,
        make_aligner,
    )

    # Arrange: kiểm tra tham số cấu hình sai
    with pytest.raises(AlignmentConfigError):
        make_aligner("A3", seed=42, step_deg=1.0)
    with pytest.raises(AlignmentConfigError):
        make_aligner("A1", seed=42, step_deg=0.0)
    with pytest.raises(AlignmentConfigError):
        make_aligner("A2", seed=True, step_deg=1.0)

    # Act & Assert: kiểm tra dữ liệu bệnh lý (rỗng, sai chiều, NaN/Inf, phẳng Z, thẳng hàng XY)
    aligner = make_aligner("A1", seed=42, step_deg=1.0)
    bad_clouds = [
        np.empty((0, 3), dtype=np.float64),
        np.ones((50, 2), dtype=np.float64),
        np.vstack([np.ones((40, 3)), [[np.nan, 0.0, 1.0]]]),
        np.vstack([np.ones((40, 3)), [[np.inf, 0.0, 1.0]]]),
        np.column_stack([np.linspace(0, 5, 80), np.linspace(0, 4, 80), np.zeros(80)]),
        np.column_stack([np.linspace(0, 5, 80), np.linspace(0, 5, 80), np.linspace(0, 2.8, 80)]),
    ]
    for bad in bad_clouds:
        with pytest.raises(AlignmentInputError):
            list(aligner.steps(bad))


def test_chinh_tc05_a2_fails_clearly_on_unsupported_isotropic_noise():
    import numpy as np

    from office3d.web.alignment import AlignmentConvergenceError, WallPairVotingAligner

    # Arrange: đám mây cầu/hộp đặc ngẫu nhiên đều không có mặt tường phẳng
    rng = np.random.default_rng(123)
    blob = rng.uniform([0.0, 0.0, 0.0], [5.0, 5.0, 2.8], size=(4_000, 3))
    aligner = WallPairVotingAligner(seed=42, step_deg=1.0, min_support_ratio=0.45)

    # Act & Assert
    with pytest.raises(AlignmentConvergenceError, match="điểm hỗ trợ"):
        list(aligner.steps(blob))


def test_chinh_tc06_harness_with_stub_b1_recovers_p02_dimensions_and_area():
    from office3d.web.alignment import angle_error_deg, make_aligner
    from office3d.web.presets import make_case

    # Arrange: kiểm thử A -> Stub B1 trên P02 xoay 27° (N=20000, seed=42)
    points, truth = make_case("P02", n=20_000, seed=42)
    stub_b1 = _StubWallEstimatorB1()

    # Act & Assert
    for method in ("A1", "A2"):
        out = _run_ab_contract_harness(points, make_aligner(method, seed=42, step_deg=1.0), stub_b1)
        assert angle_error_deg(out["theta_rad"], truth["rotation_deg"]) <= 1.0
        assert abs(out["sides_m"][0] - 4.0) / 4.0 <= 0.01
        assert abs(out["sides_m"][1] - 5.0) / 5.0 <= 0.01
        assert abs(out["area_m2"] - 20.0) / 20.0 <= 0.02


def test_chinh_tc07_harness_with_spy_b2_tracks_iterations_and_max_iter_error():
    from office3d.web.alignment import make_aligner
    from office3d.web.presets import make_case

    # Arrange: kiểm thử A -> Spy B2 nhiều vòng lặp và trường hợp max_iter=0 báo lỗi
    points, _ = make_case("P04", n=12_000, seed=42)
    spy_b2 = _SpyIterativeWallEstimatorB2(epsilon_m=0.001, max_iter=15)

    # Act
    out = _run_ab_contract_harness(points, make_aligner("A2", seed=42, step_deg=1.0), spy_b2)

    # Assert
    assert spy_b2.received_shapes == [(12_000, 3)]
    assert out["b_iterations"] >= 2
    assert abs(out["area_m2"] - 20.0) / 20.0 <= 0.02

    failing_b2 = _SpyIterativeWallEstimatorB2(epsilon_m=0.001, max_iter=0)
    with pytest.raises(ValueError, match="max_iter"):
        _run_ab_contract_harness(points, make_aligner("A1", seed=42, step_deg=1.0), failing_b2)


def test_chinh_tc08_invariant_translation_invariance_xy_and_z():
    import numpy as np

    from office3d.web.alignment import angle_error_rad, make_aligner
    from office3d.web.presets import make_case

    # Arrange: dịch chuyển đám mây đã xoay đi vector lớn không làm đổi hướng phòng
    base_pts, _ = make_case("P02", n=10_000, seed=7)
    shifted_pts = base_pts + np.array([37.5, -64.25, 11.2])

    # Act & Assert
    for method, tol_rad in (("A1", 1e-9), ("A2", 1e-3)):
        r_base = make_aligner(method, seed=7, step_deg=1.0).align(base_pts)
        r_shift = make_aligner(method, seed=7, step_deg=1.0).align(shifted_pts)
        assert angle_error_rad(r_base.theta_rad, r_shift.theta_rad) <= tol_rad


def test_chinh_tc09_invariant_quarter_turn_periodicity_mod_90():
    import math

    from office3d.core import rotation_z
    from office3d.web.alignment import angle_error_deg, make_aligner
    from office3d.web.presets import make_case

    # Arrange: cùng một phòng quay 19.4°, 109.4° (+90°) và 199.4° (+180°) có cùng hướng mod 90°
    clean_pts, _ = make_case("P01", n=10_000, seed=42)
    stub_b1 = _StubWallEstimatorB1()

    # Act & Assert
    for angle_deg in (19.4, 109.4, 199.4):
        rotated = clean_pts @ rotation_z(math.radians(angle_deg)).T
        for method in ("A1", "A2"):
            out = _run_ab_contract_harness(
                rotated, make_aligner(method, seed=42, step_deg=1.0), stub_b1
            )
            assert angle_error_deg(out["theta_rad"], 19.4) <= 0.5
            assert abs(out["sides_m"][0] - 4.0) <= 0.04
            assert abs(out["sides_m"][1] - 5.0) <= 0.04


def test_chinh_tc10_invariant_inverse_rotation_and_periodic_boundary_seam():
    import math

    from office3d.core import rotation_z
    from office3d.web.alignment import MaeWallDistanceMetric, angle_error_deg, make_aligner
    from office3d.web.presets import make_case

    # Arrange: kiểm tra sát mép chu kỳ 0° và 90° (0.25° và 89.75°) không bị lệch biên
    clean_pts, _ = make_case("P01", n=10_000, seed=42)
    metric = MaeWallDistanceMetric()

    # Act & Assert
    for seam_deg in (0.25, 89.75):
        rotated = clean_pts @ rotation_z(math.radians(seam_deg)).T
        for method in ("A1", "A2"):
            res = make_aligner(method, seed=42, step_deg=1.0).align(rotated)
            assert angle_error_deg(res.theta_rad, seam_deg) <= 0.5
            bounds = next(_StubWallEstimatorB1().steps(res.aligned_points))["bounds_m"]
            assert metric.score(res.aligned_points, bounds) <= 0.025


def test_chinh_tc11_a1_grid_step_study_4_2_1_05_and_seed_repeatability():
    import math

    from office3d.core import rotation_z
    from office3d.web.alignment import angle_error_deg, make_aligner
    from office3d.web.presets import make_case

    # Arrange: khảo sát lưới bước góc 4°, 2°, 1°, 0.5° trên nhóm góc lệch lưới để tránh trùng nút
    base_pts, _ = make_case("P01", n=8_000, seed=42)
    test_angles = (11.33, 23.67, 38.91, 64.18, 81.63)
    mean_errors: dict[float, float] = {}

    # Act
    for step_h in (4.0, 2.0, 1.0, 0.5):
        errs = []
        for ang in test_angles:
            rot = base_pts @ rotation_z(math.radians(ang)).T
            est = make_aligner("A1", seed=42, step_deg=step_h).align(rot)
            errs.append(angle_error_deg(est.theta_rad, ang))
        mean_errors[step_h] = sum(errs) / len(errs)

    # Assert: bước lưới mịn hơn cho sai số trung bình giảm rõ rệt; không ép bậc hội tụ giả tạo
    assert mean_errors[0.5] <= mean_errors[4.0]
    assert mean_errors[1.0] <= 0.30 and mean_errors[0.5] <= 0.15

    # Kiểm chứng tái lập số học 100% khi chạy lặp cùng cấu hình (preset, n, seed)
    p_a, _ = make_case("P05", n=10_000, seed=99)
    p_b, _ = make_case("P05", n=10_000, seed=99)
    r1 = list(make_aligner("A2", seed=99, step_deg=1.0).steps(p_a))
    r2 = list(make_aligner("A2", seed=99, step_deg=1.0).steps(p_b))
    assert r1 == r2


def test_chinh_tc12_ocp_register_known_axis_strategy_and_mae_metric():
    from office3d.web.alignment import (
        ALIGNER_REGISTRY,
        RoomAligner,
        make_aligner,
        normalize_theta_rad,
        register_aligner,
    )
    from office3d.web.presets import make_case

    # Arrange: minh hoạ bài thi Live OCP — thêm chiến lược trục đã biết mà không sửa Runner/Factory
    class _KnownAxisAligner(RoomAligner):
        method = "KNOWN_AXIS"

        def __init__(self, *, fixed_rad: float = 0.0):
            self.fixed_rad = normalize_theta_rad(fixed_rad)

        def steps(self, points):
            from office3d.web.alignment import extract_wall_band_xy

            _ = extract_wall_band_xy(points)
            yield {"k": 1, "theta_rad": self.fixed_rad, "cost": 0.0, "done": True}

    register_aligner("KNOWN_AXIS", lambda *, seed, step_deg: _KnownAxisAligner(fixed_rad=0.0))
    try:
        pts, _ = make_case("P01", n=4_000, seed=42)
        out = _run_ab_contract_harness(
            pts, make_aligner("KNOWN_AXIS", seed=42, step_deg=1.0), _StubWallEstimatorB1()
        )
        assert out["a_iterations"] == 1
        assert abs(out["area_m2"] - 20.0) <= 0.05
    finally:
        ALIGNER_REGISTRY.pop("KNOWN_AXIS", None)


def test_chinh_hoang_integration_4_pairs_x_6_presets_real_solvers(tmp_path):
    """Tích hợp thật A1/A2 + B1/B2 + ExperimentRunner trên cả 6 preset P01..P06 (không stub)."""
    import math

    from office3d.web.alignment import make_aligner
    from office3d.web.experiment import ExperimentManager, ExperimentRunner
    from office3d.web.presets import make_case
    from office3d.web.walls import make_wall_estimator

    app = WebApplication(tmp_path / "web_int", experiment_manager=ExperimentManager())
    status, caps = app.request_json("GET", "/api/experiments/capabilities")
    assert status == 200
    assert caps["available"] is True
    assert caps["missing"] == []

    runner = ExperimentRunner(
        aligner_factory=make_aligner,
        wall_factory=make_wall_estimator,
        case_provider=make_case,
    )
    expected_pairs = {("A1", "B1"), ("A1", "B2"), ("A2", "B1"), ("A2", "B2")}
    for preset in ("P01", "P02", "P03", "P04", "P05", "P06"):
        records = runner.compare_matrix(
            preset=preset, n=20_000, seed=42, step_deg=1.0, epsilon_m=0.001, max_iter=50
        )
        assert {(r["a"], r["b"]) for r in records} == expected_pairs
        for rec in records:
            assert rec["status"] == "completed", f"{preset} {rec['a']}{rec['b']} -> {rec}"
            for key in (
                "angle_error_deg",
                "edge_long_m",
                "edge_short_m",
                "max_edge_error_pct",
                "area_m2",
                "area_error_pct",
                "elapsed_ms",
            ):
                assert math.isfinite(rec[key]), f"{preset} {rec['a']}{rec['b']} {key}={rec[key]}"
            assert rec["angle_error_deg"] <= 1.0, f"{preset} {rec['a']}{rec['b']} angle={rec}"
            assert rec["max_edge_error_pct"] <= 1.0, f"{preset} {rec['a']}{rec['b']} edge={rec}"
            assert rec["area_error_pct"] <= 2.0, f"{preset} {rec['a']}{rec['b']} area={rec}"


def test_chinh_hoang_integration_api_compare_step_cancel_csv(tmp_path):
    """Kiểm thử API thật Compare, Step (iterator), Cancel/Reset và CSV với bộ giải A×B thật."""
    import time

    app = WebApplication(tmp_path / "web_api_int")

    # 1. Compare 4 cặp trên P02
    st, created = app.request_json(
        "POST",
        "/api/experiments",
        json.dumps(
            {
                "mode": "compare",
                "config": {
                    "version": 1,
                    "preset": "P02",
                    "n": 8000,
                    "seed": 42,
                    "a": "A1",
                    "b": "B1",
                    "step_deg": 1.0,
                    "epsilon_m": 0.001,
                    "max_iter": 50,
                },
            }
        ).encode(),
        "application/json",
    )
    assert st == 202
    exp_id = created["id"]
    deadline = time.monotonic() + 20.0
    data = created
    while data["status"] == "running" and time.monotonic() < deadline:
        time.sleep(0.05)
        st, data = app.request_json("GET", f"/api/experiments/{exp_id}")
        assert st == 200
    assert data["status"] == "completed"
    assert len(data["records"]) == 4
    assert {r["a"] + r["b"] for r in data["records"]} == {"A1B1", "A1B2", "A2B1", "A2B2"}
    for rec in data["records"]:
        assert rec["status"] == "completed"
        assert len(rec.get("overlay_polygon_xy", [])) == 4

    csv_text = app.experiments.csv(exp_id)
    csv_lines = [line for line in csv_text.strip().splitlines() if line]
    assert len(csv_lines) == 5
    assert "NaN" not in csv_text

    # 2. Step mode thật A2 × B2 trên P02
    st, step_job = app.request_json(
        "POST",
        "/api/experiments",
        json.dumps(
            {
                "mode": "step",
                "config": {
                    "version": 1,
                    "preset": "P02",
                    "n": 8000,
                    "seed": 42,
                    "a": "A2",
                    "b": "B2",
                    "step_deg": 1.0,
                    "epsilon_m": 0.001,
                    "max_iter": 50,
                },
            }
        ).encode(),
        "application/json",
    )
    assert st == 201
    step_id = step_job["id"]
    assert step_job["step_mode"] == "live_iterator"
    cur = step_job
    prev_total = 0
    for _ in range(120):
        st, cur = app.request_json("POST", f"/api/experiments/{step_id}/step")
        assert st == 200
        sess = cur["session"]
        total = len(sess["history_a"]) + len(sess["history_b"])
        assert total == prev_total + 1
        prev_total = total
        if cur["status"] in {"completed", "not_converged", "failed"}:
            break
    assert cur["status"] == "completed"
    assert len(cur["session"]["history_a"]) >= 1
    assert len(cur["session"]["history_b"]) >= 1
    assert cur["records"][0]["area_error_pct"] <= 2.0

    # 3. Step + Cancel (Reset)
    st, c_job = app.request_json(
        "POST",
        "/api/experiments",
        json.dumps(
            {
                "mode": "step",
                "config": {
                    "version": 1,
                    "preset": "P01",
                    "n": 8000,
                    "seed": 42,
                    "a": "A1",
                    "b": "B1",
                    "step_deg": 1.0,
                    "epsilon_m": 0.001,
                    "max_iter": 50,
                },
            }
        ).encode(),
        "application/json",
    )
    assert st == 201
    c_id = c_job["id"]
    st, _ = app.request_json("POST", f"/api/experiments/{c_id}/step")
    assert st == 200
    st, cancelled = app.request_json("POST", f"/api/experiments/{c_id}/cancel")
    assert st == 200
    assert cancelled["status"] == "cancelled"


def test_private_production_permissions(tmp_path):
    import secrets
    import threading
    from http.client import HTTPConnection

    from office3d.web.production import ORIGIN, PrivateApp, PrivateServer

    key = secrets.token_urlsafe(32)
    app = PrivateApp(tmp_path, key, kaggle=True)
    with PrivateServer(app, port=0) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        def call(method, path, token="", body=b"", origin=ORIGIN):
            headers = {"Origin": origin, "X-Office3D": "batch"}
            if token:
                headers["Authorization"] = "Bearer " + token
            conn = HTTPConnection(*server.server_address, timeout=5)
            try:
                conn.request(method, "/api/" + path, body, headers)
                res = conn.getresponse()
                assert res.getheader("Cache-Control") == "no-store"
                return res.status, json.loads(res.read())
            finally:
                conn.close()

        try:
            assert call("GET", "health")[0] == 200
            for path in ["samples", "jobs/invalid", "experiments/capabilities", "processors"]:
                assert call("GET", path)[0] == 401
            assert call("POST", "ply-batches?engine=kaggle")[0] == 401
            assert call("POST", "login", body=key, origin="https://example.com")[0] == 403
            assert call("POST", "login", body=b"wrong")[0] == 401
            status, data = call("POST", "login", body=key)
            assert status == 200
            token = data["token"]
            assert call("GET", "processors", token) == (200, {"kaggle": True})
            assert call("POST", "logout", token)[0] == 200
            assert call("GET", "processors", token)[0] == 401
        finally:
            server.shutdown()
            thread.join(timeout=3)


def test_private_production_limits(tmp_path, monkeypatch):
    import secrets

    from office3d.web import production

    now = 1.0
    monkeypatch.setattr(production, "time", type("Clock", (), {"monotonic": lambda: now}))
    key = secrets.token_urlsafe(32)
    app = production.PrivateApp(tmp_path, key)
    _, result = app.login(key.encode())
    now += production.TTL
    assert not app.authorized("Bearer " + result["token"])
    for _ in range(15):
        assert app.login(b"bad")[0] == 401
    assert app.login(b"bad")[0] == 429
    now += 61
    assert app.login(key.encode())[0] == 200
    monkeypatch.setattr(WebApplication, "create_batch", lambda *args: {"ids": []})
    for _ in range(4):
        app.create_batch([], "z", "kaggle")
    with pytest.raises(ValueError, match="4 lượt"):
        app.create_batch([], "z", "kaggle")
    assert app.create_batch([], "z", "local") == {"ids": []}
    now += 3600
    assert app.create_batch([], "z", "kaggle") == {"ids": []}


def test_private_multipart_chunks(tmp_path):
    from office3d.web.production import PrivateApp

    app = PrivateApp(tmp_path, "x" * 43)
    kind = "multipart/form-data; boundary=Test"
    uid = "a" * 36

    def part(owner, offset, path="/api/ply-batches?engine=local"):
        return app.receive_chunk(owner, path, kind, f"{uid} {offset}/6", b"abc")

    assert part("first", 0) is None
    with pytest.raises(ValueError):
        part("second", 3)
    with pytest.raises(ValueError):
        part("first", 3, "/api/ply-batches?engine=kaggle")
    with pytest.raises(ValueError):
        part("first", 2)
    assert part("first", 3) == b"abcabc"
    with pytest.raises(ValueError):
        part("first", 3)


class TestAAAAlignment:
    """Chín phép thử A độc lập với việc ước lượng tường của B."""

    def test_a01_negative_orientation(self):
        # Arrange
        import math

        from office3d.web.alignment import normalize_theta_rad

        theta = math.radians(-15)
        # Act
        actual = normalize_theta_rad(theta)
        # Assert
        assert actual == pytest.approx(math.radians(75), abs=1e-12)

    def test_a02_seam(self):
        # Arrange
        import math

        from office3d.web.alignment import angle_error_deg

        estimate = math.radians(89.75)
        # Act
        error = angle_error_deg(estimate, 0.25)
        # Assert
        assert error == pytest.approx(0.5, abs=1e-10)

    def test_a03_inverse_box_rotation(self):
        # Arrange
        import math

        import numpy as np

        from office3d.web.alignment import CoarseToFineBoxAligner

        corners = np.array([[0, 0], [4, 3], [-2.4, 3.2], [1.6, 6.2]])
        # Act
        area = CoarseToFineBoxAligner()._rotated_box_area(corners, math.atan2(3, 4))
        # Assert
        assert area == pytest.approx(20, abs=1e-10)

    def test_a04_trim_boundary(self):
        # Arrange
        import numpy as np

        from office3d.web.alignment import CoarseToFineBoxAligner

        solver = CoarseToFineBoxAligner()
        xy = np.array([[0, 0], [5, 4]] * 24 + [[10, 0], [5, 4]])
        # Act
        raw = solver._rotated_box_area(xy[:49], 0)
        trimmed = solver._rotated_box_area(xy, 0)
        # Assert
        assert (raw, trimmed) == pytest.approx((40, 20.4), abs=1e-9)

    def test_a05_perfect_wall_support(self):
        # Arrange
        import numpy as np

        from office3d.web.alignment import WallPairVotingAligner

        xy = np.tile([[0.0, 0.0], [5.0, 0.0], [0.0, 4.0], [5.0, 4.0]], (50, 1))
        # Act
        support, cost = WallPairVotingAligner()._wall_support_cost(xy, 0)
        # Assert
        assert (support, cost) == pytest.approx((1, 0), abs=1e-10)

    def test_a06_support_penalty(self):
        # Arrange
        import numpy as np

        from office3d.web.alignment import WallPairVotingAligner

        corners = np.tile([[0.0, 0.0], [5.0, 0.0], [0.0, 4.0], [5.0, 4.0]], (50, 1))
        xy = np.vstack([corners, [[2.5, 2.0]] * 50])
        # Act
        result = WallPairVotingAligner()._wall_support_cost(xy, 0)
        # Assert
        assert result == pytest.approx((0.8, 0.2), abs=1e-10)

    def test_a07_nonfinite_angle(self):
        # Arrange
        from office3d.web.alignment import AlignmentConfigError, normalize_theta_rad

        theta = float("nan")
        # Act
        with pytest.raises(AlignmentConfigError) as error:
            normalize_theta_rad(theta)
        # Assert
        assert "theta_rad" in str(error.value)

    def test_a08_periodic_grid(self):
        # Arrange
        import math

        from office3d.web.alignment import CoarseToFineBoxAligner

        solver = CoarseToFineBoxAligner(step_deg=45)
        points = _make_rect_room_5x4()
        # Act
        steps = list(solver.steps(points))
        # Assert
        assert all(0 <= step["theta_rad"] < math.pi / 2 for step in steps)
        assert steps[-1]["theta_rad"] == pytest.approx(0, abs=1e-10)

    def test_a09_min_pair_trials(self):
        # Arrange
        from office3d.web.alignment import AlignmentConfigError, WallPairVotingAligner

        limit = 64
        # Act
        valid = WallPairVotingAligner(max_pair_trials=limit)
        with pytest.raises(AlignmentConfigError) as error:
            WallPairVotingAligner(max_pair_trials=limit - 1)
        # Assert
        assert valid.max_pair_trials == limit
        assert "A2" in str(error.value)


class TestAAAWalls:
    """Chín phép thử B không cần thực thi A."""

    def test_b01_refine_two_bands(self):
        # Arrange
        import numpy as np

        from office3d.web.walls import HistogramWallEstimator

        x = np.array([1.0, 1.01, 1.02, 1.08, 3.0])
        # Act
        center, n = HistogramWallEstimator._refine_median(x, 1.0, (0.1, 0.03))
        # Assert
        assert n == 3
        assert center == pytest.approx(1.01, abs=1e-10)

    def test_b02_insufficient_support(self):
        # Arrange
        import numpy as np

        from office3d.web.walls import HistogramWallEstimator

        x = np.array([1.01, 1.02, 2.0])
        # Act
        center, n = HistogramWallEstimator._refine_median(x, 1.0, (0.04,))
        # Assert
        assert n == 0
        assert center == pytest.approx(1, abs=1e-12)

    def test_b03_shifted_histogram(self):
        # Arrange
        import numpy as np

        from office3d.web.walls import HistogramWallEstimator

        x = np.repeat([-3.5, 1.5], [150, 100])
        # Act
        bounds = HistogramWallEstimator()._axis_bounds(x, "X")
        # Assert
        assert bounds == pytest.approx((-3.5, 1.5), abs=1e-10)

    def test_b04_single_peak(self):
        # Arrange
        import numpy as np

        from office3d.web.errors import WallError
        from office3d.web.walls import HistogramWallEstimator

        x = np.ones(100)
        # Act
        with pytest.raises(WallError) as error:
            HistogramWallEstimator()._axis_bounds(x, "Y")
        # Assert
        assert "Y" in str(error.value)

    def test_b05_zero_mad(self):
        # Arrange
        from office3d.web.walls import IterativeWallEstimator

        points = _make_rect_room_5x4()
        # Act
        last = IterativeWallEstimator().estimate(points)
        # Assert
        assert last["converged"]
        assert last["bounds_m"] == pytest.approx([0, 5, 0, 4], abs=1e-9)
        assert last["delta_m"] == pytest.approx(0, abs=1e-9)

    def test_b06_non_square_translated(self):
        # Arrange
        from office3d.web.walls import IterativeWallEstimator

        points = _make_rect_room_5x4(width=3.2, depth=6.4) + [-2, 3, 0]
        # Act
        last = IterativeWallEstimator().estimate(points)
        # Assert
        assert last["bounds_m"] == pytest.approx([-2, 1.2, 3, 9.4], abs=1e-8)

    def test_b07_percentile_limit(self):
        # Arrange
        from office3d.web.errors import WallError
        from office3d.web.walls import IterativeWallEstimator

        limit = 25.0
        # Act
        with pytest.raises(WallError) as error:
            IterativeWallEstimator(init_percentile=limit)
        # Assert
        assert "init_percentile" in str(error.value)

    def test_b08_area_bias(self):
        # Arrange
        from office3d.web.experiment import RoomAreaMetric

        sample = {"bounds_m": [2, 7.5, -1, 3], "theta_rad": 0.0}
        # Act
        out = RoomAreaMetric().compute(sample, {"area_m2": 20, "rotation_deg": 0})
        # Assert
        assert out["area_m2"] == pytest.approx(22, abs=1e-10)
        assert out["area_error_pct"] == pytest.approx(10, abs=1e-10)

    def test_b09_swapped_edges(self):
        # Arrange
        from office3d.web.experiment import EdgeErrorMetric

        sample = {"bounds_m": [0, 4.04, 0, 5.0]}
        # Act
        out = EdgeErrorMetric().compute(sample, {"width_m": 5, "depth_m": 4})
        # Assert
        assert out["edge_long_error_pct"] == pytest.approx(0, abs=1e-10)
        assert out["max_edge_error_pct"] == pytest.approx(1, abs=1e-10)


class TestAAACross:
    """Kiểm tra điểm nối với đối tượng thay thế, không dùng HTTP."""

    def test_a10_rotated_cloud_to_stub(self):
        # Arrange
        from office3d.web.alignment import make_aligner

        points, _ = _stub_case_provider(27)("P02", n=8000, seed=42)
        aligner = make_aligner("A1", step_deg=1, seed=42)
        stub = _StubWallEstimatorB1()
        # Act
        result = _run_ab_contract_harness(points, aligner, stub)
        # Assert
        assert result["sides_m"] == pytest.approx([4, 5], abs=0.04)
        assert result["area_m2"] == pytest.approx(20, abs=0.4)

    def test_a11_voting_to_spy(self):
        # Arrange
        from office3d.web.alignment import make_aligner

        points, _ = _stub_case_provider(32)("P02", n=6000, seed=7)
        aligner = make_aligner("A2", step_deg=1, seed=7)
        spy = _SpyIterativeWallEstimatorB2()
        # Act
        result = _run_ab_contract_harness(points, aligner, spy)
        # Assert
        assert spy.received_shapes == [(6000, 3)]
        assert result["area_m2"] == pytest.approx(20, abs=0.4)

    def test_b10_histogram_after_stub(self):
        # Arrange
        from office3d.web.experiment import _align_points
        from office3d.web.walls import HistogramWallEstimator

        points, _ = _stub_case_provider(33)("P02", n=5000, seed=12)
        stub = _StubAligner("A1", seed=12, step_deg=1, truth_deg=33)
        # Act
        theta = list(stub.steps(points))[-1]["theta_rad"]
        result = HistogramWallEstimator().estimate(_align_points(points, theta))
        # Assert
        assert result["bounds_m"] == pytest.approx([0, 5, 0, 4], abs=1e-8)

    def test_b11_iterative_after_biased_stub(self):
        # Arrange
        from office3d.web.experiment import _align_points
        from office3d.web.walls import IterativeWallEstimator

        points, _ = _stub_case_provider(12)("P02", n=8000, seed=5)
        stub = _StubAligner("A2", seed=5, step_deg=1, truth_deg=12)
        # Act
        theta = list(stub.steps(points))[-1]["theta_rad"]
        result = IterativeWallEstimator().estimate(_align_points(points, theta))
        # Assert
        assert result["converged"]
        assert result["bounds_m"] == pytest.approx([0, 5, 0, 4], abs=0.015)
