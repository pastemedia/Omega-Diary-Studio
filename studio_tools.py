from setup_dialog import *
import math


class Nodes(QWidget):
    def __init__(self, item):
        super().__init__()
        self.setMinimumSize(480, 310)
        self.nodes = copy.deepcopy(item.get("points", []))
        self.index = None

    def mousePressEvent(self, e):
        q = e.position()
        for i, (x, y) in enumerate(self.nodes):
            if (
                q - QPointF(x * self.width(), y * self.height())
            ).manhattanLength() < 15:
                if e.button() == Qt.RightButton:
                    self.nodes.pop(i)
                else:
                    self.index = i
                self.update()
                return
        if e.button() == Qt.LeftButton:
            self.nodes.append([q.x() / self.width(), q.y() / self.height()])
            self.index = len(self.nodes) - 1
            self.update()

    def mouseMoveEvent(self, e):
        if self.index is not None:
            self.nodes[self.index] = [
                max(0, min(1, q))
                for q in (
                    e.position().x() / self.width(),
                    e.position().y() / self.height(),
                )
            ]
            self.update()

    def mouseReleaseEvent(self, e):
        self.index = None

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), Qt.white)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor("#0a6967"), 2))
        points = [QPointF(x * self.width(), y * self.height()) for x, y in self.nodes]
        if points:
            p.drawPolyline(points)
        p.setBrush(QColor("#f5ab56"))
        for v in points:
            p.drawEllipse(v, 5, 5)
        p.end()


def vector_edit(studio, art=None):
    dialog = QDialog(studio)
    dialog.setWindowTitle("Vector path")
    l = QVBoxLayout(dialog)
    l.addWidget(
        QLabel("Click to add nodes. Drag to reshape. Right-click a node to remove it.")
    )
    item = art.o if art else {}
    editor = Nodes(item)
    l.addWidget(editor)
    filled = check("Closed fill", item.get("filled", True))
    smooth = check("Smooth corners", item.get("smooth", False))

    bezier = check("Cubic Bézier", item.get("bezier", False))

    def apply():
        if bezier.isChecked() and (len(editor.nodes) < 4 or len(editor.nodes) % 3 != 1):
            return QMessageBox.warning(
                dialog,
                "Cubic path",
                "Use one start point, then two control points and an endpoint per segment.",
            )
        cubic = bezier.isChecked()
        if len(editor.nodes) < (3 if filled.isChecked() else 2):
            return QMessageBox.warning(dialog, "Path", "Add more nodes.")
        if not art:
            m = studio.doc["config"]["margin"]
            w, h = size(studio.doc["config"], studio.page)
            item.update(
                box(
                    "Path",
                    m,
                    m,
                    min(w * 0.65, 88),
                    min(h * 0.5, 58),
                    colour=ACC,
                    weight=0.55,
                )
            )
            studio.page["items"].append(item)
        item.update(
            points=editor.nodes,
            filled=filled.isChecked(),
            smooth=smooth.isChecked(),
            bezier=cubic,
        )
        studio.change([studio.arts.index(art) if art else len(studio.arts)])
        dialog.accept()

    l.addWidget(
        row(
            filled,
            smooth,
            bezier,
            button("Cancel", dialog.reject),
            button("Apply", apply),
        )
    )
    dialog.exec()


