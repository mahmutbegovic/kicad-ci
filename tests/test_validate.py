import tempfile
import unittest
from pathlib import Path

from scripts.validate import passed, project_files


class ValidationTests(unittest.TestCase):
    def test_embedded_runner_matches_source(self):
        root = Path(__file__).resolve().parents[1]
        workflow = (root / ".github/workflows/validate.yml").read_text()
        embedded = workflow.split("<<'PYTHON'\n", 1)[1].split("          PYTHON\n", 1)[0]
        self.assertEqual("\n".join(line[10:] for line in embedded.splitlines()) + "\n",
                         (root / "scripts/validate.py").read_text())

    def test_embedded_version_modules_match_source(self):
        root = Path(__file__).resolve().parents[1]
        workflow = (root / ".github/workflows/validate.yml").read_text()
        for name, delimiter in (("stamp_pcb.py", "STAMP_PY"), ("version.py", "VERSION_PY"),
                                ("jlcpcb.py", "JLCPCB_PY"), ("manufacture.py", "MANUFACTURE_PY")):
            embedded = workflow.split("<<'" + delimiter + "'\n", 1)[1].split("          " + delimiter + "\n", 1)[0]
            self.assertEqual("\n".join(line[10:] for line in embedded.splitlines()) + "\n",
                             (root / "scripts" / name).read_text())

    def test_release_runner_matches_source(self):
        root = Path(__file__).resolve().parents[1]
        workflow = (root / ".github/workflows/release.yml").read_text()
        for module in ("validate", "stamp_pcb", "version", "jlcpcb", "manufacture"):
            delimiter = module.upper() + "_PY"
            embedded = workflow.split("<<'" + delimiter + "'\n", 1)[1].split("          " + delimiter + "\n", 1)[0]
            self.assertEqual("\n".join(line[10:] for line in embedded.splitlines()) + "\n",
                             (root / "scripts" / (module + ".py")).read_text())

    def test_drc_policy(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "drc.rpt"
            self.assertFalse(passed(5, "advisory", report))
            report.write_text("violations")
            self.assertTrue(passed(5, "advisory", report))
            self.assertFalse(passed(5, "strict", report))
            self.assertFalse(passed(1, "advisory", report))
            self.assertTrue(passed(0, "strict", report))

    def test_project_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            project = root / "board.kicad_pro"
            project.touch()
            with self.assertRaises(ValueError):
                project_files(root, project.name)
            project.with_suffix(".kicad_sch").touch()
            project.with_suffix(".kicad_pcb").touch()
            self.assertEqual(project_files(root, project.name),
                             [project.with_suffix(".kicad_sch"), project.with_suffix(".kicad_pcb")])
            with self.assertRaises(ValueError):
                project_files(root, "../board.kicad_pro")
            with self.assertRaises(ValueError):
                project_files(root, "board.kicad_pcb")


if __name__ == "__main__":
    unittest.main()
