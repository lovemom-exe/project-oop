"""Cổng HTTPS qua proxy loopback cho một nhóm tin cậy. Không phục vụ thư mục tĩnh."""

from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import tempfile
import threading
import time
from collections import deque
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from office3d.web.app import ARTIFACT_NAMES, WebApplication, content_type_of
from office3d.web.server import _RequestHandler

ORIGIN = "https://project-oop.vercel.app"
TTL = 8 * 3600
MIB = 1024 * 1024


class PrivateApp(WebApplication):
    def __init__(self, root: Path, key: str, kaggle: bool = False):
        if len(key) < 40 or not key.isascii():
            raise ValueError("Cần khóa truy cập ngẫu nhiên đủ dài.")
        self._key = key.encode()
        self._sessions: dict[str, float] = {}
        self._attempts: deque[float] = deque()
        self._quota: deque[float] = deque()
        self._lock = threading.Lock()
        self._uploads = {}
        self.samples = root / "samples"
        super().__init__(root / "state", kaggle=kaggle)

    def login(self, key: bytes) -> tuple[int, dict]:
        now = time.monotonic()
        with self._lock:
            while self._attempts and now - self._attempts[0] >= 60:
                self._attempts.popleft()
            if len(self._attempts) >= 15:
                return 429, {"error": "Thử lại sau một phút."}
            if not secrets.compare_digest(key, self._key):
                self._attempts.append(now)
                return 401, {"error": "Mã truy cập không đúng."}
            self._sessions = {s: t for s, t in self._sessions.items() if t > now}
            if len(self._sessions) >= 16:
                self._sessions.pop(next(iter(self._sessions)))
            token = secrets.token_urlsafe(32)
            self._sessions[token] = now + TTL
            return 200, {"token": token, "ttl": TTL}

    def authorized(self, header: str, logout: bool = False) -> bool:
        if not header.startswith("Bearer "):
            return False
        token = header[7:]
        with self._lock:
            valid = self._sessions.get(token, 0) > time.monotonic()
            if logout or not valid:
                self._sessions.pop(token, None)
            return valid

    def receive_chunk(self, owner, path, kind, span, data):
        """Ghép theo thứ tự trong tệp tạm riêng cho từng phiên."""
        match = re.fullmatch(r"([a-f0-9-]{36}) (\d{1,10})/(\d{1,10})", span)
        if not match or not data or not kind.startswith("multipart/form-data;"):
            raise ValueError("Phần tải lên không hợp lệ.")
        uid, offset, total = match.groups()
        offset, total = int(offset), int(total)
        if total > self.max_upload_bytes or offset + len(data) > total:
            raise ValueError("Dung lượng tải lên không hợp lệ.")
        now = time.monotonic()
        identity = (uid, path, kind, total)
        with self._lock:
            for key, (_, _, expires) in list(self._uploads.items()):
                if expires <= now or (key == owner and not offset):
                    self._uploads.pop(key)[1].close()
            if not offset:
                if len(self._uploads) >= 2:
                    raise ValueError("Đang có hai phiên tải tệp. Hãy thử lại sau.")
                if shutil.disk_usage(self.data_dir).free < 3 * total + 384 * MIB:
                    raise ValueError("Thiếu dung lượng trống cho toàn bộ tệp.")
                stream = tempfile.TemporaryFile(dir=self.data_dir)
            else:
                previous = self._uploads.get(owner)
                if not previous or previous[0] != identity or previous[1].tell() != offset:
                    raise ValueError("Phiên tải tệp bị gián đoạn. Hãy chọn lại tệp.")
                stream = previous[1]
            stream.write(data)
            if stream.tell() < total:
                self._uploads[owner] = (identity, stream, now + 300)
                return None
            self._uploads.pop(owner, None)
        with stream:
            stream.seek(0)
            return stream.read()

    def create_batch(self, files, up, engine):
        if engine != "kaggle":
            return super().create_batch(files, up, engine)
        with self._lock:
            now = time.monotonic()
            while self._quota and now - self._quota[0] >= 3600:
                self._quota.popleft()
            if len(self._quota) >= 4:
                raise ValueError("Đã đạt giới hạn 4 lượt Kaggle mỗi giờ cho nhóm.")
            result = super().create_batch(files, up, engine)
            self._quota.append(now)
            return result


