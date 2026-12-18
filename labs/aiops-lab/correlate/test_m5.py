#!/usr/bin/env python3
"""correlate/test_m5.py: offline tests for the module 5 assets. No cluster, no network, no model. Run: python3 correlate/test_m5.py"""
import io
import json
import os
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import burst      # noqa: E402
import correlate  # noqa: E402
import compare    # noqa: E402

FIX = burst.jload(os.path.join(ROOT, "data", "seed", "alert-burst.json"))
TRUTH = burst.jload(os.path.join(ROOT, "data", "seed", "alert-burst.truth.json"))
ENRICH = burst.jload(os.path.join(HERE, "enrich.json"))
SETTINGS = burst.jload(os.path.join(HERE, "correlate.json"))
# the topology the lab builds in module 3: only the edges matter here
EDGES = [{"from": a, "to": b, "requests": 10} for a, b in [
    ("frontend-proxy", "frontend"), ("frontend", "checkout"), ("frontend", "cart"), ("frontend", "product-catalog"), ("checkout", "cart"),
    ("checkout", "payment"), ("checkout", "currency"), ("checkout", "email"), ("checkout", "shipping"), ("checkout", "product-catalog"),
    ("cart", "valkey-cart"), ("shipping", "quote")]]


def snapshot(rules, silence=("shipping", "quote")):
    rows = []
    for a in burst.build_alerts(FIX, ENRICH, rules):
        l = a["labels"]
        rows.append({"id": "%s/%s/%s" % (l["alertname"], l["service"], l["operation"]), "alertname": l["alertname"], "service": l["service"],
                     "operation": l["operation"], "journey": l["journey"], "kind": l["kind"], "severity": l["severity"],
                     "error": a["annotations"]["error"], "detail": a["annotations"]["detail"], "start_s": a["start_s"], "silenced": l["service"] in silence, "inhibited": False})
    return rows


class Fixture(unittest.TestCase):
    def test_forty_distinct_alerts_and_two_pages(self):
        self.assertEqual(len({(a["alertname"], a["service"], a["operation"]) for a in FIX["alerts"]}), 40)
        naive, tuned = burst.build_alerts(FIX, ENRICH, "naive"), burst.build_alerts(FIX, ENRICH, "burnrate")
        self.assertEqual(sum(a["labels"]["severity"] == "page" for a in naive), 40)
        self.assertEqual(sorted(a["labels"]["journey"] for a in tuned if a["labels"]["severity"] == "page"), ["cart", "checkout"])
        self.assertEqual(len(tuned), 42)

    def test_burn_alert_waits_for_both_windows(self):
        b = {x["journey"]: x["start_s"] for x in burst.burn_alerts(FIX)}
        self.assertTrue(0 <= b["checkout"] <= 120 and 0 <= b["cart"] <= 240, b)


class Correlator(unittest.TestCase):
    def run_with(self, **over):
        s = dict(SETTINGS, **over)
        rows = snapshot("burnrate")
        inc, ung, sil = correlate.correlate(rows, EDGES, s)
        return rows, inc, ung, sil, correlate.score(inc, ung, [r for r in rows if not r["silenced"]], TRUTH)

    def test_broad_rule_merges_the_cart_into_the_payment_incident(self):
        _, inc, _, sil, sc = self.run_with(min_shared_terms=0)
        self.assertEqual(sil, 6)
        self.assertEqual(len(inc), 1)
        self.assertEqual(sc["incidents_missed"], ["cart"])
        self.assertGreater(sc["alerts_wrongly_merged"], 10)

    def test_narrowed_rule_gives_two_incidents_and_no_wrong_merge(self):
        rows, inc, ung, _, sc = self.run_with(min_shared_terms=1)
        self.assertEqual(len(inc), 2, [i["services"] for i in inc])
        self.assertEqual((sc["incidents_missed"], sc["alerts_wrongly_merged"]), ([], 0), sc)
        self.assertEqual(len(ung), 4)
        self.assertEqual(inc[0]["id"], "inc-1")
        self.assertIn("payment", inc[0]["services"])
        self.assertNotIn("cart", inc[0]["services"])
        self.assertIn("cart", inc[1]["services"])

    def test_window_too_short_splits_an_incident(self):
        _, inc, _, _, _ = self.run_with(min_shared_terms=1, window_s=10)
        self.assertGreater(len(inc), 2)

    def test_the_payment_incident_keeps_the_failing_edge(self):
        _, inc, _, _, _ = self.run_with(min_shared_terms=1)
        self.assertIn({"from": "checkout", "to": "payment", "requests": 10}, inc[0]["edges"])


