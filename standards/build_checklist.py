#!/usr/bin/env python3
"""Build standards-checklist.xlsx from the markdown standards (needs: pip install openpyxl).

The workbook is the machine-readable twin of 01-04 + README: one row per checkable rule.
`pr_review.py` reads it (stdlib only) to create a per-PR checklist. Re-run after editing a standard:

    python3 standards/build_checklist.py

Sheets
  Checklist   one row per rule. Columns A-K are unchanged; L-M are link columns
              (Reference = primary source, Related reference = secondary / how-to).
  README      how the workbook is produced.
  References  every link used, grouped by source (OWASP, Refactoring.Guru, GCP, perf docs).
"""
import os
import re
import sys

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "standards-checklist.xlsx")
FILES = [
    ("FUNC", "Functional", "01-functional.md"),
    ("SEC", "Security", "02-security.md"),
    ("PERF", "Performance", "03-performance.md"),
    ("REF", "Refactor", "04-refactor.md"),
]
COLUMNS = ["ID", "Standard", "Section", "Title", "Requirement", "Default severity", "Applies to",
           "Source", "Status", "Evidence", "Notes", "Reference", "Related reference"]
LINK_COLS = ("Reference", "Related reference")

# (file prefix, h2-title keyword, id infix, modes) for sections without native IDs.
# modes: bullets | table | numbered | para
KINDS = [
    ("FUNC", "contract surface", "CS", {"bullets"}),
    ("FUNC", "domain invariants", "INV", {"table"}),
    ("FUNC", "regression", "REG", {"bullets"}),
    ("FUNC", "edge-case", "EDGE", {"table"}),
    ("FUNC", "terraform", "TF", {"bullets"}),
    ("FUNC", "verification", "VER", {"para"}),
    ("FUNC", "anti-patterns", "ANTI", {"bullets"}),
    ("SEC", "owasp api security", "OA", {"table"}),
    ("SEC", "security edge cases", "EDGE", {"table"}),
    ("SEC", "evidence to demand", "EVID", {"bullets"}),
    ("PERF", "rules of engagement", "RULE", {"numbered"}),
    ("PERF", "working budgets", "BUD", {"table"}),
    ("PERF", "measurement toolkit", "EVID", {"table"}),
    ("REF", "smell catalogue", "SMELL", {"table"}),
    ("REF", "technique quick reference", "TECH", {"para"}),
    ("REF", "patterns", "PAT", {"table", "para"}),
    ("REF", "typescript", "TS", {"table", "para"}),
    ("REF", "architecture & module fit", "FIT", {"bullets"}),
    ("REF", "refactor procedure", "PROC", {"numbered"}),
    ("REF", "review checklist", "CHK", {"bullets"}),
]
SCOPE_RULES = [
    (r"next\.js|web application|web / frontend|\bweb\b|frontend", "web"),
    (r"nestjs|\bapi\b|backend|database", "api"),
    (r"gcp|cloud run|cloud / runtime|infra|ci/cd|supply chain|terraform|\.tf\b", "infra"),
]
SEV_DEFAULT = {"FUNC": "MAJOR", "SEC": "MAJOR", "PERF": "MAJOR", "REF": "MINOR"}
# process / guidance rows are not defects when missing
INFIX_SEV = {"EVID": "NIT", "PROC": "NIT", "RULE": "MINOR", "VER": "MINOR"}
SEVERITIES = ("BLOCKER", "MAJOR", "MINOR", "NIT")

BOLD_ID = re.compile(r"^- \*\*`([A-Z]+(?:-[A-Z0-9]+)+)`([^*]*)\*\*\s*(.*)$")
CHECKBOX = re.compile(r"^- \[ \]\s+(.*)$")
BULLET = re.compile(r"^- (.*)$")

# --------------------------------------------------------------------------------------
# Link registry: every URL used is recorded for the References sheet.
# --------------------------------------------------------------------------------------
REFS = {}


def ref(std, group, name, url):
    REFS.setdefault(url, (std, group, name))
    return url


# ---- Security -------------------------------------------------------------------------
COMMUNITY = ref("Security", "OWASP Community", "Vulnerabilities index (base link)",
                "https://community.owasp.org/vulnerabilities/")
ASVS = ref("Security", "OWASP ASVS", "Application Security Verification Standard",
           "https://owasp.org/www-project-application-security-verification-standard/")
TOP10 = {
    "A01": ("Broken Access Control", "A01_2025-Broken_Access_Control"),
    "A02": ("Security Misconfiguration", "A02_2025-Security_Misconfiguration"),
    "A03": ("Software Supply Chain Failures", "A03_2025-Software_Supply_Chain_Failures"),
    "A04": ("Cryptographic Failures", "A04_2025-Cryptographic_Failures"),
    "A05": ("Injection", "A05_2025-Injection"),
    "A06": ("Insecure Design", "A06_2025-Insecure_Design"),
    "A07": ("Authentication Failures", "A07_2025-Authentication_Failures"),
    "A08": ("Software or Data Integrity Failures", "A08_2025-Software_or_Data_Integrity_Failures"),
    "A09": ("Security Logging and Alerting Failures", "A09_2025-Security_Logging_and_Alerting_Failures"),
    "A10": ("Mishandling of Exceptional Conditions", "A10_2025-Mishandling_of_Exceptional_Conditions"),
}
API10 = {
    1: ("Broken Object Level Authorization", "0xa1-broken-object-level-authorization"),
    2: ("Broken Authentication", "0xa2-broken-authentication"),
    3: ("Broken Object Property Level Authorization", "0xa3-broken-object-property-level-authorization"),
    4: ("Unrestricted Resource Consumption", "0xa4-unrestricted-resource-consumption"),
    5: ("Broken Function Level Authorization", "0xa5-broken-function-level-authorization"),
    6: ("Unrestricted Access to Sensitive Business Flows", "0xa6-unrestricted-access-to-sensitive-business-flows"),
    7: ("Server Side Request Forgery", "0xa7-server-side-request-forgery"),
    8: ("Security Misconfiguration", "0xa8-security-misconfiguration"),
    9: ("Improper Inventory Management", "0xa9-improper-inventory-management"),
    10: ("Unsafe Consumption of APIs", "0xaa-unsafe-consumption-of-apis"),
}


