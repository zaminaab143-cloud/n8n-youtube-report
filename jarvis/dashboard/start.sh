#!/usr/bin/env bash
# Start the JARVIS web dashboard. Requires JARVIS_PHONE_TOPIC to be set
# (source ~/jarvis/phone_env.sh first if you used --phone).
set -e
export PATH="$HOME/hermes-agent/.venv/bin:$HOME/.local/bin:$PATH"
cd "$(dirname "${BASH_SOURCE[0]}")"
PORT="${JARVIS_DASHBOARD_PORT:-7000}"
nohup python3 app.py > /tmp/jarvis_dash.log 2>&1 &
echo "Dashboard on http://localhost:$PORT (open the port in your firewall if remote)."
echo "Log: /tmp/jarvis_dash.log"
