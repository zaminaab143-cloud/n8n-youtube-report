"""Application configuration.

Loads settings from environment variables and an optional ``.env`` file.
All secrets stay in the environment / ``.env`` and are never written to
the repository.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

try:  # python-dotenv is a core dependency but guard just in case.
    from dotenv import load_dotenv
except Exception:  # pragma: no cover
    load_dotenv = None  # type: ignore


def _default_home() -> Path:
    base = os.environ.get("YTSC_HOME")
    if base:
        p = Path(base).expanduser()
    else:
        p = Path.home() / ".ytsc"
    p.mkdir(parents=True, exist_ok=True)
    return p


@dataclass
class Settings:
    home: Path = field(default_factory=_default_home)
    ffmpeg_path: Optional[str] = None
    ffprobe_path: Optional[str] = None
    transcriber: str = "mock"
    whisper_model: str = "base"
    output_width: int = 1080
    output_height: int = 1920
    output_fps: int = 30
    output_preset: str = "medium"
    output_crf: int = 23
    youtube_client_secret_file: Optional[str] = None
    youtube_client_id: Optional[str] = None
    youtube_client_secret: Optional[str] = None
    youtube_scopes: list[str] = field(
        default_factory=lambda: [
            "https://www.googleapis.com/auth/youtube.upload",
            "https://www.googleapis.com/auth/youtube.readonly",
            "https://www.googleapis.com/auth/yt-analytics.readonly",
        ]
    )
    metadata_llm_provider: Optional[str] = None
    gemini_api_key: Optional[str] = None
    access_password: Optional[str] = None
    session_secret: Optional[str] = None
    public_deploy: bool = False
    cookie_secure: bool = False
    account_mode: bool = False
    signup_enabled: bool = False
    youtube_redirect_uri: Optional[str] = None
    max_upload_bytes: int = 2 * 1024 * 1024 * 1024
    user_storage_quota_bytes: int = 5 * 1024 * 1024 * 1024
    max_active_jobs_per_user: int = 10

    # Derived directories (populated by _finalize).
    db_path: Path = field(default_factory=lambda: Path(""))
    media_dir: Path = field(default_factory=lambda: Path(""))
    exports_dir: Path = field(default_factory=lambda: Path(""))
    logs_dir: Path = field(default_factory=lambda: Path(""))
    log_file: Optional[Path] = None

    def _finalize(self) -> None:
        self.db_path = self.home / "ytsc.db"
        self.media_dir = self.home / "media"
        self.exports_dir = self.home / "exports"
        self.logs_dir = self.home / "logs"
        for d in (self.media_dir, self.exports_dir, self.logs_dir):
            d.mkdir(parents=True, exist_ok=True)
        self.log_file = self.logs_dir / "ytsc.log"


def _load_env() -> None:
    if load_dotenv is not None:
        # Load .env from CWD or repo root if present (does not override real env).
        for cand in (Path.cwd() / ".env", Path(__file__).resolve().parents[1] / ".env"):
            if cand.exists():
                load_dotenv(cand, override=False)


_SETTINGS: Optional[Settings] = None


def get_settings(reload: bool = False) -> Settings:
    """Return the process-wide :class:`Settings` (singleton)."""
    global _SETTINGS
    if _SETTINGS is not None and not reload:
        return _SETTINGS

    _load_env()

    scopes_raw = os.environ.get("YTSC_YOUTUBE_SCOPES", "")
    scopes = [s.strip() for s in scopes_raw.split(",") if s.strip()] or [
        "https://www.googleapis.com/auth/youtube.upload",
        "https://www.googleapis.com/auth/youtube.readonly",
        "https://www.googleapis.com/auth/yt-analytics.readonly",
    ]

    s = Settings(
        ffmpeg_path=os.environ.get("YTSC_FFMPEG") or None,
        ffprobe_path=os.environ.get("YTSC_FFPROBE") or None,
        transcriber=os.environ.get("YTSC_TRANSCRIBER", "mock").strip().lower() or "mock",
        whisper_model=os.environ.get("YTSC_WHISPER_MODEL", "base").strip() or "base",
        output_width=int(os.environ.get("YTSC_OUTPUT_WIDTH", "1080")),
        output_height=int(os.environ.get("YTSC_OUTPUT_HEIGHT", "1920")),
        output_fps=int(os.environ.get("YTSC_OUTPUT_FPS", "30")),
        output_preset=os.environ.get("YTSC_OUTPUT_PRESET", "medium").strip() or "medium",
        output_crf=int(os.environ.get("YTSC_OUTPUT_CRF", "23")),
        youtube_client_secret_file=os.environ.get("YTSC_YOUTUBE_CLIENT_SECRET_FILE") or None,
        youtube_client_id=os.environ.get("YTSC_YOUTUBE_CLIENT_ID") or None,
        youtube_client_secret=os.environ.get("YTSC_YOUTUBE_CLIENT_SECRET") or None,
        youtube_scopes=scopes,
        metadata_llm_provider=os.environ.get("YTSC_METADATA_LLM_PROVIDER") or None,
        gemini_api_key=os.environ.get("YTSC_GEMINI_API_KEY") or None,
        access_password=os.environ.get("YTSC_ACCESS_PASSWORD") or None,
        session_secret=os.environ.get("YTSC_SESSION_SECRET") or None,
        public_deploy=os.environ.get("YTSC_PUBLIC_DEPLOY", "false").strip().lower() in ("1", "true", "yes"),
        cookie_secure=os.environ.get("YTSC_COOKIE_SECURE", "false").strip().lower() in ("1", "true", "yes"),
        account_mode=os.environ.get("YTSC_ACCOUNT_MODE", "false").strip().lower() in ("1", "true", "yes"),
        signup_enabled=os.environ.get("YTSC_SIGNUP_ENABLED", "false").strip().lower() in ("1", "true", "yes"),
        youtube_redirect_uri=os.environ.get("YTSC_YOUTUBE_REDIRECT_URI") or None,
        max_upload_bytes=max(1, int(os.environ.get("YTSC_MAX_UPLOAD_MB", "2048"))) * 1024 * 1024,
        user_storage_quota_bytes=max(1, int(os.environ.get("YTSC_USER_STORAGE_QUOTA_MB", "5120"))) * 1024 * 1024,
        max_active_jobs_per_user=max(1, int(os.environ.get("YTSC_MAX_ACTIVE_JOBS_PER_USER", "10"))),
    )
    if not s.youtube_client_secret_file:
        imported_client = s.home / "youtube_oauth_client.json"
        if imported_client.is_file():
            s.youtube_client_secret_file = str(imported_client)
    s._finalize()
    _SETTINGS = s
    return s


def reset_settings() -> None:
    """Clear the cached settings (used by tests)."""
    global _SETTINGS
    _SETTINGS = None