def top10(cat):
    name, slug = TOP10[cat]
    return ref("Security", "OWASP Top 10:2025", "%s:2025 %s" % (cat, name),
               "https://owasp.org/Top10/2025/%s/" % slug)


def api10(n):
    name, slug = API10[n]
    return ref("Security", "OWASP API Security Top 10 (2023)", "API%d:2023 %s" % (n, name),
               "https://owasp.org/API-Security/editions/2023/en/%s/" % slug)


def cheat(stem):
    name = stem.replace("_Cheat_Sheet", "").replace("_", " ")
    return ref("Security", "OWASP Cheat Sheet Series", name,
               "https://cheatsheetseries.owasp.org/cheatsheets/%s.html" % stem)


def resolve(x):
    """A cheat-sheet stem or a full URL -> URL (registered)."""
    if x is None:
        return None
    return x if x.startswith("http") else cheat(x)


GCP_INGRESS = ref("Security", "Google Cloud docs", "Cloud Run: restrict network ingress",
                  "https://cloud.google.com/run/docs/securing/ingress")
GCP_IAM = ref("Security", "Google Cloud docs", "Using IAM securely",
              "https://cloud.google.com/iam/docs/using-iam-securely")
GCP_SECRETS = ref("Security", "Google Cloud docs", "Secret Manager best practices",
                  "https://cloud.google.com/secret-manager/docs/best-practices")
GCP_SQL_PRIVATE = ref("Security", "Google Cloud docs", "Cloud SQL: configure private IP",
                      "https://cloud.google.com/sql/docs/postgres/configure-private-ip")
GCP_AUDIT = ref("Security", "Google Cloud docs", "Cloud Audit Logs",
                "https://cloud.google.com/logging/docs/audit")
GCP_SCHED = ref("Security", "Google Cloud docs", "Cloud Scheduler: HTTP target authentication",
                "https://cloud.google.com/scheduler/docs/http-target-auth")

