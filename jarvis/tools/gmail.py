#!/usr/bin/env python3
"""
JARVIS Gmail tool — headless, OAuth-once.
Setup (one time, on the server):
    python3 gmail.py setup      # opens a browser once -> saves token.json
Usage by the agent (non-interactive, every run after setup):
    python3 gmail.py summary [N]   # N most recent threads (default 8), important first
    python3 gmail.py unread        # count + list unread
Requires: pip install google-api-python-client google-auth-oauthlib
You must create a Google Cloud OAuth client (Desktop) and save its JSON as
credentials.json next to this script. See README.md.
"""
import os, sys, json, base64, argparse
from email.utils import parsedate_to_datetime

HERE = os.path.dirname(os.path.abspath(__file__))
CREDS = os.path.join(HERE, "credentials.json")
TOKEN = os.path.join(HERE, "token.json")
SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]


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
                sys.exit("Missing credentials.json. Create a Google Cloud OAuth "
                         "Desktop client and save it as credentials.json. See README.")
            flow = InstalledAppFlow.from_client_secrets_file(CREDS, SCOPES)
            creds = flow.run_local_server(port=0)
        with open(TOKEN, "w") as f:
            f.write(creds.to_json())
    return build("gmail", "v1", credentials=creds)


def _snippet(msg):
    return (msg.get("snippet") or "")[:160]


def summary(n=8):
    svc = _service()
    res = svc.users().messages().list(userId="me", maxResults=int(n),
                                      q="category:primary").execute()
    ids = [m["id"] for m in res.get("messages", [])]
    out = []
    for i in ids:
        m = svc.users().messages().get(userId="me", id=i, format="metadata",
                                       metadataHeaders=["From", "Subject", "Date"]).execute()
        hdr = {h["name"]: h["value"] for h in m["payload"]["headers"]}
        out.append(f"- {hdr.get('Subject','')[:60]} | {hdr.get('From','')[:30]} "
                   f"| {hdr.get('Date','')[:16]}\n    {_snippet(m)}")
    print("\n".join(out) or "Inbox empty.")


def unread():
    svc = _service()
    res = svc.users().messages().list(userId="me", labelIds=["UNREAD"], maxResults=15).execute()
    ids = [m["id"] for m in res.get("messages", [])]
    print(f"UNREAD: {len(ids)}")
    for i in ids[:10]:
        m = svc.users().messages().get(userId="me", id=i, format="metadata",
                                       metadataHeaders=["From", "Subject"]).execute()
        hdr = {h["name"]: h["value"] for h in m["payload"]["headers"]}
        print(f"- {hdr.get('Subject','')[:60]} | {hdr.get('From','')[:30]}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("setup")
    p = sub.add_parser("summary"); p.add_argument("n", nargs="?", default=8)
    sub.add_parser("unread")
    args = ap.parse_args()
    if args.cmd == "setup":
        _service(); print("Gmail authorized. token.json saved.")
    elif args.cmd == "summary":
        summary(args.n)
    elif args.cmd == "unread":
        unread()
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
