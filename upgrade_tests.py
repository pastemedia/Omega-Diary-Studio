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

    def test_scripts(self):
        c = dict(
            defaults(),
            year=2028,
            kind="Daily",
            langs=list(LANG.values()),
            digits="Meitei Mayek",
            adjacent=True,
        )
        self.assertEqual(numerals("203", c), "꯲꯰꯳")
        d = generate(c)
        pg = d["pages"][4]
        self.assertEqual(
            [o["month"] for o in pg["items"] if o["kind"] == "Calendar"], [12, 2]
        )
        for key in LANG.values():
            self.assertTrue(short_day(dict(c, langs=[key]), 0))
        obj = text("Hello world", 5, 5, 70, 40)
        obj.update(liga=True, arc=70)
        pg["items"].append(obj)
        paint = Paint(d, {})
        self.assertFalse(paint.raster(pg, 5).isNull())
        obj["spans"] = [dict(start=0, length=3, font="Noto Sans", colour="#ffaabb")]
        self.assertFalse(paint.raster(pg, 5).isNull())

    def test_yearly(self):
        a = generate(dict(defaults(), year=2028, kind="Daily"))
        b = generate(dict(defaults(), year=2029, kind="Daily"))
        a["pages"][4]["items"][0]["x"] = 23
        a["pages"][4]["items"].append(text("Logo", 3, 4, 50, 10))
        publishing.carry_designs(a, b)
        self.assertEqual(b["pages"][4]["items"][0]["x"], 23)
        self.assertEqual(b["pages"][4]["items"][-1]["text"], "Logo")
        self.assertEqual(b["pages"][4]["dates"], ["2029-01-01"])

    def test_cover_ruling(self):
        d = generate(dict(defaults(), kind="Four-line", theme="Forest", count=160))
        spine_title(d, "My writing")
        d["pages"].insert(4, page("Extra"))
        rebind(d)
        cover = d["covers"][0]
        title = cover["items"][-1]
        self.assertAlmostEqual(title["x"] + title["w"] / 2, cover["w"] / 2)
        panel = RulePanel(ruling_defaults("Four-line"))
        panel.inputs["lineColours"].setText("#a00,#00b,#00b,#a00")
        self.assertTrue(panel.values()["lineColours"])
        panel.reset(ruling_defaults("Graph"))
        panel.presets.setCurrentIndex(1)
        panel.load_rule()
        self.assertEqual(panel.values()["spacing"] / panel.values()["divisions"], 2)

    def test_simulation(self):
        from studio_tools import Book
        from types import SimpleNamespace

        d = generate(dict(defaults(), kind="Grid", theme="Terraces", count=32))
        o = d["covers"][0]["items"][-1]
        o["plate"] = dict(name="Foil")
        s = SimpleNamespace(doc=d, paint=Paint(d, {}), mode=combo(["Interior"]), n=5)
        book = Book(s)
        self.assertNotEqual(book.front, book.raw_front)
        book.rounded = book.ribbon = book.elastic = True
        book.decorate()
        self.assertFalse(book.grab().isNull())
        book.opened = True
        self.assertFalse(book.grab().isNull())

    def test_full_proof(self):
        import tempfile

        d = generate(
            dict(
                defaults(),
                cover="Hardcover",
                kind="Four-line",
                theme="River silk",
                count=80,
            ),
            {"Preface": 8, "Back matter": 4},
            {"Preface": 8, "Back matter": 4},
        )
        self.assertEqual(len(d["pages"]), 100)
        spine_title(d, "Studio")
        with tempfile.TemporaryDirectory() as temp:
            for part in ["covers", "pages"]:
                path = Path(temp) / (part + ".pdf")
                Paint(d, {}, True).pdf(path, d[part])
                with pikepdf.open(path) as pdf:
                    self.assertFalse(pdf.check_pdf_syntax())
                    self.assertEqual(len(pdf.pages), len(d[part]))
                    for pg, source in zip(pdf.pages, d[part]):
                        for axis, value in enumerate(size(d["config"], source)):
                            self.assertAlmostEqual(
                                float(pg.TrimBox[axis + 2] - pg.TrimBox[axis]) / PT,
                                value,
                                places=2,
                            )
                            self.assertAlmostEqual(
                                float(pg.TrimBox[axis] - pg.BleedBox[axis]) / PT,
                                3,
                                places=2,
                            )

    def test_translated_holidays(self):
        self.assertEqual(
            holiday_labels(
                [["date", "hi", "en"], ["2028-01-01", "नव वर्ष", "New Year"]],
                ["en", "hi"],
            )["2028-01-01"],
            "New Year / नव वर्ष",
        )

    def test_verify(self):
        import tempfile

        d = generate(dict(defaults(), kind="Grid", count=16))
        with tempfile.TemporaryDirectory() as t:
            path = Path(t) / "test.pdf"
            Paint(d, {}, True).pdf(path, d["pages"])
            self.assertEqual(
                verify_export(path, d, "pages"),
                ["No output intent • check printer ICC"],
            )
            self.assertTrue(
                any("Expected" in note for note in verify_export(path, d, "covers"))
            )

    def test_closing_releases_library(self):
        import tempfile, sqlite3

        with tempfile.TemporaryDirectory() as temp:
            s = Studio(Path(temp))
            s.close()
            self.assertFalse(s.timer.isActive())
            with self.assertRaises(sqlite3.ProgrammingError):
                s.db.execute("SELECT * FROM library")

    def test_date_reference(self):
        import tempfile

        d = generate(
            dict(
                defaults(),
                kind="Daily",
                period="Custom",
                start="2028-01-01",
                end="2028-01-03",
                holidays={"2028-01-01": "New year", "2028-01-02": "Check"},
            )
        )
        with tempfile.TemporaryDirectory() as temp:
            f = Path(temp) / "dates.csv"
            f.write_text("date,en\n2028-01-01,New year\n2028-01-03,Event\n")
            data = proofing.read_reference(f, ["en"])
            self.assertEqual(
                [r[1] for r in proofing.compare_dates(d, data, False)],
                ["Match", "Missing reference", "Missing in project"],
            )
            with self.assertRaises(ValueError):
                proofing.compare_dates(d, {"2000-01-01": "X"}, False)
            f.write_text("date,label\n2028-01-01,A\n2028-01-01,B")
            with self.assertRaises(ValueError):
                proofing.read_reference(f, ["en"], True)

    def test_trial_pack(self):
        import tempfile

        d = generate(dict(defaults(), kind="Four-line", count=16, cover="Hardcover"))
        before = copy.deepcopy(d)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "test"
            proofing.proof_pack(d, {}, root)
            self.assertEqual(before, d)
            self.assertFalse(proofing.check_pack(root))
            with pikepdf.open(root / "fold-test.pdf") as pdf:
                self.assertEqual(len(pdf.pages), 6)
                self.assertFalse(pdf.check_pdf_syntax())
            with self.assertRaises(FileExistsError):
                proofing.proof_pack(d, {}, root)
            (root / "case-template.pdf").write_bytes(b"changed")
            self.assertIn("case-template.pdf", proofing.check_pack(root)[0])

    def test_press_pack(self):
        import tempfile

        fixture = Path(
            os.environ.get(
                "OMEGA_TEST_ICC", "/usr/share/color/icc/ghostscript/default_cmyk.icc"
            )
        )
        if not fixture.is_file():
            self.skipTest("Set OMEGA_TEST_ICC")
        d = generate(dict(defaults(), kind="Grid", count=16))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "candidate"
            proofing.proof_pack(d, {"press.icc": fixture.read_bytes()}, root, "PDF/X-4")
            self.assertFalse(proofing.check_pack(root))
            self.assertFalse(verify_export(root / "covers.pdf", d, "covers"))

    def test_materials(self):
        from studio_tools import Book
        from types import SimpleNamespace
        import tempfile

        d = generate(
            dict(defaults(), kind="Grid", theme="Terraces", count=32, cover="Hardcover")
        )
        s = SimpleNamespace(doc=d, paint=Paint(d, {}), mode=combo(["Interior"]), n=5)
        book = Book(s)
        old = copy.deepcopy(d)
        for material in ("Linen", "Leather", "Gloss"):
            book.material = material
            book.decorate()
            self.assertNotEqual(book.front, book.raw_front)
        with tempfile.TemporaryDirectory() as tmp:
            book.opened = True
            path = str(Path(tmp) / "view.png")
            self.assertTrue(book.save_image(path))
            self.assertGreater(QImage(path).width(), 1000)
        self.assertEqual(old, d)

    def test_external_evidence(self):
        import tempfile

        d = generate(dict(defaults(), kind="Grid", count=16))
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "pack"
            proofing.proof_pack(d, {}, root)
            f = Path(temp) / "check.txt"
            f.write_text("Test only")
            with self.assertRaises(ValueError):
                proofing.attach_evidence(root, "Cover PDF/X", f, "Example", "Accepted")
            record = proofing.attach_evidence(
                root, "Binding", f, "Example", "Changes required"
            )
            self.assertFalse(proofing.check_pack(root))
            (record / "report.txt").write_text("changed")
            self.assertTrue(proofing.check_pack(root))

    def test_physical_tolerance(self):
        rows = proofing.evaluate_measurements(
            {"width": 100, "offset": 0}, {"width": 99.6, "offset": 0.7}, 0.4
        )
        self.assertEqual([r["withinTolerance"] for r in rows], [True, False])
        with self.assertRaises(ValueError):
            proofing.evaluate_measurements({"width": 100}, {"width": -1}, 0.5)


