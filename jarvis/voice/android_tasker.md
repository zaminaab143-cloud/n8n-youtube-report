# Android "Hey JARVIS" — hands-free voice (phone only captures mic)

The VPS has no microphone, so the wake-word + recording happen on your phone.
The heavy work (Whisper, the LLM, tools) still runs on the server — the phone
just records a short clip and plays the reply. Two options:

## Option A — easiest (no Tasker): the web client
The `www/index.html` client already listens for “Hey JARVIS” via the browser’s
Web Speech API and records on wake. Just:
1. Open `http://<VPS_IP>:8000/` (or wherever you host `www/`) in Chrome on your
   phone, tap the mic once to grant permission, then just say “Hey JARVIS”.
2. For true hands-free, add the page to your Home screen (Add to Home screen) and
   keep it open. Chrome keeps the mic listener alive while the tab is foreground.

## Option B — always-listening (Tasker + AutoVoice)
1. Install **Tasker** + **AutoVoice** (or use Tasker’s built-in “Get Voice”).
2. **Profile:** Event → Plugin → AutoVoice Recognized → filter `jarvis` (contains).
3. **Task:** 
   - `Browse URL` → `http://<VPS_IP>:8000/` (opens the web client, which records).
   - OR directly POST a recorded clip to the gateway:
     - Use **Record Audio** (Tasker) to capture 6s to `/sdcard/jarvis.webm`.
     - **HTTP Request** POST to `http://<VPS_IP>:8000/voice` with
       File field `audio` = `/sdcard/jarvis.webm`.
     - **Say** / **Notification** the returned `reply` (or just open the web
       client and let it speak).
4. Keep Tasker running in the background (disable battery optimization).

> iOS: Safari supports the web client’s mic button + speaking. A native
> always-listening “Hey JARVIS” isn’t possible with a self-hosted agent on iOS,
> so use the web client (Option A) or a Shortcut that opens it.

## Why this stays “no load on phone”
- Wake-word + mic: tiny, native, on-phone.
- Transcription (Whisper), the LLM, Gmail/Calendar/Drive, and TTS (phone native)
  run on the server (or use the server’s Piper TTS). The phone never runs the model.
