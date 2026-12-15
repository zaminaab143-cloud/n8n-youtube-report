#!/usr/bin/env bash
# ============================================================================
# phone-hermes.sh  —  Run the open-source Hermes Agent with a LOCAL open-weight
# model, and talk to it from your PHONE via WHATSAPP.
#
#   * The agent + model run on YOUR machine/VPS  ->  ZERO load on your phone.
#   * Your phone only runs the WhatsApp app (which you already have).
#   * No API key, no business account: Hermes pairs your personal WhatsApp via
#     a one-time QR scan (Baileys bridge that runs on this machine).
#
# Usage:
#   ./phone-hermes.sh [--model llama3.2]
#
# After install it will print a QR code — scan it with WhatsApp on your phone
# (Linked devices -> Link a device). Then message the agent from WhatsApp.
# ============================================================================
set -euo pipefail

MODEL="llama3.2"
HERMES_DIR="${HERMES_DIR:-$HOME/hermes-agent}"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --model) MODEL="$2"; shift 2;;
    --dir)   HERMES_DIR="$2"; shift 2;;
    -h|--help) sed -n '2,18p' "$0"; exit 0;;
    *) echo "Unknown arg: $1" >&2; exit 1;;
  esac
done

# 1) uv (fast Python package manager)
if ! command -v uv >/dev/null 2>&1; then
  curl -LsSf https://astral.sh/uv/install.sh | sh
fi
export PATH="$HOME/.local/bin:$PATH"

# 2) Node + npm (the WhatsApp bridge is a Node app; needs Node 18+)
if ! command -v node >/dev/null 2>&1 || [[ "$(node -v | tr -d v | cut -d. -f1)" -lt 18 ]]; then
  echo ">> installing Node 20 (LTS) ..."
  if command -v brew >/dev/null 2>&1; then
    brew install node@20
  elif command -v apt-get >/dev/null 2>&1; then
    curl -fsSL https://deb.nodesource.com/setup_20.x | bash - && apt-get install -y nodejs
  else
    echo "Please install Node.js 18+ manually, then re-run." >&2; exit 1
  fi
fi

# 3) Hermes source
if [[ ! -d "$HERMES_DIR/.git" ]]; then
  echo ">> cloning hermes-agent ..."
  git clone https://github.com/NousResearch/hermes-agent.git "$HERMES_DIR"
fi
cd "$HERMES_DIR"

# 4) Python venv (prefer 3.14, fall back to 3.11/3.12/3.13)
PY="$(command -v python3.14 || command -v python3.13 || command -v python3.12 || command -v python3.11 || command -v python3)"
echo ">> using python: $PY ($($PY -V 2>&1))"
uv venv --python "$PY" .venv
# shellcheck disable=SC1091
source .venv/bin/activate

# 5) Install Hermes + the Telegram/Discord/Slack/WhatsApp messaging extra.
#    Current main gates deps on python>=3.14; strip that gate on older interpreters.
PYVER="$($PY -c 'import sys;print("%d.%d"%sys.version_info[:2])')"
if [[ "$(printf '3.14\n%s\n' "$PYVER" | sort -V | head -1)" != "3.14" ]]; then
  echo ">> python < 3.14: neutralizing the python_version>=3.14 dependency gate"
  cp pyproject.toml /tmp/hermes-pyproject.toml.bak
  sed -i "s/ and python_version >= '3.14'//g; s/; python_version >= '3.14'//g" pyproject.toml
  sed -i 's/"ruamel.yaml.clib==0.2.15 and platform_python/"ruamel.yaml.clib==0.2.15; platform_python/' pyproject.toml
fi
uv pip install --python .venv -e ".[messaging]"

# 6) Pre-install the WhatsApp bridge's npm deps (Node 18+ required; no engines gate)
echo ">> installing WhatsApp bridge (npm) ..."
( cd scripts/whatsapp-bridge && npm install --no-audit --no-fund )

# 7) Ollama — the open-source local LLM server (OpenAI-compatible API on :11434)
if ! command -v ollama >/dev/null 2>&1; then
  echo ">> installing Ollama ..."
  curl -fsSL https://ollama.com/install.sh | sh
fi
echo ">> starting Ollama and pulling model '$MODEL' ..."
ollama serve >/tmp/ollama.log 2>&1 &
sleep 4
ollama pull "$MODEL"

# 8) Hermes config — local open-source provider + WhatsApp gateway
mkdir -p ~/.hermes
cat > ~/.hermes/config.yaml <<YAML
_config_version: 59
model:
  default: "$MODEL"
  provider: "custom"
  base_url: "http://localhost:11434/v1"
  api_key: "ollama"
terminal:
  backend: "local"
  cwd: "."
gateway:
  api_port: 0
platforms:
  whatsapp:
    # Lock the agent to your number (Indian 9469900145 -> +91 -> "919469900145").
    allowed_users: ["919469900145"]
YAML
printf 'OPENAI_API_KEY=ollama\nWHATSAPP_ENABLED=true\n' > ~/.hermes/.env

# 9) Pair WhatsApp (one-time QR scan) then launch the gateway
echo
echo "==================================================================="
echo " Next: pair your WhatsApp by scanning a QR code."
echo " On your phone: WhatsApp -> Linked devices -> Link a device."
echo "==================================================================="
hermes whatsapp

echo ">> starting Hermes gateway (WhatsApp) ..."
if command -v systemctl >/dev/null 2>&1 && [[ -d /run/systemd/system ]]; then
  hermes gateway install >/dev/null 2>&1 && hermes gateway start || hermes gateway run
else
  hermes gateway run
fi

echo
echo "DONE. Message the agent from WhatsApp on your phone. The model runs on this"
echo "machine; your phone does no compute — it just uses the WhatsApp app."
