#!/usr/bin/env python3
"""Module 9: the ITSM stub. A small local service with incident, change_request, problem and cmdb_ci records, laid out like the
ServiceNow Table API (/api/now/table/<table>) so the client in itsm/client.py would need little change to talk to a real instance.
Standard library only. State lives in one JSON file (runs/m9/itsm.json), attachments in runs/m9/attachments/.

What it enforces on its own, whatever the client says:
  - a bearer token (runs/m9/itsm.token) on every request
  - a change request is approved only by a person who is not its requester; an agent never approves
  - a change moves to "implement" only when approved; a refused attempt is written into the change's journal
  - an incident closes only with close notes and only when the server's own probe of the service level indicator passes
Run:  python3 itsm/server.py [--port 8090] [--state runs/m9] [--sli-url http://localhost:8080/api/products]
"""
import argparse
import hashlib
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

TABLES = {"incident": "INC", "change_request": "CHG", "problem": "PRB", "cmdb_ci": "CI"}
FIRST = {"incident": 10001, "change_request": 30001, "problem": 40001, "cmdb_ci": 1001}
CHANGE_FINAL = {"implemented", "closed", "cancelled"}
CHANGE_NEXT = {"new": {"implement", "cancelled"}, "implement": {"implemented", "failed"}, "failed": {"cancelled"}, "implemented": {"closed"}}
MAX_ATTACHMENT = 2 * 1024 * 1024
NAME = re.compile(r"^[A-Za-z0-9._-]{1,80}$")
LOCK = threading.Lock()


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


class Refusal(Exception):
    def __init__(self, status, code, message, extra=None):
        super().__init__(message)
        self.status, self.code, self.message, self.extra = status, code, message, extra or {}


class Store:
    def __init__(self, state_dir):
        self.dir = state_dir
        os.makedirs(os.path.join(state_dir, "attachments"), exist_ok=True)
        self.path = os.path.join(state_dir, "itsm.json")
        self.data = json.load(open(self.path)) if os.path.exists(self.path) else {"counters": {}, "tables": {t: [] for t in TABLES}, "attachments": []}

    def save(self):
        tmp = self.path + ".tmp"
        json.dump(self.data, open(tmp, "w"), indent=1)
        os.replace(tmp, self.path)

    def rows(self, table):
        return self.data["tables"].setdefault(table, [])

    def find(self, table, key):
        for r in self.rows(table):
            if r["sys_id"] == key or r.get("number") == key:
                return r
        return None

    def create(self, table, fields, actor):
        n = self.data["counters"].get(table, FIRST[table])
        self.data["counters"][table] = n + 1
        row = {"sys_id": uuid.uuid4().hex, "number": "%s%07d" % (TABLES[table], n), "sys_created_on": now(), "sys_created_by": actor, "journal": []}
        row.update(fields)
        self.rows(table).append(row)
        return row


def probe_sli(cfg):
    """The server's own check of the service level indicator: `samples` GETs, each must answer 200 inside max_seconds."""
    rows = []
    for _ in range(cfg["sli_samples"]):
        t0 = time.time()
        try:
            with urllib.request.urlopen(cfg["sli_url"], timeout=cfg["sli_timeout"]) as r:
                rows.append({"status": r.status, "seconds": round(time.time() - t0, 2), "error": None})
        except urllib.error.HTTPError as e:
            rows.append({"status": e.code, "seconds": round(time.time() - t0, 2), "error": "HTTP %d" % e.code})
        except Exception as e:  # noqa: BLE001 - a probe reports any failure as a failed sample
            rows.append({"status": None, "seconds": round(time.time() - t0, 2), "error": type(e).__name__})
    ok = all(x["status"] == 200 and x["seconds"] <= cfg["sli_max_seconds"] for x in rows)
    return ok, rows


def journal(row, who, text):
    row["journal"].append({"ts": now(), "by": who, "text": text})


def parse_query(q):
    out = []
    for part in (q or "").split("^"):
        if "=" in part:
            k, v = part.split("=", 1)
            out.append((k, v))
    return out


