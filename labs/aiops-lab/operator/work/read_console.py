import sys
from readonly_browser import open_console, read_table, save, StopReading
try:
    with open_console() as page:
        rows = read_table(page, "#svc-status", ["Service", "Status", "Slowest sample"])
        path, png = save(page, rows)
        print("read %d rows, saved %s and %s" % (len(rows), path, png))
except StopReading as e:
    print("STOPPED:", e)
    sys.exit(3)
