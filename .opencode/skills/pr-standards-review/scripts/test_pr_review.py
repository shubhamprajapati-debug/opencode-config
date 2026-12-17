"""Characterization tests for pr_review.py pure logic.

Behaviour pinned before the module split: reference parsing, diff slicing, finding
parsing/verdicts, thread fingerprints, checklist selection, and review rendering.
"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))

import pr_review
from pr_review_impl import checklist as checklist_impl
from pr_review_impl import commands as commands_impl
from pr_review_impl import publish as publish_impl
from pr_review_impl import diff as diff_impl


class ParsePrTests(unittest.TestCase):
    def test_github_url(self):
        self.assertEqual(
            pr_review.parse_pr("https://github.com/acme/app/pull/42"),
            {"host": "github.com", "owner": "acme", "repo": "app", "number": 42},
        )

    def test_url_with_trailing_path(self):
        self.assertEqual(
            pr_review.parse_pr("https://github.com/acme/app/pull/42/files"),
            {"host": "github.com", "owner": "acme", "repo": "app", "number": 42},
        )

    def test_enterprise_host(self):
        self.assertEqual(
            pr_review.parse_pr("https://git.acme.dev/acme/app/pull/7"),
            {"host": "git.acme.dev", "owner": "acme", "repo": "app", "number": 7},
        )

    def test_owner_repo_number(self):
        self.assertEqual(
            pr_review.parse_pr("acme/app#42"),
            {"host": "github.com", "owner": "acme", "repo": "app", "number": 42},
        )

    def test_invalid_ref_raises(self):
        with self.assertRaises(pr_review.Err):
            pr_review.parse_pr("not a pr")


class ParseDiffLinesTests(unittest.TestCase):
    PATCH = """diff --git a/a.py b/a.py
index 111..222 100644
--- a/a.py
+++ b/a.py
@@ -1,3 +1,4 @@
 old
-gone
+new
 context
diff --git a/new.py b/new.py
new file mode 100644
--- /dev/null
+++ b/new.py
@@ -0,0 +1,2 @@
+one
+two
diff --git a/gone.py b/gone.py
deleted file mode 100644
--- a/gone.py
+++ /dev/null
@@ -1,2 +0,0 @@
-a
-b
"""

    def test_right_side_lines_include_context_but_not_deletions(self):
        self.assertEqual(
            pr_review.parse_diff_lines(self.PATCH),
            {"a.py": [1, 2, 3], "new.py": [1, 2]},
        )

    def test_removed_file_is_not_mapped(self):
        self.assertNotIn("gone.py", pr_review.parse_diff_lines(self.PATCH))

    def test_empty_patch(self):
        self.assertEqual(pr_review.parse_diff_lines(""), {})


class SlimPatchTests(unittest.TestCase):
    PATCH = """diff --git a/src/a.py b/src/a.py
--- a/src/a.py
+++ b/src/a.py
@@ -1,3 +1,4 @@
 context one
-old
+new
+extra
 context two
diff --git a/package-lock.json b/package-lock.json
--- a/package-lock.json
+++ b/package-lock.json
@@ -1,2 +1,2 @@
-old lock
+new lock
 context
