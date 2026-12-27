from collections import Counter
import hashlib, io
import calendar, datetime as dt, json, zipfile, os, tempfile
from pathlib import Path
from calendar_tools import interval, groups, lunar, months, planned

ROOT = Path(__file__).resolve().parent
LABELS = json.loads((ROOT / "labels.json").read_text("utf8"))
LANG = {
    "English": "en",
    "Manipuri • Meitei Mayek": "mni-Mtei",
    "Manipuri • Bengali": "mni-Beng",
    "Hindi": "hi",
    "Bengali": "bn",
}
SIZES = {
    "A5": (148, 210),
    "A4": (210, 297),
    "A6": (105, 148),
    "B5": (176, 250),
    "B6": (125, 176),
}
RULE_NAMES = {
    "Ruled": "Single line",
    "Double": "Two lines",
    "Triple": "Three lines",
    "Four-line": "Four lines • handwriting",
    "Primary": "Handwriting • dashed middle",
    "Margin": "Single line • red margin",
    "Dashed": "Dashed lines",
    "Grid": "Square grid",
    "Graph": "Graph paper",
    "Dots": "Dot grid",
    "Music": "Music • five lines",
    "Hindi": "Devanagari handwriting",
    "Ledger": "Accounts ledger",
    "Cashbook": "Cash book",
    "Practical": "Practical • alternate blank",
    "Geometry": "Geometry squares",
    "Iso": "Isometric",
    "Log": "Logarithmic",
    "SemiLog": "Semi-log",
    "Engineering": "Engineering grid",
    "Custom": "Repeating line offsets",
}
GROUPS = {"Double": 2, "Triple": 3, "Primary": 3, "Four-line": 4}


def ruling_defaults(k):
    return dict(
        kind=k,
        rulingVersion=1,
        xPitch={"Engineering": 10.0, "Log": 40.0, "SemiLog": 40.0}.get(k, 5.0),
        xWeight=0.16,
        lineColours="",
        offsets="0,2,4,6,8" if k == "Music" else "0,2,5",
        spacing={
            "Music": 18,
            "Hindi": 12,
            "Log": 40,
            "SemiLog": 40,
            "Engineering": 10,
            "Geometry": 5,
            "Double": 10,
            "Triple": 12,
            "Primary": 14,
            "Four-line": 15,
            "Graph": 10,
            "Grid": 5,
            "Dots": 5,
        }.get(k, 7),
        gap=4 if k in ("Double", "Primary") else 3,
        weight=0.22 if k in ("Graph", "Dots") else 0.16,
        colour="#6499c4",
        accent="#d56464" if k != "Graph" else "#a1c5dd",
        divisions=10,
        minorWeight=0.09,
        marginOffset=15,
    )


KINDS = [
    "Daily",
    "Two days",
    "Weekly",
    "Week spread",
    "Monthly",
    "Annual",
    "Undated planner",
    "Appointments",
    "To-do",
    "Expenses",
    "Personal details",
    "Contacts",
    *RULE_NAMES,
    "Blank",
    "Cornell",
    "Meeting notes",
    "Corporate",
    "Habit tracker",
    "Goal planner",
    "Science record",
    "Monthly review",
    "Yearly review",
]
COVERS = ["Separate", "Wraparound", "Hardcover"]
INK = "#18394a"
ACC = "#b76039"
RULE = "#9eb3be"


def defaults():
    return dict(
        title="My journal",
        kind="Daily",
        year=dt.date.today().year + 1,
        count=80,
        w=148,
        h=210,
        margin=10,
        gutter=4,
        bleed=3,
        spacing=7,
        weight=0.16,
        colour=RULE,
        cover="Wraparound",
        spine=0,
        stock=0.10,
        boardW=151,
        boardH=216,
        hinge=7,
        turn=16,
        langs=["en"],
        labels=LABELS,
        holidays={},
        mini=True,
        numbers=True,
    )


def box(kind, x, y, w, h, **kw):
    return dict(kind=kind, x=x, y=y, w=w, h=h, angle=0, locked=False, group="", **kw)


def text(s, x, y, w, h, size=11, colour=INK, bold=False, align="Left"):
    return box(
        "Text",
        x,
        y,
        w,
        h,
        text=s,
        size=size,
        colour=colour,
        font="Noto Sans",
        bold=bold,
        align=align,
    )


def pattern(kind, x, y, w, h, c):
    if kind in RULE_NAMES:
        style = ruling_defaults(kind)
        if kind == c.get("kind") and c.get("ruling", {}).get("kind") == kind:
            style.update(c.get("ruling", {}))
            style.update(spacing=c["spacing"], weight=c["weight"], colour=c["colour"])
        elif kind == "Ruled":
            style.update(spacing=c["spacing"], weight=c["weight"], colour=c["colour"])
        style.pop("kind", None)
        return box(kind, x, y, w, h, **style)
    return box(
        kind,
        x,
        y,
        w,
        h,
        colour=c["colour"],
        spacing=c["spacing"],
        weight=c["weight"],
        cols=3,
        rows=10,
    )


def page(name, objects=None, **kw):
    return dict(name=name, items=objects or [], **kw)


