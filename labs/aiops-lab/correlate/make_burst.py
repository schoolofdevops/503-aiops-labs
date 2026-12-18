#!/usr/bin/env python3
"""correlate/make_burst.py: writes the alert burst fixture (module 5). Same seed, same file, every time.

  data/seed/alert-burst.json         40 symptom alerts (what per-service rules fire) and the checkout and cart success series
  data/seed/alert-burst.truth.json   which real incident each alert belongs to. Only the scorer reads this, never the correlator.

The burst is synthetic. It is modelled on one storm: the shop's checkout cannot reach payment (paymentUnreachable),
while the cart fails at the same time for an unrelated reason. Times are seconds from the start of the burst. Standard library only."""
import json
import os
import random

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEED = os.path.join(ROOT, "data", "seed")

PAY_ERR = "failed to charge card: could not charge the card: rpc error: code = Unavailable desc = name resolver error: produced zero addresses"
CART_ERR = "failed to get cart: cart storage cannot be read: valkey-cart:6379 i/o timeout"

# (alertname, service, operation, start_s, error text). Severity and journey are added at replay time.
PAYMENT = [
    ("HighErrorRate", "checkout", "PlaceOrder", 5, PAY_ERR),
    ("SpanErrorsSpike", "checkout", "PlaceOrder", 12, PAY_ERR),
    ("HighLatencyP95", "checkout", "PlaceOrder", 40, ""),
    ("HighLatencyP99", "checkout", "PlaceOrder", 65, ""),
    ("RequestRateDrop", "checkout", "PlaceOrder", 150, ""),
    ("DownstreamErrors", "checkout", "Charge", 20, PAY_ERR),
    ("HighErrorRate", "frontend", "POST /api/checkout", 15, "13 INTERNAL: " + PAY_ERR),
    ("SpanErrorsSpike", "frontend", "POST /api/checkout", 30, "13 INTERNAL: " + PAY_ERR),
    ("HighLatencyP95", "frontend", "POST /api/checkout", 55, ""),
    ("HighLatencyP99", "frontend", "POST /api/checkout", 90, ""),
    ("HighErrorRate", "frontend-proxy", "POST /api/checkout", 25, "upstream returned 500: " + PAY_ERR),
    ("HighLatencyP95", "frontend-proxy", "POST /api/checkout", 70, ""),
    ("RequestRateDrop", "payment", "Charge", 80, "requests to Charge dropped to zero, no errors recorded"),
    ("HighErrorRate", "frontend", "GET /api/orders/confirmation", 100, "13 INTERNAL: " + PAY_ERR),
    ("RequestRateDrop", "frontend", "POST /api/checkout", 120, ""),
    ("SpanErrorsSpike", "frontend-proxy", "POST /api/checkout", 45, "upstream returned 500: " + PAY_ERR),
]
CART = [
    ("HighErrorRate", "cart", "GetCart", 12, CART_ERR),
    ("SpanErrorsSpike", "cart", "GetCart", 20, CART_ERR),
    ("HighLatencyP95", "cart", "GetCart", 35, ""),
    ("HighLatencyP99", "cart", "GetCart", 60, ""),
    ("HighErrorRate", "cart", "AddItem", 25, CART_ERR),
    ("HighLatencyP95", "cart", "AddItem", 50, ""),
    ("HighErrorRate", "frontend", "GET /api/cart", 18, "13 INTERNAL: " + CART_ERR),
    ("SpanErrorsSpike", "frontend", "GET /api/cart", 32, "13 INTERNAL: " + CART_ERR),
    ("HighLatencyP95", "frontend", "GET /api/cart", 58, ""),
    ("HighLatencyP99", "frontend", "GET /api/cart", 85, ""),
    ("HighErrorRate", "frontend-proxy", "GET /api/cart", 28, "upstream returned 500: " + CART_ERR),
    ("HighLatencyP95", "frontend-proxy", "GET /api/cart", 75, ""),
    ("HighErrorRate", "frontend", "POST /api/cart", 40, "13 INTERNAL: " + CART_ERR),
    ("SpanErrorsSpike", "frontend-proxy", "GET /api/cart", 48, "upstream returned 500: " + CART_ERR),
]
# a planned change on shipping: slow while the pods roll. Silenced in the lab, so it counts as suppressed, not as an incident.
MAINT = [
    ("HighLatencyP95", "shipping", "GetQuote", 30, ""),
    ("HighLatencyP99", "shipping", "GetQuote", 45, ""),
    ("HighLatencyP95", "shipping", "ShipOrder", 75, ""),
    ("HighLatencyP99", "shipping", "ShipOrder", 95, ""),
    ("HighLatencyP95", "quote", "GetQuote", 140, ""),
    ("HighLatencyP99", "quote", "GetQuote", 160, ""),
]
# unrelated noise that no rule should merge into either incident
NOISE = [
    ("HighLatencyP95", "product-catalog", "GetProduct", 100, ""),
    ("HighLatencyP95", "currency", "Convert", 130, ""),
    ("HighErrorRate", "email", "send_order_confirmation", 110, "smtp: temporary failure from the mail relay"),
    ("HighLatencyP95", "image-provider", "GET /images", 170, ""),
]
SLO = 0.999
BUCKET_S = 30


def series(rng, bad_from, bad_share, per_bucket):
    """success series: one bucket every 30 s from -3600 s to +600 s. Returns [[t, total, bad], ...]"""
    rows = []
    for t in range(-3600, 600, BUCKET_S):
        total = int(per_bucket * rng.uniform(0.9, 1.1))
        bad = int(total * bad_share) if t >= bad_from else (1 if rng.random() < 0.15 else 0)
        rows.append([t, total, bad])
    return rows


def main():
    rng = random.Random(5)
    alerts, truth = [], {}
    for group, name in ((PAYMENT, "payment"), (CART, "cart"), (MAINT, "maintenance"), (NOISE, "noise")):
        for alertname, service, op, t, err in group:
            a = {"alertname": alertname, "service": service, "operation": op, "start_s": t, "error": err}
            alerts.append(a)
            truth["%s|%s|%s" % (alertname, service, op)] = name
    assert len(alerts) == len(truth) == 40, (len(alerts), len(truth))
    alerts.sort(key=lambda a: (a["start_s"], a["service"], a["alertname"]))
    fixture = {
        "_about": "Synthetic alert burst: 40 symptom alerts from per-service rules, and the success series of the two user journeys. Made by correlate/make_burst.py",
        "duration_s": 600, "slo": SLO, "bucket_s": BUCKET_S,
        "alerts": alerts,
        "sli": {"checkout": {"operation": "POST /api/checkout", "series": series(rng, 0, 0.97, 30)},
                "cart": {"operation": "GET /api/cart", "series": series(rng, 0, 0.45, 150)}},
    }
    os.makedirs(SEED, exist_ok=True)
    json.dump(fixture, open(os.path.join(SEED, "alert-burst.json"), "w"), indent=1)
    json.dump({"_about": "alertname|service|operation -> the real incident (payment, cart) or maintenance / noise. Read only by the scorer.",
               "truth": truth, "burn_truth": {"checkout": "payment", "cart": "cart"}},
              open(os.path.join(SEED, "alert-burst.truth.json"), "w"), indent=1)
    print("wrote data/seed/alert-burst.json (%d alerts) and alert-burst.truth.json" % len(alerts))


if __name__ == "__main__":
    main()
