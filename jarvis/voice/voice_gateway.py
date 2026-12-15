#!/usr/bin/env python3
"""
JARVIS voice gateway — runs on the VPS (no microphone there).

Flow:  phone captures speech -> uploads audio -> this service:
        1. Whisper transcribes audio -> text
        2. text -> `hermes chat --oneshot` (JARVIS + SOUL.md + tools)
        3. returns {transcript, reply} as JSON
       phone speaks `reply` via its native TTS (SpeechSynthesis) -> Siri-like.

Optional server-side TTS: set JARVIS_TTS=1 and install `piper`; then
GET/POST ?audio=1 returns WAV instead of JSON.

Endpoints:
  GET  /health        -> {"ok": true}
  POST /voice         -> multipart "audio" (webm/wav/ogg/mp3) -> JSON
  POST /voice?audio=1-> same, but returns WAV of the spoken reply

Run:  uvicorn voice_gateway:app --host 0.0.0.0 --port 8000
"""
import os, io, json, tempfile, subprocess, shlex
from fastapi import FastAPI, UploadFile, Form
from fastapi.responses import JSONResponse, Response

app = FastAPI()
HERMES = os.environ.get("HERMES_BIN", "hermes")
WHISPER_MODEL = os.environ.get("WHISPER_MODEL", "base")
_use_tts = os.environ.get("JARVIS_TTS", "0") == "1"

# Lazily import whisper (heavy) only when first needed.
_whisper = None


def transcribe(audio_bytes: bytes, ctype: str) -> str:
    global _whisper
    if _whisper is None:
        import whisper
        _whisper = whisper.load_model(WHISPER_MODEL)
    suffix = ".webm"
    if "wav" in ctype:
        suffix = ".wav"
    elif "ogg" in ctype or "opus" in ctype:
        suffix = ".ogg"
    elif "mp3" in ctype:
        suffix = ".mp3"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as f:
        f.write(audio_bytes)
        path = f.name
    try:
        res = _whisper.transcribe(path, language="en")
        return (res.get("text") or "").strip()
    finally:
        os.unlink(path)


def ask_jarvis(text: str) -> str:
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as q:
        q.write(text)
        qpath = q.name
    try:
        out = subprocess.run(
            [HERMES, "chat", "--query-file", qpath, "--oneshot",
             "--format", "text"],
            capture_output=True, text=True, timeout=240,
            env={**os.environ, "WHATSAPP_ENABLED": "true"},
        )
        return (out.stdout or out.stderr or "").strip()
    finally:
        os.unlink(qpath)


def tts_wav(text: str) -> bytes:
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as w:
        wpath = w.name
    try:
        subprocess.run(["piper", "--model", "en_US-lessac-medium",
                        "--output_file", wpath],
                       input=text.encode(), capture_output=True, timeout=120)
        with open(wpath, "rb") as f:
            return f.read()
    finally:
        os.unlink(wpath)


@app.get("/health")
def health():
    return {"ok": True}


@app.post("/voice")
async def voice(audio: UploadFile, audio_mode: bool = Form(False)):
    data = await audio.read()
    ctype = audio.content_type or "audio/webm"
    try:
        transcript = transcribe(data, ctype)
    except Exception as e:  # noqa
        return JSONResponse({"error": f"transcribe failed: {e}"}, status_code=500)
    if not transcript:
        return JSONResponse({"transcript": "", "reply": "(no speech detected)"})
    reply = ask_jarvis(transcript)
    if audio_mode or _use_tts:
        try:
            return Response(tts_wav(reply), media_type="audio/wav")
        except Exception:  # noqa
            pass
    return JSONResponse({"transcript": transcript, "reply": reply})
