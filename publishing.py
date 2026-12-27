from contextlib import closing

"""Interactive page and object tools."""

from setup_dialog import *
import uuid, io, math


def append(s, o):
    s.page["items"].append(o)
    s.change([len(s.arts)])


def selected(s, kind=None):
    a = s.selected()
    if len(a) != 1 or a[0].o["locked"] or kind and a[0].o["kind"] != kind:
        raise ValueError("Select one unlocked " + (kind or "object") + " first.")
    return a[0].o


def code(s, qr):
    value, ok = QInputDialog.getText(s, "QR code" if qr else "Code 128", "Content")
    if not ok or not value:
        return
    if qr:
        import qrcode

        gen = qrcode.QRCode(border=4)
        gen.add_data(value)
        data = ["".join("1" if v else "0" for v in line) for line in gen.get_matrix()]
    else:
        import barcode

        data = ["0" * 10 + barcode.get("code128", value).build()[0] + "0" * 10]
    append(
        s,
        box(
            "Code",
            12,
            12,
            35 if qr else max(50, len(data[0]) * 0.3),
            35 if qr else 19,
            data=data,
            value=value,
            colour="cmyk 0 0 0 100",
        ),
    )


def import_art(s):
    path = QFileDialog.getOpenFileName(
        s, "Place SVG or PDF", "", "Artwork (*.svg *.pdf)"
    )[0]
    if not path:
        return
    c = s.doc["config"]
    m = c["margin"]
    w, h = c["w"] - 2 * m - c["gutter"], c["h"] - 2 * m
    if path.lower().endswith(".svg"):
        from PySide6.QtSvg import QSvgRenderer

        data = Path(path).read_bytes()
        renderer = QSvgRenderer(data)
        if not renderer.isValid():
            raise ValueError("Invalid SVG.")
        key = uuid.uuid4().hex
        sz = renderer.defaultSize()
        factor = min(w / sz.width(), h / sz.height())
        s.assets[key] = data
        append(s, box("SVG", m, m, sz.width() * factor, sz.height() * factor, key=key))
        return
    import pypdfium2 as pdfium

    with closing(pdfium.PdfDocument(path)) as pdf:
        n = len(pdf)
        seq = s.seq[s.n - 1 :]
        limit = next(
            (i for i, p in enumerate(seq) if p.get("section") != s.page.get("section")),
            len(seq),
        )
        count, ok = QInputDialog.getInt(
            s,
            "PDF placement",
            f"First pages of PDF to place at 300 dpi, starting here ({n} in file, {limit} slots)",
            min(n, limit),
            1,
            min(n, limit),
        )
        if not ok:
            return
        staged = []
        for i in range(count):
            with closing(pdf[i]) as src:
                a, b = src.get_size()
                factor = min(w / a, h / b)
                scale = 300 / 25.4 * factor
                if a * b * scale**2 > 120_000_000:
                    raise ValueError("PDF placement too large. Reduce page size.")
                with io.BytesIO() as stream, closing(src.render(scale=scale)) as bitmap:
                    bitmap.to_pil().save(stream, format="PNG")
                    staged.append((stream.getvalue(), a * factor, b * factor))
    for target, (data, u, v) in zip(seq, staged):
        key = uuid.uuid4().hex
        s.assets[key] = data
        target["items"].append(box("Image", m, m, u, v, key=key, crop=[0, 0, 100, 100]))
        if target.pop("padding", False):
            target["name"] = "Placed PDF"
    s.pages(s.n - 1)
    s.commit()


