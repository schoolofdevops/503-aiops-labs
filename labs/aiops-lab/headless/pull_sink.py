#!/usr/bin/env python3
"""headless/pull_sink.py: the fallback when the Alertmanager pod cannot reach the host (module 10). Standard library only.
It reads the notifications that the module 5 sink already keeps (localhost:9094, forwarded by make alertmanager) and posts each new one to the
receiver in the webhook format, with the same token. The receiver cannot tell the difference: the dedup key is the set of fingerprints.
  pull_sink.py [--interval 5]"""
import json
import os
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SINK = os.environ.get("SINK", "http://localhost:9094/notifications")
RECEIVER = os.environ.get("RECEIVER", "http://localhost:9095/alertmanager")


def to_webhook(n):
    return {"version": "4", "status": n.get("status") or "firing", "receiver": n.get("receiver"), "groupLabels": n.get("groupLabels", {}),
            "alerts": [{"status": n.get("status") or "firing", "labels": a.get("labels", {}), "fingerprint": a.get("fingerprint")} for a in n.get("alerts", [])]}


def main():
    interval = int(sys.argv[sys.argv.index("--interval") + 1]) if "--interval" in sys.argv else 5
    token = open(os.path.join(ROOT, "runs", "m10", "receiver.token")).read().strip()
    done = 0
    while True:
        try:
            notes = json.load(urllib.request.urlopen(SINK, timeout=5))
            for n in notes[done:]:
                if n.get("receiver") == "oncall":
                    req = urllib.request.Request(RECEIVER, data=json.dumps(to_webhook(n)).encode(), method="POST",
                                                 headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
                    print(urllib.request.urlopen(req, timeout=10).read().decode(), flush=True)
            done = len(notes)
        except OSError as e:
            print("pull: %s" % e, flush=True)
        time.sleep(interval)


if __name__ == "__main__":
    main()
