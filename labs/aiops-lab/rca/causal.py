#!/usr/bin/env python3
"""rca/causal.py: a small causal model of the shop's latency, fitted with DoWhy, and what it says about two labelled events (module 6, optional and deep dive).

  uv run --python 3.13 --no-project --with dowhy==0.14 --with "pandas<3" --with pyarrow python rca/causal.py [--event paymentSlowdown] [--train-rows 672] [--seed 0]

The graph is written by hand from the topology: checkout calls currency, and orders drive checkout latency (orders_per_min -> checkout_p95_ms,
currency_p95_ms -> checkout_p95_ms). The model learns what normal looks like from the first week of the seeded history (data/seed/metrics-14d.parquet,
synthetic, labelled) and then attributes a labelled anomaly in checkout_p95_ms to the nodes of the graph: gcm.attribute_anomalies, an information-theoretic
score per node (Budhathoki et al., ICML 2022). A node that is not in the graph cannot be named: that is the limit this script is made to show."""
import argparse
import warnings

import networkx as nx
import numpy as np
import pandas as pd
from dowhy import gcm

warnings.filterwarnings("ignore")
p = argparse.ArgumentParser()
p.add_argument("--event", default="paymentSlowdown", choices=["paymentSlowdown", "orderLatencyDecoupling"])
p.add_argument("--train-rows", type=int, default=672, help="how many rows of normal history the model learns from (672 = one week)")
p.add_argument("--seed", type=int, default=0)
a = p.parse_args()

df = pd.read_parquet("data/seed/metrics-14d.parquet")
wide = df.pivot(index="ts", columns="series", values="value")[["orders_per_min", "currency_p95_ms", "checkout_p95_ms"]]
events = df[df.event == a.event].ts.unique()
anomaly = wide.loc[events].median().to_frame().T                    # one row: the median of the event window
normal = wide.iloc[: a.train_rows]
if a.train_rows < 672:                                               # a small slice taken at random from the first week
    normal = wide.iloc[:672].sample(a.train_rows, random_state=a.seed)

graph = nx.DiGraph([("orders_per_min", "checkout_p95_ms"), ("currency_p95_ms", "checkout_p95_ms")])
gcm.util.general.set_random_seed(a.seed)
model = gcm.InvertibleStructuralCausalModel(graph)
gcm.auto.assign_causal_mechanisms(model, normal)
gcm.fit(model, normal)
scores = gcm.attribute_anomalies(model, "checkout_p95_ms", anomaly_samples=anomaly)

print("event %s: %d rows in the window, model learned from %d rows of normal history" % (a.event, len(events), len(normal)))
print("the anomaly (window median)  " + "  ".join("%s %.1f" % (c, anomaly[c].iloc[0]) for c in anomaly.columns))
print("normal (training median)     " + "  ".join("%s %.1f" % (c, normal[c].median()) for c in normal.columns))
print("attribution to the anomaly in checkout_p95_ms (larger = more responsible):")
for node, s in sorted(scores.items(), key=lambda kv: -float(np.mean(kv[1]))):
    print("  %-18s %6.2f" % (node, float(np.mean(s))))
