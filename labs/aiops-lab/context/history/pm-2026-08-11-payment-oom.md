# Checkout calls to payment failed while the payment pod was restarting

- **Incident:** pm-2026-08-11-payment-oom
- **Date:** 2026-08-11
- **Service:** payment
- **Mechanism:** capacity

## Impact

Orders failed for six minutes.

## Error text

rpc error: code = Unavailable desc = connection error: connection refused

## Cause

The payment pod ran out of memory and restarted. Checkout got connection refused until it came back.

## What the signals looked like

Payment restarts rose to 3 and its memory was at its limit. Payment showed errors of its own.

## Fix

Raised the memory limit of payment.

## Follow-ups

Alert on payment restarts.
