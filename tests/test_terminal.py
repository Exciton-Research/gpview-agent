import unittest

from gpview_agent.terminal import Editor, KeyDecoder, cells, composer_window, plain
from gpview_agent.screen import render_frame, wrap_line


class TerminalTests(unittest.TestCase):
    def test_edit_at_cursor_and_combining_character(self):
        editor = Editor()
        editor.insert('water.cub')
        editor.key('\x01')
        editor.insert('square ')
        editor.key('\x05')
        editor.insert('e\u0301')
        editor.key('\x7f')
        self.assertEqual(editor.text, 'square water.cub')
        editor.key('\x01')
        editor.key('\x1b[3~')
        self.assertEqual(editor.text, 'quare water.cub')
        editor.key('\x05')
        editor.key('\x17')
        self.assertEqual(editor.text, 'quare ')

    def test_recall_restores_unsubmitted_draft(self):
        editor = Editor(['first', 'second'])
        editor.insert('draft')
        editor.key('\x10')
        self.assertEqual(editor.text, 'second')
        editor.key('\x10')
        self.assertEqual(editor.text, 'first')
        editor.key('\x0e')
        editor.key('\x0e')
        self.assertEqual(editor.text, 'draft')

    def test_partial_keys_and_paste_do_not_submit_commands(self):
        decoder = KeyDecoder()
        self.assertEqual(decoder.feed('\x1b['), [])
        self.assertEqual(decoder.feed('D'), ['\x1b[D'])
        self.assertEqual(decoder.feed('\x1b[200~first\r\nsecond\rthird'), [])
        events = decoder.feed('\x1b[201~')
        editor = Editor()
        for event in events:
            self.assertIsNone(editor.key(event))
        self.assertEqual(editor.text, 'first second third')
        self.assertEqual(decoder.feed('\r'), ['\r'])
        self.assertEqual(editor.key('\r'), 'submit')

    def test_unicode_width_scrolling_and_terminal_control_removal(self):
        self.assertEqual(cells('水e\u0301'), 3)
        shown, caret = composer_window('水'*30, 30, 16)
        self.assertLessEqual(cells(shown), 16)
        self.assertLess(caret, 16)
        self.assertEqual(plain('\x1b[31mhello\x1b[0m\x1b]0;bad\x07'), 'hello')
        self.assertTrue(all(cells(row) <= 16 for row in wrap_line('水'*30, 16)))
        frame = render_frame(width=30, height=12, version='1.4.0', directory='水'*100,
                             model='model', state='offline', transcript=['\x1b[2Jhello'],
                             composer='水'*30, cursor=30)
        self.assertTrue(all(cells(row) <= 30 for row in frame))
        self.assertIn('GPView  1.4.0', frame[0])
        self.assertNotIn('\x1b', '\n'.join(frame))


if __name__ == '__main__':
    unittest.main()
