# Hosted scheduled run: weekly capacity review on exported data

Run on a timer by a hosted agent service. It has no access to the cluster.

Prompt:

> Read the attached CSV `m7-series.csv` (one row per day: `day`, `memory_peak_mib`, the highest memory of the cart store `valkey-cart`).
> The container limit is 20 MiB. Fit a trend and a weekly pattern, give the days until the series reaches 20 MiB with an earliest and a latest, and say how sure you are.
> Write a capacity review with: the resource, the date, the assumptions, the owner (platform-team) and one next decision with a date.
> State that you could not check the live limit, so the review does not cover a change of limit.

What it cannot do: read `capacity limit`, so it cannot notice a changed limit; read the cluster, so it works only on the files you export.
