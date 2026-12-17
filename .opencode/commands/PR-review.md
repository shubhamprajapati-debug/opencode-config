---
description: Review a PR (or --local working tree) against the four engineering standards, preview findings for your approval, post them, and re-review until PASS (never merges)
agent: pr-review-lead
---

PR: $ARGUMENTS

Run the PR standards review loop end to end for this PR (load `pr-standards-review` and `review-core`; or pass `--local` to review the local working tree and uncommitted diff offline via `pr_review.py --local` without posting to GitHub). With no argument it reviews the PR for the **current branch**; a branch name, PR number, `owner/repo#N`, PR link, or `--local` all work.

- `prepare` + scout (`pr-review-scout` on shared contracts/services/auth) → show review plan → review (4 parallel `pr-standards-reviewer-*` + `pr-standards-merger` for ≥400-line or high-risk diffs, or fast single-pass `standards-reviewer` for small low-risk diffs) → verify at `refs/pr-review/pr/<n>` → **preview findings and wait for my approval** → `publish --confirm` → `wait` for a new commit (delta re-review reusing specialist sessions) or author reply → re-review.

**Nothing is posted until I approve it.** Show me the full preview — severity, standard ID, `path:line`, whether it becomes an inline thread or the review summary, the issue and the fix — and ask whether to post. I may delete, downgrade or reword findings, or tell you to send PASS; apply my edits and preview again before confirming. `publish --confirm` is rejected unless those exact findings were previewed.

Post only through `pr_review.py`. Never approve, merge, close, label, push or edit code; a PASS is advisory and a human approves and merges. If the wait times out, stop and report — the saved state makes `/PR-review <link>` resume without duplicate threads.
