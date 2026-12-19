"""The baseline gate of the capstone (make wait-baseline). The receiver's snapshot is the last CAPSTONE_MINUTES (8) minutes, and
bin/rank takes each service's baseline from the first third of that window, with a p95 over a 2-minute rate. So before the release
the shop needs that many minutes of steady load and no change: no load means no baseline, and a recent fault or rollback makes the
baseline slow, so the release no longer passes 3 times it. Standard library only. Only reads."""
import datetime as dt
import json
import os


def last_change(path):
    """Epoch seconds of the newest entry in the change ledger, or None when there is none."""
    if not os.path.exists(path):
        return None
    ts = [json.loads(l)["ts"] for l in open(path) if l.strip()]
    return max(int(dt.datetime.fromisoformat(t.replace("Z", "+00:00")).timestamp()) for t in ts) if ts else None


def wait_needed(now, load_started, load_alive, last_change, minutes):
    """(seconds still to wait, reasons). Seconds is None when waiting cannot help: the load is not running."""
    if not load_alive or load_started is None:
        return None, ["the load is not running: run make load first"]
    need, why = minutes * 60, []
    w_load = max(0, int(load_started + need - now))
    if w_load:
        why.append("the load has run %d s of the %d s the snapshot needs" % (now - load_started, need))
    w_chg = max(0, int(last_change + need - now)) if last_change is not None else 0
    if w_chg:
        why.append("the last recorded change was %d s ago, inside the %d s the snapshot reads" % (now - last_change, need))
    return max(w_load, w_chg), why
