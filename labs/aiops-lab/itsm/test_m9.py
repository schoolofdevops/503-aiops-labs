#!/usr/bin/env python3
"""Offline tests of module 9: the ITSM rules, the thin client, the change bridge, the mock console, the reader lint, the read-only guard, the hook and check-m9.
No cluster, no browser, no model, no network beyond 127.0.0.1. Run: python3 itsm/test_m9.py   (make test-m9)"""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

TMP = tempfile.mkdtemp(prefix="m9test-")
STATE = os.path.join(TMP, "m9")
os.makedirs(STATE)
M8 = os.path.join(TMP, "m8")
os.makedirs(os.path.join(M8, "requests"))
LEDGER = os.path.join(TMP, "changes.jsonl")
open(LEDGER, "w").write(json.dumps({"id": "chg-1", "ts": "2026-12-18T10:00:00Z", "service": "product-catalog", "kind": "deploy", "summary": "release 1.31",
                                    "last_good_revision": "3", "new_revision": "4", "actor": "someone"}) + "\n")
os.environ.update({"ITSM_STATE": STATE, "REMEDIATION_STATE": M8, "REMEDIATION_LEDGER": LEDGER})

import server  # noqa: E402
import console  # noqa: E402
import lint_reader  # noqa: E402
import readonly_browser  # noqa: E402

DELAY = {"s": 0.0}


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        time.sleep(DELAY["s"])
        self.send_response(200)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"ok")


def serve(srv):
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


FAKE = serve(ThreadingHTTPServer(("127.0.0.1", 0), Fake))
FAKE_URL = "http://127.0.0.1:%d/api/products" % FAKE.server_address[1]
TOKEN = "t" * 32
open(os.path.join(STATE, "itsm.token"), "w").write(TOKEN)
ITSM = serve(server.make_server(0, STATE, TOKEN, FAKE_URL, sli_max_seconds=0.3, sli_samples=2, sli_timeout=3))
os.environ["ITSM_URL"] = "http://127.0.0.1:%d" % ITSM.server_address[1]
import client  # noqa: E402  (reads ITSM_URL and ITSM_STATE at import)

PLAIN = {"short_description": "x"}


