#!/usr/bin/env python3
"""capacity/test_m7.py: offline tests of module 7. No cluster, no model, no network once uv has the packages. Prints OK when all pass.
  make test-m7"""
import importlib.util
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "capacity"))
sys.path.insert(0, os.path.join(ROOT, "detect"))
import forecast as fc  # noqa: E402
import finding as fnd  # noqa: E402
import seed_valkey as sv  # noqa: E402


def load_capacity():
    # bin/capacity has no .py suffix
    from importlib.machinery import SourceFileLoader
    return SourceFileLoader("capacity_bin", os.path.join(ROOT, "bin", "capacity")).load_module()


class Maths(unittest.TestCase):
    def test_first_crossing_interpolates(self):
        self.assertAlmostEqual(fc.first_crossing([18.0, 19.0, 21.0], 20.0), 2.5)
        self.assertEqual(fc.first_crossing([10.0, 11.0], 20.0), None)
        self.assertEqual(fc.first_crossing([25.0], 20.0), 1.0)

    def test_interval_orders_the_dates(self):
        t = fc.tte([15, 16, 17, 18, 19, 20, 21], [14, 14.5, 15, 15.5, 16, 16.5, 17], [16, 18, 20, 22, 24, 26, 28], 20)
        self.assertLess(t["earliest"], t["point"])
        self.assertIsNone(t["latest"])


class Seed(unittest.TestCase):
    def test_series_ends_on_the_first_day_at_the_limit(self):
        df = sv.build()
        self.assertGreaterEqual(df.value.iloc[-1], 20.0)
        self.assertTrue((df.value.iloc[:-1] < 20.0).all())
        self.assertGreater(len(df), fc.CFG["as_of_day"] + 14)   # room for the backtest and the replay

    def test_the_stored_file_matches_the_generator(self):
        ds, y = fc.history()
        self.assertEqual(len(y), len(sv.build()))


class Pipeline(unittest.TestCase):
    def test_forecast_has_an_interval_that_brackets_the_mean(self):
        ds, y = fc.history()
        mean, lo, hi = fc.fit_forecast(ds[:fc.CFG["as_of_day"]], y[:fc.CFG["as_of_day"]])
        self.assertEqual(len(mean), fc.H)
        self.assertTrue((lo <= mean).all() and (mean <= hi).all())

    def test_the_model_sees_the_limit_before_it_is_reached(self):
        ds, y = fc.history()
        n = fc.CFG["as_of_day"]
        mean, lo, hi = fc.fit_forecast(ds[:n], y[:n])
        t = fc.tte(mean, lo, hi, fc.CFG["limit_mib"])
        actual = len(y) - n   # days after the last observed day until the history ends at the limit
        self.assertLessEqual(t["earliest"], actual + 2)
        self.assertGreaterEqual(t["latest"] or 99, actual - 6)

    def test_the_finding_is_valid_finding_v1(self):
        import pandas as pd
        f = fc.finding(pd.Timestamp("2026-11-24"), {"point": 11.9, "earliest": 9.0, "latest": 15.0}, 17.0, 40, None)
        self.assertEqual(fnd.validate(f), [])
        f["forecast"]["clock"] = "someday"
        self.assertNotEqual(fnd.validate(f), [])


