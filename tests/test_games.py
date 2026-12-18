"""Checks for the Windows header shortcut and games menu."""

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import Essay_Writer_V19 as writer
from extras import game_menu


class GamesTests(unittest.TestCase):
    def test_sequence_uses_the_clicked_letter_and_reuses_an_open_window(self):
        app = object.__new__(writer.EssayWriter)
        app.root, app.tabs = Mock(), Mock()
        app.game_window = None
        app.running = app.preview_pending = app.word_lab = app.word_exporting = False
        app.header_sequence = 0
        font = Mock()
        font.measure.side_effect = lambda text: sum(5 if c in 'ilt' else 9 for c in text)

        def label(text):
            widget = Mock()
            widget.cget.side_effect = {'text': text, 'font': 'TkDefaultFont'}.__getitem__
            widget.winfo_width.return_value = font.measure(text) + 4
            return widget

        title = label('Essay Writer')
        sub = label('Write in Word, save an APA-style document, and keep your preferred settings.')
        def click(widget, word, offset):
            text = widget.cget('text')
            x = 3 + font.measure(text[:text.index(word) + offset])
            app.check_header_sequence(SimpleNamespace(widget=widget, x=x, y=6), title, sub)

        sequence = [(sub, 'settings', 6), (title, 'Essay', 3), (sub, 'document', 4), (sub, 'settings', 1)]
        with patch.object(writer.tkfont, 'Font', return_value=font), patch.object(game_menu, 'open_menu') as launch:
            for args in [sequence[0], sequence[1], (sub, 'document', 3), sequence[2], sequence[3]]:
                click(*args)
            launch.assert_not_called()
            for args in sequence * 2:
                click(*args)
            launch.assert_called_once_with()
            launch.return_value.show.assert_called_once()
            launch.return_value.report.assert_called_once_with(False)
            self.assertEqual(app.header_sequence, 0)

    def test_exit_only_closes_games_when_root_is_destroyed(self):
        app = object.__new__(writer.EssayWriter)
        app.root = Mock()
        controller = app.game_window = Mock()
        app.close_games(SimpleNamespace(widget=Mock()))
        controller.close.assert_not_called()
        app.close_games(SimpleNamespace(widget=app.root))
        controller.close.assert_called_once_with()
        self.assertIsNone(app.game_window)


if __name__ == '__main__':
    unittest.main()