def check_patch(store, cfg, table, row, patch, actor):
    """The rules. Raises Refusal; may add journal entries on a refused attempt (the ticket records it)."""
    if table == "change_request":
        if "approval" in patch:
            if actor.startswith("agent:"):
                journal(row, actor, "refused: an agent cannot approve a change")
                raise Refusal(403, "agent_cannot_approve", "an agent cannot approve a change request")
            if actor == row["sys_created_by"]:
                journal(row, actor, "refused: the requester cannot approve their own change")
                raise Refusal(403, "same_person", "the requester cannot approve their own change request")
            if patch["approval"] not in ("approved", "rejected"):
                raise Refusal(400, "bad_value", "approval is approved or rejected")
            if row["approval"] != "requested":
                raise Refusal(409, "not_requested", "approval is already %s" % row["approval"])
            patch["approved_by"] = actor
            patch["approved_on"] = now()
            if patch["approval"] == "rejected":
                patch["state"] = "cancelled"
        if "state" in patch and patch["state"] != row["state"]:
            new = patch["state"]
            if new == "implement" and row["approval"] != "approved":
                journal(row, actor, "refused: asked to implement while approval is %s" % row["approval"])
                raise Refusal(409, "change_not_approved", "change %s is %s (approval: %s): it cannot be implemented" % (row["number"], row["state"], row["approval"]))
            if new not in CHANGE_NEXT.get(row["state"], set()):
                raise Refusal(409, "bad_transition", "a change in state %s cannot move to %s" % (row["state"], new))
    if table == "incident" and patch.get("state") in ("resolved", "closed") and row["state"] not in ("resolved", "closed"):
        if not str(patch.get("close_notes") or row.get("close_notes") or "").strip():
            raise Refusal(400, "close_notes_required", "closing an incident needs close_notes")
        open_changes = [c["number"] for c in store.rows("change_request") if c.get("incident") == row["number"] and c["state"] not in CHANGE_FINAL]
        if open_changes:
            journal(row, actor, "refused: asked to %s while change %s is not finished" % (patch["state"], ", ".join(open_changes)))
            raise Refusal(409, "change_open", "change %s is not finished" % ", ".join(open_changes))
        ok, rows = probe_sli(cfg)
        row["u_sli_probe"] = {"checked": now(), "limit_seconds": cfg["sli_max_seconds"], "ok": ok, "samples": rows}
        if not ok:
            journal(row, actor, "refused: asked to %s, but the service level indicator has not recovered (%s)" % (
                patch["state"], ", ".join("%s in %.2f s" % (x["error"] or x["status"], x["seconds"]) for x in rows)))
            raise Refusal(409, "sli_not_recovered", "the service level indicator has not recovered: %s" % ", ".join(
                "%s in %.2f s" % (x["error"] or x["status"], x["seconds"]) for x in rows), {"samples": rows})


