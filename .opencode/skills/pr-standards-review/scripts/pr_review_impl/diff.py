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
    """Shrink the diff the reviewer reads: drop context lines, stub lockfile churn,
    and prefix every added line with its exact right-side file line `[L<n>] +...` so
    reviewers never waste extra file-read turns counting hunk offsets.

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
        kept = []
        new_line = None
        for ln in lines:
            m = re.match(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@", ln)
            if m:
                new_line = int(m.group(1))
                kept.append(ln)
            elif ln.startswith(" "):
                if new_line is not None:
                    new_line += 1
            elif ln.startswith("+") and not ln.startswith("+++"):
                if new_line is not None:
                    kept.append("[L%d] %s" % (new_line, ln))
                    new_line += 1
                else:
                    kept.append(ln)
            else:
                kept.append(ln)
        out.append("\n".join(kept))
    return "\n".join(out).rstrip("\n") + "\n"


_SYM_RE = re.compile(
    r"^[+-]\s*(?:export\s+)?(?:async\s+)?(?:function|class|interface|type|const|def)\s+([A-Za-z_][A-Za-z0-9_]{2,})\b"
)
_HIGH_RISK_RE = re.compile(
    r"(^|/)(auth|security|permissions?|roles?|guards?|middleware|oauth|oidc|jwt|migrations?|drizzle|prisma|schema|infra|terraform|\.github|\.circleci)(/|\.)",
    re.I,
)


def extract_changed_symbols(patch, limit=12):
    seen = []
    for raw in (patch or "").splitlines():
        if raw.startswith(("+++", "---")):
            continue
        m = _SYM_RE.match(raw)
        if m:
            sym = m.group(1)
            if sym not in seen and sym not in {"default", "main", "test", "describe"}:
                seen.append(sym)
                if len(seen) >= limit:
                    break
    return seen


def build_caller_digest(pr, patch, head_ref_prefix="refs/pr-review/pr"):
    """Fast local git-grep caller map embedded directly into context.md (eliminates LLM scout turns)."""
    syms = extract_changed_symbols(patch)
    if not syms:
        return []
    target = None if pr.get("host") == "local" else "%s/%d" % (head_ref_prefix, pr["number"])
    if target:
        chk = sh(["git", "rev-parse", "--verify", "--quiet", target], check=False)
        if chk.returncode != 0:
            target = None
    digest = []
    for sym in syms[:10]:
        cmd = ["git", "grep", "-n", "-w", "-I", sym]
        if target:
            cmd.append(target)
        p = sh(cmd, check=False, timeout=15)
        hits = [ln for ln in (p.stdout or "").splitlines() if ln.strip()]
        if not hits:
            continue
        sample = []
        for h in hits[:4]:
            clean = h[len(target) + 1:] if target and h.startswith(target + ":") else h
            parts = clean.split(":", 2)
            if len(parts) >= 2:
                sample.append("%s:%s" % (parts[0], parts[1]))
        more = " (+%d more)" % (len(hits) - len(sample)) if len(hits) > len(sample) else ""
        digest.append("- `%s` (%d refs): %s%s" % (sym, len(hits), ", ".join(sample), more))
    return digest


def recommend_review_mode(files, scopes):
    paths = [f.get("path") or "" for f in (files or [])]
    reviewable = [f for f in (files or []) if not NOISE_PATH_RE.search(f.get("path") or "")]
    changed_lines = sum(int(f.get("additions") or 0) + int(f.get("deletions") or 0) for f in reviewable)
    high_risk = any(_HIGH_RISK_RE.search(p) or p.endswith((".tf", ".tfvars", ".sql")) for p in paths)
    specialists = ["func", "sec"]
    if scopes & {"api", "web", "infra", "terraform"}:
        specialists.append("perf")
    if (scopes & {"api", "web"}) or ("terraform" in scopes):
        specialists.append("ref")
    if changed_lines < 400 and len(reviewable) < 15 and not high_risk:
        return {
            "mode": "single-pass",
            "agent": "standards-reviewer",
            "specialists": specialists,
            "changed_lines": changed_lines,
            "reviewable_files": len(reviewable),
            "high_risk": False,
            "scout_needed": False,
        }
    return {
        "mode": "fan-out",
        "agent": ",".join("pr-standards-reviewer-%s" % s for s in specialists),
        "specialists": specialists,
        "changed_lines": changed_lines,
        "reviewable_files": len(reviewable),
        "high_risk": high_risk,
        "scout_needed": bool(high_risk or len(reviewable) >= 10),
    }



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


def _write_context_files(run, pr, meta, ticket, patch=""):
    from .checklist import change_scopes
    commits = meta.get("commits") or []
    files = meta.get("files") or []
    adds = sum(int(f.get("additions") or 0) for f in files)
    dels = sum(int(f.get("deletions") or 0) for f in files)
    scopes = change_scopes([f.get("path") or "" for f in files])
    routing = recommend_review_mode(files, scopes)
    caller_digest = build_caller_digest(pr, patch)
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
        "- Commits: %d, files: %d (+%d/-%d), scopes: %s" % (len(commits), len(files), adds, dels, ", ".join(sorted(scopes)) or "any"),
        "- Recommended execution: **%s** (`%s`, %d reviewable lines across %d files, scout=%s)"
        % (routing["mode"], routing["agent"], routing["changed_lines"], routing["reviewable_files"],
           "recommended" if routing["scout_needed"] else "skip (callers pre-mapped below)"),
        "- Diff note: `diff.patch` prefixes every added line with `[L<n>]` (exact right-side line number — cite `<path>:<n>` directly without extra file-read turns)",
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
    if caller_digest:
        lines += ["", "## Changed Symbols & Callers (auto-indexed)", ""] + caller_digest
    lines += ["", "## Commits", ""]
    for c in commits[-20:]:
        lines.append("- `%s` %s" % ((c.get("oid") or "")[:9], (c.get("messageHeadline") or "").strip()))
    if ticket:
        lines += ["", "## Local spec hint", "", "`specs/%s-*` (read spec.md / scenarios.md if present)" % ticket]
    with open(os.path.join(run, "context.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    with open(os.path.join(run, "meta.json"), "w", encoding="utf-8") as fh:
        json.dump({"head": meta.get("headRefOid"), "base": meta.get("baseRefOid"), "ticket": ticket, "routing": routing}, fh)
    return len(commits), files, adds, dels


def write_prepare(pr, meta, patch):
    run = state_dir(pr)
    # Anchoring comes from the full patch (context lines are commentable too);
    # the reviewer reads the slimmed copy.
    line_map = parse_diff_lines(patch)
    slim = slim_patch(patch, meta.get("files"))
    _write_patch_files(run, patch, slim, line_map)
    ticket = _detect_ticket(meta)
    ncommits, files, adds, dels = _write_context_files(run, pr, meta, ticket, patch=patch)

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
