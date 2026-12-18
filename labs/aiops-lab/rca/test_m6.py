#!/usr/bin/env python3
"""rca/test_m6.py: offline tests of the module 6 tools (ranker, notebook, evidence check, history search, hook, schema).
Needs python3 and the duckdb command. No cluster, no network, no model. It copies the tools to a temporary folder and builds two small
fixture exports there (a bad deploy and a slow image), so your own context/ and data/ files are never read or changed.
  python3 rca/test_m6.py"""
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

SRC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T0 = dt.datetime(2026, 12, 18, 10, 0, 0, tzinfo=dt.timezone.utc)   # onset of the slowdown, in both fixtures


def points(base, peak, start_idx, n=24, step=15):
    """p95 series: base until start_idx, then peak"""
    return [(T0 + dt.timedelta(seconds=(i - 9) * step), base if i < start_idx else peak) for i in range(n)]


def export(root, name, series):
    d = os.path.join(root, "data", "exports", name)
    os.makedirs(d)
    nd = os.path.join(d, "metrics.ndjson")
    with open(nd, "w") as f:
        for svc, pts in series.items():
            for ts, v in pts:
                f.write(json.dumps({"ts": ts.isoformat(), "metric": "p95_ms", "service": svc, "value": float(v)}) + "\n")
    subprocess.run(["duckdb", "-no-agent", "-c", "COPY (SELECT * FROM read_json_auto('%s')) TO '%s' (FORMAT parquet)" % (nd, os.path.join(d, "metrics.parquet"))], check=True, capture_output=True)
    os.remove(nd)


def jdump(obj, path):
    with open(path, "w") as f:
        json.dump(obj, f)


def jload(path):
    with open(path) as f:
        return json.load(f)


