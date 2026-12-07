"""Kho job của bản demo web: trạng thái và metadata trong SQLite, file trong thư mục từng job."""

from __future__ import annotations

import datetime as dt
import json
import sqlite3
import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    status TEXT NOT NULL,
    input_kind TEXT NOT NULL,
    original_name TEXT,
    message TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    job_dir TEXT NOT NULL,
    artifacts TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS job_files (
    file_id TEXT PRIMARY KEY,
    job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    original_name TEXT NOT NULL,
    stored_name TEXT NOT NULL,
    size_bytes INTEGER NOT NULL,
    kind TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""
UPDATABLE_FIELDS = {"status", "message", "artifacts", "original_name", "input_kind"}


def _now() -> str:
    return dt.datetime.now(dt.UTC).isoformat(timespec="seconds")


class JobStore:
    def __init__(self, db_path: Path, jobs_root: Path) -> None:
        self.db_path = Path(db_path)
        self.jobs_root = Path(jobs_root)
        self.jobs_root.mkdir(parents=True, exist_ok=True)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        with self._transaction() as conn:
            conn.executescript(SCHEMA)

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        """Khoá kho, mở kết nối, commit khi xong (rollback khi lỗi) rồi đóng kết nối."""
        with self._lock:
            conn = sqlite3.connect(self.db_path)
            try:
                conn.row_factory = sqlite3.Row
                conn.execute("PRAGMA foreign_keys = ON")
                with conn:
                    yield conn
            finally:
                conn.close()

    def create(self, input_kind: str, original_name: str | None = None) -> dict:
        job_id = uuid.uuid4().hex[:16]
        job_dir = self.jobs_root / job_id
        job_dir.mkdir(parents=True, exist_ok=False)
        timestamp = _now()
        row = {
            "id": job_id,
            "status": "queued",
            "input_kind": input_kind,
            "original_name": original_name,
            "message": "Job đang chờ xử lý.",
            "created_at": timestamp,
            "updated_at": timestamp,
            "job_dir": str(job_dir),
            "artifacts": "[]",
        }
        with self._transaction() as conn:
            conn.execute(
                "INSERT INTO jobs VALUES (:id, :status, :input_kind, :original_name, :message, "
                ":created_at, :updated_at, :job_dir, :artifacts)",
                row,
            )
        return {**row, "artifacts": []}

    def update(self, job_id: str, **changes: object) -> dict:
        invalid = set(changes) - UPDATABLE_FIELDS
        if invalid:
            raise ValueError(f"trường job không hợp lệ: {sorted(invalid)}")
        if "artifacts" in changes:
            changes["artifacts"] = json.dumps(changes["artifacts"], ensure_ascii=False)
        changes["updated_at"] = _now()
        # Tên cột chỉ lấy từ UPDATABLE_FIELDS, không lấy từ dữ liệu người dùng.
        assignments = ", ".join(f"{key} = :{key}" for key in changes)
        with self._transaction() as conn:
            cursor = conn.execute(
                f"UPDATE jobs SET {assignments} WHERE id = :id", {**changes, "id": job_id}
            )
            if cursor.rowcount != 1:
                raise KeyError(job_id)
        return self.get(job_id)

    def get(self, job_id: str) -> dict:
        with self._transaction() as conn:
            row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if row is None:
            raise KeyError(job_id)
        return {**dict(row), "artifacts": json.loads(row["artifacts"])}

    def job_dir(self, job_id: str) -> Path:
        return Path(self.get(job_id)["job_dir"])

    def add_file(
        self,
        job_id: str,
        original_name: str,
        stored_name: str,
        size_bytes: int,
        kind: str,
    ) -> None:
        with self._transaction() as conn:
            conn.execute(
                "INSERT INTO job_files (file_id, job_id, original_name, stored_name, size_bytes, "
                "kind, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (uuid.uuid4().hex, job_id, original_name, stored_name, size_bytes, kind, _now()),
            )

    def files(self, job_id: str) -> list[dict]:
        with self._transaction() as conn:
            rows = conn.execute(
                "SELECT original_name, stored_name, size_bytes, kind, created_at "
                "FROM job_files WHERE job_id = ? ORDER BY created_at, stored_name",
                (job_id,),
            ).fetchall()
        return [dict(row) for row in rows]
