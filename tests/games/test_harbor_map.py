"""Exercise the harbor map, themed top bar and fishing shop with disposable progress."""
import json
import os
from pathlib import Path
import tempfile
import time
import tkinter as tk
from tkinter import ttk
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from extras.games.launcher import Launcher
from extras.games.shared import theme
from extras.games.shared.save_manager import SaveManager


@unittest.skipUnless(os.name == 'nt', 'Windows Tk desktop')
class MapTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = tk.Tk()
        self.errors = []
        self.root.report_callback_exception = lambda kind, value, tb: self.errors.append(value)
        settings = Path(__file__).resolve().parents[2] / 'extras/games/settings.json'
        self.signals = SimpleNamespace(activation=0, busy=False, open=True)
        self.host = Launcher(self.root, self.signals, SaveManager(Path(folder.name)),
                             json.loads(settings.read_text()))
        self.addCleanup(self.host.close)
        self.host.in_foreground = lambda: True
        self.root.update()

    def tearDown(self):
        self.assertFalse(self.errors)

    def test_map_landmarks_hover_press_and_navigation(self):
        def check_buttons(parent):
            for widget in parent.winfo_children():
                self.assertNotIsInstance(widget, (ttk.Button, tk.Button))
                check_buttons(widget)

        for key, x, y in [('deep_catch', 179, 211), ('pixel_studio', 448, 146), ('harbor_town', 712, 178)]:
            scene = self.host.options
            sign = scene.signs[key]
            x, y = round(x*scene.factor), round(y*scene.factor)
            scene.event_generate('<Motion>', x=x, y=y)
            self.assertTrue(sign.hover)
            scene.event_generate('<ButtonPress-1>', x=x, y=y)
            self.assertTrue(sign.pressed)
            scene.event_generate('<ButtonRelease-1>', x=x, y=y)
            self.root.update()
            self.assertEqual(self.host.game.key, key)
            self.assertTrue(self.host.back.winfo_ismapped())
            self.assertTrue(self.host.balance.winfo_ismapped())
            self.assertTrue(self.host.mute_button.winfo_ismapped())
            check_buttons(self.root)
            self.host.back.invoke()
            self.root.update()
            self.assertIsNone(self.host.game)

    def test_muting_is_shared_and_transitions_finish(self):
        self.host.mute_button.invoke()
        self.host.play('pixel_studio')
        self.assertEqual(self.host.mute_button.cget('text'), 'Mute')
        self.host.mute_button.invoke()
        self.host.menu()
        self.host.play('deep_catch')
        self.assertTrue(self.host.game.sounds.muted)
        self.assertEqual(self.host.mute_button.cget('text'), 'Unmute')
        self.host.progress.wallet.earn(20)
        self.host.balance.update_coins(20, 280)
        self.assertTrue(self.host.balance.cancel)
        time.sleep(0.34)
        self.root.update()
        self.assertEqual(self.host.balance.offset, 0)
        self.assertEqual(self.host.balance.coins, 20)
        self.assertAlmostEqual(float(self.root.attributes('-alpha')), 1, places=2)

    def test_shop_equips_and_journal_reads_notes_without_fishing_time(self):
        self.host.progress.wallet.earn(1000)
        self.host.play('deep_catch')
        game = self.host.game
        game.action.invoke()
        game.shop_button.invoke()
        self.assertFalse(game.timers)
        gear = game.outfitters
        gear.buttons['bait', 'jig'].invoke()
        gear.buttons['rod', 'drag'].invoke()
        self.assertEqual(game.fishing.kit.equipped, 'jig')
        self.assertEqual(game.fishing.kit.rod, ['drag'])
        self.assertEqual(game.progress.wallet.coins, 130)
        self.assertTrue(gear.buttons['rod', 'reel'].instate(['disabled']))
        game.action.invoke()
        game.book.hunt.invoke()
        self.assertIn('reef', game.book.details.cget('text'))
        game.book.hunt.invoke()
        self.assertIn('deep water', game.book.details.cget('text'))
        self.assertIn('All day', game.book.details.cget('text'))
        game.fishing.kit.finds['bottle'] = 10
        game.journal_button.invoke()
        self.assertFalse(game.timers)
        for i in reversed(range(10)):
            self.assertEqual(gear.letter.itemcget(gear.text, 'text'), game.fishing.kit.notes[i])
            gear.prev.invoke()
        self.assertEqual(gear.page, 0)
        self.assertEqual(game.fishing.clock, 0)
        saved, warning = self.host.storage.load()
        self.assertFalse(warning)
        self.assertEqual(saved.games['deep_catch']['kit']['equipped'], 'jig')

    def test_device_pixel_scaling_preserves_drawing_coordinates(self):
        with patch.object(self.root, 'game_scale', 1.5):
            board = theme.Drawing(self.root, width=400, height=200)
            self.assertEqual(int(board.cget('width')), 600)
            self.assertEqual(int(board.cget('height')), 300)
            line = board.create_line(12, 10, 16, 30, width=2)
            self.assertEqual(tk.Canvas.coords(board, line), [18, 15, 24, 45])
            board.coords(line, 10, 20, 80, 90)
            board.move(line, 2, 1)
            self.assertEqual(board.coords(line), [12, 21, 82, 91])
