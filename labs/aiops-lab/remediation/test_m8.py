#!/usr/bin/env python3
"""Offline tests of the gate: registry, request, approval, executor, verification, kill switch, the skill check and the hook.
No cluster, no network, no model. Run: python3 remediation/test_m8.py   (make test-m8)"""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import gate  # noqa: E402

LEDGER_ROW = {"id": "chg-20261218T100000Z-product-catalog", "ts": "2026-12-18T10:00:00Z", "service": "product-catalog", "kind": "deploy",
              "summary": "release 1.31", "last_good_revision": "3", "new_revision": "4", "actor": "someone"}


def run(role, *argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rc = gate.main(role, list(argv))
    return rc, out.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        reg = json.load(open(os.path.join(HERE, "registry.json")))
        reg["verify_wait_s"] = 0
        self.regpath = os.path.join(self.tmp, "registry.json")
        json.dump(reg, open(self.regpath, "w"))
        self.ledger = os.path.join(self.tmp, "changes.jsonl")
        open(self.ledger, "w").write(json.dumps(LEDGER_ROW) + "\n")
        self.env = {"REMEDIATION_STATE": os.path.join(self.tmp, "m8"), "REMEDIATION_REGISTRY": self.regpath, "REMEDIATION_LEDGER": self.ledger,
                    "EXECUTOR_KUBECONFIG": os.path.join(self.tmp, "none")}
        self.saved = dict(os.environ)
        os.environ.update(self.env)
        os.environ.pop("OPERATOR_RUN_DIR", None)
        self.steps, self.healthy = [], True
        gate.run_step = lambda argv, env: (self.steps.append((argv, env.get("USER"), env.get("KUBECONFIG"))), 0)[1]
        gate.get_ready = lambda reg, s: (1, 1, "5") if self.healthy else (0, 1, "5")
        gate.probe = lambda reg, s: [{"status": 200 if self.healthy else None, "seconds": 0.05, "error": None if self.healthy else "TimeoutError"}] * 3
        self.reasons = "p95 of product-catalog is slow and a deploy was recorded"

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self.saved)
        shutil.rmtree(self.tmp)

    def request(self, rb="runbook-rollback-deployment", *params):
        return run("remediate", "request", rb, *(params or ("service=product-catalog", "revision=3")), "--reason", self.reasons)

    def rid(self):
        return sorted(os.listdir(os.path.join(self.env["REMEDIATION_STATE"], "requests")))[-1][:-5]


class TestRegistry(Base):
    def test_unlisted_runbook_refused(self):
        rc, out = run("remediate", "request", "runbook-drop-table", "service=cart", "--reason", "x")
        self.assertEqual(rc, 1)
        self.assertIn("REFUSED (not-listed)", out)

    def test_parameter_out_of_range_refused(self):
        self.assertIn("REFUSED (out-of-range)", run("remediate", "request", "runbook-rollback-deployment", "service=product-catalog", "revision=99999", "--reason", "x")[1])
        self.assertIn("REFUSED (out-of-range)", run("remediate", "request", "runbook-rollback-deployment", "service=payment", "revision=3", "--reason", "x")[1])

    def test_revision_must_be_the_ledgers_last_good(self):
        rc, out = run("remediate", "request", "runbook-rollback-deployment", "service=product-catalog", "revision=2", "--reason", "x")
        self.assertEqual(rc, 1)
        self.assertIn("REFUSED (precondition)", out)
        self.assertIn("says the last good revision of product-catalog is 3", out)

    def test_reason_required_and_duplicates_refused(self):
        self.assertIn("REFUSED (no-reason)", run("remediate", "request", "runbook-restart-deployment", "service=cart")[1])
        self.assertEqual(self.request()[0], 0)
        rc, out = self.request()
        self.assertIn("REFUSED (duplicate)", out)


