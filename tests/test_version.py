import tempfile
import unittest
from pathlib import Path

from scripts.version import release_request, next_version
from scripts.stamp_pcb import stamp
from scripts.validate import stamped_board


class VersionTests(unittest.TestCase):
    def test_markers(self):
        self.assertIsNone(release_request("ordinary change"))
        for kind in ("major", "minor", "patch"):
            self.assertEqual(release_request(f"Notes\n<semver:{kind}>\n"), kind)
        for body in ("prefix <semver:patch>", "<semver:foo>",
                     "<semver:patch>\n<semver:minor>", "<semver:patch"):
            with self.assertRaises(ValueError):
                release_request(body)

    def test_versions(self):
        tags = ["v1.9.3", "v1.10.2", "v2.0.0-rc.1", "other"]
        self.assertEqual(next_version("patch", tags), "v1.10.3")
        self.assertEqual(next_version("minor", tags), "v1.11.0")
        self.assertEqual(next_version("major", tags), "v2.0.0")
        self.assertEqual(next_version("patch", []), "v0.1.0")
        self.assertEqual(next_version("minor", [], "v1.0.0"), "v1.0.0")
        with self.assertRaises(ValueError):
            next_version("patch", [], "1.0.0")

    def test_stamp_and_restore(self):
        fixture = Path(__file__).resolve().parents[1] / "examples/minimal/board.kicad_pcb"
        original = fixture.read_bytes()
        source = original.decode()
        expected = source.replace("${PCB_VERSION}", "v1.2.3").replace('(rev "DEV")', '(rev "v1.2.3")')
        self.assertEqual(stamp(source, "v1.2.3"), expected)
        with self.assertRaises(ValueError):
            stamp(source, "bad")
        with self.assertRaises(ValueError):
            stamp(source.replace("${PCB_VERSION}", ""), "DEV")
        with tempfile.TemporaryDirectory() as tmp:
            pcb = Path(tmp) / "board.kicad_pcb"
            pcb.write_bytes(original)
            with self.assertRaises(RuntimeError):
                with stamped_board(pcb, "v1.2.3"):
                    self.assertEqual(pcb.read_text(), expected)
                    raise RuntimeError("simulated validation failure")
            self.assertEqual(pcb.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