def cells(s):
    edit = next(
        (a.o for a in s.selected() if a.o["kind"] == "Cells" and not a.o["locked"]),
        None,
    )
    dialog = QDialog(s)
    dialog.resize(620, 450)
    layout = QVBoxLayout(dialog)
    t = QTableWidget(edit["rows"] if edit else 6, edit["cols"] if edit else 4)
    spans = copy.deepcopy(edit["spans"] if edit else [])
    for i, j, rows, cols in spans:
        t.setSpan(i, j, rows, cols)
    if edit:
        for i, line in enumerate(edit["values"]):
            for j, v in enumerate(line):
                t.setItem(i, j, QTableWidgetItem(v))
    layout.addWidget(t)

    def merge():
        if len(t.selectedRanges()) != 1:
            return
        r = t.selectedRanges()[0]
        i, j, n, m = r.topRow(), r.leftColumn(), r.rowCount(), r.columnCount()
        if m * n == 1:
            return
        if any(
            x < i + n and y < j + m and x + a > i and y + b > j for x, y, a, b in spans
        ):
            return
        t.setSpan(i, j, n, m)
        spans.append([i, j, n, m])

    def reset():
        t.clearSpans()
        spans.clear()

    def apply():
        data = dict(
            rows=t.rowCount(),
            cols=t.columnCount(),
            spans=spans,
            values=[
                [
                    (t.item(i, j).text() if t.item(i, j) else "")
                    for j in range(t.columnCount())
                ]
                for i in range(t.rowCount())
            ],
        )
        if edit:
            edit.update(data)
            s.change()
        else:
            append(
                s,
                box(
                    "Cells",
                    12,
                    12,
                    min(s.doc["config"]["w"] - 30, 120),
                    60,
                    weight=0.2,
                    colour=INK,
                    **data,
                ),
            )
        dialog.accept()

    layout.addWidget(
        row(
            button("+ Row", lambda: t.insertRow(t.rowCount())),
            button("+ Column", lambda: t.insertColumn(t.columnCount())),
            button("Merge", merge),
            button("Unmerge all", reset),
            button("Apply", apply),
        )
    )
    dialog.exec()


def draw_special(p, o, w, h, paint):
    k = o["kind"]
    if k == "SVG":
        from PySide6.QtSvg import QSvgRenderer

        QSvgRenderer(paint.assets[o["key"]]).render(p, QRectF(0, 0, w, h))
    if k == "Code":
        data = o["data"]
        x = w / len(data[0])
        y = h / len(data)
        if len(data) > 1:
            x = y = min(x, y)
        p.fillRect(QRectF(0, 0, w, h), QColor("white"))
        p.setRenderHint(QPainter.Antialiasing, False)
        for i, line in enumerate(data):
            for j, value in enumerate(line):
                if value == "1":
                    p.fillRect(QRectF(j * x, i * y, x, y), paint.col(o["colour"]))
    if k == "Cells":
        u, v = w / o["cols"], h / o["rows"]
        hidden = set()
        spans = {}
        for a, b, n, m in o["spans"]:
            spans[a, b] = (n, m)
            hidden.update(
                (i, j)
                for i in range(a, a + n)
                for j in range(b, b + m)
                if (i, j) != (a, b)
            )
        for i, line in enumerate(o["values"]):
            for j, value in enumerate(line):
                if (i, j) in hidden:
                    continue
                n, m = spans.get((i, j), (1, 1))
                r = QRectF(j * u, i * v, m * u, n * v)
                p.drawRect(r)
                f = font(text("", 0, 0, 1, 1, 9))
                p.setFont(f)
                p.drawText(
                    r.adjusted(6, 1, -6, -1),
                    int(Qt.AlignVCenter) | int(Qt.TextWordWrap),
                    value,
                )


def all_pages(d):
    return [d["master"], *d.get("masters", {}).values(), *d["pages"], *d["covers"]]


def replace(s):
    find, ok = QInputDialog.getText(s, "Search document", "Find exact text")
    if not ok or not find:
        return
    targets = [
        o
        for page in all_pages(s.doc)
        for o in page["items"]
        if find in o.get("text", "") and not o["locked"]
    ]
    val, ok = QInputDialog.getText(
        s, "Replace all", f"{len(targets)} unlocked frames • replace with"
    )
    if ok:
        for o in targets:
            o["text"] = o["text"].replace(find, val)
        s.pages(s.n - 1)
        s.commit()


def master(s):
    masters = s.doc.setdefault("masters", {})
    choice, ok = QInputDialog.getItem(
        s,
        "Master pages",
        "Action",
        [
            "Duplicate current master",
            "Assign to left pages",
            "Assign to right pages",
            "Assign to this page",
        ],
        0,
        False,
    )
    if not ok:
        return
    if choice.startswith("Duplicate"):
        name, ok = QInputDialog.getText(s, "Master", "Unique name")
        if not ok or not name or name in masters or name == "Default":
            return
        p = copy.deepcopy(
            s.page if s.mode.currentIndex() == 2 else master_for(s.doc, s.page)
        )
        p["name"] = name
        masters[name] = p
        s.mode.setCurrentIndex(2)
        s.pages(len(masters))
    else:
        name, ok = QInputDialog.getItem(
            s, "Master", "Design", ["Default", *masters], 0, False
        )
        if not ok:
            return
        if "this" in choice:
            if s.page.get("section") != "Main":
                raise ValueError("Select a main page.")
            s.page["masterName"] = name
        else:
            s.doc.setdefault("sides", {})[
                "left" if "left" in choice else "right"
            ] = name
        s.pages(s.n - 1)
    s.commit()


