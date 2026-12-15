#!/usr/bin/env python3
"""
JARVIS Google Calendar tool — headless, OAuth-once.
Setup (one time, on the server):
    python3 gcal.py setup     # opens a browser once -> saves token.json
Usage by the agent (non-interactive):
    python3 gcal.py today               # events for today
    python3 gcal.py upcoming [N]        # next N events (default 5)
    python3 gcal.py add "Title" "YYYY-MM-DDTHH:MM"   # create event
    python3 gcal.py free                # next free 1h slot today
Requires: pip install google-api-python-client google-auth-oauthlib
Create a Google Cloud OAuth client (Desktop) -> credentials.json (same as gmail.py).
"""
import os, sys, argparse
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
CREDS = os.path.join(HERE, "credentials.json")
TOKEN = os.path.join(HERE, "token_calendar.json")
SCOPES = ["https://www.googleapis.com/auth/calendar"]


def _service():
    from google_auth_oauthlib.flow import InstalledAppFlow
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    creds = None
    if os.path.exists(TOKEN):
        creds = Credentials.from_authorized_user_file(TOKEN, SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists(CREDS):
                sys.exit("Missing credentials.json. Reuse the one from gmail.py setup.")
            flow = InstalledAppFlow.from_client_secrets_file(CREDS, SCOPES)
            creds = flow.run_local_server(port=0)
        with open(TOKEN, "w") as f:
            f.write(creds.to_json())
    return build("calendar", "v3", credentials=creds)


def _fmt(ev):
    s = ev.get("start", {}).get("dateTime") or ev.get("start", {}).get("date", "?")
    return f"- {ev.get('summary','')[:50]} @ {s}"


def today():
    svc = _service()
    now = datetime.now(timezone.utc)
    body = svc.events().list(calendarId="primary",
        timeMin=now.isoformat(),
        timeMax=(now + timedelta(days=1)).isoformat(),
        singleEvents=True, orderBy="startTime").execute()
    items = body.get("items", [])
    print("\n".join(_fmt(e) for e in items) or "Nothing on the calendar today.")


def upcoming(n=5):
    svc = _service()
    now = datetime.now(timezone.utc)
    body = svc.events().list(calendarId="primary", timeMin=now.isoformat(),
        maxResults=int(n), singleEvents=True, orderBy="startTime").execute()
    items = body.get("items", [])
    print("\n".join(_fmt(e) for e in items) or "No upcoming events.")


def add(title, when):
    svc = _service()
    ev = svc.events().insert(calendarId="primary", body={
        "summary": title,
        "start": {"dateTime": when, "timeZone": "Asia/Kolkata"},
        "end":   {"dateTime": (datetime.fromisoformat(when) + timedelta(hours=1)).isoformat(),
                  "timeZone": "Asia/Kolkata"},
    }).execute()
    print("Created:", ev.get("htmlLink"))


def free():
    svc = _service()
    now = datetime.now(timezone.utc)
    body = svc.events().list(calendarId="primary", timeMin=now.isoformat(),
        maxResults=10, singleEvents=True, orderBy="startTime").execute()
    items = body.get("items", [])
    cursor = now + timedelta(hours=1)
    for e in items:
        start = e["start"].get("dateTime")
        if not start: continue
        st = datetime.fromisoformat(start)
        if cursor + timedelta(hours=1) <= st:
            print("Free from", cursor.isoformat(), "to", st.isoformat()); return
        cursor = max(cursor, st + timedelta(hours=1))
    print("Free from", cursor.isoformat(), "onward.")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("setup")
    sub.add_parser("today")
    p = sub.add_parser("upcoming"); p.add_argument("n", nargs="?", default=5)
    a = sub.add_parser("add"); a.add_argument("title"); a.add_argument("when")
    sub.add_parser("free")
    args = ap.parse_args()
    if args.cmd == "setup": _service(); print("Calendar authorized.")
    elif args.cmd == "today": today()
    elif args.cmd == "upcoming": upcoming(args.n)
    elif args.cmd == "add": add(args.title, args.when)
    elif args.cmd == "free": free()
    else: ap.print_help()


if __name__ == "__main__":
    main()
