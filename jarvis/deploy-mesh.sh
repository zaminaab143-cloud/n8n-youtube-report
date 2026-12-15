#!/usr/bin/env bash
# JARVIS MESH deploy — Render gateway (free, no card, 750h/mo).
# Everything installs INSIDE the repo dir so Render's build upload carries it
# to the runtime container (installs outside the project dir are lost).
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
VENV="$REPO_DIR/.hermes-venv"
SRC="$REPO_DIR/.hermes-src"

# PATH order: project venv first, then Render's managed Python env, then user bins.
export PATH="$VENV/bin:$HOME/.local/bin:$PATH"
for d in /opt/render/project/python/*/bin; do
  if [ -d "$d" ]; then export PATH="$d:$PATH"; fi
done

if [[ "${1:-}" == "--build-only" ]]; then
  echo "== Build: installing Hermes (no model download — LLM is cloud) =="
  if [[ ! -d "$SRC/.git" ]]; then
    git clone --depth 1 https://github.com/NousResearch/hermes-agent.git "$SRC"
  fi
  if ! command -v uv >/dev/null 2>&1; then
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.local/bin:$PATH"
  fi
  if python3 -m venv "$VENV" && ( cd "$SRC" && uv pip install --python "$VENV/bin/python" -e ".[messaging]" ); then
    echo "-- hermes installed into project venv: $VENV"
  else
    echo "-- venv path failed; falling back to Render managed env"
    ( cd "$SRC" && uv pip install -e ".[messaging]" )
  fi
  echo "== Build done =="
  exit 0
fi

if [[ -z "${GROQ_API_KEY:-}" && -z "${NVIDIA_API_KEY:-}" ]]; then
  echo "ERROR: set GROQ_API_KEY (free at https://console.groq.com/) or NVIDIA_API_KEY."
  exit 1
fi

if ! command -v hermes >/dev/null 2>&1; then
  echo "ERROR: hermes not found (looked in $VENV and managed env). Did --build-only run?"
  exit 1
fi
echo "== hermes: $(command -v hermes) =="

echo "== Writing mesh config =="
mkdir -p "$HOME/.hermes"
cp "$SCRIPT_DIR/jarvis.mesh.config.yaml" "$HOME/.hermes/config.yaml"
cp "$SCRIPT_DIR/SOUL.md" "$HOME/.hermes/SOUL.md"
{
  echo "GROQ_API_KEY=${GROQ_API_KEY:-}"
  echo "NVIDIA_API_KEY=${NVIDIA_API_KEY:-}"
} > "$HOME/.hermes/.env"
chmod 600 "$HOME/.hermes/.env"
set -a
# shellcheck disable=SC1090
source "$HOME/.hermes/.env"
set +a

PORT="${PORT:-10000}"
echo "== Starting gateway on 0.0.0.0:$PORT =="
exec hermes gateway run --listen "0.0.0.0:$PORT"
