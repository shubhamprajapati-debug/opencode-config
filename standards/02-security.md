# Standard 2 — Security (`SEC`)

Definition: the change preserves trust boundaries, exposes nothing it should not, validates
everything at the boundary, fails closed, and keeps dependencies, CI/CD and infrastructure least-privileged.
Security findings outrank performance and style findings.

**Baseline:** OWASP Top 10:2025, OWASP API Security Top 10 (2023), OWASP ASVS L2, cloud security
best practices, and [Terraform on Google Cloud](https://docs.cloud.google.com/docs/terraform) (for `*.tf` changes). Cite the control you checked.

---

## 1. Threat model (read once, apply everywhere)

| Asset | Who can reach it | Control |
|---|---|---|
| User identity & session claims | Internet → Edge/App → Backend | Verified session/token, server-side role lookup, deny-by-default RBAC |
| Tenant & business data | Authenticated principals | RBAC + object-level tenancy/ownership checks + field redaction |
| Primary databases & caches | Private network workloads only | Private networking, secret-managed credentials, TLS, no public ingress |
| Internal services & workers | Authorized internal callers / schedulers | Internal ingress + service-to-service authentication (OIDC/mTLS) |
| Artifacts & dependencies | CI/CD and package/container registries | Pinned versions, frozen lockfiles, vulnerability & secret gates, SBOM |
| Logs, metrics & traces | Operators & observability pipeline | Structured redaction, zero PII, zero secrets |

Attacker positions to reason about: anonymous internet caller, authenticated low-privilege user (default assumption), lateral movement inside the network, compromised third-party dependency, and untrusted PR/CI input.

## 2. Secrets, credentials, PII (always check — no exceptions)

- **`SEC-A02-1`** No secret, API key, token, password, private key, connection string or sensitive internal URL in code,
  tests, fixtures, snapshots, Dockerfiles, Terraform, CI config or commit history. Inject via environment / secret manager only.
- **`SEC-A02-2`** No personal data (email, full name, phone, government ID, auth token) in URL paths or query strings —
  URLs are recorded unredacted by proxies, load balancers, browser history and trace spans. Pass sensitive lookup fields in headers or request bodies.
- **`SEC-A09-1`** No PII, tokens, cookies, `Authorization` headers or raw sensitive payloads in logs, error responses, trace attributes,
  `console.*` or exception messages. Use structured logging with explicit redaction allow/deny lists.
- **`SEC-A09-2`** Local-only auth/verification bypass flags (e.g. `SKIP_AUTH`, `SKIP_OIDC_VERIFICATION`, `DISABLE_TLS`) must never appear in
  Terraform, cloud deployment manifests, Dockerfiles or CI environments.
- **`SEC-A04-1`** Never log or echo the value of a secret, token or signature when verification fails.
- **`SEC-A02-3`** Test fixtures and seeds use synthetic data only; never commit sanitized or raw production exports.

## 3. Access control (`A01` — the highest-value review)

**Route-level**
- **`SEC-A01-1`** Every route/endpoint enforces deny-by-default authentication and explicit role/permission guards; marking an endpoint public requires documented justification and owner approval.
- **`SEC-A01-2`** Auth-guard or caller-verification exemptions are restricted to minimal health/readiness probes or explicitly signed webhook endpoints.
- **`SEC-A01-3`** Relational and tenant rules ("own account", "member of team") are enforced inside the service/domain layer, not solely via coarse route-level role decorators.
- **`SEC-A01-4` (BOLA/IDOR)** Every object ID from path, body or query is resolved **through** the caller's authorized scope in the query predicate (`WHERE id = :id AND tenant_id = :callerTenantId`), never fetched globally first and checked afterward.
- **`SEC-A01-5` (BFLA / Mass Assignment)** Never bind client-supplied privilege fields (`role`, `tenantId`, `accountId`, `isAdmin`, `ownerId`) from request bodies. Privileged state transitions use dedicated authorized endpoints.
- **`SEC-A01-6` (SSRF)** Outbound server-side HTTP requests never target raw user-supplied URLs; validate scheme/host against an explicit allowlist, disable unsafe redirects, and block link-local/cloud-metadata (`169.254.169.254`), loopback, and RFC1918 private ranges.
- **`SEC-A01-7`** Web routes enforce authentication/authorization at both edge/router middleware **and** the data-fetching boundary; hiding a UI link is not access control.
- **`SEC-A01-8`** Server Actions, RPC mutations and form handlers re-verify session identity and permissions on every invocation.

**Data-level**
- **`SEC-A01-9`** Field-level confidentiality/redaction rules execute on every new read, search and export path according to the caller's role and tenancy.
- **`SEC-A01-10`** Responses use explicit DTOs/serializers; never return raw ORM/database rows exposing internal columns, password hashes, tokens or soft-delete metadata.

## 4. OWASP Top 10:2025 → engineering checks

| ID | Category | Check here |
|---|---|---|
| `SEC-A01` | Broken Access Control | §3 above; deny-by-default RBAC; tenant scoping (BOLA); mass-assignment/BFLA; SSRF |
| `SEC-A02` | Security Misconfiguration | Restrictive CORS (explicit origin allowlist, never `*` with credentials), API docs disabled in prod, security headers (HSTS, CSP, frame/content-type), `Cache-Control: no-store` on authenticated data, debug features off, no stack traces to clients |
| `SEC-A03` | Software Supply Chain Failures | Pinned dependency versions, committed lockfile, `--frozen-lockfile` / reproducible installs, SHA-pinned CI Actions, checksum-verified binaries, pinned minimal base images, vulnerability scan gates enforced |
| `SEC-A04` | Cryptographic Failures | TLS in transit, secrets in secret manager, CSPRNG (`crypto.randomUUID`/`randomBytes`/`secrets`) for tokens — never `Math.random`, modern hashing (Argon2/bcrypt/scrypt, SHA-256+), no hardcoded keys or MD5/SHA-1 for security |
| `SEC-A05` | Injection | Parameterized SQL/ORM queries only (never raw string interpolation), no shell string execution, no `eval`/`new Function`, path traversal checks, HTML/XSS escaping & sanitization, CSV formula injection protection, CRLF log/header sanitization |
| `SEC-A06` | Insecure Design | Bounded pagination/batch/upload sizes, mutation rate limiting, idempotency on retryable writes, server-side computation of prices/quotas/roles, abuse/enumeration controls, fail-closed defaults |
| `SEC-A07` | Authentication Failures | Verified tokens/sessions (signature, issuer, audience, expiry), server-side revocation/role-change enforcement, secure cookie attributes (`HttpOnly`, `Secure`, `SameSite`), brute-force throttling |
| `SEC-A08` | Software / Data Integrity Failures | Schema validation after `JSON.parse`/deserialization, HMAC/OIDC verification on webhooks & scheduled jobs, reviewed migrations, immutable artifact promotion (no mutable `latest` tags) |
| `SEC-A09` | Logging & Alerting Failures | Audit logging on authz denials and privileged mutations, zero sensitive payload leakage, preserved trace/correlation IDs, security metric/alert labels intact |
| `SEC-A10` | Mishandling of Exceptional Conditions | Guards and auth checks fail closed, `catch` blocks never convert auth/validation failures into success, global error boundary maps exceptions safely, bounded timeouts/retries/buffers, atomic rollback on partial failure |

## 5. OWASP API Security Top 10 (2023) → quick map

| API risk | Where to look |
|---|---|
| API1 BOLA | Every `:id` endpoint; database lookup scoped by authenticated tenant/owner |
| API2 Broken Authentication | Session/JWT/OIDC middleware, service-to-service auth, dev bypass guards |
| API3 BOPLA (property-level) | Strict input schemas, explicit response DTOs, no `...req.body` spread into ORM writes |
| API4 Resource consumption | Rate limits, pagination caps, payload/upload limits, query/request timeouts |
| API5 BFLA | Admin/privileged endpoints, service-layer permission enforcement |
| API6 Sensitive business flows | Account invite/onboarding, checkout/approvals, bulk exports, outbound notifications |
| API7 SSRF | Webhooks, URL previews, file fetchers, avatar/import URLs (§3, `SEC-A01-6`) |
| API8 Misconfiguration | Security headers, `no-store`, prod-disabled debug/docs routes, CORS, TLS |
| API9 Inventory | No orphan/deprecated/debug endpoints left reachable; clean removal of dead routes |
| API10 Unsafe consumption | Third-party API/webhook responses schema-validated, size-bounded, and timed out |

## 6. Web application checks

- **`SEC-WEB-1`** Baseline HTTP security headers (`Strict-Transport-Security`, `X-Content-Type-Options`, `Referrer-Policy`, `Permissions-Policy`, frame protections) remain intact.
- **`SEC-WEB-2`** Content Security Policy (CSP) avoids `unsafe-inline` / `unsafe-eval` script regressions and uses nonces/hashes where configured.
- **`SEC-WEB-3`** Client-exposed environment variables (`NEXT_PUBLIC_*`, `VITE_*`, `PUBLIC_*`) contain only non-sensitive public configuration — never server secrets or private keys.
- **`SEC-WEB-4`** Authenticated pages and user-scoped fetches disable shared caching (`no-store`) so responses never leak across sessions or CDN edges.
- **`SEC-WEB-5`** Session cookies enforce `HttpOnly`, `Secure` (in HTTPS environments) and `SameSite`; raw session secrets/tokens are not exposed to client JavaScript.
- **`SEC-WEB-6`** Post-login and navigation redirects (`returnTo`, `callbackUrl`, `next`) validate relative paths or an explicit origin allowlist to prevent open redirects.
- **`SEC-WEB-7`** Cross-Site Scripting (XSS): never inject unsanitized HTML (`dangerouslySetInnerHTML`, `v-html`, `innerHTML`), `eval`, or `javascript:` URLs; sanitize rich text with a vetted allowlist sanitizer.
- **`SEC-WEB-8`** Server Actions, form endpoints and client-callable RPCs validate payloads with a schema validator and authorize the caller before mutating state.
- **`SEC-WEB-9`** File uploads validate content type/size server-side, sanitize filenames/paths, store blobs outside executable web roots with least-privilege access, and prevent inline active content (e.g. raw user SVG/HTML).
- **`SEC-WEB-10`** Client error boundaries and empty states render safe messages without echoing SQL queries, stack traces, environment variables or internal infrastructure paths.

## 7. API / backend checks

- **`SEC-API-1`** Authentication, rate-limiting and authorization middleware/guards run in deterministic fail-closed order and are not accidentally overridden at controller/route level.
- **`SEC-API-2`** Service-to-service and token verification guards fail closed when configuration (issuer, audience, allowed principals, signing keys) is missing or invalid; never `catch` and return `true`.
- **`SEC-API-3`** Active principal validation rejects deactivated/deleted accounts and honours server-side role/permission revocations without trusting stale token claims.
- **`SEC-API-4`** Every mutation validates input through strict typed schemas/DTOs with unknown-property rejection; domain services reject untyped `any`/raw maps that bypass validation.
- **`SEC-API-5`** Zero raw SQL/command interpolation with request input; dynamic sort/filter column names are mapped through a strict server-side allowlist.
- **`SEC-API-6`** Mutation, auth-adjacent and expensive endpoints enforce explicit rate limits; batch endpoints cap item counts per request.
- **`SEC-API-7`** Request body limits, pagination caps and execution timeouts are enforced; large exports stream or paginate rather than buffering unbounded rows in memory.
- **`SEC-API-8`** Centralized exception handling maps domain errors to safe status codes and stable error payloads without leaking stack traces, SQL or internal paths.
- **`SEC-API-9`** Response serialization uses explicit allowlist DTOs/schemas so newly added database columns are excluded until deliberately exposed.
- **`SEC-API-10`** Interactive API explorers (Swagger/GraphiQL/debug endpoints) are disabled or access-controlled outside local development.
- **`SEC-API-11`** CORS is disabled on internal APIs and restricted to an explicit origin allowlist (never wildcard `*` with credentials) on browser-facing APIs.
- **`SEC-API-12`** Multi-step state mutations use database transactions and idempotency keys/constraints so retries cannot double-apply side effects.

## 7A. AI Agent & LLM Code Generation Guardrails (`SEC-AI-*`)

- **`SEC-AI-1` (Hallucinated Dependency / API)** Every imported package, function, method or SDK client must exist in the project manifest/lockfile or standard library. AI-hallucinated APIs, flags or packages are blocked.
- **`SEC-AI-2` (Silent Exception Swallowing)** No empty `catch {}` / `except: pass` or swallowed error introduced during code generation; every error must be handled deliberately, rethrown, or logged safely without leaking internals.
- **`SEC-AI-3` (Unvalidated Prompt / Tool Output Injection)** Any code consuming LLM outputs, external tool responses, or untrusted markdown/JSON must validate schemas and sanitize content before rendering, shell/SQL execution, or persistence.

## 8. Cloud / runtime / infrastructure

- **`SEC-GCP-1`** Internal services and backends restrict network ingress to internal VPC/load-balancer/authorized callers only; no accidental public internet exposure or wildcard invoker permissions.
- **`SEC-GCP-2`** Dedicated service identity per workload with least-privilege IAM roles; no primitive owner/editor/admin wildcards; CI authenticates via OIDC/Workload Identity Federation rather than static long-lived keys.
- **`SEC-GCP-3`** Secrets live in a dedicated secret manager with least-privilege accessor bindings — never in plaintext IaC variables, state literals, container build args or image layers.
- **`SEC-GCP-4`** Managed databases use private networking only (no public IP), enforce TLS in transit, retain automated backups/PITR, and enable deletion protection in production.
- **`SEC-GCP-5`** Network firewall and security-group rules follow least privilege (no `0.0.0.0/0` on internal ports); connectivity issues are never worked around by opening resources to the public internet.
- **`SEC-GCP-6`** Object storage buckets and artifact registries block public access (`allUsers` / `allAuthenticatedUsers` / public ACLs) and enforce IAM access control.
- **`SEC-GCP-7`** Audit logs, security sinks, alerting policies and deletion protections remain enabled; never disable controls to unblock a deployment.
- **`SEC-GCP-8`** Environment parity: staging and production share identical security posture (auth, ingress, TLS, secret handling), differing only in capacity/retention sizing.
- **`SEC-GCP-9`** Scheduled jobs and async triggers authenticate to internal targets (e.g. OIDC/IAM) with exact audience matching, and handlers validate job payloads as untrusted input.

## 8A. Terraform (apply when `*.tf`, `*.tfvars` or `infra/**` change)

Docs: [Terraform on Google Cloud](https://docs.cloud.google.com/docs/terraform) · [best practices: security](https://docs.cloud.google.com/docs/terraform/best-practices/security) ·
[store state in Cloud Storage](https://docs.cloud.google.com/docs/terraform/resource-management/store-state) · [policy validation](https://docs.cloud.google.com/docs/terraform/policy-validation) ·
[operations](https://docs.cloud.google.com/docs/terraform/best-practices/operations) · [Google provider](https://registry.terraform.io/providers/hashicorp/google/latest/docs).

- **`SEC-TF-1`** State: remote state stored in a private, encrypted, versioned backend with least-privilege access (state can hold sensitive attributes). `*.tfstate`, `.terraform/` and raw plan binaries are never committed.
- **`SEC-TF-2`** Secrets: no secret literal in `.tf`, `.tfvars`, variable defaults or outputs. Reference secret-manager resources by ID, mark sensitive variables/outputs `sensitive = true`, and keep CI plan logs secret-free (`SEC-GCP-3`, `SEC-A02-1`).
- **`SEC-TF-3`** Pinning: `required_version` and all providers pinned in `required_providers`; `.terraform.lock.hcl` committed; external modules pinned to immutable version tags or commit SHAs (`SEC-A03`, `SEC-CI-1`).
- **`SEC-TF-4`** IAM: prefer additive member bindings (`*_iam_member`) over authoritative policy replacements (`*_iam_policy` / `*_iam_binding`) unless explicitly approved; never grant primitive roles, public principals (`allUsers`), or create static service-account keys (`SEC-GCP-2`, `SEC-GCP-6`).
- **`SEC-TF-5`** Exposure diffs: any plan modifying ingress, public IPs, firewall CIDRs, invoker bindings, bucket public-access prevention, backups or `deletion_protection` is explicitly highlighted and verified (`SEC-GCP-1`, `-4`, `-5`, `-6`, `-7`).
- **`SEC-TF-6`** Stateful protection: production databases and stateful buckets preserve `deletion_protection` and `lifecycle { prevent_destroy = true }`; adding `ignore_changes` on security attributes requires owner approval.
- **`SEC-TF-7`** Policy validation: IaC policy/compliance checks (`terraform vet`, OPA, Checkov, tfsec) are never skipped or downgraded to non-blocking without owner sign-off.
- **`SEC-TF-8`** Provisioners and scripts: avoid `local-exec` / `remote-exec` and external shell provisioners unless documented and unavoidable; never pass secrets via CLI arguments (`SEC-A05`, `SEC-A09-1`).
- **`SEC-TF-9`** CI identity: Terraform authenticates via short-lived OIDC / Workload Identity Federation — never static credential files or inline provider keys — using separate least-privilege roles per environment (`SEC-GCP-2`).
- **`SEC-TF-10`** Apply discipline: apply only reviewed plans through gated pipelines; manual `-target`, `-auto-approve`, `-lock=false`, or `terraform state` mutations require owner approval and documentation (`SEC-CI-7`).

## 9. CI/CD and supply chain

- **`SEC-CI-1`** Third-party CI Actions/reusable workflows are pinned to full commit SHAs; downloaded CLI binaries verify version **and** cryptographic checksum; container base images pin digests (`tag@sha256:…`), never floating `latest`.
- **`SEC-CI-2`** Package installs enforce frozen lockfiles (`--frozen-lockfile` / `npm ci` / `--locked`); lockfiles are never hand-edited; new dependencies are vetted for maintenance, license compatibility and install-script safety.
- **`SEC-CI-3`** Secret scanning runs as a blocking CI gate with zero tolerance for verified credentials; exceptions require narrow scope, documented justification and expiry.
- **`SEC-CI-4`** Container and artifact vulnerability scanning (e.g. Trivy/Grype) runs before publishing, generates SBOMs where configured, and is never weakened (`--exit-code 0` / blanket ignores).
- **`SEC-CI-5`** Dependency vulnerability audits fail on high/critical production advisories without `|| true` bypasses.
- **`SEC-CI-6`** CI jobs mask secrets, never dump environment variables, and never interpolate untrusted PR metadata (branch name, title, body, commit message) directly into `run:` shell scripts.
- **`SEC-CI-7`** Infrastructure deployments promote sequentially (`shared → staging → prod`) with plan review and manual production approval gates intact.
- **`SEC-CI-8`** Fork/untrusted pull requests never receive write tokens or repository secrets; unsafe `pull_request_target` checkout+execution of PR head code is forbidden.
- **`SEC-CI-9`** Dockerfiles run as a non-root user, never bake secrets into `ARG`/`ENV` layers, exclude `.env`/`.git`/test artifacts via `.dockerignore`, and ship minimal production runtime stages.

## 10. Security edge cases to walk explicitly

| Case | Expected |
|---|---|
| Missing/blank auth token or identity header | 401, zero fallback to anonymous privileged execution |
| Unknown, deactivated or soft-deleted user | 401/403, zero data returned |
| Client-asserted role ≠ server-stored role | Denied (401/403); server-side role is authoritative |
| User removed from tenant/team with active session | Next request denied by server-side membership check |
| Resource ID from another tenant (valid UUID/ID) | 404/403, zero cross-tenant data or existence leak |
| Admin modifies own role or deletes own account | Explicit domain rule, no accidental lockout or 500 |
| Duplicate submit / webhook replay | Single side effect, idempotent response |
| Huge page size / `limit=0` / negative offset | Clamped or 400 validation error, never unbounded query |
| Malicious filename / spoofed MIME upload | Rejected, no path traversal, no inline script execution |
| Unhandled error path | Generic client message + correlation ID; details in redacted server logs only |
| Downstream timeout / partial failure | Fail closed, transaction rolled back, no partial privilege grant |
| Scheduled job replay | Idempotent per window/entity, no duplicate external actions |
| Log message containing user input | Sanitized against CRLF/ANSI log injection and PII leakage |

## 11. Evidence to demand

- Automated test proving the denial path (401 / 403 / 404 / 400) — not just the happy path.
- Exact `path:line` of the route guard, query scope filter, and input schema enforcing the control.
- For cloud/infra: exact IaC resource attributes or plan diff (`ingress`, `deletion_protection`, IAM member, private networking).
- For CI/CD: exact workflow step and blocking exit-code gate.
- For secret hygiene: clean secret-scanner output rather than verbal assurance.
- For Terraform: `plan` summary (add/change/destroy), policy-check output, remote state config, and provider lockfile diff.

## 12. Automatic FAILs

- Unapproved public route exemption or missing authentication/authorization guard on a non-public endpoint.
- Object lookup by ID without caller tenant/ownership scoping (BOLA/IDOR), or field masking skipped on a read path.
- Hardcoded secret, token, credential or PII in source code, URL query string, logs, error payloads or test fixtures.
- Required soft-delete or tenant isolation predicate omitted from a database query.
- Local auth/TLS bypass flag (`SKIP_AUTH`, `SKIP_OIDC_VERIFICATION`, `NODE_TLS_REJECT_UNAUTHORIZED=0`) in deployed config.
- String-concatenated SQL or shell command, `eval`, unsanitized HTML injection, or unvalidated open redirect.
- Unpinned CI Action/base image (`latest`), hand-edited lockfile, or disabled security scan gate.
- Fail-open exception handler (`catch { return true }`) in authentication, authorization or validation logic.
- Unintended public ingress, public storage bucket, wildcard IAM role or committed static service-account key.
- Terraform: committed `.tfstate` or secret `.tfvars`, static cloud credentials, unapproved authoritative IAM policy or `allUsers` grant, unpinned provider/module, removed `prevent_destroy`/`deletion_protection`, or bypassed policy checks.
