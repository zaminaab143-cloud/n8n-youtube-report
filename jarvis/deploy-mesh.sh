#!/usr/bin/env bash
# JARVIS MESH deploy — Render/Termux lightweight gateway, LLM on Groq/Nvidia (no card).
# Prereq: GROQ_API_KEY (free at https://console.groq.com/) and/or NVIDIA_API_KEY.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PATH="$HOME/hermes-agent/.venv/bin:$HOME/.local/bin:$PATH"

if [[ "${1:-}" == "--build-only" ]]; then
  echo "Build step: installing Hermes (no model download — LLM is cloud)."
  curl -LsSf https://astral.sh/uv/install.sh | sh
  git clone https://github.com/NousResearch/hermes-agent.git "$HOME/hermes-agent" 2>/dev/null || true
  ( cd "$HOME/hermes-agent" && uv venv --python 3.11 .venv 2>/dev/null || true; uv pip install -e ".[messaging]" )
  exit 0
fi

if [[ -z "${GROQ_API_KEY:-}" && -z "${NVIDIA_API_KEY:-}" ]]; then
  echo "ERROR: set GROQ_API_KEY (free at https://console.groq.com/) or NVIDIA_API_KEY."
  exit 1
fi

echo "== Writing mesh config =="
mkdir -p ~/.hermes
cp "$SCRIPT_DIR/jarvis.mesh.config.yaml" ~/.hermes/config.yaml
cp "$SCRIPT_DIR/SOUL.md" ~/.hermes/SOUL.md
{
  echo "GROQ_API_KEY=${GROQ_API_KEY:-}"
  echo "NVIDIA_API_KEY=${NVIDIA_API_KEY:-}"
  echo "WHATSAPP_ENABLED=true"
} > ~/.hermes/.env
chmod 600 ~/.hermes/.env

echo "== Starting gateway (WhatsApp Cloud API webhook on :8090) =="
hermes gateway run