from unittest.mock import patch
import tempfile
import os


class ProjectSafety(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "diary.omega"
        save(self.path, generate(dict(defaults(), kind="Grid", count=16)), {})
        self.s = Studio(self.root)
        self.addCleanup(self.cleanup_editor, self.s)
        self.s.read(str(self.path))
        self.s.doc["config"]["title"] = "local"
        self.s.dirty = True

    def cleanup_editor(self, s):
        s.dirty = False
        s.close()

    def test_alias(self):
        alias = self.root / "link.omega"
        os.link(self.path, alias)
        host = QTabWidget()
        host.addTab(self.s, "Diary")
        other = Studio(self.root)
        host.addTab(other, "Home")
        self.s.host = other.host = host
        try:
            host.setCurrentWidget(other)
            other.read(alias)
            self.assertIs(host.currentWidget(), self.s)
            self.assertTrue(self.s.dirty)
            self.assertEqual(self.s.doc["config"]["title"], "local")
            other.start(*load(self.path))
            with patch.object(
                QFileDialog, "getSaveFileName", return_value=(str(alias), "")
            ), patch.object(QMessageBox, "warning") as warning:
                self.assertFalse(other.write(True))
                self.assertEqual(warning.call_args.args[1], "Already open")
                self.assertTrue(other.dirty)
        finally:
            self.cleanup_editor(other)
            self.s.setParent(None)
            self.s.host = None

    def test_conflicting_save(self):
        s = self.s
        s.backup()
        original = self.path.read_bytes()
        self.path.write_bytes(b"external")
        with patch.object(s, "conflict", return_value="cancel"):
            self.assertFalse(s.write())
        self.assertTrue(s.dirty and s.recovery.exists())
        self.assertEqual(self.path.read_bytes(), b"external")
        dest = self.root / "copy.omega"
        with patch.object(s, "conflict", return_value="as"), patch.object(
            QFileDialog, "getSaveFileName", return_value=(str(dest.with_suffix("")), "")
        ):
            self.assertTrue(s.write())
        self.assertEqual(load(dest)[0]["config"]["title"], "local")
        self.assertEqual(self.path.read_bytes(), b"external")
        self.assertFalse(s.recovery.exists())
        dest.write_bytes(original)
        with patch.object(s, "conflict", return_value="replace") as prompt:
            self.assertTrue(s.write())
            self.assertTrue(s.write())
            prompt.assert_called_once()
        self.assertEqual(load(dest)[0]["config"]["title"], "local")

    def test_missing_and_changed_during_save(self):
        self.path.unlink()
        with patch.object(self.s, "conflict", return_value="cancel") as prompt:
            self.assertFalse(self.s.write())
            self.assertEqual(prompt.call_args.args[1:], (False, True))
        self.assertFalse(self.path.exists())
        self.path.write_bytes(b"new")
        with self.assertRaises(RuntimeError):
            save(self.path, self.s.doc, {}, expected=None)
        self.assertEqual(self.path.read_bytes(), b"new")

    def test_recovery_copy(self):
        crashed = self.root / "recovery-old.omega"
        save(crashed, self.s.doc, {})
        fresh = Studio(self.root)
        self.addCleanup(self.cleanup_editor, fresh)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            fresh.recover()
        self.assertIsNone(fresh.path)
        self.assertTrue(fresh.dirty and fresh.recovery.exists())
        self.assertFalse(crashed.exists())
        self.assertEqual(fresh.doc["config"]["title"], "local")

    def test_conflict_buttons(self):
        for label, choice in [
            ("Overwrite", "replace"),
            ("Recreate", "replace"),
            ("Save As…", "as"),
        ]:

            def press():
                box = app.activeModalWidget()
                for btn in box.buttons():
                    if btn.text() == label:
                        btn.click()
                        return
                box.reject()

            QTimer.singleShot(0, press)
            self.assertEqual(
                self.s.conflict(self.path, label != "Recreate", True), choice
            )

    def test_cancel_default(self):
        self.path.unlink()

        def cancel():
            box = app.activeModalWidget()
            self.default = box.standardButton(box.defaultButton())
            box.reject()

        QTimer.singleShot(0, cancel)
        self.assertFalse(self.s.write())
        self.assertEqual(self.default, QMessageBox.Cancel)

    def test_dates(self):
        dlg = Setup(None, dict(defaults(), kind="Daily", year=2028))
        dlg.period.setCurrentText("Custom")
        first = QDate(2028, 5, 2)
        dlg.startDate.setDate(first)
        dlg.endDate.setDate(first.addDays(-1))
        self.assertIn("End date", dlg.total.text())
        self.assertNotIn("8 interior", dlg.sections.summary.text())
        self.assertFalse(dlg.submit.isEnabled())
        for days in [0, 731, 732]:
            dlg.endDate.setDate(first.addDays(days))
            self.assertEqual(dlg.submit.isEnabled(), days < 732)
        self.assertIn("732", dlg.total.text())
        dlg.period.setCurrentText("Academic")
        dlg.fields["year"].setValue(9999)
        self.assertFalse(dlg.submit.isEnabled())
        dlg.fields["kind"].setCurrentIndex(KINDS.index("Grid"))
        self.assertTrue(dlg.submit.isEnabled())

    def test_navigation_history(self):
        s = self.s
        s.commit()
        with patch(
            "main.json.dumps",
            side_effect=AssertionError("navigation serialized the document"),
        ):
            s.list.setCurrentRow(9)
            s.mode.setCurrentIndex(1)
            self.assertEqual(s.list.currentRow(), 0)
            s.mode.setCurrentIndex(0)
            s.list.setCurrentRow(10)
        s.doc["config"]["title"] = "next"
        s.commit()
        s.undo(-1)
        self.assertEqual(s.list.currentRow(), 10)
        self.assertEqual(s.doc["config"]["title"], "local")
        s.undo(1)
        self.assertEqual(s.doc["config"]["title"], "next")

    def test_idle_autosave_and_undo(self):
        s = self.s
        s.commit()
        with patch("main.save", wraps=save) as write:
            s.autosave()
            s.autosave()
            write.assert_called_once()
            s.recovery.unlink()
            s.autosave()
            self.assertEqual(write.call_count, 2)
        s.undo(-1)
        self.assertFalse(s.dirty)
        self.assertFalse(s.recovery.exists())
        s.undo(1)
        self.assertTrue(s.dirty)
        s.autosave()
        self.assertEqual(load(s.recovery)[0], s.doc)
        s.dirty = False
        s.dashboard()
        self.assertFalse(s.history)
        self.assertFalse(s.assets)
        s.read(self.path)
        self.assertTrue(s.doc)

    def test_staged_pdf_failure(self):
        out = self.root / "existing.pdf"
        out.write_bytes(b"earlier version")
        with self.assertRaises(OSError):
            with staged_output(out) as tmp:
                tmp.write_bytes(b"incomplete")
                raise OSError("export failed")
        self.assertEqual(out.read_bytes(), b"earlier version")
        self.assertFalse(tmp.exists())

    def test_merge_scope_and_records(self):
        from production import merge_rows

        d = self.s.doc
        for pg in [d["master"], d["covers"][0], d["pages"][4]]:
            pg["items"].append(text("{{Name}}", 10, 12, 64, 10))
        original = copy.deepcopy(d)
        rows = list(merge_rows(d, "Name\nA\nB", "Both"))
        for i, doc in rows:
            for pg in [doc["master"], doc["covers"][0], doc["pages"][4]]:
                self.assertEqual(pg["items"][-1]["text"], "AB"[i - 1])
        self.assertEqual(d, original)
        _, cover = next(merge_rows(d, "Name\nC", "covers"))
        self.assertIs(cover["pages"], d["pages"])
        self.assertEqual(cover["covers"][0]["items"][-1]["text"], "C")

    def test_art_cache_and_preflight(self):
        import render

        im = QImage(20, 20, QImage.Format_RGB32)
        im.fill(Qt.red)
        buf = QBuffer()
        buf.open(QIODevice.WriteOnly)
        self.assertTrue(im.save(buf, "PNG"))
        data = bytes(buf.data())
        render._images.clear()
        with patch.object(render, "_IMAGE_LIMIT", 100):
            self.assertFalse(picture(data).isNull())
            self.assertFalse(render._images)
        d = self.s.doc
        d["covers"][0]["items"].append(
            box("Image", 10, 10, 0, 12, key="photo", crop=[0, 0, 100, 100])
        )
        self.assertTrue(
            any("Invalid dimensions" in x for x in preflight(d, {"photo": data}))
        )
        save(self.path, d, {"photo": data})
        self.assertEqual(load(self.path), (d, {"photo": data}))

    def test_pdf_import_cancel_and_place(self):
        s = self.s
        out = self.root / "place.pdf"
        Paint(s.doc, {}).pdf(out, s.doc["covers"])
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(out), "")):
            with patch.object(QInputDialog, "getInt", return_value=(1, False)):
                publishing.import_art(s)
                self.assertFalse(s.assets)
            with patch.object(QInputDialog, "getInt", return_value=(1, True)):
                publishing.import_art(s)
        out.unlink()
        self.assertEqual(len(s.assets), 1)
        self.assertEqual(s.page["items"][-1]["kind"], "Image")

    def test_profiled_image_export(self):
        fixture = Path(
            os.environ.get(
                "OMEGA_TEST_ICC", "/usr/share/color/icc/ghostscript/default_cmyk.icc"
            )
        )
        if not fixture.is_file():
            self.skipTest("Set OMEGA_TEST_ICC")
        d = self.s.doc
        assets = {"press.icc": fixture.read_bytes()}
        for i, colour in enumerate([Qt.red, Qt.green]):
            image = QImage(20, 20, QImage.Format_RGB32)
            image.fill(colour)
            buf = QBuffer()
            buf.open(QIODevice.WriteOnly)
            self.assertTrue(image.save(buf, "PNG"))
            assets[str(i)] = bytes(buf.data())
            d["covers"][0]["items"].append(
                box("Image", 10 + 15 * i, 10, 10, 10, key=str(i), crop=[0, 0, 100, 100])
            )
        path = self.root / "photos.pdf"
        Paint(d, assets, True).pdf(path, d["covers"])
        with pikepdf.open(path) as pdf:
            self.assertFalse(pdf.check_pdf_syntax())
            images = pdf.pages[0].get_images()
            self.assertEqual(len(images), 2)
            for image in images.values():
                self.assertEqual(image.ColorSpace, pikepdf.Name.DeviceCMYK)
