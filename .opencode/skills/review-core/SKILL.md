---
name: review-core
description: "Shared contract for engineering standards reviews — finding format, severity ladder, verdict map, review order, the covered: bridge, and the human-approval gate. Load this before any standards review."
---

# review-core

One rubric, one finding format, one approval gate. Every review path (local `/review-standards` and
GitHub `/PR-review`) loads this skill and adds only its own transport on top. **Do not restate the
standards** — they live in `standards/` (or `docs/standards/`) and you cite their exact IDs.

## Rubric

| Step | Source |
|---|---|
| 1. Severity ladder, finding format, non-negotiables, precedence | `standards/README.md` (or `docs/standards/README.md`) |
| 2. The standard files for the changed paths (scope table in the README) | `standards/01..04*.md` (or scoped `<run_dir>/checklist*.md`) |
| 3. Repository conventions | `AGENTS.md`, `CLAUDE.md`, `CONTRIBUTING.md`, `docs/adr/**` |

Security §2 (secrets/PII) and §3 (access control) apply to **every** diff.

## Review order

`FUNC → SEC → PERF → REF`. Functional correctness first (a wrong change cannot pass on style),
access control and data exposure second, measured/structural performance third, design and code quality last.

## Finding line format

```text
BLOCKER SEC-A01-4 src/modules/teams/teams.service.ts:84 -- team id from body is not checked against the caller's tenant -> resolve tenant from the authenticated principal, then filter by it
MAJOR   PERF-DB-1 src/modules/users/users.repository.ts:57 -- query in a loop over 200 users = N+1 -> one IN (...) query, then group in memory
MINOR   REF-3 web/dashboard/components/table.tsx:120 -- 74-line component with 4 nested ternaries -> Extract Component per row + guard clause
```

- `<SEVERITY> <ID> <path>:<line> -- <issue> -> <concrete fix>`, most severe first, one per line.
- `issue` states the defect, not the topic. `fix` names a function, filter, index or pattern.
- No `path:line` = you did not verify it. Drop it, or mark it `UNVERIFIED` and say what would confirm it.
- Never invent a requirement: if the spec is silent, write `spec gap` and cite what you checked.
- Never report what the project's formatter, linter, compiler/type-checker or CI already enforces.

## Severity ladder (summary — README is authoritative)

| Severity | Effect on verdict |
|---|---|
| `BLOCKER` | FAIL — exploitable flaw, data loss, broken behaviour, wrong result vs spec, secret/PII exposure, broken test contract |
| `MAJOR` | FAIL until fixed or explicitly accepted by the owner |
| `MINOR` | PASS WITH WARNINGS |
| `NIT` | no verdict change |

## Verdict map

| Verdict | Condition |
|---|---|
| `PASS` | no BLOCKER/MAJOR findings |
| `PASS WITH WARNINGS` | only MINOR/NIT findings |
| `FAIL` / `NEEDS CHANGES` | any BLOCKER or MAJOR |

Report all four standards even when one has none (`FUNC: PASS`). One standard may fail while
others pass; the overall verdict follows the worst standard.

## The `covered:` bridge

Some review flows record findings under their own category names. When a caller asks for those,
translate instead of inventing a second rubric — `standards/README.md` is authoritative:

| Recorded category | Standard |
|---|---|
| `REG` (regressions) | `FUNC` (`FUNC-3`, `FUNC-7`) |
| `TEST` (missing/hollow tests) | `FUNC` (`FUNC-5`) |
| `CPLX` (complexity against the plan) | `REF` / `PERF` (cite the one that actually applies) |
| `SIMP` (simplicity) | `REF` |
| `SEC` (OWASP) | `SEC` |

The first line of such a report (`covered: …`) lists every category checked; that is a coverage
claim, not a finding.

## The human approval gate (applies to anything that writes)

1. **Preview first.** Nothing leaves your session until the human has seen the exact findings.
2. **Show the preview**: severity, ID, `path:line`, issue, fix, and whether it becomes an inline
   thread or the review summary.
3. **Wait for approval.** The human may delete, downgrade or reword findings — apply their edits
   and preview again.
4. **Then** post, using only the flow's own backend script. A tool that refuses to post without a
   matching preview is the gate; never work around it.

A review is advisory. A human approves and merges. Never approve, merge, close or label.

## Report block

```text
FUNC: PASS | PASS WITH WARNINGS | FAIL
SEC:  ...
PERF: ...
REF:  ...

<finding lines, most severe first, or none>

Verdict: PASS | PASS WITH WARNINGS | FAIL
Evidence: <commands run / files inspected>
```

No prose paragraphs, no preamble, no disclaimer. State the standard ID and the evidence.
