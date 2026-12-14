"""Small local account registry for single-node multi-user deployments.

Passwords are scrypt-hashed; per-user media, OAuth tokens and SQLite databases
live in separate owner-only directories. This module deliberately does not
claim to implement email verification, password recovery, or SaaS billing.
"""
from __future__ import annotations

import hashlib
import re
import secrets
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

_EMAIL = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


class AccountStore:
    def __init__(self, db_path: str | Path):
        self.path = Path(db_path)
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            self.path.parent.chmod(0o700)
        except OSError:
            pass
        self._lock = threading.RLock()
        self.conn = sqlite3.connect(str(self.path), check_same_thread=False, timeout=30)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                password_salt BLOB NOT NULL,
                password_hash BLOB NOT NULL,
                created_at TEXT NOT NULL,
                disabled INTEGER NOT NULL DEFAULT 0
            );
        """)
        self.conn.commit()
        try:
            self.path.chmod(0o600)
        except OSError:
            pass

    @staticmethod
    def _derive(password: str, salt: bytes) -> bytes:
        return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32)

    def create_user(self, email: str, password: str) -> dict:
        email = str(email or "").strip().lower()
        if len(email) > 254 or not _EMAIL.fullmatch(email):
            raise ValueError("Enter a valid email address.")
        if not isinstance(password, str) or len(password) < 12 or len(password) > 1024:
            raise ValueError("Password must be 12–1024 characters.")
        salt = secrets.token_bytes(16)
        digest = self._derive(password, salt)
        user_id = secrets.token_hex(16)
        created = datetime.now(timezone.utc).isoformat()
        with self._lock:
            try:
                self.conn.execute(
                    "INSERT INTO users(id,email,password_salt,password_hash,created_at) VALUES(?,?,?,?,?)",
                    (user_id, email, salt, digest, created),
                )
                self.conn.commit()
            except sqlite3.IntegrityError as exc:
                self.conn.rollback()
                raise ValueError("An account with that email already exists.") from exc
        return {"id": user_id, "email": email, "created_at": created}

    def authenticate(self, email: str, password: str) -> Optional[dict]:
        if not isinstance(password, str) or len(password) > 1024:
            return None
        email = str(email or "").strip().lower()
        with self._lock:
            row = self.conn.execute(
                "SELECT id,email,password_salt,password_hash,created_at,disabled FROM users WHERE email=?",
                (email,),
            ).fetchone()
        if not row or row["disabled"]:
            # Keep the work factor comparable to a real account lookup.
            self._derive(password if isinstance(password, str) else "", b"\0" * 16)
            return None
        try:
            candidate = self._derive(password, row["password_salt"])
        except (TypeError, ValueError):
            return None
        if not secrets.compare_digest(candidate, row["password_hash"]):
            return None
        return {"id": row["id"], "email": row["email"], "created_at": row["created_at"]}

    def get_user(self, user_id: str) -> Optional[dict]:
        with self._lock:
            row = self.conn.execute(
                "SELECT id,email,created_at FROM users WHERE id=? AND disabled=0", (user_id,)
            ).fetchone()
        return dict(row) if row else None

    def close(self) -> None:
        with self._lock:
            self.conn.close()
