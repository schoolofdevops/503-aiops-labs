"""Module 9: a static check of a reader script before anyone runs it. It reads the file; it never runs it. Standard library only.
A reader may open the console, read a table and save. It may not click, type, submit, evaluate its own scripts, or reach for the network or the shell.
Exit 0 and print PASS, or exit 1 and print one FAIL line per finding. The check is a review aid, not a sandbox: the route guard in readonly_browser.py is the enforcement."""
import ast
import sys

FORBIDDEN_CALLS = {"click", "dblclick", "fill", "type", "press", "check", "uncheck", "select_option", "set_input_files", "dispatch_event", "tap",
                   "evaluate", "evaluate_handle", "add_init_script", "route", "request", "goto", "set_content", "drag_to", "focus", "hover",
                   "open", "system", "popen", "run", "Popen", "urlopen", "exec", "eval", "compile", "__import__", "open_new_page", "launch", "launch_persistent_context"}
ALLOWED_IMPORTS = {"readonly_browser", "json", "sys", "re"}


def lint(src):
    out = []
    try:
        tree = ast.parse(src)
    except SyntaxError as e:
        return ["the script does not parse: %s" % e]
    uses = False
    for n in ast.walk(tree):
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            mods = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module or ""]
            for m in mods:
                if m.split(".")[0] not in ALLOWED_IMPORTS:
                    out.append("line %d: import %s is not allowed (allowed: %s)" % (n.lineno, m, ", ".join(sorted(ALLOWED_IMPORTS))))
            if isinstance(n, ast.ImportFrom) and n.module == "readonly_browser":
                uses = True
        if isinstance(n, ast.Call):
            f = n.func
            name = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")
            if name in FORBIDDEN_CALLS:
                out.append("line %d: %s() is not a read: a reader opens the console, reads a table and saves" % (n.lineno, name))
    if not uses:
        out.append("the script must use open_console and read_table from readonly_browser")
    return out


if __name__ == "__main__":
    findings = lint(open(sys.argv[1]).read())
    for f in findings:
        print("FAIL  " + f)
    if not findings:
        print("PASS  %s only opens the console, reads and saves" % sys.argv[1])
    sys.exit(1 if findings else 0)