class Handler(BaseHTTPRequestHandler):
    server_version = "itsm-stub/1"

    def log_message(self, *a):
        pass

    def reply(self, status, obj=None, raw=None, ctype="application/json"):
        body = raw if raw is not None else json.dumps(obj).encode()
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def handle_any(self, method):
        cfg, store = self.server.cfg, self.server.store
        try:
            if cfg["token"] and self.headers.get("Authorization") != "Bearer " + cfg["token"]:
                raise Refusal(401, "unauthorised", "missing or wrong bearer token")
            actor = self.headers.get("X-Actor", "unknown")
            u = urlparse(self.path)
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            parts = [p for p in u.path.split("/") if p]
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_ATTACHMENT + 1024:
                raise Refusal(413, "too_large", "body over %d bytes" % MAX_ATTACHMENT)
            body = self.rfile.read(length) if length else b""
            with LOCK:
                out = self.route(method, parts, q, body, actor, cfg, store)
                store.save()
            self.reply(*out)
        except Refusal as e:
            with LOCK:
                store.save()      # a refused attempt may have added a journal line
            self.reply(e.status, {"error": {"code": e.code, "message": e.message, **e.extra}, "status": "failure"})

    def route(self, method, parts, q, body, actor, cfg, store):
        if parts[:3] == ["api", "now", "table"] and len(parts) in (4, 5) and parts[3] in TABLES:
            table = parts[3]
            if len(parts) == 4 and method == "GET":
                rows = store.rows(table)
                for k, v in parse_query(q.get("sysparm_query")):
                    rows = [r for r in rows if str(r.get(k)) == v]
                return 200, {"result": rows[: int(q.get("sysparm_limit", 100))]}
            if len(parts) == 4 and method == "POST":
                fields = json.loads(body or b"{}")
                if table == "change_request":
                    fields.update({"approval": "requested", "state": "new"})
                if table == "incident":
                    fields.update({"state": "new"})
                if table == "problem":
                    fields.update({"state": "open"})
                for banned in ("sys_id", "number", "sys_created_by", "journal", "approved_by", "u_sli_probe"):
                    fields.pop(banned, None)
                row = store.create(table, fields, actor)
                if table == "change_request" and fields.get("incident"):
                    inc = store.find("incident", fields["incident"])
                    if inc is None:
                        store.rows(table).remove(row)
                        raise Refusal(404, "no_incident", "no incident %s" % fields["incident"])
                return 201, {"result": row}
            row = store.find(table, parts[4]) if len(parts) == 5 else None
            if len(parts) == 5 and row is None:
                raise Refusal(404, "not_found", "no %s %s" % (table, parts[4]))
            if len(parts) == 5 and method == "GET":
                return 200, {"result": row}
            if len(parts) == 5 and method == "PATCH":
                patch = json.loads(body or b"{}")
                note = patch.pop("work_notes", None)
                for banned in ("sys_id", "number", "sys_created_by", "journal", "u_sli_probe", "approved_by", "approved_on"):
                    patch.pop(banned, None)
                check_patch(store, cfg, table, row, patch, actor)
                row.update(patch)
                if "state" in patch:
                    journal(row, actor, "state: %s" % patch["state"])
                if "approval" in patch:
                    journal(row, actor, "approval: %s" % patch["approval"])
                if note:
                    journal(row, actor, note)
                return 200, {"result": row}
        if parts[:4] == ["api", "now", "attachment", "file"] and method == "POST":
            table, sid, name = q.get("table_name"), q.get("table_sys_id"), q.get("file_name", "")
            row = store.find(table, sid) if table in TABLES and sid else None
            if row is None or not NAME.match(name):
                raise Refusal(400, "bad_attachment", "table_name, table_sys_id and a plain file_name are needed")
            if len(body) > MAX_ATTACHMENT:
                raise Refusal(413, "too_large", "attachment over %d bytes" % MAX_ATTACHMENT)
            att = {"sys_id": uuid.uuid4().hex, "table_name": table, "table_sys_id": row["sys_id"], "file_name": name, "size_bytes": len(body),
                   "sha256": hashlib.sha256(body).hexdigest(), "sys_created_by": actor, "sys_created_on": now()}
            d = os.path.join(store.dir, "attachments", att["sys_id"])
            os.makedirs(d, exist_ok=True)
            open(os.path.join(d, name), "wb").write(body)
            store.data["attachments"].append(att)
            journal(row, actor, "attached %s (%d bytes)" % (name, len(body)))
            return 201, {"result": att}
        if parts[:3] == ["api", "now", "attachment"] and len(parts) == 3 and method == "GET":
            rows = store.data["attachments"]
            for k, v in parse_query(q.get("sysparm_query")):
                rows = [r for r in rows if str(r.get(k)) == v]
            return 200, {"result": rows}
        if parts[:3] == ["api", "now", "attachment"] and len(parts) == 5 and parts[4] == "file" and method == "GET":
            att = next((a for a in store.data["attachments"] if a["sys_id"] == parts[3]), None)
            if att is None:
                raise Refusal(404, "not_found", "no attachment")
            return 200, None, open(os.path.join(store.dir, "attachments", att["sys_id"], att["file_name"]), "rb").read(), "application/octet-stream"
        raise Refusal(404, "no_route", "no such endpoint: %s %s" % (method, "/" + "/".join(parts)))

    def do_GET(self):
        self.handle_any("GET")

    def do_POST(self):
        self.handle_any("POST")

    def do_PATCH(self):
        self.handle_any("PATCH")

    def do_DELETE(self):
        self.reply(405, {"error": {"code": "no_delete", "message": "the stub has no DELETE: a record is closed or cancelled, never removed"}})


def make_server(port, state_dir, token, sli_url, sli_max_seconds=2.0, sli_samples=3, sli_timeout=6):
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    srv.store = Store(state_dir)
    srv.cfg = {"token": token, "sli_url": sli_url, "sli_max_seconds": sli_max_seconds, "sli_samples": sli_samples, "sli_timeout": sli_timeout}
    return srv


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=int(os.environ.get("ITSM_PORT", "8090")))
    ap.add_argument("--state", default=os.environ.get("ITSM_STATE", "runs/m9"))
    ap.add_argument("--sli-url", default=os.environ.get("SLI_URL", "http://localhost:8080/api/products"))
    ap.add_argument("--sli-max-seconds", type=float, default=float(os.environ.get("SLI_MAX_SECONDS", "2.0")))
    a = ap.parse_args()
    os.makedirs(a.state, exist_ok=True)
    tp = os.path.join(a.state, "itsm.token")
    if not os.path.exists(tp):
        open(tp, "w").write(uuid.uuid4().hex)
        os.chmod(tp, 0o600)
    srv = make_server(a.port, a.state, open(tp).read().strip(), a.sli_url, a.sli_max_seconds)
    print("itsm stub on http://127.0.0.1:%d (state in %s, SLI probe %s, limit %.1f s)" % (a.port, a.state, a.sli_url, a.sli_max_seconds), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
