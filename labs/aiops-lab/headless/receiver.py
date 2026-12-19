#!/usr/bin/env python3
"""headless/receiver.py: the host receiver of module 10. An Alertmanager webhook arrives here and starts bin/operator with nobody typing.
Standard library only.

  POST /alertmanager   an Alertmanager webhook (version 4 payload). Needs the header  Authorization: Bearer <runs/m10/receiver.token>
  GET  /jobs           every job this process knows: id, state, service, run folder, reason
  GET  /health         {"ok": true}
  DELETE /jobs         forget the jobs and the duplicate memory (the lab uses this to start clean)

What happens to a webhook, in order:
  1. wrong or missing token                      401, nothing recorded
  2. only resolved alerts                        200 "ignored"
  3. the alert's service or name is not plain    200 "rejected": no run (labels are data, never instructions)
     or the service is not in remediation/registry.json
  4. the same firing alerts (same fingerprints) were seen in the last DEDUP_S seconds, or a job for the same service is queued
     or running                                  200 "duplicate"
  5. the queue already holds MAX_QUEUE jobs       503 (Alertmanager sends the notification again later)
  6. otherwise                                    200 "queued". One worker takes jobs one at a time and runs bin/operator.

A run is "ok" only when bin/operator wrote answer.json, the answer passes operator/validate_answer.py and its verdict is "answered".
Anything else (timeout, no answer, invalid answer, not_enough_evidence) is a hand-off: the receiver writes runs/m10/handoff/<job>.md
and opens an incident that says "agent did not complete". The page is not the receiver's job: Alertmanager sends it to the
on-call receiver in the same route, whatever happens here.

Settings (environment, read at start): HEADLESS_PORT 9095, DEDUP_S 900, MAX_QUEUE 3, TIMEOUT_S 240, MAX_TURNS 20, MAX_BUDGET_USD 1.00,
SURFACE itsm, RCA the report the incident should carry (runs/recorded/m6-bad-deploy/answer.json), HEADLESS_DRY_RUN=1 (do not start an agent)."""
import glob
import hashlib
import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORD = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,62}$")


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def firing_alerts(payload):
    return [a for a in payload.get("alerts", []) if a.get("status", payload.get("status")) == "firing"]


def dedup_key(payload):
    """one key for the set of firing alerts: their fingerprints, sorted. The group key is left out on purpose, so the same alerts
    sent by a different route or by the pull mode have the same key."""
    fps = sorted(a.get("fingerprint") or json.dumps(a.get("labels", {}), sort_keys=True) for a in firing_alerts(payload))
    return hashlib.sha1("|".join(fps).encode()).hexdigest()[:16] if fps else ""


def job_from(payload, services):
    """(alertname, service, reason): reason is None when the alert may start a run. Only two labels are ever read, and both must be plain."""
    fa = firing_alerts(payload)
    labels = fa[0].get("labels", {}) if fa else {}
    name, svc = str(labels.get("alertname", "")), str(labels.get("service", ""))
    if not WORD.match(name) or not WORD.match(svc):
        return name[:40], svc[:40], "alertname or service is not a plain word"
    if svc not in services:
        return name, svc, "service %s is not in remediation/registry.json" % svc
    return name, svc, None


def prompt_for(alertname, service, rca):
    return ("Alert %s is firing for the shop service %s. Nobody is at the keyboard: work the incident with the itsm-ticket-lifecycle skill. "
            "1. Read the service with remediate observe and ctx changes. 2. Open an incident with a triage summary in the description. "
            "3. Attach the root cause report %s. 4. Load runbook-rollback-deployment, ask the gate for the rollback, raise a change request on the incident, "
            "and ask for the change to run once. The ITSM will refuse until a person approves: that is the answer, report it. "
            "Report the incident number, the change number and its state." % (alertname, service, rca))