CAT_SHEET = {
    "A01": "Authorization_Cheat_Sheet", "A02": "HTTP_Headers_Cheat_Sheet",
    "A03": "Vulnerable_Dependency_Management_Cheat_Sheet", "A04": "Cryptographic_Storage_Cheat_Sheet",
    "A05": "Injection_Prevention_Cheat_Sheet", "A06": "Abuse_Case_Cheat_Sheet",
    "A07": "Authentication_Cheat_Sheet", "A08": "Deserialization_Cheat_Sheet",
    "A09": "Logging_Cheat_Sheet", "A10": "Error_Handling_Cheat_Sheet",
}
# Overrides for SEC-A0x-n rows (category comes from the ID itself).
SEC_RELATED = {
    "SEC-A01-4": "Insecure_Direct_Object_Reference_Prevention_Cheat_Sheet",
    "SEC-A01-6": "Server_Side_Request_Forgery_Prevention_Cheat_Sheet",
    "SEC-A01-10": "REST_Security_Cheat_Sheet",
    "SEC-A02-1": "Secrets_Management_Cheat_Sheet",
    "SEC-A02-2": "REST_Security_Cheat_Sheet",
    "SEC-A02-3": "Secrets_Management_Cheat_Sheet",
    "SEC-A04-1": "Logging_Cheat_Sheet",
    "SEC-A09-2": "Authentication_Cheat_Sheet",
}
# Rows whose ID does not carry an OWASP category: ID -> (Top10 category, related sheet/URL or None)
SEC_MAP = {
    "SEC-WEB-1": ("A02", "HTTP_Headers_Cheat_Sheet"),
    "SEC-WEB-2": ("A05", "Content_Security_Policy_Cheat_Sheet"),
    "SEC-WEB-3": ("A02", "Secrets_Management_Cheat_Sheet"),
    "SEC-WEB-4": ("A01", "HTTP_Headers_Cheat_Sheet"),
    "SEC-WEB-5": ("A07", "Session_Management_Cheat_Sheet"),
    "SEC-WEB-6": ("A01", "Unvalidated_Redirects_and_Forwards_Cheat_Sheet"),
    "SEC-WEB-7": ("A05", "Cross_Site_Scripting_Prevention_Cheat_Sheet"),
    "SEC-WEB-8": ("A01", "Input_Validation_Cheat_Sheet"),
    "SEC-WEB-9": ("A06", "File_Upload_Cheat_Sheet"),
    "SEC-WEB-10": ("A10", "Error_Handling_Cheat_Sheet"),
    "SEC-API-1": ("A01", "Authorization_Cheat_Sheet"),
    "SEC-API-2": ("A07", "Authentication_Cheat_Sheet"),
    "SEC-API-3": ("A07", "Authentication_Cheat_Sheet"),
    "SEC-API-4": ("A05", "Input_Validation_Cheat_Sheet"),
    "SEC-API-5": ("A05", "SQL_Injection_Prevention_Cheat_Sheet"),
    "SEC-API-6": ("A06", "Denial_of_Service_Cheat_Sheet"),
    "SEC-API-7": ("A06", "Denial_of_Service_Cheat_Sheet"),
    "SEC-API-8": ("A10", "Error_Handling_Cheat_Sheet"),
    "SEC-API-9": ("A01", "REST_Security_Cheat_Sheet"),
    "SEC-API-10": ("A02", "REST_Security_Cheat_Sheet"),
    "SEC-API-11": ("A02", "HTML5_Security_Cheat_Sheet"),
    "SEC-API-12": ("A06", None),
    "SEC-GCP-1": ("A02", GCP_INGRESS),
    "SEC-GCP-2": ("A01", GCP_IAM),
    "SEC-GCP-3": ("A04", GCP_SECRETS),
    "SEC-GCP-4": ("A02", GCP_SQL_PRIVATE),
    "SEC-GCP-5": ("A02", None),
    "SEC-GCP-6": ("A01", None),
    "SEC-GCP-7": ("A09", GCP_AUDIT),
    "SEC-GCP-8": ("A02", None),
    "SEC-GCP-9": ("A07", GCP_SCHED),
    "SEC-CI-1": ("A03", "CI_CD_Security_Cheat_Sheet"),
    "SEC-CI-2": ("A03", "Vulnerable_Dependency_Management_Cheat_Sheet"),
    "SEC-CI-3": ("A02", "Secrets_Management_Cheat_Sheet"),
    "SEC-CI-4": ("A03", "Docker_Security_Cheat_Sheet"),
    "SEC-CI-5": ("A03", "Vulnerable_Dependency_Management_Cheat_Sheet"),
    "SEC-CI-6": ("A05", "CI_CD_Security_Cheat_Sheet"),
    "SEC-CI-7": ("A08", "CI_CD_Security_Cheat_Sheet"),
    "SEC-CI-8": ("A08", "CI_CD_Security_Cheat_Sheet"),
    "SEC-CI-9": ("A02", "Docker_Security_Cheat_Sheet"),
}
API_SHEET = {
    1: "Insecure_Direct_Object_Reference_Prevention_Cheat_Sheet", 2: "Authentication_Cheat_Sheet",
    3: "Mass_Assignment_Cheat_Sheet", 4: "Denial_of_Service_Cheat_Sheet",
    5: "Authorization_Cheat_Sheet", 6: "Abuse_Case_Cheat_Sheet",
    7: "Server_Side_Request_Forgery_Prevention_Cheat_Sheet", 8: "REST_Security_Cheat_Sheet",
    9: None, 10: "REST_Security_Cheat_Sheet",
}
# Keyword fallback for edge-case / evidence / automatic-FAIL / non-negotiable rows (first match wins).
SEC_KW = [
    (r"@Public|@SkipCaller|@Roles|scoped|masking|ingress|public bucket|primitive IAM|tenant|403|404|RBAC|ownership",
     "A01", "Authorization_Cheat_Sheet"),
    (r"SKIP_OIDC|auth bypass|X-User|401|fail-open|return true", "A07", "Authentication_Cheat_Sheet"),
    (r"secret|PII|credential|token|password", "A02", "Secrets_Management_Cheat_Sheet"),
    (r"SQL|shell|eval|unsanitized|redirect|injection|CRLF|filename", "A05", "Injection_Prevention_Cheat_Sheet"),
    (r"pinned|latest|scan|lockfile|dependency|exact version|pnpm-lock", "A03",
     "Vulnerable_Dependency_Management_Cheat_Sheet"),
    (r"retry|idempot|clamped|duplicate|timeout|replay|downstream|limit", "A06", "Denial_of_Service_Cheat_Sheet"),
    (r"error|generic message|stack", "A10", "Error_Handling_Cheat_Sheet"),
]

# ---- Terraform on Google Cloud ----------------------------------------------------------
TF_BASE = "https://docs.cloud.google.com/docs/terraform"


def tf_doc(name, path):
    return ref("Terraform", "Terraform on Google Cloud", name, "%s/%s" % (TF_BASE, path) if path else TF_BASE)


TF_ROOT = tf_doc("Terraform on Google Cloud (base link)", "")
TF_DOCS = {
    "style": tf_doc("Best practices: general style and structure", "best-practices/general-style-structure"),
    "modules": tf_doc("Best practices: reusable modules", "best-practices/reusable-modules"),
    "root": tf_doc("Best practices: root modules", "best-practices/root-modules"),
    "deps": tf_doc("Best practices: dependency management", "best-practices/dependency-management"),
    "xconfig": tf_doc("Best practices: cross-configuration communication", "best-practices/cross-config-communication"),
    "resources": tf_doc("Best practices: working with Google Cloud resources", "best-practices/working-with-resources"),
    "ops": tf_doc("Best practices: operations", "best-practices/operations"),
    "security": tf_doc("Best practices: security", "best-practices/security"),
    "testing": tf_doc("Best practices: testing", "best-practices/testing"),
    "state": tf_doc("Store Terraform state in a Cloud Storage bucket", "resource-management/store-state"),
    "policy": tf_doc("Policy validation", "policy-validation"),
    "import": tf_doc("Import resources into Terraform state", "resource-management/import"),
    "commands": tf_doc("Basic Terraform commands", "basic-commands"),
    "blueprints": tf_doc("Terraform blueprints catalog", "blueprints/terraform-blueprints"),
}
TF_PROVIDER = ref("Terraform", "Terraform on Google Cloud", "Google Cloud provider (Terraform Registry)",
                  "https://registry.terraform.io/providers/hashicorp/google/latest/docs")
