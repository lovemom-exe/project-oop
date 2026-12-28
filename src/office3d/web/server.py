"""Máy chủ HTTP không phụ thuộc thư viện ngoài cho bản demo Office3D."""

from __future__ import annotations

import argparse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from office3d.export import FloorplanSvgExporter, load_scene
from office3d.web.app import WebApplication, content_type_of, json_bytes


class _RequestHandler(BaseHTTPRequestHandler):
    server_version = "Office3DWeb/0.1"

    @property
    def app(self) -> WebApplication:
        return self.server.app  # type: ignore[attr-defined]

    def _send(self, status: int, payload: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)

    def _send_json(self, status: int, value: object) -> None:
        self._send(status, json_bytes(value), "application/json; charset=utf-8")

    def do_GET(self) -> None:  # noqa: N802
        path = urlsplit(self.path).path
        if not path.startswith("/api/"):
            self._serve_static(path)
        elif path == "/api/sample.svg":
            sample = self.app.static_dir / "sample-layout.json"
            if sample.is_file():
                self._send(
                    HTTPStatus.OK,
                    FloorplanSvgExporter().render(load_scene(sample)),
                    "image/svg+xml",
                )
            else:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "thiếu cảnh mẫu"})
        elif path.startswith("/api/kaggle/"):
            self._kaggle_file(path)
        elif path.startswith("/api/experiments/") and path.endswith("/csv"):
            self._experiment_csv(path)
        elif "/files/" in path:
            self._send(*self.app.artifact_response(self.path))
        else:
            self._send_json(*self.app.request_json("GET", self.path))

    def _experiment_csv(self, path: str) -> None:
        exp_id = path[len("/api/experiments/") : -len("/csv")].strip("/")
        try:
            csv_text = self.app.experiments.csv(exp_id)
        except KeyError:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "không tìm thấy phiên thí nghiệm"})
            return
        self.send_response(HTTPStatus.OK)
        payload = csv_text.encode("utf-8")
        self.send_header("Content-Type", "text/csv; charset=utf-8")
        self.send_header("Content-Disposition", f'attachment; filename="experiment-{exp_id}.csv"')
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)

    def _kaggle_file(self, path: str) -> None:
        root = Path(__file__).resolve().parents[3]
        targets = {
            "/api/kaggle/notebook": root / "notebooks/02_reconstruct_kaggle.ipynb",
            "/api/kaggle/wheel": root / "outputs/kaggle/office3d-0.1.0-py3-none-any.whl",
        }
        target = targets.get(path)
        if not target or not target.is_file():
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "chưa có file cho Kaggle"})
            return
        self._send(HTTPStatus.OK, target.read_bytes(), "application/octet-stream")

    def do_POST(self) -> None:  # noqa: N802
        if urlsplit(self.path).path.rstrip("/") == "/api/ply-batches":
            # Ngăn trang ngoài gửi biểu mẫu bằng tài khoản Kaggle trên máy.
            if self.headers.get("X-Office3D") != "batch" or (
                self.app.kaggle
                and self.headers.get("Host", "").split(":")[0] not in {"127.0.0.1", "localhost"}
            ):
                self._send_json(HTTPStatus.FORBIDDEN, {"error": "Chỉ nhận từ web Office3D."})
                return
        value = self.headers.get("Content-Length", "")
        if not value.isdecimal() or len(value) > 12:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "kích thước tệp không hợp lệ"})
            return
        length = int(value)
        if length > self.app.max_upload_bytes:
            self._send_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": "file quá lớn"})
            return
        body = self.rfile.read(length)
        content_type = self.headers.get("Content-Type", "")
        self._send_json(*self.app.request_json("POST", self.path, body, content_type))

    def _serve_static(self, path: str) -> None:
        target = self.app.static_file(path)
        if target is None:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "file không tồn tại"})
        else:
            self._send(HTTPStatus.OK, target.read_bytes(), content_type_of(target))

    def log_message(self, format: str, *args: object) -> None:
        return


def create_server(
    host: str = "127.0.0.1",
    port: int = 8000,
    data_dir: str | Path = "outputs/web",
    static_dir: str | Path | None = None,
    kaggle: bool = False,
) -> ThreadingHTTPServer:
    if kaggle and host not in {"127.0.0.1", "localhost"}:
        raise ValueError("Chế độ Kaggle chỉ chạy trên localhost.")
    app = WebApplication(data_dir, static_dir, kaggle=kaggle)
    server = ThreadingHTTPServer((host, port), _RequestHandler)
    server.app = app  # type: ignore[attr-defined]
    return server


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m office3d.web", description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--data-dir", type=Path, default=Path("outputs/web"))
    parser.add_argument("--static-dir", type=Path, default=None)
    parser.add_argument("--kaggle", action="store_true", help="Bật xử lý PLY trên Kaggle riêng tư")
    args = parser.parse_args(argv)
    server = create_server(args.host, args.port, args.data_dir, args.static_dir, args.kaggle)
    print(f"Office3D web: http://{args.host}:{server.server_port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
