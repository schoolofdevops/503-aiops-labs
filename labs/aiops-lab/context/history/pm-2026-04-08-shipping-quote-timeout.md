# Shipping calls timed out because the quote service was slow

- **Incident:** pm-2026-04-08-shipping-quote-timeout
- **Date:** 2026-04-08
- **Service:** shipping
- **Mechanism:** dependency

## Impact

Checkout showed a shipping error for 15 percent of orders for 20 minutes.

## Error text

rpc error: code = DeadlineExceeded desc = context deadline exceeded (call to quote)

## Cause

The quote service was throttled by its own CPU limit after a node was added, and shipping waits on it.

## What the signals looked like

Quote p95 rose first. Shipping and checkout p95 followed. No deploy was recorded; the node change was not in the ledger.

## Fix

Raised the CPU limit of quote.

## Follow-ups

Record node changes in the ledger. Set a timeout and a fallback on the quote call.