# first match wins (order matters)
TF_KW = [
    (r"-target|auto-approve|-lock=false|plan contains|reviewed plan|terraform plan", "ops"),
    (r"import|\bmoved\b|state (rm|mv)", "import"),
    (r"policy[- ]validation|policy library|terraform vet|\bvet\b", "policy"),
    (r"tfstate|remote state in|state backend|local state", "state"),
    (r"\biam\b|secret|credential|sensitive|allUsers|provisioner|prevent_destroy|deletion_protection|workload identity",
     "security"),
    (r"reusable|registry module|blueprint|forked|copy-paste", "modules"),
    (r"pinned|required_providers|\.terraform\.lock|required_version", "deps"),
    (r"remote state|cross-config", "xconfig"),
    (r"validate|\bapply\b|parallelism", "ops"),
    (r"variable|output|naming|structure|ternary|for_each|count|script|template|data source|fmt|formatting", "style"),
]

# ---- Performance ----------------------------------------------------------------------
PG_PERF = ref("Performance", "PostgreSQL docs", "Performance tips",
              "https://www.postgresql.org/docs/current/performance-tips.html")
PG_EXPLAIN = ref("Performance", "PostgreSQL docs", "Using EXPLAIN",
                 "https://www.postgresql.org/docs/current/using-explain.html")
PG_INDEX = ref("Performance", "PostgreSQL docs", "Indexes",
               "https://www.postgresql.org/docs/current/indexes.html")
PG_CREATEIDX = ref("Performance", "PostgreSQL docs", "CREATE INDEX (CONCURRENTLY)",
                   "https://www.postgresql.org/docs/current/sql-createindex.html")
VITALS = ref("Performance", "web.dev", "Core Web Vitals", "https://web.dev/articles/vitals")
INP = ref("Performance", "web.dev", "Interaction to Next Paint (INP)", "https://web.dev/articles/inp")
NEXT_LAZY = ref("Performance", "Next.js docs", "Lazy loading", "https://nextjs.org/docs/app/guides/lazy-loading")
NEXT_IMG = ref("Performance", "Next.js docs", "Image component",
               "https://nextjs.org/docs/app/api-reference/components/image")
TSQ = ref("Performance", "TanStack Query docs", "Important defaults",
          "https://tanstack.com/query/latest/docs/framework/react/guides/important-defaults")
CR_TIPS = ref("Performance", "Google Cloud docs", "Cloud Run general development tips",
              "https://cloud.google.com/run/docs/tips/general")
PERF_ID_LINKS = {
    "PERF-DB-2": (PG_INDEX, PG_PERF), "PERF-DB-7": (PG_EXPLAIN, PG_PERF), "PERF-DB-9": (PG_CREATEIDX, PG_PERF),
    "PERF-WEB-3": (NEXT_LAZY, VITALS), "PERF-WEB-5": (TSQ, VITALS), "PERF-WEB-6": (NEXT_IMG, VITALS),
    "PERF-WEB-8": (INP, VITALS), "PERF-API-7": (CR_TIPS, None), "PERF-INF-1": (CR_TIPS, None),
}
PERF_PREFIX_LINKS = {"PERF-DB": (PG_PERF, None), "PERF-WEB": (VITALS, None), "PERF-INF": (CR_TIPS, None)}
PERF_TEXT_LINKS = [
    (r"core web vitals", (VITALS, INP)), (r"cloud run cold start", (CR_TIPS, None)),
    (r"db round trips", (PG_PERF, None)), (r"web route js", (NEXT_LAZY, None)),
    (r"planned well", (PG_EXPLAIN, None)), (r"render problem", (INP, None)), (r"page heavy", (VITALS, None)),
]

# ---- Refactor -------------------------------------------------------------------------
TECH_INDEX = ref("Refactor", "Refactoring.Guru", "Refactoring techniques (base link)",
                 "https://refactoring.guru/refactoring/techniques")
SMELLS_INDEX = ref("Refactor", "Refactoring.Guru", "Code smells catalogue",
                   "https://refactoring.guru/refactoring/smells")
PATTERNS_CAT = ref("Refactor", "Refactoring.Guru", "Design patterns catalogue",
                   "https://refactoring.guru/design-patterns/catalog")
