# Checkout could not reach payment after its payment address was changed

- **Incident:** pm-2026-03-14-payment-address
- **Date:** 2026-03-14
- **Service:** checkout
- **Mechanism:** config

## Impact

Every order failed for 47 minutes (HTTP 500 on checkout). Payment itself was healthy and showed no errors, only silence: its requests stopped.

## Error text

13 INTERNAL: failed to charge card: could not charge the card: rpc error: code = Unavailable desc = name resolver error: produced zero addresses

## Cause

A config change to checkout set the payment address to a name that does not exist in the cluster. The gRPC name resolver found zero addresses, so checkout never sent a request to payment.

## What the signals looked like

Checkout error rate up, frontend and proxy 500s, payment request rate fell to zero with no errors. The change ledger had no entry, because the edit was made with kubectl edit.

## Fix

Marcus restored the previous value of the payment address in the checkout config and restarted checkout. Orders recovered within two minutes.

## Follow-ups

Record every config change through the ledger. Validate the payment address when checkout starts. Add a page on payment request rate falling to zero.
