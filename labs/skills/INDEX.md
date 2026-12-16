# AIOps for Enterprises: apply the course to this repository

Pick the practice that matches the work in front of you. Each one is a playbook an agent can follow.

- [Introduction to AIOps and the Manual Baseline](introduction-to-aiops/PLAYBOOK.md): The shop runs, breaks on demand, and the learner has a recorded manual baseline.
- [Telemetry Pipelines for Logs, Metrics, Traces and Events](telemetry-pipelines/PLAYBOOK.md): The checkout path is visible in all four signals, and a redacted window is exported.
- [Service Topology, Change Data and Agent Tool Choice](topology-changes-tool-choice/PLAYBOOK.md): The agent answers a dependency, ownership and recent-change question, and the learner has compared three tool surfaces.
- [Anomaly Detection with Statistics and Machine Learning](anomaly-detection/PLAYBOOK.md): A detector raises a finding for a real fault, stays quiet on the Monday peak, and starts an agent run.
- [Alert Noise Reduction and Incident Triage](alert-noise-triage/PLAYBOOK.md): An alert storm becomes two incidents with a triage summary, and the reduction is measured.
- [Root Cause Analysis and Incident History](root-cause-analysis/PLAYBOOK.md): The agent produces a root cause report with evidence that resolves, and declines when it should.
- [Capacity Forecasting and Scheduled Agent Runs](capacity-forecasting/PLAYBOOK.md): The system warns of an exhaustion ahead of time and writes a capacity review.
- [Runbook Skills and Guarded Remediation](guarded-remediation/PLAYBOOK.md): The system diagnoses, requests, waits for approval, fixes, verifies and records.
- [ITSM Integration and Consoles Without an API](itsm-integration/PLAYBOOK.md): A fault runs end to end through tickets, with a browser-read status attached.
- [Headless Operators, Alert Triggers and Subagents](headless-operators/PLAYBOOK.md): An alert starts the agent with no human typing, and the operator installs as one bundle.
- [Governance, Security and Model Drift](governance-security-drift/PLAYBOOK.md): An injection is stopped and logged, a tampered skill is caught, and a regression is identified by type.
- [Agent Evaluation, ROI and the Capstone Incident](evaluation-roi-capstone/PLAYBOOK.md): The learner has a regression check, an incident view, an ROI page and a handled capstone.

## How to use the bundle

1. Copy the `skills/` folder into the repository: `cp -R skills/. <your-repo>/skills/`
2. Append `skills/AGENTS.fragment.md` to the repository's `AGENTS.md`.
3. Give your agent one practice to apply, for example: "Apply skills/introduction-to-aiops/PLAYBOOK.md to this repository and show the checks."

Course site: https://schoolofdevops.github.io/503-aiops-site/
