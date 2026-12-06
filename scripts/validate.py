"""Run KiCad checks using the design rules in the caller's project."""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile
from contextlib import contextmanager

try:
    from .stamp_pcb import stamp
except ImportError:
    from stamp_pcb import stamp


def passed(code, policy, report):
    return code == 0 or (code == 5 and policy == "advisory"
                         and report.is_file() and report.stat().st_size > 0)


def project_files(root, project):
    path = (root / project).resolve()
    if not path.is_relative_to(root) or path.suffix != ".kicad_pro":
        raise ValueError("Expected a .kicad_pro path inside the repository")
    paths = [path, path.with_suffix(".kicad_sch"), path.with_suffix(".kicad_pcb")]
    for item in paths:
        if not item.is_file() or not item.resolve().is_relative_to(root):
            raise ValueError(f"Missing or invalid project file: {item}")
    return paths[1:]


def review_commands(pcb, output, export_gerbers, export_drill, export_svg, export_step):
    """Use the actual copper stack, including inner layers."""
    import pcbnew
    board = pcbnew.LoadBoard(str(pcb))
    # KiCad CLI expects canonical layer names, not user-defined layer names.
    count = board.GetCopperLayerCount()
    copper = ["F.Cu"] + [f"In{i}.Cu" for i in range(1, count - 1)] + ["B.Cu"]
    drawings = copper + ["F.Silkscreen", "B.Silkscreen"]
    yield ["pcb", "export", "pdf", "--layers", ",".join(drawings + ["Edge.Cuts"])], output / "pcb.pdf"
    if export_gerbers or export_drill:
        gerbers = output / "review-gerbers"
        gerbers.mkdir()
        if export_gerbers:
            yield ["pcb", "export", "gerbers", "--layers",
                   ",".join(drawings + ["F.Mask", "B.Mask", "F.Paste", "B.Paste", "Edge.Cuts"])], gerbers
        if export_drill:
            yield ["pcb", "export", "drill"], gerbers
    if export_svg:
        for layer in drawings:
            yield ["pcb", "export", "svg", "--layers", layer + ",Edge.Cuts", "--mode-single"], output / (layer + ".svg")
    if export_step:
        yield ["pcb", "export", "step", "--subst-models"], output / "pcb.step"


def validate(root, project, output, erc, drc, policy, export_gerbers=False, export_drill=False,
             export_svg=False, export_step=False):
    sch, pcb = project_files(root, project)
    output.mkdir(parents=True, exist_ok=False)
    failed = False
    results = []
    with tempfile.TemporaryDirectory() as config:
        env = dict(os.environ, XDG_CONFIG_HOME=config)
        version = subprocess.check_output(["kicad-cli", "version"], text=True).strip()
        (output / "kicad-version.txt").write_text(version + "\n")
        major = version.split(".")[0]
        tables = Path(config) / "kicad" / (major + ".0")
        tables.mkdir(parents=True)
        for name in ("sym-lib-table", "fp-lib-table"):
            (tables / name).write_bytes((Path("/usr/share/kicad/template") / name).read_bytes())
        for enabled, label, group, path, gate in (
            (erc, "ERC", "sch", sch, "strict"),
            (drc, "DRC", "pcb", pcb, policy),
        ):
            if not enabled:
                results.append(f"| {label} | Skipped |")
                continue
            report = output / (label.lower() + ".rpt")
            code = subprocess.run(
                ["kicad-cli", group, label.lower(), "--severity-all",
                 "--exit-code-violations", "-o", str(report), path.name],
                cwd=path.parent, env=env,
            ).returncode
            ok = passed(code, gate, report)
            result = "Passed" if code == 0 else ("Advisory violations" if ok else f"Failed (exit {code})")
            results.append(f"| {label} | {result} |")
            failed |= not ok
        commands = [(["sch", "export", "pdf"], output / "schematic.pdf", sch)]
        commands.extend((command, target, pcb) for command, target in review_commands(pcb, output, export_gerbers, export_drill, export_svg, export_step))
        for command, target, path in commands:
            destination = str(target) + ("/" if target.is_dir() else "")
            before = set(target.iterdir()) if target.is_dir() else set()
            code = subprocess.run(["kicad-cli", *command, "-o", destination, path.name],
                                  cwd=path.parent, env=env).returncode
            ok = code == 0 and (any(p.is_file() and p.stat().st_size > 0
                                    for p in set(target.iterdir()) - before) if target.is_dir() else
                                target.is_file() and target.stat().st_size > 0)
            failed |= not ok
            results.append(f"| {' '.join(command[:3])}: {target.name} | {'Passed' if ok else 'Failed'} |")
        if export_gerbers or export_drill:
            (output / "review-gerbers" / "README.txt").write_text(
                "REVIEW ONLY - NOT FOR FABRICATION\n")
    (output / "summary.md").write_text("## KiCad validation\n\n| Check | Result |\n| --- | --- |\n" + "\n".join(results) + "\n")
    (output / "README.txt").write_text("Engineering review only. Not a manufacturing release.\n")
    return int(failed)


@contextmanager
def stamped_board(pcb, version):
    original = pcb.read_bytes()
    updated = stamp(original.decode("utf-8"), version).encode("utf-8")
    try:
        pcb.write_bytes(updated)
        yield
    finally:
        pcb.write_bytes(original)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--erc", choices=["true", "false"], default="true")
    parser.add_argument("--drc", choices=["true", "false"], default="true")
    parser.add_argument("--drc-policy", choices=["strict", "advisory"], default="strict")
    for export in ("gerbers", "drill", "svg", "step"):
        parser.add_argument("--export-" + export, choices=["true", "false"], default="false")
    parser.add_argument("--pcb-version", default="")
    args = parser.parse_args()
    root = Path.cwd().resolve()
    output = args.output.resolve()
    def run():
        return validate(root, args.project, output,
                        args.erc == "true", args.drc == "true", args.drc_policy,
                        args.export_gerbers == "true", args.export_drill == "true",
                        args.export_svg == "true", args.export_step == "true")
    if not args.pcb_version:
        return run()
    _, pcb = project_files(root, args.project)
    with stamped_board(pcb, args.pcb_version):
        status = run()
        (output / pcb.name).write_bytes(pcb.read_bytes())
        (output / "pcb-version.txt").write_text(args.pcb_version + "\n")
        return status


if __name__ == "__main__":
    raise SystemExit(main())
