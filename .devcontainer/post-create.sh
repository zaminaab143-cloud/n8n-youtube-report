#!/usr/bin/env bash
set -euo pipefail
sudo apt-get update
sudo apt-get install -y --no-install-recommends ffmpeg libgl1 libglib2.0-0
python -m pip install --upgrade pip
python -m pip install -e '.[dev,youtube,whisper,media,voice]'
python -m pip install --upgrade yt-dlp auto-editor
npm install --global n8n@latest
