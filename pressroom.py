"""Sheet geometry and PDF imposition in millimetres."""

import tempfile
from render import *


def plan(d, v):
    from production import signatures, fold_map

    c = d["config"]
    method = v.get("method", "Sheetwise")
    bind = v.get("bindingMethod", "Thread sewn")
    edge = v["edge"]
    gap = v.get("gap", 4)
    turn = method == "Work and turn"
    tumble = method == "Work and tumble"
    both = turn or tumble
    sw, sh = v["sw"], v["sh"]
    mx = max(edge, v.get("side", 0))
    my = max(edge, v.get("grip", 0))
    if min(mx, my) < 5:
        raise ValueError("Leave at least 5 mm for marks.")
    if v.get("grain") == "Across":
        raise ValueError(
            "Grain must run along the finished spine. Swap sheet axes or choose long grain along height."
        )
    counts = section_counts(d)
    used = {}
    for s, offset, n in signatures(d, 4 if bind == "Saddle stitch" else v["maximum"]):
        w, h = c["w"], c["h"]
        b = c["bleed"]
        # Pairs meet at the spine except where binding removes the fold.
        joint = (
            0
            if bind in ("Thread sewn", "Saddle stitch")
            else v.get("mill", 3) if bind == "Perfect" else 2 * b
        )
        cols, rows = len(fold_map(n)[0][0]), len(fold_map(n)[0])
        tw = cols // 2 * (2 * w + joint + 2 * b)
        th = rows * (h + 2 * b)
        ax = (sw - 2 * mx) / (2 if turn else 1)
        ay = (sh - 2 * my) / (2 if tumble else 1)
        nx = int((ax + gap) / (tw + gap))
        ny = int((ay + gap) / (th + gap))
        if nx < 1 or ny < 1:
            raise ValueError(
                f"{s} {n} pp requires {tw*(2 if turn else 1)+2*mx:g} × {th*(2 if tumble else 1)+2*my:g} mm"
            )
        if not v.get("repeat", True):
            nx = ny = 1
        up = nx * ny * (2 if both else 1)
        index = used.get(s, 0)
        used[s] = index + n
        if bind == "Saddle stitch":
            start = offset - index
            lo = start + index // 2
            hi = start + counts[s] - index // 2
            ids = [lo, lo + 1, hi - 2, hi - 1]
        else:
            ids = list(range(offset, offset + n))
        yield dict(
            section=s,
            n=n,
            ids=ids,
            up=up,
            tw=tw,
            th=th,
            nx=nx,
            ny=ny,
            ax=ax,
            ay=ay,
            mx=mx,
            my=my,
            joint=joint,
            depth=index // 4 if bind == "Saddle stitch" else 0,
        )


def marks(buf, sw, sh):
    buf.append("0 0 0 1 K 0.25 w")
    for x in [3, sw - 3]:
        for y in [3, sh - 3]:
            buf.append(
                f"{(x-1.5)*PT} {y*PT} m {(x+1.5)*PT} {y*PT} l S {x*PT} {(y-1.5)*PT} m {x*PT} {(y+1.5)*PT} l S"
            )
    for i, col in enumerate(
        [
            "1 0 0 0",
            "0 1 0 0",
            "0 0 1 0",
            "0 0 0 1",
            ".5 0 0 0",
            "0 .5 0 0",
            "0 0 .5 0",
            "0 0 0 .5",
        ]
    ):
        buf.append(f"{col} k {(sw/2-16+4*i)*PT} 2 {4*PT} {3*PT} re f")


