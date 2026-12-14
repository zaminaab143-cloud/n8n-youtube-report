# Final readiness audit

**Audit date:** 2026-12-14 (UTC)

**Repository:** `zaminaab143-cloud/n8n-youtube-report`

**Working branch:** `arena/7020c5b5-n8n-youtube-report`

**Base commit:** `045f50a1aceac76cc2e622956da1d7932ff71800`

## Verdict

The repository is ready for a **local, operator-configured trial** after the channel owner installs it, configures their own Google OAuth Desktop client, and verifies the chosen channel. It is **not** a live/deployed service and has not been authorized against the user's real YouTube channel. Do not treat automated or mocked checks as proof of a successful real upload.

The most direct no-hosting-cost path is documented in [`QUICKSTART_CHANNEL.md`](QUICKSTART_CHANNEL.md). The local server binds to loopback by default. Do not expose it publicly as-is.

## End-user path audited

1. Install the local Python application and optional YouTube/Whisper extras.
2. Create a Google OAuth Desktop client, open local **Settings → YouTube account**, import its JSON, and start the browser authorization. A channel-identity check is available after consent; the CLI loopback command remains a fallback.
3. In **Settings → Local transcription**, select Whisper, model size, and audio language. Preferences persist in the workspace/account database and are passed into queued jobs. Run `ytsc doctor` for offline prerequisite checks; it checks FFmpeg, writable folders, Whisper configuration, OAuth client libraries/configuration, and token presence without making network calls or printing secrets.
4. Run `ytsc serve` locally, process authorized media, inspect the rendered video/audio/captions, and revise the metadata draft.
5. Explicitly approve the reviewed draft and declare whether it is made for kids. Uploads are enforced as private; a later visibility change must be performed manually in YouTube Studio.
6. Verify the actual upload in YouTube Studio before relying on it. Reconcile any uncertain upload result there before retrying.

The UI warns when mock transcription is active because it creates synthetic captions. Optional LLM/Drive/Telegram/n8n integrations are disclosed as separate operator setup and are not required for the local channel workflow. The checked-in creative profile is Roblox Stories; owners of other channels should adapt `config/niche_profile.json` before using its creative/research features.

## Safety and isolation findings

- Local use is the recommended mode. The web app is loopback-only by default; non-loopback CLI binds require explicit public-deployment mode, account isolation, signing secret, secure cookies, and an HTTPS proxy.
- The upload path requires explicit metadata approval, rejects non-private upload privacy, persists attempts, and blocks repeat or unresolved attempts. YouTube's `selfDeclaredMadeForKids` audience field must be explicitly chosen before upload.
- Account mode provides per-user SQLite/media/export/token separation, signup/login, same-origin protections, upload limits, and basic storage/active-job caps. It remains a single-node beta: no email verification, password recovery, account deletion, billing, or robust multi-instance abuse controls.
- Only authorized/owned media should be used. The app does not claim private competitor access. Analytics uses authorized YouTube APIs and stores unavailable responses without inventing rows.
- The default `mock` transcriber is not real speech recognition. Use local Whisper and proofread its captions, or manually replace them.

## Missing / not verified

- Google OAuth Desktop setup, real channel identity, YouTube upload, captions, schedule, and Analytics were **not** live-tested; no user credentials were provided. `ytsc doctor` cannot validate these remotely.
- No hosting, permanent public URL, domain, HTTPS proxy, Google OAuth Web client, or email/account-recovery service has been provisioned. Docker Compose/image deployment could not be run because Docker is unavailable in the sandbox.
- Google Drive, Telegram, Gemini/Groq, n8n, GitHub Actions execution, and external provider configuration remain operator setup tasks. Their presence in repository files is not evidence of live service access.
- Zero hosting fees are possible by running locally, but this does not eliminate electricity, internet, hardware/storage, or quota limits. Free cloud tiers are not a guaranteed reliable public host.
- A real first upload should be a private test. The operator must check rights, audience classification, disclosure, content, audio, captions, and metadata and manually change visibility later if appropriate.

## Verification performed

- Full test suite: **60 passed**.
- Python source parsed successfully; JavaScript syntax check and `git diff --check` passed.
- `ytsc doctor` was exercised in an isolated temporary home. It correctly reported FFmpeg/writable folders and blocked channel readiness because no OAuth client/token was configured; it made no network calls.
- A fresh package wheel was built after the final code edits; it includes the CLI and YouTube client. Compose and Actions YAML, `pyproject.toml`, and the n8n workflow graph parsed successfully.
- Docker Compose could not be executed because the Docker binary/engine is unavailable. No live deployment, OAuth flow, or upload was performed.

## Current workspace state

Changes are on the active branch named above and are uncommitted. No deployment or GitHub push is implied by this audit.
