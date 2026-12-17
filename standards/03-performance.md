# Standard 3 — Performance (`PERF`)

Definition: the change does the necessary work once, bounded, on the right tier, with evidence that it
meets the budget. Performance findings need a measurement or a structural proof (query count, loop depth,
payload size, bundle delta, render count) — never a hunch.

---

## 1. Rules of engagement

1. **Measure or prove structurally before optimizing.** No speculative caching, indexing, memoization or concurrency complexity.
2. **Know the path.** Distinguish hot paths (per-request, per-row, per-render) from cold paths (CLI, one-off admin action). Hot-path defects are `MAJOR`/`BLOCKER`; cold-path micro-optimizations are `NIT` at most.
3. **State the budget.** Every finding cites the target budget (§2) and the actual or structurally derived cost.
4. **Bound everything.** Query rows, payload bytes, in-flight concurrency, retries, in-memory caches and UI list renders.
5. **Dimension matters.** State `n` (rows, items, tenants, bytes): `O(n²)` over 10 fixed items is fine; `O(n)` network/DB round-trips over user data is an N+1 defect.
6. **Never trade away correctness or security.** Cross-tenant cache sharing or dropping transactional consistency is a defect, not an optimization.

## 2. Working budgets (defaults unless the project spec sets stricter SLAs)

| Surface | Budget |
|---|---|
| API read p95 (server execution, excluding client network) | ≤ 300 ms |
| API mutation p95 (excluding async external side effects) | ≤ 500 ms |
| DB round trips per request | ≤ 10; **0** N+1 query loops |
| List endpoint default / max page size | 25–50 default / ≤ 100 max (large exports stream/cursor-page) |
| List response payload | ≤ 100 KB typical; no unbounded `SELECT *` over wide rows |
| Web route JS bundle | ≤ 10% regression vs route baseline; heavy libraries lazy-loaded |
| Core Web Vitals (mobile p75) | LCP ≤ 2.5 s · INP ≤ 200 ms · CLS ≤ 0.1 |
| Serverless / container cold start | ≤ 2 s additional startup latency |
| Background / scheduled job | Bounded batch size per run, resumable/idempotent, zero full-table memory load |

## 3. Database (`PERF-DB`)

- **`PERF-DB-1` N+1 queries.** Any query executed inside a loop (`for`, `map`, `Promise.all` over rows) or lazy-loaded per item. Fix: batch with one `IN (...)` / `ANY(...)` query and group in memory, or use a single `JOIN` / CTE.
- **`PERF-DB-2` Index coverage.** Every filter, join key and sort column on a hot query is backed by an index matching `(equality columns, range column, sort column)` (plus partial index predicates where applicable). A hot query scanning a growing table without an index is `MAJOR`; an unused index is `MINOR`.
- **`PERF-DB-3` Pagination.** Every collection endpoint enforces bounded pagination (`limit`/cursor) with a deterministic `ORDER BY` (including unique tie-breaker column); avoid expensive `COUNT(*)` total queries unless required by the UI.
- **`PERF-DB-4` Projection.** Project only required columns on hot paths; avoid `SELECT *` on wide tables or blobs, and never load entire tables into application memory to filter in code.
- **`PERF-DB-5` Database-side aggregation.** Compute `COUNT`, `SUM`, `AVG`, `GROUP BY` and top-k filtering in SQL rather than transferring raw rows to aggregate in application memory.
- **`PERF-DB-6` Transaction scope.** Keep transactions short and purely database-bound: never perform HTTP calls, email delivery or file uploads inside an open DB transaction, and use multi-row batch inserts/updates instead of per-row statements.
- **`PERF-DB-7` Query execution plan.** Modified or complex hot queries should be verified with `EXPLAIN (ANALYZE, BUFFERS)` against representative data volumes to rule out sequential scans, sort spills and nested-loop explosions.
- **`PERF-DB-8` Connection hygiene.** Release pooled connections/cursors promptly, avoid long-lived idle transactions, and size connection pools within database instance limits.
- **`PERF-DB-9` Lock-safe migrations.** Schema changes on large live tables use non-blocking patterns (nullable column → batched backfill → constraint; `CREATE INDEX CONCURRENTLY` where supported) to prevent downtime locks.

