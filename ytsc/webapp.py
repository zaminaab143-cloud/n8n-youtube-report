"""Flask web application: REST API + lightweight static UI.

The UI (``web/``) is plain HTML/CSS/JS with no build step, so it runs on
low-resource machines. All heavy lifting happens in the ``ytsc`` package.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import secrets
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit
from typing import Optional

from flask import Flask, g, has_request_context, jsonify, redirect, render_template_string, request, send_from_directory, session
from werkzeug.utils import secure_filename

from . import __version__
from .automation.batch import batch_process, batch_process_many
from .automation.queue import ProductionQueue
from .config import Settings, get_settings
from .errors import YtscError
from .logging_setup import get_logger
from .metadata.generator import generate_metadata
from .pipeline import ShortConfig
from .storage.db import Storage
from .subtitles.ass import build_ass
from .subtitles.srt import write_srt, transcript_to_srt
from .transcription.base import Transcript
from .transcription.factory import get_transcriber
from .video.convert import VALID_LAYOUTS
from .video.cut import cut_segment
from .video.detect import detect_segments
from .video.probe import probe

logger = get_logger(__name__)

SUPPORTED_TRANSCRIPTION_LANGUAGES = {
    "auto", "en", "hi", "ur", "pa", "bn", "ta", "te", "mr", "gu",
    "es", "fr", "ar", "zh", "ja", "ko", "pt", "ru", "de", "it",
}


class _RequestStorageProxy:
    """Route existing storage operations to the authenticated user's SQLite DB."""
    def __init__(self, fallback=None):
        self.fallback = fallback

    def __getattr__(self, name):
        tenant = getattr(g, "tenant_storage", None) if has_request_context() else None
        target = tenant or self.fallback
        if target is None:
            raise RuntimeError("No tenant storage in the current request")
        return getattr(target, name)


class _RequestQueueProxy:
    """Build a queue against the current tenant's isolated export directory."""
    def __init__(self, storage_proxy, fallback_settings):
        self.storage_proxy = storage_proxy
        self.settings = fallback_settings

    def __getattr__(self, name):
        tenant_home = getattr(g, "tenant_home", None) if has_request_context() else None
        workdir = str(tenant_home / "exports") if tenant_home else str(self.settings.exports_dir)
        queue = ProductionQueue(self.storage_proxy, workdir=workdir)
        return getattr(queue, name)


def _web_dir(settings: Settings) -> Path:
    env = os.environ.get("YTSC_WEB_DIR")
    if env:
        return Path(env)
    # Source checkout during development.
    cand = Path(__file__).resolve().parents[1] / "web"
    if cand.exists():
        return cand
    # Wheel installation (assets installed under sys.prefix/share).
    import sysconfig
    installed = Path(sysconfig.get_path("data")) / "share" / "youtube-studio-core" / "web"
    if (installed / "index.html").is_file():
        return installed
    return Path(__file__).resolve().parent / "web"


