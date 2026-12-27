from tests import app
from main import Studio
from design_tools import Colours, CropView, recolour
from types import SimpleNamespace
from production import *
import publishing, inks, pressroom
import unittest
from unittest.mock import patch


def settings():
    return dict(
        maximum=8,
        sw=720,
        sh=1020,
        gap=4,
        edge=12,
        side=10,
        grip=12,
        creep=0.08,
        method="Sheetwise",
        bindingMethod="Thread sewn",
    )


class StudioTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.d = generate(dict(defaults(), kind="Grid", count=16))
        self.s = Studio(self.root)
        self.s.start(self.d, {})

    def tearDown(self):
        self.s.dirty = False
        self.s.close()
        self.tmp.cleanup()

    def test_merge(self):
        self.d["covers"][0]["items"].append(text("{{Name}}", 12, 12, 70, 10))
        self.d["master"]["items"].append(text("{{Class}}", 12, 12, 70, 10))
        result = export_merge(
            self.d, {}, "Name\nAnita", self.root, "covers", lambda _: True
        )
        self.assertTrue((result / "00001-covers.pdf").exists())

    def test_trim(self):
        self.s.page["items"].append(text("Beyond", -25, 40, 30, 10))
        self.assertTrue(any("Text clipped" in x for x in preflight(self.d, {})))

    def test_recovery(self):
        b = Studio(self.root)
        b.start(generate(defaults()), {})
        for s in [self.s, b]:
            s.backup()
        self.assertNotEqual(self.s.recovery, b.recovery)
        self.assertEqual(load(b.recovery)[0], b.doc)
        b.dirty = False
        b.close()
        self.assertTrue(self.s.recovery.exists())
        self.s.assets["press.icc"] = b"profile"
        self.s.commit()
        self.s.icc(True)
        self.s.undo(-1)
        self.assertEqual(self.s.assets["press.icc"], b"profile")
        self.s.undo(1)
        self.assertNotIn("press.icc", self.s.assets)

    def test_mixed(self):
        self.d["config"]["calipers"] = {s: 0.2 for s in FLIES}
        rebind(self.d)
        self.assertAlmostEqual(self.d["covers"][0]["w"], 297.6)

    def test_methods(self):
        for method in ("Sheetwise", "Work and turn", "Work and tumble"):
            v = dict(settings(), method=method)
            path = self.root / (method + ".pdf")
            pressroom.output(self.d, {}, path, v)
            with pikepdf.open(path) as pdf:
                self.assertEqual(len(pdf.pages), 8 if method == "Sheetwise" else 4)
                self.assertFalse(pdf.check_pdf_syntax())
        v = dict(settings(), bindingMethod="Saddle stitch")
        j = list(pressroom.plan(self.d, v))
        self.assertEqual(j[1]["ids"], [4, 5, 18, 19])
        self.assertEqual(j[4]["depth"], 3)

    def test_grid_defaults(self):
        for k in ("Geometry", "Engineering", "Log", "SemiLog"):
            r = ruling_defaults(k)
            self.assertEqual(r["spacing"], r["xPitch"])

    def test_period(self):
        for period in ["Calendar", "Academic", "Financial", "Custom"]:
            for k in KINDS[:6]:
                c = dict(
                    defaults(),
                    period=period,
                    year=2027,
                    kind=k,
                    weekends=True,
                    dividers=True,
                    moon=True,
                    start="2027-12-25",
                    end="2028-03-02",
                )
                generated = generate_content(c)
                self.assertEqual(len(generated["pages"]), planned(c))
                if k == "Daily" and period == "Financial":
                    self.assertIn("2028-02-29", [p["name"] for p in generated["pages"]])

    def test_art(self):
        with patch.object(QInputDialog, "getText", return_value=("OMEGA123", True)):
            for qr in [False, True]:
                publishing.code(self.s, qr)
        self.s.paint.pdf(self.root / "art.pdf", [self.s.page])
        with patch.object(
            QFileDialog,
            "getOpenFileName",
            return_value=(str(self.root / "art.pdf"), ""),
        ), patch.object(QInputDialog, "getInt", return_value=(1, True)):
            publishing.import_art(self.s)
        self.assertEqual(self.s.page["items"][-1]["kind"], "Image")
        path = self.root / "example.svg"
        path.write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" width="40" height="40"><circle cx="20" cy="20" r="18"/></svg>'
        )
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(path), "")):
            publishing.import_art(self.s)
        self.assertFalse(self.s.paint.raster(self.s.page, 1).isNull())

    def test_legacy_design_copy(self):
        self.d["job"] = dict(settings(), copies=123, markup=10)
        self.d["commercial"] = dict(client="Private")
        self.d["config"]["stocks"] = {
            "Main": dict(caliper=0.15, rate=70, available=800)
        }
        old = self.root / "original.omega"
        save(old, self.d, {})
        original = old.read_bytes()
        self.s.start(*load(old), path=old)
        self.assertIsNone(self.s.path)
        self.assertTrue(self.s.dirty)
        copy = self.root / "design.omega"
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(copy), "")):
            self.assertTrue(self.s.write())
        d, _ = load(copy)
        self.assertEqual(d["layout"], settings())
        self.assertEqual(d["config"]["calipers"], {"Main": 0.15})
        self.assertNotIn("stocks", d["config"])
        self.assertNotIn("commercial", d)
        self.assertNotIn("job", d)
        self.assertEqual(old.read_bytes(), original)

    def test_design_menu(self):
        labels = [a.text() for m in self.s.menus for a in m.actions()]
        self.assertIn("Sheet imposition…", labels)
        self.assertFalse(
            any(
                word in t.lower()
                for word in ["register", "quotation", "cost", "inventory"]
                for t in labels
            )
        )
        dialog = PressDialog(self.s)
        dialog.fields["sw"].setValue(20)
        self.assertFalse(dialog.pdf_button.isEnabled())
        dialog.fields["sw"].setValue(720)
        self.assertTrue(dialog.pdf_button.isEnabled())
        dialog.persist()
        self.assertEqual(self.d["layout"], dialog.v)

    def test_spine_control(self):
        def apply_values(dlg):
            dlg.layout().itemAt(1, QFormLayout.FieldRole).widget().setValue(0.2)
            dlg.layout().itemAt(5, QFormLayout.FieldRole).widget().setValue(0.2)
            dlg.layout().itemAt(8, QFormLayout.SpanningRole).widget().click()

        with patch.object(QDialog, "exec", apply_values):
            pressroom.caliper_dialog(self.s)
        self.assertAlmostEqual(self.d["covers"][0]["w"], 297.6)
        self.assertNotIn("stocks", self.d["config"])

    def test_colour_scope(self):
        s = self.s
        s.mode.setCurrentIndex(1)
        dlg = Colours(s)
        original = s.page["items"][0]["colour"]
        dlg.locked.setChecked(True)
        dlg.replace("#514792")
        self.assertEqual(s.page["items"][0]["colour"], original)
        dlg.apply()
        self.assertEqual(s.page["items"][0]["colour"], "#514792")
        s.undo(-1)
        self.assertEqual(s.page["items"][0]["colour"], original)

    def test_colour_exclusions(self):
        objects = [
            dict(colour="red", locked=True),
            dict(colour="red", plate={"name": "foil"}),
            dict(colour="red", gradient="blue"),
        ]
        recolour([dict(items=objects)], {"red": "blue", "blue": "green"})
        self.assertEqual([o["colour"] for o in objects], ["red", "red", "blue"])
        self.assertEqual(objects[-1]["gradient"], "green")

    def test_crop_view(self):
        view = CropView(
            QImage(400, 200, QImage.Format_RGB32),
            dict(w=100, h=100, crop=[0, 0, 100, 100]),
        )
        view.fit_frame()
        self.assertEqual(view.crop, [25, 0, 50, 100])
        view.mousePressEvent(
            SimpleNamespace(
                position=lambda: view.region().center(),
                button=lambda: Qt.LeftButton,
                modifiers=lambda: Qt.NoModifier,
            )
        )
        view.mouseMoveEvent(SimpleNamespace(position=lambda: QPointF(2000, 2000)))
        self.assertEqual(view.crop, [50, 0, 50, 100])

    def test_duplicate_nudge(self):
        s = self.s
        s.add("Rectangle")
        x = s.page["items"][-1]["x"]
        s.clip = ["cached"]
        s.duplicate()
        self.assertEqual(s.clip, ["cached"])
        s.nudge(0.1, 0)
        self.assertAlmostEqual(s.page["items"][-1]["x"], x + 3.1)
        s.lock()
        s.nudge(1, 0)
        self.assertAlmostEqual(s.page["items"][-1]["x"], x + 3.1)

    def test_gallery_action(self):
        with patch("main.gallery") as gallery:
            next(
                b
                for b in self.s.findChildren(QPushButton)
                if b.text() == "Browse all designs…"
            ).click()
            gallery.assert_called_once_with(self.s)

    def test_plates(self):
        self.d["covers"][0]["items"][1]["plate"] = dict(
            name="Foil", overprint=True, spread=0
        )
        inks.named_plates(self.d, {}, self.d["covers"], self.root / "foil.pdf")
        with pikepdf.open(self.root / "foil.pdf") as pdf:
            self.assertFalse(pdf.check_pdf_syntax())
            self.assertEqual(
                str(
                    pdf.pages[0]
                    .Resources.XObject["/Plate0"]
                    .Resources.ColorSpace.Ink[1]
                ),
                "/Foil",
            )

    def test_sides(self):
        self.d["masters"] = {"Even": page("Even", [text("LEFT", 20, 10, 40, 10)])}
        self.d["sides"] = {"left": "Even"}
        self.assertEqual(objects(self.d, self.d["pages"][5])[0]["text"], "LEFT")
        self.assertEqual(objects(self.d, self.d["pages"][4])[0]["text"], "{page}")
