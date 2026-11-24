"""Run the agent's analysis adapters against the packaged real-molecule data."""
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np
import gpview
from gpview.wfx_eval import Wfx, _amplitudes, density_value, grid_geometry
from gpview_agent.loop import run_request
from gpview_agent.registry import registry


DATA = Path(gpview.__file__).with_name("reference_data")


class RealMoleculeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.output = Path(temp.name)

    def test_restricted_and_unrestricted_conversion_through_requests(self):
        for slug in ("h2", "water", "oh"):
            with self.subTest(molecule=slug):
                folder = DATA / slug
                ref = json.loads((folder / "reference.json").read_text())
                request = "convert this fchk to wfx" + (" unrestricted" if ref["method"] == "UHF" else "")
                output = self.output / (slug + ".wfx")
                report = run_request(request, [str(folder / "wavefunction.fchk")], {"output": str(output)})
                self.assertEqual(report["results"][0]["tool"], "fchk_to_wfx")
                self.assertTrue(report["results"][0]["result"]["ok"], report)
                wfx = Wfx(output)
                geometry = grid_geometry(wfx, 2, self.output)
                job = "density-total" if ref["method"] == "UHF" else "density"
                actual = [density_value(wfx, job, _amplitudes(wfx, geometry, *point)) for point in ref["points_bohr"]]
                expected = np.array(ref["density_alpha"]) + ref["density_beta"]
                np.testing.assert_allclose(actual, expected, rtol=2e-6, atol=2e-8)

    def test_real_molecule_bond_order_tools(self):
        for slug in ("h2", "water", "oh"):
            with self.subTest(molecule=slug):
                folder = DATA / slug
                ref = json.loads((folder / "reference.json").read_text())
                result = registry.call("mayer_bond_order", {"alpha": str(folder / "alpha.txt"),
                    "beta": str(folder / "beta.txt"), "overlap": str(folder / "overlap.txt"), "blocks": ref["blocks"]})
                self.assertTrue(result["ok"], result)
                matrix = np.zeros((len(ref["blocks"]), len(ref["blocks"])))
                for pair in result["bonds"]:
                    i, j = pair["atom1"] - 1, pair["atom2"] - 1
                    matrix[i, j] = matrix[j, i] = pair["mayer"]
                np.testing.assert_allclose(matrix, ref["mayer"], atol=2e-8)


if __name__ == "__main__":
    unittest.main()
