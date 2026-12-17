"""Preview, guard, post, and clean up review comments."""
from datetime import datetime, timezone
import hashlib
import json
import os
import sys
from .api import api, api_page, bot_reviews, pr_meta, resolved_ours_comment_ids, thread_fingerprint, threads, viewer_login
from .checklist import checklist_counts, checklist_problems, evaluate_checklist
from .common import Err, MARKER, MAX_INLINE, parallel, sh
from .findings import verdict_for
from .render import inline_body, summary_body
from .state import clear_pending, load_pending, load_state, save_pending, save_state, state_dir


def cleanup_previous(pr, keep_id=None, dismiss=True, keep_comments=None):
    keep_comments = keep_comments or set()
    reviews = [r for r in bot_reviews(pr) if not (keep_id and r.get("id") == keep_id)]
    if not reviews:
        return 0, 0

    def comment_ids(r):
        try:
            rows = api_page(pr, "pulls/%d/reviews/%d/comments" % (pr["number"], r.get("id")))
        except Err as exc:
            print("note: could not list comments of review %s: %s" % (r.get("id"), exc), file=sys.stderr)
            return []
        return [c.get("id") for c in rows if c.get("id")]

    # comment lists in parallel → every DELETE in parallel → supersede/dismiss in parallel
    id_lists = parallel(*[lambda r=r: comment_ids(r) for r in reviews])
    targets = [cid for ids in id_lists for cid in ids if cid not in keep_comments]

    def drop(cid):
        try:
            api(pr, "pulls/comments/%d" % cid, method="DELETE", check=False)
            return 1
        except Err:
            return 0

    dropped = sum(parallel(*[lambda c=cid: drop(c) for c in targets])) if targets else 0

    def finish(r):
        rid = r.get("id")
        try:
            api(
                pr,
                "pulls/%d/reviews/%d" % (pr["number"], rid),
                method="PUT",
                fields={"body": MARKER + "\n_Superseded by a newer review._"},
                check=False,
            )
        except Err:
            pass
        if dismiss and (r.get("state") == "CHANGES_REQUESTED" or r.get("event") == "REQUEST_CHANGES"):
            p = api(
                pr,
                "pulls/%d/reviews/%d/dismissals" % (pr["number"], rid),
                method="PUT",
                fields={"message": "Superseded by a newer review."},
                check=False,
            )
            if p.returncode == 0:
                return 1
            print("note: could not dismiss review %s (leave it for a human): %s" % (rid, (p.stderr or "").strip()[:200]), file=sys.stderr)
        return 0

    dismissed = sum(parallel(*[lambda r=r: finish(r) for r in reviews]))
    return dropped, dismissed



def save_findings_file(pr, findings):
    """Write the exact lines just previewed so the reviewer can edit them directly."""
    path = os.path.join(state_dir(pr), "findings.txt")
    with open(path, "w", encoding="utf-8") as fh:
        for f in findings:
            loc = "%s:%s" % (f["path"], f["line"]) if f["line"] else f["path"]
            fh.write("%s %s %s -- %s -> %s\n" % (f["severity"], f["id"], loc, f["issue"], f["fix"] or "-"))
    return path



def _placement_note(f, where):
    if where == "inline":
        return "inline thread on that line"
    if f["line"]:
        return "review summary (that line is not in this diff)"
    return "review summary (no line given)"


def _print_preview_findings(findings, placement):
    if not findings:
        print("  (no findings — the review would say PASS)")
    for i, (f, where) in enumerate(zip(findings, placement), 1):
        loc = "%s:%s" % (f["path"], f["line"]) if f["line"] else f["path"]
        print(" %2d. %s · %s   %s" % (i, f["severity"], f["id"], loc))
        print("      posted as: %s" % _placement_note(f, where))
        print("      issue:     %s" % f["issue"])
        if f["fix"]:
            print("      fix:       %s" % f["fix"])
        print("")


def _print_preview_checklist(checklist, cl_issues):
    if not checklist:
        return
    c = checklist_counts(checklist)
    print("checklist: %d rules · %d met · %d not met · %d n/a · %d unassessed" % (
        len(checklist), c["MET"], c["NOT_MET"], c["NA"], c["UNASSESSED"]))
    for msg in cl_issues:
        print("  ! %s" % msg)
    if cl_issues:
        print("  --confirm is refused until this is resolved (see `checklist`)")
    print("")


