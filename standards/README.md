# Engineering code standards — agent reference (index)

Four standards every agent judges code against: **Functional · Security · Performance · Refactor**.
Every review finding must name one standard ID from these files and one `path:line`.

## How to load this reference

1. Read this index (always).
2. Load only the standards that match the diff scope — they are long on purpose.

| Scope (changed paths) | Load |
|---|---|
| Backend / API / database (`src/**`, `api/**`, `server/**`, `services/**`, `packages/**`, `migrations/**`) | `01-functional.md`, `02-security.md`, `03-performance.md`, `04-refactor.md` |
| Web / frontend (`web/**`, `frontend/**`, `client/**`, `ui/**`, `apps/web/**`) | `01-functional.md`, `02-security.md`, `03-performance.md`, `04-refactor.md` |
| Infra / CI (`infra/**`, `terraform/**`, `.github/**`, `.circleci/**`, `Dockerfile*`, `scripts/**`, `k8s/**`, `helm/**`) | `01-functional.md` (parity), `02-security.md` (§2, §8–§9), `03-performance.md` (§7) |
| **Terraform:** `**/*.tf`, `*.tfvars`, `.terraform.lock.hcl` (anywhere, incl. `infra/**`) | add `01-functional.md` §6A, `02-security.md` §8A (`SEC-TF-*`), `03-performance.md` `PERF-INF-7`, `04-refactor.md` §6A (`REF-TF-*`) |
| `specs/**`, `docs/**` | `01-functional.md` (§1–§3) |
| Any diff | `02-security.md` §2 (secrets/PII) and §3 (access control) are never optional |

Do not restate the standards in a report. Cite the ID and the evidence.

## Severity (same scale everywhere)

| Severity | Meaning | Effect on verdict |
|---|---|---|
| `BLOCKER` | Exploitable flaw, data loss/corruption, broken existing behaviour, wrong result vs the spec, secret/PII exposure, broken existing test contract | FAIL — must fix before merge |
| `MAJOR` | Missing validation, missing authorization edge case, real bottleneck, N+1, regression risk, missing required test, resource leak | FAIL until fixed or explicitly accepted by the owner |
| `MINOR` | Smell that raises maintenance cost, avoidable work, weak naming, duplicated logic | PASS WITH WARNINGS |
| `NIT` | Minor clarity or idiom not covered by the project's formatter/linter/type-checker | No verdict change |

One standard may be `FAIL` while another passes. Overall verdict is `FAIL` if any standard fails.
Report all four standards, even when a standard has no findings (`FUNC: none`).

## Finding line format

```
BLOCKER SEC-A01-4 src/modules/teams/teams.service.ts:84 -- team id from body is not checked against the caller's tenant -> resolve tenant from the authenticated principal, then filter by it
MAJOR   PERF-DB-1 src/modules/users/users.repository.ts:57 -- query inside a loop over 200 users (N+1) -> fetch with one IN (...) query, then group in memory
MINOR   REF-3 web/dashboard/components/table.tsx:120 -- 74-line component with 4 nested conditionals -> extract row renderer + guard clauses
```

Rules:
- One finding per line, most severe first, no prose paragraphs.
- `issue` states the defect, not the topic. `fix` must be concrete (function, filter, index, pattern).
- If you cannot name the line, you have not verified the finding — drop it or mark it `UNVERIFIED` and say what would confirm it.
- Never invent a requirement. If the spec is silent, say `spec gap` and cite what you checked.
- Do not report what the linter, formatter, compiler/type-checker or CI already enforces.

## Categories recorded by other review flows (`covered:`)

Some flows record findings under their own category names and open with `covered: <categories>`.
Translate them instead of inventing a second rubric — this file stays authoritative:

| Recorded category | Standard |
|---|---|
| `REG` — regression risk | `FUNC` (`FUNC-3`, `FUNC-7`) |
| `TEST` — missing or hollow test | `FUNC` (`FUNC-5`) |
| `CPLX` — complexity / cost vs the plan | `REF` (or `PERF` when it is really time/space) |
| `SIMP` — needless abstraction, duplication, dead code | `REF` |
| `SEC` — OWASP / access control | `SEC` |

