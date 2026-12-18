# Recorded run: m7-limit-changed

A recording of the read-only agent writing the capacity review of `valkey-cart` with the `capacity-review` skill, from the scheduled job `capacity/review-job.sh`: after `make fault-valkey` (valkeyMemoryPressure) the effective limit is 1.59 MiB, so the review says the forecast no longer applies and gives no days or date. It is supplied with the course and was not produced on your machine. Replayed runs are marked `"mode": "recorded"`.

- `prompt.txt`, `answer.json`, `tool-calls.jsonl`: as in the other recordings. `answer.json` holds the `capacity_review` object that `make check-m7` reads.

Source: a live run on 2026-12-18 (run `m7-20261218-160935`) in the lab's own steps: the seeded history, `make forecast`, the 240-second scheduler, and for the second recording `make fault-valkey` before the next fire. Measured: 7 turns, 59057 input and 1727 output tokens, 20 seconds, $0.1222. Your numbers will differ.
