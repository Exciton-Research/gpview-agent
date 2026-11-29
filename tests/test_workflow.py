import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from gpview_agent.chat import converse
from gpview_agent.registry import registry
from gpview_agent import workspace
import gpview_agent.loop


def call(name, arguments, ident='one'):
    return {'id': ident, 'function': {'name': name, 'arguments': arguments}}


class WorkflowTests(unittest.TestCase):
    def tearDown(self):
        workspace.reset()

    def test_invalid_json_is_returned_to_model_for_correction(self):
        messages = [{'role': 'user', 'content': 'inspect'}]
        responses = iter([{'tool_calls': [call('classify_file', '{bad')]}, {'content': 'corrected'}])
        with patch.object(registry, 'call') as handler:
            result = converse(messages, lambda *_: next(responses))
        handler.assert_not_called()
        self.assertEqual(result['reply'], 'corrected')
        self.assertFalse(json.loads(messages[-2]['content'])['ok'])

    def test_plan_cannot_execute_unexpected_provider_calls(self):
        responses = iter([{'tool_calls': [call('bash', '{"command":"touch unwanted"}')]}, {'content': 'plan'}])
        with patch.object(registry, 'call') as handler:
            result = converse([], lambda *_: next(responses), use_tools=False)
        handler.assert_not_called()
        self.assertFalse(result['results'][0]['result']['ok'])

    def test_cancelled_tool_round_remains_valid_for_next_turn(self):
        messages = []
        with patch.object(registry, 'call', side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                converse(messages, lambda *_: {'tool_calls': [call('bash', '{}'), call('bash', '{}', 'two')]})
        self.assertEqual([m['tool_call_id'] for m in messages[1:]], ['one', 'two'])
        self.assertTrue(all(json.loads(m['content'])['cancelled'] for m in messages[1:]))

    def test_missing_and_wrong_arguments_report_errors(self):
        self.assertFalse(registry.call('cube_info', [])['ok'])
        self.assertIn('missing required', registry.call('cube_info', {})['error'])
        self.assertFalse(registry.call('measure_structure', {'path': 'missing.xyz', 'atoms': 3})['ok'])

    def test_scientific_tools_follow_shell_directory_and_check_symlinks(self):
        with tempfile.TemporaryDirectory() as temp, tempfile.TemporaryDirectory() as outside:
            root = Path(temp)
            workspace.prepare(root)
            nested = root/'nested'
            nested.mkdir()
            (nested/'water.xyz').write_text('2\nwater\nH 0 0 0\nH 0 0 1\n')
            workspace.note_cwd(nested)
            result = registry.call('measure_structure', {'path': 'water.xyz', 'atoms': [1,2]})
            self.assertTrue(result['ok'], result)
            (nested/'external').symlink_to(outside, target_is_directory=True)
            denied = registry.call('cube_transform', {'path': 'water.xyz', 'other': 'external/data.cub',
                                                      'operation': 'add', 'output': 'out.cub'})
            self.assertFalse(denied['ok'])
            self.assertIn('outside', denied['error'])

    @unittest.skipUnless(os.name == 'posix', 'bash process groups require POSIX')
    def test_shell_failure_and_timeout_stop_descendants(self):
        with tempfile.TemporaryDirectory() as temp:
            workspace.prepare(Path(temp))
            failed = registry.call('bash', {'command': 'exit 7'})
            self.assertFalse(failed['ok'])
            self.assertEqual(failed['code'], 7)
            result = registry.call('bash', {'command': '(sleep 2; touch orphan) & wait', 'timeout': 1})
            self.assertFalse(result['ok'])
            self.assertIn('process group was stopped', result['error'])
            # Check that no child remains to create a delayed output.
            import time
            time.sleep(1.2)
            self.assertFalse((Path(temp)/'orphan').exists())


if __name__ == '__main__':
    unittest.main()
