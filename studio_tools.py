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
        im = studio.paint.raster(cover, 1, min(135, 30000 / cover["w"]))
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
        self.edge = QImage(128, 360, QImage.Format_RGB32)
        p = QPainter(self.edge)
        for y in range(360):
            v = 235 - int(11 * math.sin(y * 11) + 6 * math.cos(y * 7))
            p.fillRect(0, y, 128, 1, QColor(v, v - 3, v - 11))
        p.end()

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
                    p.drawImage(0, 0, texture)
                    p.restore()
            else:
                p.setBrush(texture)
                p.drawPolygon(dest)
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

    def turn(y):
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
