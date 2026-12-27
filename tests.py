import unittest, tempfile
from main import *

app = QApplication([])
fonts()


class Tests(unittest.TestCase):
    def setUp(self):
        self.files = tempfile.TemporaryDirectory()
        self.root = Path(self.files.name)

    def tearDown(self):
        self.files.cleanup()

    def test_ruling_setup(self):
        dlg = Setup(None)
        dlg.fields["count"].setValue(2)
        for k in RULE_NAMES:
            dlg.fields["kind"].setCurrentIndex(KINDS.index(k))
            style = dlg.rules.values()
            self.assertEqual(style["kind"], k)
            dlg.create()
            o = dlg.doc["pages"][main_start(dlg.doc)]["items"][0]
            self.assertEqual(o["kind"], k)
            self.assertEqual(o["spacing"], style["spacing"])
        panel = RulePanel(ruling_defaults("Four-line"))
        panel.inputs["gap"].setValue(6)
        with self.assertRaises(ValueError):
            panel.values()
        panel.reset(ruling_defaults("Graph"))
        self.assertEqual(panel.values()["divisions"], 10)

    def test_ruling_batch(self):
        w = Studio(self.root)
        d = generate(dict(defaults(), kind="Ruled", count=3))
        d["pages"][6]["items"][0]["locked"] = True
        w.start(d, {})
        w.apply_ruling(w.arts[0].o, ruling_defaults("Graph"), True)
        self.assertEqual(
            [p["items"][0]["kind"] for p in d["pages"][4:7]],
            ["Graph", "Graph", "Ruled"],
        )
        save(self.root / "book.omega", d, {})
        self.assertEqual(load(self.root / "book.omega")[0], d)
        w.undo(-1)
        self.assertEqual(w.arts[0].o["kind"], "Ruled")
        w.dirty = False
        w.close()

    def test_templates(self):
        for kind in KINDS:
            d = generate_content(dict(defaults(), kind=kind, count=2))
            for page in (d["pages"][0], d["pages"][-1]):
                self.assertFalse(Paint(d, {}).raster(page, 1).isNull())

    def test_dates(self):
        for y, n in [(2027, 365), (2028, 366), (2100, 365), (2000, 366)]:
            for kind in KINDS[:4]:
                d = generate_content(dict(defaults(), kind=kind, year=y))
                if kind == "Daily":
                    self.assertEqual(len(d["pages"]), n)
                    self.assertEqual(d["pages"][-1]["name"], f"{y}-12-31")
                if kind == "Two days":
                    self.assertEqual(len(d["pages"]), (n + 1) // 2)
                if kind == "Week spread":
                    self.assertEqual(len(d["pages"]) % 2, 0)
                self.assertEqual(
                    sum(
                        1
                        for p in d["pages"]
                        if p["name"] != "Title"
                        for o in p["items"]
                        if o["kind"] == "Text" and o["text"][:2].isdigit()
                    ),
                    n,
                )

    def test_binding(self):
        for cover in COVERS:
            d = generate(dict(defaults(), cover=cover, kind="Ruled", count=81))
            w, h, g = cover_geometry(d["config"], 104)
            self.assertAlmostEqual(
                w, {"Separate": 148, "Wraparound": 301.2, "Hardcover": 353.2}[cover]
            )
            path = self.root / "file.pdf"
            Paint(d, {}, True).pdf(path, d["covers"])
            with pikepdf.open(path) as pdf:
                self.assertEqual(len(pdf.pages), 2 if cover == "Separate" else 1)
                for page in pdf.pages:
                    self.assertAlmostEqual(
                        float(page.TrimBox[2] - page.TrimBox[0]) / PT, w, 3
                    )
                    self.assertAlmostEqual(
                        float(page.TrimBox[3] - page.TrimBox[1]) / PT, h, 3
                    )
                    self.assertAlmostEqual(
                        float(page.TrimBox[0] - page.BleedBox[0]) / PT, 3, 3
                    )

    def test_multilingual(self):
        d = generate(defaults())
        p = page(
            "Languages",
            [
                text(LABELS[l][0], 10, 10 + i * 15, 100, 12)
                for i, l in enumerate(LANG.values())
            ],
        )
        path = self.root / "lang.pdf"
        Paint(d, {}, True).pdf(path, [p])
        with pikepdf.open(path) as pdf:
            fonts = pdf.pages[0].Resources.Font
            names = str([str(f.BaseFont) for f in fonts.values()])
            for script in ["MeeteiMayek", "Bengali", "Devanagari"]:
                self.assertIn(script, names)
            for face in fonts.values():
                self.assertIn("/FontFile2", face.DescendantFonts[0].FontDescriptor)

    def test_artwork(self):
        d = generate(defaults())
        a = QImage(25, 25, QImage.Format_ARGB32)
        a.fill(QColor(255, 0, 0, 128))
        path = self.root / "a.png"
        a.save(str(path))
        assets = {"logo": path.read_bytes()}
        d["master"]["items"].append(
            box("Image", 10, 30, 30, 30, key="logo", crop=[0, 0, 100, 100])
        )
        self.assertTrue(any("300 dpi" in w for w in preflight(d, assets)))
        save(self.root / "a.omega", d, assets)
        self.assertEqual(load(self.root / "a.omega"), (d, assets))
        path = self.root / "file.pdf"
        Paint(d, assets, True).pdf(path, d["pages"][4:6])
        with pikepdf.open(path) as pdf:
            for p in pdf.pages:
                images = p.get_images()
                self.assertTrue(images)
                for im in images.values():
                    self.assertEqual(im.ColorSpace, pikepdf.Name.DeviceCMYK)
                    self.assertIn("/SMask", im)

    def test_sections(self):
        for year in (2027, 2028):
            d = generate(
                dict(defaults(), year=year),
                {"Preface": 5, "Back matter": 9},
                {"Preface": 4, "Back matter": 8},
            )
            self.assertEqual(list(section_counts(d).values()), [4, 8, 368, 16, 4])
            body = d["pages"][12:380]
            self.assertEqual(body[364 + calendar.isleap(year)]["name"], f"{year}-12-31")
            self.assertEqual(
                sum(p.get("padding", False) for p in body), 3 - calendar.isleap(year)
            )
            self.assertFalse(objects(d, d["pages"][0]))
            self.assertFalse(objects(d, body[-1]))
            self.assertEqual(body[0]["folio"], 1)
            validate_sections(d)
        for kind in KINDS:
            c = dict(defaults(), kind=kind, count=17)
            self.assertEqual(
                len(generate_content(c)["pages"]), content_count(kind, c["year"], 17)
            )
            self.assertEqual(section_counts(generate(c))["Main"] % 16, 0)

    def test_reflow(self):
        w = Studio(self.root)
        d = generate(dict(defaults(), kind="Grid", count=16))
        w.start(d, {})
        w.page_op("copy")
        self.assertEqual(len(d["pages"]), 40)
        self.assertEqual(d["covers"][0]["w"], 298)
        w.page_op("delete")
        self.assertEqual(len(d["pages"]), 24)
        w.list.setCurrentRow(0)
        w.page_op("delete")
        self.assertEqual(len(d["pages"]), 24)
        w.undo(-1)
        self.assertEqual(len(w.doc["pages"]), 40)
        w.dirty = False
        w.close()

    def test_section_pdf(self):
        d = generate(
            dict(defaults(), kind="Ruled", count=15),
            {"Preface": 1, "Back matter": 1},
            {"Preface": 4, "Back matter": 8},
        )
        self.assertEqual(list(section_counts(d).values()), [4, 4, 16, 8, 4])
        path = self.root / "sections.pdf"
        Paint(d, {}, True).pdf(path, d["pages"])
        with pikepdf.open(path) as pdf:
            self.assertEqual(len(pdf.pages), 36)
            self.assertFalse(pdf.check_pdf_syntax())
        d["pages"][4]["items"].append(text("Introduction", 10, 10, 100, 10))
        with self.assertRaises(ValueError):
            rebind(d, {"Preface": 0, "Back matter": 0})

    def test_ui(self):
        w = Studio(self.root)
        w.show()
        dialog = Setup(w)
        dialog.create()
        w.start(dialog.doc, {})
        app.processEvents()
        w.select(0)
        w.copy()
        before = len(w.arts)
        w.paste()
        self.assertEqual(len(w.arts), before + 1)
        w.undo(-1)
        self.assertEqual(len(w.arts), before)
        w.undo(1)
        w.page_op("copy")
        w.add("Grid")
        w.backup()
        self.assertEqual(load(w.recovery)[0], w.doc)
        w.mode.setCurrentIndex(2)
        w.add("Line")
        w.mode.setCurrentIndex(1)
        w.select(0)
        w.lock()
        w.dirty = False
        w.close()


if __name__ == "__main__":
    unittest.main()
