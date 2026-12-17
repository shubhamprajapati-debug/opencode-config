"""CLI command implementations."""
import base64
import json
import os
import shutil
import sys
import time
from .api import poll_state, pr_meta, thread_fingerprint, threads, unresolved_ours
from .checklist import CHECKLIST_NAME, build_checklist, change_scopes, checklist_files
from .common import Err, INLINE_MARKER, MARKER, MAX_WAIT, MIN_INTERVAL, gh_json, parallel, repo_root, sh
from .diff import diff_for, fetch_head, parse_diff_lines, recommend_review_mode, slim_patch, write_prepare
from .publish import write_changes
from .state import load_pending, load_state, state_dir


def cmd_prepare(pr):
    prev_head = (load_state(pr).get("head") or load_state(pr).get("prepared_head"))
    # PR metadata, the ref fetch and the diff are independent — run them together.
    meta, _ref, patch = parallel(lambda: pr_meta(pr), lambda: fetch_head(pr), lambda: diff_for(pr))
    run, ticket, ncommits, files, adds, dels = write_prepare(pr, meta, patch)
    changes = write_changes(pr, prev_head, meta.get("headRefOid"))
    slim_bytes = os.path.getsize(os.path.join(run, "diff.patch"))
    print("PR #%d %s" % (pr["number"], meta.get("title") or ""))
    print("state: %s draft=%s mergeable=%s reviewDecision=%s" % (meta.get("state"), meta.get("isDraft"), meta.get("mergeable"), meta.get("reviewDecision")))
    print("base: %s -> head: %s (%d commits)" % (meta.get("baseRefName"), meta.get("headRefName"), ncommits))
    print("files: %d (+%d/-%d)" % (len(files), adds, dels))
    print("ticket: %s" % (ticket or "none"))
    print("run: %s" % run)
    print("diff: %s (%d bytes read, %d bytes full)" % (os.path.join(run, "diff.patch"), slim_bytes, len(patch.encode("utf-8"))))
    if changes:
        print("since-last-review: %s (read this first — it is only the new commits)" % changes)
    st = load_state(pr)
    if st.get("verdict"):
        print("last review: %s at %s (round %s)" % (st["verdict"], (st.get("head") or "")[:12], st.get("round")))
    print("head-ref: refs/pr-review/pr/%d (use git show/grep against it)" % pr["number"])
    rows = build_checklist(pr, meta)
    if rows is None:
        print("checklist: %s not found; skipping the per-rule checklist" % CHECKLIST_NAME)
    else:
        print("checklist: %d applicable rules -> %s (+ checklist-{func,sec,perf,ref}.md)" % (len(rows), checklist_files(pr)[2]))
    routing = recommend_review_mode(files, change_scopes([f.get("path") or "" for f in files]))
    print("recommend: %s -> %s (scout=%s)" % (
        routing["mode"], routing["agent"], "yes" if routing["scout_needed"] else "skip"))



def cmd_status(pr):
    meta = pr_meta(pr)
    ts = threads(pr)
    st = load_state(pr)
    fp = thread_fingerprint(ts)
    print("PR #%d %s" % (pr["number"], meta.get("title") or ""))
    print("head: %s (%s)" % ((meta.get("headRefOid") or "")[:12], meta.get("headRefName")))
    print("threads: %d total, %d unresolved from this reviewer" % (len(ts), len(unresolved_ours(ts))))
    print("local: head=%s threads=%s verdict=%s round=%s"
          % ((st.get("head") or "none")[:12], st.get("threads") or "none", st.get("verdict") or "none", st.get("round") or 0))
    changed = (st.get("head") != meta.get("headRefOid")) or (st.get("threads") != fp)
    print("needs_review: %s" % ("yes" if changed else "no"))
    if st.get("reviewed_at"):
        print("last posted: %s at %s (round %s)" % (st.get("verdict"), st.get("reviewed_at"), st.get("round")))
    if load_pending(pr):
        print("preview: waiting for approval (--confirm would post it)")
    print("pr: %s" % (meta.get("url") or ""))



