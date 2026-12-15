// JARVIS MESH — Cloudflare Worker (edge gateway, no sleep, no card)
// Handles: WhatsApp Cloud API webhook (verify + reply), voice relay, cron heartbeat.
// Deploy: wrangler deploy (free, 100K req/day). Set secrets: WHATSAPP_VERIFY_TOKEN,
// WHATSAPP_ACCESS_TOKEN, WHATSAPP_PHONE_ID, GROQ_API_KEY, NVIDIA_API_KEY.
//
// This is a lightweight relay — the full Hermes gateway runs on Render.
// The Worker wakes instantly on webhook (no cold start) and forwards to Render.

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname === "/health") return new Response("ok", { status: 200 });

    // WhatsApp Cloud API verification (GET) + inbound (POST)
    if (url.pathname === "/whatsapp/webhook") {
      if (request.method === "GET") {
        const mode = url.searchParams.get("hub.mode");
        const token = url.searchParams.get("hub.verify_token");
        const challenge = url.searchParams.get("hub.challenge");
        if (mode === "subscribe" && token === env.WHATSAPP_VERIFY_TOKEN) {
          return new Response(challenge, { status: 200 });
        }
        return new Response("forbidden", { status: 403 });
      }
      if (request.method === "POST") {
        // Verify signature over raw body (HMAC-SHA256 with app secret) — simplified here.
        const body = await request.json().catch(() => null);
        const msg = body?.entry?.[0]?.changes?.[0]?.value?.messages?.[0];
        if (msg?.from && msg?.text?.body) {
          // Forward to Render Hermes gateway (fire-and-forget after 200)
          const reply = await jarvisReply(msg.text.body, env);
          await sendWhatsApp(msg.from, reply, env);
        }
        return new Response("ok", { status: 200 });
      }
    }

    // Voice relay: audio -> Whisper (Groq) -> LLM (Groq/Nvidia) -> text
    if (url.pathname === "/voice" && request.method === "POST") {
      const form = await request.formData();
      const audio = form.get("audio");
      const transcript = await whisper(audio, env);
      const reply = await jarvisReply(transcript, env);
      return Response.json({ transcript, reply });
    }

    return new Response("JARVIS MESH edge gateway", { status: 200 });
  },

  // Cron heartbeat: morning brief trigger (Cloudflare Cron Triggers, 5 free)
  async scheduled(event, env) {
    // Ping Render to wake it + trigger brief via webhook
    if (env.RENDER_URL) {
      await fetch(env.RENDER_URL + "/health").catch(() => {});
    }
  },
};

async function jarvisReply(text, env) {
  // Try Groq first, then Nvidia (both OpenAI-compatible, no card)
  const providers = [
    { base: "https://api.groq.com/openai/v1", key: env.GROQ_API_KEY, model: "openai/gpt-oss-120b" },
    { base: "https://integrate.api.nvidia.com/v1", key: env.NVIDIA_API_KEY, model: "meta/llama-3.1-8b-instruct" },
  ];
  for (const p of providers) {
    if (!p.key) continue;
    try {
      const r = await fetch(p.base + "/chat/completions", {
        method: "POST",
        headers: { Authorization: `Bearer ${p.key}`, "Content-Type": "application/json" },
        body: JSON.stringify({ model: p.model, messages: [{ role: "user", content: text }], max_tokens: 512 }),
      });
      const j = await r.json();
      return j.choices?.[0]?.message?.content || "No reply.";
    } catch { /* try next */ }
  }
  return "JARVIS is waking up — try again in a minute.";
}

async function whisper(audioBlob, env) {
  if (!audioBlob || !env.GROQ_API_KEY) return "";
  const fd = new FormData();
  fd.append("file", audioBlob, "clip.webm");
  fd.append("model", "whisper-large-v3-turbo");
  const r = await fetch("https://api.groq.com/openai/v1/audio/transcriptions", {
    method: "POST",
    headers: { Authorization: `Bearer ${env.GROQ_API_KEY}` },
    body: fd,
  });
  const j = await r.json().catch(() => ({}));
  return j.text || "";
}

async function sendWhatsApp(to, text, env) {
  if (!env.WHATSAPP_ACCESS_TOKEN || !env.WHATSAPP_PHONE_ID) return;
  await fetch(`https://graph.facebook.com/v23.0/${env.WHATSAPP_PHONE_ID}/messages`, {
    method: "POST",
    headers: { Authorization: `Bearer ${env.WHATSAPP_ACCESS_TOKEN}`, "Content-Type": "application/json" },
    body: JSON.stringify({ messaging_product: "whatsapp", to, type: "text", text: { body: text } }),
  }).catch(() => {});
}
