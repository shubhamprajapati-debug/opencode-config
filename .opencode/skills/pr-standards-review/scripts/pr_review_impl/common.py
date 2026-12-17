"""Shared process, GitHub CLI, git, and rendering primitives."""
from concurrent.futures import ThreadPoolExecutor
import json
import subprocess
import sys


MARKER = "<!-- opencode-pr-review -->"



INLINE_MARKER = "<!-- opencode-pr-review:inline -->"



SEVERITY_ORDER = ["BLOCKER", "MAJOR", "MINOR", "NIT"]



STANDARD_PREFIXES = ("FUNC", "SEC", "PERF", "REF", "NN")

SEV_EMOJI = {"BLOCKER": "🔴", "MAJOR": "🟠", "MINOR": "🟡", "NIT": "💡"}

STANDARD_FILES = {
    "FUNC": "01-functional.md",
    "SEC": "02-security.md",
    "PERF": "03-performance.md",
    "REF": "04-refactor.md",
    "NN": "README.md",
}



MAX_INLINE = 25



MAX_WAIT = 3600



MIN_INTERVAL = 5



class Err(Exception):
    pass



def die(msg, code=1):
    print("error: %s" % msg, file=sys.stderr)
    sys.exit(code)



def sh(cmd, check=True, timeout=120, input_text=None):
    try:
        p = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            input=input_text,
        )
    except FileNotFoundError:
        raise Err("command not found: %s" % cmd[0])
    except subprocess.TimeoutExpired:
        raise Err("timeout: %s" % " ".join(cmd[:4]))
    if check and p.returncode:
        raise Err(
            "%s failed (exit %d):\n%s"
            % (" ".join(cmd[:4]), p.returncode, (p.stderr or p.stdout).strip()[-900:])
        )
    return p



def gh(args, timeout=120, input_text=None, check=True):
    return sh(["gh"] + args, timeout=timeout, input_text=input_text, check=check)



def gh_json(args, timeout=120):
    p = gh(args, timeout=timeout)
    raw = (p.stdout or "").strip()
    if not raw:
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        raise Err("gh returned non-JSON for %s" % " ".join(args[:4]))



def parallel(*fns):
    """Run independent callables at the same time; returns results in order.

    Used to overlap the independent `gh`/`git` round-trips that used to run one
    after another (view + file pages, meta + ref fetch + diff). Raises the first
    exception, so callers see the same errors as when serial.
    """
    if len(fns) < 2:
        return [fns[0]()]
    with ThreadPoolExecutor(max_workers=min(len(fns), 8)) as pool:
        return list(pool.map(lambda fn: fn(), fns))



def repo_root():
    p = sh(["git", "rev-parse", "--show-toplevel"], check=False)
    if p.returncode:
        raise Err("not inside a git repository")
    return p.stdout.strip()



def git_dir():
    p = sh(["git", "rev-parse", "--absolute-git-dir"], check=False)
    if p.returncode:
        raise Err("not inside a git repository")
    return p.stdout.strip()



def current_branch():
    p = sh(["git", "symbolic-ref", "--quiet", "--short", "HEAD"], check=False)
    return p.stdout.strip() if p.returncode == 0 else None



def cell(text, limit=110):
    """One-line, pipe-safe text for a markdown table cell."""
    t = " ".join(str(text or "").split()).replace("|", "\\|")
    return t if len(t) <= limit else t[: limit - 1].rstrip() + "…"



def sev_label(severity):
    return severity.capitalize()