def cmd_wait(pr, timeout, interval):
    timeout = max(MIN_INTERVAL, min(int(timeout), MAX_WAIT))
    interval = max(MIN_INTERVAL, int(interval))
    st = load_state(pr)
    if not st:
        print("CHANGED: not reviewed yet")
        return 0
    deadline = time.time() + timeout
    while True:
        head, state, fp = poll_state(pr)
        if state in ("MERGED", "CLOSED"):
            print("CHANGED: PR is %s" % state.lower())
            return 0
        if st.get("head") != head:
            print("CHANGED: new head %s (was %s)" % ((head or "")[:12], (st.get("head") or "none")[:12]))
            return 0
        if st.get("threads") != fp:
            print("CHANGED: thread state changed")
            return 0
        left = deadline - time.time()
        if left <= 0:
            print("TIMEOUT: no new commit or thread change in %ds" % timeout)
            return 3
        time.sleep(min(interval, int(left) or 1))



def read_at_head(pr, path):
    if pr.get("host") == "local":
        full = os.path.join(repo_root(), path)
        if not os.path.isfile(full):
            raise Err("could not read %s in working tree" % path)
        with open(full, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    ref = "refs/pr-review/pr/%d" % pr["number"]
    p = sh(["git", "show", "%s:%s" % (ref, path)], check=False, timeout=60)
    if p.returncode == 0:
        return p.stdout
    # API fallback only when the ref does not carry the file.
    head = pr_meta(pr).get("headRefOid")
    data = gh_json(["api", "repos/%s/%s/contents/%s?ref=%s" % (pr["owner"], pr["repo"], path, head)])
    if not data or "content" not in data:
        raise Err("could not read %s at %s" % (path, head))
    return base64.b64decode(data["content"]).decode("utf-8", "replace")



def cmd_show(pr, path):
    sys.stdout.write(read_at_head(pr, path))



def _unique_paths(findings):
    paths = []
    for f in findings:
        if f["path"] not in paths:
            paths.append(f["path"])
    return paths


def _load_head_texts(pr, ref, paths):
    def load(path):
        if pr.get("host") == "local":
            try:
                return read_at_head(pr, path)
            except Err:
                return None
        p = sh(["git", "show", "%s:%s" % (ref, path)], check=False, timeout=60)
        if p.returncode == 0:
            return p.stdout
        try:
            return read_at_head(pr, path)
        except Err:
            return None

    return dict(zip(paths, parallel(*[lambda p=path: load(p) for path in paths])))


def _verify_finding(f, text, ref):
    loc = "%s:%s" % (f["path"], f["line"]) if f["line"] else f["path"]
    if text is None:
        print("MISSING  %s  — file not found at %s" % (loc, ref))
        return False
    lines = text.splitlines()
    if not f["line"]:
        print("OK       %s  — file exists at head (%d lines); no line to pin" % (f["path"], len(lines)))
        return True
    if f["line"] > len(lines):
        print("MISSING  %s  — file has only %d lines at head" % (loc, len(lines)))
        return False
    lo, hi = max(1, f["line"] - 3), min(len(lines), f["line"] + 3)
    print("OK       %s  (file has %d lines)" % (loc, len(lines)))
    for n in range(lo, hi + 1):
        mark = ">" if n == f["line"] else " "
        print("   %s %5d  %s" % (mark, n, lines[n - 1].rstrip()))
    return True


def cmd_verify(pr, findings):
    """Check every finding against the PR head in ONE call (files read in parallel)."""
    if not findings:
        print("no findings to verify")
        return
    ref = "working-tree" if pr.get("host") == "local" else "refs/pr-review/pr/%d" % pr["number"]
    texts = _load_head_texts(pr, ref, _unique_paths(findings))
    ok = bad = 0
    for f in findings:
        if _verify_finding(f, texts.get(f["path"]), ref):
            ok += 1
        else:
            bad += 1
    print("")
    print("verified %d, missing %d  (ref %s)" % (ok, bad, ref))



def cmd_threads(pr):
    ts = threads(pr)
    if not ts:
        print("no review threads")
        return
    for t in sorted(ts, key=lambda x: x["id"]):
        first = (t["comments"]["nodes"] or [{}])[0]
        ours = "OURS" if any(MARKER in (c.get("body") or "") or INLINE_MARKER in (c.get("body") or "")
                             for c in t["comments"]["nodes"]) else "other"
        print(
            "%s | resolved=%s outdated=%s | %s | %s:%s | %s"
            % (
                t["id"][-12:],
                t["isResolved"],
                t["isOutdated"],
                ours,
                first.get("path") or "?",
                first.get("line") or "?",
                (first.get("body") or "").replace("\n", " ")[:90],
            )
        )



def cmd_reset(pr):
    d = state_dir(pr)
    if os.path.isdir(d):
        shutil.rmtree(d, ignore_errors=True)
    if pr.get("host") == "local":
        print("local state cleared for --local review")
    else:
        print("local state cleared for %s/%s#%d" % (pr["owner"], pr["repo"], pr["number"]))


def _local_pr():
    import getpass
    root = repo_root()
    branch = sh(["git", "rev-parse", "--abbrev-ref", "HEAD"]).stdout.strip()
    return {"number": 0, "url": "local://%s" % branch, "host": "local",
            "owner": getpass.getuser(), "repo": os.path.basename(root)}


def cmd_local():
    """Prepare a review run from the local git working tree and uncommitted changes (--local)."""
    root = repo_root()
    branch = sh(["git", "rev-parse", "--abbrev-ref", "HEAD"]).stdout.strip()
    head_oid = sh(["git", "rev-parse", "HEAD"]).stdout.strip()
    simulated_pr = _local_pr()

    patch = sh(["git", "diff", "HEAD"], check=False).stdout + "\n"
    untracked = [
        u for u in sh(["git", "ls-files", "--others", "--exclude-standard"], check=False).stdout.splitlines()
        if u not in (".gitignore", "AGENTS.md", "CLAUDE.md")
    ]
    for u in untracked:
        patch += sh(["git", "diff", "--no-index", "-U3", "/dev/null", u], check=False).stdout + "\n"

    files = []
    for ln in sh(["git", "diff", "--numstat", "HEAD"], check=False).stdout.splitlines():
        parts = ln.split("\t", 2)
        if len(parts) == 3:
            add, dele, path = parts
            files.append({"path": path, "status": "MODIFIED",
                          "additions": int(add) if add.isdigit() else 0,
                          "deletions": int(dele) if dele.isdigit() else 0})
    for u in untracked:
        files.append({"path": u, "status": "ADDED", "additions": 1, "deletions": 0})

    meta = {
        "number": 0, "title": "Local review: %s" % branch, "url": "file://" + root,
        "state": "OPEN", "isDraft": False, "mergeable": "MERGEABLE",
        "reviewDecision": "REVIEW_REQUIRED", "baseRefName": "HEAD", "headRefName": branch,
        "baseRefOid": head_oid, "headRefOid": head_oid,
        "author": {"login": simulated_pr["owner"]},
        "commits": [{"oid": head_oid, "messageHeadline": sh(["git", "log", "-1", "--format=%s"]).stdout.strip()}],
        "files": files,
    }
    run, ticket, _ncommits, files, adds, dels = write_prepare(simulated_pr, meta, patch)
    with open(os.path.join(run, "local_meta.json"), "w", encoding="utf-8") as fh:
        json.dump(meta, fh)
    slim_bytes = os.path.getsize(os.path.join(run, "diff.patch"))
    rows = build_checklist(simulated_pr, meta)

    print("LOCAL REVIEW RUN")
    print("branch: %s (%s) · files: %d (+%d/-%d) · ticket: %s" % (
        branch, head_oid[:12], len(files), adds, dels, ticket or "none"))
    print("run dir: %s" % run)
    print("diff: %s (%d bytes slim, %d bytes full)" % (
        os.path.join(run, "diff.patch"), slim_bytes, len(patch.encode("utf-8"))))
    if rows is not None:
        print("checklist: %d applicable rules -> %s (+ checklist-{func,sec,perf,ref}.md)" % (
            len(rows), checklist_files(simulated_pr)[2]))
    routing = recommend_review_mode(files, change_scopes([f.get("path") or "" for f in files]))
    print("recommend: %s -> %s (scout=%s)" % (
        routing["mode"], routing["agent"], "yes" if routing["scout_needed"] else "skip"))
    print("next: verify via `pr_review.py --local verify --stdin`, preview via `pr_review.py --local publish --stdin`")
    return simulated_pr
