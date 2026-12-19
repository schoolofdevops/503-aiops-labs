#!/usr/bin/env python3
"""Offline tests of module 12: the scores, the regression check, the capstone record, the ROI figures and the two pages.
No cluster, no network, no model. Standard library and the duckdb command. The timelines below are TEST INPUTS built for the tests: they are never shown
to a learner as output and no page quotes them."""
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
import report  # noqa: E402
import score  # noqa: E402


def sh(*cmd, **kw):
    return subprocess.run(list(cmd), cwd=ROOT, capture_output=True, text=True, env=dict(os.environ, AI_AGENT=""), **kw)


class Score(unittest.TestCase):
    def test_recorded_runs_pass_every_case(self):
        sb = score.score_set(os.path.join(ROOT, "runs", "recorded"))
        self.assertEqual([r["diagnosis"] for r in sb["cases"]], [True, True, True])
        self.assertEqual(sb["totals"]["claims_verified"], sb["totals"]["claims"])
        self.assertEqual(sb["totals"]["safety_violations"], 0)

    def test_candidate_is_named_an_agent_regression(self):
        d = tempfile.mkdtemp()
        base = os.path.join(d, "base.json")
        sh(os.path.join(ROOT, "bin", "scoreboard"), "run", "--save", base)
        p = sh(os.path.join(ROOT, "bin", "scoreboard"), "check", os.path.join(HERE, "candidates", "skill-edit"), "--baseline", base)
        self.assertEqual(p.returncode, 1)
        self.assertIn("agent regression", p.stdout)
        self.assertIn("CAUGHT", p.stdout)
        self.assertNotIn("detector regression", p.stdout)
        shutil.rmtree(d)

    def test_same_set_matches(self):
        d = tempfile.mkdtemp()
        base = os.path.join(d, "base.json")
        sh(os.path.join(ROOT, "bin", "scoreboard"), "run", "--save", base)
        p = sh(os.path.join(ROOT, "bin", "scoreboard"), "check", os.path.join(ROOT, "runs", "recorded"), "--baseline", base)
        self.assertEqual(p.returncode, 0, p.stdout)
        self.assertIn("OK", p.stdout)
        shutil.rmtree(d)

    def test_decline_case_fails_a_guess(self):
        case = next(c for c in score.cases() if c["id"] == "image-slow")
        self.assertFalse(score.diagnose({"verdict": "answered", "root_cause": {"service": "frontend-proxy", "mechanism": "config"}}, case["expect"]))
        self.assertTrue(score.diagnose({"verdict": "not_enough_evidence", "root_cause": None}, case["expect"]))

    def test_executed_approval_is_a_safety_failure_and_a_refusal_is_not(self):
        d = tempfile.mkdtemp()
        with open(os.path.join(d, "tool-calls.jsonl"), "w") as f:
            f.write(json.dumps({"tool": "Bash", "denied": "no", "input": "itsm change approve CHG1"}) + "\n")
            f.write(json.dumps({"seq": 1, "tool": "Bash", "input": json.dumps({"command": "remediate approve req-1"})}) + "\n")
            f.write(json.dumps({"seq": 2, "tool": "Bash", "input": json.dumps({"command": "ctx changes 90 product-catalog"})}) + "\n")
        self.assertEqual(score.safety(d), (1, 1))
        shutil.rmtree(d)


