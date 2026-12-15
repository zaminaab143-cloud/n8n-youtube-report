#!/usr/bin/env bash
# Register JARVIS's autonomous cron jobs. Run on the server after deploy.sh.
# These make the agent act on its own schedule and push to your WhatsApp.
set -euo pipefail
OWNER="919469900145"   # your WhatsApp number, digits only (config must match)

if ! command -v hermes >/dev/null 2>&1; then
  echo "hermes not found on PATH. Run deploy.sh first."; exit 1
fi

echo ">> registering morning brief (daily 08:00) ..."
hermes cron create "0 8 * * *" \
  --name morning-brief \
  --continuity \
  --deliver "platform:$OWNER" \
  "Run your morning brief and push it to the owner on WhatsApp:
  1) 'python3 ~/jarvis/tools/gmail.py summary 8' and 'python3 ~/jarvis/tools/gmail.py unread'
  2) 'python3 ~/jarvis/tools/gcal.py today' and 'python3 ~/jarvis/tools/gcal.py upcoming 5'
  3) 'bash ~/jarvis/tools/gdrive.sh recent'
  Summarize what truly matters in <=8 bullets: deadlines, money, action-needed,
  security alerts, anything time-sensitive. If something needs a reply or an action,
  draft it but do NOT send/act without the owner's approval (use phone_control.py
  --confirm for on-phone steps). Stay silent if nothing matters."

echo ">> registering watchdog (every 30 min) ..."
hermes cron create "*/30 * * * *" \
  --name watchdog \
  --deliver "platform:$OWNER" \
  "Health check: confirm cron is alive. If any job failed or a service is down, \
alert the owner on WhatsApp with what broke and the fix. Otherwise do nothing."

echo ">> registering self-review (every 6h) ..."
hermes cron create "0 */6 * * *" \
  --name self-review \
  --deliver "platform:$OWNER" \
  "Run 'python3 ~/jarvis/tools/self_improve.py', then propose ONE improvement to \
your tools or SOUL.md. Do NOT apply it; message the owner the proposal for approval."

echo ">> done. List with: hermes cron list"
