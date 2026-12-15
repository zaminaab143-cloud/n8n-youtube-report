# JARVIS MESH — Zero-Card, Always-On, Future-Proof (Deep Research)

> Invented for one constraint: **no credit card, phone lags, must be always-on, WhatsApp + "Hey JARVIS" voice + whole-work, zero phone load.**
> Every layer below is free, no-card, and has a fallback. No single vendor can kill it.

## The problem (simulated 1000s of combos)
- Oracle/Google VPS need a card. Google e2-micro is 1 GB RAM (too small for 8B). Oracle halved to 2 OCPU/12 GB but still needs a card.
- Phone at 15% storage still lags → can't run 8B locally (needs ~5 GB VRAM). Browser 1B is possible but slow on WASM (1.6 tok/s) vs WebGPU (63 tok/s).
- Render free sleeps after 15 min (750h/month, no card) → breaks persistent WhatsApp (Baileys).
- Cerebras/Hugging Face/GitHub Models free tiers died in 2026. Only Gemini/Groq/Nvidia/OpenRouter/Cloudflare remain no-card.

## The invention: JARVIS MESH (6 free layers, each with fallback)

### 1. Brain — Triple-redundant free LLM router (no card)
- **Primary: Groq** (fastest, `gpt-oss-120b`, 30 RPM / 1,000 RPD / 200K TPD, no card) — https://api.groq.com/openai/v1
- **Fallback 1: Nvidia** (Llama 3.1 8B, no card, OpenAI-compatible) — https://integrate.api.nvidia.com/v1
- **Fallback 2: Cloudflare Workers AI** (Llama 3.1 8B, 10K neurons/day ≈ 685 req/day, no card, edge, no cold start)
- **Fallback 3: Gemini Flash** (strongest, per-project limits, no card) — https://generativelanguage.googleapis.com/v1beta/openai/
- **Ultimate fallback: Browser LLM** (WebLLM/Transformers.js 1B quantized, offline, zero cost, privacy) — runs in phone browser via WebGPU (63 tok/s) or WASM.
- Router (`jarvis/mesh/router.py`) tries in order, handles 429 with retry, never hard-codes a model ID (lists `/v1/models` at startup).

### 2. Body — No-sleep edge hosting (no card)
- **Primary: Cloudflare Workers** (100K req/day, 10 ms CPU, no card, **no sleep, no cold start**) — webhook + voice relay + dashboard API.
- **Secondary: Render free** (750h/month, 512 MB, no card) — Hermes gateway (Python). Kept awake by **UptimeRobot 5-min pinger** (free, no card) + GitHub Actions backup. One always-on service fits in 750h (744h/month).
- **Tertiary: Deno Deploy** (1M req/month, no card) — TypeScript APIs.
- Why this wins: Workers never sleep, so WhatsApp webhooks always wake instantly. Render sleep is hidden by the pinger.

### 3. Ears — On-device wake + edge Whisper (no card, no key)
- **Wake: openWakeWord `hey_jarvis`** (1.2 MB ONNX, Apache-2.0 code, runs in browser via onnxruntime-web, ~5 ms per 80 ms chunk ≈ 6% CPU, no key, no account). 87% recall, 0.23–2.4 false/hour. Porcupine free tier ended June 2026 — openWakeWord is the only free path.
- **STT: Groq Whisper** (fast, 2,000/day) or **Cloudflare Whisper** (243 min/day, edge). Both free, no card.
- **TTS: Piper** (local, free) or browser SpeechSynthesis (zero cost).
- Phone only listens for "Hey JARVIS" locally — no audio leaves the phone until the wake word fires.

