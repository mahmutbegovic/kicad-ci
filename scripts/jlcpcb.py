"""Create JLCPCB BOM and CPL from an explicit engineering BOM and KiCad placement export."""
import argparse
import csv
import json
import math
import re
import shutil
import tempfile
from collections import defaultdict
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED


def read_rows(path, required, key):
    with path.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        if not required <= set(reader.fieldnames or []):
            raise ValueError(f"{path}: missing fields {required - set(reader.fieldnames or [])}")
        rows = {}
        for row in reader:
            if None in row or any(v is None for v in row.values()):
                raise ValueError(f"{path}: malformed CSV row")
            ref = row[key].strip()
            if not ref or ref in rows:
                raise ValueError(f"{path}: empty or duplicate {key}: {ref}")
            rows[ref] = row
        return rows


def board_parts(path):
    import pcbnew
    board = pcbnew.LoadBoard(str(path))
    parts = {}
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        if not ref or ref in parts:
            raise ValueError(f"Empty or duplicate PCB reference: {ref}")
        attr = fp.GetAttributes()
        if attr & pcbnew.FP_EXCLUDE_FROM_BOM:
            kind = "excluded"
        elif attr & pcbnew.FP_DNP:
            kind = "dnp"
        elif attr & pcbnew.FP_THROUGH_HOLE:
            kind = "tht"
        elif attr & pcbnew.FP_SMD:
            kind = "smt"
        else:
            raise ValueError(f"{ref}: unsupported assembly type")
        side = {pcbnew.F_Cu: "Top", pcbnew.B_Cu: "Bottom"}.get(fp.GetLayer())
        if side is None:
            raise ValueError(f"{ref}: unsupported footprint layer")
        parts[ref] = (kind, side, fp.GetValue(), str(fp.GetFPID().GetLibItemName()))
    return parts, board.GetCopperLayerCount()


def prepare(bom, pos, parts, manual):
    if not isinstance(manual, dict) or any(not isinstance(v, str) or not v.strip() for v in manual.values()):
        raise ValueError("Manual exceptions must map references to nonempty reasons")
    if set(bom) - set(parts):
        raise ValueError(f"BOM references missing from PCB: {set(bom) - set(parts)}")
    populated = set()
    for ref, (kind, side, value, footprint) in parts.items():
        row = bom.get(ref)
        if kind == "excluded":
            if row is not None:
                raise ValueError(f"{ref}: PCB excludes a BOM component")
            continue
        if row is None:
            raise ValueError(f"{ref}: missing BOM row")
        dnp = row["DNP"].strip().lower()
        if dnp not in {"", "no", "yes"} or (dnp == "yes") != (kind == "dnp"):
            raise ValueError(f"{ref}: invalid or inconsistent DNP")
        if row["Value"].strip() != value or row["Footprint"].strip().split(":")[-1] != footprint:
            raise ValueError(f"{ref}: PCB/BOM value or footprint mismatch")
        if kind == "dnp":
            continue
        if not row["MPN"].strip():
            raise ValueError(f"{ref}: missing MPN")
        if ref not in manual and not re.fullmatch(r"C[0-9]+", row["LCSC"].strip()):
            raise ValueError(f"{ref}: missing or invalid LCSC part number")
        populated.add(ref)
    if not set(manual) <= populated:
        raise ValueError("Manual exceptions must identify populated PCB components")
    assembled = populated - set(manual)
    if not assembled:
        raise ValueError("No components selected for supplier assembly")
    unexpected = set(pos) - populated
    if any(parts.get(ref, ("unknown",))[0] != "excluded" for ref in unexpected):
        raise ValueError(f"Unexpected placement references: {unexpected}")
    if assembled - set(pos):
        raise ValueError(f"Missing assembly placements: {assembled - set(pos)}")
    groups = defaultdict(list)
    cpl = []
    for ref in sorted(assembled):
        row = bom[ref]
        groups[(row["LCSC"].strip(), row["Footprint"].strip(), row["MPN"].strip(), row["Value"].strip())].append(ref)
        placement = pos[ref]
        side = {"top": "Top", "front": "Top", "bottom": "Bottom", "back": "Bottom"}.get(placement["Side"].strip().lower())
        if side != parts[ref][1]:
            raise ValueError(f"{ref}: placement side mismatch")
        x, y, rot = [float(placement[k]) for k in ("PosX", "PosY", "Rot")]
        if not all(math.isfinite(v) for v in (x, y, rot)):
            raise ValueError(f"{ref}: non-finite placement")
        cpl.append((ref, placement["PosX"], placement["PosY"], f"{rot % 360:.6f}", side))
    grouped = [(value, ",".join(refs), fp.split(":")[-1], lcsc)
               for (lcsc, fp, mpn, value), refs in sorted(groups.items())]
    manual_rows = [(ref, parts[ref][1], bom[ref]["Value"], bom[ref]["MPN"], bom[ref]["Footprint"], manual[ref])
                   for ref in sorted(manual)]
    return grouped, cpl, manual_rows