`covered:` is a coverage claim ("these categories were checked"), never a finding.

The shared review contract — format, severity ladder, verdict map, review order and the
human-approval gate — lives in `.opencode/skills/review-core/SKILL.md`. Every review path loads it
and adds only its own transport.

## Non-negotiables (fast pre-check)

1. Every non-public endpoint enforces explicit authentication and deny-by-default authorization; never trust client-asserted roles or identity claims without server-side verification.
2. Soft-delete or tenant-scoping predicates required by the data model are enforced on every query; destructive hard deletes are explicit and justified.
3. Both role-based (RBAC) **and** object-level ownership/tenancy checks run in the domain/service layer, not only at the HTTP/controller boundary.
4. No secret, credential, token, API key or personal data (PII) in URLs, logs, error bodies, test snapshots or committed fixtures.
5. All database and command inputs use parameterized queries/APIs; no string-concatenated SQL/shell; no automatic schema sync in production.
6. Every persistent schema change ships with a forward-compatible, versioned migration committed in the same change.
7. Dependencies, container images and CI actions use pinned versions and committed lockfiles; never hand-edit generated lockfiles.
8. Public/unauthenticated route exemptions and auth-bypass flags require explicit owner approval and never ship enabled in production configuration.
9. User-scoped or authenticated responses are never stored in shared/public caches without tenant- and principal-scoped cache keys.
10. Public/shared contracts and exported APIs carry explicit types or schemas; unsafe `any`/unchecked casts/non-null assertions at trust boundaries are rejected.
11. Multi-step mutations run inside explicit transactions or idempotent workflows so retries and partial failures never corrupt state.
12. Behaviour-preserving refactors never weaken or rewrite assertions to force green tests; bugs discovered during refactoring are reported or fixed separately.

## Sources of truth (highest first)

1. Feature specifications, acceptance criteria, and approved design plans (`specs/**`, `docs/**`, issue/ticket requirements).
2. Architecture Decision Records (`docs/adr/**`) and repository architecture documentation.
3. Repository agent & contributor instructions (`AGENTS.md`, `CLAUDE.md`, `CONTRIBUTING.md`).
4. Operational & security policies (testing strategy, observability, secret/dependency/container scanning).
5. The commit/PR description — intent only, never proof of correctness.
6. External industry baselines: OWASP Top 10:2025, OWASP API Security Top 10, Refactoring.Guru, and cloud/Terraform provider best practices. External references never override an explicit documented repository decision; report conflicts as findings.

Conflict rule: the higher source wins; report the conflict as a finding instead of picking silently.
Never "fix" a documented deliberate architectural choice without explicit approval.

## Standards index

| File | Covers | IDs |
|---|---|---|
| [`01-functional.md`](./01-functional.md) | Correctness vs spec, contracts, domain invariants, regression | `FUNC-*` |
| [`02-security.md`](./02-security.md) | OWASP Web + API, cloud/infra, CI/CD, secrets/PII, AI codegen guardrails | `SEC-*` |
| [`03-performance.md`](./03-performance.md) | DB, API, web, algorithmic, and infra budgets & structural proofs | `PERF-*` |
| [`04-refactor.md`](./04-refactor.md) | Smells, Refactoring.Guru techniques, design patterns, type safety, layering | `REF-*` |

## Checklist workbook

[`standards-checklist.xlsx`](./standards-checklist.xlsx) is the machine-readable form of this folder: one
row per checkable rule (ID, standard, section, requirement, default severity, scope `any|api|web|infra`,
plus blank Status/Evidence/Notes columns). `pr_review.py prepare` selects the rows that apply to the PR and
`pr_review.py checklist` tracks each as MET / NOT_MET / NA. It is generated — after editing a standard run
`python3 standards/build_checklist.py` (needs `openpyxl`) and commit the workbook with it.

## Review order

1. **FUNC** — does it do what the spec says, without breaking callers? (A functionally wrong change cannot pass on style.)
2. **SEC** — access control and data exposure first, then everything else.
3. **PERF** — only measured or structurally provable issues.
4. **REF** — quality, patterns, tests; never at the cost of the three above.

## Maintenance

When a repository convention changes (new auth guard, new schema rule, new CI gate), update the owning standard in the same PR.
