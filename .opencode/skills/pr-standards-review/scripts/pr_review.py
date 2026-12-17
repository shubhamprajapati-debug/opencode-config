#!/usr/bin/env python3
"""pr_review.py - standards review backend for the pr-standards-review skill.

Needs: python3.9+, git, gh (authenticated). Run inside any checkout of the repo.

Commands (each accepts a PR link, owner/repo#N, a PR number, a branch name, or nothing for the
current branch)
  prepare [pr]                 resolve the PR, fetch its head, write context.md/diff.patch
  status  [pr]                 head, thread state, local review state, needs_review
  checklist [pr] [--stdin]     per-rule standards checklist from standards-checklist.xlsx; attest rules
  publish [pr] --stdin         preview a severity-tagged review (default); add --confirm to post
  verify  [pr] --stdin         check every finding against the PR head in one call
  threads  [pr]                list review threads (resolved state, owner, anchor)
  wait    [pr]                 block until a new commit or a thread-state change (1-call poll, 5s)
  show    <pr> <path>          print a file as it exists at the PR head
  reset   [pr]                 forget local state (never touches GitHub)

SAFETY
  - never approves, merges, closes, labels, pushes or edits code.
  - `publish` previews by default and only posts with `--confirm`, which is rejected unless these
    exact findings were previewed first — a human always sees the findings before they go out.
  - never reads tokens, .env or gh config; all GitHub access goes through `gh`.
  - the only writes are: a local ref refs/pr-review/pr/<n>, files under .git/pr-review/,
    and the review/comment API calls made by `publish`.
"""
from pr_review_impl import common, refs, api, state, diff, findings, checklist, render, publish, commands, cli
from pr_review_impl.common import (MARKER, INLINE_MARKER, SEVERITY_ORDER, STANDARD_PREFIXES, SEV_EMOJI, STANDARD_FILES, MAX_INLINE, MAX_WAIT, MIN_INTERVAL, Err, die, sh, gh, gh_json, parallel, repo_root, git_dir, current_branch, cell, sev_label)
from pr_review_impl.refs import (PR_URL_RE, SHORT_RE, parse_pr, _pr_from_url, prs_for_branch, _pick, resolve_ref)
from pr_review_impl.api import (api, api_page, pr_meta, THREADS_Q, POLL_Q, gql, threads, thread_fingerprint, poll_state, unresolved_ours, resolved_ours_comment_ids, _VIEWER, viewer_login, bot_reviews)
from pr_review_impl.state import (state_dir, load_state, save_state, pending_path, save_pending, load_pending, clear_pending)
from pr_review_impl.diff import (diff_for, parse_diff_lines, NOISE_PATH_RE, slim_patch, write_prepare, fetch_head)
from pr_review_impl.findings import (FINDING_RE, parse_findings, verdict_for)
from pr_review_impl.checklist import (CHECKLIST_NAME, STATUSES, _NS, find_checklist, read_xlsx, is_terraform_path, change_scopes, section_no, applicable, checklist_files, build_checklist, load_checklist, load_results, finding_matches, evaluate_checklist, write_checklist_md, checklist_counts, apply_results, cmd_checklist, checklist_problems, checklist_section)
from pr_review_impl.render import (standard_file, standards_link, inline_body, VERDICT_TITLES, FILE_MARKS, summary_body)
from pr_review_impl.publish import (cleanup_previous, save_findings_file, preview, publish, write_changes)
from pr_review_impl.commands import (cmd_local, cmd_prepare, cmd_status, cmd_wait, read_at_head, cmd_show, cmd_verify, cmd_threads, cmd_reset)
from pr_review_impl.cli import main

if __name__ == "__main__":
    try:
        main()
    except Err as exc:
        die(str(exc))
    except KeyboardInterrupt:
        die("interrupted", 130)