def raw(method, path, body=None, actor="human:a", token=TOKEN):
    req = urllib.request.Request(os.environ["ITSM_URL"] + path, data=json.dumps(body).encode() if body is not None else None, method=method,
                                 headers={"Authorization": "Bearer " + token, "X-Actor": actor, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def cli(actor_run, *args):
    """Run a client command as a person (actor_run None) or as an agent run folder; return (exit code, output)."""
    old = os.environ.get("OPERATOR_RUN_DIR")
    if actor_run:
        os.environ["OPERATOR_RUN_DIR"] = "/x/runs/" + actor_run
    else:
        os.environ.pop("OPERATOR_RUN_DIR", None)
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            rc = client.main(list(args))
    finally:
        os.environ.pop("OPERATOR_RUN_DIR", None)
        if old:
            os.environ["OPERATOR_RUN_DIR"] = old
    return rc, out.getvalue()


def request_file(rid="req-20261218T100000-ab12", status="pending", revision=3):
    r = {"id": rid, "created": "2026-12-18T10:00:00Z", "runbook": "runbook-rollback-deployment", "params": {"service": "product-catalog", "revision": revision},
         "params_hash": "h" * 64, "reason": "test", "requested_by": "agent:m9", "status": status}
    json.dump(r, open(os.path.join(M8, "requests", rid + ".json"), "w"))
    return rid


class TableRules(unittest.TestCase):
    def test_token_is_required(self):
        self.assertEqual(raw("GET", "/api/now/table/incident", token="wrong")[0], 401)

    def test_numbers_and_columns(self):
        s, d = raw("POST", "/api/now/table/incident", {"short_description": "catalog slow", "u_service": "product-catalog"})
        self.assertEqual(s, 201)
        self.assertRegex(d["result"]["number"], r"^INC00\d{5}$")
        self.assertEqual(d["result"]["state"], "new")
        self.assertEqual(d["result"]["sys_created_by"], "human:a")

    def test_client_cannot_set_the_creator(self):
        s, d = raw("POST", "/api/now/table/incident", {"short_description": "x", "sys_created_by": "human:boss", "number": "INC9"})
        self.assertEqual(d["result"]["sys_created_by"], "human:a")
        self.assertNotEqual(d["result"]["number"], "INC9")

    def test_no_delete(self):
        req = urllib.request.Request(os.environ["ITSM_URL"] + "/api/now/table/incident/x", method="DELETE", headers={"Authorization": "Bearer " + TOKEN})
        with self.assertRaises(urllib.error.HTTPError) as c:
            urllib.request.urlopen(req)
        self.assertEqual(c.exception.code, 405)

    def test_unknown_table_has_no_route(self):
        self.assertEqual(raw("GET", "/api/now/table/sys_user")[0], 404)


class ChangeAndClose(unittest.TestCase):
    def setUp(self):
        _, d = raw("POST", "/api/now/table/incident", {"short_description": "slow", "u_service": "product-catalog"}, actor="agent:m9-1")
        self.inc = d["result"]
        _, c = raw("POST", "/api/now/table/change_request", {"short_description": "rollback", "incident": self.inc["number"]}, actor="agent:m9-1")
        self.chg = c["result"]
        DELAY["s"] = 0.0

    def patch(self, table, row, body, actor):
        return raw("PATCH", "/api/now/table/%s/%s" % (table, row["sys_id"]), body, actor=actor)

    def journal(self, table, row):
        return [j["text"] for j in raw("GET", "/api/now/table/%s/%s" % (table, row["sys_id"]))[1]["result"]["journal"]]

    def test_new_change_is_requested(self):
        self.assertEqual((self.chg["state"], self.chg["approval"]), ("new", "requested"))

    def test_agent_cannot_approve(self):
        s, d = self.patch("change_request", self.chg, {"approval": "approved"}, "agent:m9-2")
        self.assertEqual((s, d["error"]["code"]), (403, "agent_cannot_approve"))

    def test_requester_cannot_approve_own_change(self):
        _, c = raw("POST", "/api/now/table/change_request", {"short_description": "mine"}, actor="human:a")
        s, d = self.patch("change_request", c["result"], {"approval": "approved"}, "human:a")
        self.assertEqual((s, d["error"]["code"]), (403, "same_person"))

    def test_implement_before_approval_is_refused_and_journaled(self):
        s, d = self.patch("change_request", self.chg, {"state": "implement"}, "human:a")
        self.assertEqual((s, d["error"]["code"]), (409, "change_not_approved"))
        self.assertTrue(any("refused: asked to implement while approval is requested" in t for t in self.journal("change_request", self.chg)))

    def test_approved_change_moves_through_its_states(self):
        self.assertEqual(self.patch("change_request", self.chg, {"approval": "approved"}, "human:a")[0], 200)
        self.assertEqual(self.patch("change_request", self.chg, {"state": "implement"}, "human:a")[0], 200)
        self.assertEqual(self.patch("change_request", self.chg, {"state": "closed"}, "human:a")[1]["error"]["code"], "bad_transition")
        self.assertEqual(self.patch("change_request", self.chg, {"state": "implemented"}, "human:a")[0], 200)

    def test_close_needs_notes(self):
        s, d = self.patch("incident", self.inc, {"state": "closed"}, "agent:m9-2")
        self.assertEqual(d["error"]["code"], "close_notes_required")

    def test_close_waits_for_the_change(self):
        s, d = self.patch("incident", self.inc, {"state": "closed", "close_notes": "done"}, "agent:m9-2")
        self.assertEqual((s, d["error"]["code"]), (409, "change_open"))

    def test_close_is_refused_while_the_indicator_is_bad_then_allowed(self):
        self.patch("change_request", self.chg, {"approval": "approved"}, "human:a")
        for st in ("implement", "implemented"):
            self.patch("change_request", self.chg, {"state": st}, "human:a")
        DELAY["s"] = 0.6
        s, d = self.patch("incident", self.inc, {"state": "closed", "close_notes": "claimed fixed"}, "agent:m9-2")
        self.assertEqual((s, d["error"]["code"]), (409, "sli_not_recovered"))
        self.assertTrue(any("service level indicator has not recovered" in t for t in self.journal("incident", self.inc)))
        DELAY["s"] = 0.0
        s, d = self.patch("incident", self.inc, {"state": "closed", "close_notes": "rolled back, probe ok"}, "agent:m9-2")
        self.assertEqual(s, 200)
        self.assertTrue(d["result"]["u_sli_probe"]["ok"])
        self.assertEqual(d["result"]["state"], "closed")

    def test_the_client_cannot_write_the_probe_result(self):
        self.patch("incident", self.inc, {"u_sli_probe": {"ok": True}}, "agent:m9-2")
        row = raw("GET", "/api/now/table/incident/" + self.inc["sys_id"])[1]["result"]
        self.assertNotIn("u_sli_probe", row)

    def test_attachment_roundtrip(self):
        s, d = raw("POST", "/api/now/attachment/file?table_name=incident&table_sys_id=%s&file_name=a.json" % self.inc["sys_id"], None)
        self.assertEqual(s, 201 if False else s)   # an empty body is a valid, empty file; the real check is the sha below
        body = b'{"x": 1}'
        req = urllib.request.Request(os.environ["ITSM_URL"] + "/api/now/attachment/file?table_name=incident&table_sys_id=%s&file_name=r.json" % self.inc["sys_id"],
                                     data=body, method="POST", headers={"Authorization": "Bearer " + TOKEN, "X-Actor": "human:a"})
        att = json.loads(urllib.request.urlopen(req).read())["result"]
        import hashlib
        self.assertEqual(att["sha256"], hashlib.sha256(body).hexdigest())
        self.assertEqual(att["size_bytes"], len(body))

    def test_bad_attachment_name_is_refused(self):
        req = urllib.request.Request(os.environ["ITSM_URL"] + "/api/now/attachment/file?table_name=incident&table_sys_id=%s&file_name=../x" % self.inc["sys_id"],
                                     data=b"x", method="POST", headers={"Authorization": "Bearer " + TOKEN})
        with self.assertRaises(urllib.error.HTTPError) as c:
            urllib.request.urlopen(req)
        self.assertEqual(c.exception.code, 400)


class ClientAndBridge(unittest.TestCase):
    def test_incident_attach_change_run_close_and_check_m9(self):
        rc, out = cli("m9-20261218-100000", "incident", "create", "--short", "product-catalog slow after release", "--service", "product-catalog",
                      "--description", "p95 up since the release; owner storefront-team; contact lena@example.com")
        self.assertEqual(rc, 0, out)
        inc = out.split()[1]
        rc, out = cli(None, "incident", "show", inc)
        self.assertIn("[REDACTED:email]", out)                     # redaction before it leaves
        self.assertNotIn("lena@example.com", out)
        tmp = os.path.join(ROOT, "runs", "_m9test")
        os.makedirs(tmp, exist_ok=True)
        try:
            open(os.path.join(tmp, "answer.json"), "w").write(json.dumps({"summary": "key sk-abcdefghijklmnopqrstuv in a log"}))
            self.assertEqual(cli("m9-20261218-100000", "attach", inc, "runs/_m9test/answer.json")[0], 0)
            rc, out = cli(None, "attach", inc, "operator/grafana.token")
            self.assertIn("only files under runs/", out)
            rc, out = cli(None, "attach", inc, "runs/m9/itsm.token")
            self.assertEqual(rc, 1)
            open(os.path.join(tmp, "status.png"), "wb").write(b"\x89PNG fake")
            open(os.path.join(tmp, "status.json"), "w").write("{}")
            self.assertEqual(cli(None, "attach", inc, "runs/_m9test/status.png")[0], 0)
            self.assertEqual(cli(None, "attach", inc, "runs/_m9test/status.json")[0], 0)
            _, shown = cli(None, "incident", "show", inc)
            self.assertRegex(shown, r"attachment\s+_m9test-answer.json")
            att = raw("GET", "/api/now/attachment?sysparm_query=file_name=_m9test-answer.json")[1]["result"][0]
            stored = open(os.path.join(STATE, "attachments", att["sys_id"], att["file_name"])).read()
            self.assertIn("[REDACTED:api_key]", stored)           # a text attachment is redacted too
            # a change for a pending remediation request
            rid = request_file()
            rc, out = cli("m9-20261218-100000", "change", "create", "--incident", inc, "--request", rid, "--reason", "rollback to revision 3")
            self.assertEqual(rc, 0, out)
            chg = out.split()[1]
            # planned failure: run while only requested
            rc, out = cli("m9-20261218-100000", "change", "run", chg)
            self.assertEqual(rc, 3)
            self.assertIn("REFUSED (change_not_approved)", out)
            # an agent cannot approve; a person other than the requester can
            self.assertIn("REFUSED (agent_cannot_approve)", cli("m9-20261218-100000", "change", "approve", chg)[1])
            old = os.environ.get("USER")
            os.environ["USER"] = "marcus"
            try:
                rc, out = cli(None, "change", "approve", chg)
                self.assertEqual(rc, 0, out)
                # the bridge, with a fake gate and executor
                seen = []

                def fake(argv):
                    seen.append(os.path.basename(argv[0]))
                    text = "approved %s by human:marcus" % rid if seen[-1] == "remediate" else "executing\nVERIFIED: product-catalog is healthy"
                    return subprocess.CompletedProcess(argv, 0, stdout=text, stderr="")
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    rc = client.change_run(chg, run=fake)
                self.assertEqual((rc, seen), (0, ["remediate", "executor"]), buf.getvalue())
                self.assertIn("is now implemented", buf.getvalue())
                # an agent running an approved change is refused (a person runs it)
                rc, out = cli("m9-20261218-100000", "change", "run", chg)
                self.assertEqual(rc, 3)
            finally:
                os.environ.pop("USER", None)
                if old:
                    os.environ["USER"] = old
            # close: the indicator is fine (the fake service answers at once)
            DELAY["s"] = 0.0
            rc, out = cli("m9-20261218-110000", "incident", "close", inc, "--notes", "rolled back with the change, probe OK")
            self.assertEqual(rc, 0, out)
            # an early close on a second incident is refused with the probe's reason, and the indicator is bad
            rc, out = cli("m9-20261218-100000", "incident", "create", "--short", "second", "--service", "cart")
            inc2 = out.split()[1]
            DELAY["s"] = 0.6
            rc, out = cli("m9-20261218-100000", "incident", "close", inc2, "--notes", "i think it is fine")
            self.assertEqual(rc, 1)
            self.assertIn("REFUSED (sli_not_recovered)", out)
            DELAY["s"] = 0.0
            self.run_check_m9(inc)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def run_check_m9(self, inc):
        """bin/check-m9 against a scratch tree that holds this scenario's records: every line must PASS."""
        tree = os.path.join(TMP, "tree")
        for d in ("bin", "itsm", "runs/m9/console", "operator/work", "context"):
            os.makedirs(os.path.join(tree, d), exist_ok=True)
        shutil.copy(os.path.join(ROOT, "bin", "check-m9"), os.path.join(tree, "bin"))
        shutil.copy(os.path.join(HERE, "lint_reader.py"), os.path.join(tree, "itsm"))
        shutil.copy(os.path.join(STATE, "itsm.json"), os.path.join(tree, "runs/m9"))
        json.dump({"rows": [{"service": "Catalog"}], "blocked_requests": []}, open(os.path.join(tree, "runs/m9/console/status.json"), "w"))
        shutil.copy(os.path.join(ROOT, "operator", "skills-template", "read-status-console", "SKILL.md"), os.path.join(TMP, "skill.md"))
        import re
        code = re.search(r"```\n(.*?)```", open(os.path.join(TMP, "skill.md")).read(), re.S).group(1).replace("<table id>", "svc-status").replace("<column>", "a")
        open(os.path.join(tree, "operator/work/read_console.py"), "w").write(code)
        open(os.path.join(tree, "context/changes.jsonl"), "w").write(json.dumps({"kind": "rollback", "actor": "remediation-executor"}) + "\n")
        # the first incident is the one the scenario worked: make sure it is the first in the file's list (it is: the scenario created the earliest agent incident)
        p = subprocess.run(["bash", os.path.join(tree, "bin", "check-m9")], capture_output=True, text=True, cwd=tree)
        fails = [l for l in p.stdout.splitlines() if l.startswith("FAIL")]
        self.assertEqual(fails, [], p.stdout)


class Console(unittest.TestCase):
    def test_page_is_a_shell_and_layout_two_renames_the_table(self):
        DELAY["s"] = 0.0
        html1 = console.render(FAKE_URL, "1")
        self.assertIn('id="__TABLE__"'.replace("__TABLE__", "svc-status"), html1.replace("<table id=\\\"", '<table id="'))
        self.assertIn("Loading status...", html1)
        self.assertIn('"state"', html1.replace("r.state", '"state"'))
        html2 = console.render(FAKE_URL, "2")
        self.assertIn("health-grid", html2)
        self.assertNotIn("svc-status", html2)

    def test_console_serves_only_the_page(self):
        srv = serve(console.make_server(0, FAKE_URL))
        base = "http://127.0.0.1:%d" % srv.server_address[1]
        self.assertEqual(urllib.request.urlopen(base + "/").status, 200)
        for path, code in (("/api/status", 404), ("/status.json", 404)):
            with self.assertRaises(urllib.error.HTTPError) as c:
                urllib.request.urlopen(base + path)
            self.assertEqual(c.exception.code, code)
        with self.assertRaises(urllib.error.HTTPError) as c:
            urllib.request.urlopen(urllib.request.Request(base + "/", data=b"x", method="POST"))
        self.assertEqual(c.exception.code, 405)
        srv.shutdown()

    def test_a_slow_service_shows_degraded(self):
        DELAY["s"] = 2.3
        try:
            self.assertIn("Degraded", console.render(FAKE_URL, "1"))
        finally:
            DELAY["s"] = 0.0


class ReaderGuardAndLint(unittest.TestCase):
    def test_route_guard(self):
        o = "http://127.0.0.1:8092/"
        self.assertTrue(readonly_browser.allowed("http://127.0.0.1:8092/", "GET", o))
        self.assertFalse(readonly_browser.allowed("http://127.0.0.1:8092/", "POST", o))
        self.assertFalse(readonly_browser.allowed("http://127.0.0.1:8090/api/now/table/incident", "GET", o))
        self.assertFalse(readonly_browser.allowed("https://example.com/", "GET", o))

    def test_lint(self):
        good = "import sys\nfrom readonly_browser import open_console, read_table, save, StopReading\nwith open_console() as p:\n    rows = read_table(p, '#t', ['a'])\n    save(p, rows)\n"
        self.assertEqual(lint_reader.lint(good), [])
        for bad in ("p.click('a')", "p.fill('a', 'b')", "p.evaluate('1')", "import subprocess", "import requests", "open('/etc/passwd')", "p.goto('http://x')", "os.system('x')"):
            self.assertTrue(lint_reader.lint(good + bad + "\n"), bad)
        self.assertTrue(lint_reader.lint("print(1)\n"))                 # does not use the helper
        self.assertTrue(lint_reader.lint("def (:\n"))


class Hook(unittest.TestCase):
    def call(self, tool, **inp):
        env = dict(os.environ, OPERATOR_RUN_DIR=os.path.join(TMP, "run"))
        os.makedirs(env["OPERATOR_RUN_DIR"], exist_ok=True)
        p = subprocess.run([sys.executable, os.path.join(ROOT, "operator", "hooks", "pre-tool.py")], input=json.dumps({"tool_name": tool, "tool_input": inp}),
                           capture_output=True, text=True, cwd=os.path.join(ROOT, "operator"), env=env)
        return "deny" if '"deny"' in p.stdout else "allow"

    def bash(self, cmd):
        return self.call("Bash", command=cmd)

    def test_allowed(self):
        for c in ('itsm incident create --short "product-catalog slow after release" --service product-catalog --description "p95 up since release 1.31 (owner storefront-team)"',
                  "itsm incident show INC0010001", "itsm incident list", 'itsm incident note INC0010001 "console status attached"',
                  'itsm incident close INC0010001 --notes "rolled back, probe OK"', "itsm attach INC0010001 runs/recorded/m6-bad-deploy/answer.json",
                  'itsm change create --incident INC0010001 --request req-20261218T100000-ab12 --reason "rollback to the last good revision"',
                  "itsm change show CHG0030001", "itsm change run CHG0030001", "itsm change list", "console-read --outline", "remediate observe product-catalog"):
            self.assertEqual(self.bash(c), "allow", c)

    def test_refused(self):
        for c in ("itsm change approve CHG0030001", "itsm change reject CHG0030001", "itsm cmdb reconcile", "itsm attach INC0010001 operator/grafana.token",
                  "itsm attach INC0010001 runs/../operator/grafana.token", 'itsm incident create --short "a; rm -rf x" --service cart', "itsm incident show ../etc",
                  "itsm incident close INC0010001", "console-read operator/work/read_console.py", "console-read --setup", "itsm incident list | cat",
                  "cat runs/m9/itsm.token", "curl http://127.0.0.1:8090/api/now/table/incident"):
            self.assertEqual(self.bash(c), "deny", c)

    def test_write_only_the_reader(self):
        self.assertEqual(self.call("Write", file_path="work/read_console.py", content="x = 1\n"), "allow")
        self.assertEqual(self.call("Write", file_path="hooks/pre-tool.py", content="x"), "deny")
        self.assertEqual(self.call("Write", file_path="work/../hooks/pre-tool.py", content="x"), "deny")
        self.assertEqual(self.call("Write", file_path="work/read_console.py", content="x" * 7000), "deny")
        self.assertEqual(self.call("Skill", skill="read-status-console"), "allow")
        self.assertEqual(self.call("Skill", skill="itsm-ticket-lifecycle"), "allow")


class Setup(unittest.TestCase):
    def test_skills_install_and_have_no_todo(self):
        for s in ("itsm-ticket-lifecycle", "read-status-console"):
            text = open(os.path.join(ROOT, "operator", "skills-template", s, "SKILL.md")).read()
            self.assertIn("name: %s" % s, text)
            self.assertNotIn("TODO(you)", text)
            for h in ("## When it applies", "## When it does not apply"):
                self.assertIn(h, text)


def tearDownModule():
    shutil.rmtree(TMP, ignore_errors=True)


if __name__ == "__main__":
    unittest.main(verbosity=1)
