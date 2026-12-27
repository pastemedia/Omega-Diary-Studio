"""Visual editing tools. Changes are staged until the designer applies them."""

from setup_dialog import *


class CropView(QWidget):
    def __init__(self, image, obj):
        super().__init__()
        self.setMinimumSize(440, 300)
        self.image = image
        self.frame = obj["w"] / obj["h"]
        self.crop = list(obj["crop"])
        self.anchor = None
        self.setCursor(Qt.CrossCursor)

    def bounds(self):
        r = QRectF(self.rect()).adjusted(12, 12, -12, -12)
        scale = min(r.width() / self.image.width(), r.height() / self.image.height())
        b = QRectF(0, 0, self.image.width() * scale, self.image.height() * scale)
        b.moveCenter(r.center())
        return b

    def region(self):
        b = self.bounds()
        x, y, w, h = self.crop
        return QRectF(
            b.x() + b.width() * x / 100,
            b.y() + b.height() * y / 100,
            b.width() * w / 100,
            b.height() * h / 100,
        )

    def fit_frame(self):
        ratio = self.frame * self.image.height() / self.image.width()
        w, h = min(100, 100 * ratio), min(100, 100 / ratio)
        self.crop = [(100 - w) / 2, (100 - h) / 2, w, h]
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#243445"))
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawImage(self.bounds(), self.image)
        r = self.region()
        mask = QPainterPath()
        mask.addRect(self.bounds())
        mask.addRect(r)
        p.fillPath(mask, QColor(10, 16, 24, 165))
        p.setPen(QPen(Qt.white, 2))
        p.drawRect(r)
        p.setPen(QPen(QColor(255, 255, 255, 150), 1))
        for n in (1 / 3, 2 / 3):
            x, y = r.x() + r.width() * n, r.y() + r.height() * n
            p.drawLine(QLineF(x, r.top(), x, r.bottom()))
            p.drawLine(QLineF(r.left(), y, r.right(), y))
        p.end()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.bounds().contains(e.position()):
            self.anchor = e.position()
            self.original = self.crop[:]
            self.moving = (
                self.region().contains(self.anchor)
                and not e.modifiers() & Qt.ShiftModifier
            )

    def mouseMoveEvent(self, e):
        if self.anchor is None:
            return
        b = self.bounds()
        d = e.position() - self.anchor
        if self.moving:
            x, y, w, h = self.original
            self.crop = [
                max(0, min(100 - w, x + 100 * d.x() / b.width())),
                max(0, min(100 - h, y + 100 * d.y() / b.height())),
                w,
                h,
            ]
        else:
            r = QRectF(self.anchor, e.position()).normalized().intersected(b)
            if min(r.width(), r.height()) < 4:
                return
            self.crop = [
                100 * (r.x() - b.x()) / b.width(),
                100 * (r.y() - b.y()) / b.height(),
                100 * r.width() / b.width(),
                100 * r.height() / b.height(),
            ]
        self.update()

    def mouseReleaseEvent(self, e):
        self.anchor = None


def visual_crop(s, o, update):
    image = picture(s.assets[o["key"]])
    if image.isNull():
        return
    dlg = QDialog(s)
    dlg.setWindowTitle("Crop image")
    dlg.resize(760, 560)
    layout = QVBoxLayout(dlg)
    view = CropView(image, o)
    layout.addWidget(QLabel("Drag to move the crop. Shift-drag to draw a new crop."))
    layout.addWidget(view, 1)

    def reset():
        view.crop = [0, 0, 100, 100]
        view.update()

    layout.addWidget(
        row(
            button("Full image", reset),
            button("Match frame ratio", view.fit_frame),
            button("Cancel", dlg.reject),
            button("Apply crop", dlg.accept),
        )
    )
    if dlg.exec():
        update("crop", view.crop)


def colour_pages(s, scope):
    d = s.doc
    if scope == "Current page":
        return [s.page]
    if scope == "Covers":
        return d["covers"]
    interior = [*d["pages"], d["master"], *d.get("masters", {}).values()]
    return interior if scope == "Interior and masters" else d["covers"] + interior


def channels(pages, locked):
    for page in pages:
        for o in page["items"]:
            if (o.get("locked") and not locked) or "plate" in o:
                continue
            for k in ("colour", "accent", "gradient"):
                if o.get(k):
                    yield o, k


def recolour(pages, changes, locked=False):
    for o, k in channels(pages, locked):
        o[k] = changes.get(o[k], o[k])