class Receiver:
    def __init__(self, state_dir, token, runner=None, services=None, dedup_s=900, max_queue=3, handoff=None):
        self.dir, self.token, self.dedup_s = state_dir, token, dedup_s
        os.makedirs(os.path.join(state_dir, "webhooks"), exist_ok=True)
        os.makedirs(os.path.join(state_dir, "handoff"), exist_ok=True)
        self.services = services if services is not None else self._registry_services()
        self.runner = runner or self.run_agent
        self.handoff_fn = handoff or self.open_ticket
        self.q = queue.Queue(maxsize=max_queue)
        self.jobs, self.seen, self.lock = [], {}, threading.Lock()
        self.n = len(glob.glob(os.path.join(state_dir, "webhooks", "*.json")))   # a restart keeps counting: saved webhooks and job ids stay unique
        self.rca = os.environ.get("RCA", "runs/recorded/m6-bad-deploy/answer.json")
        threading.Thread(target=self.worker, daemon=True).start()

    @staticmethod
    def _registry_services():
        try:
            return set(json.load(open(os.path.join(ROOT, "remediation", "registry.json")))["services"])
        except (OSError, ValueError, KeyError):
            return set()

    def log(self, job, event, **kw):
        row = dict(job=job["id"], at=now(), event=event, state=job["state"], service=job.get("service"), **kw)
        with open(os.path.join(self.dir, "jobs.jsonl"), "a") as f:
            f.write(json.dumps(row) + "\n")

    def accept(self, payload):
        """-> (http status, body)"""
        with self.lock:
            self.n += 1
            n = self.n
            with open(os.path.join(self.dir, "webhooks", "%03d.json" % n), "w") as f:
                json.dump(payload, f)
            key = dedup_key(payload)
            if not key:
                return 200, {"status": "ignored", "why": "no firing alert in the notification"}
            name, svc, bad = job_from(payload, self.services)
            job = {"id": "job-%03d" % n, "key": key, "alertname": name, "service": svc, "state": "queued", "webhook": n}
            if bad:
                job["state"], job["reason"] = "rejected", bad
                self.jobs.append(job); self.log(job, "rejected", reason=bad)
                return 200, {"status": "rejected", "why": bad, "job": job["id"]}
            t = self.seen.get(key)
            if t and time.time() - t[1] < self.dedup_s:
                job["state"], job["reason"] = "duplicate", "same alerts as %s" % t[0]
                self.jobs.append(job); self.log(job, "duplicate", of=t[0])
                return 200, {"status": "duplicate", "of": t[0], "job": job["id"]}
            busy = [j for j in self.jobs if j["service"] == svc and j["state"] in ("queued", "running")]
            if busy:
                job["state"], job["reason"] = "duplicate", "a job for %s is already %s: %s" % (svc, busy[0]["state"], busy[0]["id"])
                self.jobs.append(job); self.log(job, "duplicate", of=busy[0]["id"])
                return 200, {"status": "duplicate", "of": busy[0]["id"], "job": job["id"]}
            try:
                self.q.put_nowait(job)
            except queue.Full:
                return 503, {"status": "queue full", "why": "retry later"}
            self.seen[key] = (job["id"], time.time())
            self.jobs.append(job); self.log(job, "queued")
            return 200, {"status": "queued", "job": job["id"]}

    def worker(self):
        while True:
            job = self.q.get()
            job["state"], job["started"] = "running", now(); self.log(job, "started")
            try:
                result = self.runner(job)
            except Exception as e:  # a bug here must not stop the worker
                result = {"ok": False, "reason": "receiver error: %s" % e}
            job.update(result)
            if not result.get("ok"):          # the note and the ticket come first: a job that shows handed-off already has both
                job["handoff"] = self.write_handoff(job)
            job["state"] = "done" if result.get("ok") else "handed-off"
            job["ended"] = now(); self.log(job, "finished", reason=job.get("reason"), run=job.get("run"))

    def run_agent(self, job):
        if os.environ.get("HEADLESS_DRY_RUN") == "1":
            return {"ok": True, "run": None, "reason": "dry run: no agent started"}
        env = dict(os.environ, SURFACE=os.environ.get("SURFACE", "itsm"), RUN_PREFIX="m10",
                   MAX_TURNS=os.environ.get("MAX_TURNS", "20"), TIMEOUT_S=os.environ.get("TIMEOUT_S", "240"),
                   MAX_BUDGET_USD=os.environ.get("MAX_BUDGET_USD", "1.00"))
        limit = int(env["TIMEOUT_S"]) + 60       # bin/operator ends the agent at TIMEOUT_S; this is the backstop for the wrapper itself
        try:
            p = subprocess.run([os.path.join(ROOT, "bin", "operator"), prompt_for(job["alertname"], job["service"], self.rca)], cwd=ROOT, env=env,
                               capture_output=True, text=True, timeout=limit, stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            return {"ok": False, "reason": "the run did not end within %d s" % limit}
        m = re.search(r"run folder: (runs/\S+)", p.stdout)
        run = m.group(1) if m else None
        return self.judge(run)

    def judge(self, run):
        if not run:
            return {"ok": False, "run": None, "reason": "no run folder"}
        ans = os.path.join(ROOT, run, "answer.json")
        if not os.path.exists(ans):
            return {"ok": False, "run": run, "reason": "no answer.json: the run hit its time, turn or budget limit, or failed"}
        v = subprocess.run([sys.executable, os.path.join(ROOT, "operator", "validate_answer.py"), ans], capture_output=True, text=True)
        if v.returncode != 0:
            return {"ok": False, "run": run, "reason": "the answer does not match the required format"}
        a = json.load(open(ans))
        if a.get("verdict") != "answered":
            return {"ok": False, "run": run, "reason": "verdict %s: the agent said the evidence was not enough" % a.get("verdict")}
        return {"ok": True, "run": run, "cost_usd": a.get("cost_usd"), "duration_s": a.get("duration_s"), "turns": a.get("turns")}

    def write_handoff(self, job):
        path = os.path.join(self.dir, "handoff", job["id"] + ".md")
        text = ("# Agent did not complete: %s for %s\n\nReason: %s\nRun folder: %s\nA person takes this incident now. The page was sent by Alertmanager to the on-call receiver and is not affected.\n"
                % (job["alertname"], job["service"], job.get("reason"), job.get("run") or "none"))
        open(path, "w").write(text)
        try:
            self.handoff_fn(job, text)
        except Exception as e:
            open(path, "a").write("\nThe ITSM ticket could not be opened: %s\n" % e)
        return os.path.relpath(path, ROOT) if path.startswith(ROOT) else path

    def open_ticket(self, job, text):
        short = "agent did not complete: %s" % job["alertname"]
        desc = "Opened by the headless receiver. Reason: %s. Run folder: %s. A person takes this incident." % (re.sub(r"[^A-Za-z0-9 _.,:'/()=-]", " ", job.get("reason", "")), job.get("run") or "none")
        subprocess.run([os.path.join(ROOT, "bin", "itsm"), "incident", "create", "--short", short, "--service", job["service"], "--description", desc],
                       cwd=ROOT, env=dict(os.environ, ITSM_ACTOR="service:alert-receiver"), capture_output=True, text=True, timeout=30, check=True)


def make_handler(rx):
    class H(BaseHTTPRequestHandler):
        def _send(self, code, body):
            data = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _authed(self):
            return self.headers.get("Authorization", "") == "Bearer " + rx.token

        def do_POST(self):
            if self.path != "/alertmanager":
                return self._send(404, {"error": "not found"})
            if not self._authed():
                return self._send(401, {"error": "token"})
            n = min(int(self.headers.get("Content-Length", 0)), 1_000_000)
            try:
                payload = json.loads(self.rfile.read(n) or b"{}")
            except ValueError:
                return self._send(400, {"error": "not json"})
            code, body = rx.accept(payload)
            self._send(code, body)

        def do_GET(self):
            if self.path.startswith("/jobs"):
                return self._send(200, [{k: v for k, v in j.items() if k != "key"} for j in rx.jobs]) if self._authed() else self._send(401, {"error": "token"})
            self._send(200, {"ok": True})

        def do_DELETE(self):
            if not self._authed():
                return self._send(401, {"error": "token"})
            with rx.lock:
                rx.jobs.clear(); rx.seen.clear()
            self._send(200, {"ok": True})

        def log_message(self, *a):
            pass
    return H


def main():
    port = int(os.environ.get("HEADLESS_PORT", "9095"))
    state = os.path.join(ROOT, "runs", "m10")
    os.makedirs(state, exist_ok=True)
    tok_path = os.path.join(state, "receiver.token")
    if not os.path.exists(tok_path):
        fd = os.open(tok_path, os.O_WRONLY | os.O_CREAT, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(hashlib.sha256(os.urandom(32)).hexdigest()[:40])
    token = open(tok_path).read().strip()
    rx = Receiver(state, token, dedup_s=int(os.environ.get("DEDUP_S", "900")), max_queue=int(os.environ.get("MAX_QUEUE", "3")))
    print("receiver on 0.0.0.0:%d, token in runs/m10/receiver.token, services: %s" % (port, ", ".join(sorted(rx.services))), flush=True)
    ThreadingHTTPServer(("0.0.0.0", port), make_handler(rx)).serve_forever()


if __name__ == "__main__":
    main()
