"""Parse severity-tagged findings and derive the review verdict."""
import re
from .common import Err, SEVERITY_ORDER, STANDARD_PREFIXES


FINDING_RE = re.compile(
    r"^(BLOCKER|MAJOR|MINOR|NIT)\s+([A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+)\s+(\S+?)(?::(\d+))?\s+--\s+(.+)$"
)



def parse_findings(text):
    findings = []
    for no, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#") or line.lower() in ("none", "none.", "(none)"):
            continue
        m = FINDING_RE.match(line)
        if not m:
            raise Err(
                "line %d is not a finding: %r\nexpected: SEVERITY ID path:line -- issue -> fix "
                "(or an empty input for PASS)" % (no, line)
            )
        sev, sid, path, lineno, rest = m.groups()
        if not sid.startswith(STANDARD_PREFIXES):
            raise Err("line %d: ID %r must start with FUNC, SEC, PERF, REF or NN" % (no, sid))
        issue, sep, fix = rest.partition(" -> ")
        issue = issue.strip()
        fix = fix.strip() if sep else ""
        if not issue:
            raise Err("line %d: empty issue" % no)
        findings.append(
            {
                "severity": sev,
                "id": sid,
                "path": path,
                "line": int(lineno) if lineno else None,
                "issue": issue,
                "fix": fix,
            }
        )
    findings.sort(key=lambda f: (SEVERITY_ORDER.index(f["severity"]), f["path"], f["line"] or 0))
    return findings



def verdict_for(findings):
    if any(f["severity"] in ("BLOCKER", "MAJOR") for f in findings):
        return "NEEDS CHANGES", "REQUEST_CHANGES"
    if findings:
        return "PASS WITH WARNINGS", "COMMENT"
    return "PASS", "COMMENT"
