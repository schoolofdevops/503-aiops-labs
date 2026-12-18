#!/usr/bin/env python3
"""Module 9: the mock status console. A web page with no API, standing in for a legacy console or a vendor status page.
The page is a shell; a script builds the status table in the browser after the page loads, from data embedded in the page.
There is no JSON endpoint, no form and no login: GET / is the only route that answers. Standard library only.

The numbers are real: on each request the server times GET <probe-url> a few times and reports the slowest sample.
CONSOLE_LAYOUT=2 (or ?layout=2) renames the table and its columns, like a vendor redesign that breaks a screen reader script.
Run:  python3 itsm/console.py [--port 8092] [--probe-url http://localhost:8080/api/products]
"""
import argparse
import html
import json
import os
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

LIMIT_SECONDS = 2.0

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Operations Status Console</title>
<style>body{font:15px system-ui,sans-serif;margin:2rem;color:#222}table{border-collapse:collapse}th,td{border:1px solid #999;padding:6px 12px;text-align:left}
.ok{color:#116611}.bad{color:#aa1111;font-weight:bold}small{color:#555}</style></head>
<body><h1>Operations Status Console</h1><small>Astronomy Shop, production. Read-only view.</small>
<div id="main"><p id="loading">Loading status...</p></div>
<script id="payload" type="application/json">__PAYLOAD__</script>
<script>
setTimeout(function () {
  var d = JSON.parse(document.getElementById('payload').textContent);
  var t = '<table id="__TABLE__"><thead><tr>__HEAD__</tr></thead><tbody>';
  d.rows.forEach(function (r) {
    t += '<tr class="row"><td class="name">' + r.name + '</td><td class="state ' + (r.ok ? 'ok' : 'bad') + '">' + r.state +
         '</td><td class="slowest">' + r.slowest + '</td></tr>';
  });
  t += '</tbody></table><p><small>Checked at <span id="checked">' + d.checked + '</span> UTC</small></p>';
  document.getElementById('main').innerHTML = t;
}, 400);
</script></body></html>
"""


def sample(url, n=3, timeout=6):
    worst, ok = 0.0, True
    for _ in range(n):
        t0 = time.time()
        try:
            with urllib.request.urlopen(url, timeout=timeout) as r:
                ok = ok and r.status == 200
        except Exception:  # noqa: BLE001 - an unreachable service is a failed sample
            ok = False
        worst = max(worst, time.time() - t0)
    return ok and worst <= LIMIT_SECONDS, worst


def render(probe_url, layout):
    base = probe_url.rsplit("/api/", 1)[0] + "/"
    rows = []
    for name, url in (("Catalog", probe_url), ("Front door", base)):
        ok, worst = sample(url)
        rows.append({"name": name, "ok": ok, "state": "Operational" if ok else "Degraded", "slowest": "%.2f s" % worst})
    payload = json.dumps({"rows": rows, "checked": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime())})
    if layout == "2":
        table, head = "health-grid", "<th>Component</th><th>State</th><th>Latency</th>"
    else:
        table, head = "svc-status", "<th>Service</th><th>Status</th><th>Slowest sample</th>"
    return PAGE.replace("__PAYLOAD__", payload.replace("</", "<\\/")).replace("__TABLE__", html.escape(table)).replace("__HEAD__", head)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        u = urlparse(self.path)
        if u.path != "/":
            self.send_response(404)
            self.end_headers()
            return
        layout = parse_qs(u.query).get("layout", [self.server.layout])[0]
        body = render(self.server.probe_url, layout).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _no(self):
        self.send_response(405)
        self.end_headers()

    do_POST = do_PUT = do_PATCH = do_DELETE = _no


def make_server(port, probe_url, layout="1"):
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    srv.probe_url, srv.layout = probe_url, layout
    return srv


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=int(os.environ.get("CONSOLE_PORT", "8092")))
    ap.add_argument("--probe-url", default=os.environ.get("CONSOLE_PROBE_URL", "http://localhost:8080/api/products"))
    a = ap.parse_args()
    print("mock console on http://127.0.0.1:%d (probing %s, layout %s)" % (a.port, a.probe_url, os.environ.get("CONSOLE_LAYOUT", "1")), flush=True)
    make_server(a.port, a.probe_url, os.environ.get("CONSOLE_LAYOUT", "1")).serve_forever()


if __name__ == "__main__":
    main()
