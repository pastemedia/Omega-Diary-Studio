from PySide6.QtWidgets import *
from render import *
import csv, io, copy


def button(name, fn):
    b = QPushButton(name)
    b.clicked.connect(lambda: fn())
    b.setAutoDefault(False)
    return b


def combo(options, current=None):
    b = QComboBox()
    b.addItems(list(options))
    if current is not None:
        b.setCurrentText(current)
    return b


def num(v, lo=0, hi=1000, digits=2):
    b = QDoubleSpinBox() if digits else QSpinBox()
    if digits:
        b.setDecimals(digits)
    b.setRange(lo, hi)
    b.setValue(v)
    b.setKeyboardTracking(False)
    return b


def check(title, state):
    b = QCheckBox(title)
    b.setChecked(state)
    return b


def row(*widgets):
    a = QWidget()
    l = QHBoxLayout(a)
    l.setContentsMargins(0, 0, 0, 0)
    for w in widgets:
        l.addWidget(w)
    return a


def scroll(w):
    a = QScrollArea()
    a.setWidgetResizable(True)
    a.setWidget(w)
    a.setFrameShape(QFrame.NoFrame)
    return a


UNITS = {"mm": 1, "cm": 10, "in": 25.4, "pt": 25.4 / 72}


class Setup(QDialog):
    def __init__(self, parent, config=None, insert=False):
        super().__init__(parent)
        self.setWindowTitle("Insert pages" if insert else "Create a stationery project")
        self.resize(600, 650)
        self.c = c = copy.deepcopy(config or defaults())
        self.fields = {}
        self.insert = insert
        layout = QVBoxLayout(self)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)
        self.tab("Product")
        self.fields["title"] = QLineEdit(c["title"])
        self.form.addRow("Project title", self.fields["title"])
        self.choice("kind", "Page template", KINDS)
        for index, k in enumerate(KINDS):
            self.fields["kind"].setItemText(index, RULE_NAMES.get(k, k))
        self.number("year", "Calendar year", 1, 9999, 0)
        self.number("count", "Pages for undated designs", 1, 1500, 0)

        def toggle():
            dated = self.fields["kind"].currentIndex() < 6
            self.fields["count"].setEnabled(not dated)

        self.fields["kind"].currentIndexChanged.connect(toggle)
        toggle()
        self.period = combo(
            ["Calendar", "Financial", "Academic", "Custom"], c.get("period")
        )
        self.academic = num(c.get("academic", 7), 1, 12, 0)
        self.startDate = QDateEdit(
            QDate.fromString(c.get("start", f"{c['year']}-01-01"), "yyyy-MM-dd")
        )
        self.endDate = QDateEdit(
            QDate.fromString(c.get("end", f"{c['year']}-12-31"), "yyyy-MM-dd")
        )
        for control in [self.startDate, self.endDate]:
            control.setDisplayFormat("yyyy-MM-dd")
            control.setCalendarPopup(True)
        self.extra = {
            key: check(label, c.get(key, False))
            for key, label in [
                ("weekends", "Combine Saturday and Sunday"),
                ("dividers", "Monthly dividers and contents"),
                ("moon", "Approximate moon phase and age"),
                ("holidaySpace", "Blank holiday writing frames"),
            ]
        }
        self.minutes = combo(["0", "15", "20", "30", "60"], str(c.get("minutes", 0)))
        self.school = QLineEdit(c.get("school", ""))
        self.form.addRow("School name for ruling", self.school)
        self.unit = combo(UNITS)
        self.factor = 1
        if not insert:
            presets = combo([*SIZES, "Custom"])
            self.form.addRow(
                "Trim size",
                row(presets, self.unit, button("Swap orientation", self.swap)),
            )
            self.number("w", "Width", 60, 800)
            self.number("h", "Height", 60, 800)
            presets.activated.connect(
                lambda: (
                    self.dimensions(*SIZES[presets.currentText()])
                    if presets.currentText() in SIZES
                    else None
                )
            )
            self.number("margin", "Safe margin", 0, 100)
            self.number("gutter", "Binding gutter", 0, 100)
            self.number("bleed", "Bleed", 0, 30)
            self.fields["numbers"] = check("Automatic page numbers", c["numbers"])
            self.form.addRow(self.fields["numbers"])
        self.fields["mini"] = check("Mini calendar on daily pages", c["mini"])
        self.form.addRow(self.fields["mini"])
        self.number("spacing", "Rule spacing (mm)", 1, 100)
        self.number("weight", "Stroke (mm)", 0.05, 5)
        self.fields["colour"] = QLineEdit(c["colour"])
        self.form.addRow("Rule colour", self.fields["colour"])
        product = self.form
        self.tab("Ruling")
        self.rules = RulePanel(
            c.get("ruling")
            or ruling_defaults(c["kind"] if c["kind"] in RULE_NAMES else "Ruled")
        )
        self.form.addRow(self.rules)
        self.rules.kind.setVisible(False)
        self.rules.form.setRowVisible(self.rules.kind, False)
        editRules = button(
            "Preview and customise ruling…", lambda: self.tabs.setCurrentIndex(1)
        )
        product.addRow(editRules)

        def template_changed(index, reset=True):
            k = KINDS[index]
            self.tabs.setTabVisible(1, k in RULE_NAMES)
            editRules.setVisible(k in RULE_NAMES)
            for key in ("spacing", "weight", "colour"):
                product.setRowVisible(self.fields[key], k not in RULE_NAMES)
            if reset and k in RULE_NAMES:
                self.rules.reset(ruling_defaults(k))

        template_changed(self.fields["kind"].currentIndex(), False)
        self.fields["kind"].currentIndexChanged.connect(template_changed)
        if not insert:
            self.tab("Sections")

            self.fromHour = num(8, 0, 23, 0)
            self.untilHour = num(18, 1, 24, 0)
            self.highlight = check("Highlight Sundays and holidays", True)
            self.adjacent = check("Previous and next mini calendars", False)

            def main_count():
                kind = KINDS[self.fields["kind"].currentIndex()]
                if kind in KINDS[:6]:
                    try:
                        return (
                            planned(
                                dict(
                                    self.period_data(),
                                    year=self.fields["year"].value(),
                                    kind=kind,
                                )
                            ),
                            True,
                        )
                    except (ValueError, OverflowError):
                        return 0, True
                return (
                    content_count(
                        kind, self.fields["year"].value(), self.fields["count"].value()
                    ),
                    kind in KINDS[:6],
                )

            self.sections = SectionPanel(main_count)
            self.form.addRow(self.sections)
            for k in ("year", "count"):
                self.fields[k].valueChanged.connect(self.sections.refresh)
            self.fields["kind"].currentIndexChanged.connect(self.sections.refresh)
            self.tab("Dates")
            self.form.addRow("Period", self.period)
            self.form.addRow("Academic start month", self.academic)
            self.form.addRow("Custom range", row(self.startDate, self.endDate))
            self.date_error = QLabel()
            self.date_error.setWordWrap(True)
            self.date_error.setStyleSheet("color:#a32922;")
            self.form.addRow(self.date_error)
            self.form.addRow(QLabel("Daily diary options"))
            for option in self.extra.values():
                self.form.addRow(option)
            self.form.addRow("Appointment minutes • 0 off", self.minutes)
            self.form.addRow("Start / end hour", row(self.fromHour, self.untilHour))
            self.form.addRow(self.highlight)
            self.form.addRow(self.adjacent)
            self.tab("Cover")
            c.setdefault("theme", "Classic")
            self.choice("theme", "Design collection", ["Classic", *THEMES])
            self.choice("cover", "Construction", COVERS)
            self.spineText = QLineEdit()
            self.form.addRow("Spine title (optional)", self.spineText)
            for key, title in [
                ("stock", "Sheet thickness (mm)"),
                ("spine", "Spine (mm) • 0 for auto"),
                ("boardW", "Board width (mm)"),
                ("boardH", "Board height (mm)"),
                ("hinge", "Hinge (mm)"),
                ("turn", "Turn-in (mm)"),
            ]:
                self.number(
                    key,
                    title,
                    0.001 if key == "stock" else 1 if key.startswith("board") else 0,
                    800,
                    3,
                )
            self.auto_board = check("Follow trim (+3 mm width, +6 mm height)", True)
            self.form.addRow(self.auto_board)

            def boards():
                auto = self.auto_board.isChecked()
                for key, axis, extra in [("boardW", "w", 3), ("boardH", "h", 6)]:
                    field = self.fields[key]
                    field.setMaximum(810)
                    field.setEnabled(not auto)
                    if auto:
                        field.setValue(self.fields[axis].value() * self.factor + extra)

            self.auto_board.toggled.connect(boards)
            for key in ("w", "h"):
                self.fields[key].valueChanged.connect(boards)
            self.adjust_boards = boards
            boards()
            self.form.addRow(
                QLabel(
                    "Automatic spine = sheets × sheet thickness.\nCheck against a bound sample before production."
                )
            )
            self.tab("Languages")
            self.first = combo(LANG)
            self.second = combo(["None", *LANG])
            self.form.addRow("Primary", self.first)
            self.form.addRow("Secondary", self.second)
            self.more = [combo(["None", *LANG]) for _ in range(3)]
            for i, item in enumerate(self.more, 3):
                self.form.addRow(f"Language {i}", item)
            self.digits = combo(["Latin", "Meitei Mayek", "Bengali", "Devanagari"])
            self.form.addRow("Calendar digits", self.digits)
            self.editors = {}
            self.language = combo(LANG)
            stack = QStackedWidget()
            for lang in LANG.values():
                editor = QPlainTextEdit("\n".join(c["labels"][lang]))
                editor.setMinimumHeight(320)
                self.editors[lang] = editor
                stack.addWidget(editor)
            self.language.currentIndexChanged.connect(stack.setCurrentIndex)
            self.form.addRow("Edit translations", self.language)
            self.form.addRow(
                QLabel("One per line • January to December, then Monday to Sunday")
            )
            self.form.addRow(stack)
            self.tab("Holidays")
            codes = json.loads((ROOT / "festivals.json").read_text("utf8"))
            self.region = combo(
                ["Off", "IN", "MN", *[k for k in codes if k not in ("IN", "MN")]]
            )
            self.region.setCurrentText("MN" if 2020 <= c["year"] <= 2035 else "Off")
            self.form.addRow("Automatic dates", self.region)
            self.form.addRow(
                QLabel(
                    "IN • India   MN • Manipur   /   2020–2035\nIncludes estimates. Check local notifications. CSV overrides dates."
                )
            )
            self.holidays = QPlainTextEdit()
            self.holidays.setPlaceholderText(
                "2027-01-26,Republic Day,National\n2027-01-21,Statehood Day,Manipur"
            )
            self.holidays.setMinimumHeight(300)
            self.form.addRow(
                QLabel("One event per line • YYYY-MM-DD,holiday name,optional region")
            )
            self.traditional = QLabel("Optional UTF-8 CSV • ISO date, traditional date")
            self.form.addRow(button("Load Meitei dates…", self.load_meitei))
            self.form.addRow(self.traditional)
            self.form.addRow(button("Append holiday CSV…", self.import_csv))
            self.form.addRow(self.holidays)
            self.unit.currentTextChanged.connect(self.convert)
        self.submit = ok = button(
            "Insert pages" if insert else "Create project", self.create
        )
        if not insert:
            self.total = QLabel()

            def update_total():
                error = ""
                if KINDS[self.fields["kind"].currentIndex()] in KINDS[:6]:
                    try:
                        interval(
                            dict(self.period_data(), year=self.fields["year"].value())
                        )
                    except (ValueError, OverflowError) as exc:
                        error = str(exc)
                self.date_error.setText(error)
                self.date_error.setVisible(bool(error))
                self.total.setStyleSheet("color:#a32922;" if error else "")
                self.total.setText(
                    "Dates • " + error
                    if error
                    else self.sections.summary.text().splitlines()[0]
                )
                ok.setEnabled(not error)

            for field in [
                self.fields["year"],
                self.fields["count"],
                *self.sections.counts.values(),
            ]:
                field.valueChanged.connect(update_total)
            for field in [self.fields["kind"], *self.sections.units.values()]:
                field.currentIndexChanged.connect(update_total)
            for signal in [
                self.period.currentIndexChanged,
                self.academic.valueChanged,
                self.startDate.dateChanged,
                self.endDate.dateChanged,
                *[f.toggled for f in self.extra.values()],
            ]:
                signal.connect(self.sections.refresh)
                signal.connect(update_total)
            update_total()
            layout.addWidget(self.total)
        ok.setObjectName("primary")
        layout.addWidget(row(button("Cancel", self.reject), ok))

    def load_meitei(self):
        path = QFileDialog.getOpenFileName(self, "Meitei calendar", "", "CSV (*.csv)")[
            0
        ]
        if not path:
            return
        try:
            entries = {
                dt.date.fromisoformat(row[0].strip()).isoformat(): row[1].strip()
                for row in csv.reader(io.StringIO(Path(path).read_text("utf-8-sig")))
                if row and row[0].lower() != "date"
            }
            self.c["traditional"] = entries
            self.traditional.setText(
                f"{len(entries)} dated entries from {Path(path).name}"
            )
        except Exception as e:
            QMessageBox.warning(self, "Calendar", str(e))

    def import_csv(self):
        f = QFileDialog.getOpenFileName(self, "Import holidays", "", "CSV (*.csv)")[0]
        if f:
            try:
                self.holidays.appendPlainText(Path(f).read_text("utf-8-sig"))
            except Exception as e:
                QMessageBox.warning(self, "Import", str(e))

    def convert(self):
        factor = UNITS[self.unit.currentText()]
        for k in ["w", "h", "margin", "gutter", "bleed"]:
            f = self.fields[k]
            v = f.value() * self.factor
            f.setDecimals(5)
            f.setRange(
                f.minimum() * self.factor / factor, f.maximum() * self.factor / factor
            )
            f.setValue(v / factor)
        self.factor = factor
        self.adjust_boards()

    def dimensions(self, w, h):
        self.fields["w"].setValue(w / self.factor)
        self.fields["h"].setValue(h / self.factor)

    def swap(self):
        self.dimensions(
            self.fields["h"].value() * self.factor,
            self.fields["w"].value() * self.factor,
        )

    def tab(self, name):
        w = QWidget()
        self.form = QFormLayout(w)
        self.form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        self.tabs.addTab(scroll(w), name)

    def number(self, key, title, lo, hi, digits=2):
        self.fields[key] = num(self.c[key], lo, hi, digits)
        self.form.addRow(title, self.fields[key])

    def choice(self, key, title, options):
        self.fields[key] = combo(options, self.c[key])
        self.form.addRow(title, self.fields[key])

    def period_data(self):
        return dict(
            period=self.period.currentText(),
            academic=self.academic.value(),
            start=self.startDate.date().toString("yyyy-MM-dd"),
            end=self.endDate.date().toString("yyyy-MM-dd"),
            minutes=int(self.minutes.currentText()),
            fromHour=self.fromHour.value(),
            untilHour=self.untilHour.value(),
            highlight=self.highlight.isChecked(),
            adjacent=self.adjacent.isChecked(),
            **{k: f.isChecked() for k, f in self.extra.items()},
        )

    def create(self):
        try:
            c = self.c
            for k, f in self.fields.items():
                c[k] = (
                    f.currentText()
                    if isinstance(f, QComboBox)
                    else (
                        f.isChecked()
                        if isinstance(f, QCheckBox)
                        else f.text() if isinstance(f, QLineEdit) else f.value()
                    )
                )
                if k in ["w", "h", "margin", "gutter", "bleed"]:
                    c[k] = round(c[k] * self.factor, 4)
            if (
                not self.insert
                and c["cover"] == "Hardcover"
                and (c["boardW"] < c["w"] - c["hinge"] or c["boardH"] < c["h"])
            ):
                raise ValueError(
                    "Board dimensions are too small for the page trim and hinge."
                )
            c["school"] = self.school.text().strip()
            c["kind"] = KINDS[self.fields["kind"].currentIndex()]
            if c["kind"] in RULE_NAMES:
                c["ruling"] = self.rules.values()
                for key in ("spacing", "colour", "weight"):
                    c[key] = c["ruling"][key]
            elif not QColor(c["colour"]).isValid():
                raise ValueError("Use a valid rule colour such as #92a5bb")
            if not self.insert:
                c["langs"] = list(
                    dict.fromkeys(
                        LANG[x.currentText()]
                        for x in [self.first, self.second, *self.more]
                        if x.currentText() in LANG
                    )
                )
                c["digits"] = self.digits.currentText()
                for lang, e in self.editors.items():
                    labels = e.toPlainText().strip().splitlines()
                    if len(labels) != 19:
                        raise ValueError(lang + " requires 19 labels")
                    c["labels"][lang] = labels
                c["region"] = self.region.currentText()
                c.update(self.period_data())
                if c["kind"] not in KINDS[:6]:
                    c["period"] = "Calendar"
                    c["region"] = "Off"
                first, last = interval(c)
                c["year"] = first.year
                automatic = {
                    k: v
                    for year in range(first.year, last.year + 1)
                    for k, v in festivals(year, c["region"]).items()
                }
                c["holidays"] = {
                    **automatic,
                    **holiday_labels(
                        csv.reader(io.StringIO(self.holidays.toPlainText())), c["langs"]
                    ),
                }
            self.doc = (
                generate_content(c)
                if self.insert
                else generate(c, *self.sections.values())
            )
            if not self.insert and self.spineText.text().strip():
                spine_title(self.doc, self.spineText.text().strip())
            self.accept()
        except Exception as e:
            QMessageBox.warning(self, "Check settings", str(e))


