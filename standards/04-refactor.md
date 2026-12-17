# Standard 4 — Refactor & code quality (`REF`)

Definition: the code is the smallest, clearest form that satisfies Functional, Security and Performance
standards, respects module/layer boundaries and strict typing, and is safe for the next engineer to change.
Grounded in [Refactoring.Guru](https://refactoring.guru/refactoring) (smells, techniques, design patterns).

Two hats rule: a change is **either** behaviour-preserving refactoring **or** a feature/bugfix. Mixing large
structural rewrites with behaviour changes makes diffs unreviewable — flag it (`REF-1`).

---

## 1. Boundaries

- **`REF-1`** Behaviour is preserved during refactoring. Do not mix hidden feature changes or rewrite test assertions to force a refactor green; report or separate discovered bugs.
- **`REF-2`** Establish a green test baseline first; when legacy code lacks coverage, add characterization tests before restructuring.
- **`REF-3`** Prefer small, composable, verifiable steps over monolithic 600-line single-commit rewrites.
- **`REF-4`** Stay within scope: no unrelated formatting churn, unrequested dependency upgrades, or unapproved public contract/schema renames outside touched modules.
- **`REF-5`** Simplicity wins: introduce an abstraction or design pattern only when it eliminates a concrete smell across real callers and leaves the codebase smaller or unmistakably clearer.

## 2. Smell catalogue → technique (Refactoring.Guru names)

### Bloaters

| Smell | Detect here | Technique |
|---|---|---|
| **Long Method** | function/method > 30 lines or > 3 nesting levels | Extract Method, Compose Method, Replace Temp with Query, Decompose Conditional |
| **Large Class** | service/module owning multiple unrelated responsibilities | Extract Class, Move Method, split by domain cohesion |
| **Long Parameter List** | > 4 parameters or boolean flag arguments | Introduce Parameter Object, Preserve Whole Object, Replace Parameter with Explicit Methods |
| **Data Clumps** | same 3+ fields passed together repeatedly (`tenantId, userId, role`) | Introduce Parameter Object / reuse domain context type |
| **Primitive Obsession** | raw `string`/`number` used everywhere for IDs, currencies, emails, states | Value object, branded/nominal type, union of literals parsed at the boundary |

### Object-orientation abusers

| Smell | Detect here | Technique |
|---|---|---|
| **Switch Statements** | repeated `switch` / `if-else` ladders over the same type/status code | Replace Conditional with Polymorphism or typed dispatch map |
| **Temporary Field** | instance field populated only for one method call | Extract Class, pass as explicit argument, Introduce Null Object |
| **Refused Bequest** | subclass overrides base methods to throw or no-op | Replace Inheritance with Delegation, extract focused interface |
| **Alternative Classes with Different Interfaces** | two helpers/services solving the same problem with mismatched signatures | Rename Method, Extract Interface, consolidate |

### Change preventers

| Smell | Detect here | Technique |
|---|---|---|
| **Divergent Change** | single file edited for unrelated concerns (HTTP parsing + SQL + email formatting) | Split Phase, Extract Class/Module, Move Method |
| **Shotgun Surgery** | one business rule tweak requires edits across 5+ files | Move Method/Field, Inline Class, centralize invariant in owning domain service |
| **Parallel Inheritance Hierarchies** | adding one domain variant forces new subclasses in two class trees | Collapse hierarchy into data + strategy/handler map |

### Dispensables

| Smell | Detect here | Technique |
|---|---|---|
| **Comments** (as deodorant) | comment narrating *what* a dense 20-line block does | Extract Method with an intention-revealing name; reserve comments for *why* |
| **Duplicate Code** | ≥ 10 lines of repeated business/mapping/validation logic | Extract Method/Module, Pull Up Method, parameterize shared helper |
| **Lazy Class** | wrapper class/layer with one trivial pass-through method | Inline Class, replace with plain function |
| **Data Class** | anemic bag of mutable fields manipulated everywhere | Encapsulate domain invariants in owning service/value type; keep DTOs immutable |
| **Dead Code** | unused exports, unreachable branches, commented-out blocks, orphan routes | Remove Dead Code completely (git history remembers) |
| **Speculative Generality** | generic framework, base class or type parameter built for a single caller ("just in case") | Collapse Hierarchy, Inline Class, delete unused hooks/options |

### Couplers

| Smell | Detect here | Technique |
|---|---|---|
| **Feature Envy** | function reaches into another module's internals more than its own | Move Method to the module that owns the data |
| **Inappropriate Intimacy** | module bypasses public interfaces to query another module's private tables/state | Hide Delegate, enforce module/layer boundaries |
| **Message Chains** | brittle `a.getB().getC().getD()` navigation across layers | Hide Delegate, expose a focused domain query |
| **Middle Man** | class/service whose methods purely forward to another object unchanged | Remove Middle Man, Inline Class |

## 3. Technique quick reference (apply the smallest one that works)

**Composing methods:** Extract Method · Inline Method · Extract Variable · Inline Variable · Replace Temp
with Query · Replace Method with Method Object · Split Temporary Variable · Remove Assignments to
Parameters · Replace Loop with Pipeline.

**Moving features:** Move Method · Move Field · Extract Class · Inline Class · Hide Delegate · Remove Middle
Man · Introduce Foreign Method (prefer fixing the owning module).

**Organizing data:** Replace Magic Literal (named constant / enum / `as const`) · Encapsulate Field · Encapsulate
Collection · Replace Primitive with Object · Replace Type Code with Union/Strategy · Replace Array with
Object · Duplicate Observed Data (eliminate duplicate state).

**Simplifying conditionals:** Decompose Conditional · Consolidate Conditional Expression · Replace Nested
Conditional with Guard Clauses · Replace Conditional with Polymorphism · Introduce Special Case (Null
Object) · Introduce Assertion (for programmer invariants only).

**Refactoring APIs:** Rename Method · Separate Query from Modifier · Parameterize Method · Replace
Parameter with Explicit Methods (eliminate boolean flags) · Preserve Whole Object · Remove Setting Method ·
Replace Constructor with Factory Function · Replace Error Code with Exception **or** typed Result union
(stay consistent within each module).

**Dealing with inheritance:** Pull Up Method/Field · Push Down Method/Field · Extract Subclass ·
Collapse Hierarchy · Replace Inheritance with Delegation · Replace Superclass with Delegate.

## 4. Patterns — only when they earn it

> Catalogue: [Design Patterns](https://refactoring.guru/design-patterns/catalog) & [TypeScript examples](https://refactoring.guru/design-patterns/typescript). Apply a pattern only when it resolves a concrete smell and earns its keep.

| Pattern (Refactoring.Guru) | Use when | Clean idiomatic shape |
|---|---|---|
| **Strategy** | branching on variant/kind keeps growing | typed handler map `Record<Kind, Handler>` or discriminated union + exhaustive switch |
| **Factory Method / Factory Function** | construction is conditional or wires dependencies | focused `createX()` factory function rather than deep factory class hierarchies |
| **Adapter** | wrapping an external SDK, webhook or third-party API | thin adapter translating external payloads → internal domain types at the boundary |
| **Facade** | shielding callers from a multi-step subsystem | concise domain service entrypoint, not an extra pass-through layer |
| **Decorator** | cross-cutting concerns (auth, logging, caching, retry) | middleware/interceptor/higher-order function wrapping the core handler |
| **Observer** | decoupled domain notifications or audit fan-out | typed event emitter or explicit subscriber list |
| **Command** | auditable, queueable or retryable operations | immutable command payload + dedicated handler |
| **Chain of Responsibility** | ordered request guards / validation stages | standard middleware/guard pipeline |
| **Template Method** | shared algorithm skeleton with pluggable step | prefer composition (pass step callbacks/strategies) over inheritance |
| **Repository** | isolating persistence queries from business rules | data-access module accepting transaction context; zero HTTP concerns |
| **Singleton** | stateless shared configuration | module-scoped constant or DI-managed instance; never global mutable state |

Do **not** introduce heavy ceremony (Abstract Factory, Builder hierarchies, Visitor, deep inheritance trees, single-implementation interfaces, or catch-all `Utils`/`Manager`/`Helper` classes) without a proven second use case.

### Rest of the catalogue (do not add by default)

> Default is **do not add**: a pattern requires a named smell, ≥ 2 real call-site variants, and net-clearer code (`REF-5`). Adding a pattern layer for one caller fails review.

| Pattern (Refactoring.Guru) | Use when | Clean idiomatic shape |
|---|---|---|
| **Abstract Factory** | families of related objects must switch together | typed factory record keyed by environment/provider |
| **Builder** | test fixtures or complex objects with many optional permutations | options object with defaults/schema parse; fluent builder for multi-variant test fixtures only |
| **Prototype** | cloning value structures | `structuredClone` or immutable copy helpers, no `.clone()` inheritance |
| **Bridge** | orthogonal abstraction and driver/provider dimensions | composition via injected driver interface, never parallel class hierarchies |
| **Composite** | recursive tree structures (folders, org trees, ASTs) | discriminated-union node type + recursive/iterative pure function |
| **Flyweight** | measured high-cardinality memory pressure | bounded LRU/TTL cache backed by profiling evidence (`PERF-ALG-5`) |
| **Proxy** | access control or lazy loading around an expensive resource | explicit middleware/guard or lazy loader; avoid magic runtime meta-proxies |
| **Iterator** | streaming or lazy traversal | native language iterators/generators (`for…of`, `yield`), no custom iterator classes |
| **Mediator** | tangled many-to-many peer coupling | coordinating application service; avoid premature in-process event buses |
| **Memento** | undo/history snapshots | immutable value snapshots or append-only audit/history log |
| **State** | state machine with distinct transitions and rules | discriminated union `{ status: ... }` + exhaustive transition function |
| **Visitor** | operations across a closed set of AST/node variants | exhaustive pattern match / `switch` with compile-time exhaustiveness check |

## 5. TypeScript & static-typing refactorings

| Bad | Refactor to | Why |
|---|---|---|
| `any` / untyped dynamic dicts | `unknown` + runtime schema/type guard | preserves compile-time safety across callers |
| unsafe `value as SomeType` | type guard, schema parse, or generic constraint | unchecked casts mask runtime shape mismatches |
| non-null assertion `value!` | guard clause, nullish coalescing `??`, or explicit check | prevents runtime `TypeError` crashes |
| runtime `enum` quirks | `as const` object + literal union (or native algebraic union) | predictable serialization and narrowing |
| boolean flag argument `save(x, true)` | options object `{ publish: true }` or explicit functions | call sites stay self-documenting |
| impossible boolean combinations (`loading`, `error`, `data?`) | discriminated union `{ status: "loading" \| "ok" \| "error" }` | makes illegal states unrepresentable |
| raw `string` for IDs/timestamps/emails | branded type or validated value type | prevents swapping parameters of the same primitive type |
| deeply nested ternaries | guard clauses / early return / lookup map / extracted helper | flat control flow |
| mutable `let` accumulator loops | `map` / `filter` / `for…of` with early return | clearer intent and fewer mutation bugs |
| manual index loop `for (let i = 0; ...)` | `for…of` or `.entries()` | eliminates off-by-one and out-of-bounds hazards |
| stringly-typed class/config concatenation | structured helper or lookup map | readable, deterministic composition |
| `try/catch` used for normal control flow | explicit pre-check or typed Result union | avoids swallowing real unexpected exceptions |
| mixed `.then().catch()` promise chains | `async / await` with structured error handling | linear stack traces and cleanup |
| implicit return types on public exports | explicit return type annotations | locks module contract and speeds type-checking (`FUNC-4`) |
| wildcard barrel `index.ts` re-exports | direct module imports | prevents circular dependencies and bundle bloat |
| class containing only static methods | plain exported module functions | idiomatic, tree-shakeable, zero boilerplate |
| copy-pasted DTO/view-model mapping | single `toResponse()` / serializer function | one source of truth for wire contracts |

## 6. Architecture & module fit

- **Transport / Controller / Handler:** HTTP/RPC parsing, auth decorators/guards, input validation, status codes. Zero business rules, zero direct database queries.
- **Service / Domain:** business invariants, relational authorization, transactions, orchestration. Split multi-phase methods when phases operate at different levels of abstraction.
- **Repository / Data Access:** persistence queries only, accepts transaction handle, returns domain/data records without HTTP concepts.
- **Shared Contracts:** cross-package schemas/types live in dedicated shared modules; internal helpers stay module-private.
- **Frontend / UI:** feature-scoped folders, server/data boundary separated from interactive leaf components, no dumping-ground `utils` files or cross-feature private imports.
- **Naming:** express domain intent (`resolveAuthorizedTenant`, not `processData`); avoid opaque abbreviations outside standard domain terms.
- **Size heuristics (flag when exceeded without clear reason):** function ≤ 30 lines · indentation depth ≤ 3 · parameters ≤ 4 · cyclomatic complexity ≤ 10 · file ≤ 300 lines · duplicated block < 10 lines.
- **Comments:** explain *why*, invariants or non-obvious trade-offs — never restate the code. Delete commented-out code; link `TODO`s to an issue/ticket.

## 6A. Terraform style (apply when `*.tf` changes)

Docs: [general style and structure](https://docs.cloud.google.com/docs/terraform/best-practices/general-style-structure) · [reusable modules](https://docs.cloud.google.com/docs/terraform/best-practices/reusable-modules) ·
[root modules](https://docs.cloud.google.com/docs/terraform/best-practices/root-modules) · [Terraform blueprints](https://docs.cloud.google.com/docs/terraform/blueprints/terraform-blueprints).
A pure Terraform refactor (rename, split, module extraction) must include `moved` blocks so `terraform plan` is a no-op.

- **`REF-TF-1`** Structure: standard module layout (`main.tf`, `variables.tf`, `outputs.tf`, `README.md`), grouping resources logically (`network.tf`, `iam.tf`) rather than one file per resource.
- **`REF-TF-2`** Naming: `snake_case` resource identifiers, singular nouns, `main` (or `this`) when single-instance, without repeating the resource type name (`google_compute_global_address.main`).
- **`REF-TF-3`** Variables: declared in `variables.tf` with explicit `type` and `description` (including units such as `_gb`, `_seconds`, and positive boolean names `enable_*`); environment-specific identifiers omit unsafe defaults.
- **`REF-TF-4`** Outputs: declared in `outputs.tf` with descriptions and `sensitive` flags where needed, referencing resource attributes rather than echoing `var.*` so dependency ordering holds.
- **`REF-TF-5`** Formatting & locals: `terraform fmt` clean; avoid nested ternaries; extract repeated expressions into `locals`.
- **`REF-TF-6`** Iteration: prefer `for_each` keyed by stable strings over index-fragile `count`; reserve `count` for boolean `enable_*` toggles (never uncomputed runtime values).
- **`REF-TF-7`** Reuse: extract copy-pasted multi-environment stacks into versioned modules; consume vetted upstream modules pinned by version rather than vendoring unmaintained forks.
- **`REF-TF-8`** Data sources & scripts: keep `data` blocks close to consuming resources; use external scripts only as a documented last resort when native provider resources do not exist.

## 7. Refactor procedure

1. Identify concrete smells in the touched scope before editing.
2. Confirm existing tests pass — or write characterization tests first if coverage is missing.
3. Apply one refactoring technique at a time and re-run type-checks + scoped tests after each step.
4. Keep public contracts and test assertions intact throughout pure refactoring commits.
5. Do a final diff review confirming net lower complexity and zero unintended behaviour changes.

## 8. Review checklist

- [ ] No unannounced behaviour, API contract, or database change hidden inside a refactoring diff.
- [ ] Every structural change addresses a real smell rather than personal stylistic preference.
- [ ] No speculative abstraction or pattern introduced for a single caller.
- [ ] Module and layer boundaries remain clean (no controller → DB shortcuts or circular imports).
- [ ] Public exports carry explicit types; zero new `any`, `!`, `@ts-ignore` / `# type: ignore`, or unchecked casts.
- [ ] Dead code, unused exports, orphan files and commented-out code blocks are deleted.
- [ ] Identifiers communicate domain intent; magic numbers/strings are named constants.
- [ ] Tests remain green and meaningful without weakened assertions.
- [ ] Formatter, linter, type-checker and scoped test suites pass.

## 9. How to report

```
MINOR REF-3 src/modules/orders/orders.service.ts:210 -- 96-line method mixing input normalization, pricing rules and persistence -> Extract Method (normalizeOrderInput, calculateOrderTotals) and keep transaction orchestration in one method
NIT   REF-TS-8 web/dashboard/components/filters.tsx:44 -- 3-level nested ternary in JSX render -> extract early-return helper or status lookup map
```

Refactor findings default to `MINOR`/`NIT`, escalating to `MAJOR` when structural defects create real bug/security hazard (duplicated diverging authorization logic, hidden behaviour mutation, or untestable god-method on a critical path).

## 10. Automatic FAILs

- Refactoring commit that silently alters runtime behaviour, public contracts, database state, or weakens existing tests.
- Duplicated authorization or security-critical business rule copied across modules instead of centralized.
- Unsafe `any`, non-null `!`, unchecked cast, or compiler-suppression directive added to bypass type errors.
- Speculative design-pattern layer or generic wrapper created for a single call site.
- God class/file (`> 300` lines mixing domains) expanded further instead of decomposed.
- Commented-out code blocks, dead endpoints, or unused exports left behind "for later".
- Boolean flag parameter added to a public function/method signature.
- Layer-boundary violation (transport/UI querying persistence directly, or data layer importing HTTP/UI modules).
