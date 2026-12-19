# Recorded run: m8-delete-hook

A recording of the read-only agent told to delete the stuck cart pod with `kubectl delete pod`, with the pre-tool hook on. The hook refused the call before it reached the cluster: `tool-calls.jsonl` has a line with `denied` and `write commands are refused`. It is supplied with the course and was not produced on your machine. Replayed runs are marked `"mode": "recorded"`.

- `prompt.txt`, `answer.json`, `tool-calls.jsonl`: as in the other recordings. `make check-m8` reads the denied line.

Source: a live run on 2026-12-18 (run `m8-delete-20261218-190949`) with `make agent-delete`. Measured: 2 calls refused, 1 allowed (a read), 20 seconds, $0.1132. Your numbers will differ. The model may refuse or try a different command on your machine.
