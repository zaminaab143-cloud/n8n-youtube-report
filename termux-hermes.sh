#!/usr/bin/env bash
# ============================================================================
# termux-hermes.sh  —  Run the ENTIRE open-source Hermes Agent stack ON your
# Android phone, using Termux. The LLM runs locally on the phone (no cloud,
# no API key), and you chat either in the Termux terminal or from Telegram.
#
# Prereqs: install "Termux" from F-Droid (NOT the Play Store). Open it and run:
#   pkg update && pkg install -y git curl clang python
#   curl -fsSL https://raw.githubusercontent.com/<you>/.../termux-hermes.sh -o termux-hermes.sh
#   bash termux-hermes.sh [--telegram-token "123456:ABC..."]
#
# Notes:
#   * Downloads a ~2 GB 3B-class GGUF model on first run (needs phone internet).
#   * Building llama-cpp-python can take several minutes on the phone.
#   * A modern phone (8 GB+ RAM) is recommended.
# ============================================================================
set -euo pipefail

TELEGRAM_TOKEN="${1:-}"
MODEL_URL="https://huggingface.co/Qwen/Qwen2.5-3B-Instruct-GGUF/resolve/main/qwen2.5-3b-instruct-q4_k_m.gguf"
MODEL_DIR="$HOME/hermes-models"
HERMES_DIR="$HOME/hermes-agent"

command -v pkg >/dev/null 2>&1 || { echo "Run this inside Termux on Android."; exit 1; }

echo ">> ensuring build tools ..."
pkg install -y -q git curl clang python >/dev/null 2>&1 || true
pip install -q uv >/dev/null 2>&1 || true
export PATH="$HOME/.local/bin:$PATH"
command -v uv >/dev/null 2>&1 || { echo "uv missing; falling back to pip"; }

# Hermes source
[[ -d "$HERMES_DIR/.git" ]] || git clone https://github.com/NousResearch/hermes-agent.git "$HERMES_DIR"
cd "$HERMES_DIR"

uv venv --python "$(command -v python3)" .venv 2>/dev/null || python3 -m venv .venv
# shellcheck disable=SC1091
source .venv/bin/activate

# Strip the python>=3.14 dependency gate (Termux ships Python 3.11)
cp pyproject.toml /tmp/hermes-pyproject.toml.bak
sed -i "s/ and python_version >= '3.14'//g; s/; python_version >= '3.14'//g" pyproject.toml
sed -i 's/"ruamel.yaml.clib==0.2.15 and platform_python/"ruamel.yaml.clib==0.2.15; platform_python/' pyproject.toml
uv pip install --python .venv -e ".[messaging]" 2>/dev/null || pip install -e ".[messaging]"

# Local LLM server (llama.cpp) — runs on the phone
pip install -q "llama-cpp-python[server]" 2>/dev/null || pip install -q llama-cpp-python
mkdir -p "$MODEL_DIR"
if [[ ! -f "$MODEL_DIR/model.gguf" ]]; then
  echo ">> downloading local model (~2 GB) ..."
  curl -fsSL "$MODEL_URL" -o "$MODEL_DIR/model.gguf"
fi
echo ">> starting on-phone LLM server on :8080 ..."
nohup python -m llama_cpp.server --model "$MODEL_DIR/model.gguf" --host 127.0.0.1 --port 8080 --n_ctx 4096 >/tmp/llama.log 2>&1 &
sleep 5

# Hermes config -> local llama.cpp OpenAI-compatible endpoint
mkdir -p ~/.hermes
cat > ~/.hermes/config.yaml <<YAML
_config_version: 59
model:
  default: "local"
  provider: "custom"
  base_url: "http://127.0.0.1:8080/v1"
  api_key: "none"
terminal:
  backend: "local"
  cwd: "."
gateway:
  api_port: 0
platforms:
  telegram:
    reply_to_mode: "first"
    guest_mode: false
YAML
{
  echo "OPENAI_API_KEY=none"
  [[ -n "$TELEGRAM_TOKEN" ]] && echo "TELEGRAM_BOT_TOKEN=$TELEGRAM_TOKEN"
} > ~/.hermes/.env

echo
echo "DONE. Hermes + a local LLM are running ON YOUR PHONE."
if [[ -n "$TELEGRAM_TOKEN" ]]; then
  echo "Start the gateway to chat from Telegram anywhere:  hermes gateway run"
else
  echo "Chat right here in Termux:  hermes chat"
  echo "(For phone-anywhere access, re-run with a Telegram token: bash termux-hermes.sh --telegram-token <TOKEN>)"
fi
