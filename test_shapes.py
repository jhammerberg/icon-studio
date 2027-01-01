"""The picker groups shapes, but keeps every existing selection installable."""

import unittest
from xml.etree import ElementTree

from themes import HEX_COLOR, Library


class ShapeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = Library()

    def test_picker_covers_all_sources_once(self):
        for group in self.lib.groups:
            cards = self.lib.shapes(group)
            sources = [design for card in cards for design in card]
            self.assertCountEqual(sources, [*self.lib.art, *self.lib.extras.get(group, {})])
            geometries = [HEX_COLOR.sub(b"#", self.lib.artwork(group, c[0])) for c in cards]
            self.assertEqual(len(geometries), len(set(geometries)))
        self.assertEqual(11, len(self.lib.shapes("text-plain")))

    def test_new_designs_render_all_aliases(self):
        for group, designs in self.lib.extras.items():
            for name, svg in designs.items():
                with self.subTest(group=group, design=name):
                    draft = self.lib.default()
                    draft["picks"][group] = name
                    draft["colors"] = {group: {"slots": {"0": "#ab34cd"}}}
                    files = self.lib.files(draft)[1]
                    for key in self.lib.groups[group]:
                        installed = files[self.lib.paths[key]]
                        ElementTree.fromstring(installed)
                        self.assertIn(b"#ab34cd", installed)
                    self.assertEqual(
                        len(self.lib.roles(group, name)), len(set(HEX_COLOR.findall(svg)))
                    )

    def test_invalid_design_for_icon(self):
        draft = self.lib.default()
        draft["picks"]["folder"] = "Spiral"
        with self.assertRaises(ValueError):
            self.lib.validate(draft)

    def test_matching_groups_share_designs_and_preserve_states(self):
        lib = self.lib
        draft = lib.default()
        for key, peers in lib.matches.items():
            for other in peers:
                self.assertEqual(lib.matches[other], peers)
                self.assertEqual(
                    lib.extras.get(key, {}).keys(), lib.extras.get(other, {}).keys()
                )
                for theme in lib.art:
                    self.assertEqual(lib.art[theme][key], lib.art[theme][other])
        windows = lib.matches["com.system76.CosmicAppList"]
        self.assertIn("com.system76.CosmicAppletTiling-symbolic", windows)
        self.assertIn("com.system76.CosmicWorkspaces", windows)
        self.assertIn("preferences-desktop", lib.matches["preferences-displays"])
        self.assertNotIn("folder-download", lib.matches)
        for key in windows:
            draft["picks"][key] = "Columns"
        files = lib.files(draft)[1]
        self.assertEqual(len({files[lib.paths[k]] for k in windows}), 1)
        battery = lib.groups["cosmic-applet-battery-level-80-symbolic"]
        self.assertGreater(len({files[lib.paths[k]] for k in battery}), 1)
        draft["separate"] = [windows[0]]
        draft["picks"][windows[0]] = "Carousel"
        files = lib.files(draft)[1]
        self.assertEqual(len({files[lib.paths[k]] for k in windows}), 2)
        draft["separate"] = ["unknown"]
        with self.assertRaises(ValueError):
            lib.validate(draft)
