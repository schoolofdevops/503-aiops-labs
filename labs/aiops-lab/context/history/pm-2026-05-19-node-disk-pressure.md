# Pods were evicted when a node ran out of disk

- **Incident:** pm-2026-05-19-node-disk-pressure
- **Date:** 2026-05-19
- **Service:** node
- **Mechanism:** node

## Impact

Six pods restarted, including checkout and cart. Orders failed for four minutes.

## Error text

The node was low on resource: ephemeral-storage

## Cause

Container logs filled the node disk. The kubelet evicted pods.

## What the signals looked like

Kubernetes events showed Evicted on several services at once. Several services failed together with no change in the ledger.

## Fix

Cleaned the logs and added log rotation.

## Follow-ups

Alert on node disk above 80 percent. Set log limits on every container.