def cover_geometry(c, n):
    w, h = c["w"], c["h"]
    if c["cover"] == "Separate":
        return w, h, []
    s = c["spine"] or c.get("computedSpine") or ((n + 1) // 2) * c["stock"]
    t = g = 0
    if c["cover"] == "Hardcover":
        w, h, t, g = c["boardW"], c["boardH"], c["turn"], c["hinge"]
    a = t + w + g
    return 2 * a + s, h + 2 * t, [t, t + w, a, a + s, a + s + g, a + s + g + w]


def make_covers(c, n):
    w, h, g = cover_geometry(c, n)
    b = c["bleed"]
    pages = []
    for name in (["Front", "Back"] if not g else ["Cover spread"]):
        items = [box("Rectangle", -b, -b, w + 2 * b, h + 2 * b, colour=INK)]
        items[0]["locked"] = True
        x, r = (g[4], g[5]) if g else (0, w)
        u = r - x
        if name != "Back":
            items.extend(
                [
                    text(
                        c["title"],
                        x + 0.09 * u,
                        0.31 * h,
                        0.82 * u,
                        0.23 * h,
                        min(29, u * 0.18),
                        "#ffffff",
                        True,
                        "Center",
                    ),
                    box(
                        "Rectangle",
                        x + 0.39 * u,
                        0.56 * h,
                        0.22 * u,
                        1,
                        colour="#e4aa72",
                    ),
                    text(
                        str(c["year"]) if c["kind"] in KINDS[:6] else c["kind"].upper(),
                        x + 0.1 * u,
                        0.59 * h,
                        0.8 * u,
                        0.1 * h,
                        14,
                        "#e4aa72",
                        False,
                        "Center",
                    ),
                ]
            )
        pages.append(page(name, items, w=w, h=h, guides=g))
    return pages


def spine_title(d, caption):
    cover = d["covers"][0]
    g = cover["guides"]
    obj = next((o for o in cover["items"] if o.get("spineTitle")), None)
    if not caption:
        if obj:
            cover["items"].remove(obj)
        return
    if not g:
        raise ValueError("Choose a wraparound or hardcover project.")
    thickness = g[3] - g[2]
    if thickness < 4:
        raise ValueError("Spine must be at least 4 mm wide for lettering.")
    length = (cover["h"] - 2 * g[0]) * 0.80
    height = thickness - 2
    if obj is None:
        obj = text(
            caption,
            0,
            0,
            length,
            height,
            min(16, height * 1.9),
            "#ffffff",
            True,
            "Center",
        )
        obj.update(spineTitle=True, autoFit=True, angle=90, layerName="Spine title")
        cover["items"].append(obj)
    obj.update(
        text=caption,
        w=length,
        h=height,
        x=(g[2] + g[3] - length) / 2,
        y=(cover["h"] - height) / 2,
    )


def numerals(value, c):
    zero = {"Meitei Mayek": "꯰", "Bengali": "০", "Devanagari": "०"}.get(c.get("digits"))
    return (
        str(value)
        if not zero
        else str(value).translate(
            str.maketrans("0123456789", "".join(chr(ord(zero) + i) for i in range(10)))
        )
    )


def generate_content(c):
    k, y = c["kind"], c["year"]
    m = c["margin"]
    w, h = c["w"] - 2 * m - c["gutter"], c["h"] - 2 * m
    if min(w, h) < 48 or c["spacing"] <= 0:
        raise ValueError(
            "Increase trim size or reduce margins. Keep at least 48 mm of usable width and height."
        )
    pages = []
    labels = lambda i: " / ".join(c["labels"][lang][i] for lang in c["langs"])

    def add(name, objects):
        pages.append(page(name, objects))

    def lines(a, b, kind="Ruled"):
        return pattern(kind, m, m + a, w, b - a, c)

    def heading(s):
        return text(s, m, m, w, 12, min(17, w * 0.14), INK, True)

    def month(x, z, width, height, i):
        return box("Calendar", x, z, width, height, month=i, colour=INK)

    index_entries = []
    if k == "Week spread":
        add(
            "Title",
            [heading(c["title"]), text(str(y), m, m + 15, w, 15, 22, ACC, True)],
        )
    if k in KINDS[:4]:
        if c.get("dividers") and k == "Daily":
            add("Contents", [heading("Contents")])
        previous = None
        for week, step in groups(c):
            if (
                k == "Daily"
                and c.get("dividers")
                and previous != (week[0].year, week[0].month)
            ):
                d = week[0]
                previous = (d.year, d.month)
                title = labels(d.month - 1) + " " + str(d.year)
                index_entries.append((title, len(pages) + 1))
                add(
                    title,
                    [
                        box(
                            "Rectangle",
                            m,
                            m,
                            w,
                            h - 8,
                            colour=[INK, ACC, "#155f56", "#583d71"][d.month % 4],
                        ),
                        text(
                            title,
                            m + 4,
                            m + h * 0.3,
                            w - 8,
                            h * 0.25,
                            17,
                            "#ffffff",
                            True,
                            "Center",
                        ),
                    ],
                )
                pages[-1]["dividerKey"] = d.strftime("%Y-%m")
            parts = [week[:4], week[4:]] if k == "Week spread" else [week]
            for idx, part in enumerate(parts):
                a = []
                slots = 4 - idx if k == "Week spread" else step
                height = (h - 8) / slots
                for i, d in enumerate(part):
                    if not d:
                        continue
                    first_item = len(a)
                    top = i * height
                    holiday = c["holidays"].get(d.isoformat(), "")
                    local = c.get("traditional", {}).get(d.isoformat())
                    if local:
                        holiday = " / ".join(filter(None, [local, holiday]))
                    label = (
                        f"{d.day:02}  "
                        + labels(d.month - 1)
                        + "   "
                        + labels(12 + d.weekday())
                    )
                    if step < 7:
                        mini = c["mini"] and step == 1 and w >= 100 and h >= 115
                        u = w * (0.50 if c.get("adjacent") else 0.65) if mini else w
                        a.extend(
                            [
                                text(f"{d.day:02}", m, m + top, u, 15, 28, ACC, True),
                                text(
                                    labels(d.month - 1) + "  " + str(d.year),
                                    m,
                                    m + top + 15,
                                    u,
                                    9,
                                    12,
                                    INK,
                                    True,
                                ),
                                text(
                                    labels(12 + d.weekday()), m, m + top + 24, u, 8, 10
                                ),
                            ]
                        )
                        if mini:
                            if c.get("adjacent"):
                                for j, delta in enumerate([-1, 1]):
                                    yy, mm = divmod(
                                        d.year * 12 + d.month - 1 + delta, 12
                                    )
                                    if 1 <= yy <= 9999:
                                        a.append(
                                            dict(
                                                month(
                                                    m + w * (0.51 + j * 0.25),
                                                    m + top,
                                                    w * 0.24,
                                                    30,
                                                    mm + 1,
                                                ),
                                                year=yy,
                                            )
                                        )
                            else:
                                a.append(
                                    dict(
                                        month(
                                            m + w * 0.67, m + top, w * 0.33, 31, d.month
                                        ),
                                        year=d.year,
                                    )
                                )
                        start = 33
                        if c.get("moon"):
                            a.append(text(lunar(d), m, m + top + start, w, 6, 8, INK))
                            start += 6
                    else:
                        a.append(text(label, m, m + top, w, 7, 9, INK, True))
                        start = 7
                    if holiday:
                        a.append(text(holiday, m, m + top + start, w, 5, 8, ACC))
                        start += 5
                    if height > start + 2:
                        if holiday and c.get("holidaySpace"):
                            a.append(
                                box(
                                    "Border",
                                    m,
                                    m + top + start,
                                    w,
                                    height - start - 2,
                                    colour=ACC,
                                    weight=0.18,
                                )
                            )
                        elif c.get("minutes", 0) and step == 1:
                            times = list(
                                range(
                                    c.get("fromHour", 8) * 60,
                                    c.get("untilHour", 18) * 60,
                                    int(c["minutes"]),
                                )
                            )
                            if not times:
                                raise ValueError("End hour must be after start hour.")
                            pitch = (height - start - 2) / len(times)
                            if pitch < 3:
                                raise ValueError(
                                    "Increase appointment interval or trim height."
                                )
                            for z, minute in enumerate(times):
                                yy = m + top + start + z * pitch
                                a.append(
                                    text(
                                        f"{minute//60:02}:{minute%60:02}",
                                        m,
                                        yy,
                                        15,
                                        pitch,
                                        min(8, pitch * 1.7),
                                    )
                                )
                                a.append(
                                    box(
                                        "Line",
                                        m + 16,
                                        yy + pitch - 0.5,
                                        w - 16,
                                        1,
                                        colour=c["colour"],
                                        weight=c["weight"],
                                    )
                                )
                        else:
                            a.append(lines(top + start, top + height - 2))
                    if c.get("highlight") and (holiday or d.weekday() == 6):
                        a[first_item]["colour"] = "#b0313b"
                add(
                    next((d.isoformat() for d in part if d), "Notes"),
                    a or [lines(0, h - 8)],
                )
                pages[-1]["dates"] = [day.isoformat() for day in part if day]
            if k == "Week spread":
                pages[-2]["spreadSide"] = "left"
                pages[-1]["spreadSide"] = "right"
        for j, (label, num) in enumerate(index_entries):
            pitch = (h - 23) / len(index_entries)
            pages[0]["items"].append(
                text(
                    f"{label}    {num}",
                    m,
                    m + 13 + j * pitch,
                    w,
                    pitch,
                    min(11, pitch * 1.5),
                )
            )
            pages[0]["items"][-1]["indexKey"] = pages[num - 1]["dividerKey"]
    elif k == "Monthly":
        for yr, i in months(c):
            add(
                labels(i) + " " + str(yr), [dict(month(m, m, w, h - 8, i + 1), year=yr)]
            )
    elif k == "Annual":
        pairs = months(c)
        for start in range(0, len(pairs), 12):
            span = pairs[start : start + 12]
            title = (
                str(span[0][0])
                if span[-1][0] == span[0][0]
                else f"{span[0][0]}–{span[-1][0]}"
            )
            add(
                title,
                [heading(title)]
                + [
                    dict(
                        month(
                            m + i % 3 * w / 3,
                            m + 16 + i // 3 * (h - 24) / 4,
                            w / 3 - 2,
                            (h - 24) / 4 - 2,
                            mo + 1,
                        ),
                        year=yr,
                    )
                    for i, (yr, mo) in enumerate(span)
                ],
            )
    else:
        for j in range(c["count"]):
            if k == "Blank":
                a = []
            elif k in RULE_NAMES:
                top = 22 if c.get("school") else 0
                a = [] if k == "Practical" and j % 2 == 1 else [lines(top, h - 8, k)]
                if top:
                    a.extend(
                        [
                            text(c["school"], m, m, w, 9, 12, INK, True),
                            text(
                                "Student __________   Date ________   Page {page}",
                                m,
                                m + 9,
                                w,
                                6,
                                8,
                            ),
                            text("Teacher ___________________", m, m + 15, w, 6, 8),
                        ]
                    )
                if k in ("Ledger", "Cashbook"):
                    fields = (
                        ["Date", "Particulars", "Folio", "Debit", "Credit", "Balance"]
                        if k == "Ledger"
                        else ["Date", "Description", "Receipts", "Payments"]
                    )
                    for i, label in enumerate(fields):
                        a.append(
                            text(
                                label,
                                m + i * w / len(fields),
                                m + top,
                                w / len(fields),
                                c["spacing"],
                                7,
                                INK,
                                True,
                                "Center",
                            )
                        )
            elif k == "Habit tracker":
                a = [heading(k)]
                for ix, (begin, count) in enumerate([(1, 16), (17, 15)]):
                    y = m + 15 + ix * (h - 24) / 2
                    col = w / 20
                    a.append(
                        box(
                            "Table",
                            m + 4 * col,
                            y,
                            col * count,
                            (h - 30) / 2,
                            spacing=7,
                            rows=10,
                            cols=count,
                            colour=RULE,
                            weight=0.15,
                        )
                    )
                    for z in range(count):
                        a.append(
                            dict(
                                text(
                                    str(begin + z),
                                    m + (4 + z) * col,
                                    y,
                                    col,
                                    (h - 30) / 20,
                                    8,
                                    ACC,
                                    True,
                                    "Center",
                                ),
                                autoFit=True,
                            )
                        )
                    for z in range(1, 10):
                        a.append(
                            box(
                                "Line",
                                m,
                                y + (z + 1) * (h - 30) / 20 - 0.5,
                                4 * col,
                                1,
                                weight=0.15,
                                colour=RULE,
                            )
                        )
            elif k in (
                "Science record",
                "Goal planner",
                "Monthly review",
                "Yearly review",
            ):
                headings = {
                    "Science record": [
                        "Experiment and date",
                        "Aim and apparatus",
                        "Observations",
                        "Result and signature",
                    ],
                    "Goal planner": [
                        "Goal and deadline",
                        "Milestones",
                        "Next actions",
                        "Progress",
                    ],
                    "Monthly review": [
                        "Month and priorities",
                        "Highlights",
                        "Lessons",
                        "Next month",
                    ],
                    "Yearly review": [
                        "Year and intentions",
                        "Achievements",
                        "Challenges",
                        "Plans for next year",
                    ],
                }[k]
                a = [heading(k)]
                for i, name in enumerate(headings):
                    z = 14 + i * (h - 22) / 4
                    a.append(
                        dict(text(name, m, m + z, w, 5, 10, ACC, True), autoFit=True)
                    )
                    if (h - 22) / 4 > 6:
                        a.append(lines(z + 6, z + (h - 22) / 4))
            elif k == "Cornell":
                a = [
                    lines(0, h - 8),
                    box("Rectangle", m + w * 0.28, m, 0.3, h - 8, colour=ACC),
                    box("Rectangle", m, m + h * 0.76, w, 0.3, colour=ACC),
                ]
            elif k in ["Expenses", "Contacts", "Appointments"]:
                fields = {
                    "Expenses": ["Date", "Details", "In", "Out"],
                    "Contacts": ["Name", "Phone", "Email"],
                    "Appointments": ["Time", "Appointment"],
                }[k]
                t = lines(15, h - 8, "Table")
                t.update(cols=len(fields), rows=max(2, int((h - 23) / c["spacing"])))
                u = w / len(fields)
                a = [heading(k), t] + [
                    text(
                        v,
                        m + u * i + 1,
                        m + 15,
                        u - 2,
                        (h - 23) / t["rows"],
                        8,
                        ACC,
                        True,
                    )
                    for i, v in enumerate(fields)
                ]
            elif k == "Personal details":
                a = [heading(k)]
                for i, s in enumerate(
                    ["Name", "Address", "Phone", "Email", "Emergency contact"]
                ):
                    z = 14 + i * (h - 22) / 5
                    a.extend(
                        [
                            text(s, m, m + z, w, 6, 9, ACC),
                            lines(z + 6, z + (h - 22) / 5),
                        ]
                    )
            else:
                a = [heading(c["title"] if k == "Corporate" else k), lines(22, h - 8)]
                if k == "To-do":
                    a[1].update(x=m + 6, w=w - 6)
                    for i in range(int((h - 30) / c["spacing"])):
                        a.append(
                            box(
                                "Border",
                                m,
                                m + 23 + i * c["spacing"],
                                3,
                                3,
                                colour=ACC,
                                weight=0.25,
                            )
                        )
                else:
                    a.append(
                        text("Date    __________________", m, m + 12, w, 8, 9, ACC)
                    )
            add(k, a)
    if k in KINDS[:6]:
        for pg in pages:
            roles = {}
            for obj in pg["items"]:
                kind = obj["kind"]
                roles[kind] = roles.get(kind, 0) + 1
                obj["templateRole"] = kind + str(roles[kind])
                if obj["kind"] == "Text":
                    obj["dateLabel"] = True
                    if len(c["langs"]) > 1:
                        obj["autoFit"] = True
    if k == "Week spread":
        add("Notes", [lines(0, h - 8)])
    master = page(
        "Master",
        (
            [text("{page}", m, c["h"] - m - 6, w, 6, 9, INK, False, "Center")]
            if c["numbers"]
            else []
        ),
    )
    return dict(
        version=1,
        config=c,
        master=master,
        pages=pages,
        covers=make_covers(c, len(pages)),
    )


def design_only(d):
    """Import geometry from a legacy file and flag it for Save As."""
    c = d["config"]
    converted = "job" in d or "commercial" in d or "stocks" in c
    d.pop("commercial", None)
    if "job" in d:
        previous = d.pop("job")
        keys = "maximum sw sh edge grip side gap mill creep method bindingMethod grain".split()
        d.setdefault("layout", {k: previous[k] for k in keys if k in previous})
    if "stocks" in c:
        c["calipers"] = {
            k: v["caliper"]
            for k, v in c.pop("stocks").items()
            if k in SECTIONS and "caliper" in v
        }
    return converted


def snapshot(path):
    raw = Path(path).read_bytes()
    return (*load(io.BytesIO(raw)), hashlib.sha256(raw).digest())


def fingerprint(path):
    try:
        with open(path, "rb") as src:
            digest = hashlib.sha256()
            for chunk in iter(lambda: src.read(1048576), b""):
                digest.update(chunk)
            return digest.digest()
    except FileNotFoundError:
        return None


def save(path, doc, assets, *, expected=...):
    with tempfile.NamedTemporaryFile(dir=Path(path).parent, delete=False) as f:
        tmp = f.name
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("project.json", json.dumps(doc, ensure_ascii=False))
            for key, data in assets.items():
                # Avoid deflating already compressed artwork on every autosave.
                stored = data.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff"))
                z.writestr(
                    "assets/" + key,
                    data,
                    compress_type=(
                        zipfile.ZIP_STORED if stored else zipfile.ZIP_DEFLATED
                    ),
                )
        if expected is not ...:
            revision = fingerprint(tmp)
            if fingerprint(path) != expected:
                raise RuntimeError(
                    "The file changed during saving. Your edits are still open. Save again to review the conflict."
                )
        os.replace(tmp, path)
        if expected is not ...:
            return revision
    finally:
        Path(tmp).unlink(missing_ok=True)


def load(path):
    with zipfile.ZipFile(path) as z:
        d = json.loads(z.read("project.json"))
        if d["version"] != 1 or not d["pages"]:
            raise ValueError("Unsupported project")
        return d, {n[7:]: z.read(n) for n in z.namelist() if n.startswith("assets/")}


SECTIONS = ("Front fly", "Preface", "Main", "Back matter", "Back fly")
FLIES = (SECTIONS[0], SECTIONS[-1])
AUX = ("Preface", "Back matter")


def rounded(n, unit):
    return ((n + unit - 1) // unit) * unit


def content_count(kind, year, count):
    days = 365 + calendar.isleap(year)
    weeks = rounded(days + dt.date(year, 1, 1).weekday(), 7) // 7
    return dict(
        zip(KINDS[:6], [days, (days + 1) // 2, weeks, 2 * weeks + 2, 12, 1])
    ).get(kind, count)


def section_counts(d):
    counts = Counter(p.get("section", "Main") for p in d["pages"])
    return {s: counts[s] for s in SECTIONS}


def section_summary(d):
    counts = section_counts(d)
    pads = sum(bool(p.get("padding")) for p in d["pages"])
    return (
        "   +   ".join(f"{s} {counts[s]}" for s in SECTIONS)
        + f"\n{len(d['pages'])} interior pages   •   {pads} automatic blanks   •   cover separate"
    )


def main_start(d):
    return next(
        i for i, p in enumerate(d["pages"]) if p.get("section", "Main") == "Main"
    )


def uses_master(p):
    return p.get("section", "Main") == "Main" and not p.get("padding")


def validate_sections(d):
    counts = section_counts(d)
    if any(counts[s] != 4 for s in FLIES) or not counts["Main"] or counts["Main"] % 16:
        raise ValueError(
            "Each fly needs four pages and the main section needs full groups of 16."
        )
    for s in AUX:
        unit = d["units"][s]
        if unit not in (4, 8) or counts[s] % unit:
            raise ValueError(f"Invalid {s} section size.")
    if [p.get("section") for p in d["pages"]] != [
        s for s in SECTIONS for _ in range(counts[s])
    ]:
        raise ValueError("Check section order.")


def upgrade_diary(d):
    """Recover generated date and contents metadata only for matching legacy pages."""
    c = d["config"]
    if c["kind"] not in KINDS[:4] or any("dates" in p for p in d["pages"]):
        return False
    try:
        template = generate_content(c)
    except (ValueError, KeyError, OverflowError):
        return False
    mapping = {p["name"]: p for p in template["pages"]}
    changed = False
    for pg in d["pages"]:
        if pg.get("section") != "Main":
            continue
        original = mapping.get(pg["name"])
        if not original:
            continue
        for key in ("dates", "dividerKey", "spreadSide"):
            if key in original:
                pg[key] = original[key]
                changed = True
        if pg["name"] == "Contents":
            for obj in pg["items"]:
                for item in original["items"]:
                    if "indexKey" in item and obj.get("text", "").startswith(
                        item["text"].rsplit("    ", 1)[0] + "    "
                    ):
                        obj["indexKey"] = item["indexKey"]
    if changed:
        refresh_index(d)
    return changed


def refresh_index(d):
    import re

    refs = {p["dividerKey"]: p["folio"] for p in d["pages"] if p.get("dividerKey")}
    for p in d["pages"]:
        for o in p["items"]:
            if "indexKey" in o:
                number = str(refs.get(o["indexKey"], "—"))
                o["text"] = re.sub(r"(?:[0-9]+|—)$", number, o["text"])


def calendar_checks(d):
    c = d["config"]
    pages = [p for p in d["pages"] if p.get("section") == "Main"]
    if c["kind"] not in KINDS[:4]:
        return
    if not any("dates" in p for p in pages):
        yield "Legacy diary • verify dates and contents manually"
        return

    first, last = interval(c)
    expected = {
        (first + dt.timedelta(days=i)).isoformat()
        for i in range((last - first).days + 1)
    }
    seq = [x for p in pages for x in p.get("dates", [])]
    counts = Counter(seq)
    for title, values in [
        ("Missing", expected - counts.keys()),
        ("Duplicate", [x for x in counts if counts[x] > 1]),
        ("Outside range", counts.keys() - expected),
    ]:
        if values:
            yield f"{title} diary dates ({len(values)}) • " + ", ".join(
                sorted(values)[:8]
            )
    if seq != sorted(seq):
        yield "Diary pages out of chronological order"
    dividers = Counter(p["dividerKey"] for p in pages if p.get("dividerKey"))
    for p in pages:
        side = p.get("spreadSide")
        if side and (side == "left") != (p["folio"] % 2 == 0):
            yield f"Week spread misplaced • {p['folio']}"
        for o in p["items"]:
            if "indexKey" in o and dividers[o["indexKey"]] != 1:
                yield "Missing or duplicate divider • " + o["indexKey"]


def rebind(d, requested=None):
    # Only empty, automatically added tail pages are expendable.
    groups = {s: [] for s in SECTIONS}
    for p in d["pages"]:
        groups[p.get("section", "Main")].append(p)
    units = d.setdefault("units", {s: 4 for s in AUX})
    result = []
    for s, group in groups.items():
        while group and group[-1].get("padding") and not group[-1]["items"]:
            group.pop()
        for p in group:
            if p.pop("padding", False) and p["name"] == "Padding":
                p["name"] = "Notes"
        if s in FLIES:
            if len(group) > 4:
                raise ValueError("Fly sections have exactly four pages each.")
            target = 4
        elif s == "Main":
            target = rounded(max(1, len(group)), 16)
        else:
            unit = units[s]
            if unit not in (4, 8):
                raise ValueError("Choose groups of 4 or 8.")
            if requested is not None:
                n = requested[s]
                if any(p["items"] for p in group[n:]):
                    raise ValueError(
                        f"Move artwork off the last {s} pages before reducing this section."
                    )
                group = group[:n]
                group.extend(page(s) for _ in range(n - len(group)))
            target = rounded(len(group), unit)
        for _ in range(target - len(group)):
            group.append(page(s) if s in FLIES else page("Padding", padding=True))
        for i, p in enumerate(group, 1):
            p.update(section=s, folio=i)
        result.extend(group)
    d["pages"][:] = result
    validate_sections(d)
    refresh_index(d)
    c = d["config"]
    if c.get("calipers"):
        c["computedSpine"] = round(
            sum(
                count / 2 * c["calipers"].get(s, c["stock"])
                for s, count in section_counts(d).items()
            ),
            4,
        )
    cover = d["covers"][0]
    w, h, g = cover_geometry(c, len(result))
    delta = w - cover["w"]
    if delta:
        for o in cover["items"]:
            if o["x"] >= cover["w"] / 2:
                o["x"] += delta
            elif o["w"] >= cover["w"]:
                o["w"] += delta
        cover.update(w=w, guides=g)
        for o in cover["items"]:
            if o.get("spineTitle"):
                if g and g[3] - g[2] >= 4:
                    if o.pop("narrowSpine", False):
                        o.pop("hidden", None)
                    spine_title(d, o["text"])
                elif not o.get("hidden"):
                    o.update(hidden=True, narrowSpine=True)


def generate(c, requested=None, units=None):
    c = dict(c)
    if c["kind"] not in KINDS[:6]:
        c["count"] = rounded(c["count"], 16)
    d = generate_content(c)
    if units:
        d["units"] = units.copy()
    rebind(d, requested)
    decorate(d, c.get("theme"))
    return d


THEMES = {
    "Terraces": ("Science record", "153c3f", "ffdb92", "649f8a", "ridge"),
    "Sun dial": ("Yearly review", "452438", "f5cc89", "af625c", "rays"),
    "River silk": ("Monthly review", "102b4c", "edf2dc", "5496af", "waves"),
    "Inlay": ("Goal planner", "362343", "ffd8a1", "b67799", "diamond"),
    "Forest": ("Habit tracker", "122e29", "e8d9a4", "569580", "forest"),
    "Atlas": ("Four-line", "302a56", "ffd29e", "938bca", "atlas"),
    "Meridian": ("Daily", "142d42", "edb46b", "38758a", "orbit"),
    "Tea garden": ("Weekly", "103b34", "d5de94", "397962", "leaf"),
    "Afterglow": ("Week spread", "51213e", "ffbb83", "dc606c", "horizon"),
    "Fieldwork": ("Grid", "173959", "98d5ef", "3972ac", "mesh"),
    "Lotus": ("Undated planner", "732d48", "ffd3b9", "de8c8f", "leaf"),
    "Lagoon": ("Dots", "074b5b", "f1da8a", "24a69b", "horizon"),
    "Monsoon": ("Monthly", "222451", "aac5ff", "4f60ac", "orbit"),
    "Brickwork": ("Corporate", "632d23", "fde0ae", "bf6b44", "blocks"),
    "Bamboo": ("Ruled", "263b25", "e4cf84", "829664", "mesh"),
    "Carbon": ("Meeting notes", "1e2530", "f2cc83", "535e71", "frame"),
    "Blueprint": ("Graph", "12387d", "f1c754", "477ee2", "blocks"),
    "Claret": ("Cornell", "491f2b", "dfbc8b", "844453", "frame"),
}


def decorate(d, theme):
    if theme not in THEMES:
        return
    import math

    _, base, light, mid, design = THEMES[theme]
    base, light, mid = ["#" + x for x in (base, light, mid)]
    c = d["config"]
    for page in d["covers"]:
        items = page["items"]
        items[0]["colour"] = base
        guides = page["guides"]
        ranges = (
            [(guides[0], guides[1]), (guides[4], guides[5])]
            if guides
            else [(0, page["w"])]
        )
        h = page["h"]
        art = []
        for x, end in ranges:
            u = end - x

            def shape(kind, a, b, w, v, color, **extra):
                art.append(
                    box(kind, x + a * u, b * h, w * u, v * h, colour=color, **extra)
                )

            if design == "ridge":
                for j in range(5):
                    pts = [
                        [
                            i / 24,
                            0.45
                            + 0.18 * math.cos(i * 0.6 + j)
                            + 0.11 * math.sin(i * 0.9 - j),
                        ]
                        for i in range(25)
                    ] + [[1, 1], [0, 1]]
                    shape(
                        "Path",
                        0.02,
                        0.66 + j * 0.048,
                        0.96,
                        0.125,
                        light if j == 0 else mid if j % 2 else base,
                        points=pts,
                        filled=True,
                        weight=0.1,
                    )
            elif design == "rays":
                for j in range(36):
                    t = math.pi * j / 18
                    shape(
                        "Rectangle",
                        0.497 + 0.125 * math.sin(t),
                        0.19 - (0.125 * math.cos(t) + 0.04) * u / h,
                        0.006,
                        0.08 * u / h,
                        light if j % 3 else mid,
                    )
                    art[-1]["angle"] = j * 10
            elif design == "waves":
                for j in range(12):
                    pts = [
                        [i / 64, 0.5 + 0.45 * math.sin(i / 9 + j / 8)]
                        for i in range(65)
                    ]
                    shape(
                        "Path",
                        0.07,
                        0.71 + j * 0.012,
                        0.86,
                        0.09,
                        mid if j % 4 else light,
                        points=pts,
                        filled=False,
                        weight=0.35,
                    )
            elif design == "diamond":
                for j in range(5):
                    side = 0.21 - j * 0.035
                    shape(
                        "Border",
                        0.5 - side / 2,
                        0.18 - side * u / h / 2,
                        side,
                        side * u / h,
                        mid if j % 2 else light,
                        weight=0.5,
                    )
                    art[-1]["angle"] = 45
            elif design == "forest":
                for j in range(9):
                    height = 0.1 + 0.11 * math.sin(j * 0.85) ** 2
                    shape(
                        "Path",
                        0.05 + j * 0.1,
                        0.94 - height,
                        0.1,
                        height,
                        light if j % 3 == 0 else mid,
                        points=[[0, 1], [0.5, 0], [1, 1]],
                        filled=True,
                        weight=0.1,
                    )
            elif design == "atlas":
                for j in range(9):
                    shape(
                        "Border",
                        0.1 + j * 0.014,
                        0.07 + j * 0.011,
                        0.8 - j * 0.028,
                        0.85 - j * 0.022,
                        light if j % 4 == 0 else mid,
                        weight=0.18,
                    )
            elif design == "frame":
                for inset in [0.055, 0.072]:
                    shape(
                        "Border",
                        inset,
                        inset,
                        1 - inset * 2,
                        1 - inset * 2,
                        light,
                        weight=0.32,
                    )
                for i in range(5):
                    shape(
                        "Rectangle", 0.39 + i * 0.05, 0.19, 0.022, 0.022 * u / h, light
                    )
                    art[-1]["angle"] = 45
            elif design == "orbit":
                for i in reversed(range(10)):
                    r = 0.15 + i * 0.028
                    shape(
                        "Ellipse",
                        0.5 - r / 2,
                        0.19 - r * u / h / 2,
                        r,
                        r * u / h,
                        light if i % 2 == 0 else base,
                    )

                shape("Ellipse", 0.47, 0.19 - 0.03 * u / h, 0.06, 0.06 * u / h, light)
                for i in range(7):
                    shape("Rectangle", 0.18 + i * 0.105, 0.78, 0.003, 0.09, mid)
            elif design == "leaf":
                for i in range(7):
                    for j in [-1, 1]:
                        shape(
                            "Ellipse",
                            0.455 + j * i * 0.048,
                            0.09 + i * 0.021,
                            0.09,
                            0.15,
                            mid if i % 2 else light,
                        )
                        art[-1]["angle"] = j * (10 + 7 * i)
                shape("Rectangle", 0.2, 0.8, 0.6, 0.003, light)
            elif design == "horizon":
                shape("Ellipse", 0.405, 0.70, 0.19, 0.19 * u / h, light)
                for i in range(6):
                    pts = [
                        [j / 40, 0.47 + 0.26 * math.sin(j / 7 + i * 0.7)]
                        for j in range(41)
                    ] + [[1, 1], [0, 1]]
                    shape(
                        "Path",
                        0.05,
                        0.755 + i * 0.024,
                        0.9,
                        0.1,
                        mid if i % 2 == 0 else base,
                        points=pts,
                        filled=True,
                        weight=0.1,
                    )
            elif design == "mesh":
                for i in range(13):
                    shape(
                        "Line", 0.14, 0.095 + i * 0.015, 0.72, 0.001, mid, weight=0.12
                    )
                    shape("Rectangle", 0.14 + 0.06 * i, 0.095, 0.001, 0.18, mid)
                shape("Ellipse", 0.44, 0.185 - 0.06 * u / h, 0.12, 0.12 * u / h, light)
            else:
                for j in range(3):
                    for i in range(7):
                        shape(
                            "Rectangle",
                            0.095 + i * 0.117,
                            0.1 + j * 0.064,
                            0.108,
                            0.058,
                            mid if (i + j) % 3 else light,
                        )
        items[1:1] = art
        for o in items:
            if o.get("colour") == "#e4aa72":
                o["colour"] = light
            if o["kind"] == "Text":
                o.update(tracking=0.25, kerning=True)
    for p in d["pages"]:
        for o in p["items"]:
            if o.get("colour") == ACC:
                o["colour"] = mid
            elif o.get("colour") == INK:
                o["colour"] = base
    c["theme"] = theme


def holiday_labels(rows, langs):
    """Read an optional language-coded header or the legacy date,name,region format."""
    names = []
    result = {}
    for line, row in enumerate(rows, 1):
        if not row:
            continue
        if row[0].strip().lower() == "date":
            names = [v.strip() for v in row]
            continue
        key = dt.date.fromisoformat(row[0].strip()).isoformat()
        fields = dict(zip(names, row))
        labels = [
            fields[lang].strip() for lang in langs if fields.get(lang, "").strip()
        ]
        if not labels:
            labels = [fields.get("name", row[1] if len(row) > 1 else "").strip()]
        if not any(labels):
            raise ValueError(f"Missing holiday label on line {line}")
        result[key] = " / ".join(filter(None, [result.get(key), *labels]))
    return result


def festivals(year, region):
    if region == "Off":
        return {}
    if not 2020 <= year <= 2035:
        raise ValueError(
            "Festival calendar supports 2020–2035. Select Off and import CSV for other years."
        )
    source = json.loads((ROOT / "festivals.json").read_text("utf8"))
    entries = {**source["IN"], **source.get(region, {})}
    if region == "MN":
        for day, name in [
            ("01-21", "Manipur Statehood Day"),
            ("04-23", "Khongjom Day"),
            ("08-13", "Patriots’ Day"),
        ]:
            key = f"{year}-{day}"
            entries[key] = " / ".join(filter(None, [entries.get(key), name]))
    return {k: v for k, v in entries.items() if k.startswith(str(year))}


def master_for(d, p):
    key = p.get("masterName") or d.get("sides", {}).get(
        "right" if p.get("folio", 1) % 2 else "left"
    )
    return d.get("masters", {}).get(key, d["master"])