CATS = {
    "composing methods": "composing-methods", "moving features": "moving-features-between-objects",
    "organizing data": "organizing-data", "simplifying conditionals": "simplifying-conditional-expressions",
    "refactoring apis": "simplifying-method-calls", "dealing with inheritance": "dealing-with-generalization",
}
# technique name as written in 04-refactor.md (lower-case, parentheses stripped) -> refactoring.guru slug
TECH_SLUGS = {
    "extract method": "extract-method", "inline method": "inline-method", "extract variable": "extract-variable",
    "inline variable": "inline-temp", "replace temp with query": "replace-temp-with-query",
    "replace method with method object": "replace-method-with-method-object",
    "split temporary variable": "split-temporary-variable",
    "remove assignments to parameters": "remove-assignments-to-parameters",
    "move method": "move-method", "move field": "move-field", "extract class": "extract-class",
    "inline class": "inline-class", "hide delegate": "hide-delegate", "remove middle man": "remove-middle-man",
    "introduce foreign method": "introduce-foreign-method",
    "replace magic literal": "replace-magic-number-with-symbolic-constant",
    "encapsulate field": "encapsulate-field", "encapsulate collection": "encapsulate-collection",
    "replace primitive with object": "replace-data-value-with-object",
    "replace type code with union/strategy": "replace-type-code-with-state-strategy",
    "replace type code with subclasses": "replace-type-code-with-subclasses",
    "replace array with object": "replace-array-with-object", "duplicate observed data": "duplicate-observed-data",
    "decompose conditional": "decompose-conditional",
    "consolidate conditional expression": "consolidate-conditional-expression",
    "replace nested conditional with guard clauses": "replace-nested-conditional-with-guard-clauses",
    "replace conditional with polymorphism": "replace-conditional-with-polymorphism",
    "introduce special case": "introduce-null-object", "introduce null object": "introduce-null-object",
    "introduce assertion": "introduce-assertion", "rename method": "rename-method",
    "separate query from modifier": "separate-query-from-modifier", "parameterize method": "parameterize-method",
    "replace parameter with explicit methods": "replace-parameter-with-explicit-methods",
    "replace parameter with method call": "replace-parameter-with-method-call",
    "preserve whole object": "preserve-whole-object", "remove setting method": "remove-setting-method",
    "introduce parameter object": "introduce-parameter-object",
    "replace constructor with factory function": "replace-constructor-with-factory-method",
    "replace error code with exception": "replace-error-code-with-exception",
    "pull up method": "pull-up-method", "push down method": "push-down-method",
    "extract subclass": "extract-subclass", "extract superclass": "extract-superclass",
    "extract interface": "extract-interface", "collapse hierarchy": "collapse-hierarchy",
    "form template method": "form-template-method",
    "replace inheritance with delegation": "replace-inheritance-with-delegation",
}
TS_CATALOG = ref("Refactor", "Refactoring.Guru", "Design Patterns in TypeScript (catalogue)",
                 "https://refactoring.guru/design-patterns/typescript")
# all 22 patterns in the refactoring.guru TypeScript catalogue
PATTERN_SLUGS = {
    "abstract-factory", "builder", "factory-method", "prototype", "singleton",
    "adapter", "bridge", "composite", "decorator", "facade", "flyweight", "proxy",
    "chain-of-responsibility", "command", "iterator", "mediator", "memento", "observer", "state", "strategy",
    "template-method", "visitor",
}
REF_KW = [
    (r"dead code|commented-out|unused", "smell", "dead-code"),
    (r"duplicat", "smell", "duplicate-code"),
    (r"god service|large class|>300", "smell", "large-class"),
    (r"boolean[- ]flag|flag param", "tech", "replace-parameter-with-explicit-methods"),
    (r"speculative|new pattern layer|new abstraction|single caller|one implementation", "smell",
     "speculative-generality"),
    (r"cross-layer|cross-module|layer boundar", "smell", "inappropriate-intimacy"),
    (r"600-line|long method|nesting|function . 30", "smell", "long-method"),
    (r"params . 4|parameter list", "smell", "long-parameter-list"),
    (r"magic", "tech", "replace-magic-number-with-symbolic-constant"),
    (r"switch", "smell", "switch-statements"),
    (r"primitive|branded", "smell", "primitive-obsession"),
    (r"try/catch for control flow", "tech", "replace-exception-with-test"),
    (r"naming|rename", "tech", "rename-method"),
    (r"comment", "smell", "comments"),
    (r"pattern", "cat", None),
]


def tech_url(slug, name=None):
    return ref("Refactor", "Refactoring.Guru - Techniques", name or slug.replace("-", " ").title(),
               "https://refactoring.guru/%s" % slug)


def smell_url(slug):
    return ref("Refactor", "Refactoring.Guru - Smells", slug.replace("-", " ").title(),
               "https://refactoring.guru/smells/%s" % slug)


def pattern_url(slug):
    return ref("Refactor", "Refactoring.Guru - Patterns", slug.replace("-", " ").title(),
               "https://refactoring.guru/design-patterns/%s" % slug)


def pattern_ts_url(slug):
    return ref("Refactor", "Refactoring.Guru - Patterns (TypeScript example)",
               "%s - TypeScript example" % slug.replace("-", " ").title(),
               "https://refactoring.guru/design-patterns/%s/typescript/example" % slug)


def category_url(slug, name):
    return ref("Refactor", "Refactoring.Guru - Technique categories", name,
               "https://refactoring.guru/refactoring/techniques/%s" % slug)


def lookup_technique(token):
    """First guru technique whose name the token starts with, as (slug, display name)."""
    tl = re.sub(r"\s*\(.*?\)", "", token.lower()).strip()
    for key in sorted(TECH_SLUGS, key=len, reverse=True):
        if tl.startswith(key):
            return TECH_SLUGS[key], key.title()
    return None


# --------------------------------------------------------------------------------------
# Parsing helpers
# --------------------------------------------------------------------------------------
def clean(text):
    text = re.sub(r"\s+", " ", text.replace("**", "")).strip()
    return text.replace("`", "")


def short(text, n=80):
    text = clean(text)
    first = re.split(r"(?<=[.;])\s", text)[0].rstrip(".:;")
    if len(first) > n:
        first = first[:n].rsplit(" ", 1)[0] + "…"
    return first


def scope_for(prefix, section, row_id):
    hay = ("%s %s" % (section, row_id)).lower()
    if prefix == "PERF" and "-web-" in row_id.lower() + "-":
        return "web"
    for pat, scope in SCOPE_RULES:
        if re.search(pat, hay):
            return scope
    return "any"


