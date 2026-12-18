"""Exercise the registered game through its Tk widgets, without Office."""
import json
import os
from pathlib import Path
import tempfile
import tkinter as tk
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from extras.games.launcher import Launcher
from extras.games.pixel_studio.commissions import PALETTE
from extras.games.shared.save_manager import SaveManager


@unittest.skipUnless(os.name == 'nt', 'Windows Tk desktop')
class PixelWindowTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        self.root = tk.Tk()
        self.errors = []
        self.root.report_callback_exception = lambda kind, value, tb: self.errors.append(value)
        self.signals = SimpleNamespace(activation=0, busy=False, open=True)
        settings = Path(__file__).resolve().parents[2] / 'extras/games/settings.json'
        self.host = Launcher(self.root, self.signals, SaveManager(self.directory),
                             json.loads(settings.read_text()))
        self.addCleanup(self.host.close)
        self.host.in_foreground = lambda: True
        self.root.update()
        self.open()

    def tearDown(self):
        self.assertFalse(self.errors, self.errors)

    def open(self):
        options = self.host.options.winfo_children()
        next(button for button in options if button.cget('text') == 'Pixel Studio').invoke()
        self.root.update()
        self.game = self.host.game

    def start(self, key):
        self.game.projects.selection_set(key)
        self.root.update()
        self.game.action.invoke()
        self.root.update()

    def draw(self, x, y, end=None):
        canvas = self.game.canvas
        cell = self.game.cell
        canvas.event_generate('<Button-1>', x=x * cell + 1, y=y * cell + 1)
        if end:
            x, y = end
            canvas.event_generate('<B1-Motion>', x=x * cell + 1, y=y * cell + 1)
        canvas.event_generate('<ButtonRelease-1>', x=x * cell + 1, y=y * cell + 1)

    def test_only_changed_cells_repaint(self):
        self.start('free')
        game = self.game
        self.assertEqual(len(game.canvas.find_all()), 1024)
        self.assertFalse(game.timers)
        with patch.object(game.canvas, 'itemconfigure', wraps=game.canvas.itemconfigure) as render:
            self.draw(4, 6, (9, 6))
            self.assertEqual([call.args[0] for call in render.call_args_list], game.cells[196:202])
            render.reset_mock()
            self.draw(4, 6)
            self.root.update()
            render.assert_not_called()
            game.tool.set('Eraser')
            self.draw(4, 6)
            self.assertEqual(render.call_count, 1)
            game.undo_button.invoke()
            game.redo_button.invoke()
            self.assertEqual(render.call_count, 3)
            self.assertIsNone(game.grid.pixels[196])
            game.swatches['Sky'].invoke()
            game.tool.set('Fill')
            self.draw(6, 6)
            self.assertEqual(render.call_count, 8)
            self.assertEqual(game.grid.pixels[197:202], [PALETTE['Sky']] * 5)
            game.confirm_restart()
            game.panel.winfo_children()[1].invoke()
            self.assertEqual(render.call_count, 13)
            self.assertEqual(len(game.canvas.find_all()), 1024)

    def test_white_canvas_snow_eraser_and_two_png_settings(self):
        self.start('free')
        game = self.game
        self.assertEqual(game.background.get(), 'white')
        self.assertEqual({game.canvas.itemcget(cell, 'fill') for cell in game.cells}, {'#FFFFFF'})
        game.swatches['Snow'].invoke()
        self.draw(0, 0)
        self.assertEqual(game.grid.pixels[:2], ['#FFFFFF', None])
        self.assertEqual(game.cell_color(0), game.cell_color(1))
        self.assertTrue(game.finish_button.instate(['!disabled']))
        for background in ('white', 'transparent'):
            game.background_buttons[background].invoke()
            game.finish_button.invoke()
            key = list(self.host.progress.inventory.available('drawings'))[-1]
            file = self.directory / 'drawings' / f'{key}.png'
            bitmap = tk.PhotoImage(file=str(file))
            self.assertEqual(bitmap.get(0, 0), (255, 255, 255))
            self.assertFalse(bitmap.transparency_get(0, 0))
            self.assertEqual(bitmap.transparency_get(16, 0), background == 'transparent')
            self.assertEqual(game.grid.pixels[:2], ['#FFFFFF', None])
        game.tool.set('Eraser')
        self.draw(0, 0)
        self.assertIsNone(game.grid.pixels[0])
        self.assertEqual(game.cell_color(0), '#FFFFFF')
        self.assertTrue(game.finish_button.instate(['disabled']))
        self.host.menu()
        self.open()
        self.assertEqual(self.game.background.get(), 'transparent')

    def test_custom_picker_recall_cancel_and_reload(self):
        self.start('free')
        game = self.game
        self.assertEqual(len(game.swatches), 32)
        for x, (name, color) in enumerate(PALETTE.items()):
            game.swatches[name].invoke()
            self.draw(x, 0)
            self.assertEqual(game.grid.pixels[x], color)
        game.tool.set('Eraser')
        with patch('extras.games.pixel_studio.game.colorchooser.askcolor') as picker:
            for i in range(10):
                picker.return_value = ((171, 205, i), f'#abcd{i:02x}')
                game.custom_button.invoke()
            self.assertEqual(game.tool.get(), 'Pencil')
            self.assertEqual(game.color, '#ABCD09')
            self.assertEqual(len(game.recent), 8)
            self.assertEqual(game.recent[-1].cget('bg'), '#ABCD02')
            game.recent[-1].invoke()
            self.assertEqual(game.color, '#ABCD02')
            self.draw(0, 1)
            self.assertEqual(game.grid.pixels[32], '#ABCD02')
            picker.return_value = (None, None)
            game.custom_button.invoke()
            self.assertEqual(game.color, '#ABCD02')
            self.assertEqual(game.studio.custom_colors[0], '#ABCD02')
        self.host.menu()
        self.host.progress, warning = SaveManager(self.directory).load()
        self.assertFalse(warning)
        self.open()
        self.start('free')
        self.assertEqual(self.game.grid.pixels[:32], list(PALETTE.values()))
        self.assertEqual(self.game.grid.pixels[32], '#ABCD02')
        self.game.recent[1].invoke()
        self.assertEqual(self.game.color, '#ABCD09')

    def test_picker_and_foreground_loss_leave_studio_running(self):
        self.start('free')
        game = self.game

        def pick(**options):
            self.assertIs(options['parent'], self.root)
            self.host.in_foreground = lambda: False
            self.host.pause_if_away()
            self.host.check_focus(None)
            self.host.minimized(SimpleNamespace(widget=self.root))
            return (255, 255, 255), '#ffffff'

        with patch('extras.games.pixel_studio.game.colorchooser.askcolor', side_effect=pick):
            game.custom_button.invoke()
        self.assertTrue(game.running)
        self.assertEqual(game.color, PALETTE['Snow'])
        self.assertEqual(game.action.cget('text'), 'Pause')
        self.draw(1, 1)
        self.assertEqual(game.grid.pixels[33], '#FFFFFF')
        game.action.invoke()
        self.assertFalse(game.running)

    def test_requirements_before_start_and_repeat_after_menu(self):
        game = self.game
        game.projects.selection_set('beacon')
        self.root.update()
        self.assertEqual(game.mode, 'ready')
        details = game.panel.winfo_children()[1]
        text = ' '.join(str(w.cget('text')) for w in details.winfo_children())
        for phrase in ('40 coins', 'Fill 5', '8+ Sun', '2 colors'):
            self.assertIn(phrase, text)
        game.action.invoke()
        self.root.update()
        self.assertTrue(game.finish_button.instate(['disabled']))
        self.draw(0, 0, (31, 0))
        game.swatches['Sun'].invoke()
        self.draw(0, 1, (19, 1))
        self.assertFalse(game.finish_button.instate(['disabled']))
        game.finish_button.invoke()
        self.assertTrue(game.finish_button.instate(['disabled']))
        self.assertEqual(self.host.progress.wallet.coins, 40)
        self.assertIn('10 coins', game.payout.cget('text'))
        self.assertFalse(any(game.grid.pixels))
        self.host.menu()
        self.open()
        self.assertEqual(self.game.projects.item('beacon', 'values')[1], '10')
        self.assertEqual(self.host.progress.wallet.coins, 40)

    def test_paused_canvas_rejects_input_and_shutdown_resumes_draft(self):
        self.start('free')
        self.draw(0, 0)
        self.game.pause()
        self.draw(1, 0)
        self.assertIsNone(self.game.grid.pixels[1])
        self.game.action.invoke()
        self.game.finish_button.invoke()
        self.assertEqual(self.host.progress.wallet.coins, 0)
        image = next((self.directory / 'drawings').glob('*.png'))
        bitmap = tk.PhotoImage(file=str(image))
        self.assertEqual((bitmap.width(), bitmap.height()), (512, 512))
        self.assertEqual(bitmap.get(16, 0), (255, 255, 255))
        self.assertFalse(bitmap.transparency_get(16, 0))
        self.assertFalse(bitmap.transparency_get(15, 0))
        self.draw(2, 0)
        self.game.choose()
        self.start('moon')
        self.assertEqual(self.game.grid.pixels[2], PALETTE['Ink'])
        self.signals.open = False
        self.root.after_cancel(self.host.parent_check)
        self.host.check_parent()
        saved, warning = SaveManager(self.directory).load()
        self.assertFalse(warning)
        self.assertEqual(saved.games['pixel_studio']['project'], 'moon')
        self.assertEqual(saved.games['pixel_studio']['draft'][2], PALETTE['Ink'])
        self.assertEqual(len(saved.inventory.snapshot()['drawings']), 1)
