from tests import app
from main import Studio
from studio_tools import Book
from production import *
import unittest


class ProductionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.d = generate(dict(defaults(), kind="Ruled", count=32))

    def tearDown(self):
        self.temp.cleanup()

    def test_imposition(self):
        for n in [4, 8, 16, 32]:
            front, back = fold_map(n)
            self.assertEqual(
                sorted(x for g in [front, back] for r in g for x, _ in r),
                list(range(1, n + 1)),
            )
            for row1, row2 in zip(front, back):
                for (x, a), (y, b) in zip(row1, reversed(row2)):
                    self.assertEqual((x - 1) // 2, (y - 1) // 2)
                    self.assertEqual(a, b)
            path = self.root / "imposed.pdf"
            impose(self.d, {}, path, n, 720, 1020, 12)
            with pikepdf.open(path) as pdf:
                self.assertFalse(pdf.check_pdf_syntax())
                self.assertEqual(len(pdf.pages), 2 * (2 + 32 // n))
                self.assertEqual(sum(len(p.Resources.XObject) for p in pdf.pages), 40)
        with self.assertRaises(ValueError):
            impose(self.d, {}, path, 32, 300, 300, 10)

    def test_folded_reading_order(self):
        for count in (4, 8, 16, 32):
            front, back = fold_map(count)
            sheet = [
                [[b, f] for b, f in zip(bottom, reversed(top))]
                for bottom, top in zip(back, front)
            ]

            def flip(stack, vertical):
                return [(n, rot ^ vertical) for n, rot in reversed(stack)]

            for step in reversed(range(int(math.log2(count // 2)))):
                if step % 2:
                    half = len(sheet) // 2
                    sheet = [
                        [flip(x, True) + y for x, y in zip(a, b)]
                        for a, b in zip(reversed(sheet[:half]), sheet[half:])
                    ]
                else:
                    half = len(sheet[0]) // 2
                    sheet = [
                        [
                            flip(x, False) + y
                            for x, y in zip(reversed(r[:half]), r[half:])
                        ]
                        for r in sheet
                    ]
            self.assertEqual(sheet, [[[(i, False) for i in range(1, count + 1)]]])

    def test_personalisation(self):
        d = self.d
        d["covers"][0]["items"].append(text("{{Name}}", 20, 30, 100, 10))
        result = export_merge(
            d, {}, "Name\nAnita\nAmar", self.root, "covers", lambda i: True
        )
        self.assertEqual(len(list(result.glob("*.pdf"))), 2)
        self.assertEqual(d["covers"][0]["items"][-1]["text"], "{{Name}}")
        with self.assertRaises(ValueError):
            list(merge_rows(d, "Wrong\nOne"))

    def test_calendar(self):
        self.assertIn("Manipur", festivals(2028, "MN")["2028-01-21"])
        self.assertIn("Diwali", str(festivals(2028, "IN")))
        self.assertFalse(festivals(2028, "Off"))

    def test_templates(self):
        for name, (kind, *_) in THEMES.items():
            d = generate(dict(defaults(), kind=kind, theme=name, count=16))
            self.assertGreater(len(d["covers"][0]["items"]), 5)
            paint = Paint(d, {})
            self.assertFalse(paint.raster(d["covers"][0], 1, 50).isNull())

    def test_book(self):
        s = Studio(self.root)
        s.start(self.d, {})
        b = Book(s)
        for yaw in [-1.1, 1.5, 3]:
            b.yaw = yaw
            self.assertFalse(b.grab().isNull())
        dialog = PressDialog(s)
        self.assertTrue(dialog.v)
        s.dirty = False
        s.close()

    def test_exchange(self):
        path = self.root / "out.pdf"
        with self.assertRaises(ValueError):
            exchange(self.d, {}, path, "pages", "PDF/X-4")
        icc = Path(
            os.environ.get(
                "OMEGA_TEST_ICC", "/usr/share/color/icc/ghostscript/default_cmyk.icc"
            )
        )
        if not icc.exists():
            self.skipTest("Set OMEGA_TEST_ICC to a CMYK press ICC")
        for mode in ["PDF/X-1a:2003", "PDF/X-4"]:
            exchange(self.d, {"press.icc": icc.read_bytes()}, path, "pages", mode)
            with pikepdf.open(path) as pdf:
                self.assertEqual(str(pdf.docinfo["/GTS_PDFXVersion"]), mode)
                self.assertEqual(pdf.Root.OutputIntents[0].DestOutputProfile.N, 4)
                self.assertFalse(pdf.check_pdf_syntax())
