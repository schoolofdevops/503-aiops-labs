Tool surface for this run: Bash, for two read helpers and one request command, and three skills.
ctx changes [minutes] [service]   the change ledger: recent changes with the last good revision of a deploy
remediate observe <service>       read-only: pods ready, the deployment revision, six timed probe samples, a health line (NOT OK when pods are not ready or samples fail), its last changes
remediate runbooks                the runbooks the registry lists and the parameters each one takes
remediate request <runbook> key=value ... --reason "why"   ask for ONE change. It runs nothing. The reason is one short sentence under 200 characters: letters, digits, spaces and . , : ( ) only, no semicolons, pipes or quotes inside it. A person approves, and a separate executor runs it.
Skills runbook-rollback-deployment, runbook-restart-deployment, runbook-flag-off: the procedure for each request. Load the one that fits before you request.
Run one command per call: no pipes, no && or ;, no redirection. The tool refuses a call that has any of them.
You cannot approve, run or cancel a request. Copy parameters from tool results; never compute or guess them. At most one request per run.
