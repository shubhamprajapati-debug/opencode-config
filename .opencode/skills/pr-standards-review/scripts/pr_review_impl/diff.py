"""Fetch, slim, and map PR diffs; prepare the reviewer context."""
import json
import os
import re
import sys
from .common import gh, sh
from .state import load_state, save_state, state_dir


def diff_for(pr):
    p = gh(
        [
            "api",
            "-H",
            "Accept: application/vnd.github.v3.diff",
            "repos/%s/%s/pulls/%d" % (pr["owner"], pr["repo"], pr["number"]),
        ],
        timeout=180,
    )
    return p.stdout



def parse_diff_lines(patch):
    """path -> sorted new-file line numbers that GitHub accepts for RIGHT comments."""
    line_map = {}
    path = None
    new_line = None
    for raw in patch.splitlines():
        if raw.startswith("diff --git "):
            path = None
            new_line = None
            continue
        if raw.startswith("+++ "):
            candidate = raw[4:].strip()
            if candidate == "/dev/null":
                path = None
            else:
                path = candidate[2:] if candidate.startswith("b/") else candidate
                line_map.setdefault(path, set())
            continue
        m = re.match(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@", raw)
        if m:
            new_line = int(m.group(1))
            continue
        if path is None or new_line is None:
            continue
        if raw.startswith("+") and not raw.startswith("+++"):
            line_map[path].add(new_line)
            new_line += 1
        elif raw.startswith(" "):
            line_map[path].add(new_line)
            new_line += 1
        elif raw.startswith("-") and not raw.startswith("---"):
            continue
    return {k: sorted(v) for k, v in line_map.items()}



NOISE_PATH_RE = re.compile(
    r"(^|/)("
    r"package-lock\.json|npm-shrinkwrap\.json|pnpm-lock\.yaml|yarn\.lock|bun\.lockb|"
    r"Cargo\.lock|poetry\.lock|Pipfile\.lock|go\.sum|composer\.lock|Gemfile\.lock|"
    r"[^/]*\.(min\.js|min\.css|map|snap|tsbuildinfo)"
    r")|(^|/)(node_modules|__pycache__|\.next|dist|build|coverage|vendor)/",
    re.I,
)



def slim_patch(patch, files=None):
    """Shrink the diff the reviewer reads: drop context lines, stub lockfile churn.

    `line-map.json` is always parsed from the FULL patch, so anchoring and
    commenting on unchanged-but-visible lines still work exactly as before —
    this only changes what has to be read, never what can be commented on.
    """
    if not patch or not patch.strip():
        return patch
    stats = {}
    for f in files or []:
        if f.get("path"):
            stats[f["path"]] = (int(f.get("additions") or 0), int(f.get("deletions") or 0))

    out = []
    for chunk in re.split(r"(?m)^(?=diff --git )", patch):
        if not chunk.startswith("diff --git "):
            continue
        lines = chunk.splitlines()
        path = None
        for ln in lines:
            if ln.startswith("+++ b/"):
                path = ln[6:]
                break
        if path and NOISE_PATH_RE.search(path):
            adds, dels = stats.get(path, (0, 0))
            out.append(
                "\n".join(lines[:1])
                + "\n# skipped — lockfile/generated churn (%d additions, %d deletions), not reviewable\n"
                % (adds, dels)
            )
            continue
        kept = [ln for ln in lines if not ln.startswith(" ")]
        out.append("\n".join(kept))
    return "\n".join(out).rstrip("\n") + "\n"



def _detect_ticket(meta):
    hay = "%s %s %s" % (meta.get("title") or "", meta.get("body") or "", meta.get("headRefName") or "")
    for m in re.finditer(r"\b([A-Za-z][A-Za-z0-9]{1,9}-\d+)\b", hay):
        tok = m.group(1).upper()
        prefix = tok.split("-", 1)[0]
        if prefix not in {"UTF", "SHA", "ISO", "RFC", "CVE", "CWE", "HTTP", "TLS", "SSL", "AES", "RSA", "PR", "GH", "NODE", "ES"}:
            return tok
    return None


def _write_patch_files(run, patch, slim, line_map):
    with open(os.path.join(run, "diff.full.patch"), "w", encoding="utf-8") as fh:
        fh.write(patch)
    with open(os.path.join(run, "diff.patch"), "w", encoding="utf-8") as fh:
        fh.write(slim)
    with open(os.path.join(run, "line-map.json"), "w", encoding="utf-8") as fh:
        json.dump(line_map, fh)


def _write_context_files(run, pr, meta, ticket):
    commits = meta.get("commits") or []
    files = meta.get("files") or []
    adds = sum(int(f.get("additions") or 0) for f in files)
    dels = sum(int(f.get("deletions") or 0) for f in files)
    lines = [
        "# PR context",
        "",
        "- PR: #%d %s" % (pr["number"], meta.get("url") or ""),
        "- Title: %s" % (meta.get("title") or ""),
        "- Author: %s" % ((meta.get("author") or {}).get("login") or "?"),
        "- State: %s (draft=%s, mergeable=%s, reviewDecision=%s)"
        % (meta.get("state"), meta.get("isDraft"), meta.get("mergeable"), meta.get("reviewDecision")),
        "- Base: %s @ %s" % (meta.get("baseRefName"), (meta.get("baseRefOid") or "")[:12]),
        "- Head: %s @ %s" % (meta.get("headRefName"), (meta.get("headRefOid") or "")[:12]),
        "- Ticket: %s" % (ticket or "none found"),
        "- Commits: %d, files: %d (+%d/-%d)" % (len(commits), len(files), adds, dels),
        "",
        "## Body",
        "",
        (meta.get("body") or "_(empty)_").strip(),
        "",
        "## Files",
        "",
    ]
    for f in files:
        prev = " (was %s)" % f["previous"] if f.get("previous") else ""
        lines.append("- `%s` [%s] +%s/-%s%s" % (f["path"], f.get("status"), f.get("additions"), f.get("deletions"), prev))
    lines += ["", "## Commits", ""]
    for c in commits[-20:]:
        lines.append("- `%s` %s" % ((c.get("oid") or "")[:9], (c.get("messageHeadline") or "").strip()))
    if ticket:
        lines += ["", "## Local spec hint", "", "`specs/%s-*` (read spec.md / scenarios.md if present)" % ticket]
    with open(os.path.join(run, "context.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    with open(os.path.join(run, "meta.json"), "w", encoding="utf-8") as fh:
        json.dump({"head": meta.get("headRefOid"), "base": meta.get("baseRefOid"), "ticket": ticket}, fh)
    return len(commits), files, adds, dels


def write_prepare(pr, meta, patch):
    run = state_dir(pr)
    # Anchoring comes from the full patch (context lines are commentable too);
    # the reviewer reads the slimmed copy.
    line_map = parse_diff_lines(patch)
    slim = slim_patch(patch, meta.get("files"))
    _write_patch_files(run, patch, slim, line_map)
    ticket = _detect_ticket(meta)
    ncommits, files, adds, dels = _write_context_files(run, pr, meta, ticket)

    state = load_state(pr)
    state.update({"url": meta.get("url"), "title": meta.get("title"), "prepared_head": meta.get("headRefOid")})
    save_state(pr, state)

    return run, ticket, ncommits, files, adds, dels



def fetch_head(pr):
    ref = "refs/pr-review/pr/%d" % pr["number"]
    refspec = "+pull/%d/head:%s" % (pr["number"], ref)
    attempts = [
        ["git", "fetch", "--no-tags", "--quiet", "origin", refspec],
        [
            "git",
            "-c",
            "credential.helper=",
            "-c",
            "credential.helper=!gh auth git-credential",
            "fetch",
            "--no-tags",
            "--quiet",
            "https://%s/%s/%s.git" % (pr["host"], pr["owner"], pr["repo"]),
            refspec,
        ],
    ]
    last = ""
    for cmd in attempts:
        p = sh(cmd, check=False, timeout=300)
        if p.returncode == 0:
            return ref
        last = (p.stderr or p.stdout or "").strip()
    # Non-fatal: `show` falls back to the contents API.
    print(
        "note: could not fetch the PR ref (%s); file content falls back to the GitHub API"
        % last[:200],
        file=sys.stderr,
    )
    return ref
