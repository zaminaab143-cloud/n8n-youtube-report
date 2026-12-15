#!/usr/bin/env bash
# JARVIS / "Ultron-lite" one-command deploy — runs on your FREE cloud VPS.
# Prereq: a fresh Ubuntu/Debian server with SSH access (e.g. Oracle Always-Free ARM).
# After this, the agent runs 24/7 and you command it from WhatsApp.
#
#   git clone <your-repo> n8n-youtube-report && cd n8n-youtube-report/jarvis
#   chmod +x deploy.sh && ./deploy.sh --model llama3.1:8b
#   ./deploy.sh --model llama3.1:8b --voice      # also install the voice gateway
#   ./deploy.sh --model llama3.1:8b --voice --phone   # + on-phone control topic
#   ./deploy.sh --model llama3.1:8b --voice --phone --dashboard  # + web dashboard
#
# Interactive steps you must do yourself (cannot be automated):
#   - Google OAuth for Gmail/Drive/Calendar (one-time browser flow)
#   - Scan the WhatsApp QR with your phone
#   - (--phone) provide the secret ntfy topic shared with your phone listener
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MODEL="llama3.1:8b"; VOICE=0; PHONE=0; DASHBOARD=0
for a in "$@"; do
  case "$a" in
    --model=*) MODEL="${a#--model=}" ;;
    --model)   : ;;            # next arg handled below if needed
    --voice)   VOICE=1 ;;
    --phone)   PHONE=1 ;;
    --dashboard) DASHBOARD=1 ;;
  esac
done
OWNER="919469900145"

prompt() { printf '\n\033[1;36m== %s ==\033[0m\n' "$1"; }
run() { echo "+ $*"; "$@"; }

# 1) System deps
prompt "1/8 Installing system packages"
run sudo apt-get update -y
run sudo apt-get install -y git curl python3 python3-venv python3-pip ca-certificates

# 2) uv + Hermes
prompt "2/8 Installing uv and Hermes Agent"
run curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/hermes-agent/.venv/bin:$HOME/.local/bin:$PATH"
run git clone https://github.com/NousResearch/hermes-agent.git "$HOME/hermes-agent"
cd "$HOME/hermes-agent"
run uv venv --python 3.11 .venv
run uv pip install -e ".[messaging]"

# 3) WhatsApp bridge (Node app)
prompt "3/8 Installing WhatsApp (Baileys) bridge"
if ! command -v node >/dev/null 2>&1 || [ "$(node -v | tr -d v | cut -d. -f1)" -lt 18 ]; then
  run curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash -
  run sudo apt-get install -y nodejs
fi
( cd scripts/whatsapp-bridge && npm install --no-audit --no-fund )

# 4) Config + SOUL + env
prompt "4/8 Writing config (local model + WhatsApp, locked to $OWNER)"
mkdir -p ~/.hermes
sed "s/\"llama3.1:8b\"/\"$MODEL\"/" "$SCRIPT_DIR/jarvis.config.yaml" > ~/.hermes/config.yaml
cp "$SCRIPT_DIR/SOUL.md" ~/.hermes/SOUL.md
printf 'OPENAI_API_KEY=ollama\nWHATSAPP_ENABLED=true\n' > ~/.hermes/.env

# 5) Ollama + model
prompt "5/8 Installing Ollama and pulling $MODEL"
if ! command -v ollama >/dev/null 2>&1; then
  run curl -fsSL https://ollama.com/install.sh | sh
fi
run ollama serve >/tmp/ollama.log 2>&1 &
sleep 3
run ollama pull "$MODEL"

# 6) Gmail + Drive + Calendar tools (optional, interactive OAuth)
prompt "6/8 Optional: Gmail + Google Drive + Calendar"
read -r -p "Set up Gmail/Drive/Calendar now? [y/N] " G
if [[ "$G" == "y" || "$G" == "Y" ]]; then
  mkdir -p ~/jarvis/tools && cp "$SCRIPT_DIR"/tools/* ~/jarvis/tools/
  cp "$SCRIPT_DIR"/setup_google.sh ~/jarvis/ 2>/dev/null
  cp -r "$SCRIPT_DIR"/dashboard ~/jarvis/ 2>/dev/null
  pip install google-api-python-client google-auth-oauthlib
  echo "-> Create a Google Cloud OAuth 'Desktop' client, save as ~/jarvis/tools/credentials.json"
  echo "-> Then run (one command wires all three):"
  echo "     bash ~/jarvis/setup_google.sh"
  read -r -p "Press Enter once credentials.json is in place (or Ctrl-C to skip) " _
fi

# 7) Cron jobs (the autonomous loop)
prompt "7/8 Registering autonomous cron jobs"
# reuse the repo's cron-jobs.sh if present, else inline
if [[ -f "$SCRIPT_DIR/cron-jobs.sh" ]]; then
  bash "$SCRIPT_DIR/cron-jobs.sh"
else
  hermes cron create "0 8 * * *" --name morning-brief --continuity \
    --deliver "platform:$OWNER" "Run your morning brief from Gmail + Drive; summarize what matters on WhatsApp."
  hermes cron create "*/30 * * * *" --name watchdog --deliver "platform:$OWNER" \
    "Health check; alert owner if anything failed."
fi

# 8) Voice gateway (optional)
if [[ "$VOICE" == "1" ]]; then
  prompt "8/9 Installing voice gateway (Whisper + FastAPI)"
  ( cd "$SCRIPT_DIR/voice" && bash start_voice.sh )
  echo "-> Host www/ somewhere reachable by your phone (or open the file directly)."
  echo "-> Point it at http://<VPS_IP>:8000/voice and tap the mic / say 'Hey JARVIS'."
fi

# 8.5) On-phone control topic (optional)
if [[ "$PHONE" == "1" ]]; then
  prompt "Installing on-phone control topic"
  read -r -p "Paste the secret ntfy topic (same one your phone listener uses): " PT
  mkdir -p ~/jarvis
  printf 'export JARVIS_PHONE_TOPIC="%s"\n' "$PT" > ~/jarvis/phone_env.sh
  echo "Saved to ~/jarvis/phone_env.sh — source it before sending phone commands:"
  echo "  source ~/jarvis/phone_env.sh && python3 ~/jarvis/tools/phone_control.py send 'open:com.spotify.music'"
  echo "On the phone, run:  bash ~/jarvis/phone/run_phone.sh   (after setting the same topic)"
fi

# 8.6) Web dashboard (optional)
if [[ "$DASHBOARD" == "1" ]]; then
  prompt "Installing web dashboard (approvals + status)"
  cp -r "$SCRIPT_DIR/dashboard" ~/jarvis/ 2>/dev/null
  ( cd ~/jarvis/dashboard && bash start.sh )
  echo "-> Open http://<VPS_IP>:7000 — approve/deny pending on-phone commands from here."
fi

# 9) Pair WhatsApp + start gateway
prompt "$([ "$VOICE" == 1 ] && echo 9/9 || echo 8/8) Pair WhatsApp (scan the QR with your phone) then start the gateway"
export PATH="$HOME/hermes-agent/.venv/bin:$HOME/.local/bin:$PATH"
run hermes whatsapp
if command -v systemctl >/dev/null 2>&1 && [[ -d /run/systemd/system ]]; then
  hermes gateway install >/dev/null 2>&1 && hermes gateway start || hermes gateway run
else
  hermes gateway run
fi

prompt "DONE. Message JARVIS from WhatsApp (+91 9469900145). It runs on this server; your phone does no compute."
