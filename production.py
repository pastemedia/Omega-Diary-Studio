"""Sheet layout, data merge and press exchange."""

from setup_dialog import *
import pressroom
import math, re, io, tempfile, json
from PIL import ImageCms


def fold_map(count):
    """Return front and reverse (turn about vertical axis) in reading coordinates.
    Reverse a sequence of folds to recover each panel's orientation."""
    if count not in (4, 8, 16, 32):
        raise ValueError("Unsupported signature")
    stack = [[(i, i + 1, False) for i in range(1, count + 1, 2)]]
    grid = [stack]
    for step in range(int(math.log2(count // 2))):
        horizontal = step % 2 == 0

        def split(s, folded):
            half = len(s) // 2
            if not folded:
                return s[half:]
            return [(b, a, rot ^ (not horizontal)) for a, b, rot in reversed(s[:half])]

        fixed = [[split(s, False) for s in row] for row in grid]
        folded = [[split(s, True) for s in row] for row in grid]
        grid = (
            [list(reversed(b)) + a for a, b in zip(fixed, folded)]
            if horizontal
            else list(reversed(folded)) + fixed
        )
    sides = []
    for side in [0, 1]:
        face = [
            [(s[0][side], s[0][2]) for s in (reversed(row) if side else row)]
            for row in grid
        ]
        sides.append(face)
    # Put the side containing page one first.
    return sides if any(n == 1 for row in sides[0] for n, _ in row) else sides[::-1]


def signatures(d, maximum):
    validate_sections(d)
    offset = 0
    for section, n in section_counts(d).items():
        unit = (
            maximum if section == "Main" else min(maximum, d["units"].get(section, 4))
        )
        while n:
            take = min(unit, 1 << (n.bit_length() - 1))
            yield section, offset, take
            offset += take
            n -= take


def layout_info(c, count):
    grid = fold_map(count)[0]
    return len(grid[0]) * (c["w"] + 2 * c["bleed"]), len(grid) * (
        c["h"] + 2 * c["bleed"]
    )


def impose(d, assets, out, maximum, sw, sh, edge):
    c = d["config"]
    plan = list(signatures(d, maximum))
    for size in set(v for _, _, v in plan):
        w, h = layout_info(c, size)
        if w + 2 * edge > sw or h + 2 * edge > sh:
            raise ValueError(
                f"{size} pages require at least {w+2*edge:g} × {h+2*edge:g} mm. Increase the sheet or reduce the signature."
            )
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "inside.pdf"
        Paint(d, assets, True).pdf(src, d["pages"])
        with pikepdf.open(src) as original, pikepdf.Pdf.new() as pdf:
            if "/OutputIntents" in original.Root:
                pdf.Root.OutputIntents = [
                    pdf.copy_foreign(original.make_indirect(x))
                    for x in original.Root.OutputIntents
                ]
            for section, offset, count in plan:
                tw, th = layout_info(c, count)
                w, h = c["w"] + 2 * c["bleed"], c["h"] + 2 * c["bleed"]
                for side, grid in enumerate(fold_map(count)):
                    sheet = pdf.add_blank_page(page_size=(sw * PT, sh * PT))
                    sheet.Resources.XObject = pikepdf.Dictionary()
                    tokens = []
                    for j, row in enumerate(grid):
                        for i, (number, rot) in enumerate(row):
                            x = ((sw - tw) / 2 + i * w) * PT
                            y = ((sh + th) / 2 - (j + 1) * h) * PT
                            source = original.pages[offset + number - 1]
                            form = source.as_form_xobject()
                            form.BBox = source.BleedBox
                            key = f"/P{number}"
                            sheet.Resources.XObject[key] = pdf.copy_foreign(form)
                            dx, dy = map(float, source.BleedBox[:2])
                            transform = (
                                f"-1 0 0 -1 {x+w*PT+dx:.5f} {y+h*PT+dy:.5f}"
                                if rot
                                else f"1 0 0 1 {x-dx:.5f} {y-dy:.5f}"
                            )
                            tokens.append(f"q {transform} cm {key} Do Q")
                    tokens.append("0 0 0 1 K 0.28 w")
                    for vertical, total, num, span, length in [
                        (True, tw, len(grid[0]), sw, sh),
                        (False, th, len(grid), sh, sw),
                    ]:
                        for z in range(num):
                            for v in [c["bleed"], total / num - c["bleed"]]:
                                at = ((span - total) / 2 + z * total / num + v) * PT
                                for a, b in [(1, 4), (length - 4, length - 1)]:
                                    tokens.append(
                                        f"{at:.4f} {a*PT:.4f} m {at:.4f} {b*PT:.4f} l S"
                                        if vertical
                                        else f"{a*PT:.4f} {at:.4f} m {b*PT:.4f} {at:.4f} l S"
                                    )
                    sheet.contents_add(("\n".join(tokens) + "\n").encode())
                    sheet.obj["/OmegaSignature"] = (
                        f"{section} {offset+1}-{offset+count} {'back' if side else 'front'}"
                    )
            save_pdf(pdf, out)


def merge_scope(d, mode):
    return (d["covers"] if mode != "pages" else []) + (
        [d["master"], *d.get("masters", {}).values(), *d["pages"]]
        if mode != "covers"
        else []
    )


def merge_rows(d, source, mode="Both"):
    reader = csv.DictReader(io.StringIO(source.lstrip("\ufeff")))
    fields = reader.fieldnames or []
    if (
        not fields
        or len(set(fields)) != len(fields)
        or any(not x.strip() for x in fields)
    ):
        raise ValueError("Provide unique non-empty CSV headings.")
    pattern = re.compile(r"\{\{([^{}]+)\}\}")
    objects = [o for p in merge_scope(d, mode) for o in p["items"] if "text" in o]
    required = set(k for o in objects for k in pattern.findall(o["text"]))
    if not required:
        raise ValueError(
            "Add a text field such as {{Name}} to a page, cover or master."
        )
    if required - set(fields):
        raise ValueError(
            "Missing columns: " + ", ".join(sorted(required - set(fields)))
        )
    rows = list(reader)
    if not rows:
        raise ValueError("CSV has no customer records.")
    for i, r in enumerate(rows, 2):
        if None in r or any(not (r[k] or "").strip() for k in required):
            raise ValueError(f"Missing field or extra data in CSV row {i}.")
    for i, r in enumerate(rows, 1):
        # Render-only views share unchanged objects. Clone each edited
        # container so no record can change the template or another row.
        def fill(page, row=r):
            items = page["items"]
            changed = None
            for j, obj in enumerate(items):
                value = obj.get("text", "")
                if "{{" not in value:
                    continue
                result = pattern.sub(lambda m: row[m[1]], value)
                if pattern.search(result):
                    raise ValueError("Nested placeholders are unsupported.")
                if changed is None:
                    changed = items.copy()
                changed[j] = dict(obj, text=result)
            return page if changed is None else dict(page, items=changed)

        doc = d.copy()
        if mode != "pages":
            doc["covers"] = [fill(page) for page in d["covers"]]
        if mode != "covers":
            doc["pages"] = [fill(page) for page in d["pages"]]
            doc["master"] = fill(d["master"])
            if "masters" in d:
                doc["masters"] = {k: fill(page) for k, page in d["masters"].items()}
        yield i, doc


def export_merge(d, assets, source, folder, mode, progress):
    folder = Path(folder)
    if mode != "Both":
        selected = merge_scope(d, mode)
        if not any(
            "{{" in o.get("text", "") for page in selected for o in page["items"]
        ):
            raise ValueError("The selected output contains no personalisation field.")
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        stage = Path(temp) / "output"
        stage.mkdir()
        for i, doc in merge_rows(d, source, mode):
            if not progress(i):
                return 0
            warnings = [
                x
                for x in preflight(doc, assets, mode)
                if any(
                    issue in x
                    for issue in (
                        "overflow",
                        "Missing font",
                        "Text clipped",
                        "Missing glyph",
                        "Missing image",
                        "Invalid dimensions",
                    )
                )
            ]
            if warnings:
                raise ValueError(f"Record {i}: " + warnings[0])
            for key in (["covers", "pages"] if mode == "Both" else [mode]):
                path = stage / f"{i:05d}-{key}.pdf"
                Paint(doc, assets, True).pdf(path, doc[key])
        dest = folder / ("Omega-" + dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
        stage.rename(dest)
    return dest


def exchange(d, assets, path, part, standard):
    """Create a conservative CMYK-only PDF/X candidate. Validate with press preflight."""
    if "press.icc" not in assets:
        raise ValueError(
            "Choose Output → Printer ICC first. A CMYK press profile is required."
        )
    validate_sections(d)
    older = standard == "PDF/X-1a:2003"
    profile = assets["press.icc"]
    if profile[12:16] != b"prtr" or profile[16:20] != b"CMYK":
        raise ValueError("Choose a CMYK output device profile.")
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "input.pdf"
        Paint(d, assets, True).pdf(src, d[part])
        with pikepdf.open(src) as pdf:
            for sheet in pdf.pages:
                res = sheet.Resources
                for image in sheet.get_images().values():
                    if str(image.get("/ColorSpace")) not in (
                        "/DeviceCMYK",
                        "/DeviceGray",
                    ):
                        raise ValueError("Unsupported image colour space.")
                    if older and "/SMask" in image:
                        raise ValueError(
                            "Flatten transparent image files or choose PDF/X-4."
                        )
                for state in res.get("/ExtGState", {}).values():
                    if older:
                        if state.get("/ca", 1) != 1 or state.get("/CA", 1) != 1:
                            raise ValueError(
                                "Use opaque objects for X-1a or choose PDF/X-4."
                            )
                        for key in ["/SMask", "/ca", "/CA", "/AIS"]:
                            if key in state:
                                del state[key]
                for f in res.get("/Font", {}).values():
                    desc = f.get("/DescendantFonts", [f])[0].get("/FontDescriptor", {})
                    if not any(
                        k in desc for k in ["/FontFile", "/FontFile2", "/FontFile3"]
                    ):
                        raise ValueError("A font could not be embedded.")
                sheet.contents_coalesce()
                data = sheet.Contents.read_bytes().replace(
                    b"/CSp cs /CSp CS", b"/CSpcmyk cs /CSpcmyk CS"
                )
                if re.search(rb"/CSp\s+(cs|CS)|\s(rg|RG)\s", data):
                    raise ValueError("RGB vector content remains.")
                sheet.Contents = pdf.make_stream(data)
                for key in ["/CSp", "/PCSp"]:
                    if key in res.ColorSpace:
                        del res.ColorSpace[key]
                if "/Annots" in sheet.obj:
                    del sheet.obj["/Annots"]
                if not older:
                    sheet.obj.Group = pikepdf.Dictionary(
                        S=pikepdf.Name.Transparency, CS=pikepdf.Name.DeviceCMYK
                    )
            if "/Names" in pdf.Root:
                del pdf.Root.Names
            info = pdf.docinfo
            info["/Title"] = d["config"]["title"] or "Omega"
            info["/Trapped"] = pikepdf.Name("/False")
            info["/GTS_PDFXVersion"] = standard
            if older:
                info["/GTS_PDFXConformance"] = standard
            with pdf.open_metadata(
                set_pikepdf_as_editor=False, update_docinfo=False
            ) as meta:
                meta["{http://www.npes.org/pdfx/ns/id/}GTS_PDFXVersion"] = standard
                meta["dc:title"] = str(info["/Title"])
                meta["pdf:Trapped"] = "False"
                if older:
                    meta["{http://ns.adobe.com/pdfx/1.3/}GTS_PDFXConformance"] = (
                        standard
                    )
            dest = Path(td) / "final.pdf"
            pdf.save(
                dest,
                force_version="1.4" if older else "1.6",
                object_stream_mode=pikepdf.ObjectStreamMode.disable,
            )
        with pikepdf.open(dest) as pdf:
            if (
                pdf.check_pdf_syntax()
                or len(pdf.pages) != len(d[part])
                or not pdf.Root.OutputIntents
            ):
                raise ValueError("PDF structural check failed.")
        import shutil

        with staged_output(path) as target:
            shutil.copyfile(dest, target)


class PressDialog(QDialog):
    def __init__(self, studio):
        super().__init__(studio)
        self.studio = studio
        self.setWindowTitle("Prepress   /   Sheet imposition")
        self.resize(900, 690)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(section_summary(studio.doc)))
        columns = QHBoxLayout()
        layout.addLayout(columns, 1)
        controls = QWidget()
        form = QFormLayout(controls)
        self.fields = {}
        existing = studio.doc.get("layout", {})
        self.maximum = combo(["4", "8", "16", "32"], str(existing.get("maximum", 16)))
        form.addRow("Maximum pages per sheet", self.maximum)
        self.options = {}
        for key, name, options in [
            (
                "bindingMethod",
                "Binding",
                ["Thread sewn", "Perfect", "Saddle stitch", "Spiral", "Wire-O"],
            ),
            (
                "method",
                "Press method",
                ["Sheetwise", "Work and turn", "Work and tumble"],
            ),
            ("grain", "Grain vs spine", ["Parallel", "Across"]),
        ]:
            self.options[key] = combo(options, existing.get(key))
            form.addRow(name, self.options[key])
        for k, name, default in [
            ("grip", "Gripper • mm", 12),
            ("side", "Side lay • mm", 8),
            ("gap", "Copy gap • mm", 4),
            ("mill", "Perfect grind gap • mm", 3),
            ("creep", "Creep per nested sheet • mm", 0.1),
            ("sw", "Sheet width • mm", 720),
            ("sh", "Sheet height • mm", 1020),
            ("edge", "Edge allowance • mm", 12),
        ]:
            field = num(
                existing.get(k, default), 1 if k in ("sw", "sh") else 0, 5000, 3
            )
            field.valueChanged.connect(self.calculate)
            self.fields[k] = field
            form.addRow(name, field)
        columns.addWidget(scroll(controls))
        maps = QWidget()
        ml = QVBoxLayout(maps)
        self.sheet = QComboBox()
        ml.addWidget(self.sheet)
        self.map = QPlainTextEdit()
        self.map.setReadOnly(True)
        self.map.setStyleSheet("font: 14px 'Consolas', monospace")
        ml.addWidget(self.map)
        self.sheet.currentIndexChanged.connect(self.show_map)
        columns.addWidget(maps, 1)
        for option in self.options.values():
            option.currentIndexChanged.connect(self.calculate)
        self.maximum.currentIndexChanged.connect(self.calculate)
        self.save_button = button("Save layout", self.persist)
        self.pdf_button = button("Imposed PDF…", self.output)
        layout.addWidget(
            row(
                self.save_button,
                self.pdf_button,
                button("Close", self.accept),
            )
        )
        self.calculate()

    def show_map(self, i):
        if i < 0:
            return
        offset, count, ids = self.sheet.itemData(i)
        lines = ["Interior PDF numbers   /   ↑ head up", ""]
        for side, grid in zip(["FRONT", "BACK"], fold_map(count)):
            lines.append(side)
            for row in grid:
                lines.append(
                    "   ".join(
                        f"{ids[n-1]+1:4d}" + (" ↓" if rot else " ↑") for n, rot in row
                    )
                )
            lines.append("")
        lines += [
            "Turn sheet around its vertical axis.",
            "Begin with BACK facing up.",
            "Fold order • halve the current stack:",
        ]
        steps = int(math.log2(count // 2))
        for j in reversed(range(steps)):
            lines.append("Left onto right" if j % 2 == 0 else "Top onto bottom")
        lines.append("Check a folded proof before binding.")
        self.map.setPlainText("\n".join(lines))

    def calculate(self):
        self.map.clear()
        old = self.sheet.currentIndex()
        self.sheet.clear()
        self.v = None
        try:
            v = {"maximum": int(self.maximum.currentText())}
            v.update({k: f.value() for k, f in self.fields.items()})
            v.update({k: o.currentText() for k, o in self.options.items()})
            plans = list(pressroom.plan(self.studio.doc, v))
            if any(
                j["depth"] * v["creep"] > self.studio.doc["config"]["bleed"]
                for j in plans
            ):
                raise ValueError(
                    "Creep exceeds the available bleed. Reduce creep or increase bleed."
                )
            self.v = v
            for i, j in enumerate(plans):
                self.sheet.addItem(
                    f"{i+1}  •  {j['section']}   /   {j['n']}pp × {j['up']}",
                    (0, j["n"], j["ids"]),
                )
            self.sheet.setCurrentIndex(max(0, min(old, len(plans) - 1)))
        except ValueError as error:
            self.map.setPlainText(str(error))
        self.save_button.setEnabled(self.v is not None)
        self.pdf_button.setEnabled(self.v is not None)

    def persist(self):
        if self.v:
            self.studio.doc["layout"] = self.v.copy()
            self.studio.commit()
            self.studio.refresh()
            self.accept()

    def output(self):
        if not self.v:
            return
        p = QFileDialog.getSaveFileName(
            self, "Imposition", "sheets.pdf", "PDF (*.pdf)"
        )[0]
        if p:
            try:
                pressroom.output(self.studio.doc, self.studio.assets, p, self.v)
            except Exception as e:
                QMessageBox.warning(self, "Imposition", str(e))
            else:
                QMessageBox.information(self, "Imposition", "Exported " + p)


def press_export(studio):
    option, ok = QInputDialog.getItem(
        studio,
        "PDF/X candidate",
        "Choose a file to preflight independently",
        [
            f"{k}   /   {v}"
            for k in ("PDF/X-1a:2003", "PDF/X-4")
            for v in ("Interior", "Cover")
        ],
        0,
        False,
    )
    if not ok:
        return
    standard, part = option.split("   /   ")
    p = QFileDialog.getSaveFileName(
        studio, "Export", part + "-press.pdf", "PDF (*.pdf)"
    )[0]
    if p:
        try:
            exchange(
                studio.doc,
                studio.assets,
                p,
                "pages" if part == "Interior" else "covers",
                standard,
            )
        except Exception as e:
            QMessageBox.warning(studio, "Export", str(e))
        else:
            QMessageBox.information(
                studio,
                "Structural checks passed",
                "Run independent PDF/X preflight before sending this file to press.",
            )


def batch(studio):
    mode, ok = QInputDialog.getItem(
        studio,
        "CSV personalisation",
        "Insert {{Name}} in artwork and provide a Name column in UTF-8 CSV.",
        ["Cover", "Interior", "Both"],
        0,
        False,
    )
    if not ok:
        return
    src = QFileDialog.getOpenFileName(studio, "Customer list", "", "CSV (*.csv)")[0]
    if not src:
        return
    folder = QFileDialog.getExistingDirectory(studio, "Output folder")
    if not folder:
        return
    progress = QProgressDialog("Generating customer PDFs…", "Cancel", 0, 0, studio)
    progress.setWindowModality(Qt.WindowModal)

    def tick(i):
        progress.setLabelText(f"Customer {i}")
        QApplication.processEvents()
        return not progress.wasCanceled()

    try:
        dest = export_merge(
            studio.doc,
            studio.assets,
            Path(src).read_text("utf-8-sig"),
            folder,
            {"Cover": "covers", "Interior": "pages", "Both": "Both"}[mode],
            tick,
        )
        if dest:
            QMessageBox.information(studio, "Personalised PDFs", str(dest))
    except Exception as e:
        QMessageBox.warning(studio, "Batch export", str(e))
    finally:
        progress.close()


def calibration(path):
    c = dict(
        defaults(),
        kind="Blank",
        count=1,
        title="Omega • press proof",
        w=148,
        h=210,
        gutter=0,
        numbers=False,
    )
    d = generate_content(c)
    pages = []
    for side in ["FRONT", "BACK"]:
        a = [
            text("OMEGA    /    " + side, 14, 14, 120, 12, 16, INK, True),
            text("Print at 100%  •  A5  •  148 × 210 mm", 14, 26, 120, 9, 10),
            box("Border", 24, 42, 100, 100, weight=0.16, colour="cmyk 0 0 0 100"),
            text("100 mm square", 28, 45, 92, 10, 10, INK, False, "Center"),
        ]
        for x in (10, 138):
            for y in (10, 200):
                a.extend(
                    [
                        box(
                            "Rectangle",
                            x - 3,
                            y - 0.08,
                            6,
                            0.16,
                            colour="cmyk 0 0 0 100",
                        ),
                        box(
                            "Rectangle",
                            x - 0.08,
                            y - 3,
                            0.16,
                            6,
                            colour="cmyk 0 0 0 100",
                        ),
                    ]
                )
        for i in range(4):
            for j in range(4):
                channels = [0] * 4
                channels[i] = 25 * (j + 1)
                a.append(
                    box(
                        "Rectangle",
                        34 + j * 20,
                        60 + 10 * i,
                        18,
                        8,
                        colour="cmyk " + " ".join(map(str, channels)),
                    )
                )
        for i, weight in enumerate([0.08, 0.12, 0.16, 0.2, 0.3]):
            a.append(
                box("Rectangle", 32, 108 + i * 6, 60, weight, colour="cmyk 0 0 0 100")
            )
            a.append(text(str(weight) + " mm", 94, 105 + i * 6, 28, 6, 8))
        a.append(
            text(
                "Measure both axes and compare the corner crosses through the sheet. Check tints and fine strokes before trimming.",
                14,
                150,
                120,
                30,
                10,
            )
        )
        pages.append(page(side, a))
    Paint(d, {}, True).pdf(path, pages)


def diagnostics(studio):
    import time

    try:
        t = time.perf_counter()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            d = generate(
                dict(
                    defaults(),
                    year=2028,
                    kind="Daily",
                    theme="Meridian",
                    holidays=festivals(2028, "MN"),
                )
            )
            save(root / "test.omega", d, {})
            check, _ = load(root / "test.omega")
            if check != d:
                raise ValueError("Project round trip failed")
            Paint(d, {}, True).pdf(root / "test.pdf", d["pages"])
            with pikepdf.open(root / "test.pdf") as pdf:
                if len(pdf.pages) != 376 or pdf.check_pdf_syntax():
                    raise ValueError("PDF verification failed")
            for count in [4, 8, 16, 32]:
                if sorted(
                    n for grid in fold_map(count) for row in grid for n, _ in row
                ) != list(range(1, count + 1)):
                    raise ValueError("Imposition failed")
        QMessageBox.information(
            studio,
            "Self-test passed",
            f"Project save and reload, 376-page PDF and signature maps passed in {time.perf_counter()-t:.2f} s.",
        )
    except Exception as e:
        QMessageBox.warning(studio, "Self-test failed", str(e))


def proof_sheet(studio):
    path = QFileDialog.getSaveFileName(
        studio, "Calibration sheet", "calibration.pdf", "PDF (*.pdf)"
    )[0]
    if path:
        try:
            calibration(path)
        except Exception as e:
            QMessageBox.warning(studio, "Calibration", str(e))
