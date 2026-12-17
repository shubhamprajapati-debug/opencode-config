# Standard 1 — Functional correctness (`FUNC`)

Definition: the changed code produces the result the specification promises, for every caller and
every documented edge case, without breaking anything that already worked. A functionally wrong change
cannot pass review on style, security or performance grounds.

---

## 1. Source map — read before judging

| Source | What it proves |
|---|---|
| `specs/**`, design docs, issue/ticket spec | Problem, scope, non-goals, acceptance criteria |
| User scenarios / acceptance test plans | User journeys and measurable acceptance criteria |
| `docs/adr/**` and architecture docs | Architecture, trust model, authorization matrix, data model decisions |
| `AGENTS.md`, `CLAUDE.md`, `CONTRIBUTING.md` | Layering, naming, framework and testing conventions |
| Testing & observability docs | Test coverage expectations and telemetry contracts |
| PR body / commit messages | Intent and user-visible promise (never proof on its own) |

If two sources disagree, apply the precedence in `README.md` and record `FUNC-6 spec gap`.

## 2. Procedure

1. **Extract the contract.** List every acceptance criterion (AC) and every changed behaviour in one
   line each. Include non-goals — a change that exceeds the spec is a finding (`FUNC-2`).
2. **Map AC → code → test → evidence.** Each AC needs a `path:line` and a test that would fail if the
   code were reverted. No test for application behaviour = `FUNC-5`.
3. **Walk the changed symbols.** For every exported function, DTO/schema, route, database column or response
   field the diff touches, locate all callers (`git grep` / ripgrep) and confirm they still hold (`FUNC-3`).
4. **Check the contract surface** (§4), then the domain invariants (§5).
5. **Check edge cases** (§7) — missing, empty, duplicated, stale, cross-tenant, concurrent.
6. **Record** findings with IDs and evidence, then verdict.

## 3. IDs

| ID | Meaning | Typical severity |
|---|---|---|
| `FUNC-1` | AC not implemented, partially implemented, or implemented differently from the spec | BLOCKER |
| `FUNC-2` | Out-of-scope change or undocumented behaviour change | MAJOR |
| `FUNC-3` | Regression: caller, shared contract or consumer relies on the old behaviour | BLOCKER |
| `FUNC-4` | Contract mismatch: path, method, status, payload schema, field name/type, error code | BLOCKER / MAJOR |
| `FUNC-5` | Missing or hollow test for changed application behaviour | MAJOR |
| `FUNC-6` | Spec ambiguity or contradiction; needs an explicit decision | MAJOR |
| `FUNC-7` | Data integrity: wrong transaction boundary, lost write, duplicate write, broken soft-delete/tenant scope | BLOCKER |
| `FUNC-8` | Environment/deploy-order assumption that breaks rolling deploys, staging, or production | MAJOR |

## 4. Contract surface (check exactly)

**API**
- Route path, HTTP method/RPC verb and status codes match the documented contract and client consumers.
- Request inputs are validated against an explicit schema/DTO; unknown or unpermitted fields are stripped or rejected rather than passed straight to storage.
- Responses serialize through an explicit allowlist/DTO/view-model so internal database columns never leak by accident.
- Pagination, sort and filter parameters enforce defaults, upper bounds and deterministic tie-breaker ordering.
- Error semantics are consistent and accurate: 400 validation, 401 unauthenticated, 403 unauthorized, 404 not found/not visible, 409 conflict, 429 rate-limited; never 500 for expected client input.
- Response envelope format remains consistent across endpoints; never wrap or unwrap responses ad hoc on a single endpoint.

**Shared types**
- Contracts shared across services/packages live in the designated shared schema/types module and compile cleanly across all consumers.
- Exported functions, endpoints and service interfaces declare explicit parameter and return types; avoid duplicate divergent local definitions.
- Breaking field renames or removals update every producer, mapper and consumer in the same change (or follow an explicit expand-and-contract rollout).

**Web**
- Data fetching runs on the appropriate boundary (server vs client) without leaking server-only modules or credentials into client bundles.
- Async framework primitives (request headers, cookies, route params, search params) are properly awaited and typed.
- URL query/filter state encodes only non-sensitive parameters (never PII or tokens).
- Loading, empty, error and unauthorized UI states are all handled deliberately.

## 5. Domain invariants (verify against the codebase)

| Area | Invariant |
|---|---|
| Authorization | Every route/handler declares its access policy; both role checks **and** object-level ownership/tenancy checks execute in the service/domain layer. |
| Data scoping & masking | Field-level redaction/masking and tenant filtering run consistently across every read path (list, detail, export, search). |
| Soft delete / lifecycle | Entities using soft-delete or archival flags are filtered consistently across reads, auth lookups and uniqueness checks. |
| Transactions | Multi-row or multi-aggregate writes execute inside a single transaction (`tx`) propagated to all participating repositories; no external network I/O runs mid-transaction. |
| State transitions | Lifecycle state changes (create → activate → role/permission update → archive/delete) keep join tables, caches and active sessions consistent. |
| Audit trail | Security-sensitive and administrative mutations record structured audit events consistently with sibling operations. |
| Aggregations & metrics | Rollups and analytics respect tenant/role scope, time-zone/period boundaries, and filter combinations without double counting. |
| Rate limits & quotas | Mutation and expensive endpoints enforce rate limits or quotas sized to the business operation. |
| Idempotency | Retries, webhook deliveries and scheduled jobs are idempotent per key/window and do not emit duplicate side effects. |

