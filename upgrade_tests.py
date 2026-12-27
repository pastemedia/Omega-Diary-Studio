import unittest
from tests import app
from main import *


class Upgrade(unittest.TestCase):
    def test_diary(self):
        d = generate(
            dict(defaults(), kind="Daily", year=2028, weekends=True, dividers=True)
        )
        self.assertFalse(list(calendar_checks(d)))
        p = d["pages"]
        idx = next(i for i, x in enumerate(p) if x.get("dividerKey") == "2028-10")
        self.assertEqual(p[idx + 1]["dates"], ["2028-10-01"])
        p.insert(10, copy.deepcopy(p[9]))
        rebind(d)
        self.assertTrue(any("Duplicate" in w for w in calendar_checks(d)))
        self.assertTrue(p[4]["items"][10]["text"].endswith(str(p[idx + 1]["folio"])))

    def test_safety(self):
        dlg = Setup(None, dict(defaults(), kind="Grid", count=16))
        dlg.dimensions(210, 297)
        dlg.fields["cover"].setCurrentText("Hardcover")
        dlg.create()
        d = dlg.doc
        self.assertEqual((d["config"]["boardW"], d["config"]["boardH"]), (213, 303))
        d["pages"][4]["items"].append(text("Near edge", 1, 1, 70, 10))
        self.assertTrue(any("safe margin" in w for w in preflight(d, {})))

    def test_spread(self):
        import tempfile

        with tempfile.TemporaryDirectory() as t:
            s = Studio(Path(t))
            s.start(generate(dict(defaults(), kind="Grid", count=16)), {})
            s.facing.trigger()
            self.assertEqual(s.neighbour[1], 3)
            s.layers.setCurrentRow(0)
            s.layer_edit(True)
            self.assertTrue(s.page["items"][-1]["hidden"])
            self.assertNotIn(s.page["items"][-1], objects(s.doc, s.page))
            s.undo(-1)
            self.assertFalse(s.page["items"][-1].get("hidden"))
            s.dirty = False
            s.close()
