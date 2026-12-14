"""SQLite-backed local storage for the studio.

Stores imported videos, detected/edited segments, the production queue, and
finished exports. No video files are ever deleted automatically.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from ..errors import QueueError
from ..logging_setup import get_logger

logger = get_logger(__name__)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS videos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    path TEXT NOT NULL,
    duration REAL DEFAULT 0,
    width INTEGER DEFAULT 0,
    height INTEGER DEFAULT 0,
    fps REAL DEFAULT 0,
    size_bytes INTEGER DEFAULT 0,
    status TEXT DEFAULT 'imported',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS segments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    video_id INTEGER NOT NULL,
    start REAL NOT NULL,
    end REAL NOT NULL,
    label TEXT,
    output_path TEXT,
    status TEXT DEFAULT 'pending',
    created_at TEXT NOT NULL,
    FOREIGN KEY(video_id) REFERENCES videos(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    kind TEXT NOT NULL,
    payload TEXT DEFAULT '{}',
    status TEXT DEFAULT 'queued',
    progress REAL DEFAULT 0,
    message TEXT DEFAULT '',
    result TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS exports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id INTEGER,
    segment_id INTEGER,
    path TEXT NOT NULL,
    caption_style TEXT,
    layout TEXT,
    has_music INTEGER DEFAULT 0,
    music_path TEXT,
    metadata_json TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS metadata (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ref_type TEXT NOT NULL,
    ref_id INTEGER NOT NULL,
    draft_json TEXT NOT NULL,
    approved INTEGER DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT
);
CREATE TABLE IF NOT EXISTS publish_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    metadata_id INTEGER NOT NULL UNIQUE,
    video_id TEXT,
    video_url TEXT,
    status TEXT NOT NULL,
    scheduled INTEGER NOT NULL DEFAULT 0,
    result_json TEXT,
    error TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS analytics_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    video_id TEXT NOT NULL,
    start_date TEXT NOT NULL,
    end_date TEXT NOT NULL,
    available INTEGER NOT NULL DEFAULT 0,
    report_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS analytics_reports_video_date ON analytics_reports(video_id, created_at);
CREATE TABLE IF NOT EXISTS artifacts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id INTEGER NOT NULL,
    kind TEXT NOT NULL,
    path TEXT NOT NULL,
    size_bytes INTEGER NOT NULL DEFAULT 0,
    drive_file_id TEXT,
    drive_file_url TEXT,
    created_at TEXT NOT NULL,
    UNIQUE(job_id, kind, path),
    FOREIGN KEY(job_id) REFERENCES jobs(id) ON DELETE CASCADE
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class Video:
    id: int
    title: str
    path: str
    duration: float = 0.0
    width: int = 0
    height: int = 0
    fps: float = 0.0
    size_bytes: int = 0
    status: str = "imported"
    created_at: str = ""

    def as_dict(self) -> dict:
        return {
            "id": self.id, "title": self.title, "path": self.path,
            "duration": self.duration, "width": self.width, "height": self.height,
            "fps": self.fps, "size_bytes": self.size_bytes,
            "status": self.status, "created_at": self.created_at,
        }


@dataclass
class Segment:
    id: int
    video_id: int
    start: float
    end: float
    label: Optional[str] = None
    output_path: Optional[str] = None
    status: str = "pending"
    created_at: str = ""

    @property
    def duration(self) -> float:
        return max(0.0, self.end - self.start)

    def as_dict(self) -> dict:
        return {
            "id": self.id, "video_id": self.video_id, "start": round(self.start, 3),
            "end": round(self.end, 3), "duration": round(self.duration, 3),
            "label": self.label, "output_path": self.output_path,
            "status": self.status, "created_at": self.created_at,
        }


@dataclass
class Job:
    id: int
    name: str
    kind: str
    payload: dict = field(default_factory=dict)
    status: str = "queued"
    progress: float = 0.0
    message: str = ""
    result: Optional[str] = None
    created_at: str = ""
    updated_at: str = ""

    def as_dict(self) -> dict:
        return {
            "id": self.id, "name": self.name, "kind": self.kind,
            "payload": self.payload, "status": self.status,
            "progress": self.progress, "message": self.message,
            "result": self.result, "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


class Storage:
    """Thin SQLite wrapper with schema migration and CRUD helpers."""

    def __init__(self, db_path: str | Path):
        self.db_path = str(db_path)
        self._lock = threading.Lock()
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self._migrate()

    def _migrate(self) -> None:
        with self._lock:
            self.conn.executescript(_SCHEMA)
            self.conn.commit()

    # ---- videos -------------------------------------------------------
    def add_video(self, title: str, path: str, **info) -> Video:
        with self._lock:
            cur = self.conn.execute(
                """INSERT INTO videos
                   (title, path, duration, width, height, fps, size_bytes, status, created_at)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                (title, path, info.get("duration", 0), info.get("width", 0),
                 info.get("height", 0), info.get("fps", 0), info.get("size_bytes", 0),
                 info.get("status", "imported"), _now()),
            )
            self.conn.commit()
            vid = cur.lastrowid
        return self.get_video(vid)

    def get_video(self, video_id: int) -> Optional[Video]:
        with self._lock:
            row = self.conn.execute(
                "SELECT * FROM videos WHERE id=?", (video_id,)
            ).fetchone()
        return self._row_to_video(row) if row else None

    def list_videos(self) -> list[Video]:
        with self._lock:
            rows = self.conn.execute(
                "SELECT * FROM videos ORDER BY created_at DESC"
            ).fetchall()
        return [self._row_to_video(r) for r in rows]

    def update_video_status(self, video_id: int, status: str) -> None:
        with self._lock:
            self.conn.execute(
                "UPDATE videos SET status=? WHERE id=?", (status, video_id)
            )
            self.conn.commit()

    @staticmethod
    def _row_to_video(row) -> Video:
        return Video(
            id=row["id"], title=row["title"], path=row["path"],
            duration=row["duration"], width=row["width"], height=row["height"],
            fps=row["fps"], size_bytes=row["size_bytes"], status=row["status"],
            created_at=row["created_at"],
        )

    # ---- segments -----------------------------------------------------
    def add_segment(self, video_id: int, start: float, end: float,
                    label: Optional[str] = None) -> Segment:
        with self._lock:
            cur = self.conn.execute(
                """INSERT INTO segments (video_id, start, end, label, status, created_at)
                   VALUES (?,?,?,?,?,?)""",
                (video_id, start, end, label, "pending", _now()),
            )
            self.conn.commit()
            sid = cur.lastrowid
        return self.get_segment(sid)

    def get_segment(self, segment_id: int) -> Optional[Segment]:
        with self._lock:
            row = self.conn.execute(
                "SELECT * FROM segments WHERE id=?", (segment_id,)
            ).fetchone()
        return self._row_to_segment(row) if row else None

    def list_segments(self, video_id: Optional[int] = None) -> list[Segment]:
        with self._lock:
            if video_id is None:
                rows = self.conn.execute(
                    "SELECT * FROM segments ORDER BY id"
                ).fetchall()
            else:
                rows = self.conn.execute(
                    "SELECT * FROM segments WHERE video_id=? ORDER BY id",
                    (video_id,),
                ).fetchall()
        return [self._row_to_segment(r) for r in rows]

    def update_segment(self, segment_id: int, **fields) -> None:
        allowed = {"start", "end", "label", "output_path", "status"}
        sets = {k: v for k, v in fields.items() if k in allowed}
        if not sets:
            return
        cols = ", ".join(f"{k}=?" for k in sets)
        with self._lock:
            self.conn.execute(
                f"UPDATE segments SET {cols} WHERE id=?",
                (*sets.values(), segment_id),
            )
            self.conn.commit()

    @staticmethod
    def _row_to_segment(row) -> Segment:
        return Segment(
            id=row["id"], video_id=row["video_id"], start=row["start"],
            end=row["end"], label=row["label"], output_path=row["output_path"],
            status=row["status"], created_at=row["created_at"],
        )

    # ---- jobs (production queue) --------------------------------------
    def add_job(self, name: str, kind: str, payload: dict | None = None) -> Job:
        with self._lock:
            cur = self.conn.execute(
                """INSERT INTO jobs (name, kind, payload, status, progress, message, created_at, updated_at)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (name, kind, json.dumps(payload or {}), "queued", 0.0, "",
                 _now(), _now()),
            )
            self.conn.commit()
            jid = cur.lastrowid
        return self.get_job(jid)

    def get_job(self, job_id: int) -> Optional[Job]:
        with self._lock:
            row = self.conn.execute(
                "SELECT * FROM jobs WHERE id=?", (job_id,)
            ).fetchone()
        if not row:
            return None
        return Job(
            id=row["id"], name=row["name"], kind=row["kind"],
            payload=json.loads(row["payload"] or "{}"), status=row["status"],
            progress=row["progress"], message=row["message"],
            result=row["result"], created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def claim_job(self, job_id: int) -> bool:
        """Atomically claim a queued/failed job so concurrent requests do not duplicate work."""
        with self._lock:
            cur = self.conn.execute(
                "UPDATE jobs SET status='running', progress=0, message='Starting', updated_at=? "
                "WHERE id=? AND status IN ('queued','failed')",
                (_now(), job_id),
            )
            self.conn.commit()
        return cur.rowcount == 1

    def update_job(self, job_id: int, status: Optional[str] = None,
                   progress: Optional[float] = None, message: Optional[str] = None,
                   result: Optional[Any] = None) -> None:
        sets: dict[str, Any] = {"updated_at": _now()}
        if status is not None:
            sets["status"] = status
        if progress is not None:
            sets["progress"] = progress
        if message is not None:
            sets["message"] = message
        if result is not None:
            sets["result"] = result if isinstance(result, str) else json.dumps(result)
        cols = ", ".join(f"{k}=?" for k in sets)
        with self._lock:
            self.conn.execute(
                f"UPDATE jobs SET {cols} WHERE id=?", (*sets.values(), job_id)
            )
            self.conn.commit()

    def list_jobs(self, status: Optional[str] = None) -> list[Job]:
        with self._lock:
            if status:
                rows = self.conn.execute(
                    "SELECT * FROM jobs WHERE status=? ORDER BY id", (status,)
                ).fetchall()
            else:
                rows = self.conn.execute(
                    "SELECT * FROM jobs ORDER BY id DESC"
                ).fetchall()
        out = []
        for r in rows:
            out.append(Job(
                id=r["id"], name=r["name"], kind=r["kind"],
                payload=json.loads(r["payload"] or "{}"), status=r["status"],
                progress=r["progress"], message=r["message"], result=r["result"],
                created_at=r["created_at"], updated_at=r["updated_at"],
            ))
        return out

    # ---- exports ------------------------------------------------------
    def add_export(self, path: str, job_id: Optional[int] = None,
                   segment_id: Optional[int] = None, **info) -> int:
        with self._lock:
            cur = self.conn.execute(
                """INSERT INTO exports
                   (job_id, segment_id, path, caption_style, layout, has_music, music_path, metadata_json, created_at)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                (job_id, segment_id, path, info.get("caption_style"),
                 info.get("layout"), 1 if info.get("has_music") else 0,
                 info.get("music_path"), info.get("metadata_json"),
                 _now()),
            )
            self.conn.commit()
            return cur.lastrowid

    def list_exports(self) -> list[dict]:
        with self._lock:
            rows = self.conn.execute(
                "SELECT * FROM exports ORDER BY id DESC"
            ).fetchall()
        return [dict(r) for r in rows]

    def get_export(self, export_id: int) -> Optional[dict]:
        with self._lock:
            row = self.conn.execute(
                "SELECT * FROM exports WHERE id=?", (export_id,)
            ).fetchone()
        return dict(row) if row else None

    # ---- metadata -----------------------------------------------------
    def save_metadata(self, ref_type: str, ref_id: int, draft_json: str,
                      approved: bool = False) -> int:
        with self._lock:
            cur = self.conn.execute(
                """INSERT INTO metadata (ref_type, ref_id, draft_json, approved, created_at)
                   VALUES (?,?,?,?,?)""",
                (ref_type, ref_id, draft_json, 1 if approved else 0, _now()),
            )
            self.conn.commit()
            return cur.lastrowid

    def get_latest_metadata(self, ref_type: str, ref_id: int) -> Optional[dict]:
        with self._lock:
            row = self.conn.execute(
                """SELECT * FROM metadata WHERE ref_type=? AND ref_id=?
                   ORDER BY id DESC LIMIT 1""",
                (ref_type, ref_id),
            ).fetchone()
        return self._metadata_row(row) if row else None

    def get_metadata(self, metadata_id: int) -> Optional[dict]:
        with self._lock:
            row = self.conn.execute(
                "SELECT * FROM metadata WHERE id=?", (metadata_id,)
            ).fetchone()
        return self._metadata_row(row) if row else None

    @staticmethod
    def _metadata_row(row) -> dict:
        return {"id": row["id"], "ref_type": row["ref_type"],
                "ref_id": row["ref_id"], "draft": json.loads(row["draft_json"]),
                "approved": bool(row["approved"]), "created_at": row["created_at"]}

    def approve_metadata(self, metadata_id: int, approved: bool = True) -> bool:
        with self._lock:
            cur = self.conn.execute(
                "UPDATE metadata SET approved=? WHERE id=?",
                (1 if approved else 0, metadata_id),
            )
            self.conn.commit()
        return cur.rowcount > 0

    def update_metadata(self, metadata_id: int, draft_json: str) -> bool:
        with self._lock:
            cur = self.conn.execute(
                "UPDATE metadata SET draft_json=?, approved=0 WHERE id=?",
                (draft_json, metadata_id),
            )
            self.conn.commit()
        return cur.rowcount > 0

    # ---- publishing and analytics lifecycle --------------------------
    def claim_publish(self, metadata_id: int) -> tuple[bool, Optional[dict]]:
        """Claim one approved draft for upload; prevent concurrent/repeat uploads."""
        now = _now()
        with self._lock:
            self.conn.execute("BEGIN IMMEDIATE")
            row = self.conn.execute(
                "SELECT * FROM publish_records WHERE metadata_id=?", (metadata_id,)
            ).fetchone()
            if row:
                self.conn.rollback()
                return False, self._publish_row(row)
            else:
                self.conn.execute(
                    "INSERT INTO publish_records(metadata_id,status,created_at,updated_at) VALUES(?,?,?,?)",
                    (metadata_id, "uploading", now, now),
                )
            self.conn.commit()
        return True, None

    def finish_publish(self, metadata_id: int, result: Optional[dict] = None,
                       error: Optional[str] = None) -> None:
        result = result or {}
        # An exception may happen after YouTube accepted a resumable upload. Mark
        # it unknown and fail closed; never retry the same metadata id blindly.
        status = "uploaded" if not error else "unknown"
        with self._lock:
            self.conn.execute(
                """UPDATE publish_records SET status=?, video_id=?, video_url=?, scheduled=?,
                   result_json=?, error=?, updated_at=? WHERE metadata_id=?""",
                (status, result.get("video_id"), result.get("url"),
                 int(bool(result.get("scheduled"))), json.dumps(result) if result else None,
                 error, _now(), metadata_id),
            )
            self.conn.commit()

    @staticmethod
    def _publish_row(row) -> dict:
        item = dict(row)
        item["scheduled"] = bool(item["scheduled"])
        item["result"] = json.loads(item.pop("result_json") or "null")
        return item

    def get_publish_for_metadata(self, metadata_id: int) -> Optional[dict]:
        with self._lock:
            row = self.conn.execute(
                "SELECT * FROM publish_records WHERE metadata_id=?", (metadata_id,)
            ).fetchone()
        return self._publish_row(row) if row else None

    def list_publishes(self) -> list[dict]:
        with self._lock:
            rows = self.conn.execute("SELECT * FROM publish_records ORDER BY id DESC").fetchall()
        return [self._publish_row(r) for r in rows]

    def add_artifact(self, job_id: int, kind: str, path: str, **remote) -> int:
        artifact_path = Path(path).expanduser()
        size = artifact_path.stat().st_size if artifact_path.is_file() else 0
        with self._lock:
            self.conn.execute(
                """INSERT INTO artifacts(job_id,kind,path,size_bytes,drive_file_id,drive_file_url,created_at)
                   VALUES(?,?,?,?,?,?,?) ON CONFLICT(job_id,kind,path) DO UPDATE SET
                   size_bytes=excluded.size_bytes, drive_file_id=excluded.drive_file_id,
                   drive_file_url=excluded.drive_file_url""",
                (job_id, kind, str(artifact_path), size, remote.get("drive_file_id"),
                 remote.get("drive_file_url"), _now()),
            )
            row = self.conn.execute(
                "SELECT id FROM artifacts WHERE job_id=? AND kind=? AND path=?",
                (job_id, kind, str(artifact_path)),
            ).fetchone()
            self.conn.commit()
        return int(row["id"])

    def list_artifacts(self, job_id: int) -> list[dict]:
        with self._lock:
            rows = self.conn.execute(
                "SELECT * FROM artifacts WHERE job_id=? ORDER BY id", (job_id,)
            ).fetchall()
        return [dict(r) for r in rows]

    def save_analytics_report(self, video_id: str, start_date: str, end_date: str,
                              report: dict) -> int:
        with self._lock:
            cur = self.conn.execute(
                """INSERT INTO analytics_reports(video_id,start_date,end_date,available,report_json,created_at)
                   VALUES(?,?,?,?,?,?)""",
                (video_id, start_date, end_date, int(bool(report.get("available"))),
                 json.dumps(report), _now()),
            )
            self.conn.commit()
            return cur.lastrowid

    def list_analytics_reports(self, video_id: Optional[str] = None) -> list[dict]:
        with self._lock:
            if video_id:
                rows = self.conn.execute(
                    "SELECT * FROM analytics_reports WHERE video_id=? ORDER BY id DESC", (video_id,)
                ).fetchall()
            else:
                rows = self.conn.execute("SELECT * FROM analytics_reports ORDER BY id DESC").fetchall()
        return [{"id": r["id"], "video_id": r["video_id"], "start_date": r["start_date"],
                 "end_date": r["end_date"], "available": bool(r["available"]),
                 "report": json.loads(r["report_json"]), "created_at": r["created_at"]}
                for r in rows]

    # ---- settings -----------------------------------------------------
    def set_setting(self, key: str, value: str) -> None:
        with self._lock:
            self.conn.execute(
                "INSERT INTO settings(key, value) VALUES(?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, value),
            )
            self.conn.commit()

    def get_setting(self, key: str, default: Optional[str] = None) -> Optional[str]:
        with self._lock:
            row = self.conn.execute(
                "SELECT value FROM settings WHERE key=?", (key,)
            ).fetchone()
        return row["value"] if row else default

    def close(self) -> None:
        self.conn.close()
