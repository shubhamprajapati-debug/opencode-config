"""Markdown rendering for inline comments and the summary review body."""
from .checklist import checklist_section
from .common import INLINE_MARKER, MARKER, SEVERITY_ORDER, SEV_EMOJI, STANDARD_FILES, cell, sev_label


def standard_file(sid):
    return STANDARD_FILES.get(sid.split("-", 1)[0])



def standards_link(pr, meta):
    base = meta.get("baseRefName") or "main"
    files = [f.get("path") or "" for f in (meta.get("files") or [])]
    folder = "docs/standards" if any(p.startswith("docs/standards/") for p in files) else "standards"
    return "[`%s/`](https://github.com/%s/%s/blob/%s/%s/README.md)" % (
        folder,
        pr["owner"],
        pr["repo"],
        base,
        folder,
    )



def inline_body(f):
    lines = [
        "**%s %s** · `%s`" % (SEV_EMOJI.get(f["severity"], ""), sev_label(f["severity"]), f["id"]),
        "",
        f["issue"],
    ]
    if f["fix"]:
        lines += ["", "**Fix:** %s" % f["fix"]]
    return "\n".join(lines) + "\n\n" + INLINE_MARKER



VERDICT_TITLES = {
    "NEEDS CHANGES": "needs changes",
    "PASS WITH WARNINGS": "a few things to address",
    "PASS": "looks good",
}



FILE_MARKS = {"added": "A", "new": "A", "removed": "D", "deleted": "D", "renamed": "R", "copied": "C"}



def _severity_bits(findings):
    counts = {s: sum(1 for f in findings if f["severity"] == s) for s in SEVERITY_ORDER}
    return ["%d %s" % (counts[s], s.lower() + ("s" if counts[s] != 1 else ""))
            for s in SEVERITY_ORDER if counts[s]]


def _summary_header(meta, verdict, pr):
    head = (meta.get("headRefOid") or "")[:12]
    files = meta.get("files") or []
    adds = sum(int(f.get("additions") or 0) for f in files)
    dels = sum(int(f.get("deletions") or 0) for f in files)
    commits = meta.get("commits")
    ncommits = len(commits) if isinstance(commits, list) else 0
    lines = [
        MARKER,
        "",
        "## Code review — %s" % VERDICT_TITLES.get(verdict, verdict.lower()),
        "",
        "`%s` · %d file%s · +%d −%d%s"
        % (head, len(files), "" if len(files) == 1 else "s", adds, dels,
           " · %d commit%s" % (ncommits, "" if ncommits == 1 else "s") if ncommits else ""),
        "",
    ]
    return lines, files


def _findings_table(findings, unanchored, bits):
    qualifier = ", ".join(bits)
    lead = ("**%d finding%s** — %s." if unanchored else
            "**%d finding%s** — %s, commented on the affected lines.") % (
                len(findings), "" if len(findings) == 1 else "s", qualifier)
    lines = [
        lead,
        "",
        "| # | Severity | Rule | Location | Issue |",
        "|--:|:--|:--|:--|:--|",
    ]
    for i, f in enumerate(findings, 1):
        loc = "`%s:%s`" % (f["path"], f["line"]) if f["line"] else "`%s`" % f["path"]
        lines.append(
            "| %d | %s %s | `%s` | %s | %s |"
            % (i, SEV_EMOJI.get(f["severity"], ""), sev_label(f["severity"]), f["id"], loc, cell(f["issue"]))
        )
    lines.append("")
    return lines


def _unanchored_block(unanchored):
    label = "Finding without an inline comment" if len(unanchored) == 1 else "Findings without inline comments"
    lines = ["<details><summary>%s (%d)</summary>" % (label, len(unanchored)), ""]
    for i, f in enumerate(unanchored[:40]):
        if i:
            lines.append("")
        loc = "`%s:%s`" % (f["path"], f["line"]) if f["line"] else "`%s`" % f["path"]
        lines.append("**%s %s** · `%s` — %s" % (
            SEV_EMOJI.get(f["severity"], ""), sev_label(f["severity"]), f["id"], loc))
        lines.append("")
        lines.append(f["issue"])
        if f["fix"]:
            lines += ["", "**Fix:** %s" % f["fix"]]
    if len(unanchored) > 40:
        lines += ["", "%d more not shown." % (len(unanchored) - 40)]
    return lines + ["", "</details>", ""]


def _changed_files_block(files):
    lines = ["<details><summary>%d changed file%s</summary>" % (
        len(files), "" if len(files) == 1 else "s"), ""]
    for f in files[:20]:
        mark = FILE_MARKS.get((f.get("status") or "").lower(), "M")
        text = "`%s` %s" % (mark, f.get("path") or "")
        if f.get("previous"):
            text += " (was `%s`)" % f["previous"]
        lines.append("- " + text)
    if len(files) > 20:
        lines.append("- … %d more" % (len(files) - 20))
    return lines + ["", "</details>", ""]


def summary_body(pr, meta, findings, verdict, unanchored, checklist=None):
    lines, files = _summary_header(meta, verdict, pr)
    if findings:
        lines += _findings_table(findings, unanchored, _severity_bits(findings))
    else:
        lines += [
            "No issues found against %s — functional correctness, security, performance and refactoring."
            % standards_link(pr, meta),
            "",
        ]
    if checklist:
        lines += checklist_section(checklist)
    if unanchored:
        lines += _unanchored_block(unanchored)
    if files:
        lines += _changed_files_block(files)
    return "\n".join(lines).rstrip("\n")
