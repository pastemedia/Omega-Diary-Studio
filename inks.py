from setup_dialog import *
from PIL import Image, ImageCms, ImageMath
import io, tempfile


def assign(s):
    selected = [a.o for a in s.selected() if not a.o["locked"]]
    if not selected or any(
        o["kind"] not in ["Rectangle", "Ellipse", "Line", "Border", "Text", "Path"]
        for o in selected
    ):
        raise ValueError("Select solid text or vector artwork.")
    if any(o.get("gradient") or o.get("shadow") for o in selected):
        raise ValueError("Clear effects before assigning solid ink.")
    name, ok = QInputDialog.getItem(
        s,
        "Ink / finishing",
        "Enter an exact press ink name or select a finish",
        ["Process", "Foil", "Emboss", "Deboss", "Spot UV"],
        0,
        True,
    )
    if not ok or not name.strip():
        return
    if name == "Process":
        for o in selected:
            o.pop("plate", None)
    else:
        if not name.isascii() or "/" in name or len(name) > 80:
            raise ValueError("Use an ASCII plate name without slashes.")
        op = (
            QMessageBox.question(s, "Overprint", "Overprint this ink?")
            == QMessageBox.Yes
        )
        trap, ok = QInputDialog.getDouble(
            s,
            "Manual spread",
            "Extra width in mm for lines, borders and rectangles",
            0,
            0,
            1,
            2,
        )
        if not ok:
            return
        for o in selected:
            o["plate"] = dict(name=name, overprint=op, spread=trap)
    s.change()


def named_plates(d, assets, pages, path):
    plates = {}
    for page in pages:
        for obj in objects(d, page):
            if obj.get("plate"):
                spec = obj["plate"]
                name = spec["name"]
                if name in plates and plates[name][0] != spec["overprint"]:
                    raise ValueError("Use consistent overprint settings per plate.")
                plates.setdefault(name, (spec["overprint"], obj["colour"]))
    if not plates:
        raise ValueError("Assign ink to at least one object in this section.")
    base = copy.deepcopy(d)
    base["master"]["items"] = []
    base.pop("masters", None)
    process = []
    planes = {name: [] for name in plates}
    for page in pages:
        items = objects(d, page)
        process.append(dict(page, items=[o for o in items if not o.get("plate")]))
        for name in plates:
            objs = []
            for o in items:
                if o.get("plate", {}).get("name") != name:
                    continue
                obj = dict(o, colour="cmyk 0 0 0 100", opacity=100)
                trap = o["plate"]["spread"]
                if o["kind"] == "Rectangle":
                    obj.update(
                        x=o["x"] - trap,
                        y=o["y"] - trap,
                        w=o["w"] + trap * 2,
                        h=o["h"] + trap * 2,
                    )
                elif o["kind"] in ("Line", "Border"):
                    obj["weight"] += trap * 2
                objs.append(obj)
            planes[name].append(dict(page, items=objs))
    p = Paint(base, assets, True)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        p.pdf(root / "base.pdf", process)
        with pikepdf.open(root / "base.pdf") as pdf:
            for num, (name, (op, color)) in enumerate(plates.items()):
                p.pdf(root / "plate.pdf", planes[name])
                with pikepdf.open(root / "plate.pdf") as sep:
                    for i, sheet in enumerate(sep.pages):
                        if not planes[name][i]["items"]:
                            continue
                        resources = sheet.Resources
                        alt = [float(x) for x in p.col(color).getCmykF()[:4]]
                        resources.ColorSpace["/Ink"] = pikepdf.Array(
                            [
                                pikepdf.Name.Separation,
                                pikepdf.Name("/" + name),
                                pikepdf.Name.DeviceCMYK,
                                pikepdf.Dictionary(
                                    FunctionType=2,
                                    Domain=[0, 1],
                                    C0=[0, 0, 0, 0],
                                    C1=alt,
                                    N=1,
                                ),
                            ]
                        )
                        for state in resources.ExtGState.values():
                            state.OP = op
                            state.op = op
                            state.OPM = 1
                        ops = []
                        for ins in pikepdf.parse_content_stream(sheet):
                            code = str(ins.operator)
                            if code in ["scn", "SCN"] and len(ins.operands) == 4:
                                ops.append(
                                    (
                                        [pikepdf.Name("/Ink")],
                                        pikepdf.Operator(
                                            "cs" if code == "scn" else "CS"
                                        ),
                                    )
                                )
                                ops.append(([1], pikepdf.Operator(code)))
                            else:
                                ops.append(ins)
                        sheet.Contents = sep.make_stream(
                            pikepdf.unparse_content_stream(ops)
                        )
                        form = sheet.as_form_xobject()
                        form.BBox = sheet.BleedBox
                        target = pdf.pages[i]
                        if "/XObject" not in target.Resources:
                            target.Resources.XObject = pikepdf.Dictionary()
                        key = f"/Plate{num}"
                        target.Resources.XObject[key] = pdf.copy_foreign(form)
                        target.contents_add(f"\nQ q {key} Do Q\n".encode())
                        target.contents_add(b"q\n", prepend=True)
            pdf.save(str(path))


