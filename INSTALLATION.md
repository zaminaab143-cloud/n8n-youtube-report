# Installation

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
- YouTube Data + Analytics: `pip install -e '.[youtube]'`; setup is in USER_GUIDE.md. You need a Google Cloud project, enabled APIs, an OAuth Desktop client and channel authorization.
- Thumbnail/media tooling: `pip install -e '.[media]'` (OpenCV, Pillow, yt-dlp, Auto-Editor). yt-dlp is not a license grant; use media only when you have rights.
- TTS: `pip install -e '.[voice]'`. Edge TTS requires network access and follows Microsoft's service terms; Kokoro can run locally once models/dependencies are installed.

## GitHub Codespaces

1. Push the repository to a GitHub repository and open **Code → Codespaces → Create codespace** on the desired branch.
2. The devcontainer uses Python 3.11 / Node 20 and installs FFmpeg, n8n, and optional Python integrations. It may need several minutes and substantial disk/RAM for Whisper/TTS extras.
3. Add secrets under **Repository Settings → Secrets and variables → Codespaces** (or the Codespace environment), not to files. Do not paste credentials into a notebook or commit.
4. In the Codespaces terminal, run `ytsc serve --host 0.0.0.0 --port 8000`; open the forwarded port. The local studio has no built-in user login, so keep the port private and do not share a public forwarded URL.
5. Set a long random `N8N_ENCRYPTION_KEY` before starting `n8n start` on port 5678. Open its forwarded port, set up the initial owner account, then add credentials from the n8n Credentials screen. The included `docker-compose.yml` is an alternative on a host with Docker Compose.

Codespaces compute/storage is not necessarily free in perpetuity; check current GitHub plan quotas. Free-first does not mean unlimited hosted compute.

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
