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
            for name, values in result["choices"].items():
                self.assertEqual(len(values), {"Arc": 16, "GitHub Dark": 11}.get(name, 8))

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

    def test_arc_fine_lines(self):
        draft = self.lib.default()
        for key, designs in self.lib.extras.items():
            if "Fine line" in designs:
                draft["picks"][key] = "Fine line"
        for mode in palettes.MODES:
            draft["globalPalette"] = {"mode": mode}
            files = self.lib.files(draft)[1]
            if mode == "Arc":
                folder = files[self.lib.paths["folder-download"]]
                for color in (b"#6ba4e7", b"#5b8cc5", b"#4b73a2"):
                    self.assertIn(color, folder)
                self.assertIn(b"#ff991c", files[self.lib.paths["folder-search"]])
        draft["globalPalette"] = {"mode": "Arc", "overrides": {"Badge": "#2468ab"}}
        self.assertIn(b"#2468ab", self.lib.files(draft)[1][self.lib.paths["folder-download"]])

    def test_github_dark(self):
        draft = self.lib.default()
        spec = draft["globalPalette"] = {"mode": "GitHub Dark"}
        draft["picks"]["folder-download"] = "Fine line"
        files = self.lib.files(draft)[1]
        expected = {
            "010409",
            "0d1117",
            "151b23",
            "212830",
            "3d444d",
            "656c76",
            "9198a1",
            "f0f6fc",
            "ffffff",
            "4493f8",
            "1f6feb",
        }
        self.assertEqual({f"#{c}" for c in expected}, set(palettes.resolve(spec).values()))
        self.assertIn(b"#010409", files[self.lib.paths["com.system76.CosmicTerm"]])
        self.assertIn(b"#4493f8", files[self.lib.paths["folder-download"]])
        self.assertIn(b"#1f6feb", files[self.lib.paths["folder-search"]])
        spec["overrides"] = {"Slate": "#123456"}
        self.assertIn(b"#123456", self.lib.files(draft)[1][self.lib.paths["folder-download"]])