def gallery(studio):
    dialog = QDialog(studio)
    dialog.resize(920, 740)
    dialog.setWindowTitle("Design collection   /   editable covers and interiors")
    l = QVBoxLayout(dialog)
    group = combo(["Featured sets", *[RULE_NAMES.get(k, k) for k in KINDS]])
    l.addWidget(
        QLabel("Choose an interior, then select a cover to customise your project.")
    )
    l.addWidget(group)
    area = QScrollArea()
    area.setWidgetResizable(True)
    l.addWidget(area)

    def show_sets():
        panel = QWidget()
        grid = QGridLayout(panel)
        for i, (name, (kind, *_)) in enumerate(THEMES.items()):
            if group.currentIndex() > 0:
                kind = KINDS[group.currentIndex() - 1]
            c = dict(
                defaults(),
                theme=name,
                cover="Separate",
                title=name,
                kind=kind,
                count=16,
            )
            d = generate(c)
            paint = Paint(d, {})
            sample = QPixmap(300, 214)
            sample.fill(QColor("#eef2f4"))
            p = QPainter(sample)
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.drawImage(
                QRectF(145, 14, 140, 190),
                paint.raster(d["pages"][main_start(d)], 1, 64),
            )
            p.drawImage(QRectF(6, 4, 145, 206), paint.raster(d["covers"][0], 1, 80))
            p.end()
            tile = QToolButton()
            tile.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            tile.setIcon(QIcon(sample))
            tile.setIconSize(QSize(236, 169))
            tile.setText(name + "   /   " + RULE_NAMES.get(kind, kind))

            def select(_, n=name, k=kind):
                dialog.accept()
                studio.new(k, n)

            tile.clicked.connect(select)
            grid.addWidget(tile, i // 3, i % 3)
        area.setWidget(panel)

    group.currentIndexChanged.connect(show_sets)
    show_sets()
    dialog.exec()


class Book(QWidget):
    """Perspective projection of a textured page block and two boards."""

    def __init__(self, studio):
        super().__init__()
        self.setMinimumSize(560, 430)
        self.studio = studio
        self.opened = False
        self.rounded = False
        self.elastic = False
        self.ribbon = False
        self.finishes = True
        self.spread = (
            max(2, studio.n // 2 * 2)
            if studio.mode.currentIndex() == 0
            else main_start(studio.doc)
        )
        self.spread = min(self.spread, len(studio.doc["pages"]) - 2)
        self.yaw = -0.52
        self.tilt = 0.30
        self.zoom = 1
        d = studio.doc
        c = d["config"]
        self.w = c["boardW"] if c["cover"] == "Hardcover" else c["w"]
        self.h = c["boardH"] if c["cover"] == "Hardcover" else c["h"]
        self.t = (
            c["spine"] or c.get("computedSpine") or len(d["pages"]) * 0.5 * c["stock"]
        )
        cover = d["covers"][0]
        self.dpi = min(135, 30000 / cover["w"])
        im = studio.paint.raster(cover, 1, self.dpi)
        g = cover["guides"]
        if g:
            scale = im.width() / cover["w"]
            top = round((cover["h"] - self.h) * scale / 2)

            def strip(a, b):
                return im.copy(
                    round(a * scale),
                    top,
                    max(1, round((b - a) * scale)),
                    round(self.h * scale),
                )

            self.front, self.back, self.spine = (
                strip(g[4], g[5]),
                strip(g[0], g[1]),
                strip(g[2], g[3]),
            )
        else:
            self.front = im
            self.back = studio.paint.raster(d["covers"][1], 2, 110)
            self.spine = QColor(INK)
        self.raw_front = self.front.copy()
        self.raw_back = self.back.copy()
        self.raw_spine = self.spine
        self.decorate()
        self.edge = QImage(128, 360, QImage.Format_RGB32)
        p = QPainter(self.edge)
        for y in range(360):
            v = 235 - int(11 * math.sin(y * 11) + 6 * math.cos(y * 7))
            p.fillRect(0, y, 128, 1, QColor(v, v - 3, v - 11))
        p.end()

    def finish_image(self, pg, n):
        s = self.studio
        im = s.paint.raster(pg, n, self.dpi)
        for key in ("Foil", "Emboss", "Deboss", "Spot UV"):
            tagged = [
                o
                for o in pg["items"]
                if o.get("plate", {}).get("name") == key and not o.get("hidden")
            ]
            if not tagged:
                continue
            mask = QImage(im.size(), QImage.Format_ARGB32_Premultiplied)
            mask.fill(Qt.transparent)
            p = QPainter(mask)
            try:
                p.scale(self.dpi / 254, self.dpi / 254)
                s.paint.draw(p, dict(pg, items=tagged), n)
            finally:
                p.end()

            def tint(brush):
                layer = mask.copy()
                paint = QPainter(layer)
                paint.setCompositionMode(QPainter.CompositionMode_SourceIn)
                paint.fillRect(layer.rect(), QBrush(brush))
                paint.end()
                return layer

            p = QPainter(im)
            try:
                if key in ("Emboss", "Deboss"):
                    delta = 2 if key == "Emboss" else -2
                    p.drawImage(delta, delta, tint(QColor(0, 0, 0, 130)))
                    p.drawImage(-delta, -delta, tint(QColor(255, 255, 255, 125)))
                    p.drawImage(0, 0, mask)
                else:
                    gloss = QLinearGradient(0, 0, im.width(), im.height() * 0.8)
                    colors = (
                        ["#91632f", "#f1cf7b", "#fff6c8", "#b3822c", "#ffe69e"]
                        if key == "Foil"
                        else [
                            "#09ffffff",
                            "#1bffffff",
                            "#adffffff",
                            "#06ffffff",
                            "#36ffffff",
                        ]
                    )
                    for i, value in enumerate(colors):
                        gloss.setColorAt(i / 4, QColor(value))
                    p.drawImage(0, 0, tint(gloss))
            finally:
                p.end()
        return im

    def decorate(self):
        self.front = self.raw_front.copy()
        self.back = self.raw_back.copy()
        self.spine = self.raw_spine
        covers = self.studio.doc["covers"]
        if self.finishes and any(o.get("plate") for pg in covers for o in pg["items"]):
            image = self.finish_image(covers[0], 1)
            g = covers[0]["guides"]
            if g:
                scale = image.width() / covers[0]["w"]
                y = round((image.height() - self.front.height()) / 2)
                self.front = image.copy(
                    round(g[4] * scale), y, self.front.width(), self.front.height()
                )
                self.back = image.copy(
                    round(g[0] * scale), y, self.back.width(), self.back.height()
                )
                self.spine = image.copy(
                    round(g[2] * scale), y, self.spine.width(), self.spine.height()
                )
            else:
                self.front = image
                self.back = self.finish_image(covers[1], 2)
        if self.elastic:
            for im, x in [(self.front, 0.88), (self.back, 0.08)]:
                w = im.width()
                p = QPainter(im)
                band = QLinearGradient(x * w, 0, (x + 0.04) * w, 0)
                for i, color in enumerate(["#111923", "#535967", "#262b39", "#111923"]):
                    band.setColorAt(i / 3, QColor(color))
                p.fillRect(QRectF(w * x, 0, w * 0.04, im.height()), band)
                p.end()
        self.update()

    def draw_open(self, p):
        s = self.studio
        c = s.doc["config"]
        h = min(self.height() * 0.81, self.width() * 0.44 * c["h"] / c["w"]) * self.zoom
        w = h * c["w"] / c["h"]
        p.translate(self.width() / 2, (self.height() - h) / 2)
        for side in [-1, 1]:
            i = self.spread - 1 + (side == 1)
            pg = s.doc["pages"][i]
            im = s.paint.raster(pg, i + 1, 26000 / max(c["w"], c["h"]))
            area = QRectF(-w if side == -1 else 0, 0, w, h)
            p.fillRect(area.translated(0, 9), QColor("#70818b"))
            p.fillRect(area.translated(0, 6), QColor("#d7d6cd"))
            p.drawImage(area, im)
            shadow = QLinearGradient(0, 0, w * 0.2 * side, 0)
            shadow.setColorAt(0, QColor(30, 26, 14, 110))
            shadow.setColorAt(0.3, QColor(48, 44, 36, 25))
            shadow.setColorAt(1, Qt.transparent)
            p.fillRect(area, shadow)
        if self.ribbon:
            p.fillRect(QRectF(w * 0.14, 0, w * 0.042, h * 1.08), QColor("#ad3946"))

    def mousePressEvent(self, e):
        self.last = e.position()

    def mouseMoveEvent(self, e):
        if not e.buttons():
            return
        v = e.position() - self.last
        self.last = e.position()
        self.yaw += v.x() * 0.012
        self.tilt = max(-1.5, min(1.5, self.tilt + v.y() * 0.012))
        self.update()

    def wheelEvent(self, e):
        self.zoom = max(0.4, min(2.4, self.zoom * math.exp(e.angleDelta().y() / 1200)))
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHints(QPainter.SmoothPixmapTransform | QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("#e4ebef"))
        if self.opened:
            self.draw_open(p)
            p.end()
            return
        a, b, t = self.w / 2, self.h / 2, self.t / 2
        radius = math.sqrt(a * a + b * b + t * t)
        lens = radius * 5
        scale = self.zoom * 0.43 * min(self.width(), self.height()) / radius
        cs, sn = math.cos(self.yaw), math.sin(self.yaw)
        ct, st = math.cos(self.tilt), math.sin(self.tilt)
        pts = []
        for x, y, z in [
            (-a, -b, t),
            (a, -b, t),
            (a, b, t),
            (-a, b, t),
            (-a, -b, -t),
            (a, -b, -t),
            (a, b, -t),
            (-a, b, -t),
        ]:
            x, z = cs * x + sn * z, -sn * x + cs * z
            y, z = ct * y - st * z, st * y + ct * z
            factor = scale * lens / (lens - z)
            pts.append(
                QPointF(self.width() / 2 + x * factor, self.height() / 2 + y * factor)
            )
        shade = QRadialGradient(QPointF(0, 0), 1)
        shade.setColorAt(0, QColor(22, 36, 48, 80))
        shade.setColorAt(1, QColor(22, 36, 48, 0))
        p.save()
        p.translate(self.width() / 2, self.height() * 0.91)
        p.scale(self.width() * 0.33, 30)
        p.fillRect(QRectF(-1, -1, 2, 2), shade)
        p.restore()
        for face, texture, alpha in [
            ([0, 1, 2, 3], self.front, 0),
            ([5, 4, 7, 6], self.back, 0),
            ([4, 0, 3, 7], self.spine, 42),
            ([5, 6, 2, 1], self.edge, 25),
            ([4, 5, 1, 0], self.edge, 15),
            ([3, 2, 6, 7], self.edge, 58),
        ]:
            dest = QPolygonF([pts[i] for i in face])
            u, v = dest[1] - dest[0], dest[2] - dest[0]
            if u.x() * v.y() - u.y() * v.x() <= 0.001:
                continue
            p.setPen(Qt.NoPen)
            if isinstance(texture, QImage):
                src = QPolygonF(QRectF(texture.rect()))
                src.removeLast()
                trans = QTransform()
                if QTransform.quadToQuad(src, dest, trans):
                    p.save()
                    p.setTransform(trans)
                    if self.rounded and (texture is self.front or texture is self.back):
                        clip = QPainterPath()
                        radius = texture.width() * 0.05
                        clip.addRoundedRect(QRectF(texture.rect()), radius, radius)
                        p.setClipPath(clip)
                    p.drawImage(0, 0, texture)
                    if self.ribbon and texture is self.front:
                        p.setClipping(False)
                        p.fillRect(
                            QRectF(
                                texture.width() * 0.28,
                                texture.height(),
                                texture.width() * 0.05,
                                texture.height() * 0.06,
                            ),
                            QColor("#ad3946"),
                        )
                    p.restore()
            else:
                p.setBrush(texture)
                p.drawPolygon(dest)
            if self.rounded and (texture is self.front or texture is self.back):
                continue
            p.setBrush(QColor(0, 0, 0, alpha))
            p.setPen(QPen(QColor(0, 0, 0, 52), 1))
            p.drawPolygon(dest)
        p.end()


def book_dialog(studio):
    dialog = QDialog(studio)
    dialog.setWindowTitle("3D binding preview")
    dialog.resize(910, 740)
    l = QVBoxLayout(dialog)
    b = Book(studio)
    l.addWidget(b, 1)

    switches = []
    for key, name in [
        ("opened", "Open book"),
        ("finishes", "Finish effects"),
        ("elastic", "Elastic"),
        ("ribbon", "Ribbon"),
        ("rounded", "Rounded corners"),
    ]:
        control = check(name, getattr(b, key))

        def update(checked, k=key):
            setattr(b, k, checked)
            b.decorate()

        control.toggled.connect(update)
        switches.append(control)
    l.addWidget(row(*switches))
    pages = QComboBox()
    for n in range(2, len(studio.doc["pages"]), 2):
        pages.addItem(f"Pages {n} – {n+1}", n)
    pages.setCurrentIndex(pages.findData(b.spread))

    def jump(i):
        b.spread = pages.itemData(i)
        switches[0].setChecked(True)
        b.update()

    pages.currentIndexChanged.connect(jump)

    def save_view():
        path = QFileDialog.getSaveFileName(
            dialog, "Save mock-up", "mockup.png", "PNG (*.png)"
        )[0]
        if path and not b.grab().save(path, "PNG"):
            QMessageBox.warning(dialog, "Preview", "Could not save image.")

    l.addWidget(row(pages, button("Save mock-up…", save_view)))
    l.addWidget(
        QLabel(
            "Visual simulation only. Finish effects use named cover plates. Accessories do not print."
        )
    )

    def turn(y):
        switches[0].setChecked(False)
        b.yaw = y
        b.tilt = 0.22
        b.update()

    l.addWidget(
        row(
            QLabel(f"Drag to rotate   •   Scroll to zoom   /   Spine {b.t:g} mm"),
            button("Front", lambda: turn(-0.3)),
            button("Spine", lambda: turn(1.3)),
            button("Back", lambda: turn(3.4)),
        )
    )
    dialog.exec()
