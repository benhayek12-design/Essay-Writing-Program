"""Exercise the actual Deep Catch widgets and pause lifecycle with temporary progress."""
from copy import deepcopy
import json
import os
from pathlib import Path
import tempfile
import time
import tkinter as tk
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from extras.games.deep_catch import game as screen
from extras.games.launcher import Launcher
from extras.games.shared.save_manager import SaveManager


@unittest.skipUnless(os.name == 'nt', 'Windows Tk desktop')
class FishingWindowTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.storage = SaveManager(Path(tmp.name))
        self.root = tk.Tk()
        self.errors = []
        self.root.report_callback_exception = lambda kind, value, tb: self.errors.append(value)
        settings = Path(__file__).resolve().parents[2] / 'extras/games/settings.json'
        self.signals = SimpleNamespace(activation=0, busy=False, open=True)
        self.host = Launcher(self.root, self.signals, self.storage, json.loads(settings.read_text()))
        self.addCleanup(self.host.close)
        self.host.in_foreground = lambda: True
        self.root.update()
        self.open_game()

    def tearDown(self):
        self.assertFalse(self.errors, self.errors)

    def open_game(self):
        options = self.host.options.winfo_children()
        next(button for button in options if button.cget('text') == 'Deep Catch').invoke()
        self.root.update()
        self.game = self.host.game
        self.game.action.invoke()
        self.root.update()

    def hook(self):
        game = self.game
        game.cast_button.invoke()
        self.assertEqual(game.fishing.phase, 'waiting')
        self.assertTrue(game.cast_button.instate(['disabled']))
        game.fishing.tick(game.fishing.line['wait'], False)
        game.refresh()
        self.assertEqual(game.fishing.phase, 'fight')

    def test_space_release_and_focus_pause_freeze_everything(self):
        self.hook()
        game = self.game
        game.area.focus_force()
        self.root.update()
        game.area.event_generate('<KeyPress-space>')
        self.assertTrue(game.held)
        game.area.event_generate('<KeyRelease-space>')
        self.assertFalse(game.held)
        game.area.event_generate('<KeyPress-space>')
        self.assertTrue(game.held)
        self.assertEqual(len(game.timers), 1)
        self.host.in_foreground = lambda: False
        time.sleep(0.14)
        self.root.update()
        self.assertEqual(game.mode, 'paused')
        self.assertFalse(game.held)
        self.assertFalse(game.timers)
        before = deepcopy(game.state)
        frame = game.animation
        self.host.in_foreground = lambda: True
        time.sleep(0.16)
        self.root.update()
        self.assertFalse(game.running)
        self.assertEqual(game.state, before)
        self.assertEqual(game.animation, frame)
        with patch.object(screen.ctypes.windll.user32, 'GetKeyState', return_value=0x8000):
            game.action.invoke()
        self.assertEqual(len(game.timers), 1)
        game.press(None)  # Windows key repeat after returning to the game
        self.assertFalse(game.held)
        game.release(None)
        game.press(None)
        self.assertTrue(game.held)
        self.assertEqual(game.state, before)

    def test_pause_cancels_wait_and_close_preserves_it(self):
        game = self.game
        game.places['reef'].invoke()
        game.cast_button.invoke()
        game.pause()
        saved = deepcopy(game.state)
        self.assertEqual(saved['location'], 'reef')
        self.assertFalse(game.timers)
        self.host.menu()
        self.open_game()
        self.assertEqual(self.game.state, saved)
        self.assertEqual(len(self.game.timers), 1)
        self.game.help()
        self.assertFalse(self.game.timers)

    def test_frame_cap_and_no_catch_up_after_resume(self):
        game = self.game
        game.pause()
        with patch.object(game, 'later') as later, patch.object(screen.time, 'monotonic') as clock:
            clock.return_value = 1000
            game.start()
            self.hook()
            initial = game.fishing.clock
            clock.return_value += 0.032
            game.frame_step()
            self.assertEqual(game.fishing.clock, initial)
            clock.return_value += 0.003
            game.frame_step()
            self.assertAlmostEqual(game.fishing.clock - initial, 0.035)
            game.pause()
            clock.return_value += 500
            game.start()
            self.assertAlmostEqual(game.fishing.clock - initial, 0.035)
            self.assertFalse(game.held)
            self.assertTrue(all(call.args[0] > 0 for call in later.call_args_list))

    def test_collection_sell_keep_and_round_trip(self):
        for sell in (True, False):
            self.hook()
            game = self.game
            game.fishing.line['reeled'] = game.fishing.target - 0.01
            game.last_tick -= 1.05
            game.frame_step()
            self.assertEqual(game.fishing.phase, 'caught')
            fish = game.fishing.line['fish']
            stored = SaveManager(self.storage.directory).load()[0]
            self.assertEqual(stored.games['deep_catch']['round']['fish'], fish)
            self.assertEqual(game.book.table.selection(), (fish['species'],))
            if sell:
                game.sell_button.invoke()
                coins = fish['value']
            else:
                game.keep_button.invoke()
            self.assertEqual(game.fishing.phase, 'idle')
            self.assertTrue(game.keep_button.instate(['disabled']))
            self.host.menu()
            self.open_game()
        self.assertEqual(self.host.progress.wallet.coins, coins)
        self.assertEqual(len(self.host.progress.inventory.snapshot()['fish']), 1)
        self.assertEqual(sum(r['count'] for r in self.game.fishing.log.values()), 2)
        self.assertEqual(len(self.game.book.table.get_children()), 20)

    def test_location_and_night_scene_changes_are_in_place(self):
        game = self.game
        for place in ('dock', 'reef', 'deep_water'):
            game.travel(place)
            for period in ('day', 'night'):
                game.refresh()
                scene = game.scene
                self.assertEqual(scene.background, (place, period))
                before = scene.find_all()
                for step in range(5):
                    scene.draw(game.fishing, step / 5)
                self.assertEqual(scene.find_all(), before)
                game.fishing.tick(300, False)
