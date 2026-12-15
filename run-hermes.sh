#!/usr/bin/env bash
# Convenience launcher for the open-source Hermes Agent (local/open-source LLM).
# Requires a local OpenAI-compatible server (Ollama/LM Studio/vLLM) on
# localhost:11434 — see HERMES_OPEN_SOURCE_SETUP.md.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV="$REPO_ROOT/hermes-agent/.venv"

if [[ ! -x "$VENV/bin/hermes" ]]; then
  echo "Hermes venv not found at $VENV" >&2
  echo "Re-create it with:  uv venv --python 3.11 \"$VENV\" && uv pip install -e \"$REPO_ROOT/hermes-agent\"" >&2
  exit 1
fi

# shellcheck disable=SC1091
source "$VENV/bin/activate"
exec hermes "$@"
