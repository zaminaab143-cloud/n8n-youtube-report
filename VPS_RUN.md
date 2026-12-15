# JARVIS — Best VPS + Run (copy-paste)

## Chosen: Oracle Cloud Always-Free (Ampere ARM)
- **4 OCPU + 24 GB RAM, forever free, always-on** — runs `llama3.1:8b` comfortably.
- Fly.io free (256 MB) is too small for 8B; Render sleeps (bad for WhatsApp). Oracle is the only correct free choice.

> I cannot create the Oracle account from this sandbox (needs your card for identity check, not charged). You do step 1 once; steps 2–4 are copy-paste.

## Step 1 — Create the free server (5 min, once)
1. https://www.oracle.com/cloud/free/ → sign up (card required for verification).
2. Compute → Instances → Create: Ubuntu 22.04, Ampere A1, 4 OCPU / 24 GB, add SSH key.
3. VCN Security List → Ingress: `0.0.0.0/0` TCP ports `22`, `7000` (dashboard), `8000` (voice).
4. `ssh ubuntu@<PUBLIC_IP>`

## Step 2 — Run JARVIS (one command)
```bash
git clone https://github.com/zaminaab143-cloud/n8n-youtube-report.git
cd n8n-youtube-report/jarvis
bash deploy.sh --model llama3.1:8b --voice --phone --dashboard
```

## Step 3 — Wire Google (one command)
```bash
bash ~/jarvis/setup_google.sh
```
(Create one Google Cloud OAuth Desktop client → save as `~/jarvis/tools/credentials.json` when prompted.)

## Step 4 — Pair WhatsApp (one-time QR)
`deploy.sh` ends with `hermes whatsapp` → scan QR with WhatsApp (Linked devices) on `919469900145`. Stays paired after reboot.

## Use
- **WhatsApp:** text JARVIS anytime; morning brief auto-pushes daily 08:00.
- **Voice (no WhatsApp):** open `http://<PUBLIC_IP>:8000/` (or `jarvis/voice/www/index.html`), tap 🎙 or say **"Hey JARVIS"**.
- **Dashboard:** `http://<PUBLIC_IP>:7000` — approve/deny on-phone actions.
- **Phone actions:** on phone run `bash ~/jarvis/phone/run_phone.sh` with the same ntfy topic (see `jarvis/phone/android_phone.md`).

Phone does zero compute; all model/tools run on the VPS.
