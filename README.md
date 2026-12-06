# kicad-ci

Reusable GitHub Actions workflows for KiCad 9.0.9 projects.

## PR checks

Add `.github/workflows/hardware.yml` to your repository:

```yaml
name: Hardware
on:
  pull_request:
    types: [opened, synchronize, reopened, edited]
    branches: [main]
jobs:
  validate:
    uses: mahmutbegovic/kicad-ci/.github/workflows/validate.yml@main
    with:
      project: hardware/board.kicad_pro
      erc: true
      drc: true
      # strict: fail on DRC violations (default).
      # advisory: report violations without failing.
      drc-policy: advisory
      # Default exports: enabled check reports, schematic and PCB PDFs.
      # Optional exports default to false.
      export-gerbers: true
      export-drill: true
      export-svg: true
      export-step: true
      # Optional PCB stamping, disabled by default.
      stamp-pcb: true
      initial-version: v0.1.0
      # Optional: use the same assembly inputs as the release workflow.
      engineering-bom: hardware/bom.csv
      manual-exceptions: hardware/manual.json
```

KiCad reads the schematic, PCB and design rules from the project directory. Execution errors always fail the checks.

## PCB version

To enable stamping, add one silkscreen text containing `${PCB_VERSION}` and set a revision in the PCB title block. Normal PRs use `DEV`.

To request a release, put one of these markers on its own line in the PR description:

- `<semver:major>`
- `<semver:minor>`
- `<semver:patch>`

The first release uses `initial-version`. Later releases increment the highest stable version tag. Release candidates with stamping enabled use strict ERC and DRC and build a manufacturing ZIP. The source PCB is not changed.

## Manufacturing releases

Add `.github/workflows/release.yml`:

```yaml
name: Hardware release
on:
  pull_request:
    types: [closed]
    branches: [main]
permissions:
  contents: write
jobs:
  release:
    uses: mahmutbegovic/kicad-ci/.github/workflows/release.yml@main
    with:
      project: hardware/board.kicad_pro
      initial-version: v0.1.0
      # DRC policy for ordinary merges.
      drc-policy: advisory
      # Optional: JLCPCB assembly.
      engineering-bom: hardware/bom.csv
      # Optional: manual assembly exceptions.
      manual-exceptions: hardware/manual.json
```

Merge a PR with a version marker to create a release. The workflow checks the exact merge commit, recalculates the version, stamps the PCB and runs strict ERC and DRC. It publishes a ZIP with Gerbers, drills, drawings, STEP, stamped PCB and version information. Ordinary merges produce review artifacts only.

Use matching project, initial-version and assembly inputs in both workflows. Stamping is required for releases. Merge release PRs one at a time. Only same-repository PRs are supported by the merge workflow.

## JLCPCB assembly

Set `engineering-bom` to a CSV with one row per component:

```csv
Ref,Value,Footprint,MPN,LCSC,DNP
```

Use `yes` or `no` for DNP. SMT and THT are included unless marked DNP, excluded from the BOM or listed as manual exceptions.

For manual assembly, use a JSON file with references and reasons:

```json
{"J1": "Installed after enclosure assembly"}
```

The release contains `jlcpcb/gerbers.zip`, `bom.csv` and `cpl.csv`. Manual assembly files are included only when needed. Without an engineering BOM, the release contains a fabrication ZIP without assembly files.

Check the supplier preview, component availability, rotation and order settings before ordering.

## Development

Run `python3 -m unittest discover -s tests -v`. CI also runs KiCad integration tests using synthetic boards.

The workflows are under development. Pin to a release commit when a stable version is available.
