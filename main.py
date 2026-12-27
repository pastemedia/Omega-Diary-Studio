import zlib
from model import snapshot, fingerprint
import proofing
from design_tools import Colours, visual_crop
from setup_dialog import *
import publishing, inks
from pressroom import caliper_dialog
from studio_tools import vector_edit, gallery, book_dialog
from production import PressDialog, batch, press_export, diagnostics, proof_sheet
import math
import sqlite3, uuid, sys, traceback

STYLE = """
QWidget {color:#20374a;font: 13px 'Noto Sans';}
QMainWindow,QDialog,QScrollArea,QWidget#panel {background:#f5f7fa;}
QToolBar {background:#fff;border:0;padding:5px;spacing:4px}
QToolButton,QPushButton {background:white;border:1px solid #d5dfe6;border-radius:5px;padding:6px 9px;}
QToolButton:hover,QPushButton:hover{background:#e1f2f0;}
QPushButton#primary:disabled{background:#677782;color:white;}
QPushButton#primary:enabled{background:#126c67;color:white;border:0;font-weight:bold;padding:10px;}
QListWidget,QLineEdit,QAbstractSpinBox,QComboBox,QPlainTextEdit{background:white;border:1px solid #dbe3e9;border-radius:4px;padding:4px;selection-background-color:#146861;}
QListWidget::item{padding:5px;}
QListWidget::item:selected{background:#d7eeee;color:#105952;}
QLabel#brand {font:bold 22px 'Noto Sans';color:#163b49;}
QLabel#overline {font:bold 11px 'Noto Sans';color:#12736d;letter-spacing:1px;}
QTabBar::tab{padding:8px;background:#e8edf2;}
QTabBar::tab:selected{background:white;color:#126c67;}
QDockWidget::title {background:#e8eef2;padding:6px;font-weight:bold;}
QToolButton:pressed,QPushButton:pressed {background:#b1dcd6;}
QMenu::item:selected{background:#cdebe6;color:#18394a;}
QSplitter::handle{background:#dae1e8;}
"""


def title(s, style="overline"):
    a = QLabel(s)
    a.setObjectName(style)
    return a


def pane():
    w = QWidget()
    w.setObjectName("panel")
    return w, QVBoxLayout(w)


class Art(QGraphicsRectItem):
    def __init__(self, app, o, master=False):
        super().__init__(rect(o))
        self.app = app
        self.o = o
        self.setVisible(not o.get("hidden"))
        self.setPos((o["x"] + app.dx) * S, o["y"] * S)
        self.setTransformOriginPoint(self.rect().center())
        self.setRotation(o["angle"])
        self.setPen(QPen(Qt.NoPen))
        if not master:
            self.setFlag(QGraphicsItem.ItemIsSelectable)
            self.setFlag(QGraphicsItem.ItemIsMovable, not o["locked"])

    def paint(self, p, opt, widget=None):
        self.app.paint.item(p, self.o, self.app.page.get("folio", self.app.n))
        if self.isSelected():
            p.setPen(QPen(QColor("#00a09a"), 0, Qt.DashLine))
            p.drawRect(self.rect())
            if not self.o["locked"]:
                p.fillRect(self.handle(), QColor("#00a09a"))
                p.setBrush(QColor("#00a09a"))
                p.drawEllipse(self.handle().translated(0, -self.handle().top()))

    def handle(self):
        a = 10 / self.app.view.transform().m11()
        return QRectF(self.rect().right() - a, self.rect().bottom() - a, a, a)

    def mousePressEvent(self, e):
        self.rotating = (
            self.isSelected()
            and not self.o["locked"]
            and self.handle().translated(0, -self.handle().top()).contains(e.pos())
        )
        if self.rotating:
            self.resizing = False
            self.startAngle = (
                self.rotation()
                + QLineF(self.mapToScene(self.rect().center()), e.scenePos()).angle()
            )
            e.accept()
            return
        self.resizing = (
            self.isSelected()
            and self.handle().contains(e.pos())
            and not self.o["locked"]
        )
        if self.resizing:
            e.accept()
        else:
            super().mousePressEvent(e)
            if self.o["group"]:
                for item in self.app.arts:
                    if item.o["group"] == self.o["group"]:
                        item.setSelected(True)

    def mouseMoveEvent(self, e):
        if self.rotating:
            angle = (
                self.startAngle
                - QLineF(self.mapToScene(self.rect().center()), e.scenePos()).angle()
            )
            if e.modifiers() & Qt.ShiftModifier:
                angle = round(angle / 15) * 15
            self.o["angle"] = angle % 360
            self.setRotation(self.o["angle"])
            return
        if self.resizing:
            w, h = e.pos().x() / S, e.pos().y() / S
            if self.app.snap.isChecked():
                w, h = round(w), round(h)
            self.o.update(w=max(0.1, w), h=max(0.1, h))
            self.setRect(rect(self.o))
        else:
            super().mouseMoveEvent(e)
            if (
                self.app.smart.isChecked()
                and len(self.app.selected()) == 1
                and not self.o["locked"]
            ):
                r = self.sceneBoundingRect()
                bounds = [a.sceneBoundingRect() for a in self.app.arts if a is not self]
                w, h = size(self.app.doc["config"], self.app.page)
                bounds.append(QRectF(0, 0, w * S, h * S))
                for axis, v in self.app.page.get("customGuides", []):
                    bounds.append(
                        QRectF(v * S, 0, 0, h * S)
                        if axis == "x"
                        else QRectF(0, v * S, w * S, 0)
                    )
                self.app.statusBar().showMessage(
                    f"X {r.left()/S:.2f}  Y {r.top()/S:.2f}   •   Right {w-r.right()/S:.2f}  Bottom {h-r.bottom()/S:.2f} mm"
                )

                def snap(get):
                    dist = min(
                        (x - y for b in bounds for x in get(b) for y in get(r)), key=abs
                    )
                    return (
                        dist if abs(dist) * self.app.view.transform().m11() < 4 else 0
                    )

                self.moveBy(
                    snap(lambda b: [b.left(), b.center().x(), b.right()]),
                    snap(lambda b: [b.top(), b.center().y(), b.bottom()]),
                )

    def mouseReleaseEvent(self, e):
        super().mouseReleaseEvent(e)
        if self.resizing:
            self.setTransformOriginPoint(self.rect().center())
        for a in self.app.selected():
            if a.o["locked"]:
                continue
            x, y = a.x() / S - self.app.dx, a.y() / S
            if self.app.snap.isChecked() and not self.resizing:
                x, y = round(x), round(y)
                a.setPos((x + self.app.dx) * S, y * S)
            a.o.update(x=x, y=y)
        self.app.commit()
        self.app.props()

    def mouseDoubleClickEvent(self, e):
        if self.o["kind"] == "Text" and not self.o["locked"]:
            QTimer.singleShot(0, self.app.edit_text)
        else:
            super().mouseDoubleClickEvent(e)


class MoveList(QListWidget):
    def __init__(self, studio, layers=False):
        super().__init__()
        self.studio = studio
        self.layers = layers
        self.setDragDropMode(QAbstractItemView.InternalMove)
        self.setDefaultDropAction(Qt.MoveAction)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not self.layers and self.count() and not self.signalsBlocked():
            self.studio.thumbs()

    def dropEvent(self, event):
        a = self.studio
        index = self.indexAt(event.position().toPoint()).row()
        if index < 0 or event.source() != self:
            return
        src = self.currentRow()
        if src < 0 or src == index:
            return
        if self.layers:
            items = a.page["items"]
            i, j = len(items) - 1 - src, len(items) - 1 - index
            items.insert(j, items.pop(i))
            a.change([j])
        elif (
            a.mode.currentIndex() == 0
            and a.seq[src]["section"] == a.seq[index]["section"]
        ):
            a.page_op(index - src)
        event.ignore()