## 4. API / backend (`PERF-API`)

- **`PERF-API-1` Sequential independent I/O.** Independent async operations run concurrently (`Promise.all` / structured concurrency); serial `await` chains for unrelated I/O on a hot path are `MAJOR`.
- **`PERF-API-2` Bounded concurrency.** Never fan out unbounded concurrent tasks (`Promise.all` / goroutines / threads) over user-controlled array sizes; enforce a concurrency semaphore/chunk limit and per-call timeout.
- **`PERF-API-3` Middleware / guard overhead.** Per-request middleware (auth, logging, serialization) stays lightweight and avoids uncached external network calls on every request.
- **`PERF-API-4` Serialization cost.** Map/serialize DTOs once at the service/controller boundary; avoid repeated deep cloning or heavy reflection transforms over thousands of objects.
- **`PERF-API-5` Safe caching.** Every cache key includes all authorization and tenant/filter dimensions, defines an explicit TTL + invalidation path, and caps max entries (LRU/TTL). Never cache tenant- or role-scoped data under a global key.
- **`PERF-API-6` Payload discipline.** Omit unused fields and deeply nested relations from list endpoints; stream or compress large downloads/exports.
- **`PERF-API-7` Startup / cold start.** Avoid heavy synchronous initialization or importing dev/test toolchains on production startup paths; lazy-load rarely used heavy modules.
- **`PERF-API-8` External service resilience.** Outbound HTTP/RPC calls set explicit connect/read timeouts, bounded retries with jittered backoff (never retrying 4xx validation/auth errors), and move non-critical notifications off the synchronous response path where possible.

## 5. Web / frontend (`PERF-WEB`)

- **`PERF-WEB-1` Server/client boundary.** Keep non-interactive data rendering on the server/static layer where supported; push client-interactive components (`"use client"` / islands) to leaf nodes rather than promoting entire pages.
- **`PERF-WEB-2` Network waterfalls.** Start independent data fetches in parallel and stream/suspend slow subtrees so a single slow query does not block initial shell rendering.
- **`PERF-WEB-3` Client bundle weight.** Lazy-load heavy client dependencies (charts, rich editors, PDF/code viewers) via dynamic imports; avoid barrel `index` imports that defeat tree-shaking and duplicate libraries.
- **`PERF-WEB-4` Render efficiency.** Use stable unique item keys (never array indices on mutable lists), derive state during render instead of cascading `useEffect` state syncs, virtualize large lists/tables, and debounce rapid filter/search inputs.
- **`PERF-WEB-5` Client query caching.** Configure sensible `staleTime`/cache lifetimes, seed initial server data to prevent duplicate mount refetches, and invalidate specific query keys rather than clearing the entire cache.
- **`PERF-WEB-6` Media & layout stability.** Size images/embeds explicitly to prevent layout shift (CLS), lazy-load below-the-fold media, prioritize only the LCP asset, and optimize web font loading.
- **`PERF-WEB-7` Cache safety.** Never cache authenticated or personalized responses in public CDN/shared caches; keep `Cache-Control: no-store` (or `private`) on user-specific data.
- **`PERF-WEB-8` Main-thread responsiveness (INP).** Keep event handlers fast; move heavy sorting/filtering/aggregation over thousands of records to the backend, Web Workers, or precomputed indexes.

## 6. Algorithms & memory (`PERF-ALG`)

