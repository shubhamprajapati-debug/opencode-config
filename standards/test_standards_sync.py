"""Harness integrity tests: standards-checklist.xlsx sync + agent/command/script wiring."""
import glob
import os
import pathlib
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, ".opencode", "skills", "pr-standards-review", "scripts"))
sys.path.insert(0, os.path.join(ROOT, ".opencode"))

import model_config  # noqa: E402
import pr_review  # noqa: E402

BOLD_ID_RE = re.compile(r"^- \*\*`([A-Z]+(?:-[A-Z0-9]+)+)`")


class StandardsChecklistSyncTests(unittest.TestCase):
    def test_every_markdown_rule_id_exists_in_checklist_workbook(self):
        wb_path = os.path.join(HERE, "standards-checklist.xlsx")
        self.assertTrue(os.path.isfile(wb_path))
        wb_ids = {r["ID"].split("~")[0] for r in pr_review.read_xlsx(wb_path) if r.get("ID")}

        # Non-negotiables in README.md
        readme = pathlib.Path(os.path.join(HERE, "README.md")).read_text(encoding="utf-8")
        block = readme.split("## Non-negotiables", 1)[1].split("\n## ", 1)[0]
        nn_ids = {"NN-%s" % m.group(1) for m in re.finditer(r"^(\d+)\. ", block, re.M)}
        self.assertTrue(nn_ids.issubset(wb_ids), "Missing NN IDs: %s" % sorted(nn_ids - wb_ids))

        # Native bold IDs across 01..04 markdown files
        md_ids = set()
        for fname in ("01-functional.md", "02-security.md", "03-performance.md", "04-refactor.md"):
            in_code = False
            for line in pathlib.Path(os.path.join(HERE, fname)).read_text(encoding="utf-8").splitlines():
                if line.startswith("```"):
                    in_code = not in_code
                    continue
                if not in_code:
                    m = BOLD_ID_RE.match(line)
                    if m:
                        md_ids.add(m.group(1))
        missing = sorted(md_ids - wb_ids)
        self.assertEqual(missing, [], "Checklist workbook is out of sync with markdown standards: %s" % missing)


class HarnessWiringTests(unittest.TestCase):
    def test_every_command_targets_an_existing_agent(self):
        agents = {pathlib.Path(p).stem for p in glob.glob(os.path.join(ROOT, ".opencode", "agents", "*.md"))}
        for cmd_file in glob.glob(os.path.join(ROOT, ".opencode", "commands", "*.md")):
            txt = pathlib.Path(cmd_file).read_text(encoding="utf-8")
            m = re.search(r"^agent:\s*(.+)$", txt, re.M)
            if m:
                self.assertIn(m.group(1).strip(), agents, cmd_file)

    def test_every_subagent_permission_targets_a_known_agent(self):
        known = {
            pathlib.Path(p).stem
            for p in (
                glob.glob(os.path.join(ROOT, ".opencode", "agents", "*.md"))
                + glob.glob(os.path.join(ROOT, ".opencode", "skills", "*", "agents", "*.md"))
            )
        } | {"explore", "general", "*"}
        for p in (
            glob.glob(os.path.join(ROOT, ".opencode", "agents", "*.md"))
            + glob.glob(os.path.join(ROOT, ".opencode", "skills", "*", "agents", "*.md"))
        ):
            fm = pathlib.Path(p).read_text(encoding="utf-8").split("\n---\n", 1)[0]
            for m in re.finditer(r"action:\s*subagent\s*\n\s*resource:\s*\"?([^\n\"]+)\"?", fm):
                self.assertIn(m.group(1).strip(), known, p)

    def test_every_skill_script_referenced_in_agents_exists(self):
        skill_scripts = {
            os.path.relpath(p, ROOT)
            for p in glob.glob(os.path.join(ROOT, ".opencode", "skills", "*", "scripts", "*"))
            if os.path.isfile(p)
        }
        skill_names = "|".join(
            re.escape(os.path.basename(d))
            for d in glob.glob(os.path.join(ROOT, ".opencode", "skills", "*"))
            if os.path.isdir(d)
        )
        pattern = re.compile(r"((?:%s)/scripts/[A-Za-z0-9_.-]+\.(?:py|sh|mjs))" % skill_names)
        for p in (
            glob.glob(os.path.join(ROOT, ".opencode", "agents", "*.md"))
            + glob.glob(os.path.join(ROOT, ".opencode", "skills", "*", "agents", "*.md"))
        ):
            txt = pathlib.Path(p).read_text(encoding="utf-8")
            for m in pattern.finditer(txt):
                suffix = m.group(1)
                self.assertTrue(
                    any(s.endswith(suffix) for s in skill_scripts),
                    "%s references missing skill script %s" % (p, suffix),
                )

    def test_no_wildcard_script_globs_in_agent_prompt_bodies(self):
        glob_cmd = re.compile(r"\b(?:bash|python3)\s+\*[^\s`\"']+/scripts/")
        for p in (
            glob.glob(os.path.join(ROOT, ".opencode", "agents", "*.md"))
            + glob.glob(os.path.join(ROOT, ".opencode", "skills", "*", "agents", "*.md"))
        ):
            txt = pathlib.Path(p).read_text(encoding="utf-8")
            body = txt.split("\n---\n", 1)[1] if txt.startswith("---\n") and "\n---\n" in txt else txt
            self.assertIsNone(
                glob_cmd.search(body),
                "%s prompt body contains a literal '*' script glob (causes agents to guess paths)" % p,
            )

    def test_every_managed_agent_has_a_valid_configured_model(self):
        for agent, path in model_config.discover_agent_files():
            cur = model_config.read_frontmatter_model(pathlib.Path(path).read_text(encoding="utf-8"))
            self.assertIsNotNone(cur, "%s missing model:" % agent)
            self.assertEqual(model_config.resolve_model_id(cur, agent), cur)


if __name__ == "__main__":
    unittest.main()
