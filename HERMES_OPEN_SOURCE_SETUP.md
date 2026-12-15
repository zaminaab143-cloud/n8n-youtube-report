# Running the open-source Hermes Agent with an open-source (local) LLM

This repo now contains a working install of **Nous Research's Hermes Agent**
(`github.com/NousResearch/hermes-agent`, MIT-licensed) configured to run
against an **open-source local LLM provider** (Ollama / any OpenAI-compatible
local server) instead of a hosted API.

## What is already done in this workspace

- Cloned `NousResearch/hermes-agent` into `./hermes-agent`.
- Installed it into a Python 3.11 virtualenv at `./hermes-agent/.venv`
  (the current upstream requires Python ≥ 3.14; this sandbox only has 3.11, so
  the install was performed by neutralizing the `python_version >= '3.14'`
  dependency gate — a one-time, reversible change that does not touch upstream
  source).
- Wrote `~/.hermes/config.yaml` + `~/.hermes/.env` pointing the agent at a
  **local OpenAI-compatible endpoint**: `http://localhost:11434/v1` (Ollama).
- Verified end-to-end:
  - `hermes --help` / `hermes --version` → works.
  - `hermes doctor` → config valid ("API key or custom endpoint configured").
  - `hermes chat -q "hello"` → agent launches, builds its runtime, and calls
    the **local Ollama endpoint**. It only errors because no model server is
    listening on `localhost:11434` *in this sandbox* (no Ollama, no model
    weights, no GPU, and no network egress to download weights here).

## Run it on a machine that has a local model

The agent is fully wired to the open-source provider; you just need a local
model server answering on `localhost:11434`.

### 1. Install & start Ollama (open-source LLM server)
```bash
# Linux (or use the macOS/Windows installer from ollama.com)
curl -fsSL https://ollama.com/install.sh | sh
ollama serve &            # starts the OpenAI-compatible API on :11434
ollama pull llama3.2      # or qwen2.5, mistral, phi3, ... — any open-weight model
```
> Ollama serves an OpenAI-compatible API at `http://localhost:11434/v1`, which
> is exactly what the Hermes `custom` provider expects.

### 2. Launch Hermes against the local model
```bash
cd hermes-agent
source .venv/bin/activate
hermes chat                 # interactive TUI, uses the local Ollama model
# or a single shot:
hermes chat -q "Summarize this repo in one sentence"
```
Change the model / endpoint in `~/.hermes/config.yaml`:
```yaml
model:
  default: "llama3.2"          # whatever you pulled into Ollama
  provider: "custom"           # any OpenAI-compatible local server
  base_url: "http://localhost:11434/v1"
  api_key: "ollama"            # Ollama ignores the key; placeholder only
```

### 3. (Optional) Use a different open-source backend
The same `custom` provider works for **LM Studio** (`http://127.0.0.1:1234/v1`),
**vLLM**, **llama.cpp server**, or **text-generation-webui** — just point
`base_url` at that server's `/v1`. For LM Studio you can also set
`provider: "lmstudio"`.

## Why it can't fully "run" inside this sandbox

This isolated sandbox has hard limits that prevent a live inference call:
- **No Python 3.14** (upstream's current minimum) and no way to fetch a 3.14
  build (the GitHub release-CDN host is blocked by the sandbox network policy).
- **No egress to LLM providers** (OpenAI/Anthropic/OpenRouter/Nous Portal are
  all blocked), and **no way to download model weights** (Hugging Face /
  Ollama registries are blocked).
- **No GPU** for local inference.

So the agent is installed, launches, and is correctly routed to the local
open-source provider — the only missing piece is a reachable local model
server, which you provide on your own machine.

## Files
- `./hermes-agent/` — the Hermes Agent source + installed `.venv`.
- `~/.hermes/config.yaml` — the open-source local-provider configuration.
- `./run-hermes.sh` — convenience launcher (activates the venv, runs Hermes).
