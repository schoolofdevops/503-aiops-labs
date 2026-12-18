#!/usr/bin/env python3
"""capacity/chronos_zero_shot.py: module 7, optional. A zero-shot time-series foundation model (Chronos-3) on the same 42 days, and the same time to exhaustion.

Uses the Chronos3Pipeline API of chronos-forecasting 3.x (model card: huggingface.co/amazon/chronos-3-mini). Set CHRONOS_MODEL to change the size
(amazon/chronos-3-tiny, -mini, -small, -base). The first run downloads the model."""
import json
import os

import pandas as pd
import torch
from chronos import Chronos3Pipeline

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CFG = json.load(open(os.path.join(ROOT, "capacity", "capacity.json")))
MODEL = os.environ.get("CHRONOS_MODEL", "amazon/chronos-3-mini")


def first_crossing(path, limit):
    prev = None
    for k, v in enumerate(path, start=1):
        if v >= limit:
            return float(k) if prev is None else (k - 1) + (limit - prev) / (v - prev)
        prev = v
    return None


df = pd.read_parquet(os.path.join(ROOT, "data", "seed", "valkey-memory-daily.parquet")).iloc[: CFG["as_of_day"]]
ctx = pd.DataFrame({"id": "valkey-cart", "timestamp": pd.to_datetime(df["ts"]).dt.tz_localize(None), "target": df["value"].astype("float32")})
pipe = Chronos3Pipeline.from_pretrained(MODEL, device_map="cpu", dtype=torch.float32)
pred = pipe.predict_df(ctx, prediction_length=CFG["horizon_days"], quantile_levels=[0.1, 0.5, 0.9], id_column="id", timestamp_column="timestamp", target="target")
col = lambda q: pred[str(q)].to_numpy()
t = {"point": first_crossing(col(0.5), CFG["limit_mib"]), "earliest": first_crossing(col(0.9), CFG["limit_mib"]), "latest": first_crossing(col(0.1), CFG["limit_mib"])}
print("model %s, zero-shot, 80%% interval from the 10th and 90th percentiles" % MODEL)
print("time to exhaustion %s days (earliest %s, latest %s)" % tuple("none within %d" % CFG["horizon_days"] if v is None else "%.1f" % v for v in (t["point"], t["earliest"], t["latest"])))
print("compare with: evals/m7-forecast.json. Judge it on the backtest, not on this one date.")
