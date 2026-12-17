"""Resolve a PR reference: URL, owner/repo#N, number, or branch."""
import re
from .common import Err, current_branch, gh_json


PR_URL_RE = re.compile(r"^https?://([^/]+)/([^/]+)/([^/]+)/pull/(\d+)(?:/.*)?$")



SHORT_RE = re.compile(r"^([^/\s#]+)/([^/\s#]+)#(\d+)$")



def parse_pr(ref):
    """Return dict(host, owner, repo, number) for a PR URL, owner/repo#n or a PR number."""
    ref = ref.strip()
    m = PR_URL_RE.match(ref)
    if m:
        return _pr_from_url(ref)
    m = SHORT_RE.match(ref)
    if m:
        return {"host": "github.com", "owner": m.group(1), "repo": m.group(2), "number": int(m.group(3))}
    if re.fullmatch(r"\d+", ref):
        d = gh_json(["pr", "view", ref, "--json", "url"])
        if not d or not d.get("url"):
            raise Err("could not resolve PR %s to a GitHub URL" % ref)
        return _pr_from_url(d["url"])
    raise Err("expected a PR URL (https://…/pull/N), owner/repo#N or a PR number")



def _pr_from_url(url):
    m = PR_URL_RE.match((url or "").strip())
    if not m:
        raise Err("could not resolve PR URL %s" % url)
    return {"host": m.group(1), "owner": m.group(2), "repo": m.group(3), "number": int(m.group(4))}



def prs_for_branch(branch, state="open"):
    """Open PRs whose head is `branch` (own repo or fork)."""
    rows = []
    for extra in (["--head", branch], ["--search", "head:%s" % branch]):
        try:
            d = gh_json(
                ["pr", "list", "--state", state, "--limit", "20",
                 "--json", "number,url,title,state,headRefName,baseRefName"] + extra
            )
        except Err:
            continue
        rows = d or []
        if rows:
            break
    return rows



def _pick(rows, branch):
    if len(rows) == 1:
        return _pr_from_url(rows[0].get("url"))
    exact = [r for r in rows if r.get("headRefName") == branch]
    if len(exact) == 1:
        return _pr_from_url(exact[0].get("url"))
    listing = ", ".join(
        "#%s (%s, %s)" % (r.get("number"), r.get("headRefName"), r.get("state")) for r in rows
    )
    raise Err("branch %s has several open PRs: %s — pass a PR link or number" % (branch, listing))



def resolve_ref(ref):
    """Resolve a PR URL / owner/repo#N / PR number / branch name, or the current branch."""
    ref = (ref or "").strip()
    if not ref:
        branch = current_branch()
        if not branch:
            raise Err("detached HEAD: pass a PR link, PR number or branch name")
        rows = prs_for_branch(branch)
        if not rows:
            raise Err("no open PR for the current branch %s; pass a PR link, PR number or branch name" % branch)
        return _pick(rows, branch)
    try:
        return parse_pr(ref)
    except Err:
        pass
    rows = prs_for_branch(ref)
    if not rows:
        raise Err("no open PR for branch %s; pass a PR link, PR number or branch name" % ref)
    return _pick(rows, ref)
