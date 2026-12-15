#!/usr/bin/env bash
# One-command on-phone launcher for the JARVIS listener (run in Termux).
# First time: set your secret ntfy topic (same string the VPS uses).
#   export JARVIS_PHONE_TOPIC="https://ntfy.sh/j4rV1s-9k2mZq-3xP"
# Then:  bash run_phone.sh
set -e
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [[ -z "${JARVIS_PHONE_TOPIC:-}" ]]; then
  echo "Set JARVIS_PHONE_TOPIC first, e.g.:"
  echo "  export JARVIS_PHONE_TOPIC=\"https://ntfy.sh/<your-secret-topic>\""
  exit 1
fi
cd "$HERE"
exec python3 termux_phone_listener.py
