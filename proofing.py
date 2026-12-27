"""Local proof exports and source comparisons. Never uploads design files."""

from setup_dialog import *
from production import calibration, exchange
import pressroom
import hashlib, tempfile, shutil


def digest(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def period(c):
    first, last = interval(c)
    return [
        (first + dt.timedelta(days=i)).isoformat()
        for i in range((last - first).days + 1)
    ]


def read_reference(path, langs, traditional=False):
    rows = list(csv.reader(io.StringIO(Path(path).read_text("utf-8-sig"))))
    if not traditional:
        data = holiday_labels(rows, langs)
    else:
        data = {}
        for n, row in enumerate(rows, 1):
            if not row or row[0].strip().lower() == "date":
                continue
            day = dt.date.fromisoformat(row[0].strip()).isoformat()
            if day in data or len(row) < 2 or not row[1].strip():
                raise ValueError(
                    f"Check duplicate or empty traditional date on line {n}."
                )
            data[day] = row[1].strip()
    if not data:
        raise ValueError("No reference dates found.")
    return data


def compare_dates(d, reference, traditional):
    c = d["config"]
    actual = c.get("traditional" if traditional else "holidays", {})
    days = period(c)
    if not set(days).intersection(reference):
        raise ValueError("The reference has no dates in the project period.")
    results = []
    for day in days:
        a, b = actual.get(day, ""), reference.get(day, "")
        if not a and not b and not traditional:
            continue
        status = (
            "Missing reference"
            if not b
            else "Missing in project" if not a else "Different" if a != b else "Match"
        )
        results.append((day, status, a, b))
    return results


def audit_dialog(s):
    if s.doc["config"]["kind"] not in KINDS[:6]:
        raise ValueError("Select a dated design.")
    kind, ok = QInputDialog.getItem(
        s,
        "Compare calendar sources",
        "Reference",
        ["Holidays", "Traditional dates"],
        0,
        False,
    )
    if not ok:
        return
    name = QFileDialog.getOpenFileName(
        s, "Choose an approved reference CSV", "", "CSV (*.csv)"
    )[0]
    if not name:
        return
    traditional = kind.startswith("Traditional")
    data = read_reference(name, s.doc["config"]["langs"], traditional)
    results = compare_dates(s.doc, data, traditional)
    dialog = QDialog(s)
    dialog.setWindowTitle(kind + " • reference comparison")
    dialog.resize(820, 570)
    panel = QVBoxLayout(dialog)
    total = sum(r[1] != "Match" for r in results)
    panel.addWidget(
        QLabel(f"{Path(name).name}   •   {total} discrepancies in {len(results)} rows")
    )
    panel.addWidget(
        QLabel(
            "Compares project data. Proofread edited text and confirm the source independently."
        )
    )
    table = QTableWidget(len(results), 4)
    table.setHorizontalHeaderLabels(["Date", "Status", "Project", "Reference"])
    table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    for i, r in enumerate(results):
        for j, val in enumerate(r):
            item = QTableWidgetItem(val)
            if r[1] != "Match":
                item.setBackground(QColor("#ffe7cf"))
            table.setItem(i, j, item)
    panel.addWidget(table)
    differences = check("Discrepancies only", False)

    def update():
        for i, r in enumerate(results):
            table.setRowHidden(i, differences.isChecked() and r[1] == "Match")

    differences.toggled.connect(update)
    fingerprint = digest(name)

    def save():
        destination = QFileDialog.getSaveFileName(
            dialog, "Save comparison", "calendar-review.json", "JSON (*.json)"
        )[0]
        if destination:
            Path(destination).write_text(
                json.dumps(
                    dict(
                        source=Path(name).name,
                        sha256=fingerprint,
                        kind=kind,
                        columns=["date", "status", "project", "reference"],
                        rows=results,
                    ),
                    indent=2,
                    ensure_ascii=False,
                ),
                encoding="utf8",
            )

    panel.addWidget(
        row(
            differences,
            button("Save comparison…", save),
            button("Close", dialog.accept),
        )
    )
    dialog.exec()


def trial_documents(d, folder):
    """Generate a trim-size case template and numbered dummy using project geometry."""
    c = d["config"]
    black = "cmyk 0 0 0 100"
    trial = dict(
        d,
        master=dict(d["master"], items=[]),
        covers=[p.copy() for p in d["covers"]],
        pages=[p.copy() for p in d["pages"]],
    )
    trial.pop("masters", None)
    for pg in trial["covers"]:
        w, h, g = pg["w"], pg["h"], pg["guides"]
        items = [box("Border", 0.1, 0.1, w - 0.2, h - 0.2, weight=0.15, colour=black)]
        for x in sorted(set(g)):
            items.append(box("Rectangle", x - 0.07, 0, 0.14, h, colour=black))
        if g and g[0]:
            for y in (g[0], h - g[0]):
                items.append(box("Rectangle", 0, y - 0.07, w, 0.14, colour=black))
        panels = (
            [(g[0], g[1], "BACK"), (g[4], g[5], "FRONT")]
            if g
            else [(0, w, pg["name"].upper())]
        )
        for lo, hi, label in panels:
            items.append(
                dict(
                    text(
                        f"FOLD TEST   /   {label}\n{hi-lo:g} × {h-2*(g[0] if g else 0):g} mm",
                        lo + 2,
                        h * 0.38,
                        hi - lo - 4,
                        h * 0.24,
                        16,
                        black,
                        True,
                        "Center",
                    ),
                    autoFit=True,
                )
            )
        if g:
            items.append(
                dict(
                    text(
                        f"Spine {g[3]-g[2]:.2f} mm",
                        g[4] + 2,
                        h * 0.63,
                        g[5] - g[4] - 4,
                        h * 0.1,
                        10,
                        black,
                        False,
                        "Center",
                    ),
                    autoFit=True,
                )
            )
        pg["items"] = items
    Paint(trial, {}, True).pdf(folder / "case-template.pdf", trial["covers"])
    for i, pg in enumerate(trial["pages"], 1):
        w, h = c["w"], c["h"]
        width = w - 2 * c["margin"] - c["gutter"]
        x = c["margin"]
        pg["items"] = [
            dict(
                text(value, x, h * y, width, h * 0.14, pt, black, True, "Center"),
                autoFit=True,
            )
            for value, y, pt in [
                ("TOP", 0.08, 14),
                (str(i), 0.32, 48),
                (f"{pg['section']}   /   {pg['folio']}", 0.54, 15),
                ("RIGHT" if i % 2 else "LEFT", 0.76, 11),
            ]
        ]
    v = dict(
        maximum=16,
        method="Sheetwise",
        bindingMethod="Thread sewn",
        gap=4,
        edge=12,
        side=10,
        grip=12,
        creep=0,
        mill=3,
        sw=4 * (c["w"] + 2 * c["bleed"]) + 30,
        sh=2 * (c["h"] + 2 * c["bleed"]) + 30,
    )
    v.update(d.get("layout", {}))
    v["repeat"] = False
    forms = list(pressroom.plan(trial, v))
    if any(job["depth"] * v["creep"] > c["bleed"] for job in forms):
        raise ValueError("Creep exceeds bleed. Review Sheet imposition.")
    pressroom.output(trial, {}, folder / "fold-test.pdf", v)
    with (folder / "fold-map.csv").open("w", newline="", encoding="utf-8-sig") as f:
        out = csv.writer(f)
        out.writerow(
            [
                "Form",
                "Section",
                "Interior page numbers",
                "Method",
                "Sheet width mm",
                "Sheet height mm",
            ]
        )
        for n, form in enumerate(forms, 1):
            out.writerow(
                [
                    n,
                    form["section"],
                    " ".join(str(i + 1) for i in form["ids"]),
                    v["method"],
                    v["sw"],
                    v["sh"],
                ]
            )
    calibration(folder / "scale-and-register.pdf")
    return v


def proof_pack(d, assets, destination, standard=None):
    validate_sections(d)
    destination = Path(destination)
    if destination.exists():
        raise FileExistsError("Choose a new proof directory.")
    if standard and any(
        o.get("plate") for pg in d["pages"] + d["covers"] for o in objects(d, pg)
    ):
        raise ValueError(
            "Tagged plates require Named separations PDF. Use the proof-only kit to check binding."
        )
    with tempfile.TemporaryDirectory(dir=destination.parent) as td:
        folder = Path(td) / "proof"
        folder.mkdir()
        settings = trial_documents(d, folder)
        issues = preflight(d, assets)
        if standard:
            for part in ["covers", "pages"]:
                pdf = folder / (part + ".pdf")
                exchange(d, assets, pdf, part, standard)
                problems = verify_export(pdf, d, part)
                if problems:
                    raise ValueError("\n".join(problems[:8]))
        else:
            Paint(d, assets).pdf(
                folder / "screen-proof.pdf", d["covers"] + d["pages"], False
            )
        (folder / "preflight.txt").write_text(
            section_summary(d) + "\n" + ("\n".join(issues) or "No built-in warnings."),
            encoding="utf8",
        )
        c = d["config"]
        if c["kind"] in KINDS[:6]:
            with (folder / "dates.csv").open(
                "w", encoding="utf-8-sig", newline=""
            ) as f:
                out = csv.writer(f)
                out.writerow(["date", "holiday", "traditional", "main folio"])
                mapping = {
                    day: p["folio"] for p in d["pages"] for day in p.get("dates", [])
                }
                for day in period(c):
                    labels = [
                        c.get(k, {}).get(day, "") for k in ("holidays", "traditional")
                    ]
                    out.writerow(
                        [
                            day,
                            *[
                                (
                                    "'" + x
                                    if x.lstrip().startswith(("=", "+", "-", "@"))
                                    else x
                                )
                                for x in labels
                            ],
                            mapping.get(day, ""),
                        ]
                    )
        spine = cover_geometry(c, len(d["pages"]))[2]
        (folder / "trial-record.txt").write_text(
            f"""OMEGA    /    PHYSICAL PROOF     •     {c['title']}
Trim {c['w']:g} × {c['h']:g} mm     •     {c['cover']}
Spine {str(round(spine[3]-spine[2],3))+' mm' if spine else 'Separate covers'}
{settings['bindingMethod']}    /    {settings['method']}    /    {settings['sw']:g} × {settings['sh']:g} mm
{section_summary(d)}

Trial artwork only. Print at 100% with scaling disabled.
[ ] Measure both axes of the 100 mm square and inspect duplex register.
    Horizontal ______ mm    Vertical ______ mm    Offset ______ mm
[ ] Follow fold-map.csv and the sheet map. Cut repeats before folding.
[ ] Read all dummy numbers in order. Confirm head direction and fly pages.
[ ] Bind with actual materials. Measure spine ______ mm and adjust if needed.
[ ] Wrap the case template. Verify boards, hinges, turn-ins and safe areas.
[ ] Check all dates, glyphs and translations against approved sources.
[ ] Inspect separations, colour proof, hairlines and overprint with the printer.
[ ] For PDF/X candidates, obtain a separate conformance report for each file.
Reviewer __________________   Date __________   Result __________________
""",
            encoding="utf8",
        )
        targets = {
            "Scale X": 100,
            "Scale Y": 100,
            "Register offset": 0,
            "Trim width": c["w"],
            "Trim height": c["h"],
        }
        if spine:
            targets["Bound spine"] = round(spine[3] - spine[2], 4)
        if c["cover"] == "Hardcover":
            targets.update(
                {
                    "Board width": c["boardW"],
                    "Board height": c["boardH"],
                    "Hinge": c["hinge"],
                    "Turn-in": c["turn"],
                }
            )
        manifest = dict(
            version=1,
            targetsMM=targets,
            standard=standard,
            externalReview="See separate review records, if supplied",
            warnings=len(issues),
            sha256={
                p.name: digest(p)
                for p in folder.iterdir()
                if p.name != "trial-record.txt"
            },
        )
        (folder / "manifest.json").write_text(
            json.dumps(manifest, indent=2), encoding="utf8"
        )
        folder.rename(destination)
    return manifest


def create_pack(s):
    choices = ["Screen proof and binding trials", "PDF/X-4", "PDF/X-1a:2003"]
    mode, ok = QInputDialog.getItem(
        s, "Proof package", "Include binding trials with", choices, 0, False
    )
    if not ok:
        return
    parent = QFileDialog.getExistingDirectory(
        s, "Choose a folder for a new proof package"
    )
    if not parent:
        return
    target = Path(parent) / dt.datetime.now().strftime("Omega-proof-%Y%m%d-%H%M%S")
    progress = QProgressDialog(
        "Generating PDFs and checking page geometry…", "", 0, 0, s
    )
    progress.setCancelButton(None)
    progress.setWindowModality(Qt.ApplicationModal)
    progress.show()
    try:
        manifest = proof_pack(
            s.doc, s.assets, target, None if mode == choices[0] else mode
        )
    finally:
        progress.close()
    QMessageBox.information(
        s,
        "Proof package",
        f"{target}\n{manifest['warnings']} preflight warnings. Review preflight.txt and trial-record.txt before printing.",
    )


def verify_pack(s):
    parent = QFileDialog.getExistingDirectory(s, "Select an existing proof package")
    if not parent:
        return
    errors = check_pack(Path(parent))
    if errors:
        QMessageBox.warning(s, "Package changed", "\n".join(errors[:12]))
    else:
        QMessageBox.information(
            s,
            "Package integrity",
            "Listed proof files match their recorded checksums. This does not certify PDF/X or physical proof approval.",
        )


def check_pack(root):
    manifest = json.loads((root / "manifest.json").read_text("utf8"))
    if manifest.get("version") != 1:
        raise ValueError("Unsupported proof package.")
    files = manifest["sha256"]
    required = {
        "fold-map.csv",
        "fold-test.pdf",
        "case-template.pdf",
        "preflight.txt",
        "scale-and-register.pdf",
    }
    required.update(
        ["covers.pdf", "pages.pdf"] if manifest["standard"] else ["screen-proof.pdf"]
    )
    if not required.issubset(files):
        raise ValueError("Incomplete manifest.")
    errors = []
    for name, value in files.items():
        path = root / name
        if (
            path.name != name
            or path.is_symlink()
            or not path.is_file()
            or digest(path) != value
        ):
            errors.append("Changed or missing • " + name)
    reviews = root / "reviews"
    if reviews.is_symlink():
        raise ValueError("Invalid review directory")
    if reviews.exists():
        manifest_digest = digest(root / "manifest.json")
        for sub in reviews.iterdir():
            if (
                sub.is_symlink()
                or not sub.is_dir()
                or not (sub / "record.json").is_file()
            ):
                errors.append("Invalid review record • " + sub.name)
                continue
            record = json.loads((sub / "record.json").read_text("utf8"))
            if record.get("manifestSHA256") != manifest_digest:
                errors.append("Review manifest changed • " + sub.name)
            name = record["report"]
            report = sub / name
            if (
                name != report.name
                or report.is_symlink()
                or not report.is_file()
                or digest(report) != record["reportSHA256"]
            ):
                errors.append("Review report changed • " + sub.name)
            if any(files.get(k) != v for k, v in record["files"].items()):
                errors.append("Review refers to different files • " + sub.name)
    return errors


def attach_evidence(root, kind, report, reviewer, result):
    """Archive independent evidence without claiming automatic certification."""
    errors = check_pack(root)
    if errors:
        raise ValueError(errors[0])
    manifest = json.loads((root / "manifest.json").read_text("utf8"))
    subjects = {
        "Binding": [
            "fold-test.pdf",
            "case-template.pdf",
            "scale-and-register.pdf",
            "fold-map.csv",
        ],
        "Calendar": ["dates.csv"],
        "Interior PDF/X": ["pages.pdf"],
        "Cover PDF/X": ["covers.pdf"],
    }
    files = subjects[kind]
    if any(name not in manifest["sha256"] for name in files):
        raise ValueError("This proof package does not contain the selected subject.")
    if result not in ("Accepted", "Changes required") or not reviewer.strip():
        raise ValueError("Enter reviewer and result.")
    ext = report.suffix.lower()
    if (
        ext not in (".pdf", ".json", ".txt", ".xml")
        or not report.is_file()
        or not report.stat().st_size
    ):
        raise ValueError("Choose a nonempty report.")
    folder = root / "reviews"
    if folder.is_symlink():
        raise ValueError("Invalid review directory")
    folder.mkdir(exist_ok=True)
    stamp = dt.datetime.now(dt.timezone.utc)
    name = stamp.strftime("%Y%m%dT%H%M%S%f")
    with tempfile.TemporaryDirectory(dir=folder) as td:
        stage = Path(td) / "record"
        stage.mkdir()
        target = stage / ("report" + ext)
        shutil.copyfile(report, target)
        record = dict(
            subject=kind,
            reviewer=reviewer.strip(),
            reportedResult=result,
            recordedUTC=stamp.isoformat(),
            report=target.name,
            reportSHA256=digest(target),
            manifestSHA256=digest(root / "manifest.json"),
            files={k: manifest["sha256"][k] for k in files},
        )
        (stage / "record.json").write_text(
            json.dumps(record, ensure_ascii=False, indent=2), encoding="utf8"
        )
        stage.rename(folder / name)
    return folder / name


def attach_dialog(s):
    folder = QFileDialog.getExistingDirectory(s, "Select a proof package")
    if not folder:
        return
    kind, ok = QInputDialog.getItem(
        s,
        "Record independent review",
        "Report covers",
        ["Binding", "Calendar", "Interior PDF/X", "Cover PDF/X"],
        0,
        False,
    )
    if not ok:
        return
    report = QFileDialog.getOpenFileName(
        s, "Select external report", "", "Review (*.pdf *.txt *.json *.xml)"
    )[0]
    if not report:
        return
    reviewer, ok = QInputDialog.getText(s, "Review", "Reviewer or testing organisation")
    if not ok:
        return
    result, ok = QInputDialog.getItem(
        s,
        "Review",
        "Result stated in the report",
        ["Changes required", "Accepted"],
        0,
        False,
    )
    if not ok:
        return
    dest = attach_evidence(Path(folder), kind, Path(report), reviewer, result)
    QMessageBox.information(
        s, "Review saved", "Report archived with document checksums in " + str(dest)
    )


def evaluate_measurements(targets, measurements, tolerance):
    import math

    if tolerance <= 0 or not math.isfinite(tolerance):
        raise ValueError("Enter a positive tolerance.")
    rows = []
    for label, target in targets.items():
        measured = measurements[label]
        if not math.isfinite(measured) or measured < 0 or (target > 0 and not measured):
            raise ValueError("Measure " + label + " before saving the review.")
        diff = round(measured - target, 4)
        rows.append(
            dict(
                label=label,
                expected=target,
                measured=measured,
                delta=diff,
                withinTolerance=abs(diff) <= tolerance,
            )
        )
    return rows


def measure_dialog(s):
    root = QFileDialog.getExistingDirectory(
        s, "Choose the proof package used for the printed sample"
    )
    if not root:
        return
    root = Path(root)
    if check_pack(root):
        raise ValueError("Proof files have changed. Check package integrity first.")
    manifest = json.loads((root / "manifest.json").read_text("utf8"))
    targets = manifest.get("targetsMM")
    if not targets:
        raise ValueError(
            "This proof predates measurement records. Create a new proof package."
        )
    dialog = QDialog(s)
    dialog.setWindowTitle("Physical proof • measured dimensions")
    layout = QVBoxLayout(dialog)
    layout.addWidget(
        QLabel("Enter measurements from the printed and bound sample in mm.")
    )
    table = QTableWidget(len(targets), 4)
    table.setHorizontalHeaderLabels(["Check", "Expected", "Measured", "Deviation"])
    table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    table.setMinimumSize(640, 270)
    layout.addWidget(table)
    controls = {}
    for i, (label, target) in enumerate(targets.items()):
        table.setItem(i, 0, QTableWidgetItem(label))
        table.setItem(i, 1, QTableWidgetItem(f"{target:.3f}"))
        field = num(-1, -1, 5000, 3)
        field.setSpecialValueText("Enter value")
        table.setCellWidget(i, 2, field)
        controls[label] = field
    reviewer = QLineEdit()
    tolerance = num(0.5, 0.001, 50, 3)
    layout.addWidget(
        row(QLabel("Agreed tolerance ± mm"), tolerance, QLabel("Reviewer"), reviewer)
    )

    def show():
        for i, (label, field) in enumerate(controls.items()):
            delta = round(field.value() - targets[label], 4)
            item = QTableWidgetItem("—" if field.value() < 0 else f"{delta:+.3f}")
            if field.value() >= 0:
                item.setBackground(
                    QColor("#ffe5d3" if abs(delta) > tolerance.value() else "#d4f1e2")
                )
            table.setItem(i, 3, item)

    for field in [*controls.values(), tolerance]:
        field.valueChanged.connect(show)
    show()

    def save():
        try:
            rows = evaluate_measurements(
                targets, {k: f.value() for k, f in controls.items()}, tolerance.value()
            )
            outcome = (
                "Accepted"
                if all(r["withinTolerance"] for r in rows)
                else "Changes required"
            )
            with tempfile.TemporaryDirectory() as t:
                f = Path(t) / "trial.json"
                f.write_text(
                    json.dumps(
                        dict(unit="mm", tolerance=tolerance.value(), checks=rows),
                        indent=2,
                    ),
                    encoding="utf8",
                )
                attach_evidence(root, "Binding", f, reviewer.text(), outcome)
            QMessageBox.information(
                dialog, "Measurement record", outcome + " • dimensional checks only"
            )
            dialog.accept()
        except Exception as e:
            QMessageBox.warning(dialog, "Measurement", str(e))

    layout.addWidget(
        row(button("Cancel", dialog.reject), button("Record measurements", save))
    )
    dialog.exec()
