---
description: Review a local diff, commit, or path against the four engineering standards (Functional, Security, Performance, Refactor)
agent: standards-reviewer
---

Scope: `$ARGUMENTS`

Load the `review-core` skill and follow it for this local, read-only review. With no scope, review
the uncommitted diff (`git status`, `git diff`); if a commit hash, branch, path, or feature spec is passed,
inspect that exact scope against `standards/` (or `docs/standards/`).

Read-only: report findings, do not edit, do not commit, do not post anything anywhere.
