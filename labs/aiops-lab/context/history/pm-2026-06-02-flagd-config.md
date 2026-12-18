# Flag service stopped serving flags after a bad edit to the flag file

- **Incident:** pm-2026-06-02-flagd-config
- **Date:** 2026-06-02
- **Service:** flagd
- **Mechanism:** config

## Impact

Services fell back to default flag values for 12 minutes. No customer impact was found.

## Error text

failed to parse flag configuration: invalid character '}'

## Cause

A hand edit to the flag file left a syntax error. flagd kept the old flags in memory, then dropped them on restart.

## What the signals looked like

Errors in flagd logs only. All other services stayed healthy.

## Fix

Restored the file from version control.

## Follow-ups

Validate the flag file in CI before it is applied.
