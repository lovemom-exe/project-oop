"""Điều phối API của bản demo Office3D: nhận file, chạy pipeline không cần GPU, trả kết quả."""

from __future__ import annotations

import json
import mimetypes
import shutil
import threading
import zipfile
from collections.abc import Iterable
from http import HTTPStatus
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from office3d.layout import PlaneFitLayoutEstimator
from office3d.pipeline import Pipeline, SceneDir
from office3d.synth import make_synthetic_room
from office3d.web import kaggle_batch
from office3d.web.experiment import ExperimentManager, SubsystemUnavailableError
from office3d.web.plans import UP_DIRECTIONS, export_cloud, notebook_layout, prepare_scene
from office3d.web.store import JobStore
from office3d.web.uploads import (
    base_name,
    extension,
    file_kind,
    is_supported,
    needs_gpu,
    safe_filename,
)
from office3d.web.uploads import parse_multipart as _parse_multipart

MAX_UPLOAD_BYTES = 512 * 1024 * 1024
JOBS_ROUTE = "/api/jobs"
ARTIFACT_NAMES = (
    "layout.json",
    "floorplan.svg",
    "floorplan.png",
    "scene.glb",
    "scan.glb",
    "section.svg",
)
STAGES = (
    ("survey", "Khảo sát đầu vào"),
    ("reconstruct", "Tái tạo camera & điểm 3D"),
    ("layout", "Căn trục & dựng mặt bằng"),
    ("review", "Kiểm tra, chỉnh sửa"),
    ("export", "Xuất kết quả"),
)
# Trạng thái job -> bước nào đổi trạng thái; bước không nêu là "pending", khảo sát luôn "done".
STAGE_STATES = {
    "requires_gpu": {"reconstruct": "requires_gpu"},
    "processing": {"reconstruct": "done", "layout": "active"},
    "failed": {"layout": "failed"},
    "completed": dict.fromkeys(("reconstruct", "layout", "review", "export"), "done"),
}


def content_type_of(path: Path) -> str:
    return mimetypes.guess_type(path.name)[0] or "application/octet-stream"