class RulePanel(QWidget):
    def __init__(self, initial):
        super().__init__()
        self.form = QFormLayout(self)
        self.kind = combo(RULE_NAMES.values())
        self.form.addRow("Ruling", self.kind)
        self.inputs = {}
        self.labels = {}
        for key, label, lo, hi, digits in [
            ("spacing", "Spacing (mm)", 0.5, 200, 2),
            ("xPitch", "Across (mm)", 0.5, 200, 2),
            ("xWeight", "Vertical stroke", 0.03, 3, 2),
            ("gap", "Line gap (mm)", 0.25, 50, 2),
            ("divisions", "Subdivisions", 2, 20, 0),
            ("weight", "Stroke (mm)", 0.03, 3, 2),
            ("minorWeight", "Minor stroke (mm)", 0.03, 2, 2),
            ("marginOffset", "Margin from left (mm)", 1, 100, 2),
        ]:
            control = num(lo, lo, hi, digits)
            control.valueChanged.connect(self.preview)
            self.inputs[key] = control
            self.labels[key] = QLabel(label)
            self.form.addRow(self.labels[key], control)
        for key, label in [("colour", "Line colour"), ("accent", "Outer lines")]:
            field = QLineEdit()
            field.textChanged.connect(self.preview)
            self.inputs[key] = field
            self.labels[key] = QLabel(label)
            self.form.addRow(
                self.labels[key],
                row(field, button("Choose…", lambda key=key: self.pick(key))),
            )
        self.inputs["lineColours"] = QLineEdit()
        self.inputs["lineColours"].setPlaceholderText("#bc4455,#4685ac,#4685ac,#bc4455")
        self.inputs["lineColours"].textChanged.connect(self.preview)
        self.labels["lineColours"] = QLabel("Optional ink per line")
        self.form.addRow(self.labels["lineColours"], self.inputs["lineColours"])
        self.inputs["offsets"] = QLineEdit()
        self.inputs["offsets"].textChanged.connect(self.preview)
        self.labels["offsets"] = QLabel("Offsets in mm")
        self.form.addRow(self.labels["offsets"], self.inputs["offsets"])
        self.image = QLabel()
        self.image.setAlignment(Qt.AlignCenter)
        self.image.setFixedHeight(182)
        self.form.addRow(self.image)
        self.note = QLabel()
        self.note.setStyleSheet("color:#ad4933")
        self.note.setWordWrap(True)
        self.form.addRow(self.note)
        self.kind.activated.connect(
            lambda i: self.reset(ruling_defaults(list(RULE_NAMES)[i]))
        )
        self.settings = QSettings("Omega", "Ruling presets")
        self.presets = combo([])
        self.form.addRow(
            row(
                self.presets,
                button("Load", self.load_rule),
                button("Save preset…", self.store_rule),
            )
        )
        self.reset(initial)

    def presets_for(self, k):
        rules = {
            "Graph": {
                f"{i} mm cells": dict(spacing=i * 5, divisions=5) for i in [1, 2, 5, 10]
            },
            "Four-line": {
                "Nursery": dict(spacing=24, gap=5),
                "Standard": dict(spacing=15, gap=3),
            },
            "Double": {
                "Wide": dict(spacing=14, gap=6),
                "Narrow": dict(spacing=9, gap=3),
            },
            "Music": {
                "Piano pair": dict(spacing=32, offsets="0,2,4,6,8,15,17,19,21,23"),
                "Large staff": dict(spacing=20, offsets="0,3,6,9,12"),
            },
        }
        return {**rules.get(k, {}), **json.loads(self.settings.value(k, "{}"))}

    def load_rule(self):
        k = list(RULE_NAMES)[self.kind.currentIndex()]
        name = self.presets.currentText()
        if name:
            self.reset(dict(ruling_defaults(k), **self.presets_for(k)[name]))

    def store_rule(self):
        try:
            rule = self.values()
        except ValueError as e:
            return QMessageBox.warning(self, "Ruling", str(e))
        name, ok = QInputDialog.getText(self, "Save preset", "Name")
        if not ok or not name.strip():
            return
        k = rule["kind"]
        saved = json.loads(self.settings.value(k, "{}"))
        saved[name] = rule
        self.settings.setValue(k, json.dumps(saved))
        self.reset(rule)
        self.presets.setCurrentText(name)

    def pick(self, key):
        field = self.inputs[key]
        c = QColorDialog.getColor(QColor(field.text()), self)
        if c.isValid():
            field.setText(c.name())

    def reset(self, initial):
        self.updating = True
        k = initial["kind"]
        style = ruling_defaults(k)
        self.presets.clear()
        self.presets.addItems(list(self.presets_for(k)))
        if k == "Music":
            style["offsets"] = "0,2,4,6,8"
        if "spacing" in initial and not initial.get("rulingVersion"):
            style.update(
                spacing=initial["spacing"],
                colour=initial["colour"],
                weight=initial["weight"],
            )
            if k in GROUPS:
                style["gap"] = initial["spacing"] * (0.35 if k == "Double" else 0.2)
            if k == "Graph":
                style.update(
                    divisions=5,
                    accent=initial["colour"],
                    minorWeight=initial["weight"] * 0.35,
                )
            if k == "Four-line":
                style["accent"] = initial["colour"]
        else:
            style.update(initial)
        self.kind.setCurrentText(RULE_NAMES[k])
        for name, field in self.inputs.items():
            if isinstance(field, QLineEdit):
                field.setText(style[name])
            else:
                field.setValue(style[name])
        self.labels["spacing"].setText(
            "Group pitch (mm)"
            if k in GROUPS
            else {"Graph": "Major square (mm)", "Grid": "Square size (mm)"}.get(
                k, "Spacing (mm)"
            )
        )
        self.labels["accent"].setText(
            {"Graph": "Minor lines", "Margin": "Margin colour"}.get(k, "Outer lines")
        )
        for key, visible in dict(
            lineColours=k in GROUPS,
            offsets=k in ("Custom", "Music"),
            xPitch=k in ["Geometry", "Engineering", "Log", "SemiLog"],
            xWeight=k
            in ["Geometry", "Engineering", "Log", "SemiLog", "Cashbook", "Ledger"],
            gap=k in GROUPS,
            divisions=k == "Graph",
            minorWeight=k == "Graph",
            marginOffset=k == "Margin",
            accent=k
            in [
                "Graph",
                "Margin",
                "Four-line",
                "Hindi",
                "Engineering",
                "Log",
                "SemiLog",
            ],
        ).items():
            self.form.setRowVisible(self.labels[key], visible)
        self.updating = False
        self.preview()

    def values(self):
        k = list(RULE_NAMES)[self.kind.currentIndex()]
        style = ruling_defaults(k)
        for key, field in self.inputs.items():
            style[key] = (
                field.text().strip() if isinstance(field, QLineEdit) else field.value()
            )
        if k in GROUPS and style["lineColours"]:
            colours = style["lineColours"].split(",")
            if len(colours) != GROUPS[k] or not all(
                QColor(x.strip()).isValid() for x in colours
            ):
                raise ValueError(
                    f"Enter {GROUPS[k]} comma-separated colours or leave blank."
                )
        if k in ("Custom", "Music"):
            values = [float(x) for x in style["offsets"].split(",")]
            if not all(0 <= x < style["spacing"] for x in values) or len(values) > 40:
                raise ValueError("Use comma-separated offsets below the repeat pitch.")
        if k in ("Music", "Hindi") and style["spacing"] <= 8:
            raise ValueError("Set a pitch above 8 mm.")
        for key in ("colour", "accent"):
            s = style[key]
            if not QColor(s).isValid():
                if (
                    not s.startswith("cmyk ")
                    or len(s.split()) != 5
                    or not all(0 <= float(v) <= 100 for v in s.split()[1:])
                ):
                    raise ValueError("Use a hex colour or cmyk 0 0 0 100.")
        if (
            k in GROUPS
            and style["spacing"] <= (GROUPS[k] - 1) * style["gap"] + style["weight"]
        ):
            raise ValueError(
                "Increase the group pitch to leave space after the last line."
            )
        if k == "Graph" and style["spacing"] / style["divisions"] <= max(
            style["weight"], style["minorWeight"]
        ):
            raise ValueError("Make the graph cells larger than the stroke width.")
        return style

    def preview(self):
        if self.updating:
            return
        try:
            style = self.values()
        except ValueError as e:
            self.note.setText(str(e))
            self.image.clear()
            return
        k = style["kind"]
        self.note.setText(
            f'Minor square  {style["spacing"]/style["divisions"]:g} mm'
            if k == "Graph"
            else ""
        )
        im = QImage(840, 360, QImage.Format_RGB32)
        im.fill(Qt.white)
        p = QPainter(im)
        p.setRenderHint(QPainter.Antialiasing)
        scale = min(1, 340 / (style["spacing"] * S * 2))
        p.translate(8, 8)
        p.scale(scale, scale)
        Paint({"config": {}}, {}).ruling(p, style, 824 / scale, 344 / scale)
        p.end()
        self.image.setPixmap(
            QPixmap.fromImage(im).scaledToHeight(180, Qt.SmoothTransformation)
        )