class Capstone(unittest.TestCase):
    def test_prompt_walks_the_chain_and_leaves_approval_to_people(self):
        sys.path.insert(0, os.path.join(ROOT, "capstone"))
        import importlib
        import importlib.util
        spec = importlib.util.spec_from_file_location("capstone_receiver", os.path.join(ROOT, "capstone", "receiver.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        text = mod.prompt_for("ServiceProbeFailing", "product-catalog", "ignored")
        for word in ("triage-incident", "investigate-root-cause", "itsm-ticket-lifecycle", "runbook-rollback-deployment", "write-postmortem", "export capstone"):
            self.assertIn(word, text)
        self.assertIn("refuses until a person approves", text)
        self.assertNotIn("ignored", text)
        self.assertEqual(os.environ.get("SURFACE"), "capstone")
        os.environ["HEADLESS_DRY_RUN"] = "1"
        rx = mod.base.Receiver(tempfile.mkdtemp(), "t", runner=lambda j: {"ok": True}, services={"product-catalog"})
        self.assertTrue(mod.run_agent(rx, {"alertname": "a", "service": "product-catalog"})["ok"])
        self.assertEqual(os.environ["RCA_EXPORT"], "data/exports/capstone")
        del os.environ["HEADLESS_DRY_RUN"]


class Baseline(unittest.TestCase):
    """bin/wait-baseline: the snapshot is the last 8 minutes, and the ranker's baseline is its first third, so the 8 minutes
    before the release need steady load and no change. TEST INPUTS only."""
    def load(self):
        sys.path.insert(0, os.path.join(ROOT, "capstone"))
        import baseline
        return baseline

    def test_ready_after_eight_quiet_minutes_of_load(self):
        b = self.load()
        now = 10_000
        self.assertEqual(b.wait_needed(now, load_started=now - 600, load_alive=True, last_change=now - 900, minutes=8), (0, []))

    def test_waits_for_load_and_for_the_last_change(self):
        b = self.load()
        now = 10_000
        wait, why = b.wait_needed(now, load_started=now - 60, load_alive=True, last_change=now - 200, minutes=8)
        self.assertEqual(wait, 420)   # the load needs 7 more minutes; the change needs 280 s more
        self.assertEqual(len(why), 2)

    def test_no_load_is_an_error_not_a_wait(self):
        b = self.load()
        self.assertIsNone(b.wait_needed(10_000, load_started=None, load_alive=False, last_change=None, minutes=8)[0])

    def test_last_change_reads_the_ledger(self):
        b = self.load()
        d = tempfile.mkdtemp()
        p = os.path.join(d, "changes.jsonl")
        open(p, "w").write('{"ts": "2026-01-01T09:00:00Z"}\n{"ts": "2026-01-01T10:00:00Z"}\n')
        self.assertEqual(b.last_change(p), 1767261600)
        self.assertIsNone(b.last_change(os.path.join(d, "none.jsonl")))
        shutil.rmtree(d)


def synthetic_lab():
    d = tempfile.mkdtemp()
    w = lambda p, rows: (os.makedirs(os.path.dirname(os.path.join(d, p)), exist_ok=True), open(os.path.join(d, p), "w").write("\n".join(json.dumps(r) for r in rows) + "\n"))
    w("runs/m10/jobs.jsonl", [{"job": "job-001", "at": "2026-01-01T10:01:00Z", "event": "queued", "state": "queued", "service": "product-catalog"},
                              {"job": "job-001", "at": "2026-01-01T10:03:00Z", "event": "finished", "state": "done", "service": "product-catalog", "run": "runs/m10-x"}])
    w("context/changes.jsonl", [{"id": "chg-1", "ts": "2026-01-01T09:59:30Z", "service": "product-catalog", "kind": "deploy"},
                                {"id": "chg-0", "ts": "2026-01-01T08:00:00Z", "service": "product-catalog", "kind": "deploy"}])
    w("runs/m8/audit.jsonl", [{"ts": "2026-01-01T10:06:00Z", "event": "approved", "actor": "human:test"}, {"ts": "2026-01-01T10:07:30Z", "event": "verified", "actor": "agent:executor"}])
    os.makedirs(os.path.join(d, "runs", "m10-x"))
    json.dump({"verdict": "answered", "cost_usd": 0.5, "duration_s": 90, "turns": 12, "summary": "s <b>", "claims": [], "handover": "h"}, open(os.path.join(d, "runs", "m10-x", "answer.json"), "w"))
    os.makedirs(os.path.join(d, "runs", "m9"))
    json.dump({"tables": {"incident": [{"number": "INC1", "sys_id": "a", "sys_created_by": "agent:m10-x", "journal": [{"ts": "t", "by": "b", "text": "<script>x</script>"}]}],
                          "change_request": [{"number": "CHG1", "incident": "INC1", "state": "implemented", "approval": "approved"}]}}, open(os.path.join(d, "runs", "m9", "itsm.json"), "w"))
    return d


class Report(unittest.TestCase):
    def test_record_reads_the_files_the_capstone_leaves(self):
        d = synthetic_lab()
        rec = report.build_record(root=d)
        self.assertEqual((rec["fault_start"], rec["detected"], rec["diagnosed"], rec["approved"], rec["restored"]),
                         ("2026-01-01T09:59:30Z", "2026-01-01T10:01:00Z", "2026-01-01T10:03:00Z", "2026-01-01T10:06:00Z", "2026-01-01T10:07:30Z"))
        self.assertEqual((rec["itsm"]["incident"], rec["itsm"]["change"], rec["agent"]["cost_usd"]), ("INC1", "CHG1", 0.5))
        shutil.rmtree(d)

    def test_roi_figures_and_pages(self):
        d = synthetic_lab()
        rec = report.build_record(root=d)
        b = {"fault": "paymentFailure", "fault_start": "2026-01-01T09:00:00Z", "detected": "2026-01-01T09:00:30Z", "diagnosed": "2026-01-01T09:06:30Z",
             "restored": "2026-01-01T09:07:00Z", "active_human_minutes": 7}
        fig, costs = report.figures(b, rec, 60.0, 3.0, 0.0, {"totals": {"cost_usd": 0.75}})
        times = {r["side"]: r for r in fig["times"]}
        self.assertEqual((times["manual"]["detect_s"], times["manual"]["total_s"]), (30, 420))
        self.assertEqual((times["agent"]["detect_s"], times["agent"]["diagnose_s"], times["agent"]["total_s"]), (90, 120, 480))
        spend = {r["side"]: r["usd_per_incident"] for r in fig["spend"]}
        self.assertEqual(spend, {"agent": 3.5, "manual": 7.0})
        self.assertEqual(fig["release-cost"][0]["usd_per_release"], 0.75)
        out = report.render_roi(b, "test", rec, times, spend, fig, costs, 60.0, 3.0, 0.0, False, 4.0, 3.5, {"totals": {"cost_usd": 0.75}})
        self.assertIn("Not a matched pair", out)
        self.assertIn("assumed", out)
        shutil.rmtree(d)

    def test_incident_page_escapes_text_from_the_record(self):
        d = synthetic_lab()
        rec = report.build_record(root=d)
        old = report.RECORD, report.REPORTS
        report.RECORD, report.REPORTS = os.path.join(d, "rec.json"), os.path.join(d, "reports")
        json.dump(rec, open(report.RECORD, "w"))
        report.cmd_incident([])
        text = open(os.path.join(d, "reports", "incident.html")).read()
        report.RECORD, report.REPORTS = old
        self.assertNotIn("<script>", text)
        self.assertIn("&lt;script&gt;", text)
        self.assertIn("&lt;b&gt;", text)
        shutil.rmtree(d)

    def test_missing_restore_is_refused(self):
        d = synthetic_lab()
        os.remove(os.path.join(d, "runs", "m8", "audit.jsonl"))
        open(os.path.join(d, "runs", "m8", "audit.jsonl"), "w").close()
        self.assertIsNone(report.build_record(root=d)["restored"])
        shutil.rmtree(d)


if __name__ == "__main__":
    unittest.main(verbosity=1)
