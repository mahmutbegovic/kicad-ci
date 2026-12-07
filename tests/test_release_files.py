import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import json

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from manufacture import add_release_files, assembly_drawings


class ReleaseFilesTests(unittest.TestCase):
    def test_copy_and_reject_invalid_entries(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "models").mkdir()
            (root / "models/a.step").write_text("fixture")
            (root / "models/b.step").write_text("fixture")
            (root / "notes.md").write_text("notes")
            stage = root / "stage"
            stage.mkdir()
            manifest = root / "manifest.json"
            manifest.write_text(json.dumps({"models/*.step": "models", "notes.md": "."}))
            add_release_files(root, stage, "manifest.json")
            self.assertEqual(sorted(p.name for p in (stage / "models").iterdir()), ["a.step", "b.step"])
            self.assertEqual((stage / "notes.md").read_text(), "notes")
            for entries in ({"missing*": "."}, {"notes.md": "../escape"},
                            {"../*": "."}, {"notes.md": "."}, {"models": "."}):
                manifest.write_text(json.dumps(entries))
                with self.assertRaises(ValueError):
                    add_release_files(root, stage, "manifest.json")

    def test_assembly_drawings(self):
        with tempfile.TemporaryDirectory() as td:
            stage = Path(td)
            def export(command, **kwargs):
                Path(command[command.index("-o") + 1]).write_text("PDF fixture")
            with patch("manufacture.subprocess.run", side_effect=export) as run:
                assembly_drawings(stage / "board.kicad_pcb", stage)
                self.assertEqual(run.call_count, 3)
            self.assertTrue((stage / "assembly.pdf").is_file())
            self.assertTrue((stage / "assembly/assembly-top.pdf").is_file())
            self.assertTrue((stage / "assembly/assembly-bottom.pdf").is_file())
