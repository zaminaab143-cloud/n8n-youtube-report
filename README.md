# YouTube Studio Core

**A local-first, free-first YouTube Shorts production toolkit** for turning authorized source video into vertical clips, editable captions, metadata drafts, QA reports, and human-reviewed YouTube uploads. Default creative profile: **Roblox Stories**, English, 165 WPM, ~3-second visual pacing.

> The project does not download or republish other creators' videos. Use footage, music, images, and voices you own or have permission to use. YouTube upload starts **private**; nothing is published without a separate explicit approval. API quotas and free tiers have limits.

## What works today

- Python package + CLI and lightweight Flask/vanilla-JS studio UI. Settings can import a local Google OAuth Desktop-client JSON, launch channel authorization, verify the authorized channel identity, and choose local Whisper model/language preferences. Optional account login/signup isolates per-user storage/OAuth tokens for single-node hosted deployments.
- FFmpeg inspection/cutting/vertical conversion; blur, crop, pad and fill layouts.
- Optional local Faster-Whisper transcription; deterministic mock engine for offline tests; editable SRT/ASS generation and subtitle rendering.
- Per-account isolated SQLite library, queue/export records, metadata/approval state, publish attempts/results, analytics snapshots, and artifact manifest. Hosted account mode gives each user separate media, exports, database, and YouTube OAuth-token files.
- Story/hook/pacing/fact-ledger scripts; niche profile; optional Gemini/Groq API, with a local fictional-story fallback.
- Optional Edge TTS/Kokoro narration, authorized music mixing, EBU R128 audio normalization of the final encoded render (default -14 LUFS / -1 dBTP) with post-encode remeasurement and a retained report, Premiere marker CSV, thumbnail legibility simulation, QA JSON and SRT, sample-relative YouTube metadata research, supplied-data retention comparison.
- Official YouTube Data API v3 uploads and Analytics API v2 retention queries behind OAuth and explicit metadata approval. Uploads start private (or use a scheduled private upload), results are persisted and duplicate completed/in-flight requests are blocked. Analytics snapshots are retained with unavailable data explicitly marked; no metrics are fabricated.
- Two GitHub Actions workflow files and an importable, inactive n8n workflow with explicit gates, Telegram draft/QA notifications, Google Drive trigger, GitHub dispatch nodes, and a 72-hour Analytics wait (all external credentials must be configured).

## Important integration limits

- Account mode is an early single-node implementation, not a finished SaaS: signups are not email-verified, and password recovery, account deletion, billing, robust multi-instance abuse controls, and horizontal scaling are absent; basic per-account storage and active-job caps exist. Do not promise production-grade account recovery or abuse protection until those are added.
- No live API credential is included. OAuth, Google Drive, Telegram, Gemini/Groq, YouTube public research, and Analytics need user-created credentials and setup. Tests use mock/local data only; they do **not** claim a live integration passed.
- The n8n workflow is imported **inactive** and is not pre-connected to any accounts. Configure its HTTP endpoint base URL and Telegram/Google Drive/GitHub credentials, inspect each branch, and test before activation. It includes webhook gates but is not a substitute for a secure production approval process.
- Google Drive automation and Telegram notifications/approval cards require you to add the matching n8n credentials and configure folder/chat IDs. The `01_Sources` … `05_Analytics` folders are a recommended organizational structure; the app does not create these in your Drive automatically.
- Stage 3 accepts either a checked-out workspace file or an authorized Google Drive video ID. Drive downloads require a user-configured service-account secret with file access and are limited to 2 GB on the runner. Keep large/private media out of Git. Run QA locally if you do not want runner copies.
- Thumbnail analysis is a heuristic (168×94, mild blur, contrast and edge score), not an AI judgment. Synthetic-media disclosure is a human checklist.
- YouTube daily quota is project/account dependent. A standard quota allocation is often 10,000 units/day and a video insert often costs 1,600 units; verify current Google quota docs. This suggests about six uploads at that allocation—not unlimited uploads.

