import unittest
import tempfile
from pathlib import Path
from zipfile import ZipFile

from scripts.jlcpcb import prepare, zip_gerbers, read_rows


class PackagingTests(unittest.TestCase):
    def setUp(self):
        self.parts = {"R1": ("smt", "Top", "10k", "R_0603"),
                      "R2": ("smt", "Bottom", "10k", "R_0603"),
                      "J1": ("tht", "Top", "Header", "Header"),
                      "R3": ("dnp", "Top", "10k", "R_0603"),
                      "H1": ("excluded", "Top", "Hole", "Hole")}
        self.bom = {ref: dict(Value=value, Footprint=fp, MPN="P1", LCSC="C123",
                             DNP="yes" if kind == "dnp" else "no")
                    for ref, (kind, side, value, fp) in self.parts.items() if kind != "excluded"}
        self.pos = {ref: dict(PosX="10", PosY="-20", Rot="-90", Side=side)
                    for ref, (kind, side, _, _) in self.parts.items() if kind in {"smt", "tht"}}

    def test_mixed_assembly(self):
        bom, cpl, manual = prepare(self.bom, self.pos, self.parts, {})
        self.assertEqual(len(cpl), 3)
        self.assertEqual(len(bom), 2)
        self.assertEqual(manual, [])
        self.assertIn(("R2", "10", "-20", "270.000000", "Bottom"), cpl)
        self.assertEqual({r for row in bom for r in row[1].split(",")}, {"R1", "R2", "J1"})

    def test_group_identical_parts_with_different_values(self):
        self.parts["R2"] = ("smt", "Bottom", "Feedback", "R_0603")
        self.bom["R2"]["Value"] = "Feedback"
        bom, cpl, _ = prepare(self.bom, self.pos, self.parts, {})
        self.assertEqual(len(bom), 2)
        self.assertIn(("10k", "R1,R2", "R_0603", "C123"), bom)
        self.assertEqual(len(cpl), 3)
        # Value consistency is still checked per reference.
        self.bom["R2"]["Value"] = "Wrong"
        with self.assertRaises(ValueError):
            prepare(self.bom, self.pos, self.parts, {})

    def test_manual_exception(self):
        self.bom["J1"]["LCSC"] = ""
        del self.pos["J1"]
        _, cpl, manual = prepare(self.bom, self.pos, self.parts, {"J1": "Installed after assembly"})
        self.assertEqual(len(cpl), 2)
        self.assertEqual(manual[0][0], "J1")
        with self.assertRaises(ValueError):
            prepare(self.bom, self.pos, self.parts, {"J1": ""})

    def test_invalid_placement(self):
        for key, value in (("Side", "Bottom"), ("Rot", "nan"), ("PosX", "inf")):
            original = self.pos["R1"][key]
            self.pos["R1"][key] = value
            with self.assertRaises(ValueError):
                prepare(self.bom, self.pos, self.parts, {})
            self.pos["R1"][key] = original
        del self.pos["R1"]
        with self.assertRaises(ValueError):
            prepare(self.bom, self.pos, self.parts, {})

    def test_invalid_bom(self):
        for key, value in (("Value", "1k"), ("Footprint", "R_0402"), ("DNP", "yes"), ("LCSC", "")):
            original = self.bom["R1"][key]
            self.bom["R1"][key] = value
            with self.assertRaises(ValueError):
                prepare(self.bom, self.pos, self.parts, {})
            self.bom["R1"][key] = original
        with self.assertRaises(ValueError):
            prepare(self.bom, self.pos, self.parts, {"R3": "Not populated"})

    def test_gerber_zip(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = root / "gerbers"
            source.mkdir()
            for ext in ("gtl", "gbl", "gts", "gbs", "gtp", "gbp", "gto", "gbo", "gm1", "drl", "g1", "g2"):
                (source / ("board." + ext)).write_text("fixture")
            target = root / "gerbers.zip"
            zip_gerbers(source, target, 4)
            with ZipFile(target) as z:
                self.assertEqual(len(z.namelist()), 12)
            (source / "board.g1").unlink()
            with self.assertRaises(ValueError):
                zip_gerbers(source, target, 4)

    def test_duplicate_csv(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "bom.csv"
            p.write_text("Ref,Value\nR1,10k\nR1,1k\n")
            with self.assertRaises(ValueError):
                read_rows(p, {"Ref", "Value"}, "Ref")