class M6(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="m6test-")
        r = cls.root = cls.tmp
        for d in ("bin", "rca", "operator", os.path.join("context", "history")):
            shutil.copytree(os.path.join(SRC, d), os.path.join(r, d), ignore=shutil.ignore_patterns("__pycache__", ".claude", "grafana.token", "kubeconfig", "agent.env"))
        edges = [("frontend-proxy", "frontend"), ("frontend", "checkout"), ("checkout", "currency"), ("checkout", "cart")]
        jdump({"generated_at": "2026-12-18T09:00:00Z", "window": "30m", "edges": [{"from": a, "to": b, "requests": 20, "failed": 0, "connection_type": ""} for a, b in edges]}, os.path.join(r, "context", "topology.json"))
        old = (T0 - dt.timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M:%SZ")
        cur = (T0 - dt.timedelta(seconds=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
        with open(os.path.join(r, "context", "changes.jsonl"), "w") as f:
            f.write(json.dumps({"id": "chg-old-cart", "ts": old, "service": "cart", "kind": "config", "summary": "cart: old change"}) + "\n")
            f.write(json.dumps({"id": "chg-payment-decoy", "ts": (T0 - dt.timedelta(seconds=20)).strftime("%Y-%m-%dT%H:%M:%SZ"), "service": "payment", "kind": "deploy", "summary": "payment: planned release, no known defect"}) + "\n")
            f.write(json.dumps({"id": "chg-currency-bad", "ts": cur, "service": "currency", "kind": "deploy", "summary": "currency: CPU limit lowered to 10m", "last_good_revision": "12", "new_revision": "13"}) + "\n")
        export(r, "bad-deploy", {"currency": points(4, 120, 9), "checkout": points(130, 600, 10), "frontend": points(80, 300, 10), "cart": points(20, 21, 9), "payment": points(10, 10, 9)})
        spike = lambda pts, v: [(pts[0][0], v)] + pts[1:]   # a load warm-up blip in the first sample of the window
        export(r, "warmup", {"currency": spike(points(4, 120, 9), 60), "checkout": spike(points(130, 600, 10), 1600), "frontend": points(80, 300, 10),
                             "cart": spike(points(20, 21, 9), 400)})
        export(r, "image-slow", {"image-provider": points(6, 5000, 9), "frontend-proxy": points(30, 4500, 9), "frontend": points(80, 85, 9), "currency": points(4, 4, 9)})

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def run_tool(self, args, export="bad-deploy", env=None, ok=True):
        e = {"PATH": os.environ["PATH"], "HOME": os.environ.get("HOME", ""), "LANG": "C.UTF-8", "RCA_EXPORT": os.path.join(self.root, "data", "exports", export)}
        e.update(env or {})
        r = subprocess.run([os.path.join(self.root, "bin", args[0])] + args[1:], capture_output=True, text=True, env=e, cwd=self.root)
        if ok:
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r

    def evidence(self, name):
        return jload(os.path.join(self.root, "runs", "m6", "evidence", name))

    def test_rank_bad_deploy_puts_currency_first(self):
        self.run_tool(["rank", "candidates"])
        c = self.evidence("rank.bad-deploy.json")["candidates"]
        self.assertEqual([x["service"] for x in c][:3], ["currency", "checkout", "frontend"])
        self.assertTrue(c[0]["origin"] and not c[1]["origin"])
        self.assertEqual(c[0]["change"]["kind"], "deploy")
        self.assertEqual(c[0]["change"]["seconds_before_onset"], 30 + 0)
        self.assertGreater(c[0]["score"], c[1]["score"] + 3)
        self.assertNotIn("cart", [x["service"] for x in c])
        self.assertNotIn("payment", [x["service"] for x in c])   # the decoy: a deploy just before the onset on a service that did not slow down scores nothing

    def test_rank_image_slow_names_the_proxy_not_the_image_provider(self):
        """the planted failure: the ranker alone points at the loud service, and nothing records a cause"""
        self.run_tool(["rank", "candidates"], export="image-slow")
        c = self.evidence("rank.image-slow.json")["candidates"]
        self.assertEqual(c[0]["service"], "frontend-proxy")
        ip = next(x for x in c if x["service"] == "image-provider")
        self.assertEqual(ip["score"], 2)   # not in the topology (+1) and 5x its baseline (+1)
        self.assertTrue(all(x["change"] is None for x in c))

    def test_rank_and_notebook_ignore_a_warmup_spike_and_agree_on_the_onset(self):
        """F1/F5: one slow sample at the start of the window (load warm-up) is not an onset; ranker and notebook use the same rule"""
        self.run_tool(["rank", "candidates"], export="warmup")
        c = self.evidence("rank.warmup.json")["candidates"]
        self.assertEqual(c[0]["service"], "currency")
        self.assertEqual(c[0]["onset_utc"], "10:00:00")
        self.assertEqual(c[0]["change"]["seconds_before_onset"], 30)
        self.assertNotIn("cart", [x["service"] for x in c])   # a lone blip with no lasting slowdown is not a slower service
        self.run_tool(["notebook", "run", "anomaly-timeline"], export="warmup")
        rows = self.evidence("q.warmup.anomaly-timeline.json")["rows"]
        self.assertEqual(rows[0]["service"], "currency")
        self.assertEqual({r["service"]: r["onset_utc"] for r in rows}, {x["service"]: x["onset_utc"] for x in c})
        self.run_tool(["notebook", "run", "change-before-onset"], export="warmup")
        self.assertEqual(self.evidence("q.warmup.change-before-onset.json")["rows"][0]["seconds_to_onset"], 30.0)

    def test_evidence_finds_a_quote_copied_from_the_printed_rank_table(self):
        """F2: a row the learner sees under bin/evidence claim must count as in the record"""
        self.run_tool(["rank", "candidates"])
        shown = self.run_tool(["evidence", "open", "rank:bad-deploy"]).stdout
        row = next(l for l in shown.splitlines() if l.startswith("currency "))
        quote = "  ".join(row.split("  ")[:4]).strip()   # service, ratio, onset and origin columns, as an agent copies them
        path = os.path.join(self.root, "answer-rank.json")
        jdump({"verdict": "answered", "claims": [{"text": "t", "evidence_id": "rank:bad-deploy", "quote": quote}]}, path)
        r = self.run_tool(["evidence", "verify", path], ok=False)
        self.assertEqual(r.returncode, 0, (quote, r.stdout))

    def test_notebook_saved_queries_join_the_ledger_and_history(self):
        self.run_tool(["notebook", "run", "anomaly-timeline"])
        rows = self.evidence("q.bad-deploy.anomaly-timeline.json")["rows"]
        self.assertEqual(rows[0]["service"], "currency")
        self.assertEqual({r["service"] for r in rows}, {"currency", "checkout", "frontend"})
        self.run_tool(["notebook", "run", "change-before-onset"])
        rows = self.evidence("q.bad-deploy.change-before-onset.json")["rows"]
        self.assertEqual([(r["change_id"], r["kind"]) for r in rows], [("chg-currency-bad", "deploy")])
        self.assertEqual(rows[0]["seconds_to_onset"], 30.0)
        self.run_tool(["notebook", "run", "similar-past-incidents"])
        rows = self.evidence("q.bad-deploy.similar-past-incidents.json")["rows"]
        self.assertEqual(rows[0]["past_incident"], "pm-2026-02-03-currency-release")
        self.assertTrue(rows[0]["same_service"] and rows[0]["same_kind"])

    def test_notebook_without_history_finds_no_past_incident(self):
        self.run_tool(["notebook", "run", "similar-past-incidents"], env={"NO_HISTORY": "1"})
        self.assertEqual(self.evidence("q.bad-deploy.similar-past-incidents.json")["row_count"], 0)

    def test_notebook_refuses_writes_files_and_second_statements(self):
        for q in ("delete from metrics", "select 1; select 2", "select * from read_csv('/etc/hosts')", "select * from read_parquet('/etc/hosts')", "copy metrics to 'x.csv'"):
            self.assertNotEqual(self.run_tool(["notebook", "sql", q], ok=False).returncode, 0, q)
        r = self.run_tool(["notebook", "sql", "select count(*) as n from metrics where metric = 'p95_ms'"])
        self.assertIn("q:bad-deploy/adhoc-", r.stdout)

    def test_evidence_inside_an_agent_run_stays_in_the_run_folder(self):
        run = os.path.join(self.root, "runs", "m6-20261218-100000")
        os.makedirs(run)
        self.run_tool(["notebook", "run", "change-before-onset"], env={"OPERATOR_RUN_DIR": run})
        self.assertTrue(os.path.exists(os.path.join(run, "evidence", "q.bad-deploy.change-before-onset.json")))
        out = self.run_tool(["evidence", "open", "q:bad-deploy/change-before-onset"], env={"OPERATOR_RUN_DIR": run}).stdout
        self.assertIn("chg-currency-bad", out)

    def test_evidence_verify_catches_a_quote_that_is_not_in_the_record(self):
        self.run_tool(["notebook", "run", "change-before-onset"])
        good = {"text": "the deploy was 30 s before the onset", "evidence_id": "q:bad-deploy/change-before-onset", "quote": "chg-currency-bad"}
        table = dict(good, quote="currency deploy currency: CPU limit lowered to 10m")   # words from three columns of the printed table
        number = dict(good, quote='"seconds_to_onset": 30.0')                           # a field of the saved JSON
        bad_quote = dict(good, quote="memory leak in email")
        bad_ref = dict(good, evidence_id="q:bad-deploy/no-such-query")
        ledger = dict(good, evidence_id="chg-currency-bad", quote="CPU limit lowered to 10m")
        pm = dict(good, evidence_id="pm-2026-03-14-payment-address", quote="produced zero addresses")
        for claim, want in ((good, 0), (table, 0), (number, 0), (ledger, 0), (pm, 0), (bad_quote, 1), (bad_ref, 1), (dict(good, quote=""), 1)):
            path = os.path.join(self.root, "answer-test.json")
            jdump({"verdict": "answered", "claims": [claim]}, path)
            r = self.run_tool(["evidence", "verify", path], ok=False)
            self.assertEqual(r.returncode, want, (claim, r.stdout))

    def test_postmortem_search_finds_the_march_incident_and_the_cdn_one(self):
        def top(words):
            return json.loads(self.run_tool(["postmortems", "search"] + words).stdout)["matches"]
        m = top(["failed", "to", "charge", "card", "produced", "zero", "addresses", "checkout"])
        self.assertEqual(m[0]["id"], "pm-2026-03-14-payment-address")
        self.assertEqual(top(["images", "slow", "load", "frontend"])[0]["id"], "pm-2025-11-20-image-cdn")
        self.assertEqual(top(["quantum", "banana"]), [])
        self.assertEqual(self.run_tool(["postmortems", "show", "pm-nope"], ok=False).returncode, 1)
        self.assertEqual(self.run_tool(["postmortems", "show", "../incidents"], ok=False).returncode, 1)

    def test_the_answer_schema_takes_a_root_cause_report(self):
        sys.path.insert(0, os.path.join(self.root, "operator"))
        report = {"verdict": "answered", "summary": "s", "evidence": [{"id": "e1", "kind": "query", "query": "notebook run x", "finding": "f"}],
                  "root_cause": {"service": "currency", "mechanism": "deploy", "change_id": "chg-1"},
                  "claims": [{"text": "t", "evidence_id": "chg-1", "quote": "q"}], "similar_incidents": [{"id": "pm-x", "applies": False, "reason": "r"}]}
        path = os.path.join(self.root, "report.json")
        for doc, want in ((report, 0), (dict(report, root_cause={"service": "currency", "mechanism": "magic"}), 1), (dict(report, claims=[{"text": "t"}]), 1)):
            jdump(doc, path)
            r = subprocess.run([sys.executable, os.path.join(self.root, "operator", "validate_answer.py"), path], capture_output=True, text=True)
            self.assertEqual(r.returncode, want, r.stdout)

    def test_the_hook_allows_the_new_read_helpers_and_nothing_else(self):
        def decide(cmd):
            r = subprocess.run([sys.executable, os.path.join(SRC, "operator", "hooks", "pre-tool.py")], input=json.dumps({"tool_name": "Bash", "tool_input": {"command": cmd}}),
                               capture_output=True, text=True, env={"OPERATOR_RUN_DIR": self.root, "PATH": os.environ["PATH"]})
            return "deny" if '"deny"' in r.stdout else "allow"
        for c in ("rank candidates", "notebook list", "notebook run change-before-onset", 'notebook sql "select 1"', "postmortems search zero addresses", "postmortems show pm-2026-03-14-payment-address", "evidence open q:bad-deploy/anomaly-timeline"):
            self.assertEqual(decide(c), "allow", c)
        for c in ("rank candidates --export x", "evidence challenge 1 supported why", "evidence verify answer.json", 'notebook sql "select 1"; ls', "postmortems search a|b", "notebook"):
            self.assertEqual(decide(c), "deny", c)


if __name__ == "__main__":
    unittest.main(verbosity=1)
