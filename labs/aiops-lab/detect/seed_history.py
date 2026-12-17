#!/usr/bin/env python3
"""detect/seed_history.py: writes the labelled 14-day history that module 4 scores its detectors on.

  uv run --no-project --with numpy --with "pandas<3" --with pyarrow python detect/seed_history.py

The data is SYNTHETIC. It is generated from a fixed seed so every learner gets the same 1,344 points per series, and the
file is also stored in data/seed/ so nothing has to be generated to do the lab. It is built to contain five situations a
static threshold handles badly, so that you can measure that. A real system's numbers will differ.

Four series, one point every 15 minutes, 14 days from Monday 2026-11-30 00:00 UTC:
  orders_per_min      traffic: a daily cycle, a weekly cycle and a Monday 09:00-11:00 peak (normal)
  checkout_p95_ms     checkout latency: follows traffic, so the Monday peak is normal
  email_memory_mib    email pod memory, in MiB (the chart sets a 100Mi limit)
  currency_p95_ms     currency latency
Events (label = fault means a detector should raise a finding; label = normal means it should not page anyone):
  mondayPeak               normal  both Mondays 09:00-11:00: traffic and latency are high and that is expected
  currencyDeploy           normal  Tue of week 2, 10:00: a harmless deploy, currency latency shifts and then settles
  paymentSlowdown          fault   Wed of week 2, 14:00-15:00: checkout latency far above expected
  emailMemoryLeak          fault   Thu 06:00 to Sat 12:00 of week 2: slow growth that follows order volume, ended by a restart
  orderLatencyDecoupling   fault   Sun of week 2, 11:00-12:30: orders a little lower AND latency a little higher, each small
It also writes data/seed/changes.jsonl: the change ledger entry for the deploy, in the format of context/changes.jsonl."""
import json
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "seed")
START = pd.Timestamp("2026-11-30 00:00:00", tz="UTC")  # a Monday
STEP = pd.Timedelta(minutes=15)
N = 14 * 96


def at(day, hhmm):
    """index of day `day` (0 = first Monday), time hh:mm"""
    h, m = (int(x) for x in hhmm.split(":"))
    return day * 96 + h * 4 + m // 15


def gauss(x, mu, sd):
    return np.exp(-0.5 * ((x - mu) / sd) ** 2)


def ar1(rng, n, phi=0.5):
    e = rng.normal(size=n)
    out = np.zeros(n)
    for i in range(1, n):
        out[i] = phi * out[i - 1] + e[i]
    return out / out.std()


def build(decouple=1.8):
    rng = np.random.default_rng(4)
    t = pd.date_range(START, periods=N, freq="15min")
    hour = np.asarray(t.hour) + np.asarray(t.minute) / 60
    dow = np.asarray(t.dayofweek)

    # traffic: the smooth, noise-free pattern first
    daily = 0.30 + 0.70 * (gauss(hour, 20.0, 3.0) + 0.55 * gauss(hour, 12.5, 2.2))
    weekend = np.where(dow >= 5, 1.12, 1.0)
    monday = np.where(dow == 0, gauss(hour, 10.0, 0.9) * 1.1, 0.0)
    smooth_orders = 55.0 * (daily * weekend + monday)

    # noise shared by traffic and latency, so the two move together (correlation about 0.8)
    c, u1, u2, u3 = (ar1(rng, N) for _ in range(4))
    s_o, s_l = 1.8, 7.0
    orders = smooth_orders + s_o * (0.894 * c + 0.447 * u1)
    latency = 105.0 + 2.6 * smooth_orders + s_l * (0.894 * c + 0.447 * u2)

    memory = 42.0 + 0.03 * smooth_orders + 0.5 * u3
    currency = 38.0 + 0.35 * smooth_orders + 1.5 * ar1(rng, N)

    label = {s: np.array(["normal"] * N, dtype=object) for s in ("orders_per_min", "checkout_p95_ms", "email_memory_mib", "currency_p95_ms")}
    event = {s: np.array([""] * N, dtype=object) for s in label}

    def mark(series, a, b, name, lab):
        label[series][a:b] = lab
        event[series][a:b] = name

    for day in (0, 7):
        for s in ("orders_per_min", "checkout_p95_ms"):
            mark(s, at(day, "09:00"), at(day, "11:00"), "mondayPeak", "normal")

    # the harmless deploy: currency latency jumps for a while, then settles at a new level a little higher than before
    d0 = at(8, "10:00")
    k = np.arange(N) - d0
    shift = np.where(k >= 0, 0.06 + 0.40 * np.exp(-np.clip(k, 0, None) / 24.0), 0.0)  # 24 steps = 6 hours
    currency = currency * (1.0 + shift)
    mark("currency_p95_ms", d0, d0 + 72, "currencyDeploy", "normal")

    # the one labelled real fault: checkout latency far above expected for one hour
    a, b = at(9, "14:00"), at(9, "15:00")
    latency[a:b] += 400.0
    orders[a:b] *= 0.9
    mark("checkout_p95_ms", a, b, "paymentSlowdown", "fault")
    mark("orders_per_min", a, b, "paymentSlowdown", "fault")

    # the slow leak: growth per step follows order volume (each confirmation e-mail is kept in memory), ended by a restart
    a, b = at(10, "06:00"), at(12, "12:00")
    growth = 0.0045 * smooth_orders[a:b]
    memory[a:b] += np.cumsum(growth)
    mark("email_memory_mib", a, b, "emailMemoryLeak", "fault")

    # the joint anomaly: each series is only a little off (about 2 noise sigmas), but in opposite directions
    a, b = at(13, "11:00"), at(13, "12:30")
    orders[a:b] -= decouple * s_o
    latency[a:b] += decouple * s_l
    mark("orders_per_min", a, b, "orderLatencyDecoupling", "fault")
    mark("checkout_p95_ms", a, b, "orderLatencyDecoupling", "fault")

    frames = []
    for name, vals in (("orders_per_min", orders), ("checkout_p95_ms", latency), ("email_memory_mib", memory), ("currency_p95_ms", currency)):
        frames.append(pd.DataFrame({"ts": t, "series": name, "value": np.round(vals, 3), "label": label[name], "event": event[name]}))
    df = pd.concat(frames, ignore_index=True)
    return df, (START + STEP * int(d0))


def main():
    df, deploy_ts = build()
    os.makedirs(OUT, exist_ok=True)
    df.to_parquet(os.path.join(OUT, "metrics-14d.parquet"), index=False)
    entry = {"id": "chg-20261208T100000Z-currency", "ts": deploy_ts.strftime("%Y-%m-%dT%H:%M:%SZ"), "service": "currency", "kind": "deploy",
             "summary": "currency: release 1.14 (a planned release, no known defect)", "command": "kubectl set image deployment/currency currency=currency:1.14 -n shop",
             "last_good_revision": "11", "new_revision": "12", "actor": "marcus"}
    with open(os.path.join(OUT, "changes.jsonl"), "w") as f:
        f.write(json.dumps(entry) + "\n")
    print("wrote %s: %d rows, %d series, %s to %s" % (os.path.relpath(os.path.join(OUT, "metrics-14d.parquet"), ROOT), len(df), df.series.nunique(), df.ts.min(), df.ts.max()))
    print(df.groupby(["series", "label"]).size().to_string())


if __name__ == "__main__":
    sys.exit(main())
