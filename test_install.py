"""End-to-end theme checks using temporary XDG directories."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree

import themes


class ThemeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.library = themes.Library()

    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.multiple(themes, ICONS=root / "icons", STATE=root / "state"))
        self.draft = self.library.default()
        self.files_key = "com.system76.CosmicFiles"

    def test_bundled_catalog(self):
        self.assertEqual(len(self.library.art), 30)
        self.assertEqual(len(self.library.paths), 179)
        for name, art in self.library.art.items():
            with self.subTest(theme=name):
                self.assertEqual(art.keys(), self.library.paths.keys())
                for svg in set(art.values()):
                    ElementTree.fromstring(svg)
                    self.assertNotIn(b'="-"', svg)
                    self.assertNotIn(b"{", svg)

    def test_mixed_install_and_draft_round_trip(self):
        self.draft["globalPalette"] = {"mode": "Original"}
        names = list(self.library.art)
        for i, group in enumerate(self.library.groups):
            self.draft["picks"][group] = names[i % len(names)]
        themes.save(themes.STATE / "draft.json", self.draft)
        self.assertEqual(self.library.draft(), self.draft)
        path = self.library.install(self.draft)
        self.assertEqual(len(list(path.rglob("*.svg"))), 179)
        for group, keys in self.library.groups.items():
            artwork = self.library.art[self.draft["picks"][group]]
            for key in keys:
                self.assertEqual((path / self.library.paths[key]).read_bytes(), artwork[key])

    def test_palette_and_manual_override_survive_update(self):
        path = self.library.install(self.draft)
        self.draft["colors"] = {
            self.files_key: {"theme": "Graphite", "slots": {"0": "#ffaa00"}}
        }
        self.assertEqual(self.library.install(self.draft), path)
        svg = (path / self.library.paths[self.files_key]).read_bytes()
        self.assertIn(b"#ffaa00", svg)
        self.assertIn(b"#454951", svg)

    def test_foreign_theme_or_external_edit_is_preserved(self):
        path = self.library.install(self.draft)
        meta = path / "index.theme"
        meta.write_text("external edit")
        with self.assertRaises(ValueError):
            self.library.install(self.draft)
        self.assertEqual(meta.read_text(), "external edit")
        (themes.ICONS / "IconStudio-Existing").mkdir()
        with self.assertRaises(ValueError):
            self.library.install(self.library.default(name="Existing"))

    def test_invalid_input(self):
        for name in ("../invalid", "", "x" * 41):
            with self.assertRaises(ValueError):
                self.library.install(self.library.default(name=name))
        self.draft["colors"] = {self.files_key: {"slots": {"1": "not a color"}}}
        with self.assertRaises(ValueError):
            self.library.install(self.draft)

    def test_restore_previous_version_if_receipt_fails(self):
        path = self.library.install(self.draft)
        before = themes.hashes(path)
        with (
            patch.object(themes, "save", side_effect=OSError("write failed")),
            self.assertRaises(OSError),
        ):
            self.library.install(self.library.default("Pine"))
        self.assertEqual(before, themes.hashes(path))


if __name__ == "__main__":
    unittest.main()