def _print_preview_body(body, show_body):
    if show_body:
        print("--- review body ---------------------------------")
        print(body.rstrip())
        print("-------------------------------------------------")
        print("")


def preview(pr, meta, findings, placement, verdict, event, head, body, show_body, findings_file=None, checklist=None, cl_issues=()):
    """Human-readable, nothing-posted report of exactly what a confirm would publish."""
    print("PREVIEW — nothing has been posted")
    print("PR #%d  %s" % (pr["number"], meta.get("url") or ""))
    print("head: %s   verdict: %s (event %s)" % (head[:12], verdict, event))
    print(
        "findings: %d total · %d inline thread(s) · %d in the review summary"
        % (len(findings), placement.count("inline"), placement.count("summary"))
    )
    print("")
    _print_preview_findings(findings, placement)
    _print_preview_checklist(checklist, cl_issues)
    _print_preview_body(body, show_body)
    print("Nothing was posted. Fix or delete findings you disagree with, preview again, then post with --confirm.")
    if findings_file:
        print("Editable copy: %s  (re-preview with: publish [pr] --stdin < that file)" % findings_file)



def _finding_fingerprint(findings, ev):
    normalized = "\n".join(
        "%s %s %s:%s -- %s -> %s" % (f["severity"], f["id"], f["path"], f["line"] or "", f["issue"], f["fix"])
        for f in findings
    )
    if ev:
        normalized += "\nCHK " + ",".join("%s=%s" % (r["id"], r["status"]) for r in ev[0])
    return hashlib.sha256(normalized.encode()).hexdigest()[:16]


def _load_line_map(pr):
    try:
        with open(os.path.join(state_dir(pr), "line-map.json"), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError):
        return {}


def _place_findings(findings, line_map):
    comments, unanchored, placement = [], [], []
    for f in findings:
        valid = set(line_map.get(f["path"]) or [])
        if f["line"] and f["line"] in valid and len(comments) < MAX_INLINE:
            comments.append({"path": f["path"], "line": f["line"], "side": "RIGHT", "body": inline_body(f)})
            placement.append("inline")
        else:
            unanchored.append(f)
            placement.append("summary")
    return comments, unanchored, placement


def _post_review(pr, payload):
    try:
        result = api(pr, "pulls/%d/reviews" % pr["number"], method="POST", input_obj=payload)
    except Err as exc:
        if payload["event"] == "REQUEST_CHANGES" and "422" in str(exc):
            payload["event"] = "COMMENT"
            print("note: GitHub rejected REQUEST_CHANGES (likely own PR); retrying as COMMENT", file=sys.stderr)
            result = api(pr, "pulls/%d/reviews" % pr["number"], method="POST", input_obj=payload)
        else:
            raise
    return json.loads(result.stdout) if (result.stdout or "").strip() else {}


def _threads_after_post(pr):
    try:
        return threads(pr)
    except Err as exc:
        print("note: posted, but could not read threads: %s" % exc, file=sys.stderr)
        return None


def _cleanup_after_post(pr, created, self_pr, after):
    if after is None:
        return 0, 0
    try:
        return cleanup_previous(
            pr,
            keep_id=created.get("id"),
            dismiss=not self_pr,
            keep_comments=resolved_ours_comment_ids(after),
        )
    except Err as exc:
        print("note: posted, but cleanup of earlier reviews failed: %s" % exc, file=sys.stderr)
        return 0, 0


def _record_posted_review(pr, state, meta, head, verdict, findings_hash, created, after):
    state.update(
        {
            "head": head,
            "threads": thread_fingerprint(after) if after is not None else state.get("threads"),
            "findings_hash": findings_hash,
            "verdict": verdict,
            "round": int(state.get("round") or 0) + 1,
            "review_id": created.get("id"),
            "prepared_head": head,
            "reviewed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "url": meta.get("url"),
            "title": meta.get("title"),
        }
    )
    save_state(pr, state)
    clear_pending(pr)
    return state


def _guard_prepared_head(state, head, force):
    if state.get("prepared_head") and state["prepared_head"] != head and not force:
        raise Err("the PR head changed since prepare (%s -> %s); re-run prepare" % (state["prepared_head"][:9], head[:9]))


