# Run your channel locally (no hosting bill)

This is the shortest supported route to use the studio for a channel you own or are authorized to manage. It runs on your computer; it does not create a hosted public service. Keep original media backed up.

## 1. Install the local app

Use Python 3.11 and, if available, a system FFmpeg install. First review `config/niche_profile.json`: the checked-in creative defaults are for fictional Roblox Stories and may not fit your channel. Update them to your real niche/voice; do not present generated fictional scripts as factual stories. Create and activate the environment from the repository directory:

Linux/macOS:
```bash
python3.11 -m venv .venv
. .venv/bin/activate
```

Windows PowerShell:
```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Then install and create your private environment file:
```bash
python -m pip install --upgrade pip
pip install -e '.[youtube,whisper]'
cp .env.example .env                 # Windows PowerShell: Copy-Item .env.example .env
```

The YouTube and Whisper features are optional extras. Whisper runs locally after its model is downloaded, but requires disk space, memory, and may be slow on a CPU. Start with `tiny` on a low-resource computer or `base` for a quality/speed balance. No paid LLM or TTS integration is required for the basic edit-and-upload flow.

## 2. Connect your own YouTube channel and transcription

1. In Google Cloud Console, create a project and enable **YouTube Data API v3**.
2. Configure the OAuth consent screen for your use. If the app is in testing mode, add the Google account that owns/manages your channel as a test user.
3. Create an OAuth client with type **Desktop app** and download its client JSON. Do not commit it or send it to anyone.
4. Start the app locally with `ytsc serve` and open `http://127.0.0.1:8000`. In **Settings → YouTube account**, import the Desktop client JSON, then click **Connect YouTube in browser**. Choose the intended channel account and complete Google's consent screen. Back in Settings, click **Verify authorized channel** and confirm its displayed title/handle before uploading. The client and refresh token are stored in your local `~/.ytsc` directory with restrictive file permissions where supported by your OS. If the app cannot open a browser, run `ytsc youtube-auth` in a terminal as a fallback.
5. In **Settings → Local transcription**, choose Whisper, select `tiny` (lower resource use) or `base`, and choose the audio language (or auto-detect). The selected engine/model are saved in the workspace database and used by web production/transcription jobs. Whisper is installed by the setup command above. If you skipped it, run `pip install -e '.[whisper]'` in the app's Python environment, restart the app, then select Whisper.
6. Run `ytsc doctor` to check local prerequisites. It is offline-only; it does not validate Google credentials or make a test upload. Fix any `[BLOCK]` results. Keep the server local: do not add `--host 0.0.0.0` or forward the port to the public internet.

OAuth availability, Google consent requirements, API quotas, and eligibility can depend on your Google project/account. The app cannot bypass them. If authorization is blocked, finish the consent-screen/test-user setup in Google Cloud before continuing; do not paste secrets into chat or source files.

## 3. Make and inspect a first Short

Use a short test from your own gameplay/recording or other media you have permission to use. Keep the original untouched. In the UI:

1. **Library** → upload the test video.
2. **Shorts Editor** → select it and detect or enter a promising segment. Treat auto-detection as suggestions; review the start/end yourself.
3. Queue and produce one clip. Wait for completion; check the result and QA report in **Exports**.
4. Review the rendered clip, listen to its audio, correct the generated captions, inspect the title, description, and other metadata, and explicitly choose the made-for-kids audience designation based on the content and YouTube's rules. Speech recognition is not perfect.
5. Use **Reject / request revision** if anything is wrong. Otherwise save edits, then explicitly approve the metadata.
6. Only after that approval, click **Upload as private / schedule**. For your first test, upload as **private** (no schedule). Confirm the result and visibility in YouTube Studio. A successful API response is not a substitute for checking the channel.

The app intentionally does not make a video public. Change visibility later yourself in YouTube Studio only after you have checked rights, disclosures, captions, framing, sound, and metadata.

## Every session

```bash
. .venv/bin/activate    # Windows: .\.venv\Scripts\Activate.ps1
ytsc serve
```

Keep the terminal open. Go to **Settings** to check the channel connection. If a YouTube upload reports an uncertain/unknown result, check YouTube Studio before attempting anything again; do not blindly duplicate the upload. Back up `~/.ytsc` privately, especially the database, exports, and OAuth token. Revoke the OAuth grant from your Google Account when you no longer use it.

## Cost and boundaries

This workflow avoids paid hosting by using your own computer. FFmpeg and local transcription software are free to use, but downloads consume disk/bandwidth and your computer/internet/electricity are yours. YouTube API access has quotas and Google may impose consent or verification requirements. Hosted LLM/TTS and cloud deployment are not needed for this route and may have charges or changing free-tier limits. Use only content you own or are licensed to use.

For advanced configuration and troubleshooting, see [USER_GUIDE.md](USER_GUIDE.md) and [INSTALLATION.md](INSTALLATION.md). Automated tests use mocks/local files and do not verify your real OAuth, channel, upload, or analytics account.
