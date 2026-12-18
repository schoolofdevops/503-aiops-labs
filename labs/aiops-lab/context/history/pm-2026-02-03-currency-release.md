# Currency p95 rose from 4 ms to 90 ms after release 1.12

- **Incident:** pm-2026-02-03-currency-release
- **Date:** 2026-02-03
- **Service:** currency
- **Mechanism:** deploy

## Impact

Checkout p95 rose from 130 ms to 620 ms for 25 minutes. No orders failed. Two customers wrote in about a slow cart page.

## Error text

none: no errors were recorded, only latency

## Cause

Release 1.12 rebuilt the exchange-rate table on every call (a code change). CPU use of currency tripled.

## What the signals looked like

Currency p95 rose first, checkout p95 followed within 20 seconds. The deploy was in the ledger 40 seconds before the rise.

## Fix

Priya rolled currency back to the last good revision recorded in the change ledger. Latency returned to normal in one minute.

## Follow-ups

Add a latency check to the release pipeline for currency. Keep the rate table in memory.
