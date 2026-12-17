"""GitHub API and review-thread reads."""
import hashlib
import json
import os
from .common import Err, INLINE_MARKER, MARKER, gh, gh_json, parallel
from .state import state_dir


def api(pr, path, method="GET", fields=None, input_obj=None, timeout=120, check=True):
    base = "repos/%s/%s/%s" % (pr["owner"], pr["repo"], path)
    args = ["api", "--method", method, base]
    if input_obj is not None:
        args += ["--input", "-"]
    if fields:
        for k, v in fields.items():
            args += ["-f", "%s=%s" % (k, v)]
    return gh(args, timeout=timeout, input_text=json.dumps(input_obj) if input_obj is not None else None, check=check)



def api_page(pr, path, timeout=120):
    """Collect every page of a list endpoint (100 per page)."""
    items = []
    page = 1
    while True:
        sep = "&" if "?" in path else "?"
        data = gh_json(["api", "repos/%s/%s/%s%sper_page=100&page=%d" % (pr["owner"], pr["repo"], path, sep, page)], timeout=timeout)
        if not data:
            break
        items.extend(data)
        if len(data) < 100:
            break
        page += 1
        if page > 30:
            break
    return items



def pr_meta(pr):
    if pr.get("host") == "local":
        try:
            with open(os.path.join(state_dir(pr), "local_meta.json"), encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, json.JSONDecodeError):
            raise Err("no local review prepared; run `pr_review.py --local prepare` first")
    fields = (
        "number,url,title,body,state,isDraft,author,baseRefName,baseRefOid,"
        "headRefName,headRefOid,commits,files,labels,reviewDecision,mergeable"
    )

    def load_view():
        try:
            return gh_json(["pr", "view", str(pr["number"]), "--repo", "%s/%s" % (pr["owner"], pr["repo"]), "--json", fields])
        except Err:
            return gh_json(["pr", "view", str(pr["number"]), "--json", fields])

    # `gh pr view` and the REST file pages are independent — run them together.
    d, file_rows = parallel(load_view, lambda: api_page(pr, "pulls/%d/files" % pr["number"]))
    if not d:
        raise Err("could not read PR #%d" % pr["number"])
    d["files"] = [
        {
            "path": f.get("filename"),
            "status": f.get("status"),
            "additions": f.get("additions", 0),
            "deletions": f.get("deletions", 0),
            "previous": f.get("previous_filename"),
        }
        for f in (file_rows or [])
        if f.get("filename")
    ]
    return d



THREADS_Q = """
query($owner: String!, $repo: String!, $number: Int!, $after: String) {
  repository(owner: $owner, name: $repo) {
    pullRequest(number: $number) {
      reviewThreads(first: 100, after: $after) {
        pageInfo { hasNextPage endCursor }
        nodes {
          id
          isResolved
          isOutdated
          comments(first: 10) {
            nodes { databaseId body path line author { login } }
          }
        }
      }
    }
  }
}
"""



POLL_Q = """
query($owner: String!, $repo: String!, $number: Int!, $after: String) {
  repository(owner: $owner, name: $repo) {
    pullRequest(number: $number) {
      state
      headRefOid
      reviewThreads(first: 100, after: $after) {
        pageInfo { hasNextPage endCursor }
        nodes { id isResolved isOutdated }
      }
    }
  }
}
"""



def gql(query, **variables):
    args = ["api", "graphql", "-f", "query=" + query]
    for k, v in variables.items():
        if v is None:
            continue
        args += ["-F" if isinstance(v, int) else "-f", "%s=%s" % (k, v)]
    p = gh(args)
    data = json.loads(p.stdout)
    if data.get("errors"):
        raise Err("graphql: " + "; ".join(e.get("message", "?") for e in data["errors"]))
    return data["data"]



def threads(pr):
    out = []
    after = None
    while True:
        data = gql(THREADS_Q, owner=pr["owner"], repo=pr["repo"], number=pr["number"], after=after)
        rt = data["repository"]["pullRequest"]["reviewThreads"]
        out.extend(rt["nodes"])
        if not rt["pageInfo"]["hasNextPage"]:
            break
        after = rt["pageInfo"]["endCursor"]
        if len(out) > 500:
            break
    return out



def thread_fingerprint(ts):
    parts = sorted("%s:%d:%d" % (t["id"], int(t["isResolved"]), int(t["isOutdated"])) for t in ts)
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()[:16]



def poll_state(pr):
    """One cheap round-trip: (head SHA, PR state, thread fingerprint).

    `pr_meta` + `threads` cost 3-5 `gh` spawns per poll (view + REST file pages +
    GraphQL with comment bodies); this costs exactly one, so `wait` spends its
    budget checking instead of starting subprocesses.
    """
    nodes = []
    after = None
    head = state = None
    while True:
        data = gql(POLL_Q, owner=pr["owner"], repo=pr["repo"], number=pr["number"], after=after)
        p = data["repository"]["pullRequest"]
        head, state = p.get("headRefOid"), p.get("state")
        rt = p["reviewThreads"]
        nodes.extend(rt["nodes"])
        if not rt["pageInfo"]["hasNextPage"]:
            break
        after = rt["pageInfo"]["endCursor"]
        if len(nodes) > 500:
            break
    return head, state, thread_fingerprint(nodes)



def unresolved_ours(ts):
    ours = []
    for t in ts:
        if t["isResolved"]:
            continue
        for c in t["comments"]["nodes"]:
            body = c.get("body") or ""
            if MARKER in body or INLINE_MARKER in body:
                ours.append(t)
                break
    return ours



def resolved_ours_comment_ids(ts):
    """Root comment ids of resolved threads this reviewer created (kept as audit history)."""
    ids = set()
    for t in ts:
        if not t["isResolved"]:
            continue
        for c in t["comments"]["nodes"]:
            body = c.get("body") or ""
            if (MARKER in body or INLINE_MARKER in body) and c.get("databaseId"):
                ids.add(c["databaseId"])
    return ids



_VIEWER = None



def viewer_login():
    global _VIEWER
    if _VIEWER is None:
        _VIEWER = gh(["api", "user", "--jq", ".login"]).stdout.strip()
    return _VIEWER



def bot_reviews(pr):
    out = []
    for r in api_page(pr, "pulls/%d/reviews" % pr["number"]):
        if MARKER in (r.get("body") or ""):
            out.append(r)
    return out