class Plumbing(unittest.TestCase):
    """burst.py against a stub Alertmanager and sink: checks the calls it makes and the files it writes."""
    def test_replay_against_a_stub(self):
        seen = {"posts": [], "silences": []}
        notes = []

        class AM(BaseHTTPRequestHandler):
            def _json(self, body, code=200):
                data = json.dumps(body).encode()
                self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
            def do_GET(self):
                if self.path.startswith("/api/v2/alerts"):
                    last = seen["posts"][-1]
                    return self._json([{"fingerprint": "f%d" % i, "labels": a["labels"], "annotations": a["annotations"],
                                        "status": {"state": "active", "silencedBy": ["s1"] if a["labels"]["service"] in ("shipping", "quote") else [], "inhibitedBy": []}}
                                       for i, a in enumerate(last)])
                if self.path.startswith("/notifications"):
                    return self._json(notes)
                self._json({"ok": True})
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                (seen["silences"] if "silences" in self.path else seen["posts"]).append(body)
                self._json({"silenceID": "s1"})
            def do_DELETE(self):
                self._json({"ok": True})
            def log_message(self, *a): pass

        srv = ThreadingHTTPServer(("127.0.0.1", 0), AM)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        url = "http://127.0.0.1:%d" % srv.server_address[1]
        old = (burst.ROOT, burst.RUNS)
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "data", "seed")); os.makedirs(os.path.join(tmp, "correlate"))
            for f in ("data/seed/alert-burst.json", "correlate/enrich.json"):
                burst.jsave(os.path.join(tmp, f), burst.jload(os.path.join(ROOT, f)))
            burst.ROOT, burst.RUNS = tmp, os.path.join(tmp, "runs", "m5")
            args = type("A", (), dict(rules="burnrate", silence="shipping,quote", stage="", speed=5000.0, settle=0, alertmanager=url, sink=url))()
            buf = io.StringIO()
            with redirect_stdout(buf):
                burst.replay(args)
            ev = burst.jload(os.path.join(tmp, "evals", "m5-noise.json"))["burnrate"]
            snap = burst.jload(os.path.join(burst.RUNS, "latest-alerts.json"))["alerts"]
        burst.ROOT, burst.RUNS = old
        srv.shutdown(); srv.server_close(); srv.server_close()
        self.assertEqual(len(seen["silences"]), 1)
        self.assertEqual(seen["silences"][0]["matchers"][0]["value"], "shipping|quote")
        self.assertEqual(len(seen["posts"][-1]), 42)
        self.assertEqual(ev["alerts_fired"], 42)
        self.assertEqual(ev["alerts_silenced"], 6)
        self.assertEqual(sum(1 for a in snap if a["silenced"]), 6)
        self.assertIn("stage burnrate", buf.getvalue())


class Compare(unittest.TestCase):
    def test_agreement_is_one_for_the_same_grouping_and_lower_for_a_merge(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = compare.RUNS
            compare.RUNS = tmp
            rows = [r for r in snapshot("burnrate") if not r["silenced"]]
            burst.jsave(os.path.join(tmp, "latest-alerts.json"), {"alerts": rows})
            inc, ung, sil = correlate.correlate(rows, EDGES, dict(SETTINGS, min_shared_terms=1))
            burst.jsave(os.path.join(tmp, "incidents.json"), {"incidents": inc})
            m = compare.short_ids(rows)
            burst.jsave(os.path.join(tmp, "group-ids.json"), m)
            rules = compare.rules_partition(m)
            same = [{"name": i["id"], "alert_ids": [m[a] for a in i["alerts"]]} for i in inc]
            merged = [{"name": "all", "alert_ids": [x for g in same for x in g["alert_ids"]]}]
            ids = set(m.values())
            self.assertEqual(compare.agreement(compare.partition(same, ids), rules), 1.0)
            self.assertLess(compare.agreement(compare.partition(merged, ids), rules), 0.9)
            compare.RUNS = old


if __name__ == "__main__":
    unittest.main(verbosity=2)
