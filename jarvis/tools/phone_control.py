#!/usr/bin/env python3
"""
JARVIS phone-control client (runs on the VPS).

Sends an action command to the owner's phone over ntfy (a tiny pub/sub push).
The phone runs a local listener (see jarvis/phone/termux_phone_listener.py or
android_phone.md) that executes the action ON THE PHONE — opening apps, typing,
tapping, playing media — with no LLM on the phone.

Setup: set JARVIS_PHONE_TOPIC to a LONG random ntfy URL you control, e.g.
    export JARVIS_PHONE_TOPIC="https://ntfy.sh/j4rV1s-9k2mZq-3xP"
  (optionally JARVIS_NTFY_TOKEN for a self-hosted/authed ntfy)

Commands (the message body):
    open:<pkg>        launch an app by package  (e.g. open:com.spotify.music)
    type:<text>       type text into the focused field
    tap:<x>,<y>       tap screen coords
    swipe:<x1>,<y1>,<x2>,<y2>
    play | pause | next | prev     media keys
    volume:<0-15>     set media volume
    say:<text>        speak via Termux TTS
    home | back       system keys

Usage:
    python3 phone_control.py send "open:com.spotify.music"
    python3 phone_control.py type "remind me later"
    python3 phone_control.py play
"""
import os, sys, argparse, json, time
import requests

TOPIC = os.environ.get("JARVIS_PHONE_TOPIC", "")
TOKEN = os.environ.get("JARVIS_NTFY_TOKEN", "")
HEADERS = {"Title": "jarvis-phone-cmd"}
if TOKEN:
    HEADERS["Authorization"] = f"Bearer {TOKEN}"
PENDING_FILE = os.path.expanduser("~/jarvis/pending.json")


def send(cmd: str):
    if not TOPIC or "REPLACE_ME" in TOPIC:
        sys.exit("Set JARVIS_PHONE_TOPIC to your ntfy URL (see docstring).")
    r = requests.post(TOPIC, data=cmd.encode(), headers=HEADERS, timeout=15)
    if r.status_code in (200, 201):
        print(f"sent -> {cmd}")
    else:
        sys.exit(f"ntfy error {r.status_code}: {r.text[:200]}")


def write_pending(cmd):
    try:
        data = json.loads(open(PENDING_FILE).read()) if os.path.exists(PENDING_FILE) else []
    except Exception:
        data = []
    data.append({"cmd": cmd, "ts": time.time()})
    os.makedirs(os.path.dirname(PENDING_FILE), exist_ok=True)
    open(PENDING_FILE, "w").write(json.dumps(data, indent=2))


def clear_pending():
    if os.path.exists(PENDING_FILE):
        os.remove(PENDING_FILE)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd")
    s = sub.add_parser("send")
    s.add_argument("command")
    s.add_argument("--confirm", action="store_true",
                   help="send as pending; requires a 'YES' before the phone runs it")
    sub.add_parser("approve", help="send YES to the phone (runs the pending confirmed command)")
    sub.add_parser("deny", help="send NO to the phone (cancels the pending command)")
    args = ap.parse_args()
    if args.cmd == "send":
        if args.confirm:
            write_pending(args.command)
            send("CONFIRM: " + args.command)
        else:
            send(args.command)
    elif args.cmd == "approve":
        clear_pending()
        send("YES")
    elif args.cmd == "deny":
        clear_pending()
        send("NO")
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