## 6. Regression & compatibility

- Function signature, return shape, error type or nullability changed ⇒ inspect every caller across services, UI clients, background workers and tests.
- Database column/table added, renamed or dropped ⇒ migration exists, preserves ordering, backfills safely, and avoids table-locking hazards on live traffic (expand → backfill → contract).
- Rolling deploy compatibility: frontend/backend or producer/consumer skew during rollout must tolerate both old and new versions unless coordinated deployment is explicitly specified.
- Auth middleware, header, or route-guard changes are verified across gateways/proxies, application handlers, tests and infrastructure config.
- Existing test coverage is never deleted or weakened silently to make a failing build pass.

## 6A. Terraform changes (apply when `*.tf`, `*.tfvars` or `infra/**` change)

Docs: [Terraform on Google Cloud](https://docs.cloud.google.com/docs/terraform) · [basic commands](https://docs.cloud.google.com/docs/terraform/basic-commands) ·
[import](https://docs.cloud.google.com/docs/terraform/resource-management/import) · [cross-configuration communication](https://docs.cloud.google.com/docs/terraform/best-practices/cross-config-communication) ·
[working with Google Cloud resources](https://docs.cloud.google.com/docs/terraform/best-practices/working-with-resources). For infrastructure, "functionally correct"
means the plan does exactly what the spec/ticket says and nothing else.

- `terraform fmt -check`, `terraform validate` and a reviewed `terraform plan` for every affected environment are in the
  PR evidence; "it applies" is not evidence that the plan is right.
- The plan contains only the intended changes: no unexpected `destroy` or `replace` (`-/+`), and no change to IAM, ingress,
  firewall, networking or `deletion_protection` that the spec does not mention (`FUNC-2`).
- Stateful resources (databases, storage buckets, secrets) are never replaced by a rename or a changed immutable argument; a rename
  uses a `moved` block (or an agreed `terraform state mv`) so the plan shows no destroy/create.
- Variables and outputs are a contract: removing or renaming one breaks callers; adding a variable with a default is
  compatible. Check every root module and environment stack that consumes the module.
- Apply order and parity are respected (module → shared → staging → prod) and the change tolerates the application
  version before and after rollout (`FUNC-8`); environment-specific values come from variables, not copied literals.
- Imported or pre-existing resources reconcile to a no-op plan (`import` block or `terraform import`) before any other change.
- Cross-configuration references (remote state outputs, data sources) still resolve in every environment.

## 7. Edge-case catalogue (walk it explicitly)

| Class | Cases to confirm |
|---|---|
| Missing | header absent, payload empty, optional field omitted vs `null` |
| Empty | zero rows, empty collection, empty array passed to `IN (...)` query |
| Identity | unknown principal, deactivated/deleted user, stale role claim after permission change |
| Tenancy | resource ID belonging to another tenant/account, guessed UUID/ID, self-modification edge cases |
| Duplicates | double submit, network retry, duplicate key, concurrent conflicting writes |
| Boundaries | period start/end, time zones, leap day, `0` / negative / max integer, max page size |
| Text | Unicode, surrogate pairs, very long strings, whitespace-only input, HTML/CSV formula payloads |
| Upload | wrong MIME/magic bytes, oversized payload, empty file, path traversal in filename |
| Failure | DB error mid-transaction, downstream API/email timeout, partial batch failure |
| Scale | 1 item and 10k items return the expected shape within latency and memory bounds |

## 8. Verification (evidence, not opinion)

Run the repository's unit/integration tests, type-checker, linter and build for every touched module and cite the exact commands and results. "Tests exist" is not evidence that they cover the acceptance criteria — name the test case and the assertion that would fail if the change broke.

## 9. Anti-patterns that must fail the review

- Green test suite with tautological or hollow assertions (`expect(x).toBeDefined()` for the entire contract).
- Existing test modified to assert the new (broken) behaviour without an approved requirement change.
- Acceptance criterion marked complete because a UI component renders without verifying the data round-trip.
- New public endpoint or exported module returning untyped `any`/raw dictionaries instead of an explicit contract.
- Domain query omitting required tenant or soft-delete filters because "the ID came from our own UI".
- Catch-all `try/catch` that silently turns a real operational or authorization error into `[]`, `null`, or `200 OK`.
- Applied database migration edited in place, or schema model updated without committing its migration.
