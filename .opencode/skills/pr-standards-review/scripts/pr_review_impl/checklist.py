"""Standards workbook selection, attestation, and evaluation."""
import json
import os
import re
from .api import pr_meta
from .common import Err, cell, repo_root
from .state import clear_pending, state_dir


CHECKLIST_NAME = "standards-checklist.xlsx"



STATUSES = ("MET", "NOT_MET", "NA")



_NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}



def find_checklist():
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    cands = [os.environ.get("STANDARDS_CHECKLIST_XLSX")]
    for base in (os.getcwd(), repo_root()):
        cands += [os.path.join(base, "standards", CHECKLIST_NAME), os.path.join(base, "docs", "standards", CHECKLIST_NAME)]
    cands.append(os.path.normpath(os.path.join(here, "..", "..", "..", "..", "standards", CHECKLIST_NAME)))
    return next((c for c in cands if c and os.path.isfile(c)), None)



def _col_index(ref):
    n = 0
    for ch in re.match(r"[A-Z]+", ref).group(0):
        n = n * 26 + ord(ch) - 64
    return n - 1


def _cell_text(c, shared):
    t = c.get("t")
    if t == "inlineStr":
        return "".join(x.text or "" for x in c.iter("{%s}t" % _NS["m"]))
    node = c.find("m:v", _NS)
    v = "" if node is None or node.text is None else node.text
    if t == "s" and v != "":
        v = shared[int(v)]
    return v


def _row_values(row, shared):
    vals = {}
    for c in row.findall("m:c", _NS):
        vals[_col_index(c.get("r"))] = _cell_text(c, shared)
    if not vals:
        return []
    return [vals.get(i, "") for i in range(max(vals) + 1)]


def read_xlsx(path):
    """First worksheet of an .xlsx as a list of dicts keyed by the header row (stdlib only)."""
    import zipfile
    import xml.etree.ElementTree as ET

    with zipfile.ZipFile(path) as z:
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", _NS):
                shared.append("".join(t.text or "" for t in si.iter("{%s}t" % _NS["m"])))
        sheet = ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
    table = [row for row in (_row_values(r, shared) for r in sheet.iter("{%s}row" % _NS["m"])) if row]
    if not table:
        return []
    head = table[0]
    return [dict(zip(head, r + [""] * (len(head) - len(r)))) for r in table[1:]]



def is_terraform_path(p):
    return p.endswith((".tf", ".tfvars", ".tf.json", ".tfvars.json")) or os.path.basename(p) == ".terraform.lock.hcl"



def change_scopes(paths):
    scopes = set()
    for p in paths:
        if is_terraform_path(p):
            scopes.update(("infra", "terraform"))
        if p.startswith(("api/", "server/", "backend/", "services/", "migrations/", "db/", "drizzle/", "prisma/", "apps/api/", "packages/types/")):
            scopes.add("api")
        elif p.startswith(("web/", "frontend/", "client/", "ui/", "apps/web/")):
            scopes.add("web")
        elif p.startswith(("infra/", "terraform/", "k8s/", "helm/", ".circleci/", ".github/", "scripts/")) or os.path.basename(p).startswith("Dockerfile"):
            scopes.add("infra")
        elif p.startswith(("specs/", "docs/")):
            scopes.add("docs")
        elif not is_terraform_path(p):
            scopes.update(("api", "web"))
    return scopes



def section_no(row):
    m = re.match(r"\s*(\d+)\.", row.get("Section") or "")
    return int(m.group(1)) if m else 0



def applicable(row, scopes):
    """Mirror the load table in standards/README.md."""
    app, std, sec = row.get("Applies to") or "any", row.get("Standard"), section_no(row)
    if "-TF-" in (row.get("ID") or ""):
        return "terraform" in scopes
    if scopes & {"api", "web"}:
        return app == "any" or app in scopes
    if "infra" in scopes:
        if app not in ("any", "infra"):
            return False
        return std in ("Functional", "Non-negotiable") or (std == "Security" and sec in (2, 3, 8, 9)) or (
            std == "Performance" and sec == 7)
    # docs/specs only
    return std in ("Functional", "Non-negotiable") or (std == "Security" and sec in (2, 3))



def checklist_files(pr):
    d = state_dir(pr)
    return os.path.join(d, "checklist.json"), os.path.join(d, "checklist-results.json"), os.path.join(d, "checklist.md")



