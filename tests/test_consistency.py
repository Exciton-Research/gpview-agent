"""Exercise the same scientific inputs through the core CLI and agent tools."""
import contextlib
import importlib
import io
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

from gpview.analysis import main as analyze
from gpview.density import bond_orders, transition_matrix
from gpview.spectra import broaden, spectral_peaks
from gpview_agent.loop import run_request
from gpview_agent.registry import registry


class ConsistencyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.core = self.root / "core"
        self.agent = self.root / "agent"
        self.core.mkdir()
        self.agent.mkdir()
        self.s = np.array([[1., .2], [.2, 1.1]])
        w, v = np.linalg.eigh(self.s)
        c = np.array([[.8, .6], [-.6, .8]]) @ (v / np.sqrt(w)) @ v.T
        self.pa = np.array([[.4, .15], [.15, .3]])
        self.pb = self.pa / 2  # Exercise Gaussian alpha-density rescaling.
        arrays = {
            "Atomic numbers": [6, 1], "Nuclear charges": [6., 1.],
            "Current cartesian coordinates": [0., 0., 0., 1.5, 0., 0.],
            "Shell types": [0, 0], "Number of primitives per shell": [1, 1],
            "Shell to atom map": [1, 2], "Primitive exponents": [.7, 1.1],
            "Contraction coefficients": [1., .8],
            "Alpha MO coefficients": c.ravel(), "Beta MO coefficients": c[::-1].ravel(),
            "Alpha Orbital Energies": [-.7, .3], "Beta Orbital Energies": [-.5, .4],
            "Total CI Density": [1.2, .1, .6], "Total SCF Density": [.6, .2, .45],
            "Overlap Matrix": [1., .2, 1.1],
        }
        lines = ["Consistency fixture", "SP UHF test"]
        for name, value in {"Number of atoms": 2, "Charge": 0, "Multiplicity": 1,
                            "Number of electrons": 2, "Number of alpha electrons": 1,
                            "Number of beta electrons": 1, "Number of basis functions": 2}.items():
            lines.append(f"{name} I {value}")
        for name, values in arrays.items():
            lines += [f"{name} R N= {len(values)}", " ".join(map(str, values))]
        self.fchk = self.root / "job.fchk"
        self.fchk.write_text("\n".join(lines) + "\n")
        for name, values in (("s", self.s), ("alpha", self.pa), ("beta", self.pb),
                             ("tdm", np.array([[.1, .6], [-.2, .3]]))):
            np.savetxt(self.root / f"{name}.txt", values, fmt="%.16e")

    def cli(self, *args):
        with contextlib.redirect_stdout(io.StringIO()):
            analyze([str(arg) for arg in args])

    def call(self, name, arguments):
        result = registry.call(name, arguments)
        self.assertTrue(result.get("ok"), result)
        return result

    def test_compatibility_modules_use_core_functions(self):
        for module, names in {
            "angular": ["anglp0", "anglpdx", "anglpdzdz"],
            "linalg": ["eig_sym", "svd_std", "symmetric_sqrt"],
            "fchk_wfx": ["read_fchk", "fchk_to_wfx", "natural_orbitals", "natural_transition_unrestricted"],
            "rwf": ["extract_record"], "wfx_eval": ["Wfx", "wfx_cube", "_voxel"],
            "cubeio": ["read_cube", "write_cube"],
        }.items():
            core = importlib.import_module(f"gpview.{module}")
            agent = importlib.import_module(f"gpview_agent.{module}")
            for name in names:
                with self.subTest(module=module, name=name):
                    self.assertIs(getattr(agent, name), getattr(core, name))

    def test_agent_svd_reconstructs_degenerate_singular_vectors(self):
        from gpview_agent.linalg import svd_std
        a = np.array([[0., 1.], [-1., 0.]])
        u, s, v = svd_std(a)
        np.testing.assert_allclose(np.array(u) @ np.diag(s) @ np.array(v).T, a, atol=1e-12)

    def test_cli_and_agent_write_the_same_wavefunction_and_grid(self):
        self.cli("fchk-to-wfx", self.fchk, "--unrestricted", "-o", self.core / "job.wfx")
        self.call("fchk_to_wfx", {"path": str(self.fchk), "unrestricted": True,
                                 "output": str(self.agent / "job.wfx")})
        self.assertEqual((self.core / "job.wfx").read_bytes(), (self.agent / "job.wfx").read_bytes())
        self.cli("grid", self.core / "job.wfx", "--job", "density-total", "--quality", 0,
                 "--method", "CI", "-o", self.core / "density.cub")
        self.call("wfx_to_cube", {"path": str(self.agent / "job.wfx"), "job": "density-total",
                                 "quality": 0, "method": "CI", "output": str(self.agent / "density.cub")})
        self.assertEqual((self.core / "density.cub").read_bytes(), (self.agent / "density.cub").read_bytes())
        failed = registry.call("fchk_to_wfx", {"path": str(self.fchk), "output": str(self.agent / "bad.wfx")})
        self.assertFalse(failed["ok"])
        self.assertIn("unrestricted", failed["error"])

    def test_natural_orbitals_use_the_same_coefficients_and_spin_conventions(self):
        for command, tool in (("no", "natural_orbitals"), ("ndo", "natural_difference_orbitals")):
            self.cli(command, self.fchk, "--overlap", self.root / "s.txt", "-o", self.core)
            self.call(tool, {"path": str(self.fchk), "overlap": str(self.root / "s.txt"),
                             "output": str(self.agent)})
        for folder in (self.core, self.agent):
            np.savetxt(folder / "ptdmaAO-1.txt", [[0., .5], [0., 0.]])
            np.savetxt(folder / "ptdmbAO-1.txt", [[0., 0.], [.9, 0.]])
        self.cli("nto", self.fchk, "--source", "unrestricted", "--overlap", self.root / "s.txt", "-o", self.core)
        self.call("natural_transition_orbitals", {"path": str(self.fchk), "source": "unrestricted",
                  "overlap": str(self.root / "s.txt"), "output": str(self.agent), "noa": 1, "nva": 1, "nob": 1, "nvb": 1})
        for path in self.core.iterdir():
            self.assertEqual(path.read_bytes(), (self.agent / path.name).read_bytes(), path.name)

    def test_all_bond_orders_match_fchk_core_and_write_outputs(self):
        for kind in ("mayer", "wiberg", "mulliken"):
            with self.subTest(kind=kind):
                expected = bond_orders(self.fchk, self.root / "s.txt", kind,
                                       self.root / "alpha.txt", self.root / "beta.txt")
                output = self.agent / f"{kind}.txt"
                result = self.call(f"{kind}_bond_order", {"alpha": str(self.root / "alpha.txt"),
                    "beta": str(self.root / "beta.txt"), "overlap": str(self.root / "s.txt"),
                    "blocks": [1, 1], "output": str(output)})
                self.assertAlmostEqual(result["bonds"][0][kind], expected[0, 1], places=13)
                self.assertTrue(output.is_file())

    def test_all_transition_reductions_match_core(self):
        for mode in ("charge-transfer", "sctnm", "square", "rms", "absolute", "diagonal"):
            with self.subTest(mode=mode):
                expected = transition_matrix(self.fchk, self.root / "tdm.txt", self.root / "s.txt", mode)
                result = self.call("charge_transfer_numbers", {"path": str(self.root / "tdm.txt"),
                    "overlap": str(self.root / "s.txt"), "blocks": [1, 1], "atomic_numbers": [6, 1], "mode": mode})
                np.testing.assert_allclose(result["matrix"], expected, atol=1e-14)
        report = run_request("charge transfer", [str(self.root / "tdm.txt"), str(self.root / "s.txt")],
                             {"blocks": [1, 1], "output": str(self.agent / "ct.txt")})
        self.assertTrue(report["results"][0]["result"]["ok"], report)
        np.testing.assert_allclose(np.loadtxt(self.agent / "ct.txt"),
                                   transition_matrix(self.fchk, self.root / "tdm.txt", self.root / "s.txt"), atol=1e-8)

    def test_spectrum_weights_kernels_and_defaults_match_core(self):
        peaks = self.root / "peaks.txt"
        peaks.write_text("1.0 .2\n2.0 .8\n")
        energies, weights = spectral_peaks(peaks, spectrum=True)
        for kind in ("gaussian", "lorentzian"):
            result = self.call("broaden_spectrum", {"path": str(peaks), "spectrum": True,
                "kind": kind, "output": str(self.agent / "curve.txt")})
            x, y = broaden(energies, weights, kind=kind)
            actual = np.loadtxt(self.agent / "curve.txt")
            np.testing.assert_allclose(actual[:, 0], x, atol=1e-8)
            np.testing.assert_allclose(actual[:, 1], y, atol=1e-9)
            self.assertEqual(result["sigma"], .01)
        failed = registry.call("broaden_spectrum", {"path": str(peaks), "sigma": 0,
                               "output": str(self.agent / "invalid.txt")})
        self.assertFalse(failed["ok"])

    def test_invalid_matrices_and_grid_options_return_tool_errors(self):
        for blocks in ([], [2, -1], [1], [1.5, .5]):
            result = registry.call("mayer_bond_order", {"alpha": str(self.root / "alpha.txt"),
                "overlap": str(self.root / "s.txt"), "blocks": blocks})
            self.assertFalse(result["ok"], (blocks, result))
        for options in ({"quality": 3}, {"method": "unknown"}, {"job": "unknown"}):
            result = registry.call("wfx_to_cube", {"path": "missing.wfx", "output": "unused.cub",
                                   "job": "density", **options})
            self.assertFalse(result["ok"])
            self.assertNotIn("No such file", result["error"])

    def test_fchk_summary_handles_arrays_of_any_line_width(self):
        path = self.root / "summary.fchk"
        path.write_text("Atomic numbers I N= 6\n1 2 3 4 5 6\nCharge I -1\n")
        result = self.call("fchk_summary", {"path": str(path), "section": "charge"})
        self.assertEqual(result["scalars"]["Charge"], -1)
        self.assertEqual(result["section"]["value"], -1)

    def test_cube_unit_conversion_and_preview_preserve_world_coordinates(self):
        from unittest.mock import patch
        from gpview.constants import BOHR_TO_ANGSTROM
        from gpview.cubeio import read_cube
        from gpview_agent.tools.cubes import view_isosurface

        source = self.root / "bohr.cub"
        source.write_text("title\nfield\n1 0 0 0\n1 1 0 0\n1 0 1 0\n1 0 0 1\n6 6 2 3 4\n0\n")
        output = self.agent / "angstrom.cub"
        self.call("cube_transform", {"path": str(source), "output": str(output), "operation": "bohr_to_angstrom"})
        converted = read_cube(output)
        self.assertEqual(converted.units, "angstrom")
        np.testing.assert_allclose([float(v) for v in converted.atoms[0][2:]],
                                   np.array([2., 3., 4.]) * BOHR_TO_ANGSTROM, atol=1e-8)
        # Inspect the payload handed to the browser without starting a browser/server.
        with patch("gpview_agent.tools.molecule._page", side_effect=lambda title, payload: json.dumps(payload)):
            page = self.agent / "preview.html"
            view_isosurface({"path": str(output), "output": str(page)})
            atom = json.loads(page.read_text())["atoms"][0]
            np.testing.assert_allclose([atom[axis] for axis in ("x", "y", "z")],
                                       np.array([2., 3., 4.]) * BOHR_TO_ANGSTROM, atol=1e-8)

    def test_agent_selects_interleaved_cube_fields(self):
        cube = self.root / "multi.cub"
        cube.write_text("title\nfield\n-1 0 0 0\n1 1 0 0\n1 0 1 0\n2 0 0 1\n6 6 0 0 0\n2 7 9\n1 10 2 20\n")
        output = self.agent / "square.cub"
        self.call("cube_transform", {"path": str(cube), "field": 2,
                  "operation": "square", "output": str(output)})
        from gpview.cubeio import read_cube
        self.assertEqual(read_cube(output).values, [100., 400.])

    def test_charge_transfer_options_are_available_in_the_cli(self):
        from gpview_agent.__main__ import parse_request
        parsed = parse_request('charge-transfer --overlap s.txt --blocks 1,1 --atomic-numbers 6,1 --mode sctnm --heavy')
        self.assertEqual(parsed["options"]["atomic_numbers"], [6, 1])
        self.assertEqual(parsed["options"]["mode"], "sctnm")
        self.assertTrue(parsed["options"]["heavy"])
        with self.assertRaisesRegex(ValueError, "overlap"):
            run_request("charge transfer", [str(self.root / "tdm.txt")], {"blocks": [1, 1]})


if __name__ == "__main__":
    unittest.main()
