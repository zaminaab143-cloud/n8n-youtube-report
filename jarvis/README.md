# JARVIS — your always-on, autonomous agent ("Ultron-lite"), with VOICE

An autonomous personal agent that runs 24/7 on a **free cloud server**, talks to
you from **WhatsApp**, and answers your **voice** ("Hey JARVIS", Siri-style). It
reads your Gmail, Google Calendar and Drive, runs scheduled jobs on its own, and
**handles your whole work** — while your phone does **zero compute** (it only
captures mic audio / renders chat).

```
   your phone: WhatsApp OR voice (mic + speaker)   (no LLM, no tools)
        │
        ▼  WhatsApp servers  /  voice HTTP upload
   FREE VPS ── Hermes (JARVIS) + Baileys bridge + Ollama model + Whisper + voice gateway
        │
        ├─ cron jobs (morning brief, watchdog, self-review)  ── continuity = memory
        ├─ Gmail   (tools/gmail.py)
        ├─ Calendar(tools/gcal.py)
        ├─ Drive   (tools/gdrive.sh / rclone)
        └─ terminal / web / code execution on the server
```

## What "Ultron-like" means here (and the safety guardrails)
- **Persistent identity** — `SOUL.md` defines JARVIS: proactive chief-of-staff,
  owner-locked to your number (`919469900145`).
- **Self-running** — `cron` jobs fire on a schedule; `--continuity` keeps memory
  across runs, so it learns your context over time.
- **Self-improving (gated)** — a self-review job proposes edits to its own tools
  or `SOUL.md`. Because `protected_instruction_files: true`, applying any change
  prompts **you on WhatsApp for approval**. Nothing changes without you.
- **Side-effects need your yes** — sending email, deleting, posting publicly,
  installing packages, or editing its own brain all require your explicit
  WhatsApp confirmation. Read/summarize/monitor are autonomous.

## Deploy (one command, on the free VPS)
See `FREE_VPS_WHATSAPP.md` (parent repo) to get a free Oracle Always-Free ARM
server, then on that server:
```bash
git clone <your-repo> n8n-youtube-report && cd n8n-youtube-report/jarvis
chmod +x deploy.sh cron-jobs.sh tools/*.sh tools/*.py
./deploy.sh --model llama3.1:8b
```
`deploy.sh` installs Hermes + the WhatsApp bridge + Ollama, writes the config and
`SOUL.md`, pulls the model, registers the cron jobs, prints a **QR** for you to
scan with WhatsApp (Linked devices → Link a device), and starts the gateway as a
systemd service.

### The 3 things only you can do (not automatable)
1. **Get the free server** (Oracle needs a card for ID verify — not charged).
2. **Google OAuth** — create a Google Cloud OAuth *Desktop* client, drop
   `credentials.json` into `~/jarvis/tools/`, then `python3 gmail.py setup` and
   `bash gdrive.sh setup` (each opens a one-time browser flow).
3. **Scan the WhatsApp QR** with your phone.

## Voice mode (Siri-like)
The VPS has no mic, so **your phone captures speech** (light) and the **server does
all the thinking** (Whisper → JARVIS → spoken reply). Two pieces:
- **`voice/voice_gateway.py`** — FastAPI service on the VPS: receives audio,
  transcribes with Whisper, calls `hermes chat --oneshot` (JARVIS + SOUL.md +
  tools), returns the reply. The phone speaks it via native TTS.
- **`voice/www/index.html`** — open on your phone: tap mic **or just say
  "Hey JARVIS"** (browser wake-word). Records, uploads, plays the answer.
- **`voice/android_tasker.md`** — make it always-listening on Android (Tasker).

Install: `bash jarvis/voice/start_voice.sh` (add `--with-tts` for server-side
speech). Open port 8000 in the VPS firewall. Point the web client at
`http://<VPS_IP>:8000/voice`.

## Use it
Just message **or talk to** JARVIS. Try:
- (voice) "Hey JARVIS, what's on my calendar today and is there anything urgent in email?"
- "Open Spotify and play my liked songs." (it sends `open:com.spotify.music` + `play` to your phone)
- "Type 'On my way' into WhatsApp and hit send." (it runs `type:` on your phone)
- "Summarize my unread email and draft replies."
- "Book a dentist appointment tomorrow at 3pm." (it confirms, then `gcal.py add`)
- "Anything due this week in my Drive?"
- "Draft a reply to the bank email and wait for my OK before sending."
- "Set a reminder to call mom at 7pm." (it schedules a cron job for you)
- "Propose one improvement to yourself." (it messages you a proposal to approve)

## Phone control (offline on-device actions)
JARVIS can also **act on your phone** — open apps, type, tap, play media — with the
action executing **locally on the device** (the LLM stays on the VPS).
- **`tools/phone_control.py`** — VPS client that pushes a command to the phone (ntfy).
- **`phone/termux_phone_listener.py`** — on-phone Termux listener that runs the
  command via Android `am` / `input` / Termux (long-polls ntfy, whitelist-enforced).
- **`phone/android_phone.md`** — full setup (secret ntfy topic, Termux permissions,
  Tasker alternative, command vocabulary).
Flow: `JARVIS (VPS) --ntfy--> phone listener --am/input/termux-*--> apps`.

## Files
- `SOUL.md` — the agent's identity/operating rules (voice + full-work edition).
- `jarvis.config.yaml` — full Hermes config (model, WhatsApp, cron, guardrails).
- `cron-jobs.sh` — registers the autonomous jobs.
- `tools/gmail.py` — headless Gmail reader (OAuth-once).
- `tools/gcal.py` — Google Calendar reader/creator (OAuth-once).
- `tools/gdrive.sh` — rclone wrapper for Google Drive.
- `tools/phone_control.py` — push an on-phone action command (ntfy).
- `tools/self_improve.py` — self-review context digest (no writes).
- `phone/termux_phone_listener.py` — on-phone executor (open/type/tap/play).
- `phone/android_phone.md` — phone automation setup (Termux + Tasker).
- `voice/voice_gateway.py` — FastAPI Whisper→JARVIS→reply service.
- `voice/www/index.html` — phone web client ("Hey JARVIS" wake word + mic).
- `voice/android_tasker.md` — always-listening setup on Android.
- `deploy.sh` — one-command bootstrap on the VPS (`--voice` adds the voice gateway).

## Notes / limits
- Free tiers may reclaim idle instances; log in monthly.
- `cron --deliver platform:<id>` targets your WhatsApp chat. If a job doesn't
  push, confirm the chat id with `hermes status` after pairing, or use
  `hermes send` as a fallback.
- Model choice vs RAM: `llama3.1:8b` needs ~6–8 GB; on 24 GB ARM you can go
  bigger. On tiny tiers use `llama3.2:1b`.
