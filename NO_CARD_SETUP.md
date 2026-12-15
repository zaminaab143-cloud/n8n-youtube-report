# JARVIS with NO credit card (Nvidia free API + Render free / Termux)

> Oracle/Google need a card. This setup needs **NO card at all**.
> - **LLM:** Nvidia free open-weight API (no card) — https://build.nvidia.com/
> - **Hosting:** Render free (no card) OR your phone Termux (lightweight gateway only, no local model)

## Why this works (invented hybrid)
Your phone lagged because it ran the 8B model locally. Here the phone/Render only runs the **lightweight gateway** (Python + WhatsApp bridge). The heavy LLM runs on **Nvidia's free cloud** (open-weight models like Llama 3.1 8B). Phone load = near zero.

## Option A — Render free (best: zero phone load, no card)
1. Sign up at https://render.com/ (no card for free tier — 750 free hours/month).
2. **New → Web Service → Build from GitHub** → pick this repo (`n8n-youtube-report`).
3. Settings:
   - **Start command:** `bash jarvis/deploy-nvidia.sh`
   - **Env vars:** `NVIDIA_API_KEY` = your key from build.nvidia.com
4. Deploy → open logs → run `hermes whatsapp` once to scan QR (or use the QR web page).
5. Keep awake: sign up at https://uptimerobot.com/ (free, no card) → ping your Render URL every 5 min so it doesn't sleep.

## Option B — Phone Termux (no cloud account at all)
1. Get free Nvidia key: https://build.nvidia.com/ → sign up (no card) → **Generate API key** (starts `nvapi-`).
2. In Termux:
   ```bash
   curl -O https://raw.githubusercontent.com/zaminaab143-cloud/n8n-youtube-report/main/jarvis/deploy-nvidia.sh
   bash deploy-nvidia.sh
   ```
   (Installs Hermes + bridge, uses `jarvis.nvidia.config.yaml`, no Ollama model download.)
3. Scan WhatsApp QR once. JARVIS replies via Nvidia cloud — phone stays light.

## Notes
- Nvidia free endpoints are OpenAI-compatible at `https://integrate.api.nvidia.com/v1` (no per-token billing, rate-limited but fine for chat).
- Models are open-weight (Llama, Qwen, DeepSeek) — same class as local Ollama, just hosted.
- If you later get a card, switch back to Oracle + local Ollama (`deploy.sh`) for full privacy/offline.