class Canvas(QGraphicsView):
    def __init__(self, app):
        super().__init__(app.scene)
        self.app = app
        self.setBackgroundBrush(QColor("#dfe5eb"))
        self.setRenderHints(
            QPainter.Antialiasing
            | QPainter.TextAntialiasing
            | QPainter.SmoothPixmapTransform
        )
        self.setAcceptDrops(True)
        self.setDragMode(QGraphicsView.RubberBandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)

    def keyPressEvent(self, e):
        directions = {
            Qt.Key_Left: (-1, 0),
            Qt.Key_Right: (1, 0),
            Qt.Key_Up: (0, -1),
            Qt.Key_Down: (0, 1),
        }
        if e.key() in directions and self.app.selected():
            step = (
                5
                if e.modifiers() & Qt.ShiftModifier
                else 0.1 if e.modifiers() & Qt.ControlModifier else 1
            )
            x, y = directions[e.key()]
            self.app.nudge(x * step, y * step)
            e.accept()
            return
        super().keyPressEvent(e)

    dragGuide = None

    def mousePressEvent(self, e):
        a = self.app
        p = self.mapToScene(e.position().toPoint()) / S
        if e.button() == Qt.LeftButton and a.doc:
            if a.guides.isChecked():
                w, h = size(a.doc["config"], a.page)
                axis = (
                    "x"
                    if -10 < p.y() < -3 and 0 <= p.x() <= w
                    else "y" if -13 < p.x() < -4 and 0 <= p.y() <= h else None
                )
                if axis:
                    guides = a.page.setdefault("customGuides", [])
                    self.dragGuide = len(guides)
                    guides.append([axis, p.x() if axis == "x" else p.y()])
                    return
                for i, (axis, v) in enumerate(a.page.get("customGuides", [])):
                    if (
                        abs((p.x() if axis == "x" else p.y()) - v)
                        * S
                        * self.transform().m11()
                        < 4
                    ):
                        self.dragGuide = i
                        return
            if a.neighbour and a.neighbour[0].contains(p * S):
                a.list.setCurrentRow(a.neighbour[1])
                return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self.dragGuide is not None:
            g = self.app.page["customGuides"][self.dragGuide]
            q = self.mapToScene(e.position().toPoint()) / S
            g[1] = round(q.x() if g[0] == "x" else q.y(), 1)
            self.app.statusBar().showMessage(f"Guide {g[0]}   {g[1]} mm")
            self.viewport().update()
            return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if self.dragGuide is not None:
            a = self.app
            g = a.page["customGuides"]
            axis, v = g[self.dragGuide]
            if not 0 <= v <= size(a.doc["config"], a.page)[axis == "y"]:
                g.pop(self.dragGuide)
            self.dragGuide = None
            self.viewport().update()
            a.commit()
            return
        super().mouseReleaseEvent(e)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dragMoveEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        pos = self.mapToScene(e.position().toPoint())
        for i, url in enumerate(e.mimeData().urls()):
            if url.isLocalFile():
                try:
                    self.app.add(
                        "Image",
                        url.toLocalFile(),
                        (pos.x() / S - self.app.dx + i * 3, pos.y() / S + i * 3),
                    )
                except Exception as ex:
                    QMessageBox.warning(self, "Artwork", str(ex))
        e.acceptProposedAction()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.app.autoFit:
            self.app.fit()

    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier:
            self.app.zoom(1.15 if e.angleDelta().y() > 0 else 1 / 1.15)
        else:
            super().wheelEvent(e)

    def drawForeground(self, p, r):
        a = self.app
        if not a.guides.isChecked() or not a.doc:
            return
        c = a.doc["config"]
        w, h = size(c, a.page)
        m = c["margin"]
        t = c["turn"] if a.page.get("guides") and c["cover"] == "Hardcover" else 0
        p.save()
        p.setPen(QPen(QColor("#cf6d52"), 0, Qt.DashLine))
        p.drawRect(QRectF(0, 0, w * S, h * S))
        p.setPen(QPen(QColor("#329eaa"), 0, Qt.DashLine))
        p.drawRect(
            QRectF(
                (m + a.dx) * S,
                m * S,
                (w - 2 * m - (0 if "w" in a.page else c["gutter"])) * S,
                (h - 2 * m) * S,
            )
        )
        binding = a.doc.get("layout", {}).get("bindingMethod")
        if binding in ("Wire-O", "Spiral") and "w" not in a.page:
            spacing = 25.4 / (3 if binding == "Wire-O" else 4)
            count = int((h - 12) / spacing)
            for j in range(count):
                p.drawEllipse(
                    QPointF(
                        (5 if a.n % 2 else w - 5) * S,
                        (h / 2 + (j - (count - 1) / 2) * spacing) * S,
                    ),
                    2 * S,
                    2 * S,
                )
        for x in a.page.get("guides", []):
            p.drawLine(QLineF(x * S, 0, x * S, h * S))
        if t:
            for y in [t, h - t]:
                p.drawLine(QLineF(0, y * S, w * S, y * S))
        if c.get("baseline", 0) >= 0.1:
            p.setPen(QPen(QColor(72, 120, 190, 95), 0, Qt.DotLine))
            for i in range(int((h - 2 * m) / c["baseline"]) + 1):
                y = (m + i * c["baseline"]) * S
                p.drawLine(QLineF(m * S, y, (w - m) * S, y))
        p.setPen(QPen(QColor("#9852c0"), 0, Qt.DashLine))
        for axis, v in a.page.get("customGuides", []):
            p.drawLine(
                QLineF(v * S, 0, v * S, h * S)
                if axis == "x"
                else QLineF(0, v * S, w * S, v * S)
            )
        p.setPen(QColor("#63798a"))
        f = QFont("Noto Sans")
        f.setPixelSize(24)
        p.setFont(f)
        for x in range(0, int(w) + 1, 10):
            p.drawText(QPointF(x * S, -50), str(x))
        for y in range(0, int(h) + 1, 10):
            p.drawText(QPointF(-95, y * S), str(y))
        p.restore()


