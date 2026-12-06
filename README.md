# kicad-ci

Reusable GitHub Actions workflows for KiCad projects. Under development.

## Validation

```yaml
name: Hardware validation
on: [pull_request]
jobs:
  validate:
    uses: mahmutbegovic/kicad-ci/.github/workflows/validate.yml@main
    with:
      project: hardware/board.kicad_pro
      erc: true
      drc: true
      # strict (default): DRC violations fail the workflow.
      # advisory: DRC violations are reported without failing the workflow.
      # KiCad execution errors fail the workflow in both modes.
      drc-policy: advisory
      # Optional: stamp the PCB before checks and exports.
      # Requires one board text containing the PCB_VERSION placeholder.
      stamp-pcb: true
      initial-version: v0.1.0
      # Default exports: ERC/DRC reports (when enabled), schematic PDF and PCB PDF.
      # Optional exports below default to false.
      export-gerbers: true
      export-drill: true
      export-svg: true
      export-step: true
```

The branch reference above is for development only. When a stable version is published, pin the workflow to a release commit. The runner is embedded in the workflow and checked against its Python source by CI, so no separate tooling version is needed.

The schematic and PCB must share the project basename. KiCad loads project-specific rules from `.kicad_pro` and `.kicad_dru`; these are not workflow inputs. ERC is strict when enabled. DRC is strict by default; advisory mode tolerates reported design violations, not CLI failures. PDF exports and reports are for engineering review only.

The current development version uses KiCad 9.0.9 and exports PCB review PDFs using the project's copper layer count. The `export-gerbers`, `export-drill`, `export-svg` and `export-step` inputs independently enable each additional export. These are review artifacts, even if validation passes. These four exports are disabled by default; an export failure fails the workflow. Manufacturing release automation is not implemented yet.

## PCB version stamping

Set `stamp-pcb: true` and add one PCB silkscreen text containing `${PCB_VERSION}`, for example `Example ${PCB_VERSION}`. Set a revision in the PCB title block. The workflow replaces the placeholder and revision with `DEV` for ordinary checks or the candidate version for a pull request containing exactly one standalone marker:

- `<semver:major>`
- `<semver:minor>`
- `<semver:patch>`

The first candidate is `initial-version` (default `v0.1.0`); subsequent candidates increment the highest stable `vX.Y.Z` tag. Candidate checks force ERC and strict DRC. Stamping runs before validation and exports; the source PCB is restored and the stamped PCB and version are archived. No tag or release is created by validation. The version is recalculated by the future release workflow after merge.

## JLCPCB packaging

The package converter is currently a standalone script, intended to be called by the manufacturing release workflow after strict validation. Run inside the KiCad 9.0.9 container:

```bash
python3 scripts/jlcpcb.py \
  --board board.kicad_pcb \
  --bom engineering.csv \
  --pos placement.csv \
  --gerbers gerbers/ \
  --output jlcpcb/
```

The engineering BOM contains one row per component with columns `Ref,Value,Footprint,MPN,LCSC,DNP`. The PCB determines assembly type, board side and DNP status. Both SMT and THT are included by default, unless excluded from the BOM or marked DNP in KiCad. PCB values, footprint names, BOM references and placement references must agree.

For components installed manually, pass `--manual-exceptions exceptions.json`. The JSON maps component references to nonempty reasons, for example:

```json
{"J1": "Installed after enclosure assembly"}
```

The output contains `gerbers.zip`, `bom.csv` and `cpl.csv`. A separate manual-assembly BOM is generated only if there are actual exceptions. Use KiCad position CSV exports with both sides, millimetres and DNP excluded. Gerbers must include all copper, mask, paste, silkscreen and outline layers, plus drill files. The converter expects Protel extensions.

Verify part availability, supplier assembly eligibility, component rotation, placement coordinates and manufacturing settings in the supplier preview before ordering. The converter does not validate these against the supplier's current catalog. It does not by itself run ERC or DRC or establish manufacturing readiness.

## Development

Run `python3 -m unittest discover -s tests -v` from the repository root. CI also runs actionlint, calls the reusable workflow on the synthetic fixture in `examples/minimal`, and checks strict, advisory and skipped validation against a deliberately invalid board. The fixture is not a functional circuit.
