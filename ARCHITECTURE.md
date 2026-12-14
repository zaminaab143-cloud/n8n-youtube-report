# Architecture

## System boundaries

```text
Web UI / CLI
   ├── Flask JSON API ─────── SQLite (~/.ytsc/ytsc.db)
   ├── ytsc pipeline ──────── FFmpeg (local source/output only)
   ├── Transcriber interface ├── mock (offline tests) / Faster-Whisper (local model)
   ├── YouTube client ─────── OAuth + Data API v3 / Analytics API v2 (optional)
   └── scripts/ ───────────── niche, research, story, pacing, QA, markers, reports

GitHub Actions ───────────── lint/run research or QA artifacts
n8n Community Edition ────── webhook/orchestration skeleton; user supplies credentials
```

## Project areas

- `ytsc/`: installable app library (configuration, FFmpeg, video, audio, transcription, subtitles, metadata, SQLite, queue, webapp, YouTube integration).
- `scripts/`: user-invokable automation modules. All third-party API calls are opt-in and credential dependent. Research uses official public YouTube metadata, not scraping.
- `config/niche_profile.json`: validated creative defaults and compliance text. Story/pacing modules consume this profile.
- `web/`: no-build HTML/CSS/vanilla JS UI.
- `n8n/`: importable workflow JSON. Inactive and intentionally has no fake credentials.
- `.github/workflows/`: least-privilege workflow dispatch and schedule jobs. Artifacts only; large source video is not committed.
- `integrations/n8n/`: original n8n-report files from the repository's prior purpose, preserved rather than overwritten/deleted.

## Media pipeline

1. Probe source via ffprobe if present, otherwise parse `ffmpeg -i` stderr.
2. Frame-accurate segment cut (re-encode) → selected 9:16 layout → transcript (mock or local Whisper) → SRT and styled ASS → libass rendering → optional licensed music mix → output MP4 and JSON metadata draft.
3. Originals are read-only to the pipeline. Intermediate outputs are cleaned according to `keep_intermediates`; editable SRT/ASS and final MP4 remain.
4. Jobs and exports are persisted in SQLite. Status updates are written at stage boundaries. Current queue execution is synchronous and local, not a distributed worker pool.

## Safety / approvals

- Metadata begins `approved=false`; edits reset approval.
- `/api/youtube/upload` requires an approved database metadata record and authenticated OAuth credentials; it sets privacy `private` initially. `publish_at` is a scheduling request. The API path never changes privacy to public.
- A separate n8n webhook checks explicit publish approval, but n8n is not configured for accounts by default.
- Media sources, music rights, synthetic disclosure, and factual claims require human review. Programmatic checks are signals, not guarantees.

## Data and secrets

Settings derive from environment and `.env`; tokens are outside the repository in the app home. Database and media are local. n8n secrets belong in n8n credentials/encrypted volume; GitHub secrets stay in GitHub settings. No credential values are stored in the checked-in workflow or example env.

## Current limitations

- No durable background worker, cancellation, retry scheduling/backoff, or crash recovery lease. Queue runs synchronously when requested.
- No integrated Drive upload/download node configuration; n8n user must attach credentials and folder IDs.
- No direct Telegram send/approval card configured; trigger nodes need a real Telegram credential and allowed-user rules.
- Web UI is intended for a trusted localhost user and has no account system/CSRF hardening; do not expose it publicly.
- Video actions in Actions require a file in runner workspace; remote Drive media transfer is a separate integration decision.
- Hook scoring, trend/outlier ranking and thumbnail legibility are heuristics. No claim of virality or guaranteed retention.