class Studio(QMainWindow):
    def __init__(self, home=None):
        super().__init__()
        self.home = home or Path(
            QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation)
        )
        self.home.mkdir(parents=True, exist_ok=True)
        self.recovery = self.home / f"recovery-{uuid.uuid4().hex}.omega"
        self.guard = QLockFile(str(self.recovery) + ".lock")
        self.guard.tryLock(0)
        self.host = None
        self.db = sqlite3.connect(self.home / "library.db")
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS library(path TEXT PRIMARY KEY, template INTEGER)"
        )
        self.resize(1390, 900)
        self.setWindowTitle("Omega Design Studio")
        self.doc = None
        self.autoFit = True
        self.dirty = False
        self.pending_backup = False
        self.clip = []
        self.assets = {}
        self.stack = QStackedWidget()
        self.setCentralWidget(self.stack)
        home, layout = pane()
        layout.setContentsMargins(64, 48, 64, 48)
        layout.addWidget(title("OMEGA     /     PRINT STUDIO"))
        layout.addWidget(title("Design Studio", "brand"))
        layout.addSpacing(22)
        b = button("+   New project", self.new)
        b.setObjectName("primary")
        layout.addWidget(
            row(
                b,
                button("Browse all designs…", lambda: gallery(self)),
                button("Open project…", self.open_file),
            )
        )
        layout.addSpacing(20)
        layout.addWidget(title("START FROM A TEMPLATE"))
        cards = QHBoxLayout()
        for kind, name, theme in [
            ("Daily", "Daily diary", "Meridian"),
            ("Week spread", "Weekly planner", "Afterglow"),
            ("Monthly", "Month planner", "Monsoon"),
            ("Ruled", "Notebook", "Bamboo"),
            ("Four-line", "Handwriting", "Lotus"),
            ("Corporate", "Notepad", "Lagoon"),
        ]:
            preview = generate(
                dict(
                    defaults(),
                    kind=kind,
                    theme=theme,
                    cover="Separate",
                    count=16,
                    title=name,
                )
            )
            tile = QToolButton()
            tile.setText(name)
            tile.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            tile.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
            tile.setIconSize(QSize(109, 155))
            tile.setIcon(
                QIcon(
                    QPixmap.fromImage(
                        Paint(preview, {}).raster(preview["covers"][0], 1, 65)
                    )
                )
            )
            tile.clicked.connect(lambda _, k=kind, t=theme, n=name: self.new(k, t, n))
            cards.addWidget(tile)
        layout.addLayout(cards)
        layout.addSpacing(16)
        self.recent = QListWidget()
        self.templates = QListWidget()
        for l in [self.recent, self.templates]:
            l.itemDoubleClicked.connect(lambda i: self.read(*i.data(Qt.UserRole)))
        layout.addWidget(row(title("RECENT PROJECTS"), title("SAVED TEMPLATES")))
        layout.addWidget(row(self.recent, self.templates), 1)
        layout.addWidget(QLabel("Double-click a project or template to open it."))
        self.stack.addWidget(scroll(home))
        self.library()
        self.scene = QGraphicsScene(self)
        self.view = Canvas(self)
        splitter = QSplitter()
        self.stack.addWidget(splitter)
        left, l = pane()
        left.setMinimumWidth(205)
        l.addWidget(title("DOCUMENT"))
        self.mode = combo(["Interior", "Cover", "Master"])
        self.mode.currentIndexChanged.connect(lambda: self.pages(0, remember=True))
        l.addWidget(self.mode)
        self.sectionButton = button("Sections…", self.sections)
        l.addWidget(self.sectionButton)
        self.jump = QComboBox()
        self.jump.activated.connect(
            lambda index: self.list.setCurrentRow(self.jump.itemData(index))
        )
        l.addWidget(self.jump)
        self.list = MoveList(self)
        self.list.setIconSize(QSize(48, 64))
        self.list.currentRowChanged.connect(self.goto)
        self.list.verticalScrollBar().valueChanged.connect(self.thumbs)
        l.addWidget(self.list)
        self.pagebuttons = [
            row(
                button("+ Add", self.insert),
                button("Copy", lambda: self.page_op("copy")),
                button("Delete", lambda: self.page_op("delete")),
            ),
            row(
                button("Move up", lambda: self.page_op(-1)),
                button("Down", lambda: self.page_op(1)),
            ),
        ]
        for controls in self.pagebuttons:
            l.addWidget(controls)

        splitter.addWidget(self.view)
        right, l = pane()
        right.setMinimumWidth(280)
        l.addWidget(title("PROPERTIES    /    MM"))
        self.form = QFormLayout()
        self.form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        panel = QWidget()
        panel.setLayout(self.form)
        l.addWidget(scroll(panel), 3)
        l.addWidget(title("LAYERS   •   FRONT TO BACK"))
        self.layers = MoveList(self, True)
        self.layers.itemClicked.connect(
            lambda i: self.select(len(self.arts) - 1 - self.layers.row(i))
        )
        l.addWidget(self.layers, 1)
        l.addWidget(
            row(
                button("Rename", lambda: self.layer_edit(False)),
                button("Hide / show", lambda: self.layer_edit(True)),
            )
        )
        l.addWidget(
            row(
                button("Raise", lambda: self.layer(1)),
                button("Lower", lambda: self.layer(-1)),
                button("Lock / free", self.lock),
            )
        )
        self.docks = []
        menu = self.menuBar().addMenu("Workspace")
        for name, widget, area in [
            ("Pages", left, Qt.LeftDockWidgetArea),
            ("Properties and layers", right, Qt.RightDockWidgetArea),
        ]:
            dock = QDockWidget(name, self)
            dock.setWidget(widget)
            self.addDockWidget(area, dock)
            self.docks.append(dock)
            menu.addAction(dock.toggleViewAction())
        self.resizeDocks(self.docks, [230, 320], Qt.Horizontal)
        self.scene.selectionChanged.connect(self.props)
        self.toolbar = self.addToolBar("Design")
        self.toolbar.setMovable(True)
        self.toolbar.hide()
        file = self.menuBar().addMenu("&File")
        edit = self.menuBar().addMenu("&Edit")
        add = self.menuBar().addMenu("&Insert")
        export = self.menuBar().addMenu("&Output")

        self.commands = {}

        def action(menu, s, fn, key="", tool=False):
            a = menu.addAction(s)
            ident = menu.title().replace("&", "") + " / " + s
            self.commands[ident] = (a, key)
            a.setShortcut(
                QSettings("Omega", "Design Studio").value("keys/" + ident, key)
            )
            a.triggered.connect(lambda: fn())
            if tool:
                self.toolbar.addAction(a)
            return a

        action(menu, "Keyboard shortcuts…", self.shortcuts)
        self.facing = action(edit, "Facing pages", lambda: self.refresh(), "F6")
        self.facing.setCheckable(True)
        action(edit, "Scale selection…", self.scale_selection, "Ctrl+Shift+R")
        action(edit, "Clear page guides", self.clear_guides)
        action(menu, "Focus mode", lambda: self.workspace("Focus"), "F8")
        action(menu, "Standard workspace", lambda: self.workspace("Standard"), "F9")
        action(menu, "Canvas and layers", lambda: self.workspace("Layers"))
        action(file, "Design collection…", lambda: gallery(self))
        action(file, "New…", self.new, "Ctrl+N")
        action(file, "Open…", self.open_file, "Ctrl+O")
        action(file, "Dashboard", self.dashboard)
        action(file, "Run self-test", lambda: diagnostics(self))
        action(file, "Print calibration PDF…", lambda: proof_sheet(self))
        action(file, "Save", self.write, "Ctrl+S", True)
        action(file, "Save as…", lambda: self.write(True), "Ctrl+Shift+S")
        action(file, "Save template…", lambda: self.write(True, True))
        action(edit, "Undo", lambda: self.undo(-1), "Ctrl+Z", True)
        action(edit, "Redo", lambda: self.undo(1), "Ctrl+Y", True)
        for name, fn, key in [
            ("Delete", self.remove, "Delete"),
            ("Duplicate", self.duplicate, "Ctrl+D"),
            ("Copy", self.copy, "Ctrl+C"),
            ("Paste", self.paste, "Ctrl+V"),
            ("Group", lambda: self.group(True), "Ctrl+G"),
            ("Ungroup", lambda: self.group(False), "Ctrl+Shift+G"),
        ]:
            action(edit, name, fn, key)
        for key in ["Left", "Center", "Right", "Top", "Middle", "Bottom"]:
            action(edit, "Align " + key, lambda k=key: self.align(k))
        self.toolbar.addSeparator()
        for k in [
            "Text",
            "Image",
            "Rectangle",
            "Ellipse",
            "Line",
            "Table",
            "Border",
            "Calendar",
        ]:
            action(
                add,
                k,
                lambda kind=k: self.add(kind),
                "",
                k in ["Text", "Image", "Rectangle", "Line", "Table"],
            )
        self.toolbar.addSeparator()
        action(
            edit, "Design colours…", lambda: Colours(self).exec(), "Ctrl+Shift+K", True
        )
        action(add, "Ruling…", self.edit_ruling, "", True)
        action(add, "Vector path…", lambda: vector_edit(self), "", True)
        action(export, "3D binding…", lambda: book_dialog(self), "Ctrl+3", True)
        production = self.menuBar().addMenu("&Prepress")
        action(
            production,
            "Sheet imposition…",
            lambda: PressDialog(self).exec(),
            "Ctrl+Shift+P",
        )
        action(production, "PDF/X export…", lambda: press_export(self))
        action(production, "Personalise from CSV…", lambda: batch(self))
        action(export, "Preview", self.preview, "Ctrl+P", True)
        action(export, "Preflight", self.inspect, "", True)
        action(export, "Verify exported PDF…", self.verify_pdf)
        action(export, "Printer ICC…", self.icc)
        action(export, "Clear ICC", lambda: self.icc(True))
        for k in ["Interior PDF", "Cover PDF", "Proof PDF", "PNG", "JPEG"]:
            action(
                export,
                k,
                lambda kind=k: self.output(kind),
                "",
                k in ["Interior PDF", "Cover PDF"],
            )
        action(add, "Spine title…", self.spine_caption)
        self.baseline = action(edit, "Baseline grid…", self.set_baseline)
        self.guides = check("Guides", True)
        self.smart = check("Smart align", True)
        self.snap = check("Snap 1 mm", False)
        self.guides.toggled.connect(self.view.viewport().update)
        self.statusBar().addPermanentWidget(
            row(
                self.guides,
                self.smart,
                self.snap,
                button("−", lambda: self.zoom(0.8)),
                button("Fit", self.fit),
                button("+", lambda: self.zoom(1.25)),
            )
        )
        self.statusBar().hide()
        action(production, "Paper thickness and spine…", lambda: caliper_dialog(self))
        publish = self.menuBar().addMenu("Publishing")
        publishing.register(self, publish, action)

        def invoke(fn):
            try:
                fn(self)
            except Exception as e:
                QMessageBox.warning(self, "Studio", str(e))

        action(
            production, "Create proof package…", lambda: invoke(proofing.create_pack)
        )
        action(
            production, "Verify proof package…", lambda: invoke(proofing.verify_pack)
        )
        action(
            publish, "Compare calendar sources…", lambda: invoke(proofing.audit_dialog)
        )
        action(
            production, "Attach proof reports…", lambda: invoke(proofing.attach_dialog)
        )
        action(
            production,
            "Record physical measurements…",
            lambda: invoke(proofing.measure_dialog),
        )
        action(production, "Assign ink or finish…", lambda: invoke(inks.assign))
        action(production, "Named separations PDF…", lambda: invoke(inks.export))
        action(production, "CMYK and ink coverage…", lambda: invoke(inks.channels))
        action(publish, "New yearly edition…", lambda: invoke(publishing.regenerate))
        self.menus = [edit, add, export, production, publish]
        self.toggle(False)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.autosave)
        self.timer.start(30000)

    def toggle(self, on):
        self.stack.setCurrentIndex(int(on))
        self.toolbar.setVisible(on)
        for dock in self.docks:
            dock.setVisible(on)
        self.statusBar().setVisible(on)
        for menu in self.menus:
            menu.setEnabled(on)

    def recover(self):
        for path in list(self.home.glob("recovery*.omega")):
            guard = QLockFile(str(path) + ".lock")
            if not guard.tryLock(0):
                continue
            try:
                d, assets = load(path)
                if (
                    QMessageBox.question(
                        self, "Recovery", f"Recover {d['config']['title']}?"
                    )
                    == QMessageBox.Yes
                ):
                    target = self.host.create() if self.host and self.doc else self
                    target.start(d, assets)
                    target.backup()
                    if target.recovery.exists():
                        path.unlink(missing_ok=True)
            except Exception as ex:
                QMessageBox.warning(self, "Recovery", str(ex))
            finally:
                guard.unlock()

    def autosave(self):
        if self.dirty and (self.pending_backup or not self.recovery.exists()):
            self.backup()

    def backup(self):
        if self.dirty:
            try:
                save(self.recovery, self.doc, self.assets)
                self.pending_backup = False
            except Exception as e:
                self.statusBar().showMessage("Recovery failed • " + str(e))

    def library(self):
        self.recent.clear()
        self.templates.clear()
        for path, t in self.db.execute("SELECT * FROM library ORDER BY rowid DESC"):
            if Path(path).exists():
                i = QListWidgetItem(
                    Path(path).stem + "\n" + path, self.templates if t else self.recent
                )
                i.setData(Qt.UserRole, (path, t))

    def remember(self, path, t):
        self.db.execute(
            "INSERT OR REPLACE INTO library VALUES(?,?)", (str(path), int(t))
        )
        self.db.commit()

    def confirm(self):
        if not self.dirty:
            return True
        answer = QMessageBox.question(
            self,
            "Unsaved changes",
            "Save this project?",
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel,
        )
        return answer == QMessageBox.Discard or (
            answer == QMessageBox.Save and self.write()
        )

    def closeEvent(self, e):
        if self.confirm():
            self.recovery.unlink(missing_ok=True)
            self.guard.unlock()
            self.timer.stop()
            self.db.close()
            self.scene.blockSignals(True)
            e.accept()
        else:
            e.ignore()

    def dashboard(self):
        if self.confirm():
            self.dirty = False
            self.doc = self.path = self.paint = self.page = self.saved_state = None
            self.assets = {}
            self.seq, self.arts, self.history, self.clip = [], [], [], []
            with QSignalBlocker(self.scene), QSignalBlocker(self.list):
                self.scene.clear()
                self.list.clear()
            self.recovery.unlink(missing_ok=True)
            self.toggle(False)
            self.library()
            self.setWindowTitle("Omega Design Studio")

    def new(self, kind="Daily", theme="Classic", name=None):
        dialog = Setup(
            self,
            dict(
                defaults(),
                kind=kind,
                theme=theme,
                title=name or (theme if theme != "Classic" else "My journal"),
            ),
        )
        if dialog.exec():
            if self.doc and self.host:
                self.host.create().start(dialog.doc, {})
            elif self.confirm():
                self.start(dialog.doc, {})

    def open_file(self):
        path = QFileDialog.getOpenFileName(
            self, "Open project", "", "Omega (*.omega *.otpl)"
        )[0]
        if path:
            self.read(path, path.lower().endswith(".otpl"))

    @staticmethod
    def same_file(a, b):
        if not a or not b:
            return False
        if os.path.normcase(os.path.realpath(a)) == os.path.normcase(
            os.path.realpath(b)
        ):
            return True
        try:
            return os.path.samefile(a, b)
        except OSError:
            return False

    def editor_for(self, path):
        tabs = (
            (self.host.widget(i) for i in range(self.host.count()))
            if self.host
            else [self]
        )
        return next(
            (tab for tab in tabs if tab.doc and self.same_file(tab.path, path)), None
        )

    def read(self, path, template=False):
        try:
            if not template:
                editor = self.editor_for(path)
                if editor:
                    if self.host:
                        self.host.setCurrentWidget(editor)
                    editor.statusBar().showMessage(
                        "Already open • showing your current edits", 5000
                    )
                    return
            d, a, revision = snapshot(path)
            if self.host and self.doc or self.confirm():
                target = self.host.create() if self.doc and self.host else self
                target.start(d, a, None if template else path, revision)
                if path != self.recovery:
                    self.remember(path, template)
        except Exception as e:
            QMessageBox.warning(self, "Open failed", str(e))

    def conflict(self, path, exists, current):
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle("Check before saving")
        box.setTextFormat(Qt.PlainText)
        reason = (
            (
                "This file changed outside this tab."
                if current
                else "This file already exists."
            )
            if exists
            else "This file was moved or deleted."
        )
        box.setText(reason + "\n" + str(path))
        box.setInformativeText(
            "Save As keeps both versions. Overwrite replaces the file on disk."
            if exists
            else "Save As lets you choose a different location."
        )
        other = box.addButton("Save As…", QMessageBox.ActionRole)
        replace = box.addButton(
            "Overwrite" if exists else "Recreate", QMessageBox.DestructiveRole
        )
        box.setDefaultButton(box.addButton(QMessageBox.Cancel))
        box.exec()
        if box.clickedButton() is other:
            return "as"
        return "replace" if box.clickedButton() is replace else "cancel"

    def write(self, ask=False, template=False):
        if not self.doc:
            return False
        ext = ".otpl" if template else ".omega"
        path = self.path
        try:
            while True:
                if ask or template or not path:
                    path = QFileDialog.getSaveFileName(
                        self,
                        "Save",
                        self.doc["config"]["title"] + ext,
                        "Omega (*" + ext + ")",
                        options=QFileDialog.DontConfirmOverwrite,
                    )[0]
                    if not path:
                        return False
                    if not path.lower().endswith(ext):
                        path += ext
                editor = self.editor_for(path)
                if editor and (editor is not self or template):
                    QMessageBox.warning(
                        self,
                        "Already open",
                        "This project is open. Choose a different filename with Save As.",
                    )
                    return False
                current = editor is self
                path = os.path.realpath(self.path if current else path)
                expected = fingerprint(path)
                if expected == (self.revision if current else None):
                    break
                decision = self.conflict(path, expected is not None, current)
                if decision == "replace":
                    break
                if decision != "as":
                    return False
                ask = True
            guard = QLockFile(path + ".save.lock")
            if not guard.tryLock(0):
                raise RuntimeError(
                    "Cannot lock this file. Check folder permissions or wait for another save to finish and try again."
                )
            try:
                revision = save(path, self.doc, self.assets, expected=expected)
            finally:
                guard.unlock()
            if not template:
                self.path = path
                self.revision = revision
                self.saved_state = self.history[self.index][0], self.assets.get(
                    "press.icc"
                )
                self.dirty = False
                self.recovery.unlink(missing_ok=True)
                self.caption()
            self.remember(path, template)
            return True
        except Exception as e:
            QMessageBox.warning(self, "Save failed", str(e))
            return False

    def start(self, d, a, path=None, revision=None):
        if design_only(d):
            path = None
        legacy = "units" not in d
        if legacy:
            rebind(d)
            if path:
                QMessageBox.information(
                    self,
                    "Print sections",
                    "Existing interior pages are now the main section. Fly pages and any required blanks have been added. Save as a new project to keep the original.",
                )
                path = None
        else:
            validate_sections(d)
        if upgrade_diary(d):
            path = None
        self.revision = (revision or fingerprint(path)) if path else None
        self.doc, self.assets, self.path = d, a, path
        self.clip = []
        self.paint = Paint(d, a)
        self.saved_state = None
        self.history = []
        self.index = -1
        self.mode.blockSignals(True)
        self.mode.setCurrentIndex(0)
        self.mode.blockSignals(False)
        self.toggle(True)
        self.pages(main_start(d))
        self.commit()
        if path:
            self.saved_state = self.history[self.index][0], self.assets.get("press.icc")
        self.dirty = not path
        self.caption()
        self.fit()

    def caption(self):
        self.setWindowTitle(
            ("* " if self.dirty else "")
            + self.doc["config"]["title"]
            + "    •    Omega Design Studio"
        )

    def commit(self):
        if self.page.get("padding") and self.page["items"]:
            for prev in self.seq[: self.n - 1]:
                if prev.get("section") == self.page["section"] and prev.pop(
                    "padding", False
                ):
                    prev["name"] = "Notes"
            self.page.pop("padding")
            self.page["name"] = "Notes"
            self.list.currentItem().setText(
                f"{self.n}   {self.page['section']}  {self.page['folio']}\nNotes"
            )
        # Snapshot only at edit boundaries. Compress repetitive diary pages and
        # keep the undo budget in bytes, independent of the scripts used.
        data = zlib.compress(json.dumps(self.doc, ensure_ascii=False).encode(), 1)
        if (
            self.history
            and data == self.history[self.index][0]
            and self.history[self.index][3] == self.assets.get("press.icc")
        ):
            return
        self.history = self.history[: self.index + 1]
        self.history.append(
            (
                data,
                self.mode.currentIndex(),
                self.list.currentRow(),
                self.assets.get("press.icc"),
            )
        )
        self.history = self.history[-40:]
        total = sum(len(entry[0]) for entry in self.history)
        while total > 50_000_000 and len(self.history) > 2:
            total -= len(self.history.pop(0)[0])
        self.index = len(self.history) - 1
        self.dirty = True
        self.pending_backup = True
        self.caption()
        if self.list.currentItem():
            self.list.currentItem().setIcon(QIcon())
        self.thumbs()

    def undo(self, step):
        if not 0 <= self.index + step < len(self.history):
            return
        self.index += step
        data, mode, i, profile = self.history[self.index]
        if profile is None:
            self.assets.pop("press.icc", None)
        else:
            self.assets["press.icc"] = profile
        self.doc = json.loads(zlib.decompress(data))
        self.paint = Paint(self.doc, self.assets)
        self.mode.blockSignals(True)
        self.mode.setCurrentIndex(mode)
        self.mode.blockSignals(False)
        self.pages(i)
        self.dirty = (data, profile) != self.saved_state
        self.pending_backup = self.dirty
        if not self.dirty:
            try:
                self.recovery.unlink(missing_ok=True)
            except OSError as error:
                self.statusBar().showMessage("Recovery cleanup failed • " + str(error))
        self.caption()

    def pages(self, i=0, *, remember=False):
        for controls in self.pagebuttons:
            controls.setVisible(self.mode.currentIndex() == 0)
        self.seq = [
            self.doc["pages"],
            self.doc["covers"],
            [self.doc["master"], *self.doc.get("masters", {}).values()],
        ][self.mode.currentIndex()]
        self.jump.setVisible(self.mode.currentIndex() == 0)
        self.jump.clear()
        if self.mode.currentIndex() == 0:
            offset = 0
            for section, count in section_counts(self.doc).items():
                if count:
                    self.jump.addItem(f"{section}   •   {count} pp", offset)
                offset += count
        self.list.blockSignals(True)
        self.list.verticalScrollBar().blockSignals(True)
        self.list.clear()
        for j, p in enumerate(self.seq):
            label = p["name"]
            if "section" in p:
                label = f"{p['section']}  {p['folio']}" + (
                    "\n" + label if label != p["section"] else ""
                )
            item = QListWidgetItem(f"{j+1}   {label}", self.list)
            item.setSizeHint(QSize(158, 72))
        self.list.setCurrentRow(min(i, len(self.seq) - 1))
        self.list.blockSignals(False)
        self.list.verticalScrollBar().blockSignals(False)
        # Structural changes rebuild the list before commit. Do not move
        # the old undo entry to a page that exists only in the next state.
        self.goto(self.list.currentRow(), remember=remember)

    def thumbs(self):
        if not self.doc or not self.list.count():
            return
        start = max(0, self.list.indexAt(QPoint(4, 4)).row())
        visible = max(1, self.list.viewport().height() // 72 + 3)
        for i in range(start, min(len(self.seq), start + visible)):
            item = self.list.item(i)
            if item and item.icon().isNull():
                page = self.seq[i]
                im = self.paint.raster(
                    page, i + 1, 1800 / max(size(self.doc["config"], page))
                )
                item.setIcon(QIcon(QPixmap.fromImage(im)))

    def goto(self, i, *, remember=True):
        if i < 0:
            return
        self.n = i + 1
        self.page = self.seq[i]
        if self.mode.currentIndex() == 0:
            self.jump.setCurrentIndex(self.jump.findData(i + 1 - self.page["folio"]))
        fixed = self.page.get("section") in FLIES
        for controls in self.pagebuttons:
            controls.setEnabled(not fixed)
        self.sectionButton.setText(f"Sections…   {len(self.doc['pages'])} pp")
        if remember and self.index >= 0:
            self.history[self.index] = (
                self.history[self.index][0],
                self.mode.currentIndex(),
                i,
                self.history[self.index][3],
            )
        self.refresh()
        self.thumbs()

    def refresh(self, indices=()):
        self.scene.blockSignals(True)
        self.scene.clear()
        c = self.doc["config"]
        self.dx = shift(c, self.page, self.n)
        w, h = size(c, self.page)
        b = c["bleed"]
        self.view.dragGuide = None
        self.neighbour = None
        area = QRectF(-130, -100, w * S + 230, h * S + 200)
        step = 1 if self.n % 2 == 0 else -1
        j = self.n - 1 + step
        if (
            self.facing.isChecked()
            and self.mode.currentIndex() == 0
            and 0 <= j < len(self.seq)
        ):
            offset = step * (w + 2 * b + 5) * S
            im = self.paint.raster(self.seq[j], j + 1, 30000 / max(w, h))
            other = self.scene.addPixmap(QPixmap.fromImage(im))
            other.setTransformationMode(Qt.SmoothTransformation)
            other.setScale(w * S / im.width())
            other.setPos(offset, 0)
            self.neighbour = (other.sceneBoundingRect(), j)
            area = area.united(area.translated(offset, 0))
        self.scene.setSceneRect(area)
        self.scene.addRect(
            -b * S,
            -b * S,
            (w + 2 * b) * S,
            (h + 2 * b) * S,
            QPen(Qt.NoPen),
            QBrush(Qt.white),
        )
        self.arts = []
        if self.mode.currentIndex() == 0 and uses_master(self.page):
            for o in master_for(self.doc, self.page)["items"]:
                self.scene.addItem(Art(self, o, True))
        self.layers.clear()
        for i, o in enumerate(self.page["items"]):
            a = Art(self, o)
            self.arts.append(a)
            self.scene.addItem(a)
            a.setSelected(i in indices)
            self.layers.insertItem(
                0,
                ("• " if o["locked"] else "")
                + ("[hidden] " if o.get("hidden") else "")
                + (o.get("layerName") or o["kind"])
                + "  "
                + o.get("text", "")[:18],
            )
        self.scene.blockSignals(False)
        self.props()
        if self.autoFit:
            self.fit()
        self.statusBar().showMessage(
            f"{self.page['name']}    /    {self.n} of {len(self.seq)}     •     {w:g} × {h:g} mm     •     {b:g} mm bleed"
        )

    def fit(self):
        self.autoFit = True
        self.view.fitInView(self.scene.sceneRect(), Qt.KeepAspectRatio)

    def zoom(self, s):
        self.autoFit = False
        if 0.03 < self.view.transform().m11() * s < 12:
            self.view.scale(s, s)

    def selected(self):
        return [a for a in self.arts if a.isSelected()]

    def select(self, i):
        self.scene.clearSelection()
        self.arts[i].setSelected(True)

    def change(self, indices=()):
        self.refresh(indices)
        self.commit()

    def props(self):
        if not self.doc:
            return
        f = self.form
        while f.rowCount():
            f.removeRow(0)
        sel = self.selected()
        if not sel:
            c = self.doc["config"]
            f.addRow(title(self.page["name"], "brand"))
            f.addRow("Product", QLabel(c["kind"]))
            f.addRow("Calendar", QLabel(str(c["year"])))
            f.addRow("Binding", QLabel(c["cover"]))
            f.addRow("Interior", QLabel(str(len(self.doc["pages"])) + " pages"))
            f.addRow(
                "ICC",
                QLabel("Embedded" if "press.icc" in self.assets else "Generic CMYK"),
            )
            help = QLabel(
                "Select an object to edit it. Drag its corner to resize. Use Ctrl to select several objects.\n\nMaster items repeat on every interior page. Edit them in Master view."
            )
            help.setWordWrap(True)
            f.addRow(help)
            return
        if len(sel) > 1:
            f.addRow(QLabel(str(len(sel)) + " objects selected"))
            f.addRow(
                row(
                    button("Group", lambda: self.group(True)),
                    button("Ungroup", lambda: self.group(False)),
                )
            )
            for keys in [("Left", "Center", "Right"), ("Top", "Middle", "Bottom")]:
                f.addRow(row(*(button(k, lambda k=k: self.align(k)) for k in keys)))
            return
        a = sel[0]
        o = a.o
        self.layers.setCurrentRow(len(self.arts) - 1 - self.arts.index(a))
        f.addRow(title(o["kind"]))
        if "plate" in o:
            f.addRow("Spot / finish", QLabel(o["plate"]["name"]))
        if o["locked"]:
            f.addRow(button("Unlock", self.lock))
            return

        def update(key, value):
            if a not in self.arts:
                return
            o[key] = value
            a.setRect(rect(o))
            a.setPos((o["x"] + self.dx) * S, o["y"] * S)
            a.setTransformOriginPoint(a.rect().center())
            a.setRotation(o["angle"])
            a.update()
            self.commit()

        def field(k, lo=-3000, hi=3000, digits=2):
            v = num(o.get(k, 100), lo, hi, digits)
            v.valueChanged.connect(lambda value: update(k, value))
            return v

        f.addRow("X / Y", row(field("x"), field("y")))
        f.addRow("W / H", row(field("w", 0.05), field("h", 0.05)))
        f.addRow("Rotation", field("angle", -360, 360))
        f.addRow("Opacity %", field("opacity", 0, 100, 0))
        if o["kind"] in RULE_NAMES:
            f.addRow(button("Customise ruling…", self.edit_ruling))
            f.addRow("Pattern", QLabel(RULE_NAMES[o["kind"]]))
            f.addRow("Pitch", QLabel(f'{o["spacing"]:g} mm'))
            f.addRow("Stroke", QLabel(f'{o["weight"]:g} mm'))
            return
        if o["kind"] == "Path":
            f.addRow(button("Edit path nodes…", lambda: vector_edit(self, a)))
        if "text" in o:
            f.addRow(button("Edit text…", self.edit_text))
            f.addRow(button("Style selected words…", lambda: self.format_words(o)))
            curve = num(o.get("arc", 0), -150, 150, 0)
            curve.valueChanged.connect(lambda v: update("arc", v))
            f.addRow("Arc (degrees)", curve)
            fam = QFontComboBox()
            fam.setCurrentFont(QFont(o["font"]))
            fam.currentFontChanged.connect(lambda v: update("font", v.family()))
            f.addRow(fam)
            bold = check("Bold", o["bold"])
            bold.toggled.connect(lambda v: update("bold", v))
            f.addRow("Size (pt)", row(field("size", 1, 500), bold))
            align = combo(["Left", "Center", "Right"], o["align"])
            align.currentTextChanged.connect(lambda v: update("align", v))
            f.addRow("Align", align)
            for k, name in [
                ("autoFit", "Shrink to fit"),
                ("liga", "Standard ligatures"),
                ("smcp", "Small capitals"),
                ("tnum", "Tabular figures"),
                ("italic", "Italic"),
                ("underline", "Underline"),
                ("caps", "Uppercase"),
                ("kerning", "Kerning"),
            ]:
                flag = check(name, o.get(k, k in ("kerning", "liga")))
                flag.toggled.connect(lambda v, key=k: update(key, v))
                f.addRow(flag)
            for k, name in [
                ("tracking", "Tracking (pt)"),
                ("wordSpace", "Word gap + (pt)"),
            ]:
                value = num(o.get(k, 0), -5, 30)
                value.valueChanged.connect(lambda v, key=k: update(key, v))
                f.addRow(name, value)
        for k, lo, hi, digits in [
            ("spacing", 0.5, 200, 2),
            ("weight", 0.03, 100, 2),
            ("rows", 1, 500, 0),
            ("cols", 1, 500, 0),
            ("month", 1, 12, 0),
        ]:
            if k in o and not (o["kind"] == "Cells" and k in ("rows", "cols")):
                f.addRow(k.capitalize(), field(k, lo, hi, digits))
        if "colour" in o:
            name = QLineEdit(o["colour"])

            def apply():
                s = name.text()
                try:
                    if s.startswith("cmyk "):
                        v = list(map(float, s.split()[1:]))
                        if len(v) != 4 or not all(0 <= x <= 100 for x in v):
                            raise ValueError
                    elif not QColor(s).isValid():
                        raise ValueError
                    update("colour", s)
                except ValueError:
                    name.setText(o["colour"])

            def pick():
                c = QColorDialog.getColor(self.paint.col(o["colour"]), self)
                if c.isValid():
                    name.setText(c.name())
                    apply()

            name.editingFinished.connect(apply)
            f.addRow(row(name, button("Colour…", pick)))
            f.addRow(QLabel("Hex or cmyk 0 0 0 100"))
        if "crop" in o:

            def crop():
                s, ok = QInputDialog.getText(
                    self,
                    "Crop image",
                    "Left, top, width, height in %",
                    text=", ".join(map(str, o["crop"])),
                )
                if ok:
                    try:
                        x, y, w, h = map(float, s.split(","))
                        if not (0 <= x < x + w <= 100 and 0 <= y < y + h <= 100):
                            raise ValueError
                        update("crop", [x, y, w, h])
                    except ValueError:
                        QMessageBox.warning(
                            self, "Crop", "Enter a region within 0–100%."
                        )

            f.addRow(button("Visual crop…", lambda: visual_crop(self, o, update)))
            f.addRow(button("Crop by percentage…", crop))

    def format_words(self, o):
        dialog = QDialog(self)
        dialog.setWindowTitle("Select words to style")
        layout = QVBoxLayout(dialog)
        sample = QPlainTextEdit(o["text"])
        sample.setReadOnly(True)
        layout.addWidget(sample)
        family = QFontComboBox()
        family.setCurrentFont(font(o))
        colour = QLineEdit(self.paint.col(o["colour"]).name())
        layout.addWidget(row(family, colour))

        def apply():
            cursor = sample.textCursor()
            if not cursor.hasSelection() or not QColor(colour.text()).isValid():
                return QMessageBox.warning(
                    dialog, "Text", "Select a range and enter a valid colour."
                )
            o.setdefault("spans", []).append(
                dict(
                    start=cursor.selectionStart(),
                    length=cursor.selectionEnd() - cursor.selectionStart(),
                    font=family.currentFont().family(),
                    colour=colour.text(),
                )
            )
            dialog.accept()

        def clear():
            o.pop("spans", None)
            dialog.accept()

        layout.addWidget(
            row(button("Clear ranges", clear), button("Apply to selection", apply))
        )
        if dialog.exec():
            self.change()

    def edit_text(self):
        if not self.selected():
            return
        a = self.selected()[0]
        frames = (
            sorted(
                [o for o in self.page["items"] if o.get("link") == a.o.get("link")],
                key=lambda o: (o["y"], o["x"]),
            )
            if a.o.get("link")
            else [a.o]
        )
        s, ok = QInputDialog.getMultiLineText(
            self,
            "Text",
            "Use {page} for current page number",
            " ".join(o["text"] for o in frames),
        )
        if ok:
            for frame in frames:
                frame.pop("spans", None)
            publishing.reflow_text(frames, s)
            self.change([self.arts.index(a)])

    def edit_ruling(self):
        selected = self.selected()
        target = (
            selected[0].o
            if len(selected) == 1 and selected[0].o["kind"] in RULE_NAMES
            else None
        )
        if target and target["locked"]:
            QMessageBox.information(
                self, "Ruling", "Unlock this layer to edit its ruling."
            )
            return
        c = self.doc["config"]
        dialog = QDialog(self)
        dialog.setWindowTitle("Customise ruling" if target else "Insert ruling")
        layout = QVBoxLayout(dialog)
        panel = RulePanel(target or c.get("ruling") or ruling_defaults("Ruled"))
        layout.addWidget(panel)
        batch = check("Change all unlocked interior patterns of this type", False)
        batch.setVisible(target is not None and self.mode.currentIndex() == 0)
        layout.addWidget(batch)
        scope = combo(["Both sides", "Even • left", "Odd • right"])
        scope.setVisible(False)
        batch.toggled.connect(scope.setVisible)
        layout.addWidget(scope)

        def apply():
            try:
                style = panel.values()
            except ValueError as e:
                QMessageBox.warning(dialog, "Ruling", str(e))
                return
            self.apply_ruling(target, style, batch.isChecked(), scope.currentIndex())
            dialog.accept()

        layout.addWidget(
            row(
                button("Cancel", dialog.reject),
                button("Apply" if target else "Insert", apply),
            )
        )
        dialog.exec()

    def apply_ruling(self, target, style, batch, side=0):
        c = self.doc["config"]
        if target is None:
            w, h = size(c, self.page)
            m = c["margin"]
            gutter = 0 if "w" in self.page else c["gutter"]
            item = box(style["kind"], m, m, w - 2 * m - gutter, h - 2 * m - 8)
            item.update(style)
            self.page["items"].append(item)
            self.change([len(self.arts)])
            return
        index = next(i for i, a in enumerate(self.arts) if a.o is target)
        if batch:
            original = target["kind"]
            for page in self.doc["pages"]:
                if side and page["folio"] % 2 != side - 1:
                    continue
                for o in page["items"]:
                    if o["kind"] == original and not o["locked"]:
                        o.update(style)
            if not side and c["kind"] == original:
                c.update(
                    kind=style["kind"],
                    ruling=style.copy(),
                    spacing=style["spacing"],
                    colour=style["colour"],
                    weight=style["weight"],
                )
            for i in range(self.list.count()):
                self.list.item(i).setIcon(QIcon())
        else:
            target.update(style)
        self.change([index])

    def add(self, k, image_path=None, location=None):
        c = self.doc["config"]
        w, h = size(c, self.page)
        x = y = c["margin"]
        u = min(65, w / 2)
        v = min(35, h / 2)
        if location:
            x, y = location
        if k == "Text":
            s, ok = QInputDialog.getMultiLineText(
                self, "Insert text", "Text, {page} or {{Name}} for CSV"
            )
            if not ok:
                return
            o = text(s, x, y, u, 14, 14)
        elif k == "Image":
            path = (
                image_path
                or QFileDialog.getOpenFileName(
                    self,
                    "Insert artwork",
                    "",
                    "Images (*.jpg *.jpeg *.png *.bmp *.webp *.tif *.tiff)",
                )[0]
            )
            if not path:
                return
            data = Path(path).read_bytes()
            im = picture(data)
            if im.isNull():
                return QMessageBox.warning(self, "Image", "Cannot decode image")
            key = uuid.uuid4().hex
            self.assets[key] = data
            scale = min(u / im.width(), h * 0.6 / im.height())
            o = box(
                k,
                x,
                y,
                im.width() * scale,
                im.height() * scale,
                key=key,
                crop=[0, 0, 100, 100],
            )
        elif k == "Calendar":
            o = box(k, x, y, u, v, month=1, colour=INK)
        elif k in ["Rectangle", "Ellipse", "Border", "Line"]:
            o = box(k, x, y, u, 3 if k == "Line" else v, colour=ACC, weight=0.5)
        else:
            o = pattern(k, x, y, u, v, c)
        self.page["items"].append(o)
        self.change([len(self.arts)])

    def remove(self):
        self.page["items"] = [
            a.o for a in self.arts if not a.isSelected() or a.o["locked"]
        ]
        self.change()

    def shortcuts(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("Keyboard shortcuts")
        form = QFormLayout(dlg)
        name = combo(self.commands)
        edit = QKeySequenceEdit()

        def show():
            edit.setKeySequence(self.commands[name.currentText()][0].shortcut())

        name.currentIndexChanged.connect(show)
        show()

        def save():
            key = edit.keySequence()
            ident = name.currentText()
            for k, (act, _) in self.commands.items():
                if k != ident and not key.isEmpty() and act.shortcut() == key:
                    return QMessageBox.warning(dlg, "Shortcut in use", k)
            QSettings("Omega", "Design Studio").setValue(
                "keys/" + ident, key.toString()
            )
            for tab in (
                [self.host.widget(i) for i in range(self.host.count())]
                if self.host
                else [self]
            ):
                tab.commands[ident][0].setShortcut(key)
            dlg.accept()

        form.addRow("Command", name)
        form.addRow("Shortcut", edit)
        form.addRow(
            row(
                button(
                    "Default",
                    lambda: edit.setKeySequence(
                        QKeySequence(self.commands[name.currentText()][1])
                    ),
                ),
                button("Clear", edit.clear),
                button("Save", save),
            )
        )
        dlg.exec()

    def workspace(self, mode):
        if not self.doc:
            return
        self.toolbar.setVisible(mode != "Focus")
        for i, dock in enumerate(self.docks):
            dock.setVisible(mode == "Standard" or (i == 1 and mode == "Layers"))
        self.fit()

    def layer_edit(self, hide):
        row = self.layers.currentRow()
        if row < 0:
            return
        i = len(self.arts) - row - 1
        o = self.arts[i].o
        if hide:
            o["hidden"] = not o.get("hidden")
        else:
            name, ok = QInputDialog.getText(
                self, "Layer", "Name", text=o.get("layerName", o["kind"])
            )
            if not ok:
                return
            o["layerName"] = name.strip()
        self.change([] if o.get("hidden") else [i])
        self.layers.setCurrentRow(row)

    def spine_caption(self):
        current = next(
            (o["text"] for o in self.doc["covers"][0]["items"] if o.get("spineTitle")),
            self.doc["config"]["title"],
        )
        caption, ok = QInputDialog.getText(
            self, "Spine title", "Text (empty removes title)", text=current
        )
        if ok:
            try:
                spine_title(self.doc, caption)
            except ValueError as e:
                return QMessageBox.warning(self, "Spine", str(e))
            with QSignalBlocker(self.mode):
                self.mode.setCurrentIndex(1)
            self.pages(0)
            self.commit()

    def set_baseline(self):
        c = self.doc["config"]
        pitch, ok = QInputDialog.getDouble(
            self,
            "Baseline grid",
            "Pitch in mm (0 hides grid)",
            c.get("baseline", 0),
            0,
            100,
            2,
        )
        if ok:
            c["baseline"] = pitch
            self.change()

    def clear_guides(self):
        self.page.pop("customGuides", None)
        self.change()

    def scale_selection(self):
        objs = [a.o for a in self.selected() if not a.o["locked"]]
        if not objs:
            return
        percent, ok = QInputDialog.getDouble(
            self, "Scale selection", "Scale (%)", 100, 1, 1000, 2
        )
        if not ok:
            return
        scale = percent / 100
        for k in ("x", "y"):
            origin = min(o[k] for o in objs)
            for o in objs:
                o[k] = origin + (o[k] - origin) * scale
        for o in objs:
            for k in (
                "w",
                "h",
                "size",
                "spacing",
                "gap",
                "weight",
                "minorWeight",
                "marginOffset",
                "xPitch",
                "xWeight",
            ):
                if k in o:
                    o[k] *= scale
        self.change([i for i, a in enumerate(self.arts) if a.isSelected()])

    def nudge(self, x, y):
        indices = []
        for a in self.selected():
            indices.append(self.arts.index(a))
            if not a.o["locked"]:
                a.o["x"] += x
                a.o["y"] += y
        self.change(indices)

    def duplicate(self):
        if not self.selected():
            return
        previous = self.clip
        try:
            self.copy()
            self.paste()
        finally:
            self.clip = previous

    def copy(self):
        self.clip = copy.deepcopy([a.o for a in self.selected()])

    def paste(self):
        indices = []
        groups = {}
        for o in copy.deepcopy(self.clip):
            indices.append(len(self.page["items"]))
            if o["group"]:
                o["group"] = groups.setdefault(o["group"], uuid.uuid4().hex)
            o["x"] += 3
            o["y"] += 3
            self.page["items"].append(o)
        self.change(indices)

    def group(self, on):
        g = uuid.uuid4().hex if on else ""
        for a in self.selected():
            a.o["group"] = g
        self.commit()

    def align(self, k):
        sel = self.selected()
        if not sel:
            return
        r = sel[0].sceneBoundingRect()
        for a in sel:
            r = r.united(a.sceneBoundingRect())
        if len(sel) == 1:
            w, h = size(self.doc["config"], self.page)
            r = QRectF(0, 0, w * S, h * S)

        def edge(b):
            return dict(
                Left=b.left(),
                Right=b.right(),
                Center=b.center().x(),
                Top=b.top(),
                Middle=b.center().y(),
                Bottom=b.bottom(),
            )[k]

        for a in sel:
            if not a.o["locked"]:
                a.o["x" if k in ["Left", "Right", "Center"] else "y"] += (
                    edge(r) - edge(a.sceneBoundingRect())
                ) / S
        self.change([self.arts.index(a) for a in sel])

    def lock(self):
        for a in self.selected():
            a.o["locked"] = not a.o["locked"]
        self.change([self.arts.index(a) for a in self.selected()])

    def layer(self, direction):
        if len(self.selected()) != 1:
            return
        i = self.arts.index(self.selected()[0])
        j = i + direction
        if 0 <= j < len(self.arts):
            a = self.page["items"]
            a[i], a[j] = a[j], a[i]
            self.change([j])

    def sections(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("Print sections")
        dlg.resize(530, 390)
        layout = QVBoxLayout(dlg)
        counts = section_counts(self.doc)
        n = max(
            p["folio"]
            for p in self.doc["pages"]
            if p["section"] == "Main" and not p.get("padding")
        )
        panel = SectionPanel(lambda: (n, True), counts, self.doc["units"])
        layout.addWidget(panel)

        def apply():
            requested, units = panel.values()
            candidate = copy.deepcopy(self.doc)
            candidate["units"] = units
            try:
                rebind(candidate, requested)
            except ValueError as e:
                QMessageBox.warning(dlg, "Sections", str(e))
                return
            self.doc = candidate
            self.paint = Paint(self.doc, self.assets)
            self.mode.blockSignals(True)
            self.mode.setCurrentIndex(0)
            self.mode.blockSignals(False)
            self.pages(main_start(candidate))
            self.commit()
            dlg.accept()

        layout.addWidget(row(button("Cancel", dlg.reject), button("Apply", apply)))
        dlg.exec()

    def insert(self):
        if self.mode.currentIndex() != 0:
            return
        if self.page["section"] in FLIES:
            return
        dialog = Setup(self, dict(self.doc["config"], count=1), True)
        if dialog.exec():
            i = self.n
            block = dialog.doc["pages"]
            if dialog.c["kind"] == "Week spread":
                block = block[1:-1]
                if i % 2 == 0:
                    block.insert(0, page("Notes"))
            for p in block:
                p["section"] = self.page["section"]
            self.seq[i:i] = block
            self.reflow(i)

    def page_op(self, op):
        if self.mode.currentIndex() != 0:
            return
        i = self.n - 1
        section = self.page["section"]
        if section in FLIES:
            return
        if op == "delete":
            if (
                section == "Main"
                and not self.page.get("padding")
                and sum(
                    p["section"] == "Main" and not p.get("padding") for p in self.seq
                )
                <= 1
            ):
                return
            if len(self.seq) == 1:
                return
            self.seq.pop(i)
        elif op == "copy":
            self.seq.insert(i + 1, copy.deepcopy(self.page))
            i += 1
        elif 0 <= i + op < len(self.seq) and self.seq[i + op]["section"] == section:
            self.seq.insert(i + op, self.seq.pop(i))
            i += op
        self.reflow(i)

    def reflow(self, i):
        target = self.seq[i]
        rebind(self.doc)
        i = next(
            (j for j, p in enumerate(self.seq) if p is target),
            min(i, len(self.seq) - 1),
        )
        self.pages(i)
        self.commit()

    def icc(self, clear=False):
        if clear:
            self.assets.pop("press.icc", None)
        else:
            path = QFileDialog.getOpenFileName(
                self, "CMYK profile", "", "ICC (*.icc *.icm)"
            )[0]
            if not path:
                return
            try:
                data = Path(path).read_bytes()
                Paint(self.doc, {"press.icc": data}, True)
                self.assets["press.icc"] = data
            except Exception as e:
                return QMessageBox.warning(self, "Profile", str(e))
        self.commit()
        self.props()

    def verify_pdf(self):
        path = QFileDialog.getOpenFileName(
            self, "Verify cover or interior PDF", "", "PDF (*.pdf)"
        )[0]
        if not path:
            return
        part, ok = QInputDialog.getItem(
            self, "Compare with project", "Section", ["pages", "covers"], 0, False
        )
        if not ok:
            return
        try:
            issues = verify_export(path, self.doc, part)
        except Exception as e:
            return QMessageBox.warning(self, "PDF check", str(e))
        QMessageBox.information(
            self,
            "PDF check",
            (
                "\n".join(issues[:15])
                if issues
                else "Page count, boxes, font resources and all-page rendering passed. Independent PDF/X certification is still required."
            ),
        )

    def inspect(self):
        issues = preflight(self.doc, self.assets)
        dialog = QDialog(self)
        dialog.setWindowTitle("Print preflight")
        dialog.resize(540, 400)
        l = QVBoxLayout(dialog)
        l.addWidget(QLabel(section_summary(self.doc)))
        report = QPlainTextEdit("\n".join(issues) or "No issues detected.")
        report.setReadOnly(True)
        l.addWidget(report)

        def save_report():
            path = QFileDialog.getSaveFileName(
                dialog, "Save report", "preflight.txt", "Text (*.txt)"
            )[0]
            if path:
                try:
                    Path(path).write_text(
                        section_summary(self.doc) + "\n" + report.toPlainText(),
                        encoding="utf8",
                    )
                except OSError as e:
                    QMessageBox.warning(dialog, "Report", str(e))

        l.addWidget(button("Save report…", save_report))
        l.addWidget(button("Close", dialog.accept))
        dialog.exec()

    def output(self, k):
        ext = "pdf" if k.endswith("PDF") else k.lower()
        path = QFileDialog.getSaveFileName(
            self, "Export", k + "." + ext, "Export (*." + ext + ")"
        )[0]
        if not path:
            return
        if not path.lower().endswith("." + ext):
            path += "." + ext
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            if ext == "pdf":
                validate_sections(self.doc)
                press = k != "Proof PDF"
                pages = self.doc["covers"] if k == "Cover PDF" else self.doc["pages"]
                if not press:
                    pages = self.doc["covers"] + pages
                Paint(self.doc, self.assets, press).pdf(path, pages, press)
            else:
                with staged_output(path) as output:
                    if not self.paint.raster(self.page, self.n, 300).save(str(output)):
                        raise IOError("Could not save image")
            self.statusBar().showMessage("Exported " + path)
        except Exception as e:
            QMessageBox.warning(self, "Export failed", str(e))
        finally:
            QApplication.restoreOverrideCursor()

    def preview(self):
        dialog = QDialog(self)
        dialog.resize(980, 720)
        dialog.setWindowTitle("Book preview")
        l = QVBoxLayout(dialog)
        mode = combo(
            ["Single page", "Facing pages", "Book", "Cover"],
            "Cover" if self.mode.currentIndex() == 1 else "Facing pages",
        )
        index = num(min(self.n, len(self.doc["pages"])), 1, len(self.doc["pages"]), 0)
        image = QLabel()
        image.setAlignment(Qt.AlignCenter)
        image.setStyleSheet("background:#dfe5eb;")
        image.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)

        def show():
            i = index.value() - 1
            pages = self.doc["pages"]
            cover = mode.currentIndex() == 3
            if cover:
                pages = self.doc["covers"]
                ids = list(range(len(pages)))
            elif mode.currentIndex() == 0:
                ids = [i]
            else:
                start = i if i % 2 else i - 1
                ids = [start, start + 1]
            sheet = QPixmap(max(10, image.width()), max(10, image.height()))
            sheet.fill(QColor("#dfe5eb"))
            p = QPainter(sheet)
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            u = sheet.width() / len(ids)
            for j, n in enumerate(ids):
                if not 0 <= n < len(pages):
                    continue
                im = self.paint.raster(pages[n], n + 1, 100)
                s = min((u - 12) / im.width(), (sheet.height() - 40) / im.height())
                w, h = im.width() * s, im.height() * s
                x = (u - w) / 2 if len(ids) == 1 else u - w - 1 if j == 0 else u + 1
                r = QRectF(x, (sheet.height() - h) / 2, w, h)
                if mode.currentIndex() == 2:
                    p.fillRect(r.translated(5, 7), QColor("#899aa5"))
                p.drawImage(r, im)
                if mode.currentIndex() == 2:
                    edge = r.right() if not j else r.left()
                    grad = QLinearGradient(edge, 0, edge + (-24 if not j else 24), 0)
                    grad.setColorAt(0, QColor(0, 0, 0, 60))
                    grad.setColorAt(1, QColor(0, 0, 0, 0))
                    p.fillRect(r, grad)
            p.end()
            image.setPixmap(sheet)

        def move(d):
            step = 1 if mode.currentIndex() == 0 else 2
            index.setValue(index.value() + d * step)

        l.addWidget(
            row(
                mode,
                button("Previous", lambda: move(-1)),
                index,
                button("Next", lambda: move(1)),
            )
        )
        l.addWidget(image, 1)
        index.valueChanged.connect(show)
        mode.currentIndexChanged.connect(show)
        QTimer.singleShot(0, show)
        dialog.exec()


class Workspace(QTabWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Omega Design Studio")
        self.resize(1400, 900)
        self.setTabsClosable(True)
        self.setMovable(True)
        self.tabCloseRequested.connect(self.close_tab)
        plus = button("+   New tab", self.create)
        self.setCornerWidget(plus)
        first = self.create()
        QTimer.singleShot(0, first.recover)

    def create(self):
        s = Studio()
        s.host = self
        self.addTab(s, "New project")
        self.setCurrentWidget(s)
        s.windowTitleChanged.connect(
            lambda title: self.setTabText(self.indexOf(s), title.split("    •")[0][:38])
        )
        return s

    def close_tab(self, i):
        s = self.widget(i)
        if s.close():
            self.removeTab(i)
            s.deleteLater()
            if not self.count():
                self.create()

    def closeEvent(self, e):
        for i in range(self.count()):
            self.setCurrentIndex(i)
            if not self.widget(i).confirm():
                e.ignore()
                return
        for i in range(self.count()):
            s = self.widget(i)
            s.dirty = False
            s.close()
        e.accept()


def run():
    app = QApplication(sys.argv)
    app.setApplicationName("Omega Design Studio")
    app.setWindowIcon(QIcon(str(ROOT / "Omega.ico")))
    app.setStyle("Fusion")
    fonts()
    app.setStyleSheet(STYLE)
    window = Workspace()
    window.showMaximized()
    return app.exec()


if __name__ == "__main__":
    sys.exit(run())
