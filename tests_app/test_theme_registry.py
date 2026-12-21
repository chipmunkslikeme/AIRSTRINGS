"""Tests for extensible theme manifest validation and discovery."""

import json
import tempfile
import unittest
from pathlib import Path

from app.themes.registry import (
    ThemeRegistry,
    ThemeValidationError,
    validate_theme_manifest,
)


BUILTIN_MANIFEST_DIR = Path(__file__).resolve().parents[1] / "app" / "themes" / "manifests"


class ThemeRegistryTests(unittest.TestCase):
    def test_draft_obsidian_pink_manifest_loads_and_emits_css_vars(self):
        registry = ThemeRegistry([BUILTIN_MANIFEST_DIR])
        themes = registry.refresh()
        self.assertEqual(registry.errors, ())
        self.assertGreaterEqual(len(themes), 1)

        draft = registry.get("draft-obsidian-pink")
        self.assertIsNotNone(draft)
        self.assertTrue(draft.is_draft)
        css_vars = draft.to_css_variables()
        self.assertEqual(css_vars["--as-surfaces-background"], "#0a0a0d")
        self.assertEqual(css_vars["--as-accents-primary"], "#ff2d87")
        self.assertEqual(css_vars["--as-effects-glow-intensity"], "0.85")

    def test_user_theme_directory_overrides_builtin_and_reports_invalid_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            override_dir = Path(tmp)
            valid_override = {
                "schema_version": 1,
                "id": "draft-obsidian-pink",
                "name": "Custom Override",
                "tokens": {
                    "surfaces": {"background": "#000000"},
                    "accents": {"primary": "#ff0066"},
                    "typography": {},
                    "controls": {},
                    "instrument": {},
                    "effects": {},
                },
            }
            (override_dir / "override.json").write_text(
                json.dumps(valid_override),
                encoding="utf-8",
            )
            (override_dir / "broken.json").write_text("{not json", encoding="utf-8")

            registry = ThemeRegistry([BUILTIN_MANIFEST_DIR, override_dir])
            registry.refresh()

            theme = registry.get("draft-obsidian-pink")
            self.assertIsNotNone(theme)
            self.assertEqual(theme.name, "Custom Override")
            self.assertEqual(len(registry.errors), 1)
            self.assertEqual(registry.errors[0][0].name, "broken.json")

    def test_missing_required_group_raises_validation_error(self):
        with self.assertRaises(ThemeValidationError):
            validate_theme_manifest(
                {
                    "id": "incomplete",
                    "name": "Incomplete",
                    "tokens": {"surfaces": {}},
                }
            )


if __name__ == "__main__":
    unittest.main()
