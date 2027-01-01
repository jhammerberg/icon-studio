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
        self.assertEqual(10, len(self.lib.shapes("text-plain")))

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
