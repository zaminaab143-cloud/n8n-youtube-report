"""Command-line interface for YouTube Studio Core."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .config import get_settings
from .errors import YtscError
from .logging_setup import configure_logging, get_logger
from .pipeline import ShortConfig, produce_short
from .video.convert import VALID_LAYOUTS, to_vertical
from .video.cut import cut_segment
from .video.detect import detect_segments
from .video.probe import probe
from .transcription.factory import get_transcriber
from .subtitles.srt import write_srt, transcript_to_srt
from .subtitles.ass import build_ass
from .metadata.generator import generate_metadata
from .storage.db import Storage
from .automation.queue import ProductionQueue
from .automation.batch import batch_process, batch_process_many

logger = get_logger(__name__)


def _cmd_inspect(args) -> int:
    info = probe(args.video)
    print(json.dumps(info.as_dict(), indent=2))
    return 0


def _cmd_detect(args) -> int:
    segs = detect_segments(
        args.video, min_duration=args.min, max_duration=args.max,
        target_duration=args.target, scene_threshold=args.threshold,
    )
    print(json.dumps([s.as_dict() for s in segs], indent=2))
    return 0


def _cmd_cut(args) -> int:
    out = cut_segment(args.video, args.out, args.start, args.end, reencode=True)
    print(str(out))
    return 0


def _cmd_vertical(args) -> int:
    out = to_vertical(
        args.video, args.out, layout=args.layout, width=args.width,
        height=args.height, fps=args.fps, fade=args.fade,
    )
    print(str(out))
    return 0


def _cmd_transcribe(args) -> int:
    tr = get_transcriber(args.transcriber)
    transcript = tr.transcribe(args.video, script=args.script)
    print(json.dumps(transcript.as_dict(), indent=2)[:2000])
    if args.srt:
        Path(args.srt).write_text(
            write_srt(transcript_to_srt(transcript)), encoding="utf-8")
        print("Wrote SRT:", args.srt)
    if args.ass:
        Path(args.ass).write_text(build_ass(transcript, args.style), encoding="utf-8")
        print("Wrote ASS:", args.ass)
    return 0


def _cmd_produce(args) -> int:
    cfg = ShortConfig(
        layout=args.layout, caption_style=args.style, fps=args.fps,
        width=args.width, height=args.height, crf=args.crf,
        music_path=args.music, music_license_confirmed=args.confirm_music_rights,
        apply_fade=args.fade, script=args.script,
    )
    result = produce_short(args.video, args.start, args.end, cfg, workdir=args.workdir)
    print(json.dumps(result.as_dict(), indent=2)[:3000])
    print("\nFINAL:", result.final_path)
    return 0


def _cmd_batch(args) -> int:
    settings = get_settings()
    storage = Storage(settings.db_path)
    if len(args.videos) == 1:
        result = batch_process(
            args.videos[0], storage, min_duration=args.min, max_duration=args.max,
            target_duration=args.target, scene_threshold=args.threshold,
            max_shorts=args.max_shorts, auto_run=args.auto,
        )
    else:
        result = batch_process_many(
            args.videos, storage, min_duration=args.min, max_duration=args.max,
            target_duration=args.target, scene_threshold=args.threshold,
            max_shorts_per_video=args.max_shorts, auto_run=args.auto,
        )
    print("Enqueued jobs:", result)
    return 0


def _cmd_queue(args) -> int:
    settings = get_settings()
    storage = Storage(settings.db_path)
    q = ProductionQueue(storage)
    stats = q.stats()
    print(json.dumps(stats, indent=2))
    for j in storage.list_jobs():
        print(f"[{j.id}] {j.status:8s} {j.progress*100:5.1f}%  {j.name}  {j.message}")
    return 0


def _cmd_metadata(args) -> int:
    if args.video:
        from .transcription.factory import get_transcriber as _gt
        tr = _gt(args.transcriber)
        transcript = tr.transcribe(args.video, script=args.script)
        text = transcript.text
    else:
        text = args.text or ""
    meta = generate_metadata(text, num_titles=args.titles)
    print(json.dumps(meta.as_dict(), indent=2))
    return 0


def _cmd_serve(args) -> int:
    from .webapp import create_app
    settings = get_settings()
    app = create_app(storage=Storage(settings.db_path), settings=settings)
    display_host = "127.0.0.1" if args.host == "0.0.0.0" else args.host
    print(f"YouTube Studio Core {__version__} — http://{display_host}:{args.port}")
    print("Keep this terminal open. Press Ctrl+C to stop.")
    app.run(host=args.host, port=args.port, debug=args.debug, threaded=True)
    return 0


def _cmd_youtube_auth(args) -> int:
    from .youtube.auth import authenticate_local
    authenticate_local(port=args.port)
    print("YouTube OAuth credentials saved locally with restrictive file permissions.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="ytsc", description="YouTube Studio Core — Shorts production CLI")
    p.add_argument("--version", action="version", version=f"ytsc {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    sp = sub.add_parser("inspect", help="Inspect a video file")
    sp.add_argument("video"); sp.set_defaults(func=_cmd_inspect)

    sp = sub.add_parser("detect", help="Detect potential Shorts segments")
    sp.add_argument("video")
    sp.add_argument("--min", type=float, default=20)
    sp.add_argument("--max", type=float, default=60)
    sp.add_argument("--target", type=float, default=45)
    sp.add_argument("--threshold", type=float, default=0.35)
    sp.set_defaults(func=_cmd_detect)

    sp = sub.add_parser("cut", help="Cut a segment")
    sp.add_argument("video"); sp.add_argument("--start", type=float, required=True)
    sp.add_argument("--end", type=float, required=True); sp.add_argument("--out", required=True)
    sp.set_defaults(func=_cmd_cut)

    sp = sub.add_parser("vertical", help="Convert to vertical 9:16")
    sp.add_argument("video"); sp.add_argument("--out", required=True)
    sp.add_argument("--layout", choices=VALID_LAYOUTS, default="blur")
    sp.add_argument("--width", type=int, default=1080)
    sp.add_argument("--height", type=int, default=1920)
    sp.add_argument("--fps", type=int, default=30)
    sp.add_argument("--fade", action="store_true")
    sp.set_defaults(func=_cmd_vertical)

    sp = sub.add_parser("transcribe", help="Transcribe to captions")
    sp.add_argument("video")
    sp.add_argument("--transcriber", default=None)
    sp.add_argument("--style", default="minimal")
    sp.add_argument("--srt", default=None)
    sp.add_argument("--ass", default=None)
    sp.add_argument("--script", default=None)
    sp.set_defaults(func=_cmd_transcribe)

    sp = sub.add_parser("produce", help="Full pipeline for one Short")
    sp.add_argument("video"); sp.add_argument("--start", type=float, required=True)
    sp.add_argument("--end", type=float, required=True)
    sp.add_argument("--workdir", default=None)
    sp.add_argument("--layout", choices=VALID_LAYOUTS, default="blur")
    sp.add_argument("--style", default="minimal")
    sp.add_argument("--fps", type=int, default=30)
    sp.add_argument("--width", type=int, default=1080)
    sp.add_argument("--height", type=int, default=1920)
    sp.add_argument("--crf", type=int, default=23)
    sp.add_argument("--music", default=None)
    sp.add_argument("--confirm-music-rights", action="store_true",
                    help="Confirm the supplied music is owned or licensed")
    sp.add_argument("--fade", action="store_true")
    sp.add_argument("--script", default=None)
    sp.set_defaults(func=_cmd_produce)

    sp = sub.add_parser("batch", help="Batch process one or more long videos")
    sp.add_argument("videos", nargs="+")
    sp.add_argument("--min", type=float, default=20)
    sp.add_argument("--max", type=float, default=60)
    sp.add_argument("--target", type=float, default=45)
    sp.add_argument("--threshold", type=float, default=0.35)
    sp.add_argument("--max-shorts", type=int, default=None, dest="max_shorts")
    sp.add_argument("--auto", action="store_true")
    sp.set_defaults(func=_cmd_batch)

    sp = sub.add_parser("queue", help="Show production queue status")
    sp.set_defaults(func=_cmd_queue)

    sp = sub.add_parser("metadata", help="Generate metadata drafts")
    sp.add_argument("--video", default=None)
    sp.add_argument("--text", default=None)
    sp.add_argument("--transcriber", default=None)
    sp.add_argument("--script", default=None)
    sp.add_argument("--titles", type=int, default=3)
    sp.set_defaults(func=_cmd_metadata)

    sp = sub.add_parser("serve", help="Run the web UI + API")
    sp.add_argument("--host", default="127.0.0.1")
    sp.add_argument("--port", type=int, default=8000)
    sp.add_argument("--debug", action="store_true")
    sp.set_defaults(func=_cmd_serve)

    sp = sub.add_parser("youtube-auth", help="Authorize YouTube using local OAuth loopback")
    sp.add_argument("--port", type=int, default=8765)
    sp.set_defaults(func=_cmd_youtube_auth)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    configure_logging()
    try:
        return args.func(args)
    except YtscError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