def table_cells(line):
    line = line.replace("\\|", "\x00")
    return [c.strip().replace("\x00", "|") for c in line.strip().strip("|").split("|")]


def label_scope(label):
    return {"api": "api", "web": "web"}.get(label.strip().lower())


def fit_scope(text):
    t = clean(text).lower()
    if t.startswith(("web", "frontend")):
        return "web"
    if t.startswith(("transport", "controller", "service", "repository")):
        return "api"
    return "any"


def budget_scope(surface):
    s = surface.lower()
    if re.search(r"web|core web vitals", s):
        return "web"
    if "cloud run" in s:
        return "infra"
    if re.search(r"api|db |list|response|background", s):
        return "api"
    return "any"


def table_row(infix, cells):
    """(title, requirement, extra dict) for a table row in a synthetic section."""
    first = clean(cells[0])
    rest = [clean(c) for c in cells[1:] if c]
    if infix == "SMELL":
        det, tech = (rest + ["", ""])[:2]
        extra = {"_smell": re.sub(r"[^a-z0-9]+", "-", re.sub(r"\s*\(.*\)", "", first).lower()).strip("-")}
        for tok in re.split(r",\s*", tech):
            hit = lookup_technique(tok)
            if hit:
                extra["_rel"] = hit
                break
        return first, "Detect: %s → Technique: %s" % (det, tech), extra
    if infix == "PAT":
        use, ts = (rest + ["", ""])[:2]
        name = re.split(r"\s*/\s*|\s*\(", first)[0].strip().lower().replace(" ", "-")
        return first, "Use when: %s → TypeScript shape: %s" % (use, ts), {"_pat": name}
    if infix == "TS":
        good, why = (rest + ["", ""])[:2]
        return short(first), "Avoid %s → use %s (%s)" % (first, good, why), {}
    if infix == "BUD":
        return first, "%s budget: %s" % (first, " — ".join(rest)), {"_scope": budget_scope(first)}
    if infix == "EVID":
        return short(first), "%s → evidence: %s" % (first, " — ".join(rest)), {}
    return short(first), " — ".join(rest) if rest else first, {}


def parse_file(prefix, name, fname):
    with open(os.path.join(HERE, fname), encoding="utf-8") as fh:
        lines = fh.read().splitlines()
    rows, counters = [], {}
    h2 = h3 = label = ""
    in_code = False
    i = 0

    def section():
        return clean(h2 + (" › " + h3 if h3 else ""))

    def add(rid, title, req, sev=None, scope=None, infix=None, **extra):
        sev = sev or INFIX_SEV.get(infix) or SEV_DEFAULT[prefix]
        row = {
            "ID": rid, "Standard": name, "Section": section(), "Title": clean(title)[:120],
            "Requirement": clean(req), "Default severity": sev,
            "Applies to": scope or extra.pop("_scope", None) or scope_for(prefix, section(), rid),
            "Source": fname,
        }
        extra.pop("_scope", None)
        if row["Applies to"] == "any" and re.match(r"(?i)^(for )?terraform", row["Requirement"]):
            row["Applies to"] = "infra"
        row.update(extra)
        rows.append(row)

    def next_id(infix):
        counters[infix] = counters.get(infix, 0) + 1
        return "%s-%s-%d" % (prefix, infix, counters[infix])

    def continuation(j):
        extra = ""
        while j < len(lines) and lines[j].startswith("  ") and lines[j].strip():
            extra += " " + lines[j].strip()
            j += 1
        return extra, j

    while i < len(lines):
        line = lines[i]
        if line.startswith("```"):
            in_code = not in_code
            i += 1
            continue
        if in_code:
            i += 1
            continue
        hm = re.match(r"^(#+)\s+(.*)$", line)
        if hm:
            if len(hm.group(1)) <= 2:
                h2, h3 = hm.group(2).strip(), ""
            else:
                h3 = hm.group(2).strip()
            label = ""
            i += 1
            continue
        low = h2.lower()
        kind = next((k for k in KINDS if k[0] == prefix and k[1] in low), None)
        infix = kind[2] if kind else None
        modes = kind[3] if kind else set()
        auto = "automatic fail" in low

        lm = re.match(r"^\*\*([^*]+)\*\*$", line.strip())
        if lm:
            label = lm.group(1).strip()
            i += 1
            continue

        m = BOLD_ID.match(line)
        if m:
            rid, title, rest = m.groups()
            more, j = continuation(i + 1)
            rest += more
            add(rid, title.strip() or short(rest), rest or title)
            i = j
            continue

        if line.startswith("|") and i + 1 < len(lines) and re.match(r"^\|[\s:|-]+\|$", lines[i + 1]):
            header = [h.lower() for h in table_cells(line)]
            j = i + 2
            while j < len(lines) and lines[j].startswith("|"):
                cells = table_cells(lines[j])
                first = clean(cells[0])
                if header[0] == "id" and re.match(r"^[A-Z]+(?:-[A-Z0-9]+)+$", first):
                    sev = None
                    if prefix == "FUNC" and len(cells) > 2:
                        sev = next((s for s in SEVERITIES if s in cells[2]), None)
                    req = " — ".join(clean(c) for c in cells[1:] if c)
                    add(first, short(cells[1]) if prefix == "FUNC" else clean(cells[1]), req, sev)
                elif "table" in modes:
                    title, req, extra = table_row(infix, cells)
                    add(next_id(infix), title, req, infix=infix, **extra)
                j += 1
            i = j
            continue

        if auto:
            b = BULLET.match(line)
            if b:
                add(next_id("AUTO"), short(b.group(1)), b.group(1), "BLOCKER")
            i += 1
            continue

        if kind:
            if "bullets" in modes:
                b = CHECKBOX.match(line) or BULLET.match(line)
                if b and not line.startswith("- **`"):
                    more, j = continuation(i + 1)
                    text = b.group(1) + more
                    scope = label_scope(label) if infix == "CS" else (fit_scope(text) if infix == "FIT" else None)
                    add(next_id(infix), short(text), text, scope=scope, infix=infix)
                    i = j
                    continue
            if "numbered" in modes:
                nm = re.match(r"^\d+\.\s+(.*)$", line)
                if nm:
                    more, j = continuation(i + 1)
                    text = nm.group(1) + more
                    add(next_id(infix), short(text), text, infix=infix)
                    i = j
                    continue
            if "para" in modes and line.strip() and not line.startswith(("|", "- ", "#", ">", "---")) \
                    and not re.match(r"^\d+\.", line):
                text, j = line.strip(), i + 1
                while j < len(lines) and lines[j].strip() and not lines[j].startswith(("```", "|", "- ", "#")):
                    text += " " + lines[j].strip()
                    j += 1
                if infix == "TECH":
                    tm = re.match(r"^\*\*(.+?):\*\*\s*(.*)$", text)
                    if tm:
                        cat = tm.group(1).strip()
                        toks = [clean(t).rstrip(".").strip() for t in tm.group(2).split("·") if t.strip()]
                        add(next_id("TECH"), cat, "%s — techniques: %s. Apply the smallest one that works."
                            % (cat, "; ".join(toks)), infix="TECH", _cat=cat.lower(), _techs=toks)
                else:
                    add(next_id(infix), short(text), text, infix=infix)
                i = j
                continue
        i += 1
    return rows