## Quick start (Linux/macOS)

```bash
python3.11 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
pip install -e '.[youtube,whisper]'
cp .env.example .env
ytsc serve
# In Settings, import your Google Desktop OAuth JSON and connect the channel.
# Select Whisper under Settings, then run: ytsc doctor
```

Whisper's model downloads on first use and needs disk/RAM; use `tiny` on lower-resource machines. FFmpeg can use the bundled `imageio-ffmpeg` binary, though a system install is also fine. To install only the core app without YouTube or real transcription, use `pip install -e .`; the UI warns when demo/mock transcription is enabled. For thumbnail tooling: `pip install -e '.[media]'`; for TTS: `pip install -e '.[voice]'`.

Follow [QUICKSTART_CHANNEL.md](QUICKSTART_CHANNEL.md) for first-time local channel setup and safe private-upload steps. Windows and Codespaces details: [INSTALLATION.md](INSTALLATION.md).

## CLI examples

```bash
ytsc inspect /path/to/long-video.mp4
ytsc detect /path/to/long-video.mp4 --min 20 --max 60 --target 45
ytsc produce /path/to/long-video.mp4 --start 37 --end 82 --layout blur --style highlight --workdir ./exports/short-01
python -m scripts.script_generator "the missing avatar" --output artifacts/story.json
python -m scripts.premiere_markers artifacts/story.json --output artifacts/markers.csv
python -m scripts.video_qa ./exports/short-01/short.mp4 --transcriber mock --report artifacts/qa.json --srt artifacts/captions.srt
python -m scripts.thumbnail_sim thumbnail.png --preview artifacts/thumb-small.png
```

Use `--transcriber whisper` in production QA after installing the Whisper extra and downloading a model. `mock` generates synthetic transcript text and is only for development/tests, **not real captions**.

## Web UI

Run `ytsc serve` and open `http://127.0.0.1:8000`. Non-loopback binds require account mode, a session-signing secret, secure cookies, public-deployment mode, and a trusted TLS reverse proxy. The Docker recipe enables separate account databases, media/export folders, and YouTube tokens, but remains a single-node beta—not a mature SaaS with email verification, recovery, billing, quotas, or horizontal scaling. The UI has Dashboard, Library, Editor, Caption, Metadata, Queue, Exports, Settings. Import by local path (path is read by the machine running the app) or upload a file. In Exports, edit and approve the metadata draft; the YouTube action is a separate click and starts private.

## n8n and GitHub Actions

- n8n import file: [`n8n/studio_master_workflow.json`](n8n/studio_master_workflow.json). It is deliberately inactive. Read [USER_GUIDE.md](USER_GUIDE.md) for credential setup, webhook paths, approval gates, and current limitations.
- GitHub workflows: `.github/workflows/stage1_intel.yml` and `stage3_video_qa.yml`. They require Actions enabled and repository secrets where applicable. Workflow files must exist on the repository's default branch before normal scheduled Actions run.
- Devcontainer includes Python 3.11, Node 20, FFmpeg, optional media/voice/Google packages, and n8n Community Edition. Start n8n manually after setting `N8N_ENCRYPTION_KEY`.

## Data and privacy

Local database, media, exports and OAuth token live under `~/.ytsc` (or `YTSC_HOME`). Source videos are never deleted automatically. `.env`, token files, media and generated artifacts are gitignored. Hosted LLM use sends the requested prompt to the selected provider; without configured keys, the story fallback is local.

## Development and checks

```bash
pip install -e '.[dev,media]'
pytest -q
python -m compileall -q ytsc scripts tests
```

Tests generate temporary synthetic FFmpeg video and use mock APIs. To validate Actions online, run them in your own GitHub repository after configuring secrets. For limitations and architecture, see [ARCHITECTURE.md](ARCHITECTURE.md) and [USER_GUIDE.md](USER_GUIDE.md).

## License
MIT. Third-party software and APIs retain their own licenses and terms. See [LICENSE](LICENSE).
