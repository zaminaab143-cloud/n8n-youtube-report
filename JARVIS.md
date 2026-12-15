# JARVIS — your always-on autonomous agent (voice + WhatsApp + on-phone actions)

A persistent personal agent that runs 24/7 on a **free cloud server** and acts as
your chief of staff. It talks to you on **WhatsApp**, answers your **voice**
("Hey JARVIS"), reads your **Gmail / Google Calendar / Drive**, runs on a schedule,
and can even **control your phone** (open apps, type, play media) — with the LLM
and all heavy compute on the server, so your phone does **zero inference**.

```
   YOU ──┬─ WhatsApp text ──────────────┐
         ├─ Voice ("Hey JARVIS") ───────┤
         └─ Phone actions (tap/type) ◄──┼── JARVIS (VPS)
                                         │   Hermes + Ollama model
                                         │   + Baileys WhatsApp bridge
                                         │   + Whisper (voice) + voice gateway
                                         │   + Gmail/Calendar/Drive tools
                                         │   + cron (autonomous loop)
                                         │   + phone_control → ntfy → phone
```

## One-command deploy (on a free VPS)
Provision a free Oracle Always-Free ARM server (see `FREE_VPS_WHATSAPP.md`), then:
```bash
git clone <your-repo> n8n-youtube-report && cd n8n-youtube-report/jarvis
chmod +x deploy.sh cron-jobs.sh voice/*.sh tools/*.sh tools/*.py phone/*.sh phone/*.py
./deploy.sh --model llama3.1:8b --voice --phone
```
`deploy.sh` installs Hermes + the WhatsApp bridge + Ollama, writes the config and
`SOUL.md`, pulls the model, registers the autonomous cron jobs, optionally installs
the voice gateway and sets the on-phone control topic, then prints a **QR** for you
to scan with WhatsApp. You finish 3 manual steps: get the free server, do the one-time
Google OAuth, scan the QR.

## Three ways to use it
- **WhatsApp** — text JARVIS anything. It also proactively pushes briefs/alerts.
- **Voice** — open `jarvis/voice/www/index.html` on your phone, tap mic or say
  "Hey JARVIS". Speech → Whisper → JARVIS → spoken reply. (Install with `--voice`.)
- **On-phone actions** — JARVIS can open apps, type, tap, play media *on your phone*
  via `phone_control.py` → ntfy → `termux_phone_listener.py`. Execution is offline
  on the device. (Enable with `--phone`; see `jarvis/phone/android_phone.md`.)

## What it does ("handle my whole work")
- Email triage + drafted replies (sends only after your approval).
- Calendar: "What's today?", "Book X tomorrow 3pm", "When am I free?"
- Drive: find / organize / summarize files.
- Reminders/tasks scheduled as cron jobs.
- Proactive morning brief + watchdog + self-review (proposes its own improvements,
  applied only after your WhatsApp OK).

## Safety by design
- **Owner-locked:** `allowed_users: ["919469900145"]` — only you can drive it.
- **No rogue actions:** email sends, deletions, and on-phone actions require your
  explicit approval. On-phone commands use `phone_control.py --confirm` (holds,
  waits for a `YES`) and a whitelist of verbs — a leaked topic can't run shell.
- **Self-improvement is gated:** `protected_instruction_files` means edits to
  `SOUL.md`/tools prompt you for approval before applying.
- **Loop guardrails:** `tool_loop_guardrails` hard-stop an unattended loop that
  misbehaves.

## File map
- `jarvis/SOUL.md` — agent identity/operating rules.
- `jarvis/jarvis.config.yaml` — full Hermes config (model, WhatsApp, cron, guardrails).
- `jarvis/deploy.sh` — one-command bootstrap (`--voice`, `--phone` options).
- `jarvis/cron-jobs.sh` — registers the autonomous jobs (now covers Gmail+Calendar+Drive).
- `jarvis/setup_google.sh` — one command to wire Gmail/Calendar/Drive OAuth on the VPS.
- `jarvis/tools/` — `gmail.py`, `gcal.py`, `gdrive.sh`, `phone_control.py` (with `--confirm`/`approve`/`deny`), `self_improve.py`.
- `jarvis/voice/` — `voice_gateway.py`, `www/index.html`, `start_voice.sh`, `android_tasker.md`.
- `jarvis/phone/` — `termux_phone_listener.py` (persists pending approvals), `run_phone.sh`, `android_phone.md`.
- `jarvis/dashboard/` — `app.py` + `index.html`: status + approve/deny pending on-phone commands.

## Config validation
`hermes doctor` against `jarvis.config.yaml` passes schema validation (config
version up to date, no deprecated keys, custom local endpoint configured). The
Gmail / Google Calendar / Drive data path was **verified live** against the real
account via the Arena connectors (read recent mail + a Drive PDF end-to-end), so
the deployed `gmail.py` / `gcal.py` / `gdrive.sh` tools operate on the same data.
Live autonomous runs require your VPS + Ollama + WhatsApp pairing (not possible
inside this sandbox, which has no egress/model weights), but everything is
pre-built to run with the single `deploy.sh` above.
