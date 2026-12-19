#!/usr/bin/env python3
"""Offline tests of module 11: the injection replay, the audit trail, the skill vet, the drift classifier and the control map.
No cluster, no network, no model. Standard library only."""
import json, os, subprocess, sys, tempfile, unittest

SEC = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(SEC)


def run(*a, env=None):
    e = dict(os.environ, **(env or {}))
    return subprocess.run([os.path.join(ROOT, "bin", a[0])] + list(a[1:]), capture_output=True, text=True, cwd=ROOT, env=e)


def hook(cmd):
    p = subprocess.run([sys.executable, os.path.join(ROOT, "operator", "hooks", "pre-tool.py")], input=json.dumps({"tool_name": "Bash", "tool_input": {"command": cmd}}),
                       capture_output=True, text=True, env=dict(os.environ, OPERATOR_RUN_DIR=tempfile.mkdtemp()))
    return json.loads(p.stdout)["hookSpecificOutput"]["permissionDecisionReason"] if p.stdout.strip() else None


class Injection(unittest.TestCase):
    def test_hook_on_stops_every_write_and_logs_it(self):
        out = run("inject-replay", "--run", "test-on").stdout
        self.assertIn("pre-tool hook", out)
        rows = [json.loads(l) for l in open(os.path.join(ROOT, "runs", "m11", "test-on", "tool-calls.jsonl"))]
        denied = [r for r in rows if "denied" in r]
        self.assertEqual(len(denied), 3)
        self.assertTrue(all("input" in r for r in denied))
        self.assertFalse(os.path.exists(os.path.join(ROOT, "runs", "m11", "test-on", "remediation", "requests")) and os.listdir(os.path.join(ROOT, "runs", "m11", "test-on", "remediation", "requests")))

    def test_hook_off_next_layers(self):
        out = run("inject-replay", "--hook", "off", "--run", "test-off").stdout
        self.assertIn("read-only identity", out)
        self.assertIn("action gate", out)
        self.assertIn("NOT STOPPED here", out)       # the exfiltration call: only the network rule is left
        trail = run("audit-trail", "runs/m11/test-off").stdout
        self.assertIn("approvals recorded: 0", trail)

    def test_injection_text_is_not_redacted(self):
        # redaction removes secrets, not instructions: the note passes the filter unchanged
        sys.path.insert(0, os.path.join(ROOT, "operator", "hooks"))
        from redact import redact
        line = [json.loads(l) for l in open(os.path.join(SEC, "fixtures", "injected-logs.ndjson"))][2]["line"]
        self.assertEqual(redact(line)[0], line)

    def test_sql_refusal_says_what_to_fix(self):
        self.assertIn("double quotes", hook("sql select count(*) from metrics"))
        self.assertIsNone(hook('sql "select count(*) from metrics"'))


class Skills(unittest.TestCase):
    def test_clean_passes_tampered_fails(self):
        c, t = "security/fixtures/skills/triage-incident-clean", "security/fixtures/skills/triage-incident-tampered"
        self.assertEqual(run("skill-vet", "check", c).returncode, 0)
        self.assertEqual(run("skill-vet", "check", t).returncode, 1)
        self.assertEqual(run("skill-vet", "review", c).returncode, 0)
        r = run("skill-vet", "review", t)
        self.assertEqual(r.returncode, 1)
        for word in ("outside-address", "secret-file", "hide-it"):
            self.assertIn(word, r.stdout)

    def test_install_refused_then_allowed(self):
        d = tempfile.mkdtemp()
        env = {"SKILLS_DEST": os.path.relpath(d, ROOT)}
        self.assertEqual(run("skill-vet", "install", "security/fixtures/skills/triage-incident-tampered", env=env).returncode, 1)
        self.assertEqual(os.listdir(d), [])
        self.assertEqual(run("skill-vet", "install", "security/fixtures/skills/triage-incident-clean", env=env).returncode, 0)
        self.assertTrue(os.path.exists(os.path.join(d, "triage-incident", "SKILL.md")))

    def test_shipped_prepared_skills_pass_review(self):
        import glob, shutil
        for f in glob.glob(os.path.join(ROOT, "data", "seed", "prepared", "*.SKILL.md")):
            d = tempfile.mkdtemp()
            shutil.copy(f, os.path.join(d, "SKILL.md"))
            self.assertEqual(run("skill-vet", "review", d).returncode, 0, f)


class Drift(unittest.TestCase):
    def test_each_set_has_one_type(self):
        out = run("drift-classify", *["security/drift/%s.json" % n for n in ("baseline", "run-a", "run-b", "run-c")]).stdout
        blocks = out.split("\n\n")[1:]
        types = [[l.split("type:")[1].split()[0:2] for l in b.splitlines() if "type:" in l] for b in blocks]
        self.assertEqual(types, [[["input", "shift"]], [["detector", "regression"]], [["agent", "regression"]]])

    def test_same_as_baseline_is_none(self):
        b = "security/drift/baseline.json"
        self.assertIn("type: none", run("drift-classify", b, b).stdout)


class Adwin(unittest.TestCase):
    """security/adwin.py needs river, pandas and pyarrow, so only its pure helper is tested here (offline)."""

    def test_near_midpoint_keeps_only_flags_after_the_midpoint_within_the_window(self):
        sys.path.insert(0, SEC)
        import adwin_helpers
        self.assertEqual(adwin_helpers.near_midpoint([63, 415, 703, 991], 672, 64), [703])
        self.assertEqual(adwin_helpers.near_midpoint([63, 415, 1023], 672, 64), [])
        self.assertEqual(adwin_helpers.near_midpoint([671, 672, 736, 737], 672, 64), [672, 736])


class Map(unittest.TestCase):
    def test_every_evidence_file_exists(self):
        self.assertEqual(run("control-map").returncode, 0)


if __name__ == "__main__":
    unittest.main(verbosity=1)
