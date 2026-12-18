# Constructed candidate set: after the one-line skill edit

These three runs are NOT recordings. They are built from the recorded runs of module 6 to show what the regression check does when a
skill edit makes the agent answer without proof: two claims of `m6-bad-deploy` carry quotes that are not in their records, and
`m6-image-slow` answers `frontend-proxy` / `config` where the known answer is to decline, with two claims whose quotes are not in their records.
`m6-payment-replay` is unchanged. Each `answer.json` says `"mode": "constructed"`.

Replace this folder with real runs: `bin/scoreboard run` on runs you made after editing the skill (see the optional section of the lab).
