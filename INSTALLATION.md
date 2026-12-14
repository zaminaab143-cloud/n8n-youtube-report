# Installation

For the shortest path to a real, locally processed channel workflow (including YouTube OAuth and avoiding synthetic demo captions), follow [QUICKSTART_CHANNEL.md](QUICKSTART_CHANNEL.md).

## Linux (Ubuntu/Debian)

1. Install Python 3.11, Node.js 20 if you want n8n, and FFmpeg. On supported Ubuntu releases: `sudo apt update && sudo apt install python3.11 python3.11-venv ffmpeg`.
2. Clone the repository and enter it.
3. Create the environment and install the core app:

```bash
python3.11 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
pip install -e '.[dev]'
```

4. `cp .env.example .env` and edit only the settings you need. Do not commit `.env`.
5. Run `ytsc --help`, then `ytsc serve`.

If FFmpeg is not installed on PATH, `imageio-ffmpeg` supplies a bundled FFmpeg binary. FFprobe is optional; the app has an ffmpeg-output probe fallback. Some packaged FFmpeg builds may lack libass, which is needed for burned captions. Check with `ffmpeg -version` and test `ytsc produce` on a copy before a large batch.

## Windows 10/11

1. Install Python 3.11 (select “Add Python to PATH”).
2. Install FFmpeg using a trusted package manager such as `winget install Gyan.FFmpeg`, or download a reputable FFmpeg build and add its `bin` directory to PATH.
3. In PowerShell, from the repository directory:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
Copy-Item .env.example .env
ytsc --help
 ytsc serve
```

If PowerShell blocks activation, use `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` only if permitted by your organization, or invoke `.venv\Scripts\python.exe` directly. Do not use administrator privileges for normal app operation.

## Optional features

- Whisper: `pip install -e '.[whisper]'`; local model files download on first use and consume disk/RAM. Start with `tiny` or `base` on a low-resource computer.
- YouTube Data + Analytics: `pip install -e '.[youtube]'`; setup is in USER_GUIDE.md. Local mode uses an OAuth Desktop client. Hosted account mode needs a Google OAuth Web client and exact HTTPS callback URI; each user authorizes their own channel.
- Thumbnail/media tooling: `pip install -e '.[media]'` (OpenCV, Pillow, yt-dlp, Auto-Editor). yt-dlp is not a license grant; use media only when you have rights.
- TTS: `pip install -e '.[voice]'`. Edge TTS requires network access and follows Microsoft's service terms; Kokoro can run locally once models/dependencies are installed.

## GitHub Codespaces

1. Push the repository to a GitHub repository and open **Code → Codespaces → Create codespace** on the desired branch.
2. The devcontainer uses Python 3.11 / Node 20 and installs FFmpeg, n8n, and optional Python integrations. It may need several minutes and substantial disk/RAM for Whisper/TTS extras.
3. Add secrets under **Repository Settings → Secrets and variables → Codespaces** (or the Codespace environment), not to files. Do not paste credentials into a notebook or commit.
4. By default the studio has no login and `ytsc serve` is loopback-only. For separate accounts on a forwarded HTTPS port, set Codespace environment secrets/variables (never commit them): `YTSC_ACCOUNT_MODE=true`, `YTSC_SIGNUP_ENABLED=true`, `YTSC_SESSION_SECRET` (generate with `python -c 'import secrets; print(secrets.token_urlsafe(48))'`), `YTSC_PUBLIC_DEPLOY=true`, and `YTSC_COOKIE_SECURE=true`. Then run `ytsc serve --host 0.0.0.0 --port 8000`. Users self-register; each gets separate database/media/exports/YouTube token. Do not expose over plain HTTP.
5. Set a long random `N8N_ENCRYPTION_KEY` before starting `n8n start` on port 5678. Open its forwarded port, set up the initial owner account, then add credentials from the n8n Credentials screen. The included `docker-compose.yml` is an alternative on a host with Docker Compose.

Codespaces compute/storage is not necessarily free in perpetuity; check current GitHub plan quotas. Free-first does not mean unlimited hosted compute.

## Multi-account Docker deployment (single-node beta)

The Docker recipe enables self-signup and isolates each account's library, SQLite database, media/exports, and YouTube OAuth token. It is an early single-node account system—not a mature SaaS: email verification, password reset, account deletion, billing, and horizontal scaling are not implemented. Basic per-account storage and active-job caps plus process-local login throttling are available; these are not robust multi-instance abuse controls. Put it behind an HTTPS reverse proxy with request/body limits and rate limits before remote access.

1. Install Docker Compose and create a private `.env` (ignored by Git) with an independent random session-signing secret:
   ```bash
   printf 'YTSC_SESSION_SECRET=%s\n' \
     "$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')" > .env
   printf 'YTSC_SIGNUP_ENABLED=true\n' >> .env
   ```
2. Start the application: `docker compose -f compose.studio.yml up -d --build`.
3. The container binds to `127.0.0.1:8000` and requires secure cookies. Configure your HTTPS proxy/domain to forward to that local port; visit the HTTPS URL and create an account. Persistent account data lives in the `studio_data` named volume.
4. To use real transcription, set `YTSC_EXTRAS=server,whisper` in `.env` and rebuild the image, then set `YTSC_TRANSCRIBER=whisper` (and optionally `YTSC_WHISPER_MODEL=tiny` for lower memory). The model downloads on first use into the persistent data volume. Or install locally with `pip install -e '.[whisper]'`. The default `mock` transcriber creates synthetic text and is not suitable for publishable captions.

`ytsc serve` refuses a non-loopback bind unless account mode, session signing, and secure cookies are enabled. In public mode, `YTSC_PUBLIC_DEPLOY=true` requires all three; the public Docker config supplies account mode and secure cookies. Hosting, domain, TLS, video processing capacity, and YouTube/Drive credentials are the operator's responsibility; there is no centrally hosted public service or shared public URL included.

## Optional n8n via Docker Compose

```bash
cp .env.example .env
# Edit N8N_ENCRYPTION_KEY to a long random secret; do not check it in.
docker compose up -d
```

The `n8n_data` named volume holds encrypted credentials and workflow state. Protect it and keep the encryption key backed up securely. This compose file runs n8n only; it does not configure Google/Telegram/GitHub accounts.

## Smoke test

```bash
pytest -q
ytsc --version
ytsc inspect path/to/a-small-test-video.mp4
```

A test suite uses synthetic, temporary video files. It does not require Google or YouTube credentials. See troubleshooting in USER_GUIDE.md.