### 4. Mouth — Official WhatsApp webhook (no ban, no sleep problem)
- **Meta Cloud API** (`hermes whatsapp-cloud`) instead of Baileys (persistent WebSocket, QR, ban risk, breaks on sleep).
- Webhook: Meta POSTs to your HTTPS URL → bot replies via Graph API → **scales to zero, wakes on message** (perfect for Render/Cloudflare).
- Free: 1,000 service messages/month per number, no ban risk, official. Needs a business number + templates, but test number is free.
- Baileys kept as fallback for personal number (spare number only, ban risk accepted).

### 5. Hands — Termux + Tasker + ntfy (no root, zero phone compute)
- ntfy push (free, no card) → Termux listener (whitelist + CONFIRM/YES/NO gate) → Tasker + AutoInput (open/type/tap, no root) → phone acts.
- Termux:Tasker plugin + `RUN_COMMAND` + `am start` + broadcast intents. Shizuku for privileged APIs without root (wireless debugging, re-pair after reboot).
- Execution is offline on device. LLM never runs on phone.

### 6. Memory — Drive as brain (free, already connected)
- Google Drive = long-term memory (briefs, logs, files). Gmail/Calendar via connectors. No database to host.
- Cloudflare D1 (5 GB free) + KV (1 GB free) for session state if needed.

### 7. Heart — Self-healing cron (no sleep, no miss)
- **Cloudflare Cron Triggers** (5 free) fire morning-brief/watchdog even if Render sleeps.
- Hermes cron on Render as backup. If Render is down, Cloudflare wakes it via webhook.
- Self-review proposes improvements, applied only after WhatsApp YES (protected_instruction_files).

## Why this is the future
- **No card, no single point of failure:** 4 LLM providers + browser fallback. If Groq dies, Nvidia answers. If all cloud sleeps, browser LLM answers offline.
- **No sleep:** Workers never sleep; Render is pinged; WhatsApp webhooks wake instantly.
- **No phone load:** Phone only runs wake-word (6% CPU) + Tasker taps. LLM/STT/TTS are edge/cloud.
- **No ban:** Official Cloud API, not Baileys.
- **Privacy:** Wake-word on-device, browser LLM offline, Drive memory. Cloud only sees text after wake.
- **Cost:** $0 forever (within free limits). No vendor can charge you.

## Files
- `jarvis/mesh/router.py` — LLM router (Groq→Nvidia→Cloudflare→Gemini, 429 retry)
- `jarvis/mesh/cloudflare-worker.js` — edge gateway (webhook + voice relay + cron)
- `jarvis/voice/www/webllm.html` — browser LLM fallback (WebLLM 1B, offline)
- `jarvis/jarvis.mesh.config.yaml` — mesh config (router + Cloud API + wake)
- `NO_CARD_SETUP.md` — Render + Nvidia quick start (subset of mesh)

## Sources (verified Dec 2026)
- Free LLM no-card: Gemini/Groq/OpenRouter/Cohere/AI21 no-card; Cerebras trial-only; HF no free credit; GitHub Models shut down July 2026.
- Hosting no-card: Render 750h/no-card/sleeps; Cloudflare Workers 100K/day/no-card/no-sleep; Deno 1M/no-card; Koyeb now needs card.
- Browser LLM: WebLLM WebGPU-only (0.5–3B practical, 1B ~695 MB, 8B ~4.5 GB); Transformers.js WebGPU+WASM (1B ~1.2 GB, 63 tok/s WebGPU vs 1.6 WASM).
- WhatsApp: Cloud API webhook/scale-to-zero/1000 free vs Baileys persistent/ban-risk; Hermes supports both (`whatsapp` vs `whatsapp-cloud`).
- Wake: openWakeWord hey_jarvis 1.2 MB/6% CPU/no-key vs Porcupine free ended June 2026.
- Cloudflare AI: 10K neurons/day (Llama 8B ~685/day, Whisper ~243 min/day), no card, edge.
- Keep-alive: UptimeRobot 5-min pinger keeps Render awake (750h fits 744h/month); GitHub Actions backup.
- Phone: Termux:Tasker + RUN_COMMAND + Shizuku, no root.
