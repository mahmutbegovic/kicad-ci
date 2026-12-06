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

## Development

Run `python3 -m unittest discover -s tests -v` from the repository root. CI also runs actionlint, calls the reusable workflow on the synthetic fixture in `examples/minimal`, and checks strict, advisory and skipped validation against a deliberately invalid board. The fixture is not a functional circuit.
