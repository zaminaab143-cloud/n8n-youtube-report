#!/usr/bin/env bash
# JARVIS deploy with Nvidia free API backend — NO card, NO local model.
# Phone/Render runs lightweight gateway only; LLM on Nvidia cloud.
# Prereq: NVIDIA_API_KEY env set (free from https://build.nvidia.com/)
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OWNER="919469900145"

if [[ -z "${NVIDIA_API_KEY:-}" ]]; then
  echo "ERROR: set NVIDIA_API_KEY first (free at https://build.nvidia.com/)"
  exit 1
fi

echo "== Installing uv + Hermes =="
curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/hermes-agent/.venv/bin:$HOME/.local/bin:$PATH"
git clone https://github.com/NousResearch/hermes-agent.git "$HOME/hermes-agent" 2>/dev/null || true
cd "$HOME/hermes-agent"
uv venv --python 3.11 .venv 2>/dev/null || true
uv pip install -e ".[messaging]"

echo "== Installing WhatsApp bridge =="
if ! command -v node >/dev/null 2>&1 || [ "$(node -v | tr -d v | cut -d. -f1)" -lt 18 ]; then
  echo "Node 18+ required. Install from https://nodejs.org/ then re-run."
  exit 1
fi
( cd scripts/whatsapp-bridge && npm install --no-audit --no-fund )

echo "== Writing Nvidia config =="
mkdir -p ~/.hermes
cp "$SCRIPT_DIR/jarvis.nvidia.config.yaml" ~/.hermes/config.yaml
cp "$SCRIPT_DIR/SOUL.md" ~/.hermes/SOUL.md
printf 'NVIDIA_API_KEY=%s\nWHATSAPP_ENABLED=true\n' "$NVIDIA_API_KEY" > ~/.hermes/.env
chmod 600 ~/.hermes/.env

echo "== Pair WhatsApp (scan QR) =="
export PATH="$HOME/hermes-agent/.venv/bin:$HOME/.local/bin:$PATH"
hermes whatsapp
echo "== Starting gateway =="
hermes gateway run
