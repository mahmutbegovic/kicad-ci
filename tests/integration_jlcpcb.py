"""Synthetic mixed-assembly test. No circuit or supplier-verified parts."""
import csv
import json
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.jlcpcb import package

out = ROOT / "jlcpcb-test-output"
out.mkdir()
source = (ROOT / "examples/minimal/board.kicad_pcb").read_text()
# The minimal review fixture enables only copper, silkscreen and outline.
# Enable fabrication layers explicitly for this assembly fixture.
source = source.replace('    (36 "B.SilkS"', '    (34 "B.Paste" user)\n    (35 "F.Paste" user)\n    (36 "B.SilkS"')
source = source.replace('    (44 "Edge.Cuts" user)', '    (38 "B.Mask" user)\n    (39 "F.Mask" user)\n    (44 "Edge.Cuts" user)\n    (48 "B.Fab" user)\n    (49 "F.Fab" user)')
rows = []
footprints = []
for ref, value, library, name, x, bottom, dnp in (
    ("R1", "10k", "Resistor_SMD", "R_0603_1608Metric", 104, False, False),
    ("R2", "10k", "Resistor_SMD", "R_0603_1608Metric", 107, True, False),
    ("J1", "Header", "Connector_PinHeader_2.54mm", "PinHeader_1x02_P2.54mm_Vertical", 112, False, False),
    ("R3", "10k", "Resistor_SMD", "R_0603_1608Metric", 116, False, True),
):
    side = "B" if bottom else "F"
    attr = "through_hole" if ref == "J1" else "smd"
    if dnp:
        attr += " dnp"
    if ref == "J1":
        pads = '(pad "1" thru_hole rect (at 0 0) (size 1.7 1.7) (drill 1) (layers "*.Cu" "*.Mask")) (pad "2" thru_hole circle (at 0 2.54) (size 1.7 1.7) (drill 1) (layers "*.Cu" "*.Mask"))'
    else:
        pads = " ".join(f'(pad "{n}" smd rect (at {dx} 0) (size 0.9 0.9) (layers "{side}.Cu" "{side}.Paste" "{side}.Mask"))' for n, dx in ((1, -0.8), (2, 0.8)))
    footprints.append(f'''(footprint "{library}:{name}" (layer "{side}.Cu") (at {x} 105)
      (property "Reference" "{ref}" (at 0 -2) (layer "{side}.SilkS") (effects (font (size 1 1) (thickness 0.15))))
      (property "Value" "{value}" (at 0 2) (layer "{side}.Fab") (effects (font (size 1 1) (thickness 0.15))))
      (attr {attr})
      {pads}
    )''')
    rows.append([ref, value, library + ":" + name, "TEST-" + value,
                 "C123" if value == "10k" else "C456", "yes" if dnp else "no"])
board_path = out / "board.kicad_pcb"
board_path.write_text(source.rstrip()[:-1] + "\n".join(footprints) + "\n)\n")
print("Synthetic board written", flush=True)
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