def build_checklist(pr, meta):
    """Select the applicable rules for this PR and write checklist.json/.md. Returns the rows or None."""
    src = find_checklist()
    if not src:
        return None
    paths = [f["path"] for f in (meta.get("files") or [])]
    scopes = change_scopes(paths)
    rows = []
    for r in read_xlsx(src):
        if r.get("ID") and applicable(r, scopes):
            rows.append({
                "id": r["ID"], "standard": r.get("Standard", ""), "section": r.get("Section", ""),
                "title": r.get("Title", ""), "requirement": r.get("Requirement", ""),
                "severity": r.get("Default severity", ""),
            })
    cj, rj, _md = checklist_files(pr)
    head = meta.get("headRefOid")
    with open(cj, "w", encoding="utf-8") as fh:
        json.dump({"head": head, "workbook": src, "scopes": sorted(scopes), "rows": rows}, fh)
    old = load_results(pr, raw=True)
    if old.get("head") != head:  # a new head needs a fresh attestation
        with open(rj, "w", encoding="utf-8") as fh:
            json.dump({"head": head, "results": {}}, fh)
    write_checklist_md(pr)
    return rows



def load_checklist(pr):
    try:
        with open(checklist_files(pr)[0], encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError):
        return None



def load_results(pr, raw=False):
    try:
        with open(checklist_files(pr)[1], encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, json.JSONDecodeError):
        data = {}
    return data if raw else (data.get("results") or {})



def finding_matches(rule_id, finding_id):
    return finding_id == rule_id or finding_id.startswith(rule_id + "-")



def evaluate_checklist(pr, findings):
    """-> (rows with final status, problems). Findings force NOT_MET; NOT_MET needs a finding."""
    cl = load_checklist(pr)
    if not cl:
        return None
    results = load_results(pr)
    out, problems = [], {"unassessed": [], "no_finding": []}
    for r in cl["rows"]:
        hit = [f for f in findings if finding_matches(r["id"], f["id"])]
        res = results.get(r["id"]) or {}
        status = "NOT_MET" if hit else res.get("status") or "UNASSESSED"
        if status == "UNASSESSED":
            problems["unassessed"].append(r["id"])
        if status == "NOT_MET" and not hit:
            problems["no_finding"].append(r["id"])
        out.append(dict(r, status=status, note=res.get("note", ""), findings=len(hit)))
    return out, problems



_SPECIALIST_MAP = {
    "func": ("Non-negotiable", "Functional"),
    "sec": ("Non-negotiable", "Security"),
    "perf": ("Performance",),
    "ref": ("Refactor",),
}


def _compact_rule_text(r):
    title, req = (r.get("title") or "").strip(), (r.get("requirement") or "").strip()
    stem = title.rstrip("…").strip()
    if not title or (stem and req.startswith(stem)):
        return req
    return "%s — %s" % (title, req)


def _write_specialist_checklists(pr, cl, rows, box):
    d = state_dir(pr)
    for slug, stds in _SPECIALIST_MAP.items():
        sub = [r for r in rows if r["standard"] in stds]
        lines = ["# Scoped %s checklist (head %s, scope: %s)" % (
            slug.upper(), (cl.get("head") or "")[:12], ", ".join(cl["scopes"]) or "any")]
        for r in sub:
            lines.append("- %s `%s` (%s) %s" % (box[r["status"]], r["id"], r["severity"], _compact_rule_text(r)))
        with open(os.path.join(d, "checklist-%s.md" % slug), "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")


