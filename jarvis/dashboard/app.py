#!/usr/bin/env python3
"""
JARVIS web dashboard (stdlib only — no extra deps).

- Shows live status + any PENDING on-phone/sensitive commands.
- Approve / Deny buttons send YES / NO to the phone via phone_control.py
  (which pushes to the ntfy topic the listener waits on).

Run:  python3 app.py   (set JARVIS_PHONE_TOPIC + JARVIS_DASHBOARD_PORT first)
"""
import os, json, subprocess, http.server, socketserver, urllib.parse

PORT = int(os.environ.get("JARVIS_DASHBOARD_PORT", "7000"))
PENDING_FILE = os.path.expanduser("~/jarvis/pending.json")
PHONE_CTL = os.path.expanduser("~/jarvis/tools/phone_control.py")


def read_pending():
    try:
        return json.loads(open(PENDING_FILE).read())
    except Exception:
        return []


def send_yes_no(what):
    # what is "approve" -> YES, "deny" -> NO
    verb = "YES" if what == "approve" else "NO"
    env = {**os.environ}
    try:
        subprocess.run([PHONE_CTL, what], env=env, timeout=20,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except Exception as e:  # noqa
        print("send err:", e)
        return False


class H(http.server.BaseHTTPRequestHandler):
    def _json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        p = urllib.parse.urlparse(self.path)
        if p.path == "/pending":
            return self._json({"pending": read_pending()})
        if p.path == "/" or p.path == "/index.html":
            try:
                html = open(os.path.join(os.path.dirname(__file__), "index.html"),
                            encoding="utf-8").read()
            except Exception as e:  # noqa
                html = f"<p>dashboard error: {e}</p>"
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(html.encode())))
            self.end_headers()
            self.wfile.write(html.encode())
            return
        self._json({"error": "not found"}, 404)

    def do_POST(self):
        p = urllib.parse.urlparse(self.path)
        if p.path in ("/approve", "/deny"):
            ok = send_yes_no("approve" if p.path == "/approve" else "deny")
            return self._json({"ok": ok})
        self._json({"error": "not found"}, 404)

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    with socketserver.TCPServer(("0.0.0.0", PORT), H) as httpd:
        print(f"JARVIS dashboard on http://0.0.0.0:{PORT}")
        httpd.serve_forever()
