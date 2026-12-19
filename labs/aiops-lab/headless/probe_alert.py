#!/usr/bin/env python3
"""headless/probe_alert.py: plays the part of the alert rule in module 10. The lab has no Prometheus ruler, so this process does what one does:
it evaluates a condition every INTERVAL seconds and, while the condition holds, sends the alert to Alertmanager again with a short expiry (endsAt),
the way Prometheus re-sends a firing alert. The condition is the service probe of module 8: bin/remediate observe <service> says NOT OK.

  probe_alert.py run <service> [--interval 15] [--alertmanager http://localhost:9093]   loop until stopped
  probe_alert.py once <service>                                                        one evaluation, one send if it fires
  probe_alert.py payload <service>                                                     print the alert it would send (no network)
Standard library only. The alert name is ServiceProbeFailing, severity page, labels alertname, service, severity, journey."""
import json
import os
import subprocess
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JOURNEY = {"product-catalog": "browse", "cart": "checkout"}


def alert(service, interval):
    now = time.time()
    ts = lambda t: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))
    return [{"labels": {"alertname": "ServiceProbeFailing", "service": service, "severity": "page", "journey": JOURNEY.get(service, "other")},
             "annotations": {"summary": "the probe of %s is NOT OK" % service},
             "startsAt": ts(now), "endsAt": ts(now + 3 * interval)}]


def fires(service):
    p = subprocess.run([os.path.join(ROOT, "bin", "remediate"), "observe", service], cwd=ROOT, capture_output=True, text=True, timeout=60)
    return "NOT OK" in p.stdout


def send(am, body):
    req = urllib.request.Request(am + "/api/v2/alerts", data=json.dumps(body).encode(), method="POST", headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=10).read()


def main(argv):
    if len(argv) < 3 or argv[1] not in ("run", "once", "payload"):
        sys.exit(__doc__)
    cmd, svc = argv[1], argv[2]
    interval = int(argv[argv.index("--interval") + 1]) if "--interval" in argv else 15
    am = argv[argv.index("--alertmanager") + 1] if "--alertmanager" in argv else "http://localhost:9093"
    if cmd == "payload":
        print(json.dumps(alert(svc, interval), indent=2)); return
    while True:
        try:
            if fires(svc):
                send(am, alert(svc, interval)); print("%s ServiceProbeFailing %s: sent" % (time.strftime("%H:%M:%S"), svc), flush=True)
            else:
                print("%s %s: probe OK, no alert" % (time.strftime("%H:%M:%S"), svc), flush=True)
        except Exception as e:           # a dropped port-forward to Alertmanager must not end the watcher: log it, try again next round
            if cmd == "once":
                raise
            print("%s %s: send failed (%s), trying again in %d s" % (time.strftime("%H:%M:%S"), svc, type(e).__name__, interval), flush=True)
        if cmd == "once":
            return
        time.sleep(interval)


if __name__ == "__main__":
    main(sys.argv)
