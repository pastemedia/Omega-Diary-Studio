from main import *
import time, statistics, sys, tempfile
from production import merge_rows

app = QApplication([])
fonts()


def bench(label, fn, n=5):
    elapsed = []
    for i in range(n):
        t = time.perf_counter()
        fn()
        elapsed.append((time.perf_counter() - t) * 1000)
    print(label, round(statistics.median(elapsed), 2), flush=True)


with tempfile.TemporaryDirectory() as t:
    s = Studio(Path(t))
    config = dict(
        defaults(), kind="Daily", year=2028, dividers=True, langs=["en", "mni-Mtei"]
    )
    d = generate(config)
    print(len(d["pages"]))
    s.start(d, {})
    bench("navigation (20)", lambda: [s.list.setCurrentRow(i) for i in range(5, 25)])

    def edit():
        s.doc["config"]["title"] += "X"
        s.commit()

    bench("edit", edit, 10)
    print("11 snapshots bytes", sum(sys.getsizeof(x[0]) for x in s.history))
    bench("undo redo", lambda: (s.undo(-1), s.undo(1)), 3)
    bench("preflight", lambda: preflight(s.doc, {}), 3)
    s.doc["covers"][0]["items"].append(text("{{Name}}", 10, 12, 30, 9))
    bench(
        "cover merge 10",
        lambda: sum(1 for _ in merge_rows(s.doc, "Name\n" + "Jane\n" * 10, "covers")),
        3,
    )
    s.dirty = False
    s.close()
