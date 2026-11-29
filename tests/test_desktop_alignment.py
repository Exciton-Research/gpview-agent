"""Headless agent checks against the GPView 0.2.4 desktop calculation pipeline."""
from pathlib import Path
import tempfile
import unittest

import gpview
from gpview.analysis import parser, run
from gpview.workbench import analysis_plan
from gpview.fchk_wfx import fchk_to_wfx
from gpview.measurements import measure
from gpview.constants import BOHR_TO_ANGSTROM
from gpview_agent.loop import run_request
from gpview_agent.registry import registry
from gpview_agent.__main__ import parse_request

DATA = Path(gpview.__file__).with_name('reference_data')


class DesktopAlignmentTests(unittest.TestCase):
    def test_fchk_request_writes_the_same_rhf_and_uhf_density_as_desktop(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            for case, job in [('water','density'), ('oh','density-total')]:
                with self.subTest(case=case):
                    source = DATA/case/'wavefunction.fchk'
                    actual, expected = folder/case/'agent/density.cub', folder/case/'desktop/density.cub'
                    expected.parent.mkdir(parents=True)
                    original = source.read_bytes()
                    report = run_request('build a density cube', [str(source)], {'output':str(actual), 'quality':0})
                    result = report['results'][0]['result']
                    self.assertTrue(result['ok'],result)
                    self.assertEqual(result['job'],job)
                    self.assertEqual(len(result['files']),2)
                    for stage in analysis_plan('grid',source,expected,{'job':job,'quality':0}):
                        run(parser().parse_args(stage))
                    self.assertEqual(actual.read_bytes(),expected.read_bytes())
                    self.assertEqual(source.read_bytes(),original)

    def test_grid_rejects_input_overwrite_without_writing(self):
        source = DATA/'water/wavefunction.fchk'
        original = source.read_bytes()
        result = registry.call('wfx_to_cube', {'path':str(source),'output':str(source),'job':'density'})
        self.assertFalse(result['ok'])
        self.assertEqual(source.read_bytes(),original)

    def test_fchk_and_wfx_measurements_match_the_shared_kernel(self):
        from gpview.fchk_wfx import read_fchk
        import numpy as np
        source = DATA/'water/wavefunction.fchk'
        xyz = np.asarray(read_fchk(source)['arrays']['current cartesian coordinates']).reshape(-1,3)*BOHR_TO_ANGSTROM
        expected = measure(xyz[[1,0,2]])
        with tempfile.TemporaryDirectory() as temporary:
            wfx = Path(temporary)/'water.wfx'
            fchk_to_wfx(str(source),str(wfx))
            for path in (source,wfx):
                result = registry.call('measure_structure',{'path':str(path),'atoms':[2,1,3]})
                self.assertTrue(result['ok'],result)
                self.assertEqual(result['labels'],['H2','O1','H3'])
                # WFX text serialization rounds the input Cartesian coordinates.
                self.assertAlmostEqual(result['measurements']['angle'],expected['angle'],delta=1e-6)
                self.assertAlmostEqual(result['measurements']['distance'],expected['distance'],delta=1e-8)

    def test_measurement_frame_order_and_invalid_indices(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary)/'trajectory.xyz'
            path.write_text('3\nfirst\nH 0 0 0\nO 1 0 0\nH 1 1 0\n3\nsecond\nH 0 0 0\nO 2 0 0\nH 2 2 0\n')
            report = run_request('measure angle',[str(path)],{'atoms':[3,2,1],'frame':2})
            result = report['results'][0]['result']
            self.assertTrue(result['ok'],result)
            self.assertEqual(result['measurements'],{'distance':2.0,'angle':90.0})
            for indices in ([1,1],[0,1],[1,4],[1.1,2]):
                self.assertFalse(registry.call('measure_structure',{'path':str(path),'atoms':indices})['ok'])

    def test_cli_accepts_explicit_measurement_and_grid_options(self):
        parsed = parse_request('measure angle --atoms 2,1,3 --frame 2 --engine numpy --batch-size 512 --job density-total')
        self.assertEqual(parsed['options']['atoms'],[2,1,3])
        self.assertEqual(parsed['options']['frame'],2)
        self.assertEqual(parsed['options']['batch_size'],512)
        self.assertEqual(parsed['options']['job'],'density-total')

    def test_gaussian_bohr_units_and_frozen_atom_flags_are_preserved(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary)/'hydrogen.gjf'
            path.write_text('#p HF/STO-3G Units=Bohr\n\nH2\n\n0 1\nH -1 0 0 0\nH 0 2D+00 0 0\n\n')
            result = registry.call('measure_structure',{'path':str(path),'atoms':[1,2]})
            self.assertTrue(result['ok'],result)
            self.assertAlmostEqual(result['measurements']['distance'],2*BOHR_TO_ANGSTROM,places=13)