def create_app(storage: Optional[Storage] = None, settings: Optional[Settings] = None) -> Flask:
    settings = settings or get_settings()
    web = _web_dir(settings)

    if settings.public_deploy and (not settings.account_mode or not settings.session_secret or not settings.cookie_secure):
        raise RuntimeError("Public multi-user deployment requires YTSC_ACCOUNT_MODE=true, YTSC_SESSION_SECRET, and YTSC_COOKIE_SECURE=true")
    if settings.account_mode and not settings.session_secret:
        raise RuntimeError("Set YTSC_SESSION_SECRET whenever YTSC_ACCOUNT_MODE is enabled")
    if settings.access_password and not settings.session_secret:
        raise RuntimeError("Set YTSC_SESSION_SECRET whenever YTSC_ACCESS_PASSWORD is enabled")

    accounts = None
    if settings.account_mode:
        from .storage.accounts import AccountStore
        accounts = AccountStore(settings.home / "accounts.sqlite3")
        storage = _RequestStorageProxy()
        queue = _RequestQueueProxy(storage, settings)
    else:
        storage = storage or Storage(settings.db_path)
        queue = ProductionQueue(storage)

    app = Flask(__name__, static_folder=None)
    app.secret_key = settings.session_secret or secrets.token_hex(32)
    if settings.public_deploy:
        from werkzeug.middleware.proxy_fix import ProxyFix
        # Public Compose binds Gunicorn to loopback behind one trusted TLS proxy.
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_port=1)
    app.config.update(
        MAX_CONTENT_LENGTH=settings.max_upload_bytes,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SECURE=settings.cookie_secure,
        SESSION_COOKIE_SAMESITE="Lax",
        PERMANENT_SESSION_LIFETIME=12 * 60 * 60,
    )
    login_failures = {}
    oauth_flow_lock = threading.Lock()
    oauth_flow_state = {"running": False, "error": None}

    def tenant_home():
        if settings.account_mode and has_request_context():
            return g.tenant_home
        return settings.home

    def tenant_media_dir():
        path = tenant_home() / "media" if settings.account_mode else settings.media_dir
        path.mkdir(parents=True, exist_ok=True, mode=0o700)
        return path

    def tenant_usage_bytes():
        if not settings.account_mode:
            return 0
        total = 0
        try:
            for item in tenant_home().rglob("*"):
                if item.is_file():
                    total += item.stat().st_size
        except OSError:
            return settings.user_storage_quota_bytes
        return total

    def enforce_tenant_limits(*, new_job=False, incoming_bytes=0):
        if not settings.account_mode:
            return None
        if tenant_usage_bytes() + incoming_bytes > settings.user_storage_quota_bytes:
            return jsonify({"error": "account storage quota exceeded"}), 413
        if new_job:
            active = sum(1 for job in storage.list_jobs() if job.status in ("queued", "running"))
            if active >= settings.max_active_jobs_per_user:
                return jsonify({"error": "account active-job limit reached"}), 429
        return None

    def tenant_exports_dir():
        return tenant_home() / "exports" if settings.account_mode else settings.exports_dir

    @app.before_request
    def require_access_and_same_origin_writes():
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            origin = request.headers.get("Origin")
            referer = request.headers.get("Referer")
            source = origin or referer
            if settings.public_deploy and not source:
                return jsonify({"error": "Request origin is required"}), 403
            if source:
                try:
                    source_host = urlsplit(source).netloc.lower()
                except ValueError:
                    source_host = ""
                if not source_host or source_host != request.host.lower():
                    return jsonify({"error": "Cross-origin request blocked"}), 403
        if request.endpoint in ("login", "register", "health"):
            return None
        if settings.account_mode:
            user_id = session.get("user_id")
            user = accounts.get_user(user_id) if isinstance(user_id, str) else None
            if not user:
                session.clear()
                if request.path.startswith("/api/"):
                    return jsonify({"error": "Authentication required", "login": "/login"}), 401
                return redirect("/login?next=" + request.path)
            if not re.fullmatch(r"[0-9a-f]{32}", user["id"]):
                session.clear()
                return jsonify({"error": "Invalid account session"}), 401
            root = settings.home / "users" / user["id"]
            root.mkdir(parents=True, exist_ok=True, mode=0o700)
            for child in ("media", "exports", "logs"):
                child_path = root / child
                child_path.mkdir(parents=True, exist_ok=True, mode=0o700)
                try:
                    child_path.chmod(0o700)
                except OSError:
                    pass
            try:
                root.chmod(0o700)
            except OSError:
                pass
            g.tenant_home = root
            g.current_user = user
            g.tenant_storage = Storage(root / "ytsc.sqlite3")
            return None
        if not settings.access_password or session.get("authenticated") is True:
            return None
        if request.path.startswith("/api/"):
            return jsonify({"error": "Authentication required", "login": "/login"}), 401
        return redirect("/login?next=" + request.path)

    @app.teardown_request
    def close_tenant_storage(_exc):
        tenant_db = getattr(g, "tenant_storage", None)
        if tenant_db is not None:
            tenant_db.close()

    def safe_local_media_path(raw_path):
        """Resolve a media path and keep authenticated tenants inside their own area."""
        try:
            path = Path(raw_path).expanduser().resolve(strict=True)
            if not path.is_file():
                return None
            if settings.account_mode:
                roots = (tenant_media_dir().resolve(), tenant_exports_dir().resolve())
                if not any(path.is_relative_to(root) for root in roots):
                    return None
            elif settings.access_password or settings.public_deploy:
                roots = (settings.media_dir.resolve(), settings.exports_dir.resolve())
                if not any(path.is_relative_to(root) for root in roots):
                    return None
            return path
        except (OSError, TypeError, ValueError, RuntimeError):
            return None

    def validate_tenant_config(config):
        if not config.music_path or not (settings.account_mode or settings.access_password or settings.public_deploy):
            return None
        music = safe_local_media_path(config.music_path)
        if music is None or not music.is_relative_to(tenant_media_dir().resolve()):
            return "Music must be uploaded into your own managed media directory."
        config.music_path = str(music)
        return None

    def apply_transcriber_defaults(config):
        config.transcriber = config.transcriber or storage.get_setting("transcriber", settings.transcriber)
        config.whisper_model = config.whisper_model or storage.get_setting("whisper_model", settings.whisper_model)
        config.transcription_language = config.transcription_language or storage.get_setting("transcription_language", "en")
        if config.transcription_language not in SUPPORTED_TRANSCRIPTION_LANGUAGES:
            return "Choose a supported transcription language or automatic detection."
        if config.transcriber not in ("mock", "whisper"):
            return "Choose either the local mock/demo engine or Whisper."
        if config.transcriber == "whisper" and importlib.util.find_spec("faster_whisper") is None:
            return "Whisper is not installed in this Python environment. Install the [whisper] extra and restart the app."
        if config.whisper_model not in ("tiny", "base", "small", "medium", "large"):
            return "Whisper model must be tiny, base, small, medium, or large."
        return None

    def err(code, message):
        return jsonify({"error": message}), code

    def _attempts_for(ip, now):
        if ip not in login_failures and len(login_failures) >= 2048:
            for key, attempts in list(login_failures.items()):
                live = [t for t in attempts if now - t < 900]
                if live:
                    login_failures[key] = live
                else:
                    login_failures.pop(key, None)
                if len(login_failures) < 1024:
                    break
            if len(login_failures) >= 4096:
                login_failures.pop(next(iter(login_failures)))
        recent = [t for t in login_failures.get(ip, []) if now - t < 900]
        login_failures[ip] = recent
        return recent

    def _auth_page(token, dest, error="", register=False):
        page = '''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{{heading}} · YouTube Studio</title><style>
        *{box-sizing:border-box}body{margin:0;background:#0b1220;color:#edf2fa;font:16px system-ui;min-height:100vh;display:grid;place-items:center}.card{width:min(420px,92vw);padding:32px;background:#131e30;border:1px solid #293952;border-radius:16px;box-shadow:0 18px 60px #0006}h1{margin:0 0 8px;font-size:24px}p{color:#aebbd0;line-height:1.5}label{display:block;margin:18px 0 8px}input{width:100%;padding:12px;border:1px solid #40516d;border-radius:8px;background:#0b1220;color:white}button{width:100%;margin-top:16px;padding:12px;background:#3975e8;color:white;border:0;border-radius:8px;font-weight:700;cursor:pointer}.err{color:#ff9d9d;min-height:1.5em}a{color:#8bb3ff}</style><main class="card"><h1>YouTube Studio Core</h1><p>{{heading}} to your private workspace.</p><form method="post"><input type="hidden" name="csrf" value="{{token}}"><input type="hidden" name="next" value="{{dest}}">{% if account_mode %}<label for="email">Email</label><input id="email" name="email" type="email" autocomplete="email" required autofocus>{% endif %}<label for="password">Password{% if register %} (at least 12 characters){% endif %}</label><input id="password" name="password" type="password" autocomplete="{% if register %}new-password{% else %}current-password{% endif %}" required autofocus><div class="err" role="alert">{{error}}</div><button type="submit">{{heading}}</button></form>{% if account_mode and signup_enabled and not register %}<p>New here? <a href="/register">Create an account</a></p>{% endif %}<p>Each account has its own media, database, and YouTube OAuth token. Sign in only over HTTPS.</p></main></html>'''
        response = app.make_response(render_template_string(
            page, token=token, dest=dest, error=error,
            heading="Create account" if register else "Sign in",
            account_mode=settings.account_mode, signup_enabled=settings.signup_enabled,
            register=register,
        ))
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if not settings.account_mode and not settings.access_password:
            return redirect("/")
        client_ip = request.remote_addr or "unknown"
        now = time.time()
        recent = _attempts_for(client_ip, now)
        if request.method == "POST" and len(recent) >= 8:
            return "Too many login attempts. Wait 15 minutes and try again.", 429
        token = session.setdefault("login_csrf", secrets.token_urlsafe(24))
        dest = request.values.get("next", "/")
        if not dest.startswith("/") or dest.startswith("//") or "\\\\" in dest:
            dest = "/"
        error = ""
        if request.method == "POST":
            if not secrets.compare_digest(str(token), request.form.get("csrf", "")):
                return "Invalid login form. Reload the page and try again.", 400
            supplied = request.form.get("password", "")
            user = accounts.authenticate(request.form.get("email", ""), supplied) if settings.account_mode else None
            valid = bool(user) if settings.account_mode else secrets.compare_digest(supplied, settings.access_password)
            if valid:
                login_failures.pop(client_ip, None)
                session.clear()
                session.permanent = True
                if settings.account_mode:
                    session["user_id"] = user["id"]
                else:
                    session["authenticated"] = True
                return redirect(dest)
            recent.append(now)
            login_failures[client_ip] = recent
            error = "Sign-in failed. Check your email and password."
        return _auth_page(token, dest, error)

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if not settings.account_mode or not settings.signup_enabled:
            return err(404, "Sign-up is disabled")
        if session.get("user_id"):
            return redirect("/")
        client_ip = "signup:" + (request.remote_addr or "unknown")
        now = time.time()
        recent = _attempts_for(client_ip, now)
        if request.method == "POST" and len(recent) >= 8:
            return "Too many sign-up attempts. Wait 15 minutes and try again.", 429
        token = session.setdefault("signup_csrf", secrets.token_urlsafe(24))
        dest = request.values.get("next", "/")
        if not dest.startswith("/") or dest.startswith("//") or "\\\\" in dest:
            dest = "/"
        if request.method == "POST":
            if not secrets.compare_digest(str(token), request.form.get("csrf", "")):
                return "Invalid registration form. Reload the page and try again.", 400
            recent.append(now)
            login_failures[client_ip] = recent
            try:
                user = accounts.create_user(request.form.get("email", ""), request.form.get("password", ""))
            except ValueError as exc:
                return _auth_page(token, dest, str(exc), register=True)
            session.clear()
            session.permanent = True
            session["user_id"] = user["id"]
            return redirect(dest)
        return _auth_page(token, dest, register=True)

    @app.post("/logout")
    def logout():
        session.clear()
        return redirect("/login")

    @app.errorhandler(413)
    def upload_too_large(_exc):
        return jsonify({"error": f"Upload exceeds the configured limit ({settings.max_upload_bytes // (1024 * 1024)} MB)"}), 413

    # ---------------- API ----------------
    @app.get("/api/health")
    def health():
        return jsonify({"status": "ok", "version": __version__})

    @app.get("/api/account")
    def account_info():
        if settings.account_mode:
            return jsonify({"email": g.current_user["email"], "user_id": g.current_user["id"]})
        return jsonify({"account_mode": False})

    @app.get("/api/integrations")
    def integrations_status():
        from .youtube.auth import is_authenticated
        configured_file = Path(settings.youtube_client_secret_file).expanduser() if settings.youtube_client_secret_file else settings.home / "youtube_oauth_client.json"
        with oauth_flow_lock:
            flow_state = dict(oauth_flow_state)
        connected = is_authenticated(settings=settings)
        client_configured = (
            bool(settings.youtube_redirect_uri and ((settings.youtube_client_id and settings.youtube_client_secret)
                 or configured_file.is_file())) if settings.account_mode else
            bool(configured_file.is_file() or (settings.youtube_client_id and settings.youtube_client_secret))
        )
        return jsonify({
            "account_mode": settings.account_mode,
            "transcriber": storage.get_setting("transcriber", settings.transcriber),
            "whisper_model": storage.get_setting("whisper_model", settings.whisper_model),
            "transcription_language": storage.get_setting("transcription_language", "en"),
            "whisper_installed": importlib.util.find_spec("faster_whisper") is not None,
            "youtube_connected": connected,
            "oauth_client_configured": client_configured,
            "oauth_flow": flow_state,
            "local_oauth_setup_allowed": not settings.account_mode and not settings.public_deploy,
        })

    @app.post("/api/integrations/transcriber")
    def save_transcriber_settings():
        data = request.get_json(silent=True) or {}
        name = data.get("transcriber")
        model = data.get("whisper_model", "base")
        language = data.get("transcription_language", "en")
        if name not in ("mock", "whisper"):
            return err(400, "Choose mock or whisper")
        if model not in ("tiny", "base", "small", "medium", "large"):
            return err(400, "Choose a supported Whisper model")
        if language not in SUPPORTED_TRANSCRIPTION_LANGUAGES:
            return err(400, "Choose a supported transcription language")
        if name == "whisper" and importlib.util.find_spec("faster_whisper") is None:
            return err(409, "Whisper is not installed. In the app's Python environment run: pip install -e '.[whisper]', then restart the app.")
        storage.set_setting("transcriber", name)
        storage.set_setting("whisper_model", model)
        storage.set_setting("transcription_language", language)
        return jsonify({"transcriber": name, "whisper_model": model,
                        "transcription_language": language,
                        "message": "Saved for this workspace/account"})

    @app.post("/api/youtube/client-config")
    def import_local_youtube_client():
        if settings.account_mode or settings.public_deploy:
            return err(403, "Local OAuth client import is disabled in hosted account mode")
        if request.content_length and request.content_length > 1024 * 1024:
            return err(413, "OAuth client JSON must be smaller than 1 MB")
        uploaded = request.files.get("file")
        if uploaded is None:
            return err(400, "Select the Google OAuth Desktop client JSON file")
        content = uploaded.stream.read(1024 * 1024 + 1)
        if len(content) > 1024 * 1024:
            return err(413, "OAuth client JSON must be smaller than 1 MB")
        try:
            client_json = json.loads(content.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return err(400, "File must be valid UTF-8 JSON")
        installed = client_json.get("installed") if isinstance(client_json, dict) else None
        if (not isinstance(installed, dict) or not all(
                isinstance(installed.get(key), str) and installed[key]
                for key in ("client_id", "client_secret", "auth_uri", "token_uri"))
                or installed.get("auth_uri") != "https://accounts.google.com/o/oauth2/auth"
                or installed.get("token_uri") != "https://oauth2.googleapis.com/token"):
            return err(400, "Use a valid Google OAuth client JSON of type Desktop app (installed)")
        settings.home.mkdir(parents=True, exist_ok=True, mode=0o700)
        destination = settings.home / "youtube_oauth_client.json"
        temp_name = None
        try:
            with tempfile.NamedTemporaryFile(mode="wb", dir=settings.home, prefix=".oauth-client-", delete=False) as stream:
                temp_name = stream.name
                os.chmod(temp_name, 0o600)
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp_name, destination)
            try:
                settings.home.chmod(0o700)
            except OSError:
                pass
        except OSError:
            if temp_name:
                Path(temp_name).unlink(missing_ok=True)
            return err(500, "Could not safely store the OAuth client file")
        settings.youtube_client_secret_file = str(destination)
        return jsonify({"configured": True, "message": "OAuth client stored locally with restrictive permissions where supported"})

    @app.get("/api/meta")
    def meta():
        return jsonify({
            "version": __version__,
            "layouts": list(VALID_LAYOUTS),
            "transcriber": storage.get_setting("transcriber", settings.transcriber),
            "account_mode": settings.account_mode,
            "max_upload_mb": settings.max_upload_bytes // (1024 * 1024),
            "output": {"width": settings.output_width,
                       "height": settings.output_height, "fps": settings.output_fps},
        })

    @app.get("/api/videos")
    def list_videos():
        return jsonify([v.as_dict() for v in storage.list_videos()])

    @app.post("/api/videos/import")
    def import_video():
        data = request.get_json(silent=True) or {}
        path = safe_local_media_path(data.get("path"))
        if not path:
            return err(400, "Valid video file path required (shared instances accept files under managed media or exports directories only)")
        info = probe(str(path))
        vid = storage.add_video(
            data.get("title") or path.stem, str(path),
            duration=info.duration, width=info.width, height=info.height,
            fps=info.fps, size_bytes=info.size_bytes,
        )
        return jsonify(vid.as_dict()), 201

    @app.post("/api/upload")
    def upload_video():
        limit_error = enforce_tenant_limits(incoming_bytes=request.content_length or 0)
        if limit_error:
            return limit_error
        if "file" not in request.files:
            return err(400, "No file part")
        f = request.files["file"]
        if not f.filename:
            return err(400, "Empty filename")
        safe_name = secure_filename(f.filename)
        if not safe_name:
            return err(400, "Invalid filename")
        if Path(safe_name).suffix.lower() not in {".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi"}:
            return err(415, "Upload a supported video file (mp4, mov, m4v, mkv, webm, avi)")
        dest = tenant_media_dir() / f"{secrets.token_hex(12)}_{safe_name}"
        f.save(str(dest))
        info = probe(str(dest))
        vid = storage.add_video(
            Path(f.filename).stem, str(dest), duration=info.duration,
            width=info.width, height=info.height, fps=info.fps,
            size_bytes=dest.stat().st_size,
        )
        return jsonify(vid.as_dict()), 201

    @app.get("/api/videos/<int:vid>/segments")
    def get_segments(vid):
        return jsonify([s.as_dict() for s in storage.list_segments(vid)])

    @app.post("/api/videos/<int:vid>/detect")
    def detect(vid):
        v = storage.get_video(vid)
        if not v:
            return err(404, "Video not found")
        data = request.get_json(silent=True) or {}
        segs = detect_segments(
            v.path, min_duration=data.get("min", 20),
            max_duration=data.get("max", 60),
            target_duration=data.get("target", 45),
            scene_threshold=data.get("threshold", 0.35),
        )
        created = []
        for i, seg in enumerate(segs, 1):
            s = storage.add_segment(vid, seg.start, seg.end, label=f"Auto #{i}")
            created.append(s.as_dict())
        return jsonify(created), 201

    @app.post("/api/segments")
    def add_segment():
        data = request.get_json(silent=True) or {}
        try:
            video_id = int(data["video_id"])
            start, end = float(data["start"]), float(data["end"])
        except (KeyError, TypeError, ValueError):
            return err(400, "video_id, numeric start and numeric end are required")
        if not storage.get_video(video_id):
            return err(404, "Video not found")
        if start < 0 or end <= start:
            return err(400, "Require 0 <= start < end")
        s = storage.add_segment(video_id, start, end, label=data.get("label"))
        return jsonify(s.as_dict()), 201

    @app.put("/api/segments/<int:sid>")
    def update_segment(sid):
        data = request.get_json(silent=True) or {}
        existing = storage.get_segment(sid)
        if not existing:
            return err(404, "Segment not found")
        try:
            start = float(data.get("start", existing.start))
            end = float(data.get("end", existing.end))
        except (TypeError, ValueError):
            return err(400, "start/end must be numeric")
        if start < 0 or end <= start:
            return err(400, "Require 0 <= start < end")
        storage.update_segment(sid, start=start, end=end,
                               label=data.get("label", existing.label),
                               status=data.get("status", existing.status))
        return jsonify(storage.get_segment(sid).as_dict())

    @app.post("/api/jobs/short")
    def enqueue_short():
        limit_error = enforce_tenant_limits(new_job=True)
        if limit_error:
            return limit_error
        data = request.get_json(silent=True) or {}
        cfg = ShortConfig(**{k: v for k, v in (data.get("config") or {}).items()
                             if k in ShortConfig.__dataclass_fields__})
        transcriber_error = apply_transcriber_defaults(cfg)
        if transcriber_error:
            return err(409, transcriber_error)
        config_error = validate_tenant_config(cfg)
        if config_error:
            return err(400, config_error)
        source = data.get("source_path") or data.get("video_path")
        seg_id = data.get("segment_id")
        video_id = data.get("video_id")
        if not source and video_id:
            video = storage.get_video(int(video_id))
            if not video:
                return err(404, "Video not found")
            source = video.path
        if not source and seg_id:
            seg = storage.get_segment(seg_id)
            if not seg:
                return err(404, "Segment not found")
            vid = storage.get_video(seg.video_id)
            if not vid:
                return err(404, "Source video not found")
            source = seg.output_path or vid.path
            data.setdefault("start", seg.start)
            data.setdefault("end", seg.end)
        if not source:
            return err(400, "source_path or segment_id required")
        source = safe_local_media_path(source)
        if not source:
            return err(400, "Source must be an existing video file (shared instances accept managed media or export files only)")
        try:
            start, end = float(data["start"]), float(data["end"])
        except (KeyError, TypeError, ValueError):
            return err(400, "numeric start and end are required")
        if start < 0 or end <= start:
            return err(400, "Require 0 <= start < end")
        jid = queue.add_short_job(
            source, start, end, config=cfg,
            label=data.get("label"), segment_id=seg_id,
            video_id=data.get("video_id"),
        )
        return jsonify(queue.get_job(jid).as_dict()), 201

    @app.post("/api/jobs/<int:jid>/run")
    def run_job(jid):
        try:
            result = queue.process_job(jid)
        except Exception as exc:
            return err(500, str(exc))
        return jsonify(result)

    @app.get("/api/jobs")
    def list_jobs():
        status = request.args.get("status")
        return jsonify([j.as_dict() for j in storage.list_jobs(status)])

    @app.get("/api/jobs/<int:jid>")
    def job_detail(jid):
        j = storage.get_job(jid)
        if not j:
            return err(404, "Job not found")
        return jsonify(j.as_dict())

    @app.get("/api/jobs/<int:jid>/artifacts")
    def job_artifacts(jid):
        if not storage.get_job(jid):
            return err(404, "Job not found")
        return jsonify(storage.list_artifacts(jid))

    @app.post("/api/batch")
    def batch():
        limit_error = enforce_tenant_limits(new_job=True)
        if limit_error:
            return limit_error
        data = request.get_json(silent=True) or {}
        source = data.get("source_path")
        vid = data.get("video_id")
        if not source and vid:
            v = storage.get_video(vid)
            source = v.path if v else None
        if not source:
            return err(400, "source_path or video_id required")
        source = safe_local_media_path(source)
        if not source:
            return err(400, "Source must be an existing video file (shared instances accept files under YTSC_HOME only)")
        cfg = ShortConfig(**{k: v for k, v in (data.get("config") or {}).items()
                            if k in ShortConfig.__dataclass_fields__})
        transcriber_error = apply_transcriber_defaults(cfg)
        if transcriber_error:
            return err(409, transcriber_error)
        config_error = validate_tenant_config(cfg)
        if config_error:
            return err(400, config_error)
        try:
            ids = batch_process(
                source, storage, config=cfg,
                min_duration=data.get("min", 20), max_duration=data.get("max", 60),
                target_duration=data.get("target", 45),
                max_shorts=data.get("max_shorts"),
                auto_run=data.get("auto_run", False), video_id=vid,
                workdir=str(tenant_exports_dir()) if (settings.account_mode or settings.access_password) else None,
            )
        except Exception as exc:
            return err(500, str(exc))
        return jsonify({"job_ids": ids}), 201

    @app.post("/api/batch/multiple")
    def batch_multiple():
        data = request.get_json(silent=True) or {}
        paths = data.get("source_paths")
        video_ids = data.get("video_ids")
        if video_ids is not None:
            if not isinstance(video_ids, list) or not video_ids:
                return err(400, "video_ids must be a non-empty list")
            try:
                videos = [storage.get_video(int(v)) for v in video_ids]
            except (TypeError, ValueError):
                return err(400, "video_ids must contain integer IDs")
            if any(v is None for v in videos):
                return err(404, "One or more library videos were not found")
            paths = [v.path for v in videos]
        if not isinstance(paths, list) or not paths or not all(isinstance(x, str) for x in paths):
            return err(400, "source_paths or video_ids must be a non-empty list")
        resolved_paths = [safe_local_media_path(x) for x in paths]
        if any(x is None for x in resolved_paths):
            return err(400, "Every source must be an existing video file under managed media or exports")
        paths = [str(x) for x in resolved_paths]
        cfg = ShortConfig(**{k: v for k, v in (data.get("config") or {}).items()
                             if k in ShortConfig.__dataclass_fields__})
        transcriber_error = apply_transcriber_defaults(cfg)
        if transcriber_error:
            return err(409, transcriber_error)
        config_error = validate_tenant_config(cfg)
        if config_error:
            return err(400, config_error)
        try:
            results = batch_process_many(
                paths, storage, config=cfg,
                min_duration=data.get("min", 20), max_duration=data.get("max", 60),
                target_duration=data.get("target", 45),
                max_shorts_per_video=data.get("max_shorts_per_video"),
                auto_run=bool(data.get("auto_run", False)),
                workdir=str(tenant_exports_dir()) if (settings.account_mode or settings.access_password) else None,
            )
        except Exception as exc:
            return err(400, str(exc))
        return jsonify({"jobs_by_video": results}), 201

    @app.post("/api/transcribe")
    def transcribe():
        data = request.get_json(silent=True) or {}
        path = safe_local_media_path(data.get("path"))
        if not path:
            return err(400, "Existing video path required (shared instances accept files under YTSC_HOME only)")
        transcriber_config = ShortConfig(transcriber=data.get("transcriber"),
                                         whisper_model=data.get("whisper_model"),
                                         transcription_language=data.get("transcription_language"))
        transcriber_error = apply_transcriber_defaults(transcriber_config)
        if transcriber_error:
            return err(409, transcriber_error)
        tr = get_transcriber(transcriber_config.transcriber,
                             model_size=transcriber_config.whisper_model).transcribe(
            str(path), script=data.get("script"))
        return jsonify(tr.as_dict())

    @app.post("/api/captions")
    def captions():
        data = request.get_json(silent=True) or {}
        transcript = _transcript_from_dict(data.get("transcript", {}))
        cues = transcript_to_srt(transcript, max_chars=data.get("max_chars", 42),
                                max_duration=data.get("max_duration", 5.0))
        srt_text = write_srt(cues)
        ass_text = build_ass(transcript, data.get("style", "minimal"),
                            max_chars=data.get("max_chars", 42),
                            max_duration=data.get("max_duration", 5.0))
        return jsonify({"srt": srt_text, "ass": ass_text,
                        "cues": [c.as_dict() for c in cues]})

    @app.post("/api/story")
    def story():
        data = request.get_json(silent=True) or {}
        topic = str(data.get("topic", "")).strip()
        if not topic:
            return err(400, "topic required")
        try:
            from scripts.common import load_profile
            from scripts.script_generator import generate_story
            return jsonify(generate_story(topic, load_profile(), use_llm=True))
        except (YtscError, ValueError) as exc:
            return err(400, str(exc))

    @app.post("/api/research/run")
    def research_run():
        try:
            from scripts.common import load_profile
            from scripts.mine_outliers import research
            return jsonify(research(load_profile()))
        except (YtscError, ValueError) as exc:
            return err(400, str(exc))

    @app.post("/api/metadata")
    def metadata():
        data = request.get_json(silent=True) or {}
        text = data.get("text", "")
        if not text and data.get("transcript"):
            tr = _transcript_from_dict(data["transcript"])
            text = tr.text
        try:
            meta = generate_metadata(text, num_titles=data.get("num_titles", 3))
        except YtscError as exc:
            return err(400, str(exc))
        return jsonify(meta.as_dict())

    @app.get("/api/exports")
    def exports():
        return jsonify(storage.list_exports())

    @app.get("/api/exports/<int:export_id>/metadata")
    def export_metadata(export_id):
        draft = storage.get_latest_metadata("export", export_id)
        if not draft:
            return err(404, "Metadata draft not found")
        return jsonify(draft)

    @app.post("/api/exports/<int:export_id>/metadata")
    def create_export_metadata(export_id):
        export = storage.get_export(export_id)
        if not export:
            return err(404, "Export not found")
        import json
        draft = request.get_json(silent=True) or {}
        if not draft:
            try:
                draft = json.loads(export.get("metadata_json") or "{}")
            except json.JSONDecodeError:
                draft = {}
        if not isinstance(draft, dict) or not draft.get("titles"):
            return err(400, "A metadata draft with at least one title is required")
        metadata_id = storage.save_metadata("export", export_id, json.dumps(draft), approved=False)
        return jsonify(storage.get_metadata(metadata_id)), 201

    @app.put("/api/metadata/drafts/<int:metadata_id>")
    def update_metadata_draft(metadata_id):
        data = request.get_json(silent=True) or {}
        draft = data.get("draft")
        if not isinstance(draft, dict):
            return err(400, "draft object required")
        import json
        if not storage.update_metadata(metadata_id, json.dumps(draft)):
            return err(404, "Metadata draft not found")
        return jsonify(storage.get_metadata(metadata_id))

    @app.post("/api/metadata/drafts/<int:metadata_id>/approve")
    def approve_metadata_draft(metadata_id):
        if not storage.approve_metadata(metadata_id, True):
            return err(404, "Metadata draft not found")
        return jsonify(storage.get_metadata(metadata_id))

    @app.post("/api/metadata/drafts/<int:metadata_id>/reject")
    def reject_metadata_draft(metadata_id):
        if not storage.approve_metadata(metadata_id, False):
            return err(404, "Metadata draft not found")
        return jsonify({**storage.get_metadata(metadata_id), "status": "rejected_or_revision_required"})

    @app.post("/api/youtube/upload")
    def youtube_upload():
        data = request.get_json(silent=True) or {}
        metadata_id = data.get("metadata_id")
        if not metadata_id:
            return err(400, "metadata_id required")
        try:
            metadata_id = int(metadata_id)
        except (TypeError, ValueError):
            return err(400, "metadata_id must be an integer")
        reviewed = storage.get_metadata(metadata_id)
        if not reviewed or not reviewed["approved"]:
            return err(403, "Upload blocked: explicit metadata approval is required")
        export = storage.get_export(int(reviewed["ref_id"])) if reviewed["ref_type"] == "export" else None
        if not export:
            return err(404, "Approved draft is not linked to an export")
        draft_data = reviewed["draft"]
        titles = draft_data.get("titles")
        if not isinstance(titles, list) or not titles or not isinstance(titles[0], str):
            return err(400, "Approved metadata must include a valid title")
        title = titles[0]
        made_for_kids = draft_data.get("made_for_kids")
        if not isinstance(made_for_kids, bool):
            return err(400, "Choose and save the audience designation (made for kids / not made for kids) before upload")
        from .youtube.client import UploadDraft, YouTubeClient
        try:
            client = YouTubeClient()
            upload = UploadDraft(
                video_path=export["path"], title=title,
                description=draft_data.get("description", ""),
                tags=draft_data.get("tags", []), privacy="private",
                publish_at=data.get("publish_at"), made_for_kids=made_for_kids, approved=True,
            )
            upload.validate()
            claimed, prior = storage.claim_publish(metadata_id)
            if not claimed:
                if prior and prior.get("status") == "uploaded":
                    return err(409, "This approved draft has already been uploaded; duplicate publish was blocked")
                if prior and prior.get("status") == "uploading":
                    return err(409, "This draft is already being uploaded; check status before taking any action")
                return err(409, "Prior upload outcome is unresolved; reconcile in YouTube Studio before creating a fresh approved draft")
            try:
                result = client.upload(upload)
                storage.finish_publish(metadata_id, result=result)
            except Exception as exc:
                # Persist failure state without logging or returning credential-bearing exception text.
                storage.finish_publish(metadata_id, error=type(exc).__name__)
                raise
            return jsonify({**result, "status": "uploaded", "metadata_id": metadata_id})
        except YtscError as exc:
            return err(400, str(exc))
        except Exception:
            logger.exception("YouTube upload failed")
            return err(502, "YouTube upload failed; check server logs and YouTube OAuth/channel/quota status")

    @app.get("/api/queue/stats")
    def stats():
        return jsonify(queue.stats())

    @app.get("/api/videos/<int:vid>")
    def video_detail(vid):
        v = storage.get_video(vid)
        if not v:
            return err(404, "Video not found")
        return jsonify(v.as_dict())

    @app.get("/api/file")
    def serve_file():
        p = request.args.get("path")
        if not p:
            return err(400, "path required")
        path = Path(p).expanduser().resolve()
        allowed_roots = (tenant_media_dir().resolve(), tenant_exports_dir().resolve())
        if not any(path.is_relative_to(root) for root in allowed_roots):
            return err(403, "Forbidden path (only managed media and export files can be downloaded)")
        if not path.is_file():
            return err(404, "File not found")
        return send_from_directory(str(path.parent), path.name)

    # ---------------- YouTube per-account OAuth and publishing ----------------
    @app.post("/api/youtube/local-connect")
    def youtube_local_connect():
        if settings.account_mode or settings.public_deploy:
            return err(403, "Local OAuth is available only in a private single-user installation")
        if not settings.youtube_client_secret_file and not (settings.youtube_client_id and settings.youtube_client_secret):
            return err(409, "Import your Google OAuth Desktop client JSON first")
        if not all(importlib.util.find_spec(name) for name in ("google_auth_oauthlib", "googleapiclient")):
            return err(409, "Install the YouTube extra in this Python environment first")
        with oauth_flow_lock:
            if oauth_flow_state["running"]:
                return jsonify({"status": "running", "message": "OAuth is already in progress"}), 202
            oauth_flow_state.update(running=True, error=None, complete=False)

        def run_local_oauth():
            try:
                from .youtube.auth import authenticate_local
                authenticate_local(settings=settings)
                with oauth_flow_lock:
                    oauth_flow_state.update(running=False, error=None, complete=True)
            except Exception as exc:
                message = str(exc) if isinstance(exc, YtscError) else "OAuth flow failed; verify your Google OAuth setup and local browser"
                with oauth_flow_lock:
                    oauth_flow_state.update(running=False, error=message, complete=False)

        try:
            threading.Thread(target=run_local_oauth, name="youtube-local-oauth", daemon=True).start()
        except RuntimeError:
            with oauth_flow_lock:
                oauth_flow_state.update(running=False, error="Could not start the local OAuth helper thread", complete=False)
            return err(500, "Could not start the local OAuth helper")
        return jsonify({"status": "started", "message": "A Google authorization window should open on this computer"}), 202

    @app.get("/api/youtube/connect")
    def youtube_connect():
        from urllib.parse import urlsplit
        from .youtube.auth import create_web_flow
        redirect_uri = settings.youtube_redirect_uri
        if not settings.account_mode:
            return err(400, "Local installs should import a Desktop OAuth client and use Connect YouTube in Settings")
        if not redirect_uri:
            return err(503, "Operator must configure YTSC_YOUTUBE_REDIRECT_URI and a Google OAuth Web client")
        parsed = urlsplit(redirect_uri)
        if parsed.scheme != "https" or parsed.path != "/oauth/youtube/callback" or not parsed.netloc:
            return err(503, "YTSC_YOUTUBE_REDIRECT_URI must be the HTTPS callback URL ending /oauth/youtube/callback")
        try:
            flow = create_web_flow(redirect_uri, settings=settings)
            auth_url, state = flow.authorization_url(
                access_type="offline", include_granted_scopes="true", prompt="consent")
            session["youtube_oauth_state"] = {"value": state, "created": time.time()}
            return redirect(auth_url)
        except YtscError as exc:
            return err(503, str(exc))
        except Exception:
            logger.exception("Could not start per-user YouTube OAuth")
            return err(503, "Could not start YouTube authorization; verify the Web OAuth client and redirect URI")

    @app.get("/oauth/youtube/callback")
    def youtube_oauth_callback():
        from .youtube.auth import _save_credentials, create_web_flow
        saved_state = session.pop("youtube_oauth_state", None)
        supplied_state = request.args.get("state", "")
        if (not isinstance(saved_state, dict) or time.time() - saved_state.get("created", 0) > 600
                or not secrets.compare_digest(str(saved_state.get("value", "")), supplied_state)):
            return err(400, "OAuth state expired or did not match; start channel connection again")
        if request.args.get("error"):
            return err(400, "YouTube authorization was declined or failed")
        try:
            if not settings.youtube_redirect_uri or not request.args.get("code"):
                return err(400, "OAuth callback did not include an authorization code")
            flow = create_web_flow(settings.youtube_redirect_uri, settings=settings)
            flow.fetch_token(code=request.args["code"])
            _save_credentials(flow.credentials)
            return redirect("/")
        except YtscError as exc:
            return err(400, str(exc))
        except Exception:
            logger.exception("YouTube OAuth callback failed")
            return err(502, "Could not complete YouTube authorization; verify redirect URI, consent, and server clock")

    @app.post("/api/youtube/disconnect")
    def youtube_disconnect():
        from .youtube.auth import token_path
        try:
            token_path(settings=settings).unlink(missing_ok=True)
        except OSError:
            return err(500, "Could not remove the saved YouTube authorization")
        return jsonify({"authenticated": False, "message": "Saved local authorization removed. Revoke the app in Google Account security to invalidate its grant."})

    @app.get("/api/youtube/auth-status")
    def yt_auth_status():
        from .youtube.auth import is_authenticated
        instruction = ("Use Connect YouTube to authorize your own channel." if settings.account_mode
                       else "Import a Google OAuth Desktop client, then use Connect YouTube in Settings.")
        return jsonify({"authenticated": is_authenticated(settings=settings), "instruction": instruction,
                        "account_mode": settings.account_mode})

    @app.get("/api/youtube/channel")
    def youtube_authorized_channel():
        from .youtube.client import YouTubeClient
        try:
            return jsonify(YouTubeClient().get_my_channel())
        except YtscError as exc:
            return err(503, str(exc))
        except Exception:
            logger.exception("Could not read authorized YouTube channel")
            return err(502, "Could not identify the authorized YouTube channel")

    @app.get("/api/youtube/quota-guidance")
    def yt_quota_guidance():
        from .youtube.auth import DEFAULT_DAILY_QUOTA, VIDEO_INSERT_COST
        return jsonify({"daily_quota_units": DEFAULT_DAILY_QUOTA,
                        "upload_cost_units": VIDEO_INSERT_COST,
                        "estimated_uploads_max": DEFAULT_DAILY_QUOTA // VIDEO_INSERT_COST,
                        "note": "Estimate only; actual project quota and method costs vary. Never assume unlimited uploads."})

    @app.post("/api/youtube/captions")
    def youtube_captions():
        data = request.get_json(silent=True) or {}
        try:
            metadata_id = int(data.get("metadata_id"))
        except (TypeError, ValueError):
            return err(400, "metadata_id required")
        reviewed = storage.get_metadata(metadata_id)
        if not reviewed or not reviewed["approved"] or reviewed["ref_type"] != "export":
            return err(403, "Approved export metadata is required")
        export = storage.get_export(int(reviewed["ref_id"]))
        if not export:
            return err(404, "Export not found")
        srt = Path(export["path"]).parent / "captions.srt"
        try:
            from .youtube.client import YouTubeClient
            result = YouTubeClient().upload_captions(
                str(data.get("video_id", "")), str(srt),
                language=str(data.get("language", "en")),
                is_draft=bool(data.get("is_draft", False)),
            )
            return jsonify(result)
        except YtscError as exc:
            return err(400, str(exc))
        except Exception as exc:
            logger.exception("Caption upload failed")
            return err(500, str(exc))

    @app.get("/api/youtube/publishes")
    def youtube_publishes():
        return jsonify(storage.list_publishes())

    @app.get("/api/youtube/analytics-reports")
    def youtube_analytics_reports():
        return jsonify(storage.list_analytics_reports(request.args.get("video_id")))

    @app.get("/api/youtube/analytics/<video_id>")
    def yt_analytics(video_id):
        import re
        from datetime import date, timedelta
        from .youtube.analytics import fetch_retention
        if not re.fullmatch(r"[A-Za-z0-9_-]{6,128}", video_id):
            return err(400, "Invalid YouTube video_id")
        try:
            days = max(1, min(30, int(request.args.get("days", 3))))
        except (TypeError, ValueError):
            return err(400, "days must be an integer from 1 to 30")
        end = date.today()
        start = end - timedelta(days=days)
        try:
            report = fetch_retention(video_id, start.isoformat(), end.isoformat())
        except Exception as exc:
            # Missing scopes/insufficient access are reported as unavailable, never fabricated.
            logger.info("Analytics unavailable for video_id=%s (%s)", video_id, type(exc).__name__)
            report = {"source": "YouTube Analytics API v2", "video_id": video_id,
                      "start_date": start.isoformat(), "end_date": end.isoformat(),
                      "rows": [], "available": False,
                      "error": "Analytics unavailable; verify OAuth scopes, ownership, and reporting eligibility.",
                      "error_type": type(exc).__name__,
                      "note": "No missing or inaccessible metrics have been estimated."}
        storage.save_analytics_report(video_id, start.isoformat(), end.isoformat(), report)
        return jsonify(report)

    # ---------------- Static UI ----------------
    @app.get("/")
    def index():
        return send_from_directory(str(web), "index.html")

    @app.route("/<path:filename>")
    def static_files(filename):
        target = web / filename
        if target.exists() and target.is_file():
            return send_from_directory(str(web), filename)
        # SPA fallback to index.html
        return send_from_directory(str(web), "index.html")

    @app.errorhandler(YtscError)
    def handle_ytsc(exc):
        return err(400, str(exc))

    return app


def _transcript_from_dict(data: dict) -> Transcript:
    """Rebuild typed transcript models from JSON received by the API."""
    from .transcription.base import Segment, Word

    def word(raw):
        if isinstance(raw, Word):
            return raw
        return Word(
            text=str(raw.get("text", "")), start=float(raw.get("start", 0)),
            end=float(raw.get("end", 0)), confidence=raw.get("confidence"),
            highlight=bool(raw.get("highlight", False)),
        )

    segments = []
    for raw in data.get("segments") or []:
        if isinstance(raw, Segment):
            segments.append(raw)
            continue
        segments.append(Segment(
            text=str(raw.get("text", "")), start=float(raw.get("start", 0)),
            end=float(raw.get("end", 0)),
            words=[word(w) for w in (raw.get("words") or [])],
        ))
    return Transcript(
        language=str(data.get("language", "en")), segments=segments,
        words=[word(w) for w in (data.get("words") or [])],
        full_text=str(data.get("full_text", "")),
        engine=str(data.get("engine", "unknown")),
    )
