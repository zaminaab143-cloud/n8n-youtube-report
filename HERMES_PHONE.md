# Hermes Agent — on your PHONE via WHATSAPP (open-source local LLM, zero phone load)

Your phone runs **only the WhatsApp app**. The agent and the open-weight model
run on a machine/VPS you control. Hermes pairs your personal WhatsApp with a
**one-time QR scan** (no API key, no business account) and answers you inside
WhatsApp.

```
   your phone (WhatsApp app, no compute)
        │  message
        ▼
   WhatsApp  ──►  Hermes gateway (Baileys bridge, on your machine)
                        │
                        ▼
              local open-weight model (Ollama :11434)
```
The phone does **no** model inference, no hosting, no port-forwarding.

---

## One-command setup (laptop / VPS → WhatsApp)
```bash
chmod +x phone-hermes.sh
./phone-hermes.sh --model llama3.2
```
`phone-hermes.sh` will, on your machine:
1. Install `uv`, clone Hermes, create a venv, install the `messaging` extra.
2. Install **Node 18+** (the WhatsApp bridge is a Node app) and `npm install`
   the bridge deps.
3. Install **Ollama**, pull the model, start it.
4. Write `~/.hermes/config.yaml` (local provider + `platforms.whatsapp`) and
   set `WHATSAPP_ENABLED=true`.
5. Print a **QR code** — scan it with WhatsApp (Linked devices → Link a device)
   to pair your account.
6. Launch the gateway.

Then just message the agent from WhatsApp on your phone. Other models:
`--model qwen2.5`, `mistral`, `llama3.1:8b`, etc.

> Single-user safety: after pairing, add your number to `platforms.whatsapp`
> in `~/.hermes/config.yaml` as `allowed_users: ["12025550123"]` (digits only,
> with country code) so only you can drive the agent.

---

## Alternative channels (same machine-side setup)
- **Telegram** — swap the WhatsApp step for `hermes telegram` (token from
  @BotFather). Native app, also zero phone load.
- **WhatsApp Business Cloud API** — `hermes whatsapp-cloud` (needs a Meta
  Business account + a public webhook URL). Use this only if you already run a
  business number; the QR path above is simpler for personal use.

---

## Files in this repo
- `hermes-agent/` — Hermes Agent source + installed `.venv` (WhatsApp bridge deps installed).
- `~/.hermes/config.yaml` — local open-source provider + `platforms.whatsapp`.
- `~/.hermes/.env` — `WHATSAPP_ENABLED=true`.
- `phone-hermes.sh` — the one-command WhatsApp bootstrap (recommended).
- `termux-hermes.sh` — *optional* fully-on-device Android path (loads the phone;
  NOT needed for the zero-load WhatsApp setup above).
- `run-hermes.sh`, `HERMES_OPEN_SOURCE_SETUP.md` — local CLI usage.

## Why it can't fully run *inside the build sandbox*
This sandbox has no egress to LLM providers or WhatsApp's servers, no model
weights, and no GPU. So live chat must run on your own hardware (which has
internet + a model). Everything here is pre-built and configured so a single
command on your machine brings Hermes to your phone via WhatsApp — with the
phone doing none of the work.
