"""Unit tests for .opencode/model_config.py."""
import os
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(__file__))

import model_config


class ResolveModelTests(unittest.TestCase):
    def test_explicit_provider_model_and_variant(self):
        self.assertEqual(
            model_config.resolve_model_id("google/gemini-3.5-flash-lite#low"),
            "google/gemini-3.5-flash-lite#low",
        )

    def test_display_alias_with_optional_variant(self):
        self.assertEqual(
            model_config.resolve_model_id("Gemini 3.5 Flash Lite"),
            "google/gemini-3.5-flash-lite",
        )
        self.assertEqual(
            model_config.resolve_model_id("Gemini 3.8 Flash#high"),
            "google/gemini-3.8-flash#high",
        )

    def test_inherit_returns_none(self):
        self.assertIsNone(model_config.resolve_model_id("inherit"))

    def test_invalid_model_raises(self):
        with self.assertRaises(ValueError):
            model_config.resolve_model_id("unknown model name")
        with self.assertRaises(ValueError):
            model_config.resolve_model_id("bad//id ")

    def test_unavailable_models_and_bad_variants_are_rejected(self):
        with self.assertRaises(ValueError):
            model_config.resolve_model_id("opencode/glm-5.3-flash-free")
        with self.assertRaises(ValueError):
            model_config.resolve_model_id("opencode/nemotron-3.5-lightning-free#low")
        with self.assertRaises(ValueError):
            model_config.resolve_model_id("opencode/deepseek-v4.1-flash-free#medium")
        with self.assertRaises(ValueError):
            model_config.resolve_model_id("google/gemini-3.8-flash#xhigh")

    def test_every_builtin_preset_passes_live_catalog_and_variant_validation(self):
        for preset, mapping in model_config.PRESETS.items():
            for role, mid in mapping.items():
                self.assertEqual(model_config.resolve_model_id(mid, "%s:%s" % (preset, role)), mid)


class FrontmatterUpdateTests(unittest.TestCase):
    SAMPLE_WITH_MODEL = (
        "---\n"
        "description: Demo agent\n"
        "mode: subagent\n"
        "model: opencode/mimo-v2.6-flash-free\n"
        "steps: 30\n"
        "permissions:\n"
        "  - action: edit\n"
        "    resource: \"*\"\n"
        "    effect: deny\n"
        "---\n\n"
        "Prompt body stays untouched.\n"
    )
    SAMPLE_WITHOUT_MODEL = (
        "---\n"
        "description: Demo agent\n"
        "mode: all\n"
        "permissions:\n"
        "  - action: read\n"
        "    resource: \"*\"\n"
        "    effect: allow\n"
        "---\n\n"
        "Prompt body.\n"
    )

    def test_replaces_existing_model_without_touching_permissions_or_body(self):
        updated = model_config.update_frontmatter_model(
            self.SAMPLE_WITH_MODEL, "google/gemini-3.8-flash#medium"
        )
        self.assertEqual(
            model_config.read_frontmatter_model(updated),
            "google/gemini-3.8-flash#medium",
        )
        self.assertIn("Prompt body stays untouched.\n", updated)
        self.assertIn("steps: 30\npermissions:\n", updated)

    def test_inserts_model_after_mode_when_missing(self):
        updated = model_config.update_frontmatter_model(
            self.SAMPLE_WITHOUT_MODEL, "google/gemini-3.5-flash-lite#medium"
        )
        self.assertIn("mode: all\nmodel: google/gemini-3.5-flash-lite#medium\n", updated)

    def test_none_removes_model_line_for_inherit_mode(self):
        updated = model_config.update_frontmatter_model(self.SAMPLE_WITH_MODEL, None)
        self.assertIsNone(model_config.read_frontmatter_model(updated))
        self.assertNotIn("model:", updated)


class BuildPlanTests(unittest.TestCase):
    def test_default_free_preset_uses_verified_free_models(self):
        self.assertEqual(model_config.DEFAULT_PRESET, "free")
        mapping = model_config.PRESETS["free"]
        self.assertTrue(all(m.startswith("opencode/") for m in mapping.values()))
        self.assertNotEqual(mapping["lead"].split("#")[0], mapping["reviewer"].split("#")[0])

    def test_role_and_agent_overrides_take_precedence(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = pathlib.Path(tmp)
            (d / "pr-review-lead.md").write_text("---\ndescription: x\nmode: primary\n---\nbody\n")
            (d / "pr-standards-reviewer-sec.md").write_text("---\ndescription: x\nmode: subagent\n---\nbody\n")
            plan = model_config.build_plan(
                "free",
                role_overrides={"lead": "google/gemini-3.8-flash#low"},
                agent_overrides={"pr-standards-reviewer-sec": "google/gemini-4-neon#high"},
                dirs=(str(d),),
            )
        by_agent = {a: target for a, _r, _p, target in plan}
        self.assertEqual(by_agent["pr-review-lead"], "google/gemini-3.8-flash#low")
        self.assertEqual(by_agent["pr-standards-reviewer-sec"], "google/gemini-4-neon#high")

    def test_free_rotation_pools_are_disjoint_and_detectable(self):
        pool_a = set(model_config.PRESETS["free"].values())
        pool_b = set(model_config.PRESETS["free-muse"].values())
        self.assertTrue(pool_a.isdisjoint(pool_b))
        self.assertEqual(model_config.detect_active_preset(), "free")


if __name__ == "__main__":
    unittest.main()
