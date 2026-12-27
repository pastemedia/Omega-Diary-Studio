from PySide6.QtCore import *
from PySide6.QtGui import *
from model import *
import pikepdf
from collections import OrderedDict
from contextlib import contextmanager

PT = 72 / 25.4
S = 10


def fonts():
    for f in (ROOT / "fonts").glob("*.ttf"):
        QFontDatabase.addApplicationFont(str(f))


def size(c, p):
    return p.get("w", c["w"]), p.get("h", c["h"])


def shift(c, p, n):
    return 0 if "w" in p or n % 2 == 0 else c["gutter"]


def rect(o):
    return QRectF(0, 0, o["w"] * S, o["h"] * S)


def matrix(o, dx):
    t = QTransform()
    t.translate((o["x"] + dx + o["w"] / 2) * S, (o["y"] + o["h"] / 2) * S)
    t.rotate(o["angle"])
    t.translate(-o["w"] * S / 2, -o["h"] * S / 2)
    return t


def objects(d, p):
    items = (
        []
        if not uses_master(p) or "w" in p or p is d["master"]
        else master_for(d, p)["items"]
    ) + p["items"]
    return [o for o in items if not o.get("hidden")]


def font(o):
    f = QFont(o["font"])
    f.setFamilies(
        [
            o["font"],
            "Noto Sans Meetei Mayek",
            "Noto Sans Bengali",
            "Noto Sans Devanagari",
        ]
    )
    f.setPixelSize(max(1, round(o["size"] * S / PT)))
    f.setBold(o["bold"])
    f.setItalic(o.get("italic", False))
    f.setUnderline(o.get("underline", False))
    f.setKerning(o.get("kerning", True))
    f.setLetterSpacing(QFont.AbsoluteSpacing, o.get("tracking", 0) * S / PT)
    f.setWordSpacing(o.get("wordSpace", 0) * S / PT)
    if hasattr(f, "setFeature"):
        for tag in ("liga", "smcp", "tnum"):
            if tag in o:
                f.setFeature(QFont.Tag(tag), int(o[tag]))
    f.setHintingPreference(QFont.PreferNoHinting)
    return f


def flags(o):
    return int(
        Qt.AlignVCenter
        | {"Left": Qt.AlignLeft, "Right": Qt.AlignRight, "Center": Qt.AlignHCenter}[
            o["align"]
        ]
    ) | int(Qt.TextWordWrap)


def label(o, n):
    t = o["text"].replace("{page}", str(n))
    return t.upper() if o.get("caps") else t


# The editor renders on the GUI thread. Limit encoded and decoded artwork
# together so a handful of print-resolution photos cannot fill the cache.
_IMAGE_LIMIT = 128 * 1024 * 1024
_images = OrderedDict()


def picture(data):
    if data in _images:
        _images.move_to_end(data)
        return _images[data]
    image = QImage.fromData(data)
    cost = len(data) + image.sizeInBytes()
    if not image.isNull() and cost <= _IMAGE_LIMIT:
        used = sum(len(k) + v.sizeInBytes() for k, v in _images.items())
        while len(_images) >= 32 or used + cost > _IMAGE_LIMIT:
            key, old = _images.popitem(last=False)
            used -= len(key) + old.sizeInBytes()
        _images[data] = image
    return image


@contextmanager
def staged_output(path):
    """Publish only complete exports, including when replacing an existing PDF."""
    path = Path(path)
    with tempfile.TemporaryDirectory(dir=path.parent) as td:
        output = Path(td) / ("output" + path.suffix)
        yield output
        os.replace(output, path)


def save_pdf(pdf, path):
    with staged_output(path) as output:
        pdf.save(output)


def cropped(img, o):
    x, y, u, v = o["crop"]
    if (x, y, u, v) == (0, 0, 100, 100):
        return QImage(img)
    return img.copy(
        round(img.width() * x / 100),
        round(img.height() * y / 100),
        max(1, round(img.width() * u / 100)),
        max(1, round(img.height() * v / 100)),
    )


