# Product images took 8 seconds to load for 40 minutes

- **Incident:** pm-2025-11-20-image-cdn
- **Date:** 2025-11-20
- **Service:** frontend
- **Mechanism:** dependency

## Impact

Product pages were slow to paint. Orders were not affected. Conversion on product pages fell for the 40 minutes.

## Error text

none: images loaded, slowly

## Cause

The shop then served images from a third-party CDN. The CDN provider throttled our account after a traffic spike. The cause sat outside our cluster.

## What the signals looked like

Image requests were slow from every region. Nothing in our cluster changed. The provider's status page showed an incident.

## Fix

The provider raised the limit after a support ticket. We have since moved the images into the cluster; no CDN is in the path today.

## Follow-ups

Move images in-cluster (done). Add an alert on image load time.
