# User guide

## 1. Set niche profile and creative safety

Edit `config/niche_profile.json`. Required fields validate at runtime. Defaults describe fictional Roblox Stories, English, 165 WPM, maximum ~3 seconds between visual changes, hook archetypes, research queries, and compliance reminders. Local fallback story drafts are fiction; review any provider-generated text and label fiction appropriately.

## 2. Make or select an authorized source

Use your own Roblox gameplay capture, original animation, or media with permission. The app does not fetch other creators' video. Keep original files backed up: imports do not modify originals and cleanup only targets generated intermediates.

### Import video

- Start `ytsc serve`.
- In **Library**, upload a file or import a local path. A path is interpreted by the machine hosting Flask, not your browser.
- In the CLI, use `ytsc inspect your-video.mp4` to see resolution, duration, streams and file size.

### Detect / select segments

- **Shorts Editor** → choose video → **Auto-detect segments**. Scene/silence boundaries are heuristics, not story understanding; inspect and edit times.
- Enter manual timestamps in seconds to create a job. Do not assume auto-detected segments are suitable.
- `ytsc detect VIDEO --min 20 --max 60 --target 45` prints proposed ranges. `ytsc batch VIDEO` places candidate jobs in SQLite; `--auto` starts processing immediately.

### Render

The core pipeline cuts, converts to 9:16, transcribes (mock by default; the web UI can store a per-workspace Whisper choice), generates SRT/ASS, burns captions, optionally mixes user-authorized music, then drafts metadata. CLI example:

```bash
ytsc produce source.mp4 --start 60 --end 105 --layout blur --style highlight --workdir ~/.ytsc/exports/roblox-story-01
```

Layouts: `blur`, `center`, `pad`, `fill`; styles: `minimal`, `bold`, `highlight`, `neon`, `boxed`. `mock` transcription produces default synthetic text and is **not content recognition**. In the web UI, install `pip install -e '.[whisper]'`, restart, then choose Whisper, model size, and audio language in **Settings → Local transcription**; these preferences are stored in the local workspace/account database and applied to web production jobs. For CLI-only use, set `YTSC_TRANSCRIBER=whisper` and `YTSC_WHISPER_MODEL=base` in `.env`. Check generated SRT and adjust before publishing. For TTS, `python -m scripts.voice_generator --help`; generated narration requires manual pronunciation and quality review.

Music mixing is blocked in helper scripts unless you confirm you own or have licensed the track. Do not use platform library tracks outside the allowed scope of their license.

## 3. Story and metadata drafts

```bash
python -m scripts.script_generator "the missing avatar" --output artifacts/story.json
python -m scripts.premiere_markers artifacts/story.json --output artifacts/markers.csv
```

The story output includes five scored hook candidates, narration, shot/pacing map, uncertainty ledger and disclosure recommendation. Curiosity/clarity/emotion scores are simple heuristics. Without `GEMINI_API_KEY` or `GROQ_API_KEY`, local fallback produces an original fictional draft; it is not a guarantee of originality or virality. Provider calls use provider APIs and are not zero-cost guarantees.

The **Metadata** tab drafts title alternatives, description, tags, hashtags, pinned-comment text and thumbnail concepts. Review/edit all fields. A pinned comment is a draft; the client does not post/pin comments.

## 4. Queue and approval

Queue jobs are stored in SQLite. Job status (`queued`, `running`, `done`, `failed`) is queryable in UI/API. Exports retain editable caption sidecars, audio-normalization measurements and a local artifact manifest; original source remains untouched. The final encoded render is normalized by default to -14 LUFS integrated loudness and -1 dBTP true peak, then remeasured. `ShortConfig(normalize_audio=False)` disables it; `target_lufs` and `true_peak_dbtp` can be overridden in the production job config. If remeasurement misses either threshold the report carries a warning; review/listen before approval. QA measurement is separate and does not normalize. In **Exports**, open **Review metadata**, edit fields, save, then explicitly **Approve metadata**. **Reject / request revision** withdraws approval; editing also resets it. **Upload as private / schedule** is a separate API request; a supplied ISO `publish_at` schedules while privacy remains private. Before upload, explicitly designate whether the content is made for kids; this is sent as YouTube's `selfDeclaredMadeForKids` field. The upload client rejects public/unlisted uploads; change visibility later in YouTube Studio after review. Upload response and status are persisted in SQLite and duplicate completed/in-flight uploads are blocked. A transport/API error after upload begins is recorded as `unknown` and the same metadata ID cannot be retried blindly (the server may have accepted it); reconcile in YouTube Studio before creating a fresh approved draft. Confirm status and scheduled time in YouTube Studio. Nothing is uploaded unless the metadata record is explicitly approved.