def parse_non_negotiables():
    with open(os.path.join(HERE, "README.md"), encoding="utf-8") as fh:
        text = fh.read()
    block = text.split("## Non-negotiables", 1)[1].split("\n## ", 1)[0]
    rows = []
    for m in re.finditer(r"^(\d+)\. (.*)$", block, re.M):
        rows.append({
            "ID": "NN-%s" % m.group(1), "Standard": "Non-negotiable", "Section": "README: Non-negotiables",
            "Title": clean(m.group(2))[:80], "Requirement": clean(m.group(2)), "Default severity": "BLOCKER",
            "Applies to": "any", "Source": "README.md",
        })
    return rows


# --------------------------------------------------------------------------------------
# Link assignment
# --------------------------------------------------------------------------------------
def sec_kw(text):
    for pat, cat, sheet in SEC_KW:
        if re.search(pat, text, re.I):
            return cat, sheet
    return None


def sec_links(r, strict=False):
    rid = r["ID"].split("~")[0]
    text = "%s %s" % (r["Title"], r["Requirement"])
    cat = sheet = None
    m = re.match(r"^SEC-(A\d\d)(?:-\d+)?$", rid)
    if m:
        cat, sheet = m.group(1), SEC_RELATED.get(rid) or CAT_SHEET[m.group(1)]
    elif rid in SEC_MAP:
        cat, sheet = SEC_MAP[rid]
        if sheet is None and not rid.startswith("SEC-GCP"):
            sheet = CAT_SHEET[cat]
    elif rid.startswith("SEC-OA-"):
        n = int(re.match(r"API(\d+)", r["Title"]).group(1))
        return api10(n), resolve(API_SHEET[n]) or COMMUNITY
    else:
        hit = sec_kw(text)
        if hit:
            cat, sheet = hit
        elif strict:
            return None, None
        else:
            return COMMUNITY, ASVS
    return top10(cat), resolve(sheet) or COMMUNITY


def perf_links(r):
    rid = r["ID"].split("~")[0]
    if rid in PERF_ID_LINKS:
        return PERF_ID_LINKS[rid]
    for pre, links in PERF_PREFIX_LINKS.items():
        if rid.startswith(pre):
            return links
    for pat, links in PERF_TEXT_LINKS:
        if re.search(pat, ("%s %s" % (r["Title"], r["Requirement"])).lower()):
            return links
    return None, None


def ref_links(r):
    text = "%s %s" % (r["Title"], r["Requirement"])
    if r.get("_smell"):
        rel = r.get("_rel")
        return smell_url(r["_smell"]), tech_url(*rel) if rel else TECH_INDEX
    if r.get("_pat"):
        slug = r["_pat"]
        if slug in PATTERN_SLUGS:
            return pattern_url(slug), pattern_ts_url(slug)
        return PATTERNS_CAT, TS_CATALOG
    if r.get("_cat"):
        slug = CATS[r["_cat"]]
        for tok in r.get("_techs", []):
            hit = lookup_technique(tok)
            if hit:
                tech_url(hit[0], hit[1])
        return category_url(slug, r["Title"]), TECH_INDEX
    if "patterns" in r["Section"].lower() and not r["ID"].startswith("REF-TS"):
        return TS_CATALOG, PATTERNS_CAT
    for pat, kind, slug in REF_KW:
        if re.search(pat, text, re.I):
            if kind == "smell":
                return TECH_INDEX, smell_url(slug)
            if kind == "tech":
                return TECH_INDEX, tech_url(slug)
            return TECH_INDEX, PATTERNS_CAT
    return TECH_INDEX, SMELLS_INDEX


def is_tf(r):
    return ("-TF-" in r["ID"] or "terraform" in r["Section"].lower()
            or re.match(r"(?i)^(for )?terraform", r["Requirement"]) is not None)


