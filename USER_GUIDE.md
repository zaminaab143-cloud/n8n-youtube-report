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

The core pipeline cuts, converts to 9:16, transcribes (mock unless `YTSC_TRANSCRIBER=whisper`), generates SRT/ASS, burns captions, optionally mixes user-authorized music, then drafts metadata. CLI example:

```bash
ytsc produce source.mp4 --start 60 --end 105 --layout blur --style highlight --workdir ~/.ytsc/exports/roblox-story-01
```

Layouts: `blur`, `center`, `pad`, `fill`; styles: `minimal`, `bold`, `highlight`, `neon`, `boxed`. `mock` transcription produces default synthetic text and is **not content recognition**. For real local transcript use `pip install -e '.[whisper]'`, set `YTSC_TRANSCRIBER=whisper`, and choose a model in `.env`. Check generated SRT and adjust before publishing. For TTS, `python -m scripts.voice_generator --help`; generated narration requires manual pronunciation and quality review.

Music mixing is blocked in helper scripts unless you confirm you own or have licensed the track. Do not use platform library tracks outside the allowed scope of their license.

## 3. Story and metadata drafts

```bash
python -m scripts.script_generator "the missing avatar" --output artifacts/story.json
python -m scripts.premiere_markers artifacts/story.json --output artifacts/markers.csv
```

The story output includes five scored hook candidates, narration, shot/pacing map, uncertainty ledger and disclosure recommendation. Curiosity/clarity/emotion scores are simple heuristics. Without `GEMINI_API_KEY` or `GROQ_API_KEY`, local fallback produces an original fictional draft; it is not a guarantee of originality or virality. Provider calls use provider APIs and are not zero-cost guarantees.

The **Metadata** tab drafts title alternatives, description, tags, hashtags, pinned-comment text and thumbnail concepts. Review/edit all fields. A pinned comment is a draft; the client does not post/pin comments.

## 4. Queue and approval

Queue jobs are stored in SQLite. Job status (`queued`, `running`, `done`, `failed`) is queryable in UI and CLI. Exports retain editable caption sidecars and original source remains untouched. In **Exports**, open **Review metadata**, edit fields, save, then explicitly click **Approve metadata**. Editing after approval resets the approval flag. **Upload as private / schedule** makes a separate API request and starts private; a supplied ISO `publish_at` asks YouTube to schedule while privacy remains private. Confirm status and scheduled time in YouTube Studio. The app does not make an unapproved export public.

YouTube upload/OAuth needs the optional `youtube` extra and Google API project configuration. Daily quota is finite and depends on your project; do not assume unlimited free uploads. A video insert has historically cost about 1,600 quota units against a typical 10,000-unit daily quota; check current Google documentation and your Cloud Console. The UI includes rough quota guidance, not live usage.

### YouTube OAuth setup

1. In Google Cloud Console create a project and enable **YouTube Data API v3** and **YouTube Analytics API** (Analytics is optional if not used).
2. Configure OAuth consent screen and create an OAuth Client ID of type **Desktop app**. Restrict who can test it. Download client JSON outside the repository (e.g. `~/.config/ytsc/client_secret.json`).
3. Install `pip install -e '.[youtube]'`; set `YTSC_YOUTUBE_CLIENT_SECRET_FILE` to that local file and configure `YTSC_YOUTUBE_SCOPES` to `https://www.googleapis.com/auth/youtube.upload,https://www.googleapis.com/auth/yt-analytics.readonly` if both functions are needed.
4. Run `ytsc youtube-auth`. Sign into the intended channel in the browser and approve. Tokens are stored in `~/.ytsc/token.json` with restrictive permissions. Never upload this file or share it.
5. To test uploads, approve a draft and select the export in the UI. The app uploads private. Check quota, metadata, and content before a later public release.

OAuth tokens have broad account consequences. Revoke access from Google Account security when no longer needed. Some accounts/projects may require Google verification or API quota review; this app cannot bypass those requirements.

### Analytics

`GET /api/youtube/analytics/<video_id>?days=3` queries available data using authorized OAuth credentials. Availability and latency vary. `scripts/retention_diff.py RETENTION.json TRANSCRIPT.json` aligns actual rows with transcript timestamps, labels temporal hypotheses and never claims causality. It updates `memory/style_rules.md` only with `--approve-rules`.

## 5. QA, thumbnails and Premiere

```bash
python -m scripts.video_qa FINAL.mp4 --transcriber whisper --report artifacts/qa.json --srt artifacts/captions.srt
python -m scripts.thumbnail_sim thumb.png --preview artifacts/thumb-preview.png
python -m scripts.premiere_markers artifacts/story.json --output artifacts/markers.csv
```

QA records dimensions, duration, actual FFmpeg loudnorm measurements, detected silences >1.5 sec, black intervals and caption timestamp status. It measures loudness only; it does not claim to normalize audio. Black/silence flags can be false positives. `--disclosure-reviewed` records a human attestation; it is not a detector.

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
