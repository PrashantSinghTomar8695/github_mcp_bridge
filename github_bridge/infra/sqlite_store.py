from __future__ import annotations

import asyncio
from contextlib import contextmanager
import json
import sqlite3
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal, Optional

from github_bridge.core.models import AuditEvent, FavoriteRepo, ScreenshotRecord
from github_bridge.core.safety import redact_secrets

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS schema_version (
    version INTEGER PRIMARY KEY
);

CREATE TABLE IF NOT EXISTS audit_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    category TEXT NOT NULL,
    action TEXT NOT NULL,
    phase TEXT NOT NULL,
    status TEXT NOT NULL,
    target TEXT NOT NULL,
    summary TEXT NOT NULL,
    details_json TEXT NOT NULL DEFAULT '{}',
    commit_sha TEXT,
    error_code TEXT,
    request_id TEXT
);

CREATE INDEX IF NOT EXISTS idx_audit_timestamp ON audit_events(timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_audit_category ON audit_events(category);

CREATE TABLE IF NOT EXISTS favorite_repos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    path TEXT NOT NULL UNIQUE,
    label TEXT NOT NULL,
    last_used_at TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS screenshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    url TEXT NOT NULL,
    viewport TEXT NOT NULL,
    color_scheme TEXT NOT NULL,
    full_page INTEGER NOT NULL DEFAULT 1,
    selector TEXT,
    file_path TEXT NOT NULL,
    http_status INTEGER,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_screenshots_created ON screenshots(created_at DESC);
"""


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class SQLiteStore:
    """Zero-dependency embedded SQLite store (WAL mode, async thread-offloaded)."""

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path

    @property
    def db_path(self) -> Path:
        return self._db_path

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self._db_path), timeout=5.0)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA foreign_keys=ON;")
            conn.execute("PRAGMA busy_timeout=5000;")
            with conn:
                yield conn
        finally:
            conn.close()

    def _init_sync(self) -> None:
        with self._connect() as conn:
            conn.executescript(_SCHEMA_SQL)
            conn.execute("INSERT OR IGNORE INTO schema_version(version) VALUES (1);")

    async def initialize(self) -> None:
        await asyncio.to_thread(self._init_sync)

    # ---------- Audit Events ----------

    def _log_audit_sync(
        self,
        *,
        category: str,
        action: str,
        phase: Literal["preview", "execute", "read"],
        status: Literal["success", "error", "blocked"],
        target: str,
        summary: str,
        details: Optional[dict[str, Any]],
        commit_sha: Optional[str],
        error_code: Optional[str],
        request_id: Optional[str],
    ) -> int:
        ts = _utc_now_iso()
        safe_summary = redact_secrets(summary)
        safe_details = redact_secrets(json.dumps(details or {}, default=str))
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO audit_events(
                    timestamp, category, action, phase, status, target,
                    summary, details_json, commit_sha, error_code, request_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ts,
                    category,
                    action,
                    phase,
                    status,
                    redact_secrets(target),
                    safe_summary,
                    safe_details,
                    commit_sha,
                    error_code,
                    request_id,
                ),
            )
            return int(cur.lastrowid or 0)

    async def log_audit(
        self,
        *,
        category: str,
        action: str,
        phase: Literal["preview", "execute", "read"],
        status: Literal["success", "error", "blocked"],
        target: str,
        summary: str,
        details: Optional[dict[str, Any]] = None,
        commit_sha: Optional[str] = None,
        error_code: Optional[str] = None,
        request_id: Optional[str] = None,
    ) -> int:
        return await asyncio.to_thread(
            self._log_audit_sync,
            category=category,
            action=action,
            phase=phase,
            status=status,
            target=target,
            summary=summary,
            details=details,
            commit_sha=commit_sha,
            error_code=error_code,
            request_id=request_id,
        )

    def _list_audit_sync(
        self,
        *,
        category: Optional[str],
        phase: Optional[str],
        status: Optional[str],
        search: Optional[str],
        limit: int,
        offset: int,
    ) -> tuple[list[AuditEvent], int]:
        where: list[str] = []
        params: list[Any] = []
        if category:
            where.append("category = ?")
            params.append(category)
        if phase:
            where.append("phase = ?")
            params.append(phase)
        if status:
            where.append("status = ?")
            params.append(status)
        if search:
            where.append("(action LIKE ? OR target LIKE ? OR summary LIKE ? OR commit_sha LIKE ?)")
            term = f"%{search}%"
            params.extend([term, term, term, term])
        where_sql = f"WHERE {' AND '.join(where)}" if where else ""
        with self._connect() as conn:
            total = int(
                conn.execute(f"SELECT COUNT(*) FROM audit_events {where_sql}", params).fetchone()[0]
            )
            rows = conn.execute(
                f"""
                SELECT * FROM audit_events
                {where_sql}
                ORDER BY id DESC
                LIMIT ? OFFSET ?
                """,
                [*params, limit, offset],
            ).fetchall()
        events = [
            AuditEvent(
                id=row["id"],
                timestamp=row["timestamp"],
                category=row["category"],
                action=row["action"],
                phase=row["phase"],
                status=row["status"],
                target=row["target"],
                summary=row["summary"],
                details=json.loads(row["details_json"] or "{}"),
                commit_sha=row["commit_sha"],
                error_code=row["error_code"],
                request_id=row["request_id"],
            )
            for row in rows
        ]
        return events, total

    async def list_audit(
        self,
        *,
        category: Optional[str] = None,
        phase: Optional[str] = None,
        status: Optional[str] = None,
        search: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[AuditEvent], int]:
        return await asyncio.to_thread(
            self._list_audit_sync,
            category=category,
            phase=phase,
            status=status,
            search=search,
            limit=limit,
            offset=offset,
        )

    # ---------- Favorite Repos ----------

    def _list_favorites_sync(self) -> list[FavoriteRepo]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM favorite_repos ORDER BY COALESCE(last_used_at, created_at) DESC, id DESC"
            ).fetchall()
        return [
            FavoriteRepo(
                id=row["id"],
                path=row["path"],
                label=row["label"],
                last_used_at=row["last_used_at"],
                created_at=row["created_at"],
            )
            for row in rows
        ]

    async def list_favorites(self) -> list[FavoriteRepo]:
        return await asyncio.to_thread(self._list_favorites_sync)

    def _upsert_favorite_sync(self, path: str, label: str) -> FavoriteRepo:
        now = _utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO favorite_repos(path, label, last_used_at, created_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(path) DO UPDATE SET label = excluded.label, last_used_at = excluded.last_used_at
                """,
                (path, label, now, now),
            )
            row = conn.execute("SELECT * FROM favorite_repos WHERE path = ?", (path,)).fetchone()
        return FavoriteRepo(
            id=row["id"],
            path=row["path"],
            label=row["label"],
            last_used_at=row["last_used_at"],
            created_at=row["created_at"],
        )

    async def upsert_favorite(self, path: str, label: str) -> FavoriteRepo:
        return await asyncio.to_thread(self._upsert_favorite_sync, path, label)

    def _delete_favorite_sync(self, fav_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM favorite_repos WHERE id = ?", (fav_id,))
            return cur.rowcount > 0

    async def delete_favorite(self, fav_id: int) -> bool:
        return await asyncio.to_thread(self._delete_favorite_sync, fav_id)

    # ---------- Screenshots ----------

    def _add_screenshot_sync(
        self,
        *,
        url: str,
        viewport: str,
        color_scheme: str,
        full_page: bool,
        selector: Optional[str],
        file_path: str,
        http_status: Optional[int],
    ) -> ScreenshotRecord:
        now = _utc_now_iso()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO screenshots(
                    url, viewport, color_scheme, full_page, selector, file_path, http_status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (url, viewport, color_scheme, 1 if full_page else 0, selector, file_path, http_status, now),
            )
            rec_id = int(cur.lastrowid or 0)
        return ScreenshotRecord(
            id=rec_id,
            url=url,
            viewport=viewport,
            color_scheme=color_scheme,
            full_page=full_page,
            selector=selector,
            file_path=file_path,
            image_url=f"/api/v1/screenshots/{rec_id}/image",
            http_status=http_status,
            created_at=now,
        )

    async def add_screenshot(
        self,
        *,
        url: str,
        viewport: str,
        color_scheme: str,
        full_page: bool,
        selector: Optional[str],
        file_path: str,
        http_status: Optional[int],
    ) -> ScreenshotRecord:
        return await asyncio.to_thread(
            self._add_screenshot_sync,
            url=url,
            viewport=viewport,
            color_scheme=color_scheme,
            full_page=full_page,
            selector=selector,
            file_path=file_path,
            http_status=http_status,
        )

    def _list_screenshots_sync(self, limit: int) -> list[ScreenshotRecord]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM screenshots ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [
            ScreenshotRecord(
                id=row["id"],
                url=row["url"],
                viewport=row["viewport"],
                color_scheme=row["color_scheme"],
                full_page=bool(row["full_page"]),
                selector=row["selector"],
                file_path=row["file_path"],
                image_url=f"/api/v1/screenshots/{row['id']}/image",
                http_status=row["http_status"],
                created_at=row["created_at"],
            )
            for row in rows
        ]

    async def list_screenshots(self, limit: int = 50) -> list[ScreenshotRecord]:
        return await asyncio.to_thread(self._list_screenshots_sync, limit)

    def _get_screenshot_sync(self, screenshot_id: int) -> Optional[ScreenshotRecord]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM screenshots WHERE id = ?", (screenshot_id,)).fetchone()
        if not row:
            return None
        return ScreenshotRecord(
            id=row["id"],
            url=row["url"],
            viewport=row["viewport"],
            color_scheme=row["color_scheme"],
            full_page=bool(row["full_page"]),
            selector=row["selector"],
            file_path=row["file_path"],
            image_url=f"/api/v1/screenshots/{row['id']}/image",
            http_status=row["http_status"],
            created_at=row["created_at"],
        )

    async def get_screenshot(self, screenshot_id: int) -> Optional[ScreenshotRecord]:
        return await asyncio.to_thread(self._get_screenshot_sync, screenshot_id)

    def _delete_screenshot_sync(self, screenshot_id: int) -> Optional[str]:
        with self._connect() as conn:
            row = conn.execute("SELECT file_path FROM screenshots WHERE id = ?", (screenshot_id,)).fetchone()
            if not row:
                return None
            conn.execute("DELETE FROM screenshots WHERE id = ?", (screenshot_id,))
            return str(row["file_path"])

    async def delete_screenshot(self, screenshot_id: int) -> Optional[str]:
        return await asyncio.to_thread(self._delete_screenshot_sync, screenshot_id)
