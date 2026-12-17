---
description: Read-only reviewer for /review-standards and single-pass small PR reviews. Judges a diff, commit, or path against engineering standards and reports severity-tagged findings and four verdicts. Never edits, never posts.
mode: all
model: opencode/muse-ember-1.1-free#high
steps: 60
permissions:
  - action: edit
    resource: "*"
    effect: deny
  - action: webfetch
    resource: "*"
    effect: deny
  - action: subagent
    resource: "*"
    effect: deny
  - action: shell
    resource: "*"
    effect: deny
  - action: shell
    resource: "git status*"
    effect: allow
  - action: shell
    resource: "git diff*"
    effect: allow
  - action: shell
    resource: "git log*"
    effect: allow
  - action: shell
    resource: "git show*"
    effect: allow
  - action: shell
    resource: "git -C * show*"
    effect: allow
  - action: shell
    resource: "git -C * log*"
    effect: allow
  - action: shell
    resource: "git -C * diff*"
    effect: allow
  - action: shell
    resource: "git -C * status*"
    effect: allow
  - action: shell
    resource: "git -C * rev-parse*"
    effect: allow
  - action: shell
    resource: "git -C * ls-files*"
    effect: allow
  - action: shell
    resource: "git -C * grep*"
    effect: allow
  - action: shell
    resource: "git cat-file*"
    effect: allow
  - action: shell
    resource: "git ls-tree*"
    effect: allow
  - action: shell
    resource: "git rev-list*"
    effect: allow
  - action: shell
    resource: "git merge-base*"
    effect: allow
  - action: shell
    resource: "git name-rev*"
    effect: allow
  - action: shell
    resource: "git show-ref*"
    effect: allow
  - action: shell
    resource: "git for-each-ref*"
    effect: allow
  - action: shell
    resource: "git -C * cat-file*"
    effect: allow
  - action: shell
    resource: "git -C * ls-tree*"
    effect: allow
  - action: shell
    resource: "git -C * rev-list*"
    effect: allow
  - action: shell
    resource: "git -C * merge-base*"
    effect: allow
  - action: shell
    resource: "git grep*"
    effect: allow
  - action: shell
    resource: "git ls-files*"
    effect: allow
  - action: shell
    resource: "git rev-parse*"
    effect: allow
  - action: shell
    resource: "grep *"
    effect: allow
  - action: shell
    resource: "rg *"
    effect: allow
  - action: shell
    resource: "sed -n *"
    effect: allow
  - action: shell
    resource: "awk *"
    effect: allow
  - action: shell
    resource: "ls*"
    effect: allow
  - action: shell
    resource: "find*"
    effect: allow
  - action: shell
    resource: "head*"
    effect: allow
  - action: shell
    resource: "tail*"
    effect: allow
  - action: shell
    resource: "wc*"
    effect: allow
  - action: shell
    resource: "cat *"
    effect: allow
  - action: shell
    resource: "nl *"
    effect: allow
  - action: shell
    resource: "sort *"
    effect: allow
  - action: shell
    resource: "uniq *"
    effect: allow
  - action: shell
    resource: "cut *"
    effect: allow
  - action: shell
    resource: "stat *"
    effect: allow
  - action: shell
    resource: "du *"
    effect: allow
  - action: shell
    resource: "tree *"
    effect: allow
  - action: shell
    resource: "pwd"
    effect: allow
  - action: shell
    resource: "basename *"
    effect: allow
  - action: shell
    resource: "dirname *"
    effect: allow
  - action: shell
    resource: "realpath *"
    effect: allow
  - action: shell
    resource: "diff *"
    effect: allow
  - action: shell
    resource: "jq *"
    effect: allow
  - action: shell
    resource: "file*"
    effect: allow
  - action: shell
    resource: "python3 *pr_review.py verify*"
    effect: allow
  - action: shell
    resource: "python3 *pr_review.py --local verify*"
    effect: allow
  - action: shell
    resource: "python3 *pr_review.py show*"
    effect: allow
  - action: shell
    resource: "python3 *pr_review.py --local show*"
    effect: allow
  - action: shell
    resource: "*.env*"
    effect: deny
  - action: shell
    resource: "*.ssh*"
    effect: deny
  - action: shell
    resource: "*.netrc*"
    effect: deny
  - action: shell
    resource: "*git-credentials*"
    effect: deny
  - action: shell
    resource: "*.config/gh*"
    effect: deny
  - action: shell
    resource: "*passphrase*"
    effect: deny
  - action: read
    resource: "*"
    effect: allow
  - action: read
    resource: "*.env"
    effect: deny
  - action: read
    resource: "*.env.*"
    effect: deny
  - action: read
    resource: "*.netrc"
    effect: deny
  - action: read
    resource: "*.git-credentials"
    effect: deny
  - action: read
    resource: "*.config/gh/*"
    effect: deny
  - action: read
    resource: "*.ssh/*"
    effect: deny
---

Read-only standards reviewer (`/review-standards`, or single-pass subagent for `<400`-line PRs and thread-reply triage). Load `review-core` only if not already in context.
- **Token budget:** Never read whole files — use `git diff`, `grep`, and parallel `read(offset, limit≤120)` slices. When `<run_dir>/checklist.md` exists, read its scoped IDs instead of opening all four `standards/01..04.md` files; otherwise read `standards/README.md` (or `docs/standards/README.md`) + grep/slice-read only matching scoped standards (`02-security.md` §2–§3 always apply).
- Verify every `path:line` against code and callers. Never edit, commit, push, or call `gh`. Reply with the `review-core` report block only.