def export(s):
    part, ok = QInputDialog.getItem(
        s, "Spot composite", "Section", ["covers", "pages"], 0, False
    )
    if not ok:
        return
    path = QFileDialog.getSaveFileName(
        s, "Named separations", "spot-composite.pdf", "PDF (*.pdf)"
    )[0]
    if path:
        named_plates(s.doc, s.assets, s.doc[part], path)


def channels(s):
    dlg = QDialog(s)
    dlg.setWindowTitle("Estimated process inks • screen raster")
    l = QVBoxLayout(dlg)
    image = s.paint.raster(
        s.page, s.n, min(120, 30000 / max(size(s.doc["config"], s.page)))
    )
    image = image.convertToFormat(QImage.Format_RGBA8888)
    rgb = Image.frombytes(
        "RGBA", (image.width(), image.height()), bytes(image.bits())
    ).convert("RGB")
    if "press.icc" in s.assets:
        im = ImageCms.profileToProfile(
            rgb,
            ImageCms.createProfile("sRGB"),
            ImageCms.ImageCmsProfile(io.BytesIO(s.assets["press.icc"])),
            outputMode="CMYK",
        )
    else:
        im = rgb.convert("CMYK")
    c, m, y, k = im.split()
    tac = ImageMath.lambda_eval(
        lambda args: args["c"] + args["m"] + args["y"] + args["k"], c=c, m=m, y=y, k=k
    )
    select = combo(["TAC warning", "Cyan", "Magenta", "Yellow", "Black"])
    if "press.icc" in s.assets:
        select.addItem("Printer ICC soft proof")
    limit = num(300, 1, 400, 0)
    l.addWidget(row(select, QLabel("TAC limit %"), limit))
    l.addWidget(
        QLabel(
            f"Sampled maximum {tac.getextrema()[1]/2.55:.1f}%   •   RGB proof conversion, excludes RIP overprint behaviour"
        )
    )
    label = QLabel()
    label.setAlignment(Qt.AlignCenter)
    l.addWidget(label)

    def show():
        idx = select.currentIndex()
        if idx == 5:
            out = ImageCms.profileToProfile(
                im,
                ImageCms.ImageCmsProfile(io.BytesIO(s.assets["press.icc"])),
                ImageCms.createProfile("sRGB"),
                outputMode="RGB",
            )
        elif idx == 0:
            mask = ImageMath.lambda_eval(
                lambda a: (a["x"] > round(limit.value() * 2.55)) * 255, x=tac
            ).convert("L")
            out = Image.composite(Image.new("RGB", rgb.size, "red"), rgb, mask)
        else:
            out = im.getchannel(idx - 1).point(lambda x: 255 - x).convert("RGB")
        pix = QImage(
            out.tobytes(), out.width, out.height, out.width * 3, QImage.Format_RGB888
        ).copy()
        label.setPixmap(
            QPixmap.fromImage(pix).scaled(
                780, 540, Qt.KeepAspectRatio, Qt.SmoothTransformation
            )
        )

    select.currentIndexChanged.connect(show)
    limit.valueChanged.connect(show)
    show()
    dlg.exec()