class Colours(QDialog):
    def __init__(self, s):
        super().__init__(s)
        self.s = s
        self.setWindowTitle("Design colours")
        self.resize(880, 590)
        area = QHBoxLayout(self)
        side = QVBoxLayout()
        area.addLayout(side)
        self.scope = combo(
            ["Current page", "Covers", "Interior and masters", "Whole project"]
        )
        self.locked = check("Include locked backgrounds and objects", False)
        self.list = QListWidget()
        self.list.setMinimumWidth(285)
        self.list.setIconSize(QSize(74, 28))
        self.page = QComboBox()
        self.preview = QLabel()
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setMinimumSize(345, 250)
        self.preview.setStyleSheet("background:#e0e6eb;border-radius:8px")
        self.preview.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.apply_button = button("Apply colours", self.apply)
        self.apply_button.setObjectName("primary")
        side.addWidget(QLabel("Replace matching colours in"))
        side.addWidget(self.scope)
        side.addWidget(self.locked)
        side.addWidget(self.list, 1)
        side.addWidget(
            row(button("Choose colour…", self.choose), button("Reset", self.reset))
        )
        side.addWidget(QLabel("Quick colours from a cover theme"))
        self.theme = combo(THEMES, s.doc["config"].get("theme"))
        side.addWidget(self.theme)
        self.buttons = [
            button("", lambda i=i: self.replace(self.palette[i])) for i in range(3)
        ]
        side.addWidget(row(*self.buttons))
        self.theme.currentTextChanged.connect(self.swatches)
        self.swatches()
        right = QVBoxLayout()
        area.addLayout(right, 1)
        right.addWidget(self.page)
        right.addWidget(self.preview, 1)
        right.addWidget(
            QLabel("Spot plates and embedded artwork retain their colours.")
        )
        right.addWidget(row(button("Cancel", self.reject), self.apply_button))
        self.list.itemDoubleClicked.connect(self.choose)
        self.scope.currentIndexChanged.connect(self.reset)
        self.locked.toggled.connect(self.reset)
        self.page.currentIndexChanged.connect(self.draw)
        self.reset()

    def swatches(self):
        self.palette = ["#" + v for v in THEMES[self.theme.currentText()][1:4]]
        for b, col in zip(self.buttons, self.palette):
            b.setStyleSheet(f"background:{col};min-height:20px")
            b.setToolTip(col)

    def reset(self):
        self.changes = {}
        self.pages = colour_pages(self.s, self.scope.currentText())
        self.list.clear()
        counts = {}
        for o, k in channels(self.pages, self.locked.isChecked()):
            counts[o[k]] = counts.get(o[k], 0) + 1
        for value, count in counts.items():
            item = QListWidgetItem(self.list)
            item.setData(Qt.UserRole, value)
            item.setToolTip(f"{count} uses")
            self.sample(item)
        if counts:
            self.list.setCurrentRow(0)
        else:
            self.list.addItem("No editable colours in this range.")
        self.page.blockSignals(True)
        self.page.clear()
        index = 0
        for i, p in enumerate(self.pages):
            self.page.addItem(f"{i+1}   {p['name']}")
            if p is self.s.page:
                index = i
        self.page.setCurrentIndex(index)
        self.page.blockSignals(False)
        self.draw()

    def sample(self, item):
        src = item.data(Qt.UserRole)
        dst = self.changes.get(src, src)
        pix = QPixmap(74, 28)
        pix.fill(self.s.paint.col(src))
        p = QPainter(pix)
        p.fillRect(36, 0, 2, 28, Qt.white)
        p.fillRect(38, 0, 36, 28, self.s.paint.col(dst))
        p.end()
        item.setIcon(QIcon(pix))
        item.setText(src if src == dst else src + " → " + dst)

    def choose(self):
        item = self.list.currentItem()
        if not item or not item.data(Qt.UserRole):
            return
        src = item.data(Qt.UserRole)
        c = QColorDialog.getColor(self.s.paint.col(self.changes.get(src, src)), self)
        if c.isValid():
            self.replace(c.name())

    def replace(self, value):
        item = self.list.currentItem()
        if not item or not item.data(Qt.UserRole):
            return
        src = item.data(Qt.UserRole)
        if src == value:
            self.changes.pop(src, None)
        else:
            self.changes[src] = value
        self.sample(item)
        self.draw()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.draw()

    def draw(self):
        self.apply_button.setEnabled(bool(self.changes))
        i = self.page.currentIndex()
        if i < 0:
            return
        d = self.s.doc
        p = copy.deepcopy(self.pages[i])
        draft = dict(
            d,
            master=copy.deepcopy(d["master"]),
            masters=copy.deepcopy(d.get("masters", {})),
        )
        if self.pages[i] is d["master"]:
            draft["master"] = p
        targets = [p]
        if self.scope.currentIndex() >= 2:
            targets.extend(
                m for m in [draft["master"], *draft["masters"].values()] if m is not p
            )
        recolour(targets, self.changes, self.locked.isChecked())
        dpi = 24000 / max(size(d["config"], p))
        img = Paint(draft, self.s.assets).raster(p, p.get("folio", 1), dpi)
        self.preview.setPixmap(
            QPixmap.fromImage(img).scaled(
                self.preview.size() - QSize(30, 30),
                Qt.KeepAspectRatio,
                Qt.SmoothTransformation,
            )
        )

    def apply(self):
        recolour(self.pages, self.changes, self.locked.isChecked())
        self.s.pages(self.s.list.currentRow())
        self.s.commit()
        self.accept()