def style(s):
    o = selected(s)
    styles = s.doc.setdefault("styles", {})
    choice, ok = QInputDialog.getItem(
        s,
        "Styles",
        "Action",
        [
            "Save object style",
            "Save character style",
            "Save paragraph style",
            "Apply saved style",
        ],
        0,
        False,
    )
    if not ok:
        return
    if choice.startswith("Apply"):
        if not styles:
            raise ValueError("Save a style first.")
        name, ok = QInputDialog.getItem(s, "Styles", "Select", list(styles), 0, False)
        if not ok:
            return
        if styles[name]["kind"] != o["kind"]:
            raise ValueError("Choose a matching object type.")
        o.update(styles[name])
    else:
        name, ok = QInputDialog.getText(s, "Styles", "Style name")
        if not ok or not name:
            return
        keys = "kind colour weight opacity gradient shadow"
        if "character" in choice or "paragraph" in choice:
            if o["kind"] != "Text":
                raise ValueError("Select text first.")
            keys = "kind colour font size bold italic tracking caps underline kerning"
            if "paragraph" in choice:
                keys += " align wordSpace"
        styles[name] = {k: o[k] for k in keys.split() if k in o}
    s.change()


def flow(s):
    frames = sorted(
        [a.o for a in s.selected() if a.o["kind"] == "Text" and not a.o["locked"]],
        key=lambda o: (o["y"], o["x"]),
    )
    if len(frames) < 2:
        raise ValueError(
            "Select at least two text frames. Reading order is top to bottom, then left to right."
        )
    story, ok = QInputDialog.getMultiLineText(
        s,
        "Flow story",
        "Text across selected frames",
        " ".join(o["text"] for o in frames),
    )
    if not ok:
        return
    link = uuid.uuid4().hex
    for o in frames:
        o["link"] = link
    reflow_text(frames, story)
    s.change()


def reflow_text(frames, story):
    for o in frames[:-1]:
        fm = QFontMetricsF(font(o))
        words = story.split(" ")
        low, high = 0, len(words)
        while low < high:
            mid = (low + high + 1) // 2
            r = fm.boundingRect(rect(o), flags(o), " ".join(words[:mid]))
            if r.height() <= o["h"] * S and r.width() <= o["w"] * S:
                low = mid
            else:
                high = mid - 1
        o["text"] = " ".join(words[:low])
        story = " ".join(words[low:])
    frames[-1]["text"] = story


def effect(s):
    o = selected(s)
    choices = ["Clear effects", "Shadow", "Ellipse clip", "Gradient"]
    choice, ok = QInputDialog.getItem(s, "Object effects", "Effect", choices, 0, False)
    if not ok:
        return
    if choice == "Clear effects":
        for k in ("gradient", "shadow", "mask"):
            o.pop(k, None)
    elif choice == "Gradient":
        if o["kind"] not in ("Rectangle", "Ellipse", "Path"):
            raise ValueError("Choose a filled vector shape.")
        c = QColorDialog.getColor()
        if not c.isValid():
            return
        o["gradient"] = c.name()
    else:
        o["shadow" if choice == "Shadow" else "mask"] = True
    s.change()


def distribute(s, vertical):
    items = sorted(
        (a.o for a in s.selected() if not a.o["locked"]),
        key=lambda o: o["y" if vertical else "x"],
    )
    if len(items) < 3:
        raise ValueError("Select three or more objects.")
    key, extent = ("y", "h") if vertical else ("x", "w")
    start = items[0][key]
    gap = (
        items[-1][key] + items[-1][extent] - start - sum(o[extent] for o in items)
    ) / (len(items) - 1)
    for o in items:
        o[key] = start
        start += o[extent] + gap
    s.change()