class WebApplication:
    """Điều phối API, kho job và pipeline không dùng GPU."""

    def __init__(
        self,
        data_dir: str | Path,
        static_dir: str | Path | None = None,
        max_upload_bytes: int = MAX_UPLOAD_BYTES,
        kaggle: bool = False,
        experiment_manager: ExperimentManager | None = None,
    ) -> None:
        self.data_dir = Path(data_dir).resolve()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.store = JobStore(self.data_dir / "jobs.sqlite3", self.data_dir / "jobs")
        default_static = Path(__file__).resolve().parents[3] / "editor" / "dist"
        self.static_dir = Path(static_dir or default_static).resolve()
        self.max_upload_bytes = max_upload_bytes
        self.kaggle = kaggle
        self.experiments = experiment_manager or ExperimentManager()
        self._batch_lock = threading.Lock()

    def health(self) -> dict:
        return {"ok": True, "service": "office3d-web", "gpu_local": False}

    # --- Tạo job --------------------------------------------------------------------------

    def create_demo(self) -> dict:
        job_id = self.store.create("demo", "sample-layout.json")["id"]
        self.store.update(
            job_id, status="processing", message="Đang dựng cảnh mẫu từ dữ liệu tổng hợp."
        )
        try:
            cloud, scene = make_synthetic_room()
            sd = SceneDir(self.store.job_dir(job_id))
            cloud.save(sd.points_metric)
            Pipeline(PlaneFitLayoutEstimator()).export(scene, sd)
            self._complete(job_id, "Cảnh mẫu đã sẵn sàng trong trình chỉnh sửa.")
            return self.get_job(job_id)
        except Exception as exc:
            self._fail(job_id, f"Không tạo được cảnh mẫu: {exc}")
            raise

    def create_upload(self, files: Iterable[tuple[str, bytes]], up: str = "z") -> dict:
        files = list(files)
        safe_names = self._checked_names(files)
        first_name = safe_names[0]
        gpu_input = any(needs_gpu(name) for name in safe_names)
        kind = "gpu_input" if gpu_input else extension(first_name)[1:]
        job_id = self.store.create(kind, first_name)["id"]
        stored = self._store_files(job_id, files, safe_names)
        source = stored[0]
        if extension(first_name) == ".zip":
            try:
                layout = notebook_layout(source)
            except (ValueError, RuntimeError) as exc:
                self._fail(job_id, str(exc))
                return self.get_job(job_id)
            if layout is not None:
                self.store.update(job_id, input_kind="notebook")
                self._process_layout(job_id, layout)
                return self.get_job(job_id)
        if gpu_input:
            if file_kind(first_name) == "image":
                with zipfile.ZipFile(source.parent / "images.zip", "w") as archive:
                    for image in stored:
                        archive.write(image, image.name)
            self.store.update(
                job_id,
                status="requires_gpu",
                message=(
                    "Đã lưu đầu vào. Bước tái tạo video/ảnh cần chạy trên GPU; "
                    "dùng notebook Colab hoặc Kaggle của dự án."
                ),
                artifacts=[],
            )
        elif file_kind(first_name) == "layout":
            self._process_layout(job_id, source.read_bytes())
        else:
            self._process_ply(job_id, source, up)
        return self.get_job(job_id)

    def create_batch(self, files: list[tuple[str, bytes]], up: str, engine: str) -> dict:
        """Một lượt xử lý, mỗi phòng có job và đầu ra độc lập."""
        if engine not in {"local", "kaggle"} or up not in UP_DIRECTIONS:
            raise ValueError("Chọn nơi xử lý và trục đứng hợp lệ.")
        if engine == "kaggle":
            if not self.kaggle:
                raise ValueError("Máy chủ chưa bật --kaggle.")
            if not shutil.which("kaggle") or not kaggle_batch.WHEEL.is_file():
                raise ValueError("Thiếu Kaggle CLI hoặc wheel Office3D trong outputs/kaggle.")
        if not 1 <= len(files) <= 3 or sum(len(data) for _, data in files) > self.max_upload_bytes:
            raise ValueError("Chọn từ 1 đến 3 tệp PLY trong giới hạn dung lượng.")
        for name, data in files:
            self._checked_names([(name, data)])
            if extension(name) != ".ply" or not data.startswith((b"ply\n", b"ply\r\n")):
                raise ValueError("Chỉ nhận tệp PLY có tiêu đề hợp lệ.")
        if not self._batch_lock.acquire(blocking=False):
            raise ValueError("Máy chủ đang xử lý một lượt PLY khác. Vui lòng đợi.")
        rooms = {}
        try:
            for name, content in files:
                safe = safe_filename(name)
                job_id = self.store.create(f"ply_{engine}", safe)["id"]
                (rooms[job_id],) = self._store_files(job_id, [(name, content)], [safe])
            threading.Thread(target=self._run_batch, args=(rooms, up, engine), daemon=True).start()
        except Exception:
            self._batch_lock.release()
            raise
        return {"ids": list(rooms)}

    def _run_batch(self, rooms: dict[str, Path], up: str, engine: str) -> None:
        def stage(message: str) -> None:
            for job_id in rooms:
                self.store.update(job_id, status="processing", message=message)

        try:
            if engine == "local":
                for job_id, source in rooms.items():
                    self._process_ply(job_id, source, up)
                return
            stage("Đang chuẩn bị dữ liệu cho Kaggle…")
            results = kaggle_batch.run_batch(list(rooms.values()), up, ARTIFACT_NAMES, stage)
            for job_id, success in zip(rooms, results, strict=True):
                if success:
                    self._complete(job_id, "Đã nhận bản vẽ 2D và 3D từ Kaggle.")
                else:
                    self._fail(job_id, "Kaggle không trả đủ kết quả hợp lệ cho tệp PLY này.")
        except Exception as error:
            message = (
                str(error)
                if isinstance(error, kaggle_batch.KaggleError)
                else ("Không nhận được gói kết quả hợp lệ từ Kaggle. Kiểm tra phiên chạy.")
            )
            for job_id in rooms:
                if self.store.get(job_id)["status"] in {"queued", "processing"}:
                    self._fail(job_id, message)
        finally:
            self._batch_lock.release()

    def _checked_names(self, files: list[tuple[str, bytes]]) -> list[str]:
        if not files:
            raise ValueError("cần ít nhất một file trong trường files")
        if sum(len(content) for _, content in files) > self.max_upload_bytes:
            raise ValueError(f"tổng file vượt giới hạn {self.max_upload_bytes} byte")
        names = [safe_filename(name) for name, _ in files]
        unsupported = [name for name in names if not is_supported(name)]
        if unsupported:
            raise ValueError(f"định dạng chưa hỗ trợ: {', '.join(unsupported)}")
        if len(names) > 1 and any(file_kind(name) != "image" for name in names):
            raise ValueError("chọn một video, ZIP, PLY, JSON hoặc một nhóm ảnh cùng phòng")
        return names

    def _store_files(
        self, job_id: str, files: list[tuple[str, bytes]], safe_names: list[str]
    ) -> list[Path]:
        job_dir = self.store.job_dir(job_id)
        stored: list[Path] = []
        used = {*ARTIFACT_NAMES, "points_metric.ply", "to_room.json"}
        for (original, content), name in zip(files, safe_names, strict=True):
            target = job_dir / name
            index = 1
            while target.name in used:
                target = job_dir / f"{Path(name).stem}_{index}{Path(name).suffix}"
                index += 1
            used.add(target.name)
            target.write_bytes(content)
            stored.append(target)
            self.store.add_file(
                job_id, base_name(original), target.name, len(content), file_kind(target.name)
            )
        return stored

    # --- Xử lý ----------------------------------------------------------------------------

    def _process_layout(self, job_id: str, content: bytes) -> None:
        try:
            scene = prepare_scene(content)
            sd = SceneDir(self.store.job_dir(job_id))
            Pipeline(PlaneFitLayoutEstimator()).export(scene, sd)
            self._complete(job_id, "Đã dựng mặt bằng từ layout.json.")
        except Exception as exc:
            self._fail(job_id, f"layout.json không hợp lệ: {exc}")

    def _process_ply(self, job_id: str, source: Path, up: str) -> None:
        self.store.update(job_id, status="processing", message="Đang dựng mặt bằng từ PLY mét.")
        try:
            scene = export_cloud(source, up)
            self._complete(job_id, f"Đã dựng mặt bằng {scene.room.area:.2f} m² từ PLY mét.")
        except Exception as exc:
            self._fail(job_id, f"Không xử lý được PLY: {exc}")

    def _complete(self, job_id: str, message: str) -> None:
        root = self.store.job_dir(job_id)
        artifacts = [name for name in ARTIFACT_NAMES if (root / name).is_file()]
        self.store.update(job_id, status="completed", message=message, artifacts=artifacts)

    def _fail(self, job_id: str, message: str) -> None:
        self.store.update(job_id, status="failed", message=message)

    # --- Đọc job --------------------------------------------------------------------------

    def get_job(self, job_id: str) -> dict:
        """Chuyển bản ghi nội bộ thành hợp đồng JSON của giao diện."""
        job = self.store.get(job_id)
        result = {
            "id": job_id,
            "status": job["status"],
            "mode": job["input_kind"],
            "message": job["message"],
            "stages": self._stages(job["status"]),
            "artifacts": job["artifacts"],
            "files": self.store.files(job_id),
            "created_at": job["created_at"],
            "updated_at": job["updated_at"],
        }
        if job["status"] == "requires_gpu":
            first = result["files"][0]
            filename = "images.zip" if first["kind"] == "image" else first["stored_name"]
            result["input_url"] = f"{JOBS_ROUTE}/{job_id}/files/{filename}"
        if "layout.json" in job["artifacts"]:
            result["layout_url"] = f"{JOBS_ROUTE}/{job_id}/layout"
        result["artifact_urls"] = {
            name: f"{JOBS_ROUTE}/{job_id}/files/{name}" for name in job["artifacts"]
        }
        return result

    @staticmethod
    def _stages(status: str) -> list[dict]:
        states = {"survey": "done", **STAGE_STATES.get(status, {})}
        return [
            {"id": stage, "label": label, "state": states.get(stage, "pending")}
            for stage, label in STAGES
        ]

    def read_artifact(self, job_id: str, filename: str) -> tuple[bytes, str]:
        """Chỉ đọc file đầu ra hoặc file đã tải lên của đúng job đó."""
        job = self.store.get(job_id)
        job_dir = Path(job["job_dir"]).resolve()
        raw_name = unquote(filename)
        if "/" in raw_name or "\\" in raw_name or raw_name in {"", ".", ".."}:
            raise FileNotFoundError(raw_name)
        safe_name = safe_filename(raw_name)
        target = (job_dir / safe_name).resolve()
        allowed = {*job["artifacts"], *(row["stored_name"] for row in self.store.files(job_id))}
        if job["status"] == "requires_gpu":
            allowed.add("images.zip")
        if target.parent != job_dir or safe_name not in allowed or not target.is_file():
            raise FileNotFoundError(safe_name)
        return target.read_bytes(), content_type_of(target)

    # --- Định tuyến -----------------------------------------------------------------------

    def artifact_response(self, path: str) -> tuple[int, bytes, str]:
        """Trả artefact nhị phân cho route tải xuống."""
        marker = f"{JOBS_ROUTE}/"
        route = urlsplit(path).path
        if not route.startswith(marker) or "/files/" not in route:
            return HTTPStatus.NOT_FOUND, b"", "application/octet-stream"
        job_id, filename = route[len(marker) :].split("/files/", 1)
        try:
            payload, content_type = self.read_artifact(job_id, filename)
            return HTTPStatus.OK, payload, content_type
        except (KeyError, FileNotFoundError):
            error = json_bytes({"error": "artefact không tồn tại"})
            return HTTPStatus.NOT_FOUND, error, "application/json"

    def static_file(self, path: str) -> Path | None:
        """Tìm file giao diện mà không cho phép đọc ra ngoài dist."""
        relative = unquote(path.lstrip("/")) or "index.html"
        if relative.startswith("api/"):
            return None
        root = self.static_dir.resolve()
        target = (root / relative).resolve()
        if target.parent != root and root not in target.parents:
            return None
        if not target.is_file():
            target = root / "index.html"
        return target if target.is_file() else None

    def request_json(
        self, method: str, path: str, body: bytes = b"", content_type: str = ""
    ) -> tuple[int, object]:
        route = urlsplit(path).path.rstrip("/") or "/"
        if method == "GET" and route == "/api/processors":
            return HTTPStatus.OK, {"kaggle": self.kaggle}
        if method == "POST" and route == "/api/ply-batches":
            params = parse_qs(urlsplit(path).query)
            try:
                batch = self.create_batch(
                    _parse_multipart(body, content_type),
                    params.get("up", ["z"])[0],
                    params.get("engine", ["local"])[0],
                )
                return HTTPStatus.ACCEPTED, batch
            except ValueError as exc:
                return HTTPStatus.BAD_REQUEST, {"error": str(exc)}
        if method == "GET" and route == "/api/health":
            return HTTPStatus.OK, self.health()
        if route == "/api/experiments" or route.startswith("/api/experiments/"):
            return self._experiments_route(method, route, body)
        if method == "GET" and route.startswith(f"{JOBS_ROUTE}/"):
            return self._get_job_route(route[len(JOBS_ROUTE) + 1 :])
        if method == "POST" and route == JOBS_ROUTE:
            up = parse_qs(urlsplit(path).query).get("up", ["z"])[0]
            return self._post_job_route(body, content_type, up)
        return HTTPStatus.NOT_FOUND, {"error": "đường dẫn không tồn tại"}

    def _experiments_route(self, method: str, route: str, body: bytes) -> tuple[int, object]:
        rest = route[len("/api/experiments") :].lstrip("/")
        try:
            if method == "GET" and rest == "capabilities":
                return HTTPStatus.OK, self.experiments.availability()
            if method == "POST" and not rest:
                payload = json.loads(body or b"{}")
                created = self.experiments.create(payload)
                json.dumps(created, allow_nan=False)
                status = HTTPStatus.CREATED if created["mode"] == "step" else HTTPStatus.ACCEPTED
                return status, created
            exp_id, _, action = rest.partition("/")
            if not exp_id:
                return HTTPStatus.NOT_FOUND, {"error": "đường dẫn thí nghiệm không tồn tại"}
            if method == "GET" and not action:
                data = self.experiments.get(exp_id)
                json.dumps(data, allow_nan=False)
                return HTTPStatus.OK, data
            if method == "POST" and action == "step":
                data = self.experiments.step(exp_id)
                json.dumps(data, allow_nan=False)
                return HTTPStatus.OK, data
            if method == "POST" and action == "cancel":
                data = self.experiments.cancel(exp_id)
                json.dumps(data, allow_nan=False)
                return HTTPStatus.OK, data
        except SubsystemUnavailableError as exc:
            return HTTPStatus.SERVICE_UNAVAILABLE, {"error": str(exc)}
        except KeyError:
            return HTTPStatus.NOT_FOUND, {"error": "không tìm thấy phiên thí nghiệm"}
        except (ValueError, RuntimeError) as exc:
            return HTTPStatus.BAD_REQUEST, {"error": str(exc)}
        return HTTPStatus.NOT_FOUND, {"error": "đường dẫn thí nghiệm không tồn tại"}

    def _get_job_route(self, rest: str) -> tuple[int, object]:
        job_id, _, suffix = rest.partition("/")
        try:
            if suffix in {"layout", "layout.json"}:
                payload, _ = self.read_artifact(job_id, "layout.json")
                return HTTPStatus.OK, json.loads(payload)
            if not suffix:
                return HTTPStatus.OK, self.get_job(job_id)
        except (KeyError, FileNotFoundError):
            pass
        return HTTPStatus.NOT_FOUND, {"error": "job hoặc artefact không tồn tại"}

    def _post_job_route(self, body: bytes, content_type: str, up: str) -> tuple[int, object]:
        try:
            if content_type.startswith("application/json"):
                if json.loads(body or b"{}").get("demo") is not True:
                    return HTTPStatus.BAD_REQUEST, {"error": "JSON chỉ hỗ trợ {demo: true}"}
                return HTTPStatus.CREATED, self.create_demo()
            files = _parse_multipart(body, content_type)
            return HTTPStatus.CREATED, self.create_upload(files, up)
        except ValueError as exc:  # gồm cả json.JSONDecodeError
            return HTTPStatus.BAD_REQUEST, {"error": str(exc)}
        except Exception as exc:
            return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)}


def json_bytes(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
