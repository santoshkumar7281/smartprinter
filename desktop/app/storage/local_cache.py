import json
import os
import sqlite3
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.config import get_app_data_dir


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def secure_wipe_file(path: Path) -> None:
    """Overwrite temporary decrypted document file before removing it from disk."""
    try:
        if path.exists() and path.is_file():
            size = path.stat().st_size
            with open(path, "r+b") as f:
                f.write(b"\x00" * min(size, 2 * 1024 * 1024))
                f.flush()
            path.unlink(missing_ok=True)
    except OSError:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass


def write_secure_temp_file(data: bytes, suffix: str) -> Path:
    temp_dir = get_app_data_dir() / "secure_tmp"
    temp_dir.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix="sp_", suffix=suffix, dir=str(temp_dir))
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
    except Exception:
        secure_wipe_file(Path(name))
        raise
    return Path(name)


class LocalQueueCache:
    """
    SQLite persistence for offline reliability:
    - Caches received print requests so restarts or internet drops never lose pending jobs.
    - Stores pending API status updates to sync automatically upon reconnect.
    - Tracks locally printed document keys to prevent accidental duplicate printing.
    """

    def __init__(self, db_path: Optional[Path] = None) -> None:
        self.db_path = db_path or (get_app_data_dir() / "local_cache.db")
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=10)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS cached_requests (
                    request_id TEXT PRIMARY KEY,
                    shop_id TEXT NOT NULL,
                    queue_number TEXT NOT NULL,
                    status TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS ix_cached_req_shop ON cached_requests(shop_id, status);

                CREATE TABLE IF NOT EXISTS pending_sync_actions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    shop_id TEXT NOT NULL,
                    request_id TEXT NOT NULL,
                    action_type TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS duplicate_print_guard (
                    guard_key TEXT PRIMARY KEY,
                    request_id TEXT NOT NULL,
                    document_id TEXT NOT NULL,
                    printer_name TEXT NOT NULL,
                    spooler_job_id INTEGER,
                    created_at TEXT NOT NULL
                );
                """
            )

    def upsert_requests(self, shop_id: str, requests: List[Dict[str, Any]]) -> None:
        now = utcnow_iso()
        with self._connect() as conn:
            for req in requests:
                conn.execute(
                    """
                    INSERT INTO cached_requests (request_id, shop_id, queue_number, status, payload_json, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(request_id) DO UPDATE SET
                        status=excluded.status,
                        payload_json=excluded.payload_json,
                        updated_at=excluded.updated_at
                    """,
                    (
                        req["id"],
                        shop_id,
                        req.get("queue_number", ""),
                        req.get("status", "WAITING_APPROVAL"),
                        json.dumps(req),
                        now,
                    ),
                )

    def get_cached_requests(self, shop_id: str, active_only: bool = False) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            if active_only:
                rows = conn.execute(
                    """
                    SELECT payload_json FROM cached_requests
                    WHERE shop_id = ? AND status IN ('UPLOADED','WAITING_APPROVAL','APPROVED','PRINTING','FAILED')
                    ORDER BY queue_number ASC
                    """,
                    (shop_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT payload_json FROM cached_requests
                    WHERE shop_id = ?
                    ORDER BY updated_at DESC
                    """,
                    (shop_id,),
                ).fetchall()
        return [json.loads(r["payload_json"]) for r in rows]

    def enqueue_sync_action(
        self, shop_id: str, request_id: str, action_type: str, payload: Dict[str, Any]
    ) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO pending_sync_actions (shop_id, request_id, action_type, payload_json, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (shop_id, request_id, action_type, json.dumps(payload), utcnow_iso()),
            )
            return int(cur.lastrowid)

    def list_pending_sync_actions(self, shop_id: str) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, shop_id, request_id, action_type, payload_json, attempts
                FROM pending_sync_actions
                WHERE shop_id = ?
                ORDER BY id ASC
                """,
                (shop_id,),
            ).fetchall()
        return [
            {
                "id": r["id"],
                "shop_id": r["shop_id"],
                "request_id": r["request_id"],
                "action_type": r["action_type"],
                "payload": json.loads(r["payload_json"]),
                "attempts": r["attempts"],
            }
            for r in rows
        ]

    def remove_sync_action(self, action_id: int) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM pending_sync_actions WHERE id = ?", (action_id,))

    def increment_sync_attempt(self, action_id: int) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE pending_sync_actions SET attempts = attempts + 1 WHERE id = ?",
                (action_id,),
            )

    def is_document_already_printed(self, request_id: str, document_id: str, version: int) -> bool:
        key = f"{request_id}:{document_id}:v{version}"
        with self._connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM duplicate_print_guard WHERE guard_key = ?", (key,)
            ).fetchone()
        return row is not None

    def mark_document_printed(
        self,
        request_id: str,
        document_id: str,
        version: int,
        printer_name: str,
        spooler_job_id: Optional[int],
    ) -> None:
        key = f"{request_id}:{document_id}:v{version}"
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO duplicate_print_guard
                (guard_key, request_id, document_id, printer_name, spooler_job_id, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (key, request_id, document_id, printer_name, spooler_job_id, utcnow_iso()),
            )
