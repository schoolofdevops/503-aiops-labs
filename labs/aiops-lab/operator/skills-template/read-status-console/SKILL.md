---
name: read-status-console
description: Write a small read-only browser script that reads the status table of the console that has no API, and saves its result and a screenshot. Use when a status exists only in a web console. Do not use for a system that has an API, and never to click, type, log in or change anything.
---

# Read a console that has no API

Use a browser only when there is no API and no export, and only to read. The script you write is reviewed by a person before it runs.

## When it applies

- The status you need is shown on a web page and nowhere else.
- The page needs no login.

## When it does not apply

- The system has an API or a file export: use that.
- The page asks for a login, a code or a click to continue. You do not log in. Stop and say so.

## Steps

1. Run `console-read --outline`. It opens the page in a read-only browser and prints its structure after the page's own script has run. Find the table that holds the status: its id, and what each column holds.
2. Write `work/read_console.py`. Use this pattern, with the table id and the column names you found in the outline:

```
import sys
from readonly_browser import open_console, read_table, save, StopReading
try:
    with open_console() as page:
        rows = read_table(page, "#<table id>", ["<column>", "<column>", "<column>"])
        path, png = save(page, rows)
        print("read %d rows, saved %s and %s" % (len(rows), path, png))
except StopReading as e:
    print("STOPPED:", e)
    sys.exit(3)
```

3. Do not add anything else. The script may not click, fill, type, evaluate scripts, open files, import other modules or call the network. A check refuses it before it runs.

## Stop rules

- A login prompt, a missing table or a different number of columns raises StopReading. The script stops. It does not try another selector or guess.

## Verify

You cannot run the script. Report that it is written, what table it reads and which columns. A person reviews it and runs it.
