import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from gpview_agent import workspace
from gpview_agent.__main__ import _run_offline, main, parse_request, session
from gpview_agent.chat import Settings
from gpview_agent.jobs import JobHistory
from gpview_agent.screen import SessionView


class SessionTests(unittest.TestCase):
    def tearDown(self):
        workspace.reset()

    def test_offline_session_recovers_from_bad_input_and_records_outputs(self):
        previous = Path.cwd()
        with tempfile.TemporaryDirectory() as temp:
            os.chdir(temp)
            try:
                Path('water.xyz').write_text('2\nwater\nH 0 0 0\nH 0 0 1\n')
                view = SessionView('test')
                view.enabled = False
                inputs = iter(['--sigma broken', '/files', '/plan visualize water.xyz --output view.html',
                               '/act visualize water.xyz --output view.html', '/history', '/results', '/quit'])
                with patch('gpview_agent.__main__.load_settings', return_value=Settings(model='offline')):
                    with patch('gpview_agent.__main__.model_complete') as complete:
                        with patch('gpview_agent.__main__.SessionView', return_value=view):
                            with patch.object(view, 'ask', side_effect=lambda *_: next(inputs)):
                                self.assertEqual(session(), 0)
                    complete.assert_not_called()
                self.assertTrue(Path('view.html').is_file())
                records = JobHistory(Path(temp)).records()
                self.assertEqual([r['status'] for r in records], ['completed', 'completed'])
                self.assertEqual(records[0]['tools'], [])
                self.assertEqual(records[1]['tools'], ['view_molecule'])
                self.assertEqual(records[1]['files'], [str(Path(temp)/'view.html')])
                self.assertIn('could not convert', '\n'.join(view.transcript).lower())
            finally:
                os.chdir(previous)

    def test_plan_never_writes_output_and_failure_has_nonzero_exit(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            source = folder/'water.xyz'
            source.write_text('2\nwater\nH 0 0 0\nH 0 0 1\n')
            output = folder/'view.html'
            parsed = parse_request(f'visualize {source} --output {output}')
            self.assertEqual(_run_offline(parsed, lambda _: None, intent='plan'), 0)
            self.assertFalse(output.exists())
            with patch('gpview_agent.__main__.load_settings', return_value=Settings(model='offline')):
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(main(['measure', str(folder/'missing.xyz'), '--atoms', '1,2']), 1)

    def test_fix_retries_failed_request_and_cancel_returns_to_prompt(self):
        previous = Path.cwd()
        with tempfile.TemporaryDirectory() as temp:
            os.chdir(temp)
            try:
                view = SessionView('test')
                view.enabled = False
                commands = iter(['square missing.cub', '/fix', '/act square other.cub', '/quit'])
                with patch('gpview_agent.__main__.load_settings', return_value=Settings(model='offline')):
                    with patch('gpview_agent.__main__.SessionView', return_value=view):
                        with patch.object(view, 'ask', side_effect=lambda *_: next(commands)):
                            with patch('gpview_agent.__main__._run_offline', side_effect=[1, KeyboardInterrupt, 0]) as run:
                                self.assertEqual(session(), 0)
                self.assertEqual(run.call_args_list[0].args[0], run.call_args_list[1].args[0])
                self.assertEqual([r['status'] for r in JobHistory(Path(temp)).records()], ['failed', 'cancelled', 'completed'])
                self.assertFalse(view.busy)
            finally:
                os.chdir(previous)

    def test_history_is_bounded_private_and_contains_no_raw_tool_data(self):
        with tempfile.TemporaryDirectory() as temp:
            history = JobHistory(Path(temp))
            output = Path(temp)/'density.cub'
            output.write_text('cube')
            for index in range(102):
                job = history.begin('act')
                job.tool('wfx_to_cube', {'ok': True, 'files': [str(output)], 'api_key': 'secret-key', 'error': 'secret-error'})
                job.tool('bash', {'ok': True, 'command': 'secret-command', 'output': 'secret-console'})
                job.finish('completed')
            self.assertEqual(len(history.records()), 100)
            self.assertNotIn('secret-', history.path.read_text())
            self.assertIn(str(output), history.describe('latest'))
            output.unlink()
            self.assertIn('missing', history.describe('latest'))
            self.assertIn('No job', history.describe('unknown'))
            if os.name == 'posix':
                self.assertEqual(history.path.stat().st_mode & 0o777, 0o600)


if __name__ == '__main__':
    unittest.main()
