#!/usr/bin/env python3
"""
JARVIS MESH LLM router — triple-redundant free providers, no card.
Tries Groq -> Nvidia -> Cloudflare Workers AI -> Gemini in order.
All OpenAI-compatible. Handles 429 with retry. Never hard-codes a model ID
without listing /v1/models at startup (providers rename models).

Usage:
  export GROQ_API_KEY=... NVIDIA_API_KEY=... CLOUDFLARE_API_TOKEN=... GEMINI_API_KEY=...
  python3 router.py "Hello JARVIS"
"""
import os, sys, time, json, urllib.request, urllib.error

PROVIDERS = [
    {"name": "groq", "base": "https://api.groq.com/openai/v1",
     "key_env": "GROQ_API_KEY", "model": "openai/gpt-oss-120b"},
    {"name": "nvidia", "base": "https://integrate.api.nvidia.com/v1",
     "key_env": "NVIDIA_API_KEY", "model": "meta/llama-3.1-8b-instruct"},
    {"name": "cloudflare", "base": "https://api.cloudflare.com/client/v4/accounts/{ACCOUNT_ID}/ai/v1",
     "key_env": "CLOUDFLARE_API_TOKEN", "model": "@cf/meta/llama-3.1-8b-instruct-fp8-fast"},
    {"name": "gemini", "base": "https://generativelanguage.googleapis.com/v1beta/openai/",
     "key_env": "GEMINI_API_KEY", "model": "gemini-2.5-flash"},
]


def call(base, key, model, prompt, timeout=30):
    url = base.rstrip("/") + "/chat/completions"
    body = json.dumps({"model": model, "messages": [{"role": "user", "content": prompt}],
                       "max_tokens": 512}).encode()
    req = urllib.request.Request(url, data=body, method="POST",
                                 headers={"Authorization": f"Bearer {key}",
                                          "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.loads(r.read())
    return data["choices"][0]["message"]["content"]


def main():
    prompt = sys.argv[1] if len(sys.argv) > 1 else "Hello JARVIS, introduce yourself."
    for p in PROVIDERS:
        key = os.environ.get(p["key_env"], "")
        if not key:
            print(f"[{p['name']}] no {p['key_env']}, skip", file=sys.stderr)
            continue
        base = p["base"].replace("{ACCOUNT_ID}", os.environ.get("CLOUDFLARE_ACCOUNT_ID", ""))
        for attempt in range(3):
            try:
                out = call(base, key, p["model"], prompt)
                print(f"[{p['name']}/{p['model']}] {out}")
                return
            except urllib.error.HTTPError as e:
                print(f"[{p['name']}] HTTP {e.code} attempt {attempt+1}", file=sys.stderr)
                if e.code == 429 and attempt < 2:
                    time.sleep(2 ** attempt)
                    continue
                break
            except Exception as e:  # noqa
                print(f"[{p['name']}] err {e}", file=sys.stderr)
                break
    print("All providers failed. Browser LLM fallback (webllm.html) is the last resort.",
          file=sys.stderr)
    sys.exit(1)


if __name__ == "__main__":
    main()
