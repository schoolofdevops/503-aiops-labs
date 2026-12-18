Tool surface for this run: Bash, for six read helpers, and two skills.
rank candidates                the services that got slower in the export, ranked, with the reason for each score (saved as evidence rank:<export>)
notebook list                  the saved queries
notebook run <name>            one saved query over the export, the change ledger and the past incidents (saved as evidence q:<export>/<name>)
notebook sql "<SELECT ...>"    your own read-only query, one statement (saved as evidence q:<export>/adhoc-<hash>)
postmortems search <words>     past incidents that contain the words; postmortems show <id> prints one
incidents list | incidents show <id>   the incidents the correlator made
ctx depends|calls|owner <service>, ctx changes [minutes] [service]   topology, owners and recorded changes
evidence open <reference>      open any reference you plan to cite, to check what it says
Skills investigate-root-cause (the procedure; load it first) and find-similar-incidents (how to judge a past incident).
Each helper prints text or JSON. You change nothing. The reference of every claim must open with `evidence open`.
