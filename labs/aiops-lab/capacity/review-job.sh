#!/usr/bin/env bash
# capacity/review-job.sh: the job the scheduler runs. Forecast again from the seeded history, ask the agent for the capacity review, write it as Markdown.
# Run from labs/aiops-lab. Needs: make operator-setup, make valkey-forward, make install-capacity-skill.
set -uo pipefail
cd "$(dirname "$0")/.."
make --no-print-directory forecast >/dev/null || { echo "the forecast failed"; exit 1; }
SURFACE=capacity RUN_PREFIX=m7 bin/operator "Write the capacity review for valkey-cart. Use the capacity-review skill."
run=$(ls -dt runs/m7-[0-9]*/ 2>/dev/null | head -1)
[ -n "$run" ] && [ -f "${run}answer.json" ] && bin/capacity render "$run" >/dev/null && echo "review: runs/m7/review-$(basename "$run").md"