def _is_own_pr(meta, pr=None):
    if pr and pr.get("host") == "local":
        return False
    author = (meta.get("author") or {}).get("login")
    return bool(author) and author == viewer_login()


def _soften_own_pr_event(event, self_pr):
    if self_pr and event == "REQUEST_CHANGES":
        # GitHub rejects requesting changes on your own PR; keep the verdict, soften the event.
        print("note: own PR — posting COMMENT instead of REQUEST_CHANGES (verdict stays NEEDS CHANGES)", file=sys.stderr)
        return "COMMENT"
    return event


def _already_reviewed(state, head, findings_hash, force, pr):
    if force or state.get("head") != head or state.get("findings_hash") != findings_hash:
        return False
    # Nothing new to post, but refresh the thread fingerprint: otherwise `wait` would keep
    # reporting the same thread-state change and spin the loop through its round budget.
    state["threads"] = thread_fingerprint(threads(pr))
    save_state(pr, state)
    print("unchanged: same head and findings as the last review; nothing posted")
    return True


def _require_previewed(pr, findings_hash, head, cl_issues):
    if cl_issues:
        raise Err("the standards checklist is incomplete: " + "; ".join(cl_issues) + " (or pass --skip-checklist)")
    pending = load_pending(pr)
    if pending.get("hash") != findings_hash or pending.get("head") != head:
        raise Err(
            "these findings have not been previewed for head %s — preview them first, let the "
            "reviewer approve or edit them, then re-run with --confirm" % head[:12]
        )


def publish(pr, findings, dry_run=False, force=False, show_body=False, skip_checklist=False):
    meta = pr_meta(pr)
    state = load_state(pr)
    head = meta.get("headRefOid")
    _guard_prepared_head(state, head, force)

    verdict, event = verdict_for(findings)
    self_pr = _is_own_pr(meta, pr)
    event = _soften_own_pr_event(event, self_pr)

    ev = None if skip_checklist else evaluate_checklist(pr, findings)
    findings_hash = _finding_fingerprint(findings, ev)
    if _already_reviewed(state, head, findings_hash, force, pr):
        return

    line_map = _load_line_map(pr)
    if findings and not line_map:
        raise Err("no line map for this PR head; run `prepare` first")
    comments, unanchored, placement = _place_findings(findings, line_map)

    body = summary_body(pr, meta, findings, verdict, unanchored, ev[0] if ev else None)
    cl_issues = checklist_problems(ev) if ev else []
    payload = {"commit_id": head, "event": event, "body": body, "comments": comments}

    if dry_run:
        fpath = save_findings_file(pr, findings)
        preview(pr, meta, findings, placement, verdict, event, head, body, show_body, fpath, ev[0] if ev else None, cl_issues)
        save_pending(pr, findings, findings_hash, head)
        return

    if pr.get("host") == "local":
        raise Err("--local reviews do not post to GitHub; omit --confirm to preview locally")

    _require_previewed(pr, findings_hash, head, cl_issues)

    created = _post_review(pr, payload)
    # One thread snapshot serves both the cleanup and the saved fingerprint; clean up only
    # after the new review exists, so a failed post never destroys the previous one.
    after = _threads_after_post(pr)
    dropped, dismissed = _cleanup_after_post(pr, created, self_pr, after)
    state = _record_posted_review(pr, state, meta, head, verdict, findings_hash, created, after)
    print(
        "posted: %s — %d finding(s), %d inline, %d unanchored; cleared %d old comment(s), dismissed %d review(s)"
        % (verdict, len(findings), len(comments), len(unanchored), dropped, dismissed)
    )
    print("round: %d · head: %s" % (state["round"], head[:12]))



def write_changes(pr, old_head, new_head):
    """Diff of just the new commits, so a re-review reads only what changed."""
    if not old_head or not new_head or old_head == new_head:
        return None
    p = sh(["git", "diff", "--no-ext-diff", "--no-color", old_head, new_head], check=False, timeout=120)
    if p.returncode != 0 or not (p.stdout or "").strip():
        return None
    path = os.path.join(state_dir(pr), "changes.patch")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(p.stdout)
    return path