### One-job run → review → upload → analytics

1. Start the local studio: `ytsc serve` (default `http://127.0.0.1:8000`). Submit a job with an authorized source path and time range, for example:
   ```bash
   curl -s http://127.0.0.1:8000/api/jobs/short -H 'Content-Type: application/json' \
     -d '{"video_path":"/absolute/path/source.mp4","start":12,"end":48,"config":{"transcriber":"mock"}}'
   ```
2. Copy the returned job `id`, then run it once: `curl -X POST http://127.0.0.1:8000/api/jobs/JOB_ID/run`. Inspect `status`, `output`, `video_path`, `quality_report`; enumerate local deliverables with `GET /api/jobs/JOB_ID/artifacts`. The default mock transcript is for testing only; install/configure Whisper for real captions.
3. In the UI **Exports → Review metadata**, inspect the video/captions/audio report, revise title/description/tags, then choose **Approve metadata**. **Reject / request revision** blocks upload until reviewed and approved again. The API equivalent is `POST /api/metadata/drafts/METADATA_ID/approve`.
4. Click **Upload as private / schedule** only after your explicit approval. The app records the publish result at `GET /api/youtube/publishes`, refuses an unapproved draft and prevents repeat completed/in-flight uploads. Verify actual visibility/schedule in YouTube Studio.
5. After YouTube reports data available, request retention: `GET /api/youtube/analytics/VIDEO_ID?days=3`. Read persisted snapshots at `GET /api/youtube/analytics-reports?video_id=VIDEO_ID`. Empty rows/access errors are marked unavailable, not filled with estimates.

For an API-only local test, use a fake/mocked API in tests. Do not interpret mock credentials or synthetic content as a live publish.

YouTube upload/OAuth needs the optional `youtube` extra and Google API project configuration. Daily quota is finite and depends on your project; do not assume unlimited free uploads. A video insert has historically cost about 1,600 quota units against a typical 10,000-unit daily quota; check current Google documentation and your Cloud Console. The UI includes rough quota guidance, not live usage.

### YouTube OAuth setup

For a local, single-user install:
1. In Google Cloud Console create a project and enable **YouTube Data API v3** and **YouTube Analytics API** (Analytics is optional if not used).
2. Configure the OAuth consent screen and create an OAuth Client ID of type **Desktop app**. Restrict who can test it. Download its JSON and keep it outside the repository.
3. Install `pip install -e '.[youtube]'`. In the local app open **Settings → YouTube account**, import the Desktop-client JSON, then click **Connect YouTube in browser**. The app stores the client JSON and per-user token under `~/.ytsc` with restrictive local permissions. Never commit or share either file.
4. If the UI browser flow cannot launch on your machine, set `YTSC_YOUTUBE_CLIENT_SECRET_FILE` to the JSON path and run `ytsc youtube-auth` from the same local environment as a fallback. The default scopes include YouTube upload, read-only channel identity verification, and Analytics read-only access. If you override `YTSC_YOUTUBE_SCOPES`, retain the scopes needed for the features you use; the channel verification action needs YouTube read-only scope.

For a hosted **account-mode** installation, create a Google OAuth Client ID of type **Web application** (Desktop clients cannot use the hosted callback). Set `YTSC_YOUTUBE_CLIENT_ID`, `YTSC_YOUTUBE_CLIENT_SECRET`, and `YTSC_YOUTUBE_REDIRECT_URI=https://YOUR_DOMAIN/oauth/youtube/callback`; add that exact URL to the Google OAuth client's authorized redirect URIs. Enable the same APIs/scopes. Each signed-in user connects their own channel from **Settings → YouTube account**; tokens are stored in that user's private data directory. OAuth is not exercised live by tests.

In either mode, uploads remain private and require an explicit approved metadata draft. Check quota, channel, metadata, and content before any later public release.

OAuth tokens have broad account consequences. Revoke access from Google Account security when no longer needed. Some accounts/projects may require Google verification or API quota review; this app cannot bypass those requirements.

### Analytics

`GET /api/youtube/analytics/<video_id>?days=3` queries available retention data using authorized OAuth credentials (1–30 days). Each response, including unavailable/error status with empty rows, is persisted in SQLite; query history is available at `GET /api/youtube/analytics-reports?video_id=<id>`. Authenticated channel analytics are not public competitor metrics. `scripts/retention_diff.py RETENTION.json TRANSCRIPT.json` aligns supplied actual rows with transcript timestamps, labels temporal hypotheses and never claims causality. It updates `memory/style_rules.md` only with `--approve-rules`.

