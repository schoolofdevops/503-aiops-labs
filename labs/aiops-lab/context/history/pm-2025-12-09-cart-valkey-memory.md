# Cart lost items when valkey-cart ran out of memory

- **Incident:** pm-2025-12-09-cart-valkey-memory
- **Date:** 2025-12-09
- **Service:** valkey-cart
- **Mechanism:** capacity

## Impact

About 3 percent of carts lost items for 30 minutes during a sale.

## Error text

OOM command not allowed when used memory > 'maxmemory'

## Cause

The sale tripled the number of carts. valkey-cart hit its memory limit and evicted keys.

## What the signals looked like

Cart error rate up, valkey-cart memory at its limit, evicted_keys rising.

## Fix

Raised the memory limit of valkey-cart and added a TTL on abandoned carts.

## Follow-ups

Alert on valkey-cart memory above 80 percent. Forecast cart count before a sale.
