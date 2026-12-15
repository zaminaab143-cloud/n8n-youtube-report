#!/usr/bin/env bash
# JARVIS Google Drive tool — wraps rclone (headless, OAuth-once).
# Remote name used everywhere: jarvis-gdrive
set -euo pipefail
REMOTE="jarvis-gdrive"

case "${1:-help}" in
  setup)
    echo "This opens an interactive rclone OAuth flow (one time)."
    echo "Choose 'Google Drive' -> 'n' (no service account) -> 'y' (authenticate)."
    echo "Name the remote exactly: $REMOTE"
    rclone config
    echo "Done. Test with: bash gdrive.sh ls"
    ;;
  ls)   rclone lsf "$REMOTE:" 2>/dev/null | head -50 || rclone ls "$REMOTE:" | head -50 ;;
  tree) rclone tree "$REMOTE:" | head -60 ;;
  pull) # bash gdrive.sh pull <remote-path> <local-dir>
    rclone copy "$REMOTE:${2:-}" "${3:-./drive_pull}" --progress ;;
  push) # bash gdrive.sh push <local-path> <remote-path>
    rclone copy "${2:-.}" "$REMOTE:${3:-}" --progress ;;
  recent) rclone lsl "$REMOTE:" --max-age 7d 2>/dev/null | head -30 ;;
  *)
    echo "Usage: bash gdrive.sh {setup|ls|tree|pull|push|recent}"
    echo "Remote: $REMOTE  (configure once with: bash gdrive.sh setup)"
    ;;
esac
