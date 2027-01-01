import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import palettes
from themes import Library


class GlobalPaletteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = Library()

    def test_cosmic_values_and_mode_changes(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict("os.environ", {"XDG_CONFIG_HOME": str(root)}))
        mode = root / "cosmic/com.system76.CosmicTheme.Mode/v1/is_dark"
        mode.parent.mkdir(parents=True)
        self.assertFalse(palettes.suggestions()["detected"])
        for variant, color in (("Dark", "#2955dc"), ("Light", "#345678")):
            folder = root / f"cosmic/com.system76.CosmicTheme.{variant}/v2"
            folder.mkdir(parents=True)
            mode.write_text(str(variant == "Dark").lower())
            (folder / "accent").write_text(f'(\n    base: "{color}FF",\n)')
            (folder / "background").write_text(
                '(\n        on: "#888888FF",\n    on: "#132a31ff",\n)'
            )
            result = palettes.suggestions()
            self.assertEqual(result["mode"], variant)
            self.assertEqual(result["choices"]["COSMIC"]["Accent"], color)
            self.assertEqual(result["choices"]["COSMIC"]["Panel"], "#132a31")
            for values in result["choices"].values():
                self.assertEqual(len(values), 8)

    def test_overrides_and_linked_states(self):
        draft = self.lib.default()
        self.assertEqual(draft["globalPalette"]["mode"], "COSMIC")
        draft["globalPalette"]["overrides"] = {"Accent": "#112233", "Panel": "#333344"}
        key = "com.system76.CosmicFiles"
        draft["colors"] = {key: {"slots": {"1": "#00ff00"}}}
        files = self.lib.files(draft)[1]
        self.assertIn(b"#00ff00", files[self.lib.paths[key]])
        self.assertIn(b"#112233", files[self.lib.paths["folder"]])
        for alias in self.lib.groups[self.lib.dock[10]]:
            self.assertIn(b"#333344", files[self.lib.paths[alias]])
        draft["colors"][key] = {"theme": "Original"}
        self.assertEqual(
            self.lib.files(draft)[1][self.lib.paths[key]], self.lib.art["Paper"][key]
        )
        draft["globalPalette"]["overrides"]["Accent"] = "unsafe"
        with self.assertRaises(ValueError):
            self.lib.files(draft)

    def test_every_role_is_resolved(self):
        active = palettes.suggestions()["choices"]["COSMIC"]
        for theme in self.lib.art:
            for group in self.lib.groups:
                roles = self.lib.roles(group, theme)
                self.assertTrue(set(roles) <= set(palettes.ROLES))
                self.assertEqual(
                    len(roles), len(self.lib.color_map(self.lib.default(theme), group, active))
                )