## 5. QA, thumbnails and Premiere

```bash
python -m scripts.video_qa FINAL.mp4 --transcriber whisper --report artifacts/qa.json --srt artifacts/captions.srt
python -m scripts.thumbnail_sim thumb.png --preview artifacts/thumb-preview.png
python -m scripts.premiere_markers artifacts/story.json --output artifacts/markers.csv
```

QA records dimensions, duration, FFmpeg loudnorm measurements against -14 LUFS/-1 dBTP targets, detected silences >1.5 sec, black intervals and caption timestamp status. QA itself measures only; the production pipeline applies normalization before QA. Loudness misses are marked for review. Black/silence flags can be false positives. `--disclosure-reviewed` records a human attestation; it is not a detector.

## 6. n8n and notifications

Import `n8n/studio_master_workflow.json` through n8n **Workflows → Import from File**. It is inactive by design. Configure `YTSC_STUDIO_API_BASE_URL` as an n8n environment variable reachable from the n8n process (not `localhost` from inside a container; use a reachable host name/forwarded URL). Then:

- Attach your Telegram credential to the Telegram trigger and the two Telegram send nodes. Restrict Telegram to your own account. In **Parse allowlisted Telegram insight approval**, enter only your numeric Telegram user ID in the `allowedIds` set before activating; the node rejects all senders while the set is empty. Set `YTSC_TELEGRAM_APPROVER_CHAT_ID` for QA notification delivery. Send `/insight-approve <topic>` to create a draft after approving the insight; publishing approval remains separate in the local Exports UI.
- Set n8n environment variables `YTSC_GITHUB_REPOSITORY=owner/repo`, `YTSC_GITHUB_REF` (the branch that contains the Actions files), and `YTSC_STUDIO_API_BASE_URL` (reachable from n8n, not browser localhost). Attach a **Header Auth** credential to each GitHub Actions dispatch node with `Authorization: Bearer <fine-grained GitHub token>` and `Actions: write` permission for that repository. Do not put the token in workflow JSON or a node expression.
- Configure the Drive trigger folder ID and organize Drive into `01_Sources`, `02_Research`, `03_Scripts`, `04_Production`, `05_Analytics` as desired. No folder is created automatically by this repo. Stage 3 passes a Drive file ID to Actions; add GitHub secret `GDRIVE_SERVICE_JSON` with an authorized service account, enable Drive API and share the intended video/folder with that service-account email. The workflow downloads to the runner (max 2 GB), QA runs, then the artifact is uploaded. Keep permissions narrow and remove the secret when not needed.
- Configure `YTSC_RESEARCH_CALLBACK_URL` / `YTSC_QA_CALLBACK_URL` and `YTSC_CALLBACK_TOKEN` as GitHub Actions secrets. In n8n, set the matching webhook authentication (Header Auth/Bearer) rather than leaving callback endpoints public. The `creative-approval`, `published-event`, and `analytics-review` webhooks also need authentication/rate limiting before public deployment.
- Test each branch while the workflow is inactive. The `published-event` webhook begins the 72-hour wait and must only be called after a real publish event. Analytics fetch requires YouTube OAuth with Analytics read-only scope. Review hypotheses before updating `memory/style_rules.md`. No node changes a video to public.

Google Drive / Telegram nodes and live OAuth are not exercised by automated tests. They require your accounts and current n8n node versions.

## 7. Troubleshooting

- **FFmpeg missing:** install it on PATH or use the `imageio-ffmpeg` fallback. Verify `ffmpeg -version`.
- **Subtitles cannot burn:** FFmpeg build needs libass; use a build with libass or keep captions as editable sidecar files.
- **Whisper too slow/out of memory:** select `tiny`/`base`, close other apps, or test on shorter clips. Model download occurs on first use.
- **OAuth missing dependency:** `pip install -e '.[youtube]'`; confirm Desktop OAuth JSON and enabled API.
- **Upload is blocked:** metadata must be saved and explicitly approved; verify local token and file. API quotas, channel status, copyright, or policy may also block it.
- **n8n request fails in Docker/Codespaces:** `localhost` refers to the n8n container, not your browser/app. Configure `YTSC_STUDIO_API_BASE_URL` to a reachable service origin and check firewall/port forwarding.
- **GitHub Action cannot find media:** it only sees checked-out files. Do not commit private/large video; run local QA or add a separately reviewed authenticated download flow.
