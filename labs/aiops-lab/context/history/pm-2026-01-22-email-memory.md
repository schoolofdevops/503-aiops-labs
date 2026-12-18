# Email service memory grew until the pod restarted

- **Incident:** pm-2026-01-22-email-memory
- **Date:** 2026-01-22
- **Service:** email
- **Mechanism:** code

## Impact

Order confirmation emails were delayed for two hours. Orders were not affected.

## Error text

none: the pod was restarted by Kubernetes (OOMKilled)

## Cause

A code path kept each confirmation in memory after sending it. Memory grew with every order.

## What the signals looked like

Memory rose slowly and in step with order volume. No change was recorded before it started.

## Fix

Fixed the leak in release 2.3 and restarted the pod.

## Follow-ups

Add a memory trend finding for email. Load test every release for an hour.
