#!/usr/bin/env python3
"""correlate/sink.py: a webhook receiver that keeps every notification Alertmanager sends, so the lab can count them.
Runs as the second container of the alertmanager pod (see telemetry/alertmanager.yaml). Standard library only.
  POST /oncall or /tickets      one notification from Alertmanager (the receiver is the path)
  GET  /notifications           every notification received since the start or the last DELETE, as a JSON list
  DELETE /notifications         forget them"""
import json
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

NOTES = []


class H(BaseHTTPRequestHandler):
    def _send(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        try:
            p = json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            return self._send(400, {"error": "not json"})
        NOTES.append({"receiver": self.path.strip("/") or p.get("receiver", ""), "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                      "status": p.get("status"), "groupLabels": p.get("groupLabels", {}),
                      "alerts": [{"labels": a.get("labels", {}), "fingerprint": a.get("fingerprint")} for a in p.get("alerts", [])]})
        self._send(200, {"ok": True})

    def do_GET(self):
        self._send(200, NOTES) if self.path.startswith("/notifications") else self._send(200, {"ok": True})

    def do_DELETE(self):
        NOTES.clear()
        self._send(200, {"ok": True})

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 9094
    ThreadingHTTPServer(("0.0.0.0", port), H).serve_forever()