class SectionPanel(QWidget):
    def __init__(self, main, counts=None, units=None):
        super().__init__()
        self.main = main
        self.counts = {}
        self.units = {}
        f = QFormLayout(self)
        f.addRow(QLabel("Front fly     4 fixed pages"))
        for s in AUX:
            if s == "Back matter":
                self.body = QLabel()
                f.addRow("Main", self.body)
            self.counts[s] = num((counts or {}).get(s, 0), 0, 10000, 0)
            self.units[s] = combo(["4", "8"], str((units or {}).get(s, 4)))
            f.addRow(
                s, row(self.counts[s], QLabel("pages in groups of"), self.units[s])
            )
        f.addRow(QLabel("Back fly     4 fixed pages"))
        self.summary = QLabel()
        self.summary.setStyleSheet("background:#e0efed;color:#155854;padding:12px;")
        f.addRow(self.summary)
        help = QLabel(
            "Enter zero to omit an optional section. Counts round up independently. Fly pages and blank padding are editable. Main numbering starts at 1."
        )
        help.setWordWrap(True)
        f.addRow(help)
        for s in AUX:
            self.counts[s].valueChanged.connect(self.refresh)
            self.units[s].currentIndexChanged.connect(self.refresh)
        self.refresh()

    def values(self):
        return (
            {s: self.counts[s].value() for s in AUX},
            {s: int(self.units[s].currentText()) for s in AUX},
        )

    def refresh(self):
        counts, units = self.values()
        n, dated = self.main()
        if dated and not n:
            self.body.setText("Check the Dates tab")
            self.summary.setText("Correct the dates to calculate interior pages.")
            return
        total = rounded(n, 16)
        self.body.setText(f"{n} → {total} pages   ({total//16} × 16)")
        a, b = [rounded(counts[s], units[s]) for s in AUX]
        extra = total - n
        msg = (
            f"{extra} extra template pages"
            if not dated
            else f"{extra} automatic blanks"
        )
        self.summary.setText(
            f"4 + {a} + {total} + {b} + 4 = {total+a+b+8} interior pages\nMain section • {msg}     /     Cover separate"
        )
