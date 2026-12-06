"""Run KiCad checks using the design rules in the caller's project."""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile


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


def validate(root, project, output, erc, drc, policy):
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
        for command, filename, path in (
            (["sch", "export", "pdf"], "schematic.pdf", sch),
            (["pcb", "export", "pdf", "--layers", "F.Cu,B.Cu,F.SilkS,B.SilkS,Edge.Cuts"], "pcb.pdf", pcb),
        ):
            code = subprocess.run(["kicad-cli", *command, "-o", str(output / filename), path.name],
                                  cwd=path.parent, env=env).returncode
            failed |= code != 0
            results.append(f"| {filename} | {'Passed' if code == 0 else 'Failed'} |")
    (output / "summary.md").write_text("## KiCad validation\n\n| Check | Result |\n| --- | --- |\n" + "\n".join(results) + "\n")
    (output / "README.txt").write_text("Engineering review only. Not a manufacturing release.\n")
    return int(failed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--erc", choices=["true", "false"], default="true")
    parser.add_argument("--drc", choices=["true", "false"], default="true")
    parser.add_argument("--drc-policy", choices=["strict", "advisory"], default="strict")
    args = parser.parse_args()
    return validate(Path.cwd().resolve(), args.project, args.output.resolve(),
                    args.erc == "true", args.drc == "true", args.drc_policy)


if __name__ == "__main__":
    raise SystemExit(main())
