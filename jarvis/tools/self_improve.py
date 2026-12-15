#!/usr/bin/env python3
"""
JARVIS self-improvement context digest.

The agent runs this on its self-review cron job. It gathers signals about how
JARVIS is doing (failed cron runs, recent errors, tool inventory, SOUL.md size)
and prints a concise digest. The agent then *proposes* an improvement. Applying
any edit to SOUL.md / tools is gated by `protected_instruction_files`, so the
owner gets a WhatsApp approval prompt before anything changes. Nothing here
writes files.
"""
import os, glob, subprocess, datetime

HERMES = os.path.expanduser("~/.hermes")
JARVIS = os.path.expanduser("~/jarvis")


def _tail(path, n=40):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()[-n:]
        return "\n".join(lines)
    except OSError:
        return f"(no {path})"


def digest():
    print("=== JARVIS SELF-REVIEW DIGEST ({}) ===".format(
        datetime.date.today().isoformat()))
    # Cron incidents / failures
    inc = os.path.join(HERMES, "cron", "incidents.log")
    if os.path.exists(inc):
        print("\n-- recent cron incidents --")
        print(_tail(inc, 25))
    else:
        print("\n-- cron incidents: none logged --")

    # Gateway / bridge logs (errors)
    logs = sorted(glob.glob(os.path.join(HERMES, "**", "*.log"), recursive=True),
                  key=os.path.getmtime, reverse=True)[:5]
    for lg in logs:
        txt = _tail(lg, 15)
        if "error" in txt.lower() or "fail" in txt.lower():
            print(f"\n-- errors in {os.path.relpath(lg, HERMES)} --")
            print(txt)

    # Tool inventory
    tools = os.path.join(JARVIS, "tools")
    if os.path.isdir(tools):
        print("\n-- tool inventory --")
        for f in sorted(os.listdir(tools)):
            p = os.path.join(tools, f)
            print(f"  {f} ({os.path.getsize(p)} bytes)")

    # SOUL.md presence
    soul = os.path.expanduser("~/.hermes/SOUL.md")
    if os.path.exists(soul):
        print(f"\n-- SOUL.md present ({os.path.getsize(soul)} bytes) --")
    else:
        print("\n-- WARNING: SOUL.md missing from Hermes home --")

    print("\nPropose ONE concrete improvement (tool, cron, or SOUL.md edit). "
          "Do NOT apply it. Message the owner a short proposal for approval.")


if __name__ == "__main__":
    digest()
