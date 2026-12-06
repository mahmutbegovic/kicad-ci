"""Synthetic mixed-assembly test. No circuit or supplier-verified parts."""
import csv
import json
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile

import pcbnew

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.jlcpcb import package

out = ROOT / "jlcpcb-test-output"
out.mkdir()
board = pcbnew.LoadBoard(str(ROOT / "examples/minimal/board.kicad_pcb"))
rows = []
for ref, value, library, name, x, bottom, dnp in (
    ("R1", "10k", "Resistor_SMD", "R_0603_1608Metric", 104, False, False),
    ("R2", "10k", "Resistor_SMD", "R_0603_1608Metric", 107, True, False),
    ("J1", "Header", "Connector_PinHeader_2.54mm", "PinHeader_1x02_P2.54mm_Vertical", 112, False, False),
    ("R3", "10k", "Resistor_SMD", "R_0603_1608Metric", 116, False, True),
):
    fp = pcbnew.FootprintLoad("/usr/share/kicad/footprints/" + library + ".pretty", name)
    if fp is None:
        raise RuntimeError("Could not load " + name)
    fp.SetReference(ref)
    fp.SetValue(value)
    fp.SetFPID(pcbnew.LIB_ID(library, name))
    fp.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(105)))
    if bottom:
        fp.Flip(fp.GetPosition(), False)
    if dnp:
        fp.SetAttributes(fp.GetAttributes() | pcbnew.FP_DNP)
    board.Add(fp)
    rows.append([ref, value, library + ":" + name, "TEST-" + value,
                 "C123" if value == "10k" else "C456", "yes" if dnp else "no"])
board_path = out / "board.kicad_pcb"
pcbnew.SaveBoard(str(board_path), board)
bom = out / "engineering.csv"
with bom.open("w", newline="") as f:
    writer = csv.writer(f)
    writer.writerow(["Ref", "Value", "Footprint", "MPN", "LCSC", "DNP"])
    writer.writerows(rows)

gerbers = out / "gerbers"
gerbers.mkdir()
subprocess.run(["kicad-cli", "pcb", "export", "gerbers", "--layers",
                "F.Cu,B.Cu,F.Mask,B.Mask,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,Edge.Cuts",
                "-o", str(gerbers) + "/", str(board_path)], check=True)
subprocess.run(["kicad-cli", "pcb", "export", "drill", "-o", str(gerbers) + "/", str(board_path)], check=True)
pos = out / "placement.csv"
subprocess.run(["kicad-cli", "pcb", "export", "pos", "--side", "both", "--format", "csv",
                "--units", "mm", "--exclude-dnp", "-o", str(pos), str(board_path)], check=True)
target = out / "jlcpcb"
package(board_path, bom, pos, gerbers, target)
with (target / "cpl.csv").open() as f:
    placed = {row["Designator"]: row["Layer"] for row in csv.DictReader(f)}
assert placed == {"R1": "Top", "R2": "Bottom", "J1": "Top"}, placed
assert not (target / "manual-assembly").exists()
with ZipFile(target / "gerbers.zip") as z:
    assert z.testzip() is None
exceptions = out / "exceptions.json"
exceptions.write_text(json.dumps({"J1": "Manual installation for test"}))
target = out / "jlcpcb-manual"
package(board_path, bom, pos, gerbers, target, exceptions)
with (target / "cpl.csv").open() as f:
    assert {row["Designator"] for row in csv.DictReader(f)} == {"R1", "R2"}
assert (target / "manual-assembly/bom.csv").is_file()
print("Mixed assembly and manual exception integration passed")
