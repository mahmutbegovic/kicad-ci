"""Build a strictly checked, versioned manufacturing archive."""
import argparse
from pathlib import Path
import subprocess
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED
from validate import validate, project_files, stamped_board
from jlcpcb import package, zip_gerbers
from version import VERSION


def input_file(root, name):
    path = (root / name).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError(f"Invalid input file: {name}")
    return path


def build(root, project, version, output, bom="", exceptions="", commit=""):
    if not VERSION.fullmatch(version):
        raise ValueError("Expected a stable release version")
    if exceptions and not bom:
        raise ValueError("Manual exceptions require an engineering BOM")
    _, pcb = project_files(root, project)
    bom_path = input_file(root, bom) if bom else None
    exception_path = input_file(root, exceptions) if exceptions else None
    output.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp) / "release"
        with stamped_board(pcb, version):
            if validate(root, project, stage, True, True, "strict", True, True, True, True):
                raise RuntimeError("Strict release validation failed")
            gerbers = stage / "review-gerbers"
            if bom_path:
                pos = stage / "placement.csv"
                subprocess.run(["kicad-cli", "pcb", "export", "pos", "--side", "both",
                                "--format", "csv", "--units", "mm", "--exclude-dnp",
                                "-o", str(pos), pcb.name], cwd=pcb.parent, check=True)
                package(pcb, bom_path, pos, gerbers, stage / "jlcpcb", exception_path)
            else:
                import pcbnew
                board = pcbnew.LoadBoard(str(pcb))
                zip_gerbers(gerbers, stage / "gerbers.zip", board.GetCopperLayerCount())
            (stage / pcb.name).write_bytes(pcb.read_bytes())
        import shutil
        shutil.rmtree(gerbers)
        (stage / "version.txt").write_text(version + "\n")
        (stage / "pcb-version.txt").write_text(version + "\n")
        (stage / "commit.txt").write_text(commit + "\n")
        (stage / "README.txt").write_text("Strict design checks passed. Review fabrication files and supplier settings before ordering.\n")
        archive = output / f"hardware-{version}.zip"
        with ZipFile(archive, "w", ZIP_DEFLATED) as z:
            for path in sorted(stage.rglob("*")):
                if path.is_file():
                    z.write(path, path.relative_to(stage))
        return archive


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--bom", default="")
    parser.add_argument("--exceptions", default="")
    parser.add_argument("--commit", required=True)
    args = parser.parse_args()
    print(build(Path.cwd().resolve(), args.project, args.version,
                args.output.resolve(), args.bom, args.exceptions, args.commit))


if __name__ == "__main__":
    main()
