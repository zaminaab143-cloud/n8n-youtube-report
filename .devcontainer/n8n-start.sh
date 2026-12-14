#!/usr/bin/env bash
# Optional Codespaces n8n service. Configure n8n OAuth credentials separately.
set -euo pipefail
if [[ -z "${N8N_ENCRYPTION_KEY:-}" ]]; then
  echo "Set N8N_ENCRYPTION_KEY as a Codespaces secret before starting n8n." >&2
  exit 2
fi
exec n8n start
