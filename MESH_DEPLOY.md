# JARVIS MESH — Deploy (no card, 15 min)

## Keys to get (all free, no card)
1. **Groq:** https://console.groq.com/ → sign up → API Keys → create key (`gsk_...`)
2. **Nvidia (backup):** https://build.nvidia.com/ → sign up → generate key (`nvapi-...`)
3. **Cloudflare (edge):** https://dash.cloudflare.com/ → sign up (no card) → Workers & Pages
4. **Render (gateway):** https://render.com/ → sign up (no card for free tier)
5. **UptimeRobot (keep-alive):** https://uptimerobot.com/ → sign up (no card)
6. **Meta (WhatsApp Cloud API):** https://developers.facebook.com/ → create app → WhatsApp product → test number (free)

## Deploy (copy-paste)
### A) Cloudflare Worker (edge, no sleep)
```bash
cd jarvis/mesh
npx wrangler login
npx wrangler secret put GROQ_API_KEY      # paste gsk_... when prompted
npx wrangler secret put NVIDIA_API_KEY   # paste nvapi-... (optional backup)
npx wrangler secret put WHATSAPP_VERIFY_TOKEN  # any random string, e.g. openssl rand -hex 16
npx wrangler secret put WHATSAPP_ACCESS_TOKEN  # from Meta API Setup (temp token ok for test)
npx wrangler secret put WHATSAPP_PHONE_ID      # from Meta API Setup
npx wrangler deploy
# Note the URL: https://jarvis-mesh.<subdomain>.workers.dev
```

### B) Render gateway (Hermes, pinged)
1. Render → New → Web Service → Build from GitHub → this repo.
2. Start command: `bash jarvis/deploy-mesh.sh`
3. Env vars: `GROQ_API_KEY`, `NVIDIA_API_KEY` (paste keys).
4. Create Web Service → wait for deploy → note URL `https://jarvis-mesh.onrender.com`.
5. Set `RENDER_URL` in `wrangler.toml` → `npx wrangler deploy` again.

### C) WhatsApp Cloud API webhook
1. Meta App Dashboard → WhatsApp → Configuration → Edit Webhook.
2. Callback URL: `https://jarvis-mesh.<subdomain>.workers.dev/whatsapp/webhook`
3. Verify token: same as `WHATSAPP_VERIFY_TOKEN` above → Verify and save.
4. Subscribe to `messages` field.
5. Add your number `919469900145` as recipient (test mode) → message it → JARVIS replies.

### D) Keep Render awake (free)
1. UptimeRobot → Add New Monitor → HTTP(s) → URL `https://jarvis-mesh.onrender.com/health` → interval 5 min → Create.
2. (Backup) GitHub → Settings → Secrets → Actions → add `RENDER_URL` → keepalive workflow pings every 5 min.

### E) Voice + Browser fallback
- Voice page: `jarvis/voice/www/index.html` → point at `https://jarvis-mesh.<subdomain>.workers.dev/voice` → say "Hey JARVIS".
- Browser brain (offline): open `jarvis/voice/www/webllm.html` on phone (HTTPS) → 1B model downloads once → works even if cloud sleeps.

## Verify
- `curl https://jarvis-mesh.<subdomain>.workers.dev/health` → `ok`
- Message WhatsApp test number → reply in seconds.
- Say "Hey JARVIS" on voice page → transcript + spoken reply.

Phone does zero compute. All LLM/Whisper on Groq/Nvidia/Cloudflare edge. $0 forever.
