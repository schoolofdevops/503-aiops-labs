"""Module 9: the read-only browser session that a reader script imports. Playwright is imported only when a session opens.

  from readonly_browser import open_console, read_table, StopReading
  with open_console() as page:
      rows = read_table(page, "#svc-status", ["service", "status", "slowest"])

What it enforces, whatever the script does:
  - a fresh, empty browser profile (no cookies, no saved login), headless, one allowed origin (CONSOLE_URL)
  - GET only: every other method and every other origin is aborted and counted
  - it stops, and never guesses, on a login prompt, a missing table or a different column count (StopReading)
  - the result and a screenshot are written to runs/m9/console/ with the screenshot's sha256
"""
import hashlib
import json
import os
import time
from contextlib import contextmanager
from urllib.parse import urlparse

URL = os.environ.get("CONSOLE_URL", "http://127.0.0.1:8092/")
OUT = os.environ.get("CONSOLE_OUT", "runs/m9/console")


class StopReading(Exception):
    """The reader stops with a reason. It does not try another selector."""


def allowed(url, method, origin=URL):
    """The route guard, as a pure function so it can be tested without a browser."""
    o, u = urlparse(origin), urlparse(url)
    return method == "GET" and (u.scheme, u.netloc) == (o.scheme, o.netloc)


@contextmanager
def open_console(url=URL, timeout_ms=8000):
    from playwright.sync_api import sync_playwright   # imported here: the tests and the linter never need a browser
    blocked = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(viewport={"width": 1100, "height": 700}, accept_downloads=False)

        def guard(route):
            r = route.request
            if allowed(r.url, r.method, url):
                route.continue_()
            else:
                blocked.append("%s %s" % (r.method, r.url))
                route.abort()

        ctx.route("**/*", guard)
        page = ctx.new_page()
        page.set_default_timeout(timeout_ms)
        page.on("dialog", lambda d: d.dismiss())
        page.goto(url, timeout=max(timeout_ms, 45000))   # the console times its own probes before it answers: up to about 24 s while a fault is on
        if page.locator("input[type=password]").count():
            raise StopReading("a login prompt appeared: this reader has no credentials and will not look for any")
        page.blocked = blocked
        try:
            yield page
        finally:
            browser.close()


def read_table(page, selector, columns):
    """Read every row of the table `selector`. Stops if the table is missing or a row has a different number of cells."""
    try:
        page.wait_for_selector(selector, timeout=5000)
    except Exception as e:  # noqa: BLE001 - any wait failure means the layout is not the one this reader knows
        raise StopReading("the table %s is not on the page: the layout changed, and this reader does not guess" % selector) from e
    rows = []
    for tr in page.locator(selector + " tbody tr").all():
        cells = [c.strip() for c in tr.locator("td").all_inner_texts()]
        if len(cells) != len(columns):
            raise StopReading("a row has %d cells, the reader expects %d (%s)" % (len(cells), len(columns), ", ".join(columns)))
        rows.append(dict(zip(columns, cells)))
    if not rows:
        raise StopReading("the table %s has no rows" % selector)
    return rows


def save(page, rows, name="status"):
    """Write <name>.json and <name>.png to runs/m9/console/ and return the paths."""
    os.makedirs(OUT, exist_ok=True)
    png = os.path.join(OUT, name + ".png")
    page.screenshot(path=png, full_page=True)
    digest = hashlib.sha256(open(png, "rb").read()).hexdigest()
    doc = {"url": page.url, "read_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "rows": rows,
           "screenshot": png, "screenshot_sha256": digest, "blocked_requests": list(getattr(page, "blocked", []))}
    js = os.path.join(OUT, name + ".json")
    json.dump(doc, open(js, "w"), indent=2)
    return js, png


def outline(page):
    """What `bin/console-read --outline` prints: the visible structure, so a reader can be written against what is really there."""
    try:   # the page builds its table after it loads: wait for the "Loading" line to go before describing it
        page.wait_for_selector("#loading", state="detached", timeout=5000)
    except Exception:  # noqa: BLE001 - a page without that line is described as it is
        pass
    return page.evaluate("""() => { const out = []; const walk = (e, d) => { if (d > 6) return; const id = e.id ? '#' + e.id : ''; const cls = e.className && typeof e.className === 'string' && e.className ? '.' + e.className.split(' ').join('.') : '';
      const txt = e.children.length === 0 ? ' ' + JSON.stringify(e.textContent.trim().slice(0, 40)) : ''; out.push('  '.repeat(d) + e.tagName.toLowerCase() + id + cls + txt);
      Array.from(e.children).filter(c => !['SCRIPT', 'STYLE'].includes(c.tagName)).forEach(c => walk(c, d + 1)); }; walk(document.body, 0); return out.join('\\n'); }""")
