# Product catalog ran out of database connections after a scale-out

- **Incident:** pm-2026-07-15-product-catalog-db
- **Date:** 2026-07-15
- **Service:** product-catalog
- **Mechanism:** capacity

## Impact

Product pages returned errors for 9 minutes.

## Error text

pq: sorry, too many clients already

## Cause

Scaling product-catalog from 1 to 3 replicas tripled the connections to the database, above its limit.

## What the signals looked like

Errors began within a minute of the scale change. The change was in the ledger as a planned config change.

## Fix

Scaled product-catalog back to 1 replica and added a connection pooler.

## Follow-ups

Check the connection limit before a scale-out.