- **`PERF-ALG-1`** Reason explicitly about time and space complexity in `n` using realistic production cardinalities.
- **`PERF-ALG-2`** Replace repeated inner linear scans (`Array.find` / `includes` / `filter` inside a loop → `O(n·m)`) with a prebuilt `Map` or `Set` (`O(n + m)`).
- **`PERF-ALG-3`** Avoid full-collection in-memory sorting when fetching top-k items — use database `ORDER BY … LIMIT` or a bounded heap.
- **`PERF-ALG-4`** Eliminate quadratic allocations on hot paths (e.g. `[...acc, item]` inside `reduce`, repeated deep clones, or chained full-array copies over large collections).
- **`PERF-ALG-5`** Prevent memory leaks and unbounded growth: module-level `Map`/array caches, event listeners, timers and streams must have explicit cleanup, bounds or LRU/TTL eviction.
- **`PERF-ALG-6`** Guard recursive algorithms against user-controlled depth (prefer iterative traversal or enforce an explicit max depth).

## 7. Infrastructure & runtime (`PERF-INF`)

- **`PERF-INF-1`** Compute sizing (CPU, memory, request concurrency, min/max replicas) matches workload characteristics; user-facing services allow horizontal scaling (`max_instances > 1`).
- **`PERF-INF-2`** Database instance tier and connection pool ceilings match peak service concurrency (`pool_size × max_replicas`); never scale hardware purely to mask an application N+1 bug.
- **`PERF-INF-3`** Batch/cron jobs process records in bounded pages/chunks with checkpointing rather than loading entire tables in a single run.
- **`PERF-INF-4`** Co-locate compute, database and storage in the same region/zone posture to avoid unnecessary cross-region latency and egress charges.
- **`PERF-INF-5`** Enable CDN/edge caching strictly on immutable static assets and explicitly public content.
- **`PERF-INF-6`** Production container images use multi-stage builds shipping only runtime artifacts (excluding dev dependencies, test fixtures and build caches).
- **`PERF-INF-7`** Terraform capacity/sizing changes (compute CPU/memory/scaling, database tier/flags in `*.tf`) document the workload rationale and confirm via `terraform plan` whether changes apply in-place or trigger instance recreation.

## 8. Measurement toolkit

| Question | Evidence |
|---|---|
| Query count / N+1? | SQL query logger, OpenTelemetry trace spans, or repository call-count assertion in tests |
| Query plan quality? | `EXPLAIN (ANALYZE, BUFFERS)` output and index definitions |
| Endpoint latency? | Structured request duration logs, trace spans, or local load benchmark against seeded data |
| Client bundle impact? | Production build route/chunk size diff and browser DevTools Network panel |
| Render bottleneck? | Framework profiler / Chrome Performance flamegraph / INP breakdown |
| Scaling behaviour? | Compare query/operation counts at `10×` input size (assert operation counts, not flaky wall-clock sleeps) |

## 9. How to report

```
MAJOR PERF-DB-1 src/modules/users/users.service.ts:88 -- 1 query per user inside loop (200 users = 201 DB round trips, budget ≤10) -> batch fetch with one WHERE user_id IN (...) query and group in memory
MINOR PERF-WEB-3 web/reports/page.tsx:9 -- charting library imported eagerly (+180 KB initial JS) -> lazy-load chart component with dynamic import
```

Include concrete numbers (`n`, round-trips, KB, ms) or structural proof. Vague "might be slow" comments are dropped.

## 10. Automatic FAILs

- N+1 database or RPC query inside a request-handling loop, or an unbounded table read/export.
- New collection/list endpoint missing pagination or an upper `limit` cap.
- Unbounded concurrent fan-out over user-sized input, or outbound network call with no timeout.
- Shared cache keyed without tenant/user authorization scope (also `SEC-A01`).
- Entire page/tree converted to client-only rendering unnecessarily, regressing bundle and initial load.
- Speculative database index or cache layer added with zero query or workload justification.
- Retry loop without a maximum attempt cap and backoff.
- Trivially independent hot-path I/O awaited serially, or blocking synchronous work freezing UI/server event loops.