class PrivateHandler(_RequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(90)

    def end_headers(self):
        if self.headers.get("Origin") == ORIGIN:
            self.send_header("Access-Control-Allow-Origin", ORIGIN)
            self.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS")
            self.send_header(
                "Access-Control-Allow-Headers", "Authorization, Content-Type, X-Office3D"
            )
            self.send_header("Access-Control-Max-Age", "600")
        self.send_header("Vary", "Origin")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; sandbox")
        super().end_headers()

    def do_OPTIONS(self):
        self._send(204 if self.headers.get("Origin") == ORIGIN else 403, b"", "text/plain")

    def _allowed(self, logout=False):
        if self.app.authorized(self.headers.get("Authorization", ""), logout):
            return True
        self._send_json(401, {"error": "Bạn cần đăng nhập lại để dùng máy chủ."})
        return False

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/api/health":
            self._send_json(200, {"ok": True})
            return
        if not self._allowed():
            return
        if path == "/api/samples":
            rooms = []
            for number in (9, 15, 7):
                folder = self.app.samples / f"office_{number}"
                if all((folder / key).is_file() for key in ARTIFACT_NAMES):
                    rooms.append(
                        {
                            "name": f"Office {number}",
                            "layout": json.loads((folder / "layout.json").read_bytes()),
                            "artifact_urls": {
                                key: f"/api/samples/{number}/{key}" for key in ARTIFACT_NAMES
                            },
                        }
                    )
            self._send_json(200, rooms)
            return
        match = re.fullmatch(r"/api/samples/(7|9|15)/([^/]+)", path)
        if match and match[2] in ARTIFACT_NAMES:
            file = self.app.samples / f"office_{match[1]}" / match[2]
            if file.is_file():
                self._send(200, file.read_bytes(), content_type_of(file))
                return
        if (
            path.startswith(("/api/jobs/", "/api/experiments/", "/api/kaggle/"))
            or path == "/api/processors"
        ):
            super().do_GET()
        else:
            self._send_json(404, {"error": "Không tìm thấy tài nguyên."})

    def do_POST(self):
        if self.headers.get("Origin") != ORIGIN:
            self._send_json(403, {"error": "Nguồn yêu cầu không hợp lệ."})
            return
        path = urlsplit(self.path).path.rstrip("/")
        if path != "/api/login" and not self._allowed(path == "/api/logout"):
            return
        if path == "/api/logout":
            self._send_json(200, {"ok": True})
            return
        if path == "/api/ply-batches" and self.headers.get("X-Office3D") != "batch":
            self._send_json(403, {"error": "Thiếu xác nhận gửi tệp."})
            return
        upload = path in ("/api/jobs", "/api/ply-batches")
        limit = self.app.max_upload_bytes if upload else 16384
        value = self.headers.get("Content-Length", "0")
        if self.headers.get("Transfer-Encoding") or not re.fullmatch(r"[0-9]{1,10}", value):
            self._send_json(400, {"error": "Cần độ dài dữ liệu hợp lệ."})
            return
        size = int(value)
        if size > limit:
            self._send_json(413, {"error": "Tệp quá lớn."})
            return
        if upload and shutil.disk_usage(self.app.data_dir).free < 3 * size + 384 * MIB:
            self._send_json(507, {"error": "Máy chủ không còn đủ dung lượng trống."})
            return
        body = self.rfile.read(size)
        if len(body) != size:
            self._send_json(400, {"error": "Tệp truyền chưa hoàn tất."})
        elif path == "/api/login":
            self._send_json(*self.app.login(body))
        else:
            kind = self.headers.get("Content-Type", "")
            if upload and "X-Upload-Part" in self.headers:
                kind = self.headers.get("X-Upload-Type", "")
                try:
                    body = self.app.receive_chunk(
                        self.headers["Authorization"],
                        self.path,
                        kind,
                        self.headers["X-Upload-Part"],
                        body,
                    )
                except ValueError as exc:
                    self._send_json(400, {"error": str(exc)})
                    return
                if body is None:
                    self._send_json(200, {"partial": True})
                    return
            self._send_json(*self.app.request_json("POST", self.path, body, kind))


class PrivateServer(ThreadingHTTPServer):
    def __init__(self, app, port=18779):
        self.app = app
        self._slots = threading.BoundedSemaphore(12)
        super().__init__(("127.0.0.1", port), PrivateHandler)

    def process_request(self, request, client_address):
        if not self._slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        super().process_request(request, client_address)

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._slots.release()


if __name__ == "__main__":
    root = Path(os.environ["OFFICE3D_ROOT"])
    secret = (root / "access-key").read_text().strip()
    with PrivateServer(
        PrivateApp(root, secret, kaggle=os.getenv("OFFICE3D_KAGGLE") == "1")
    ) as server:
        server.serve_forever()
