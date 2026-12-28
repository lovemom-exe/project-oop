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


def test_experiment_api_unavailable_without_a_and_live_step_with_injected_stub(tmp_path):
    # Arrange: mặc định khi thiếu module A phải báo 503 trung thực, không giả stub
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
