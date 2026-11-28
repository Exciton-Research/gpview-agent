"""Regression cases for XYZ structures and bond-length trajectories."""

from pathlib import Path
import tempfile
import unittest

from gpview_agent.registry import registry
from gpview_agent.tools.structure import _xyz_frames


class XyzStructureTests(unittest.TestCase):
    def test_blank_comments_and_frame_separators_preserve_all_atoms(self):
        text = "\n2\n\nO 0 0 0\nH 1 0 0\n\n2\n\nO 0 0 0\nH 2 0 0\n"
        frames = _xyz_frames(text)
        self.assertEqual(frames, [
            [("O", 0.0, 0.0, 0.0), ("H", 1.0, 0.0, 0.0)],
            [("O", 0.0, 0.0, 0.0), ("H", 2.0, 0.0, 0.0)],
        ])

    def test_structure_and_bond_series_accept_blank_comment_files(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "trajectory.xyz"
            source.write_text("2\n\nO 0 0 0\nH 1 0 0\n2\n\nO 0 0 0\nH 2 0 0\n")
            output = Path(temporary) / "bonds.txt"
            structure = registry.call("read_structure", {"path": str(source)})
            self.assertTrue(structure["ok"], structure)
            self.assertEqual(structure["natoms"], 2)
            self.assertEqual(structure["atoms"][0]["symbol"], "O")
            trajectory = registry.call("trajectory_report", {
                "path": str(source), "atom1": 1, "atom2": 2, "output": str(output),
            })
            self.assertTrue(trajectory["ok"], trajectory)
            self.assertEqual(trajectory["frames"], 2)
            self.assertEqual(trajectory["bond"]["first"], 1.0)
            self.assertEqual(trajectory["bond"]["last"], 2.0)
            self.assertEqual([float(row.split()[1]) for row in output.read_text().splitlines()], [1.0, 2.0])

    def test_fortran_coordinate_exponents(self):
        frames = _xyz_frames("1\ncomment\nH 1D+00 -2d-01 0\n")
        self.assertEqual(frames, [[("H", 1.0, -0.2, 0.0)]])

    def test_malformed_trajectories_fail_without_writing_a_partial_series(self):
        cases = {
            "zero-count": "0\ncomment\n",
            "negative-count": "-1\ncomment\n",
            "incomplete-frame": "2\ncomment\nH 0 0 0\n",
            "missing-coordinate": "1\ncomment\nH 0 0\n",
            "nan-coordinate": "1\ncomment\nH nan 0 0\n",
            "infinite-coordinate": "1\ncomment\nH 0 inf 0\n",
            "trailing-garbage": "2\ncomment\nH 0 0 0\nH 1 0 0\ninvalid next frame\n",
            "bad-count": "two\ncomment\nH 0 0 0\n",
        }
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "input.xyz"
            for name, text in cases.items():
                with self.subTest(name=name):
                    source.write_text(text)
                    output = Path(temporary) / f"{name}.txt"
                    structure = registry.call("read_structure", {"path": str(source)})
                    self.assertFalse(structure["ok"], structure)
                    result = registry.call("trajectory_report", {
                        "path": str(source), "atom1": 1, "atom2": 2, "output": str(output),
                    })
                    self.assertFalse(result["ok"], result)
                    self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
