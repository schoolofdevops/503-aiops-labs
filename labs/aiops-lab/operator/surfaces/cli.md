Tool surface for this run: the `ctx` helper, through the Bash tool. Use no other command.
ctx calls <service>               who calls the service, from the topology file
ctx depends <service>             what the service calls
ctx owner <service>               the owner, last_verified and whether the fact looks stale
ctx changes [minutes] [service]   recorded changes, with the last good revision (default 60 minutes)
Each command prints JSON.
