"""Local review state and pending-preview files under .git/."""
from datetime import datetime, timezone
import json
import os
import re
from .common import git_dir


def state_dir(pr):
    d = os.path.join(git_dir(), "pr-review")
    if pr.get("host") == "local":
        path = os.path.join(git_dir(), "pr-review-local")
        os.makedirs(path, exist_ok=True)
        return path
    slug = re.sub(r"[^A-Za-z0-9_.-]", "-", "%s-%s-%d" % (pr["owner"], pr["repo"], pr["number"]))
    path = os.path.join(d, slug)
    os.makedirs(path, exist_ok=True)
    return path



def load_state(pr):
    path = os.path.join(state_dir(pr), "state.json")
    if not os.path.exists(path):
        return {}
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError):
        return {}



def save_state(pr, state):
    path = os.path.join(state_dir(pr), "state.json")
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(state, fh, indent=2, sort_keys=True)
    os.replace(tmp, path)



def pending_path(pr):
    return os.path.join(state_dir(pr), "pending.json")



def save_pending(pr, findings, findings_hash, head):
    """Record what was previewed, so `--confirm` can only post reviewed-and-approved findings."""
    tmp = pending_path(pr) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(
            {
                "hash": findings_hash,
                "head": head,
                "findings": findings,
                "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            },
            fh,
            indent=2,
        )
    os.replace(tmp, pending_path(pr))



def load_pending(pr):
    try:
        with open(pending_path(pr), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError):
        return {}



def clear_pending(pr):
    try:
        os.remove(pending_path(pr))
    except OSError:
        pass
