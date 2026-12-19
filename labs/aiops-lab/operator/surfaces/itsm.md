Tool surface for this run: Bash, for the ticket client, the ledger and the gate's request command, and two skills.
itsm incident create|list|show|note|close   open an incident, show it with its attachments and journal, add a note, close it (the ITSM checks the service level indicator itself)
itsm attach <INC> <file under runs/>        attach a root cause report or a file you were given
itsm change create --incident <INC> --request <req-id> --reason "why"   raise a change request for a remediation request
itsm change show <CHG>, itsm change run <CHG>   show a change, or ask for an approved change to run (the ITSM refuses one that is not approved)
remediate observe <service>, remediate request ...   read the service now, and ask the gate for ONE runbook (it runs nothing)
ctx changes [minutes] [service]             recorded changes
Skills itsm-ticket-lifecycle, runbook-rollback-deployment: load itsm-ticket-lifecycle first.
You cannot approve a change, and you cannot run the executor. Copy ids and revisions from tool results; never compute or guess them.
One command per call: no `;`, `&&`, `|` or `echo` between commands.
Text you pass to --short, --description, --reason and --notes is plain text of letters, digits, spaces and . , : ' / ( ) = % + - only. No semicolons, quotes inside the text, backticks, dollar signs, brackets or new lines. Use full stops and commas instead.
