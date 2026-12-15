#!/usr/bin/env python3
"""
JARVIS on-phone listener (runs in Termux on the Android phone).

Long-polls an ntfy topic for JARVIS commands and executes them LOCALLY on the
phone — opening apps, typing, tapping, playing media — using Android's `am` /
`input` and Termux tools. The LLM stays on the VPS; this script only performs
the action. No command leaves the phone except the action itself.

Requires (in Termux): pkg install termux-api  (for termux-volume / termux-tts-speak)
And: `input` / `am` need the Termux app granted "input simulation" via
`adb shell appops set com.termux RUN_COMMANDS` and `settings` on some ROMs.

Run:  python3 termux_phone_listener.py
Env:  JARVIS_PHONE_TOPIC  (same secret URL the VPS uses)
      JARVIS_POLL_SECONDS  (optional, default 55)

Only whitelisted command prefixes are executed — anything else is ignored, so a
leaked topic can't run arbitrary shell.
"""
import os, sys, json, time, shlex, subprocess, urllib.request, urllib.error

TOPIC = os.environ.get("JARVIS_PHONE_TOPIC", "")
POLL = int(os.environ.get("JARVIS_POLL_SECONDS", "55"))
ALLOWED = {"open", "type", "tap", "swipe", "play", "pause", "next",
           "prev", "volume", "say", "home", "back", "bright"}
PENDING = None  # holds a command awaiting owner approval
PENDING_FILE = os.path.expanduser("~/jarvis_phone_pending.json")


def load_pending():
    global PENDING
    if os.path.exists(PENDING_FILE):
        try:
            PENDING = open(PENDING_FILE).read().strip()
        except Exception:
            PENDING = None


def save_pending():
    if PENDING:
        open(PENDING_FILE, "w").write(PENDING)
    elif os.path.exists(PENDING_FILE):
        os.remove(PENDING_FILE)


def shell(cmd: str):
    try:
        subprocess.run(["sh", "-c", cmd], timeout=30,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception as e:  # noqa
        print("exec err:", e)


def safe_text(t: str) -> str:
    # single-quote safe for sh -c
    return "'" + t.replace("'", "'\\''")[:300] + "'"


def route(body: str):
    """Top-level dispatcher: approval gate + whitelist execution."""
    b = body.strip()
    if b.upper() in ("YES", "APPROVE", "Y"):
        global PENDING
        if PENDING:
            print("owner approved ->", PENDING); execute(PENDING); PENDING = None
            save_pending()
        else:
            print("YES with nothing pending")
        return
    if b.upper() in ("NO", "DENY", "N"):
        PENDING = None; save_pending(); print("pending command cancelled"); return
    if b.startswith("CONFIRM:"):
        global PENDING
        PENDING = b[8:].strip()
        save_pending()
        print("pending (awaiting YES):", PENDING); return
    execute(b)


def execute(body: str):
    if ":" in body:
        verb, arg = body.split(":", 1)
    else:
        verb, arg = body, ""
    verb = verb.strip().lower()
    if verb not in ALLOWED:
        print("ignored (not allowed):", verb)
        return
    if verb == "open":
        shell(f"monkey -p {shlex.quote(arg.strip())} -c android.intent.category.LAUNCHER 1")
    elif verb == "type":
        shell(f"input text {safe_text(arg)}")
    elif verb == "tap":
        x, y = arg.split(",")
        shell(f"input tap {int(x)} {int(y)}")
    elif verb == "swipe":
        x1, y1, x2, y2 = arg.split(",")
        shell(f"input swipe {int(x1)} {int(y1)} {int(x2)} {int(y2)}")
    elif verb == "play":
        shell("input keyevent 85")          # KEYCODE_MEDIA_PLAY_PAUSE
    elif verb == "pause":
        shell("input keyevent 85")
    elif verb == "next":
        shell("input keyevent 87")
    elif verb == "prev":
        shell("input keyevent 88")
    elif verb == "volume":
        shell(f"termux-volume music {int(arg)}")
    elif verb == "say":
        shell(f"termux-tts-speak {safe_text(arg)}")
    elif verb == "home":
        shell("input keyevent 3")
    elif verb == "back":
        shell("input keyevent 4")
    elif verb == "bright":
        shell(f"termux-brightness {int(arg)}")
    print("ran:", verb, arg[:40])


def main():
    if not TOPIC or "REPLACE_ME" in TOPIC:
        sys.exit("Set JARVIS_PHONE_TOPIC to your ntfy URL.")
    load_pending()
    url = TOPIC.rstrip("/") + f"?poll=1"
    print("Listening on", TOPIC)
    while True:
        try:
            req = urllib.request.Request(url, headers={"Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=POLL + 10) as r:
                data = r.read().decode()
            if data.strip():
                try:
                    msg = json.loads(data)
                    route(msg.get("message", ""))
                except json.JSONDecodeError:
                    pass
        except urllib.error.HTTPError as e:
            if e.code == 404:
                print("topic not found (404) — check JARVIS_PHONE_TOPIC"); time.sleep(10)
            else:
                time.sleep(5)
        except Exception as e:  # noqa
            print("poll error:", e); time.sleep(5)


if __name__ == "__main__":
    main()
