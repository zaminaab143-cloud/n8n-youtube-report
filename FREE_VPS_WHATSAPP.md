# Hermes Agent on a FREE cloud server, accessed from WhatsApp

You said you have **no machine** — so we host Hermes on a free always-on cloud
server (you picked the free-tier route). Your phone only runs WhatsApp; the
server does all the compute, 24/7, at $0/month.

```
   your phone: WhatsApp app            (no compute, just chat)
        │
        ▼  (WhatsApp servers relay the message)
   FREE cloud VPS  ── Hermes gateway + Baileys bridge + Ollama model
   (Oracle Always-Free, or Fly.io / Render free)
```

---

## 1) Get a free server (needs a credit/debit card for identity check — not charged)

**Best choice: Oracle Cloud "Always Free" (Ampere ARM, 4 OCPU + 24 GB RAM, forever free).**
That RAM is enough to run a real model like `llama3.1:8b`.

1. Sign up at https://www.oracle.com/cloud/free/ (card required for verification).
2. Menu → **Compute → Instances → Create instance**.
   - Image: **Ubuntu 22.04**.
   - Shape: **Ampere A1** → 4 OCPU, **24 GB memory** (all within Always Free).
   - Add your **SSH public key** (or let it generate one and download the private key).
   - Network: keep the default VCN. After creation, open the VCN's **Security List**
     and add an **ingress rule**: Source `0.0.0.0/0`, Protocol `TCP`, Destination Port `22` (SSH).
     (The WhatsApp bridge connects *out* to WhatsApp, so you need NO other open port.)
3. Note the **public IP**. SSH in:
   ```bash
   ssh ubuntu@<PUBLIC_IP>
   ```

> Can't get Oracle ARM in your region? Fallbacks (smaller, but free):
> - **Fly.io** free tier (256 MB RAM) — run a tiny model (`llama3.2:1b`). See §5.
> - **Render** free web service (sleeps after 15 min — bad for always-on WhatsApp; avoid).
> - No card at all? Ask a friend for a spare machine, or use the **Termux on-phone**
>   path (`termux-hermes.sh`) — that puts the load on your phone instead.

---

## 2) Run the one-command setup ON the server

From your SSH session on the VPS:
```bash
git clone https://github.com/NousResearch/hermes-agent.git
cd hermes-agent
# reuse the same bootstrap we built for the laptop:
curl -O https://raw.githubusercontent.com/<your-fork>/n8n-youtube-report/main/phone-hermes.sh
chmod +x phone-hermes.sh
./phone-hermes.sh --model llama3.1:8b     # or llama3.2 for less RAM
```
This installs `uv` + Hermes, **Node 18+** + the WhatsApp bridge, **Ollama** + the
model, writes `~/.hermes/config.yaml` (local provider + `platforms.whatsapp`,
`allowed_users: ["919469900145"]`) and `~/.hermes/.env` (`WHATSAPP_ENABLED=true`).

---

## 3) Pair WhatsApp (one-time QR) — the only "screen" step

The QR must be **visible on a screen other than your phone** (you scan it with
your phone's camera, like linking any "Linked device"). Pick one:

- **Easiest:** SSH into the VPS from a laptop/PC (library, work, friend's), run
  `hermes whatsapp`, and scan the QR shown in that terminal with your phone
  (WhatsApp → Linked devices → Link a device).
- **Phone-only:** SSH from Termux on your phone to start pairing, then open the
  QR on a *second* device (a friend's phone, a tablet, a shop PC) by pointing
  its browser at `http://<PUBLIC_IP>:8000/` after running `./serve-qr.sh` (see §4).

After the scan, the bridge saves credentials on the server and **stays paired**
across reboots — you never repeat this.

---

## 4) Optional: view the QR from any browser (`serve-qr.sh`)

If you can't show the terminal on another screen, this serves the QR as a web
page. On the VPS:
```bash
cat > serve-qr.sh <<'EOF'
#!/usr/bin/env bash
# Run the pair step; capture the QR the bridge prints, then serve it.
( hermes whatsapp > /tmp/hermes_wa_qr.txt 2>&1 & )
sleep 8
python3 - <<'PY'
import re,subprocess,os
txt=open('/tmp/hermes_wa_qr.txt',encoding='utf-8',errors='replace').read()
# qrcode-terminal outputs an ASCII block; serve raw text via a tiny page.
html=f"<pre style='font-size:6px;line-height:6px'>{txt}</pre>"
open('/tmp/qr.html','w').write(html)
PY
cd /tmp && python3 -m http.server 8000 --bind 0.0.0.0
EOF
chmod +x serve-qr.sh
# Remember to allow port 8000 in the Oracle security list, then:
./serve-qr.sh
```
Open `http://<PUBLIC_IP>:8000/qr.html` on the second device and scan.

> The ASCII QR is large; a phone camera usually reads it fine from a tablet/laptop
> screen. If it struggles, use the plain `hermes whatsapp` terminal method instead.

---

## 5) Keep it alive (and Fly.io variant)

- **Oracle:** the script installs Hermes as a systemd service
  (`hermes gateway install` + `hermes gateway start`), so it auto-restarts on reboot.
  The always-free instance never sleeps — WhatsApp stays reachable 24/7.
- **Fly.io** (if Oracle isn't available): `fly launch` with a `Dockerfile` that
  runs Ollama + Hermes, `fly deploy`, then `fly ssh console` → `hermes whatsapp`.
  Free tier = 256 MB RAM → use `llama3.2:1b` only; apps scale to zero when idle,
  so the bridge may need a wake on first message.

---

## 6) Use it

Message the agent from WhatsApp on your phone. The model runs on the free
server; your phone does nothing but chat. Only your number
(`919469900145`) is allowed.

## Cost & limits
- **$0/month** on Oracle Always Free (ARM). 
- Free tiers may throttle or reclaim if unused for a long time — log in monthly.
- No egress restrictions on a real VPS (unlike the build sandbox), so live chat,
  model download, and WhatsApp pairing all work there.
