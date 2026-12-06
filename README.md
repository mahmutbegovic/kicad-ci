# kicad-ci

Reusable GitHub Actions workflows for KiCad projects. Under development.

## Validation

```yaml
name: Hardware validation
on: [pull_request]
jobs:
  validate:
    uses: mahmutbegovic/kicad-ci/.github/workflows/validate.yml@feature/validation
    with:
      tooling-ref: feature/validation
      project: hardware/board.kicad_pro
      erc: true
      drc: true
      drc-policy: advisory
```

The branch reference above is for development only. When a stable version is published, pin both references to the same release commit.

The schematic and PCB must share the project basename. KiCad loads project-specific rules from `.kicad_pro` and `.kicad_dru`; these are not workflow inputs. ERC is strict when enabled. DRC is strict by default; advisory mode tolerates reported design violations, not CLI failures. PDF exports and reports are for engineering review only.

The current development version uses KiCad 9.0.9 and exports two-layer PCB review PDFs. Manufacturing release automation is not implemented yet.

## Development

Run `python3 -m unittest discover -s tests -v` from the repository root. CI also runs actionlint.