def write_csv(path, fields, rows):
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(fields)
        writer.writerows(rows)


def zip_gerbers(source, target, copper_count):
    required = {".gtl", ".gbl", ".gts", ".gbs", ".gtp", ".gbp", ".gto", ".gbo", ".gm1"}
    required |= {f".g{i}" for i in range(1, copper_count - 1)}
    files = sorted(p for p in source.iterdir() if p.is_file()
                   and p.suffix.lower() in required | {".drl", ".gbrjob"})
    for ext in required:
        if sum(p.suffix.lower() == ext for p in files) != 1:
            raise ValueError(f"Expected exactly one Gerber {ext}")
    if not any(p.suffix.lower() == ".drl" for p in files):
        raise ValueError("Missing drill data")
    if any(p.stat().st_size == 0 for p in files):
        raise ValueError("Empty fabrication file")
    with ZipFile(target, "w", ZIP_DEFLATED) as z:
        for p in files:
            z.write(p, p.name)


def package(board, bom_path, pos_path, gerbers, output, exceptions=None):
    parts, layers = board_parts(board)
    bom = read_rows(bom_path, {"Ref", "Value", "Footprint", "MPN", "LCSC", "DNP"}, "Ref")
    pos = read_rows(pos_path, {"Ref", "PosX", "PosY", "Rot", "Side"}, "Ref")
    manual = json.loads(exceptions.read_text()) if exceptions else {}
    grouped, cpl, manual_rows = prepare(bom, pos, parts, manual)
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        raise ValueError(f"Package already exists: {output}")
    with tempfile.TemporaryDirectory(dir=output.parent) as td:
        stage = Path(td) / "package"
        stage.mkdir()
        zip_gerbers(gerbers, stage / "gerbers.zip", layers)
        write_csv(stage / "bom.csv", ["Comment", "Designator", "Footprint", "LCSC Part #"], grouped)
        write_csv(stage / "cpl.csv", ["Designator", "Mid X", "Mid Y", "Rotation", "Layer"], cpl)
        if manual_rows:
            manual_dir = stage / "manual-assembly"
            manual_dir.mkdir()
            write_csv(manual_dir / "bom.csv", ["Designator", "Layer", "Value", "MPN", "Footprint", "Reason"], manual_rows)
        (stage / "README.txt").write_text(
            "Verify supplier part availability, assembly eligibility, placement orientation, "
            "coordinates and order settings in the JLCPCB preview before ordering.\n")
        stage.rename(output)
    print(f"JLCPCB: {len(cpl)} placements, {len(grouped)} BOM groups, {len(manual_rows)} manual exceptions")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("board", "bom", "pos", "gerbers", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--manual-exceptions", type=Path)
    args = parser.parse_args()
    package(args.board, args.bom, args.pos, args.gerbers, args.output, args.manual_exceptions)


if __name__ == "__main__":
    main()
