#!/usr/bin/env bash
# Install + run the JARVIS voice gateway on the VPS.
# Exposes POST /voice (audio in -> transcript -> JARVIS -> spoken reply out).
# The phone reaches it via the web client in www/ (or Tasker on Android).
set -euo pipefail
export PATH="$HOME/hermes-agent/.venv/bin:$HOME/.local/bin:$PATH"
PORT="${JARVIS_VOICE_PORT:-8000}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

prompt() { printf '\n\033[1;36m== %s ==\033[0m\n' "$1"; }

prompt "Installing voice deps (ffmpeg + python packages)"
sudo apt-get update -y && sudo apt-get install -y ffmpeg portaudio19-dev
pip install -r "$HERE/requirements.txt"

# Optional: server-side TTS (off by default; the phone speaks the reply itself).
if [[ "${1:-}" == "--with-tts" ]]; then
  prompt "Installing Piper TTS (server-side speech)"
  pip install piper-tts
  # download a medium English voice if missing
  mkdir -p ~/.local/share/piper
  if [[ ! -f ~/.local/share/piper/en_US-lessac-medium.onnx ]]; then
    curl -L -o ~/.local/share/piper/en_US-lessac-medium.onnx \
      https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/medium/en_US-lessac-medium.onnx
  fi
  export JARVIS_TTS=1
fi

prompt "Starting voice gateway on 0.0.0.0:$PORT"
cd "$HERE"
nohup uvicorn voice_gateway:app --host 0.0.0.0 --port "$PORT" \
  > /tmp/jarvis_voice.log 2>&1 &
echo "Voice gateway PID $! — log: /tmp/jarvis_voice.log"
echo "Health: curl http://localhost:$PORT/health"
echo "Open the phone web client: www/index.html (point it at http://<VPS_IP>:$PORT/voice)"
echo "If on Oracle, open port $PORT in the VCN security list (ingress 0.0.0.0/0)."
