"""Flask web application: REST API + lightweight static UI.

The UI (``web/``) is plain HTML/CSS/JS with no build step, so it runs on
low-resource machines. All heavy lifting happens in the ``ytsc`` package.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Optional

from flask import Flask, jsonify, request, send_from_directory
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


def _web_dir(settings: Settings) -> Path:
    env = os.environ.get("YTSC_WEB_DIR")
    if env:
        return Path(env)
    # Running from source: repo_root/web
    cand = Path(__file__).resolve().parents[1] / "web"
    if cand.exists():
        return cand
    return Path(__file__).resolve().parent / "web"


def create_app(storage: Optional[Storage] = None, settings: Optional[Settings] = None) -> Flask:
    settings = settings or get_settings()
    storage = storage or Storage(settings.db_path)
    queue = ProductionQueue(storage)
    web = _web_dir(settings)

    app = Flask(__name__, static_folder=None)
    # Same-origin UI only; no permissive cross-origin API access.
    app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024 * 1024  # 2 GB

    def err(code, message):
        return jsonify({"error": message}), code

    # ---------------- API ----------------
    @app.get("/api/health")
    def health():
        return jsonify({"status": "ok", "version": __version__})

    @app.get("/api/meta")
    def meta():
        return jsonify({
            "version": __version__,
            "layouts": list(VALID_LAYOUTS),
            "transcriber": settings.transcriber,
            "output": {"width": settings.output_width,
                       "height": settings.output_height, "fps": settings.output_fps},
        })

    @app.get("/api/videos")
    def list_videos():
        return jsonify([v.as_dict() for v in storage.list_videos()])

    @app.post("/api/videos/import")
    def import_video():
        data = request.get_json(silent=True) or {}
        path = data.get("path")
        if not path or not Path(path).expanduser().exists():
            return err(400, "Valid 'path' is required")
        info = probe(path)
        vid = storage.add_video(
            data.get("title") or Path(path).stem, path,
            duration=info.duration, width=info.width, height=info.height,
            fps=info.fps, size_bytes=info.size_bytes,
        )
        return jsonify(vid.as_dict()), 201

    @app.post("/api/upload")
    def upload_video():
        if "file" not in request.files:
            return err(400, "No file part")
        f = request.files["file"]
        if not f.filename:
            return err(400, "Empty filename")
        safe_name = secure_filename(f.filename)
        if not safe_name:
            return err(400, "Invalid filename")
        dest = settings.media_dir / safe_name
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
        data = request.get_json(silent=True) or {}
        cfg = ShortConfig(**{k: v for k, v in (data.get("config") or {}).items()
                             if k in ShortConfig.__dataclass_fields__})
        source = data.get("source_path")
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

    @app.post("/api/batch")
    def batch():
        data = request.get_json(silent=True) or {}
        source = data.get("source_path")
        vid = data.get("video_id")
        if not source and vid:
            v = storage.get_video(vid)
            source = v.path if v else None
        if not source:
            return err(400, "source_path or video_id required")
        cfg = ShortConfig(**{k: v for k, v in (data.get("config") or {}).items()
                            if k in ShortConfig.__dataclass_fields__})
        try:
            ids = batch_process(
                source, storage, config=cfg,
                min_duration=data.get("min", 20), max_duration=data.get("max", 60),
                target_duration=data.get("target", 45),
                max_shorts=data.get("max_shorts"),
                auto_run=data.get("auto_run", False), video_id=vid,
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
        cfg = ShortConfig(**{k: v for k, v in (data.get("config") or {}).items()
                             if k in ShortConfig.__dataclass_fields__})
        try:
            results = batch_process_many(
                paths, storage, config=cfg,
                min_duration=data.get("min", 20), max_duration=data.get("max", 60),
                target_duration=data.get("target", 45),
                max_shorts_per_video=data.get("max_shorts_per_video"),
                auto_run=bool(data.get("auto_run", False)),
            )
        except Exception as exc:
            return err(400, str(exc))
        return jsonify({"jobs_by_video": results}), 201

    @app.post("/api/transcribe")
    def transcribe():
        data = request.get_json(silent=True) or {}
        path = data.get("path")
        if not path:
            return err(400, "path required")
        tr = get_transcriber(data.get("transcriber")).transcribe(
            path, script=data.get("script"))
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

    @app.post("/api/youtube/upload")
    def youtube_upload():
        data = request.get_json(silent=True) or {}
        metadata_id = data.get("metadata_id")
        if not metadata_id:
            return err(400, "metadata_id required")
        reviewed = storage.get_metadata(int(metadata_id))
        if not reviewed or not reviewed["approved"]:
            return err(403, "Upload blocked: explicit metadata approval is required")
        export = storage.get_export(int(reviewed["ref_id"])) if reviewed["ref_type"] == "export" else None
        if not export:
            return err(404, "Approved draft is not linked to an export")
        draft_data = reviewed["draft"]
        title = (draft_data.get("titles") or [""])[0]
        try:
            from .youtube.client import UploadDraft, YouTubeClient
            upload = UploadDraft(
                video_path=export["path"], title=title,
                description=draft_data.get("description", ""),
                tags=draft_data.get("tags", []),
                # Always upload private first. Scheduling with publishAt is an
                # explicit, approved action; public status is never set here.
                privacy="private",
                publish_at=data.get("publish_at"), approved=True,
            )
            result = YouTubeClient().upload(upload)
            return jsonify(result)
        except YtscError as exc:
            return err(400, str(exc))
        except Exception as exc:
            logger.exception("YouTube upload failed")
            return err(500, str(exc))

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
        path = Path(p).expanduser()
        try:
            path.resolve().relative_to(settings.home.resolve())
        except Exception:
            return err(403, "Forbidden path (outside data directory)")
        if not path.exists() or not path.is_file():
            return err(404, "File not found")
        return send_from_directory(str(path.parent), path.name)

    # ---------------- YouTube (auth URL only; no publish) ----------------
    @app.get("/api/youtube/auth-status")
    def yt_auth_status():
        from .youtube.auth import is_authenticated
        return jsonify({"authenticated": is_authenticated(),
                        "instruction": "Run `ytsc youtube-auth` in a local terminal to authorize using the localhost loopback flow."})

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

    @app.get("/api/youtube/analytics/<video_id>")
    def yt_analytics(video_id):
        from datetime import date, timedelta
        from .youtube.analytics import fetch_retention
        days = max(1, min(30, int(request.args.get("days", 3))))
        end = date.today()
        start = end - timedelta(days=days)
        try:
            return jsonify(fetch_retention(video_id, start.isoformat(), end.isoformat()))
        except YtscError as exc:
            return err(400, str(exc))
        except Exception as exc:
            logger.exception("Analytics query failed")
            return err(502, str(exc))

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