"""

    def test_context_lines_are_dropped_and_added_lines_carry_exact_line_numbers(self):
        slim = pr_review.slim_patch(self.PATCH)
        self.assertIn("[L2] +new\n[L3] +extra", slim)
        self.assertNotIn("context one", slim)
        self.assertNotIn("context two", slim)

    def test_noise_file_is_stubbed_with_stats(self):
        slim = pr_review.slim_patch(
            self.PATCH, [{"path": "package-lock.json", "additions": 100, "deletions": 50}]
        )
        self.assertIn("# skipped — lockfile/generated churn (100 additions, 50 deletions), not reviewable", slim)
        self.assertNotIn("new lock", slim)

    def test_empty_patch_is_returned_unchanged(self):
        self.assertEqual(pr_review.slim_patch(""), "")
        self.assertEqual(pr_review.slim_patch("   \n"), "   \n")

    def test_line_map_still_comes_from_the_full_patch(self):
        slim = pr_review.slim_patch(self.PATCH)
        self.assertNotIn("context one", slim)
        self.assertEqual(pr_review.parse_diff_lines(self.PATCH)["src/a.py"], [1, 2, 3, 4])


class ParseFindingsTests(unittest.TestCase):
    def test_parses_and_sorts_by_severity_then_location(self):
        findings = pr_review.parse_findings(
            "MAJOR REF-2 src/b.py:10 -- issue two -> fix two\n"
            "NIT FUNC-1 src/a.py -- issue one\n"
            "BLOCKER SEC-A01-2 apps/api/x.ts:5 -- issue three\n"
        )
        self.assertEqual([f["id"] for f in findings], ["SEC-A01-2", "REF-2", "FUNC-1"])
        self.assertEqual(findings[0]["line"], 5)
        self.assertEqual(findings[1]["fix"], "fix two")
        self.assertEqual(findings[2]["line"], None)
        self.assertEqual(findings[2]["fix"], "")

    def test_comments_blank_lines_and_none_are_ignored(self):
        self.assertEqual(pr_review.parse_findings("# note\n\nnone\n(none)\n"), [])

    def test_nn_non_negotiable_prefix_is_accepted(self):
        findings = pr_review.parse_findings("BLOCKER NN-1 src/api/x.ts:12 -- missing auth -> add guard\n")
        self.assertEqual(findings[0]["id"], "NN-1")
        self.assertEqual(pr_review.standard_file("NN-1"), "README.md")

    def test_id_needs_a_standards_prefix(self):
        with self.assertRaises(pr_review.Err):
            pr_review.parse_findings("MINOR TEST-1 a.py:1 -- issue")

    def test_bad_line_raises_with_line_number(self):
        with self.assertRaisesRegex(pr_review.Err, "line 1 is not a finding"):
            pr_review.parse_findings("this is not a finding")


class VerdictTests(unittest.TestCase):
    def test_blocker_requests_changes(self):
        self.assertEqual(pr_review.verdict_for([{"severity": "BLOCKER"}]), ("NEEDS CHANGES", "REQUEST_CHANGES"))

    def test_major_requests_changes(self):
        self.assertEqual(pr_review.verdict_for([{"severity": "MAJOR"}]), ("NEEDS CHANGES", "REQUEST_CHANGES"))

    def test_minor_is_a_comment(self):
        self.assertEqual(pr_review.verdict_for([{"severity": "MINOR"}]), ("PASS WITH WARNINGS", "COMMENT"))

    def test_no_findings_is_pass(self):
        self.assertEqual(pr_review.verdict_for([]), ("PASS", "COMMENT"))


class ThreadTests(unittest.TestCase):
    def thread(self, tid, resolved=False, outdated=False, bodies=(), dbids=()):
        nodes = []
        for i, body in enumerate(bodies):
            nodes.append({"body": body, "databaseId": dbids[i] if i < len(dbids) else None})
        return {"id": tid, "isResolved": resolved, "isOutdated": outdated, "comments": {"nodes": nodes}}

    def test_fingerprint_is_order_independent(self):
        a = self.thread("t1")
        b = self.thread("t2", resolved=True)
        self.assertEqual(pr_review.thread_fingerprint([a, b]), pr_review.thread_fingerprint([b, a]))

    def test_fingerprint_changes_with_state(self):
        before = pr_review.thread_fingerprint([self.thread("t1")])
        after = pr_review.thread_fingerprint([self.thread("t1", resolved=True)])
        self.assertNotEqual(before, after)

    def test_unresolved_ours_only(self):
        ours = self.thread("ours", bodies=[pr_review.MARKER])
        inline = self.thread("inline", bodies=["x", pr_review.INLINE_MARKER])
        theirs = self.thread("theirs", bodies=["plain"])
        resolved = self.thread("resolved", resolved=True, bodies=[pr_review.MARKER])
        self.assertEqual(
            [t["id"] for t in pr_review.unresolved_ours([ours, inline, theirs, resolved])],
            ["ours", "inline"],
        )

    def test_resolved_ours_comment_ids(self):
        ours = self.thread("ours", resolved=True, bodies=[pr_review.MARKER], dbids=[42])
        inline = self.thread("inline", resolved=True, bodies=[pr_review.INLINE_MARKER], dbids=[43])
        unresolved = self.thread("open", bodies=[pr_review.MARKER], dbids=[44])
        theirs = self.thread("theirs", resolved=True, bodies=["plain"], dbids=[45])
        self.assertEqual(pr_review.resolved_ours_comment_ids([ours, inline, unresolved, theirs]), {42, 43})


class ChecklistSelectionTests(unittest.TestCase):
    def row(self, rid, standard="Functional", section="1. Goal", applies="any"):
        return {"ID": rid, "Standard": standard, "Section": section, "Applies to": applies}

    def test_change_scopes(self):
        self.assertEqual(pr_review.change_scopes(["infra/main.tf"]), {"infra", "terraform"})
        self.assertEqual(pr_review.change_scopes(["docs/readme.md"]), {"docs"})
        self.assertEqual(pr_review.change_scopes(["apps/web/x.ts"]), {"web"})
        self.assertEqual(pr_review.change_scopes(["apps/api/x.ts"]), {"api"})
        self.assertEqual(pr_review.change_scopes(["packages/types/x.ts"]), {"api"})
        self.assertEqual(pr_review.change_scopes(["README.md"]), {"api", "web"})
        self.assertEqual(pr_review.change_scopes([".github/workflows/x.yml"]), {"infra"})
        self.assertEqual(pr_review.change_scopes(["Dockerfile"]), {"infra"})
        self.assertEqual(pr_review.change_scopes([".terraform.lock.hcl"]), {"infra", "terraform"})

    def test_section_number(self):
        self.assertEqual(pr_review.section_no({"Section": "2. Authentication"}), 2)
        self.assertEqual(pr_review.section_no({"Section": " 10. Logging"}), 10)
        self.assertEqual(pr_review.section_no({"Section": "Goals"}), 0)

    def test_terraform_rules_need_terraform_scope(self):
        self.assertFalse(pr_review.applicable(self.row("SEC-TF-1"), {"infra"}))
        self.assertTrue(pr_review.applicable(self.row("SEC-TF-1"), {"infra", "terraform"}))

    def test_api_scope_uses_applies_to(self):
        self.assertTrue(pr_review.applicable(self.row("FUNC-1", applies="any"), {"api"}))
        self.assertTrue(pr_review.applicable(self.row("SEC-1", applies="web"), {"web"}))
        self.assertFalse(pr_review.applicable(self.row("SEC-1", applies="web"), {"api"}))

    def test_infra_scope_is_functional_plus_security_sections(self):
        self.assertTrue(pr_review.applicable(self.row("FUNC-1"), {"infra"}))
        self.assertTrue(pr_review.applicable(self.row("SEC-1", "Security", "2. Auth"), {"infra"}))
        self.assertFalse(pr_review.applicable(self.row("SEC-1", "Security", "5. Input"), {"infra"}))
        self.assertTrue(pr_review.applicable(self.row("PERF-1", "Performance", "7. Bulk"), {"infra"}))
        self.assertFalse(pr_review.applicable(self.row("PERF-1", "Performance", "2. Web"), {"infra"}))
        self.assertFalse(pr_review.applicable(self.row("REF-1", "Refactoring", "1. X"), {"infra"}))

    def test_docs_scope_is_functional_plus_security_2_3(self):
        self.assertTrue(pr_review.applicable(self.row("FUNC-1"), {"docs"}))
        self.assertTrue(pr_review.applicable(self.row("SEC-1", "Security", "3. Secrets"), {"docs"}))
        self.assertFalse(pr_review.applicable(self.row("SEC-1", "Security", "4. Data"), {"docs"}))
        self.assertFalse(pr_review.applicable(self.row("PERF-1", "Performance", "1. X"), {"docs"}))

    def test_finding_matches_rule_and_sub_rule(self):
        self.assertTrue(pr_review.finding_matches("SEC-A01", "SEC-A01"))
        self.assertTrue(pr_review.finding_matches("SEC-A01", "SEC-A01-2"))
        self.assertFalse(pr_review.finding_matches("SEC-A01", "SEC-A02-1"))

    def test_checklist_counts(self):
        rows = [{"status": s} for s in ("MET", "MET", "NOT_MET", "NA", "UNASSESSED")]
        self.assertEqual(
            pr_review.checklist_counts(rows),
            {"MET": 2, "NOT_MET": 1, "NA": 1, "UNASSESSED": 1},
        )

    def test_standard_file(self):
        self.assertEqual(pr_review.standard_file("SEC-A01-2"), "02-security.md")
        self.assertEqual(pr_review.standard_file("FUNC-1"), "01-functional.md")
        self.assertIsNone(pr_review.standard_file("TEST-1"))


class RenderTests(unittest.TestCase):
    META = {
        "headRefOid": "abcdef1234567890",
        "baseRefName": "main",
        "files": [{"path": "a.py", "status": "modified", "additions": 2, "deletions": 1}],
        "commits": [],
    }
    PR = {"host": "github.com", "owner": "o", "repo": "r", "number": 1}

    def finding(self, severity="MINOR", line=3):
        return {
            "severity": severity,
            "id": "REF-1",
            "path": "a.py",
            "line": line,
            "issue": "too complex",
            "fix": "split it",
        }

    def test_cell_is_one_line_and_pipe_safe(self):
        self.assertEqual(pr_review.cell("a|b\n c"), "a\\|b c")

    def test_cell_truncates(self):
        self.assertEqual(pr_review.cell("abcdef", 5), "abcd…")

    def test_sev_label(self):
        self.assertEqual(pr_review.sev_label("BLOCKER"), "Blocker")

    def test_inline_body(self):
        body = pr_review.inline_body(self.finding())
        self.assertIn("🟡 Minor", body)
        self.assertIn("`REF-1`", body)
        self.assertIn("**Fix:** split it", body)
        self.assertTrue(body.endswith(pr_review.INLINE_MARKER))

    def test_summary_body_with_findings(self):
        body = pr_review.summary_body(self.PR, self.META, [self.finding()], "PASS WITH WARNINGS", [])
        self.assertTrue(body.startswith(pr_review.MARKER))
        self.assertIn("## Code review — a few things to address", body)
        self.assertIn("`abcdef123456` · 1 file · +2 −1", body)
        self.assertIn("**1 finding** — 1 minor, commented on the affected lines.", body)
        self.assertIn("| 1 | 🟡 Minor | `REF-1` | `a.py:3` | too complex |", body)

    def test_summary_body_without_findings(self):
        body = pr_review.summary_body(self.PR, self.META, [], "PASS", [])
        self.assertIn("No issues found against [`standards/`]", body)
        self.assertIn("https://github.com/o/r/blob/main/standards/README.md", body)
        self.assertIn("<details><summary>1 changed file</summary>", body)

    def test_summary_body_lists_unanchored_and_checklist(self):
        checklist = [
            {"id": "SEC-1", "standard": "Security", "status": "MET", "title": "auth", "note": ""},
        ]
        body = pr_review.summary_body(
            self.PR, self.META, [self.finding()], "PASS WITH WARNINGS", [self.finding()], checklist
        )
        self.assertIn("<details><summary>Finding without an inline comment (1)</summary>", body)
        self.assertIn("### Standards checklist", body)
        self.assertIn("| Security | 1 | 0 | 0 |", body)


class DetectTicketTests(unittest.TestCase):
    def test_ticket_from_title_body_or_branch(self):
        self.assertEqual(diff_impl._detect_ticket({"title": "PROJ-12 work"}), "PROJ-12")
        self.assertEqual(diff_impl._detect_ticket({"body": "fixes app-7"}), "APP-7")
        self.assertEqual(diff_impl._detect_ticket({"headRefName": "ENG-99-branch"}), "ENG-99")

    def test_missing_ticket_is_none(self):
        self.assertIsNone(diff_impl._detect_ticket({"title": "no id utf-8 sha-256"}))


class PublishHelpersTests(unittest.TestCase):
    def finding(self, line=3, path="a.py"):
        return {
            "severity": "MINOR",
            "id": "REF-1",
            "path": path,
            "line": line,
            "issue": "too complex",
            "fix": "split it",
        }

    def test_place_findings_separates_inline_and_summary(self):
        comments, unanchored, placement = publish_impl._place_findings(
            [self.finding(), self.finding(line=99), self.finding(line=None)],
            {"a.py": [3]},
        )
        self.assertEqual(len(comments), 1)
        self.assertEqual(comments[0]["line"], 3)
        self.assertEqual(comments[0]["side"], "RIGHT")
        self.assertIn("REF-1", comments[0]["body"])
        self.assertEqual([f["line"] for f in unanchored], [99, None])
        self.assertEqual(placement, ["inline", "summary", "summary"])

    def test_place_findings_caps_inline_threads(self):
        line_map = {"a.py": list(range(1, pr_review.MAX_INLINE + 2))}
        findings = [self.finding(line=i) for i in range(1, pr_review.MAX_INLINE + 2)]
        comments, unanchored, _placement = publish_impl._place_findings(findings, line_map)
        self.assertEqual(len(comments), pr_review.MAX_INLINE)
        self.assertEqual(len(unanchored), 1)

    def test_fingerprint_is_stable_and_includes_checklist(self):
        finding = self.finding()
        met = ([{"id": "SEC-1", "status": "MET"}], {})
        not_met = ([{"id": "SEC-1", "status": "NOT_MET"}], {})
        first = publish_impl._finding_fingerprint([finding], met)
        self.assertEqual(first, publish_impl._finding_fingerprint([finding], met))
        self.assertNotEqual(first, publish_impl._finding_fingerprint([finding], not_met))
        self.assertEqual(len(first), 16)

    def test_post_review_retries_request_changes_as_comment(self):
        seen = []

        class Result:
            stdout = '{"id": 7}'

        def fake_api(pr, path, method="GET", fields=None, input_obj=None, check=True, timeout=120):
            seen.append(input_obj["event"])
            if len(seen) == 1:
                raise pr_review.Err("422 Unprocessable Entity")
            return Result()

        payload = {"event": "REQUEST_CHANGES"}
        with mock.patch.object(publish_impl, "api", fake_api):
            created = publish_impl._post_review({"number": 1}, payload)
        self.assertEqual(seen, ["REQUEST_CHANGES", "COMMENT"])
        self.assertEqual(payload["event"], "COMMENT")
        self.assertEqual(created, {"id": 7})

    def test_placement_note_explains_where_the_finding_goes(self):
        self.assertEqual(publish_impl._placement_note(self.finding(), "inline"),
                         "inline thread on that line")
        self.assertEqual(publish_impl._placement_note(self.finding(line=99), "summary"),
                         "review summary (that line is not in this diff)")
        self.assertEqual(publish_impl._placement_note(self.finding(line=None), "summary"),
                         "review summary (no line given)")

    def test_own_pr_softens_request_changes_only(self):
        self.assertEqual(publish_impl._soften_own_pr_event("REQUEST_CHANGES", True), "COMMENT")
        self.assertEqual(publish_impl._soften_own_pr_event("REQUEST_CHANGES", False), "REQUEST_CHANGES")
        self.assertEqual(publish_impl._soften_own_pr_event("COMMENT", True), "COMMENT")

    def test_prepared_head_guard(self):
        publish_impl._guard_prepared_head({"prepared_head": "old"}, "new", force=True)
        publish_impl._guard_prepared_head({}, "new", force=False)
        with self.assertRaises(pr_review.Err):
            publish_impl._guard_prepared_head({"prepared_head": "old"}, "new", force=False)

    def test_already_reviewed_refreshes_threads_and_saves(self):
        state = {"head": "h", "findings_hash": "f"}
        with mock.patch.object(publish_impl, "threads", return_value=[]), \
             mock.patch.object(publish_impl, "thread_fingerprint", return_value="fp"), \
             mock.patch.object(publish_impl, "save_state") as save:
            self.assertTrue(publish_impl._already_reviewed(state, "h", "f", False, {"number": 1}))
            save.assert_called_once()
        self.assertEqual(state["threads"], "fp")
        self.assertFalse(publish_impl._already_reviewed({"head": "h", "findings_hash": "f"},
                                                       "h", "f", force=True, pr={"number": 1}))


class LocalAndCompactChecklistTests(unittest.TestCase):
    def test_compact_rule_text_deduplicates_truncated_title_prefix(self):
        rule = {
            "title": "Identity comes from X-User-Id/X-User-Role…",
            "requirement": "Identity comes from X-User-Id/X-User-Role; no JWT at the API.",
        }
        self.assertEqual(
            checklist_impl._compact_rule_text(rule),
            "Identity comes from X-User-Id/X-User-Role; no JWT at the API.",
        )

    def test_compact_rule_text_keeps_distinct_title(self):
        rule = {"title": "(BOLA/IDOR)", "requirement": "Every id is resolved through caller scope."}
        self.assertEqual(
            checklist_impl._compact_rule_text(rule),
            "(BOLA/IDOR) — Every id is resolved through caller scope.",
        )

    def test_is_own_pr_skips_gh_for_local_host(self):
        self.assertFalse(publish_impl._is_own_pr({"author": {"login": "me"}}, {"host": "local"}))

    def test_read_at_head_reads_working_tree_for_local_host(self):
        text = commands_impl.read_at_head({"host": "local"}, "README.md")
        self.assertTrue(len(text) > 0)

    def test_extract_changed_symbols_and_routing_recommendation(self):
        patch = (
            "+++ b/src/users.ts\n"
            "+export async function resolveUserAccount(id: string) {\n"
            "+export interface AccountSummary {\n"
        )
        self.assertEqual(diff_impl.extract_changed_symbols(patch), ["resolveUserAccount", "AccountSummary"])
        docs_only = diff_impl.recommend_review_mode(
            [{"path": "docs/guide.md", "additions": 30, "deletions": 5}], {"docs"}
        )
        self.assertEqual(docs_only["mode"], "single-pass")
        self.assertEqual(docs_only["specialists"], ["func", "sec"])
        self.assertFalse(docs_only["scout_needed"])
        high_risk = diff_impl.recommend_review_mode(
            [{"path": "src/auth/guard.ts", "additions": 40, "deletions": 10}], {"api"}
        )
        self.assertEqual(high_risk["mode"], "fan-out")
        self.assertTrue(high_risk["high_risk"])
        self.assertTrue(high_risk["scout_needed"])


if __name__ == "__main__":
    unittest.main()