def write_checklist_md(pr, findings=None):
    cl = load_checklist(pr)
    if not cl:
        return None
    ev = evaluate_checklist(pr, findings or [])
    rows = ev[0]
    box = {"MET": "[x]", "NOT_MET": "[!]", "NA": "[-]", "UNASSESSED": "[ ]"}
    lines = ["# Standards checklist", "",
             "Workbook: %s  ·  scope: %s  ·  head: %s" % (cl["workbook"], ", ".join(cl["scopes"]), (cl.get("head") or "")[:12]),
             "", "`[ ]` unassessed · `[x]` met · `[!]` not met (needs a finding) · `[-]` n/a", ""]
    cur = None
    for r in rows:
        if r["standard"] != cur:
            cur = r["standard"]
            lines += ["", "## %s" % cur, ""]
        lines.append("- %s `%s` (%s) %s%s" % (box[r["status"]], r["id"], r["severity"], _compact_rule_text(r),
                                              "  _(%s)_" % r["note"] if r["note"] else ""))
    with open(checklist_files(pr)[2], "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    _write_specialist_checklists(pr, cl, rows, box)
    return checklist_files(pr)[2]



def checklist_counts(rows):
    c = {"MET": 0, "NOT_MET": 0, "NA": 0, "UNASSESSED": 0}
    for r in rows:
        c[r["status"]] += 1
    return c



def apply_results(pr, text):
    """Lines: `<ID | PREFIX* | ALL> MET|NOT_MET|NA [-- note]`. Explicit IDs win over wildcards."""
    cl = load_checklist(pr)
    if not cl:
        raise Err("no checklist for this PR; run `prepare` (is %s installed next to the standards?)" % CHECKLIST_NAME)
    ids = [r["id"] for r in cl["rows"]]
    data = load_results(pr, raw=True)
    results = dict(data.get("results") or {})
    explicit, wild = {}, []
    for no, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        m = re.match(r"^(\S+)\s+(MET|NOT_MET|NA)(?:\s+--\s*(.*))?$", line)
        if not m:
            raise Err("line %d: expected `<ID|PREFIX*|ALL> MET|NOT_MET|NA [-- note]`, got %r" % (no, line))
        key, status, note = m.group(1), m.group(2), (m.group(3) or "").strip()
        if key == "ALL" or key.endswith("*"):
            pre = "" if key == "ALL" else key[:-1]
            hits = [i for i in ids if i.startswith(pre)]
            if not hits:
                raise Err("line %d: no checklist rule matches %r" % (no, key))
            wild.append((hits, status, note))
        else:
            if key not in ids:
                raise Err("line %d: %r is not in this PR's checklist (see `checklist`)" % (no, key))
            explicit[key] = {"status": status, "note": note}
    for hits, status, note in wild:
        for i in hits:
            results[i] = {"status": status, "note": note}
    results.update(explicit)
    with open(checklist_files(pr)[1], "w", encoding="utf-8") as fh:
        json.dump({"head": cl.get("head"), "results": results}, fh)
    clear_pending(pr)  # the attestation changed; the findings must be previewed again



def cmd_checklist(pr, stdin_text=None, full=False):
    meta = None
    if not load_checklist(pr):
        meta = pr_meta(pr)
        if build_checklist(pr, meta) is None:
            raise Err("%s not found (looked in standards/, docs/standards/, $STANDARDS_CHECKLIST_XLSX)" % CHECKLIST_NAME)
    if stdin_text is not None:
        apply_results(pr, stdin_text)
    rows, problems = evaluate_checklist(pr, [])
    path = write_checklist_md(pr)
    c = checklist_counts(rows)
    print("checklist: %d rules · %d met · %d not met · %d n/a · %d unassessed" % (
        len(rows), c["MET"], c["NOT_MET"], c["NA"], c["UNASSESSED"]))
    print("file: %s" % path)
    todo = [r for r in rows if r["status"] == "UNASSESSED"]
    for r in todo[: (len(todo) if full else 40)]:
        print("  [ ] %s (%s) %s" % (r["id"], r["severity"], r["title"]))
        if full:
            print("        %s" % r["requirement"])
    if len(todo) > 40 and not full:
        print("  … %d more (use --full or read the file)" % (len(todo) - 40))
    if todo:
        print("attest with: checklist --stdin <<'EOF'\n  SEC-A01* MET\n  PERF-WEB-3 NA -- no client bundle change\n  ALL MET\nEOF")



def checklist_problems(rows_problems):
    rows, problems = rows_problems
    msgs = []
    if problems["unassessed"]:
        msgs.append("%d checklist rule(s) not assessed (e.g. %s)" % (len(problems["unassessed"]), ", ".join(problems["unassessed"][:5])))
    if problems["no_finding"]:
        msgs.append("NOT_MET without a finding: %s — add the finding or change the status" % ", ".join(problems["no_finding"][:5]))
    return msgs



def checklist_section(rows):
    c = checklist_counts(rows)
    done = len(rows) - c["NA"]
    lines = ["### Standards checklist", "",
             "%d of %d applicable rules met · %d not met · %d n/a" % (c["MET"], done, c["NOT_MET"], c["NA"]), "",
             "| Standard | Met | Not met | N/A |", "|:--|--:|--:|--:|"]
    order = []
    for r in rows:
        if r["standard"] not in order:
            order.append(r["standard"])
    for s in order:
        sub = [r for r in rows if r["standard"] == s]
        sc = checklist_counts(sub)
        lines.append("| %s | %d | %d | %d |" % (s, sc["MET"], sc["NOT_MET"], sc["NA"]))
    lines.append("")
    bad = [r for r in rows if r["status"] == "NOT_MET"]
    if bad:
        lines += ["**Not met:** " + ", ".join("`%s`" % r["id"] for r in bad[:40]), ""]
    na = [r for r in rows if r["status"] == "NA"]
    if na:
        lines += ["<details><summary>Not applicable (%d)</summary>" % len(na), ""]
        lines += ["- `%s` %s%s" % (r["id"], cell(r["title"], 70), " — " + cell(r["note"], 80) if r["note"] else "") for r in na[:60]]
        lines += ["", "</details>", ""]
    return lines