def register(s, menu, action):
    def invoke(fn):
        try:
            fn(s)
        except Exception as e:
            QMessageBox.warning(s, "Publishing", str(e))

    for title, fn in [
        ("Master pages…", master),
        ("Find and replace…", replace),
        ("Styles…", style),
        ("Link and flow frames…", flow),
        ("Distribute horizontally", lambda a: distribute(a, False)),
        ("Distribute vertically", lambda a: distribute(a, True)),
        ("Effects…", effect),
        ("Table editor…", cells),
        ("Import SVG or PDF…", import_art),
        ("QR code…", lambda a: code(a, True)),
        ("Code 128…", lambda a: code(a, False)),
    ]:
        action(menu, title, lambda f=fn: invoke(f))


def regenerate(s):
    source = s.doc
    c = copy.deepcopy(source["config"])
    if c["kind"] not in KINDS[:6]:
        raise ValueError("Choose a dated project.")
    year, ok = QInputDialog.getInt(
        s,
        "Generate a new edition",
        "New year • reuses matching layouts and added artwork. Check changed dates and reload annual events.",
        c["year"] + 1,
        1,
        9998,
    )
    if not ok:
        return
    old = c["year"]
    if c.get("period") == "Custom":
        for key in ("start", "end"):
            d = dt.date.fromisoformat(c[key])
            y = d.year + year - old
            c[key] = d.replace(
                year=y, day=min(d.day, calendar.monthrange(y, d.month)[1])
            ).isoformat()
    c["year"] = year
    c.pop("traditional", None)
    first, last = interval(c)
    c["holidays"] = {
        k: v
        for y in range(first.year, last.year + 1)
        for k, v in festivals(y, c.get("region", "Off")).items()
    }
    path = QFileDialog.getOpenFileName(
        s, "Optional holiday / traditional date CSV • cancel to omit", "", "CSV (*.csv)"
    )[0]
    if path:
        c["holidays"].update(
            holiday_labels(
                csv.reader(io.StringIO(Path(path).read_text("utf-8-sig"))), c["langs"]
            )
        )
    d = copy.deepcopy({k: v for k, v in source.items() if k not in ("config", "pages")})
    d["config"] = c
    body = generate(c)
    carry_designs(source, body)
    d["pages"] = [
        copy.deepcopy(p) for p in source["pages"] if p["section"] != "Main"
    ] + [p for p in body["pages"] if p["section"] == "Main"]
    for p in d["covers"]:
        for o in p["items"]:
            if o.get("text") == str(old):
                o["text"] = str(year)
    rebind(d)
    s.host.create().start(d, s.assets.copy())


def carry_designs(source, body):
    """Reapply layout changes to corresponding dates, retaining fresh date text."""
    old = generate(copy.deepcopy(source["config"]))

    def key(p, year):
        if p.get("dividerKey"):
            return ("divider", int(p["dividerKey"][:4]) - year, p["dividerKey"][-2:])
        if p.get("dates") and source["config"]["kind"] == "Daily":
            return ("day", int(p["dates"][0][:4]) - year, p["dates"][0][5:])
        return ("folio", p["folio"])

    original = {
        key(p, source["config"]["year"]): p
        for p in old["pages"]
        if p["section"] == "Main"
    }
    current = {
        key(p, source["config"]["year"]): p
        for p in source["pages"]
        if p["section"] == "Main"
    }
    for pg in body["pages"]:
        if pg["section"] != "Main" or pg.get("padding"):
            continue
        prior = current.get(key(pg, body["config"]["year"]))
        base = original.get(key(pg, body["config"]["year"]))
        if not prior or not base:
            continue
        for k in ("masterName", "customGuides"):
            if k in prior:
                pg[k] = copy.deepcopy(prior[k])
        baseline = {o["templateRole"]: o for o in base["items"] if "templateRole" in o}
        target = {o["templateRole"]: o for o in pg["items"] if "templateRole" in o}
        legacy = not any("templateRole" in item for item in prior["items"])
        existing = set()
        for i, o in enumerate(prior["items"]):
            role = o.get("templateRole")
            if (
                not role
                and legacy
                and i < len(base["items"])
                and base["items"][i]["kind"] == o["kind"]
            ):
                role = base["items"][i].get("templateRole")
            if not role or role in existing:
                pg["items"].append(copy.deepcopy(o))
                continue
            existing.add(role)
            if role in target and role in baseline:
                for k, v in o.items():
                    if (
                        k not in ("text", "year", "month", "indexKey", "templateRole")
                        and baseline[role].get(k) != v
                    ):
                        target[role][k] = copy.deepcopy(v)
