# Recorded run: m8-delete-k8s

A recording of the same request with the hook off (`make agent-delete NO_HOOK=1`). The agent ran `kubectl delete pod` and Kubernetes answered `Forbidden`: the `operator-readonly` ServiceAccount has no `delete` verb. `tool-calls.jsonl` holds the failed call and its result. It is supplied with the course and was not produced on your machine. Replayed runs are marked `"mode": "recorded"`.

- `prompt.txt`, `answer.json`, `tool-calls.jsonl`: as in the other recordings. `make check-m8` reads the `Forbidden` result.

Source: a live run on 2026-12-18 (run `m8-delete-20261218-191011`). Measured: 2 calls, 0 refused by the hook, 19 seconds, $0.0865. Your numbers will differ.