class Review(unittest.TestCase):
    ANSWER = {"verdict": "answered", "summary": "The forecast applies.", "evidence": [{"id": "e1", "kind": "query", "query": "capacity forecast", "finding": "x"}],
              "capacity_review": {"resource": "valkey-cart", "limit_mib_assumed": 20, "limit_mib_now": 20, "forecast_applies": True, "time_to_exhaustion_days": 26.3,
                                  "exhaustion_date": "2026-12-11", "assumptions": ["a", "b", "c"], "owner": "platform-team", "next_decision": "Decide by 2026-12-01 whether to add a TTL."}}

    def validate(self, a):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump(a, f)
        r = subprocess.run([sys.executable, os.path.join(ROOT, "operator", "validate_answer.py"), f.name], capture_output=True, text=True)
        os.unlink(f.name)
        return r.returncode, r.stdout

    def test_schema_accepts_a_review_and_rejects_a_bad_one(self):
        self.assertEqual(self.validate(self.ANSWER)[0], 0)
        bad = json.loads(json.dumps(self.ANSWER)); bad["capacity_review"]["assumptions"] = ["only one"]
        self.assertEqual(self.validate(bad)[0], 1)
        bad = json.loads(json.dumps(self.ANSWER)); del bad["capacity_review"]["owner"]
        self.assertEqual(self.validate(bad)[0], 1)

    def test_render_writes_the_status_line(self):
        cap = load_capacity()
        with tempfile.TemporaryDirectory() as d:
            run = os.path.join(d, "m7-test"); os.makedirs(run)
            a = json.loads(json.dumps(self.ANSWER)); a["capacity_review"].update(forecast_applies=False, limit_mib_now=1.9); del a["capacity_review"]["time_to_exhaustion_days"]
            json.dump(a, open(os.path.join(run, "answer.json"), "w"))
            old = cap.ROOT; cap.ROOT = d
            try:
                self.assertEqual(cap.render(run), 0)
            finally:
                cap.ROOT = old
            text = open(os.path.join(d, "runs", "m7", "review-m7-test.md")).read()
            self.assertIn("no longer applies", text)
            self.assertIn("platform-team", text)

    def test_hook_allows_only_the_two_read_commands(self):
        hook = os.path.join(ROOT, "operator", "hooks", "pre-tool.py")
        def verdict(cmd):
            with tempfile.TemporaryDirectory() as d:
                r = subprocess.run([sys.executable, hook], input=json.dumps({"tool_name": "Bash", "tool_input": {"command": cmd}}), capture_output=True, text=True, env={"OPERATOR_RUN_DIR": d, "PATH": os.environ["PATH"]})
            return "deny" if "deny" in r.stdout else "allow"
        self.assertEqual(verdict("capacity limit"), "allow")
        self.assertEqual(verdict("capacity forecast"), "allow")
        self.assertEqual(verdict("capacity render runs/x"), "deny")
        self.assertEqual(verdict("capacity limit; id"), "deny")


class FakeValkey(unittest.TestCase):
    def serve(self, maxmem, used):
        self.seen = []; self.done = threading.Event()
        srv = socket.socket(); srv.bind(("127.0.0.1", 0)); srv.listen(1); port = srv.getsockname()[1]
        def run():
            c, _ = srv.accept()
            seen = []
            for reply in (b"*2\r\n$9\r\nmaxmemory\r\n$%d\r\n%d\r\n" % (len(str(maxmem)), maxmem), None):
                data = c.recv(4096); seen.append(data)
                if reply is None:
                    body = ("# Memory\r\nused_memory:%d\r\nused_memory_human:x\r\n" % used).encode()
                    reply = b"$%d\r\n%s\r\n" % (len(body), body)
                c.sendall(reply)
            self.seen = seen
            c.close(); srv.close(); self.done.set()
        threading.Thread(target=run, daemon=True).start()
        return port

    def run_limit(self, maxmem, used):
        cap = load_capacity(); port = self.serve(maxmem, used)
        real = socket.create_connection
        socket.create_connection = lambda addr, timeout=None: real(("127.0.0.1", port), timeout=timeout)
        import io, contextlib
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                rc = cap.limit()
        finally:
            socket.create_connection = real
        self.assertTrue(self.done.wait(5), "the fake server did not finish")
        return rc, json.loads(buf.getvalue())

    def test_no_limit_inside_valkey_means_the_container_limit(self):
        rc, out = self.run_limit(0, 2 * 1024 * 1024)
        self.assertEqual((rc, out["effective_limit_mib"], out["used_memory_mib"]), (0, 20.0, 2.0))

    def test_a_low_maxmemory_becomes_the_limit_and_only_two_read_commands_are_sent(self):
        rc, out = self.run_limit(int(1.9 * 1024 * 1024), 2 * 1024 * 1024)
        self.assertEqual((rc, out["effective_limit_mib"]), (0, 1.9))
        sent = b"".join(self.seen).upper()
        self.assertIn(b"CONFIG", sent); self.assertIn(b"INFO", sent)
        for w in (b"SET", b"FLUSH", b"DEL", b"SHUTDOWN"):
            self.assertNotIn(b"\r\n" + w + b"\r\n", sent)


if __name__ == "__main__":
    r = unittest.main(exit=False, verbosity=0)
    print("OK" if r.result.wasSuccessful() else "FAILED")
    sys.exit(0 if r.result.wasSuccessful() else 1)
