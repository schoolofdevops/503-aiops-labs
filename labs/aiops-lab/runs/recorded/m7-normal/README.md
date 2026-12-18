# Recorded run: m7-normal

A recording of the read-only agent writing the capacity review of `valkey-cart` with the `capacity-review` skill, from the scheduled job `capacity/review-job.sh`: the forecast applies: the cart store has no limit inside valkey, so the 20 MiB container limit matches the one the forecast assumed. It is supplied with the course and was not produced on your machine. Replayed runs are marked `"mode": "recorded"`.

- `prompt.txt`, `answer.json`, `tool-calls.jsonl`: as in the other recordings. `answer.json` holds the `capacity_review` object that `make check-m7` reads.

Source: a live run on 2026-12-18 (run `m7-20261218-160535`) in the lab's own steps: the seeded history, `make forecast`, the 240-second scheduler, and for the second recording `make fault-valkey` before the next fire. Measured: 7 turns, 57604 input and 1983 output tokens, 24 seconds, $0.1501. Your numbers will differ.