class Paint:
    def __init__(self, d, assets, press=False):
        self.d = d
        self.c = d["config"]
        self.assets = assets
        self.profile = None
        if press and "press.icc" in assets:
            self.profile = QColorSpace.fromIccProfile(assets["press.icc"])
            if (
                not self.profile.isValid()
                or self.profile.colorModel() != QColorSpace.ColorModel.Cmyk
            ):
                raise ValueError("Select a valid CMYK printer profile.")
            self.transform = QColorSpace(QColorSpace.SRgb).transformationToColorSpace(
                self.profile
            )

    def col(self, s):
        if s.startswith("cmyk "):
            return QColor.fromCmykF(*[float(x) / 100 for x in s.split()[1:]])
        c = QColor(s)
        return self.transform.map(c) if self.profile else c

    def calendar(self, p, o, w, h):
        c = self.c
        mo = o["month"]
        year = o.get("year", c["year"])
        labels = lambda i: " / ".join(c["labels"][l][i] for l in c["langs"])
        cell = w / 7
        row = h / 8

        def put(i, j, s, colour, ratio):
            f = font(dict(font="Noto Sans", size=10, bold=False))
            f.setPixelSize(max(1, int(min(row * ratio, cell * 0.42))))
            width = w if j < 0 else cell
            fm = QFontMetricsF(f)
            f.setPixelSize(
                max(
                    1,
                    int(
                        f.pixelSize()
                        * min(1, width * 0.94 / max(1, fm.horizontalAdvance(s)))
                    ),
                )
            )
            p.setFont(f)
            p.setPen(self.col(colour))
            p.drawText(
                QRectF(max(j, 0) * cell, i * row, width, row),
                Qt.AlignCenter,
                numerals(s, c),
            )

        put(0, -1, labels(mo - 1) + "  " + str(year), o["colour"], 0.62)
        for j in range(7):
            put(1, j, labels(j + 12) if w > 700 else short_day(c, j), ACC, 0.42)
        for i, week in enumerate(calendar.monthcalendar(year, mo)):
            for j, day in enumerate(week):
                if day:
                    iso = dt.date(year, mo, day).isoformat()
                    holiday = " / ".join(
                        filter(
                            None,
                            [c["holidays"].get(iso), c.get("traditional", {}).get(iso)],
                        )
                    )
                    put(
                        i + 2,
                        j,
                        str(day),
                        ACC if holiday or j == 6 else o["colour"],
                        0.45,
                    )
                    if w > 700 and holiday:
                        put(i + 2.32, j, holiday, ACC, 0.16)

    def ruling(self, p, o, w, h):
        k = o["kind"]
        pitch = o["spacing"] * S
        sw = o["weight"] * S
        inset = sw / 2
        main = self.col(o["colour"])
        accent = self.col(o["accent"])

        def pen(colour, weight=sw, dash=False):
            stroke = QPen(colour, weight)
            stroke.setCapStyle(Qt.FlatCap)
            if dash:
                stroke.setDashPattern([1.6 * S / weight, 1.2 * S / weight])
            p.setPen(stroke)

        if k in ("Music", "Hindi", "Custom"):
            offsets = (
                (
                    list(map(float, o["offsets"].split(",")))
                    if o.get("offsets") != "0,2,5"
                    else [0, 2, 4, 6, 8]
                )
                if k == "Music"
                else (
                    [0, 2, 6, 8]
                    if k == "Hindi"
                    else list(map(float, o["offsets"].split(",")))
                )
            )
            for i in range(int(h / pitch) + 1):
                if i * pitch + max(offsets) * S + sw > h:
                    break
                for j, offset in enumerate(offsets):
                    pen(accent if k == "Hindi" and j == 1 else main)
                    z = inset + i * pitch + offset * S
                    p.drawLine(QLineF(0, z, w, z))
            return
        if k in (
            "Ledger",
            "Cashbook",
            "Geometry",
            "Engineering",
            "Log",
            "SemiLog",
            "Iso",
        ):
            import math

            if k == "Iso":
                pen(main)
                for i in range(int(h / pitch) + 1):
                    p.drawLine(QLineF(0, i * pitch, w, i * pitch))
                for sign in [-1, 1]:
                    for i in range(-int(h / pitch) - 1, int((w + h) / pitch) + 2):
                        x = i * pitch * 2 / math.sqrt(3)
                        p.drawLine(QLineF(x, 0, x + sign * h / math.sqrt(3), h))
                return
            for axis, length in enumerate((h, w)):
                step = o.get("xPitch", 5) * S if axis else pitch
                if axis and k in ("Ledger", "Cashbook"):
                    step = w / (6 if k == "Ledger" else 4)
                for i in range(int(length / step) + 1):
                    for j in range(
                        10
                        if k == "Engineering"
                        else 9 if k in ("Log", "SemiLog") else 1
                    ):
                        fraction = (
                            math.log10(j + 1)
                            if k == "Log" or k == "SemiLog" and axis
                            else j / 10
                        )
                        z = (i + fraction) * step
                        if z > length:
                            continue
                        pen(
                            main if not j else accent,
                            (o.get("xWeight", 0.16) * S if axis else sw)
                            * (0.45 if j else 1),
                        )
                        p.drawLine(QLineF(z, 0, z, h) if axis else QLineF(0, z, w, z))
            return
        if k in ("Grid", "Graph", "Dots"):
            nx = max(0, int((w - sw) / pitch))
            ny = max(0, int((h - sw) / pitch))
            if k == "Dots":
                pen(main, sw * 2)
                dot = p.pen()
                dot.setCapStyle(Qt.RoundCap)
                p.setPen(dot)
                for j in range(ny + 1):
                    p.drawPoints(
                        [
                            QPointF(
                                (w - nx * pitch) / 2 + i * pitch,
                                (h - ny * pitch) / 2 + j * pitch,
                            )
                            for i in range(nx + 1)
                        ]
                    )
                return
            divisions = o["divisions"] if k == "Graph" else 1
            step = pitch / divisions
            nx = max(0, int((w - sw) / step))
            ny = max(0, int((h - sw) / step))
            if not nx or not ny:
                return
            for minor in ([True, False] if divisions > 1 else [False]):
                pen(accent, o["minorWeight"] * S) if minor else pen(main)
                for vertical, count in [(True, nx), (False, ny)]:
                    for i in range(count + 1):
                        if bool(i % divisions) != minor:
                            continue
                        z = inset + i * step
                        p.drawLine(
                            QLineF(z, 0, z, ny * step + sw)
                            if vertical
                            else QLineF(0, z, nx * step + sw, z)
                        )
            return
        count = GROUPS.get(k, 1)
        colours = [
            self.col(x.strip())
            for x in o.get("lineColours", "").split(",")
            if x.strip()
        ]
        gap = o["gap"] * S
        repeat = max(pitch, (count - 1) * gap + sw)
        groups = max(0, int((h - sw - (count - 1) * gap) // repeat) + 1)
        for j in range(groups):
            for i in range(count):
                z = inset + j * repeat + i * gap
                outer = k == "Four-line" and i in (0, 3)
                pen(
                    colours[i] if len(colours) == count else accent if outer else main,
                    sw,
                    k == "Dashed" or (k == "Primary" and i == 1),
                )
                p.drawLine(QLineF(0, z, w, z))
        if k == "Margin":
            x = o["marginOffset"] * S
            pen(accent)
            p.drawLine(QLineF(x, 0, x, h))

    def item(self, p, o, n):
        k = o["kind"]
        r = rect(o)
        w, h = r.width(), r.height()
        colour = self.col(o.get("colour", INK))
        p.save()
        if o.get("shadow"):
            p.fillRect(r.translated(9, 9), QColor(10, 20, 30, 48))
        p.setClipRect(r, Qt.IntersectClip)
        if o.get("mask"):
            mask = QPainterPath()
            mask.addEllipse(r)
            p.setClipPath(mask, Qt.IntersectClip)
        brush = QBrush(colour)
        if o.get("gradient"):
            grad = QLinearGradient(0, 0, w, h)
            grad.setColorAt(0, colour)
            grad.setColorAt(1, self.col(o["gradient"]))
            brush = QBrush(grad)
        p.setOpacity(o.get("opacity", 100) / 100)
        p.setPen(QPen(colour, o.get("weight", 0.2) * S))
        if k in ["SVG", "Code", "Cells"]:
            from publishing import draw_special

            draw_special(p, o, w, h, self)
        elif o.get("rulingVersion"):
            self.ruling(p, o, w, h)
        elif k == "Text":
            p.setPen(colour)
            layout, extent = type_layout(o, n, self.c, self.col)
            if o.get("arc") and layout.lineCount() == 1 and not o.get("spans"):
                draw_arc(p, layout, r, o["arc"])
            else:
                layout.draw(p, QPointF(0, (r.height() - extent.height()) / 2))
        elif k == "Calendar":
            self.calendar(p, o, w, h)
        elif k == "Image":
            im = cropped(picture(self.assets[o["key"]]), o)
            if im.colorSpace().isValid():
                im = im.convertedToColorSpace(QColorSpace.SRgb)
            p.drawImage(r, im)
        elif k == "Path":
            pts = [QPointF(x * w, y * h) for x, y in o["points"]]
            path = QPainterPath(pts[0])
            if o.get("bezier"):
                for i in range(1, len(pts), 3):
                    path.cubicTo(*pts[i : i + 3])
            for i, v in enumerate([] if o.get("bezier") else pts[1:], 1):
                if o.get("smooth") and i < len(pts) - 1:
                    path.quadTo(v, (v + pts[i + 1]) / 2)
                else:
                    path.lineTo(v)
            if o["filled"]:
                path.closeSubpath()
                p.fillPath(path, brush)
            else:
                p.drawPath(path)
        elif k == "Rectangle":
            p.fillRect(r, brush)
        elif k == "Ellipse":
            p.setBrush(brush)
            p.drawEllipse(r)
        elif k == "Line":
            p.drawLine(QPointF(0, h / 2), QPointF(w, h / 2))
        elif k == "Border":
            a = o["weight"] * S / 2
            p.drawRect(r.adjusted(a, a, -a, -a))
        else:
            a = o["spacing"] * S
            if k == "Dots":
                p.setBrush(colour)
                p.setPen(Qt.NoPen)
                for i in range(1, int(w / a) + 1):
                    for j in range(1, int(h / a) + 1):
                        p.drawEllipse(
                            QPointF(i * a, j * a), o["weight"] * S, o["weight"] * S
                        )
            else:
                for axis, length in enumerate([h, w]):
                    if axis and k not in ("Grid", "Graph", "Table"):
                        continue
                    step = (
                        length / o["rows" if not axis else "cols"]
                        if k == "Table"
                        else a / (5 if k == "Graph" else 1)
                    )
                    for i in range(int(length / step + 0.001) + 1):
                        if k == "Graph":
                            p.setPen(
                                QPen(colour, o["weight"] * S * (0.35 if i % 5 else 1))
                            )
                        for delta in {
                            "Double": [0, 0.35],
                            "Four-line": [0, 0.2, 0.4, 0.6],
                        }.get(k, [0]):
                            z = (i + delta) * step
                            p.drawLine(
                                QLineF(z, 0, z, h) if axis else QLineF(0, z, w, z)
                            )
        p.restore()

    def draw(self, p, page, n):
        p.setRenderHints(
            QPainter.Antialiasing
            | QPainter.TextAntialiasing
            | QPainter.SmoothPixmapTransform
        )
        n = page.get("folio", n)
        dx = shift(self.c, page, n)
        for o in objects(self.d, page):
            p.save()
            p.setTransform(matrix(o, dx), True)
            self.item(p, o, n)
            p.restore()

    def raster(self, page, n, dpi=96):
        w, h = size(self.c, page)
        if w * h * (dpi / 25.4) ** 2 > 120000000:
            raise ValueError("Image too large. Reduce page size.")
        im = QImage(round(w * dpi / 25.4), round(h * dpi / 25.4), QImage.Format_RGB32)
        im.fill(Qt.white)
        im.setDotsPerMeterX(round(dpi / 0.0254))
        im.setDotsPerMeterY(round(dpi / 0.0254))
        p = QPainter(im)
        try:
            p.scale(dpi / 254, dpi / 254)
            self.draw(p, page, n)
        finally:
            p.end()
        return im

    def pdf(self, path, pages, press=True):
        if not pages:
            raise ValueError("Choose at least one page for PDF export.")
        # Keep the intermediate PDF on disk instead of holding several
        # full in-memory copies of image-heavy documents.
        with tempfile.TemporaryDirectory() as td:
            raw = Path(td) / "render.pdf"
            self._write_pages(raw, pages, press)
            self._finish_pdf(raw, path, pages, press)

    def _write_pages(self, raw, pages, press):
        c = self.c
        writer = QPdfWriter(str(raw))
        writer.setResolution(2540)
        writer.setTitle(c["title"])
        if press:
            writer.setColorModel(QPdfWriter.ColorModel.CMYK)
        b = c["bleed"] if press else 0
        pad = b + 6 if press else 0
        p = QPainter()
        try:
            for i, page in enumerate(pages):
                w, h = size(c, page)
                a = w + 2 * pad
                z = h + 2 * pad
                ps = QPageSize(
                    QSizeF(a, z), QPageSize.Millimeter, "Omega", QPageSize.ExactMatch
                )
                writer.setPageLayout(
                    QPageLayout(
                        ps, QPageLayout.Portrait, QMarginsF(), QPageLayout.Millimeter
                    )
                )
                if i == 0:
                    if not p.begin(writer):
                        raise OSError("PDF writer failed")
                elif not writer.newPage():
                    raise OSError("Cannot add PDF page")
                p.save()
                p.setRenderHint(QPainter.LosslessImageRendering)
                p.scale(10, 10)
                p.translate(pad * S, pad * S)
                p.save()
                p.setClipRect(QRectF(-b * S, -b * S, (w + 2 * b) * S, (h + 2 * b) * S))
                self.draw(p, page, i + 1)
                p.restore()
                if press:
                    p.setPen(QPen(QColor.fromCmyk(0, 0, 0, 255), 1))
                    for x, s in [(0, -1), (w, 1)]:
                        for y, t in [(0, -1), (h, 1)]:
                            p.drawLine(
                                QLineF(
                                    (x + s * (b + 1)) * S,
                                    y * S,
                                    (x + s * (b + 5)) * S,
                                    y * S,
                                )
                            )
                            p.drawLine(
                                QLineF(
                                    x * S,
                                    (y + t * (b + 1)) * S,
                                    x * S,
                                    (y + t * (b + 5)) * S,
                                )
                            )
                p.restore()
                if i % 10 == 0:
                    QCoreApplication.processEvents(QEventLoop.ExcludeUserInputEvents)
        finally:
            if p.isActive():
                p.end()

    def _finish_pdf(self, raw, path, pages, press):
        import io

        c = self.c
        b = c["bleed"] if press else 0
        pad = b + 6 if press else 0
        transform = None
        with pikepdf.open(raw) as pdf:
            for sheet, page in zip(pdf.pages, pages, strict=True):
                if press:
                    for image in sheet.get_images().values():
                        if image.get("/ColorSpace") == pikepdf.Name.DeviceRGB:
                            from PIL import ImageCms

                            rgb = pikepdf.PdfImage(image).as_pil_image().convert("RGB")
                            if self.profile:
                                if transform is None:
                                    transform = ImageCms.buildTransformFromOpenProfiles(
                                        ImageCms.createProfile("sRGB"),
                                        ImageCms.ImageCmsProfile(
                                            io.BytesIO(self.assets["press.icc"])
                                        ),
                                        "RGB",
                                        "CMYK",
                                    )
                                converted = ImageCms.applyTransform(rgb, transform)
                            else:
                                converted = rgb.convert("CMYK")
                            image.write(converted.tobytes())
                            image.ColorSpace = pikepdf.Name.DeviceCMYK
                w, h = size(c, page)

                def bounds(u):
                    return [
                        round(x * PT, 5)
                        for x in (pad - u, pad - u, w + pad + u, h + pad + u)
                    ]

                delta = (h + 2 * pad) * PT - float(sheet.MediaBox[3])
                sheet.contents_add(f"1 0 0 1 0 {delta:.6f} cm\n".encode(), prepend=True)
                sheet.MediaBox = bounds(pad)
                sheet.TrimBox = bounds(0)
                sheet.BleedBox = bounds(b)
            if press and self.profile:
                stream = pdf.make_stream(self.assets["press.icc"])
                stream.N = 4
                pdf.Root.OutputIntents = [
                    pikepdf.Dictionary(
                        Type=pikepdf.Name.OutputIntent,
                        S=pikepdf.Name.GTS_PDFX,
                        OutputConditionIdentifier=self.profile.description()
                        or "Custom CMYK",
                        DestOutputProfile=stream,
                    )
                ]
            save_pdf(pdf, path)


def preflight(d, assets, mode="Both"):
    c = d["config"]
    warnings = set()
    if "units" in d:
        try:
            validate_sections(d)
        except ValueError as e:
            warnings.add(str(e))
    if c["kind"] in KINDS[:6] and c.get("region") == "MN":
        warnings.add(
            "Manipur dates include estimates • compare with the official notice"
        )
    if c.get("traditional"):
        warnings.add("Confirm traditional dates against the approved source")
    if c["bleed"] < 3:
        warnings.add("Bleed below 3 mm")
    if "press.icc" not in assets:
        warnings.add("Generic CMYK conversion • no printer profile selected")
    if mode != "covers":
        warnings.update(calendar_checks(d))
    if c["cover"] == "Hardcover":
        if c["boardH"] < c["h"] or c["boardW"] + c["hinge"] < c["w"]:
            warnings.add("Cover boards too small for trim")
        if c["turn"] < 10 or c["hinge"] < 4:
            warnings.add("Confirm short turn-in or hinge with binder")
    binding = d.get("layout", {}).get("bindingMethod", "")
    if binding in ("Spiral", "Wire-O") and c["margin"] + c["gutter"] < 9:
        warnings.add("Allow 9 mm or more at the punched edge")
    families = set(QFontDatabase.families())
    text_colour = Paint(d, assets).col
    for i, page in enumerate(d["pages"] + d["covers"] if mode == "Both" else d[mode]):
        w, h = size(c, page)
        dx = shift(c, page, page.get("folio", i + 1))
        trim = QRectF(0, 0, w * S, h * S)
        b = c["bleed"] * S
        for o in objects(d, page):
            msg = ""
            if "plate" in o:
                warnings.add(
                    "Named inks require Prepress → Named separations PDF. Other exports use process colours."
                )
            if o["kind"] == "SVG":
                warnings.add(
                    "Check SVG colour spaces and fonts externally before press."
                )
            if min(o["w"], o["h"]) <= 0:
                warnings.add(f"{i+1} {page['name']} • Invalid dimensions")
                continue
            if o["kind"] == "Image":
                im = picture(assets.get(o["key"], b""))
                if im.isNull():
                    msg = "Missing image"
                elif (
                    min(
                        im.width() * o["crop"][2] / o["w"],
                        im.height() * o["crop"][3] / o["h"],
                    )
                    * 0.254
                    < 300
                ):
                    msg = "Image below 300 dpi"
            if o["kind"] == "Text":
                if o["font"] not in families:
                    msg = "Missing font " + o["font"]
                else:
                    layout, a = type_layout(o, page.get("folio", i + 1), c, text_colour)
                    if o.get("arc") and (layout.lineCount() != 1 or o.get("spans")):
                        warnings.add(
                            f"{i+1} • Arc needs one line without styled ranges"
                        )
                    if any(0 in run.glyphIndexes() for run in layout.glyphRuns()):
                        warnings.add(f"{i+1} • Missing glyph in " + o["text"][:30])
                    for span in o.get("spans", []):
                        if span["font"] not in families:
                            warnings.add("Missing font " + span["font"])
                    if a.height() > o["h"] * S + 1 or a.width() > o["w"] * S + 1:
                        msg = "Text overflow • " + o["text"][:24]
            r = matrix(o, dx).mapRect(rect(o))
            if any(
                -b + 0.01 < v <= 0.01
                for v in [r.left(), r.top(), w * S - r.right(), h * S - r.bottom()]
            ):
                warnings.add(
                    page["name"] + " • Artwork touches trim without full bleed"
                )
            if o["kind"] in ("Text", "Calendar", "Code", "Cells") and not trim.contains(
                r
            ):
                warnings.add(f"{i+1} {page['name']} • Text clipped at trim")
            elif not trim.adjusted(-b, -b, b, b).contains(r) and not r.contains(trim):
                warnings.add(f"{i+1} {page['name']} • Artwork extends beyond bleed")
            if o["kind"] in ("Text", "Code", "Calendar", "Cells") and trim.contains(r):
                m = c["margin"] * S
                gutter = 0 if "w" in page else c["gutter"] * S
                left = gutter if page.get("folio", i + 1) % 2 else 0
                safe = trim.adjusted(
                    m + left - 0.01, m - 0.01, -m - gutter + left + 0.01, -m + 0.01
                )
                if not safe.contains(r):
                    warnings.add(f"{i+1} {page['name']} • Outside safe margin")
            if o.get("weight", 1) < 0.08 or o.get("minorWeight", 1) < 0.08:
                warnings.add(f"{page['name']} • Fine stroke under 0.08 mm")
            colour = o.get("colour", "")
            if colour.startswith("cmyk "):
                values = list(map(float, colour.split()[1:]))
                if sum(values) > 300:
                    warnings.add(f"{page['name']} • Ink exceeds 300%")
                if (
                    o["kind"] == "Text"
                    and values[-1] >= 90
                    and sum(values[:3])
                    and o["size"] <= 12
                ):
                    warnings.add(
                        f"{page['name']} • Small rich black text, consider pure K"
                    )
            if not r.intersects(trim):
                msg = "Object outside trim"
            if msg:
                warnings.add(f"{i+1} {page['name']} • {msg}")
    return sorted(warnings)


def short_day(c, j):
    lang = c["langs"][0]
    if lang == "en":
        return "MTWTFSS"[j]
    word = c["labels"][lang][12 + j]
    iterator = QTextBoundaryFinder(QTextBoundaryFinder.Grapheme, word)
    end = iterator.toNextBoundary()
    return word[: max(1, end)]


def type_layout(o, n, c, col):
    value = label(o, n).replace("\n", "\u2028")
    if o.get("dateLabel") or "{page}" in o["text"]:
        value = numerals(value, c)
    bounds = rect(o)
    f = font(o)
    option = QTextOption()
    option.setWrapMode(QTextOption.WordWrap)
    option.setAlignment(
        {"Left": Qt.AlignLeft, "Right": Qt.AlignRight, "Center": Qt.AlignHCenter}[
            o["align"]
        ]
    )
    while True:
        layout = QTextLayout(value, f)
        layout.setTextOption(option)
        ranges = []
        for span in o.get("spans", []):
            item = QTextLayout.FormatRange()
            item.start = span["start"]
            item.length = span["length"]
            fmt = QTextCharFormat()
            fmt.setFontFamilies([span["font"]])
            fmt.setForeground(col(span["colour"]))
            item.format = fmt
            ranges.append(item)
        layout.setFormats(ranges)
        layout.beginLayout()
        w = h = 0
        while True:
            line = layout.createLine()
            if not line.isValid():
                break
            line.setLineWidth(bounds.width())
            line.setPosition(QPointF(0, h))
            h += line.height()
            w = max(w, line.naturalTextWidth())
        layout.endLayout()
        if (
            not o.get("autoFit")
            or f.pixelSize() <= 14
            or (w <= bounds.width() and h <= bounds.height())
        ):
            return layout, QSizeF(w, h)
        f.setPixelSize(max(14, int(f.pixelSize() * 0.92)))


def draw_arc(p, layout, r, degrees):
    import math

    line = layout.lineAt(0)
    width = max(line.naturalTextWidth(), 1)
    radius = width / math.radians(degrees)
    middle = line.naturalTextRect().center().x()
    sag = radius * (1 - math.cos(math.radians(degrees) / 2))
    for run in layout.glyphRuns():
        raw = run.rawFont()
        glyph = QGlyphRun()
        glyph.setRawFont(raw)
        glyph.setPositions([QPointF(0, 0)])
        for index, pos in zip(run.glyphIndexes(), run.positions()):
            theta = (pos.x() - middle) / radius
            glyph.setGlyphIndexes([index])
            p.save()
            p.translate(
                r.center().x() + radius * math.sin(theta),
                r.center().y() + radius * (1 - math.cos(theta)) - sag / 2,
            )
            p.rotate(math.degrees(theta))
            p.drawGlyphRun(QPointF(0, pos.y() - line.height() / 2), glyph)
            p.restore()


def verify_export(path, d, part):
    """Compare a print PDF with its design and render samples in a second engine."""
    import pypdfium2 as pdfium

    issues = []
    expected = d[part]
    with pikepdf.open(path) as pdf:
        issues.extend(pdf.check_pdf_syntax())
        if len(pdf.pages) != len(expected):
            issues.append(f"Expected {len(expected)} pages, found {len(pdf.pages)}")
        intents = pdf.Root.get("/OutputIntents")
        if not intents:
            issues.append("No output intent • check printer ICC")
        elif not any(
            str(intent.get("/S")) == "/GTS_PDFX"
            and intent.get("/DestOutputProfile", {}).get("/N") == 4
            for intent in intents
        ):
            issues.append("Missing CMYK PDF/X output profile")
        if pdf.is_encrypted:
            issues.append("Encrypted PDF")

        for i, (page, design) in enumerate(zip(pdf.pages, expected), 1):
            w, h = size(d["config"], design)
            for key, extra in [("/TrimBox", 0), ("/BleedBox", d["config"]["bleed"])]:
                box = page.get(key)
                if box is None or any(
                    abs(float(box[j + 2] - box[j]) / PT - extent - 2 * extra) > 0.05
                    for j, extent in enumerate((w, h))
                ):
                    issues.append(f"Page {i} • wrong or missing {key}")
            for image in page.get_images().values():
                if str(image.get("/ColorSpace")) == "/DeviceRGB":
                    issues.append(f"Page {i} • RGB image")
            if "/TrimBox" in page.obj and "/BleedBox" in page.obj:
                trim, bleed, media = page.TrimBox, page.BleedBox, page.MediaBox
                for j, sign in enumerate([1, 1, -1, -1]):
                    if (
                        sign * float(bleed[j] - media[j]) < -0.01
                        or abs(
                            sign * float(trim[j] - bleed[j]) / PT - d["config"]["bleed"]
                        )
                        > 0.05
                    ):
                        issues.append(f"Page {i} • misplaced bleed or trim box")
                        break
            for face in page.Resources.get("/Font", {}).values():
                desc = face.get("/DescendantFonts", [face])[0].get(
                    "/FontDescriptor", {}
                )
                if not any(
                    key in desc for key in ("/FontFile", "/FontFile2", "/FontFile3")
                ):
                    issues.append(f"Page {i} • check embedding {face.get('/BaseFont')}")
    reader = pdfium.PdfDocument(str(path))
    try:
        for n in range(len(reader)):
            page = reader[n]
            try:
                bitmap = page.render(scale=min(0.5, 1000 / max(page.get_size())))
                bitmap.close()
            finally:
                page.close()
    finally:
        reader.close()
    return issues