def output(d, assets, path, v):
    from production import fold_map

    jobs = list(plan(d, v))
    c = d["config"]
    w, h, b = c["w"], c["h"], c["bleed"]
    sw, sh = v["sw"], v["sh"]
    method = v["method"]
    both = method != "Sheetwise"
    gap = v["gap"]
    with tempfile.TemporaryDirectory() as td:
        source = Path(td) / "interior.pdf"
        Paint(d, assets, True).pdf(source, d["pages"])
        with pikepdf.open(source) as orig, pikepdf.Pdf.new() as pdf:
            if "/OutputIntents" in orig.Root:
                pdf.Root.OutputIntents = [
                    pdf.copy_foreign(orig.make_indirect(x))
                    for x in orig.Root.OutputIntents
                ]
            for num, j in enumerate(jobs, 1):
                n = j["n"]
                grids = fold_map(n)
                for face in range(1 if both else 2):
                    sheet = pdf.add_blank_page(page_size=(sw * PT, sh * PT))
                    sheet.Resources.XObject = pikepdf.Dictionary()
                    buf = []
                    marks(buf, sw, sh)
                    for side in ([0, 1] if both else [face]):
                        rev = side and method == "Work and tumble"
                        ax, ay = j["ax"], j["ay"]
                        x0 = j["mx"] + (ax - j["nx"] * (j["tw"] + gap) + gap) / 2
                        y0 = j["my"] + (ay - j["ny"] * (j["th"] + gap) + gap) / 2
                        if side and method == "Work and turn":
                            x0 += ax
                        if rev:
                            y0 += ay
                        for iy in range(j["ny"]):
                            for ix in range(j["nx"]):
                                ox = x0 + ix * (j["tw"] + gap)
                                oy = y0 + iy * (j["th"] + gap)
                                buf.append("q")
                                if rev:
                                    buf.append(
                                        f"-1 0 0 -1 {(2*ox+j['tw'])*PT} {(2*oy+j['th'])*PT} cm"
                                    )
                                for row, line in enumerate(grids[side]):
                                    for col, (number, flip) in enumerate(line):
                                        pg = j["ids"][number - 1]
                                        key = "/P" + str(pg)
                                        obj = orig.pages[pg]
                                        if key not in sheet.Resources.XObject:
                                            form = obj.as_form_xobject()
                                            form.BBox = obj.BleedBox
                                            sheet.Resources.XObject[key] = (
                                                pdf.copy_foreign(form)
                                            )
                                        a = min(b, j["joint"] / 2)
                                        left, right = (b, a) if col % 2 == 0 else (a, b)
                                        x = (
                                            ox
                                            + col // 2 * (2 * w + 2 * b + j["joint"])
                                            + b
                                            + (col % 2) * (w + j["joint"])
                                        )
                                        y = oy + j["th"] - (row + 1) * (h + 2 * b) + b
                                        shift = (
                                            (1 if col % 2 == 0 else -1)
                                            * j["depth"]
                                            * v["creep"]
                                        )
                                        if abs(shift) > b:
                                            raise ValueError(
                                                "Creep exceeds bleed. Increase bleed or reduce creep."
                                            )
                                        tx, ty = map(float, obj.TrimBox[:2])
                                        scale = -1 if flip else 1
                                        dx = (
                                            x + shift + (w if flip else 0)
                                        ) * PT - scale * tx
                                        dy = (y + (h if flip else 0)) * PT - scale * ty
                                        buf.append(
                                            f"q {(x-left)*PT} {(y-b)*PT} {(w+left+right)*PT} {(h+2*b)*PT} re W n {scale} 0 0 {scale} {dx} {dy} cm {key} Do Q"
                                        )
                                        for xx in (x, x + w):
                                            for yy, sign in (
                                                (oy, -1),
                                                (oy + j["th"], 1),
                                            ):
                                                buf.append(
                                                    f"{xx*PT} {yy*PT} m {xx*PT} {(yy+sign*1.5)*PT} l S"
                                                )
                                        for yy in (y, y + h):
                                            for xx, sign in (
                                                (ox, -1),
                                                (ox + j["tw"], 1),
                                            ):
                                                buf.append(
                                                    f"{xx*PT} {yy*PT} m {(xx+sign*1.5)*PT} {yy*PT} l S"
                                                )
                                buf.append("Q")
                    sheet.Resources.Font = pikepdf.Dictionary(
                        Fid=pikepdf.Dictionary(
                            Type=pikepdf.Name.Font,
                            Subtype=pikepdf.Name.Type1,
                            BaseFont=pikepdf.Name.Helvetica,
                        )
                    )
                    label = f"S{num:03} {j['section']} {n}pp x{j['up']} " + (
                        method if both else ["F", "B"][face]
                    )
                    buf.append(f"0 0 0 1 k BT /Fid 7 Tf 22 4 Td ({label}) Tj ET")
                    sheet.contents_add(("\n".join(buf) + "\n").encode())
            save_pdf(pdf, path)


def caliper_dialog(s):
    from setup_dialog import QDialog, QFormLayout, QLabel, button, num

    dlg = QDialog(s)
    dlg.setWindowTitle("Paper thickness and spine")
    form = QFormLayout(dlg)
    c = s.doc["config"]
    form.addRow(QLabel("Enter thickness per leaf in millimetres."))
    fields = {}
    for section in SECTIONS:
        fields[section] = num(
            c.get("calipers", {}).get(section, c["stock"]), 0.001, 10, 3
        )
        form.addRow(section, fields[section])
    spine = num(c["spine"], 0, 500, 3)
    form.addRow("Spine override (0 = auto)", spine)
    preview = QLabel()
    counts = section_counts(s.doc)

    def update():
        width = spine.value() or sum(
            counts.get(k, 0) * f.value() / 2 for k, f in fields.items()
        )
        preview.setText(f"Spine width   {width:.3f} mm")

    for field in [*fields.values(), spine]:
        field.valueChanged.connect(update)
    update()
    form.addRow(preview)

    def apply():
        c["calipers"] = {k: f.value() for k, f in fields.items()}
        c["spine"] = spine.value()
        rebind(s.doc)
        s.pages(s.list.currentRow())
        s.commit()
        dlg.accept()

    form.addRow(button("Apply to design", apply))
    dlg.exec()