def tf_links(r):
    text = "%s %s" % (r["Title"], r["Requirement"])
    key = next((k for pat, k in TF_KW if re.search(pat, text, re.I)), None)
    primary = TF_DOCS[key] if key else TF_ROOT
    if r["Standard"] in ("Security", "Non-negotiable"):
        hit = sec_kw(text)
        return primary, top10(hit[0] if hit else "A02")
    return primary, (TF_ROOT if primary != TF_ROOT else None)


def assign_links(r):
    std = r["Standard"]
    if is_tf(r):
        r["Reference"], r["Related reference"] = tf_links(r)
        return
    if std == "Security":
        a, b = sec_links(r)
    elif std == "Non-negotiable":
        a, b = sec_links(r, strict=True)
    elif std == "Performance":
        a, b = perf_links(r)
    elif std == "Refactor":
        a, b = ref_links(r)
    else:
        a = b = None
    r["Reference"], r["Related reference"] = a, b


def create_checklist_sheet(wb, title, rows):
    ws = wb.create_sheet(title=title)
    ws.append(COLUMNS)
    for r in rows:
        ws.append([r.get(c, "") for c in COLUMNS])
    widths = [16, 14, 44, 36, 90, 10, 10, 18, 12, 30, 30, 62, 62]
    for idx, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(idx)].width = w
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F3864")
    link_idx = [COLUMNS.index(c) for c in LINK_COLS]
    link_font = Font(color="0563C1", underline="single")
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
        for idx in link_idx:
            cell = row[idx]
            cell.alignment = Alignment(wrap_text=False, vertical="top")
            if cell.value:
                cell.hyperlink = cell.value
                cell.font = link_font
    ws.freeze_panes = "B2"
    ws.auto_filter.ref = ws.dimensions
    return ws


def main():
    rows = parse_non_negotiables()
    for prefix, name, fname in FILES:
        rows += parse_file(prefix, name, fname)
    seen = {}
    for r in rows:
        if r["ID"] in seen:
            n = seen[r["ID"]] = seen[r["ID"]] + 1
            r["ID"] = "%s~%d" % (r["ID"], n)
        else:
            seen[r["ID"]] = 1
    for r in rows:
        assign_links(r)

    wb = Workbook()
    # Remove default sheet so we can create dedicated sheets per standard + Master
    default_sheet = wb.active

    # Group rows by Standard (plus Non-negotiables)
    grouped = {}
    for r in rows:
        std = r["Standard"]
        if std == "Non-negotiable":
            std = "Non-Negotiables"
        grouped.setdefault(std, []).append(r)

    # Create Master Checklist sheet first
    create_checklist_sheet(wb, "Master", rows)

    # Create dedicated tab per Standard for parallel agent review
    for std_name in ["Functional", "Security", "Performance", "Refactor", "Non-Negotiables"]:
        if std_name in grouped:
            create_checklist_sheet(wb, std_name, grouped[std_name])

    wb.remove(default_sheet)

    info = wb.create_sheet("README")
    for line in [
        ["Engineering standards checklist — generated by standards/build_checklist.py from README.md and 01-04. Do not edit by hand."],
        ["Tabs segregation: Master contains all rules; Functional, Security, Performance, Refactor, and Non-Negotiables are separated for parallel specialist agent reviews."],
        ["Status values used by pr_review.py: MET, NOT_MET, NA. Findings mark their rule NOT_MET automatically."],
        ["Applies to: any | api | web | infra. Default severity is a hint; the standard's severity ladder wins."],
        ["Reference = primary source for the rule; Related reference = secondary / how-to. Blank = no external source applies."],
        ["Base links: Security -> https://community.owasp.org/vulnerabilities/ · Refactor -> https://refactoring.guru/refactoring/techniques"],
        ["Terraform rows (IDs containing -TF-, or sections about Terraform) apply when *.tf / *.tfvars / infra/** change; they link to https://docs.cloud.google.com/docs/terraform."],
        ["The References sheet lists every link used, grouped by source."],
    ]:
        info.append(line)
    info.column_dimensions["A"].width = 130

    refsheet = wb.create_sheet("References")
    refsheet.append(["Standard", "Group", "Name", "URL"])
    for cell in refsheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F3864")
    order = {"Security": 0, "Performance": 1, "Refactor": 2, "Terraform": 3}
    link_font = Font(color="0563C1", underline="single")
    for url, (std, group, nm) in sorted(REFS.items(), key=lambda kv: (order.get(kv[1][0], 9), kv[1][1], kv[1][2])):
        refsheet.append([std, group, nm, url])
        c = refsheet.cell(row=refsheet.max_row, column=4)
        c.hyperlink = url
        c.font = link_font
    for idx, w in enumerate([14, 40, 52, 100], 1):
        refsheet.column_dimensions[get_column_letter(idx)].width = w
    refsheet.freeze_panes = "A2"
    refsheet.auto_filter.ref = refsheet.dimensions

    wb.save(OUT)
    by, unlinked = {}, {}
    for r in rows:
        by[r["Standard"]] = by.get(r["Standard"], 0) + 1
        if not r.get("Reference"):
            unlinked[r["Standard"]] = unlinked.get(r["Standard"], 0) + 1
    print("wrote %s: %d rules %s across dedicated sheets for parallel agents" % (OUT, len(rows), by))
    print("rows with no Reference link: %s; distinct links: %d" % (unlinked or "none", len(REFS)))


if __name__ == "__main__":
    sys.exit(main())