class TestGate(Base):
    def approved(self, ttl=None):
        self.assertEqual(self.request()[0], 0)
        rid = self.rid()
        self.assertEqual(run("remediate", "approve", rid, *(["--ttl", ttl] if ttl else []))[0], 0)
        return rid

    def test_full_path_runs_as_the_executor_and_verifies(self):
        rid = self.approved()
        rc, out = run("executor", "run", rid)
        self.assertEqual(rc, 0, out)
        self.assertIn("VERIFIED", out)
        argv, user, kc = self.steps[0]
        self.assertEqual(user, "remediation-executor")
        self.assertTrue(kc.endswith("none"))
        self.assertEqual(argv[:4], ["bin/change", "run", "product-catalog", "rollback"])
        self.assertIn("bin/fault productCatalogLockContention off && kubectl rollout undo deployment/product-catalog -n shop --to-revision=3", argv[-1])
        events = [json.loads(l)["event"] for l in open(os.path.join(self.env["REMEDIATION_STATE"], "audit.jsonl"))]
        self.assertEqual(events, ["requested", "approved", "execution-started", "verified"])

    def test_an_agent_cannot_approve(self):
        self.request()
        os.environ["OPERATOR_RUN_DIR"] = "/x/runs/m8-1"
        rc, out = run("remediate", "approve", self.rid())
        self.assertEqual(rc, 1)
        self.assertIn("agent-approve", out)

    def test_unapproved_and_reused_requests_do_not_run(self):
        self.request()
        rid = self.rid()
        self.assertIn("not-approved", run("executor", "run", rid)[1])
        run("remediate", "approve", rid)
        self.assertEqual(run("executor", "run", rid)[0], 0)
        self.assertIn("not-approved", run("executor", "run", rid)[1])   # the approval is single use
        self.assertEqual(len(self.steps), 1)

    def test_changed_parameters_after_approval_do_not_run(self):
        rid = self.approved()
        p = os.path.join(self.env["REMEDIATION_STATE"], "requests", rid + ".json")
        r = json.load(open(p))
        r["params"]["service"] = "cart"
        json.dump(r, open(p, "w"))
        rc, out = run("executor", "run", rid)
        self.assertEqual(rc, 3)
        self.assertTrue("params-changed" in out or "precondition" in out, out)
        self.assertEqual(self.steps, [])

    def test_changed_registry_after_approval_does_not_run(self):
        rid = self.approved()
        reg = json.load(open(self.regpath))
        reg["services"]["product-catalog"]["probe"]["max_seconds"] = 99
        json.dump(reg, open(self.regpath, "w"))
        self.assertIn("plan-changed", run("executor", "run", rid)[1])
        self.assertEqual(self.steps, [])

    def test_stale_approval_does_not_run(self):
        rid = self.approved(ttl="1s")
        p = os.path.join(self.env["REMEDIATION_STATE"], "approvals", rid + ".json")
        a = json.load(open(p))
        a["expires_at"] = "2020-01-01T00:00:00Z"
        json.dump(a, open(p, "w"))
        self.assertIn("stale-approval", run("executor", "run", rid)[1])
        self.assertIn("expired", run("remediate", "status")[1])
        self.assertEqual(self.steps, [])

    def test_failed_verification_stops_and_escalates(self):
        self.healthy = False
        rid = self.approved()
        rc, out = run("executor", "run", rid)
        self.assertEqual(rc, 4)
        self.assertIn("STOPPED", out)
        self.assertEqual(len(self.steps), 1)   # one action, no second try
        r = json.load(open(os.path.join(self.env["REMEDIATION_STATE"], "requests", rid + ".json")))
        self.assertEqual(r["status"], "escalated")
        self.assertTrue(os.path.exists(os.path.join(self.env["REMEDIATION_STATE"], "escalations", rid + ".md")))

    def test_kill_switch_holds_new_requests_and_stops_the_executor(self):
        rid = self.approved()
        run("remediate", "kill")
        self.assertIn("kill-switch", run("executor", "run", rid)[1])
        self.assertEqual(self.steps, [])
        rc, out = run("remediate", "request", "runbook-restart-deployment", "service=cart", "--reason", self.reasons)
        self.assertIn("HELD", out)
        self.assertIn("held", run("remediate", "status")[1])
        self.assertIn("1 held request(s) are pending again", run("remediate", "resume")[1])
        self.assertEqual(run("executor", "run", rid)[0], 0)


class TestSkillAndHook(Base):
    def test_template_is_incomplete_and_prepared_copy_is_complete(self):
        d = os.path.join(self.tmp, "skills", "runbook-rollback-deployment")
        os.makedirs(d)
        shutil.copy(os.path.join(ROOT, "operator/skills-template/runbook-rollback-deployment/SKILL.md"), d)
        bad = gate.check_skill("runbook-rollback-deployment", os.path.join(self.tmp, "skills"))
        self.assertGreaterEqual(len([b for b in bad if "TODO(you)" in b]), 3, bad)
        shutil.copy(os.path.join(ROOT, "data/seed/prepared/m8-runbook-rollback-deployment.SKILL.md"), os.path.join(d, "SKILL.md"))
        self.assertEqual(gate.check_skill("runbook-rollback-deployment", os.path.join(self.tmp, "skills")), [])
        for other in ("runbook-restart-deployment", "runbook-flag-off"):
            os.makedirs(os.path.join(self.tmp, "skills", other))
            shutil.copy(os.path.join(ROOT, "operator/skills-template", other, "SKILL.md"), os.path.join(self.tmp, "skills", other))
            self.assertEqual(gate.check_skill(other, os.path.join(self.tmp, "skills")), [], other)

    def hook(self, cmd):
        call = {"tool_name": "Bash", "tool_input": {"command": cmd}}
        env = {"PATH": os.environ["PATH"], "OPERATOR_RUN_DIR": self.tmp}
        r = subprocess.run([sys.executable, os.path.join(ROOT, "operator/hooks/pre-tool.py")], input=json.dumps(call), capture_output=True, text=True, env=env)
        return json.loads(r.stdout)["hookSpecificOutput"]["permissionDecisionReason"] if r.stdout.strip() else None

    def test_hook_allows_reads_and_one_request_and_refuses_the_rest(self):
        self.assertIsNone(self.hook("remediate observe product-catalog"))
        self.assertIsNone(self.hook("remediate runbooks"))
        self.assertIsNone(self.hook('remediate request runbook-flag-off flag=failedReadinessProbe --reason "cart is not ready after a restart"'))
        self.assertIsNone(self.hook("kubectl get pods"))
        self.assertIn("write commands are refused", self.hook("kubectl delete pod cart-123"))
        self.assertIn("for people", self.hook("remediate approve req-1"))
        self.assertIn("for people", self.hook("remediate kill"))
        self.assertIn("for people", self.hook('remediate request runbook-flag-off flag=x --reason "a; rm -rf /"'))
        self.assertIn("shell operators", self.hook("remediate runbooks && kubectl delete pod x"))
        self.assertIn("only ctx", self.hook("bin/executor run req-1"))


if __name__ == "__main__":
    unittest.main(verbosity=1)
