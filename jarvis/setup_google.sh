#!/usr/bin/env bash
# One command to wire Gmail + Google Calendar + Google Drive OAuth on the VPS.
# Gmail and Calendar share one OAuth client; Drive uses rclone's own flow.
set -euo pipefail
export PATH="$HOME/hermes-agent/.venv/bin:$HOME/.local/bin:$PATH"
mkdir -p ~/jarvis/tools

echo ">> Installing Google API client libraries"
pip install google-api-python-client google-auth-oauthlib

echo
echo "==================================================================="
echo " 1) Create ONE Google Cloud OAuth 'Desktop' client."
echo "    Download its JSON and save it as: ~/jarvis/tools/credentials.json"
echo "    (Enable the Gmail API and Google Calendar API in the same project.)"
echo "==================================================================="
read -r -p "Press Enter once credentials.json is in place (or Ctrl-C to stop) " _

echo ">> Gmail OAuth"
python3 ~/jarvis/tools/gmail.py setup
echo ">> Google Calendar OAuth"
python3 ~/jarvis/tools/gcal.py setup

echo ">> Google Drive (rclone) — interactive"
bash ~/jarvis/tools/gdrive.sh setup

echo
echo "DONE. Gmail / Calendar / Drive are wired. The morning-brief cron job and"
echo "JARVIS can now read your email, calendar, and files."
