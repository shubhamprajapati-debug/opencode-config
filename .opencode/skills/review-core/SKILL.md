---
name: review-core
description: "Shared contract for engineering standards reviews — finding format, severity ladder, verdict map, review order, the covered: bridge, and the human-approval gate. Load this before any standards review."
---

# review-core

Shared rubric, finding grammar, and human-approval gate across `/PR-review` and `/review-standards`. **Never restate standards prose** — cite real IDs from `standards/` (or `docs/standards/`, or scoped `<run_dir>/checklist*.md`).

## Rubric & review order (`FUNC → SEC → PERF → REF`)
1. `standards/README.md` (or `docs/standards/README.md`) — authoritative severity ladder, non-negotiables (`NN-*`), source precedence.
2. Scoped standards (`01-functional.md`, `02-security.md`, `03-performance.md`, `04-refactor.md`) per README path table — **`02-security.md` §2 (secrets/PII) & §3 (access control) apply to every diff**. Slice-read/grep needed IDs instead of reading whole books when a scoped checklist exists.
3. Repo conventions: `AGENTS.md`, `CLAUDE.md`, `CONTRIBUTING.md`, `docs/adr/**`.
Order: **FUNC** (correctness vs spec/callers) → **SEC** (authz/exposure) → **PERF** (measured/structural only) → **REF** (smells/types/tests).

## Finding line format (one per line, most severe first)
```text
BLOCKER SEC-A01-4 src/modules/teams/teams.service.ts:84 -- team id from body is not checked against caller tenant -> resolve tenant from authenticated principal and filter by it
MAJOR   PERF-DB-1 src/modules/users/users.repository.ts:57 -- query inside loop over 200 users (N+1) -> single IN (...) query, group in memory
```
- `<SEVERITY> <ID> <path>:<line> -- <defect> -> <concrete function/filter/index/pattern fix>`
- Unverified line = drop or mark `UNVERIFIED` with what confirms it. Silent spec = `spec gap` + cited sources checked. Skip anything the project's formatter, linter, compiler/type-checker or CI already enforces.

## Severity & verdicts
- `BLOCKER` → **FAIL** (exploitable flaw, data loss/corruption, broken caller/spec behaviour, secret/PII leak, broken test contract).
- `MAJOR` → **FAIL** until fixed or owner-accepted (missing validation/authz edge case, N+1/bottleneck, regression risk, missing required test, resource leak, `SEC-AI-*` silent catch/hallucinated API).
- `MINOR` → **PASS WITH WARNINGS** (maintainability smell, duplication, avoidable work).
- `NIT` → no verdict change.
Overall verdict (`PASS` | `PASS WITH WARNINGS` | `FAIL` / `NEEDS CHANGES`) follows the worst standard; report all four even when clean (`FUNC: PASS`).

## `covered:` category bridge
Flows using internal categories open with `covered: <cats>` (coverage claim, not a finding) and map to `standards/`:
`REG` → `FUNC` (`FUNC-3`,`FUNC-7`) · `TEST` → `FUNC` (`FUNC-5`) · `CPLX` → `REF`/`PERF` · `SIMP` → `REF` · `SEC` → `SEC`.

## Human approval gate (all writing flows)
1. **Preview first** (severity, ID, `path:line`, inline vs summary placement, issue, fix).
2. **Wait for explicit human approval** (apply any drop/downgrade/reword edits and re-preview).
3. **Post only via the flow's guarded backend script.** Reviews are advisory; humans approve and merge.

## Report block (no prose preamble/disclaimers)
```text
FUNC: PASS | PASS WITH WARNINGS | FAIL
SEC:  ...
PERF: ...
REF:  ...

<finding lines, most severe first, or none>

Verdict: PASS | PASS WITH WARNINGS | FAIL
Evidence: <commands run / files inspected>
```
