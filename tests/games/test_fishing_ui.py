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
from extras.games.deep_catch.tackle import SPOTS, SURFACE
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
        restored, notice = self.storage.load()
        self.assertFalse(notice)
        self.assertEqual(restored.games['deep_catch'], saved)
        self.host.progress = restored
        self.host.play('deep_catch')
        self.game = self.host.game
        self.root.update()
        self.assertEqual(self.game.state, saved)
        self.assertFalse(self.game.timers)
        # Compare before pumping Tk again. Once resumed, a frame may legitimately run.
        self.game.action.invoke()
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
            clock.return_value += 0.010
            game.frame_step()
            self.assertAlmostEqual(game.fishing.clock - initial, 0.042)
            game.pause()
            clock.return_value += 500
            game.start()
            self.assertAlmostEqual(game.fishing.clock - initial, 0.042)
            self.assertFalse(game.held)
            self.assertTrue(all(call.args[0] > 0 for call in later.call_args_list))

    def test_collection_sell_keep_and_round_trip(self):
        bonuses = 0
        for sell in (True, False):
            self.hook()
            game = self.game
            game.fishing.line['reeled'] = game.fishing.target - 0.01
            game.last_tick -= 1.05
            game.frame_step()
            self.assertEqual(game.fishing.phase, 'caught')
            fish = game.fishing.line['fish']
            bonuses += game.fishing.line.get('bonus', 0)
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
        self.assertEqual(self.host.progress.wallet.coins, coins + bonuses)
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

    def test_weather_night_lighting_and_boat_on_the_clock(self):
        game = self.game
        scene = game.scene
        fish = game.fishing
        self.assertFalse(scene.find_withtag('lantern'))
        for seconds, weather in [(95, 'wind'), (179, 'rain'), (240, 'fog'), (338, 'rain')]:
            fish.state['clock'] = seconds
            game.animation = seconds
            game.refresh()
            self.assertEqual(scene.conditions.weather, weather)
            self.assertTrue(scene.find_withtag(weather))
        self.assertTrue(scene.find_withtag('lantern'))
        self.assertTrue(scene.find_withtag('stars'))
        self.assertTrue(scene.find_withtag('orb'))
        before = scene.bbox('boat')
        self.assertTrue(0 < before[0] < screen.WIDTH * scene.factor)
        fish.tick(2, False)
        game.animation += 2
        game.refresh()
        self.assertLess(scene.bbox('boat')[0], before[0])

    def test_jump_cast_bite_bend_shadow_and_splashes(self):
        game = self.game
        fish = game.fishing
        fish.tick(fish.config['jump']['first_seconds'] + 0.5, False)
        game.animation = fish.clock
        game.refresh()
        tackle = game.scene.tackle
        self.assertTrue(tackle.visible['jump'])
        spot, _ = fish.jump
        with patch.object(fish.rng, 'randrange', return_value=0):
            scale = game.scene.factor
            game.scene.event_generate('<Button-1>', x=round(SPOTS[spot]*scale), y=round(SURFACE*scale))
        self.assertEqual(fish.line['spot'], spot)
        self.assertLess(fish.line['wait'], fish.config['bite_seconds'][0])
        self.assertTrue(tackle.visible['drops'])
        self.assertFalse(tackle.visible['jump'])
        fish.tick(fish.line['wait'], False)
        game.animation += 3
        game.refresh()
        top = game.scene.coords(tackle.float_top)[1]
        fish.tick(fish.config['animation']['dip_seconds']/2, False)
        game.refresh()
        self.assertGreater(game.scene.coords(tackle.float_top)[1], top)
        self.assertTrue(tackle.visible['hooked'])
        self.assertFalse(tackle.visible['drops'])
        positions = []
        for tension, fraction in [(20, 0.75), (90, 0.25)]:
            fish.line.update(tension=tension, elapsed=fish.config['bite_grace_seconds']
                             + fraction*fish.config['tug_period_seconds'])
            game.refresh()
            positions.append((game.scene.coords(tackle.rod)[-1], game.scene.bbox(tackle.shadow)[0]))
        self.assertGreater(positions[1][0], positions[0][0])
        self.assertGreater(positions[1][1], positions[0][1])
        fish.line.update(tension=50, reeled=fish.target-0.01)
        game.last_tick -= 0.15
        game.frame_step()
        self.assertTrue(tackle.visible['drops'])
        self.assertFalse(tackle.visible['hooked'])
        landed = fish.line['fish']
        labels = ' '.join(game.scene.itemcget(i, 'text') for i in game.scene.find_withtag('catch')
                          if game.scene.type(i) == 'text')
        for expected in ('New record!', landed['species'], f"{landed['size']:.1f} cm",
                         f"{landed['value']} coins"):
            self.assertIn(expected, labels)

    def test_sound_failure_never_stops_play_and_button_saves(self):
        game = self.game
        self.assertTrue(game.sounds.muted)
        with patch('extras.games.shared.sound.write_clip', side_effect=OSError('no audio')):
            game.mute_button.invoke()
        self.assertTrue(game.sounds.failed)
        self.assertFalse(self.storage.load()[0].preferences['muted'])
        self.hook()
        game.held = True
        game.last_tick -= 4
        game.frame_step()
        self.assertTrue(game.running)
        self.assertTrue(game.fishing.snapped)
        game.mute_button.invoke()
        self.assertTrue(self.storage.load()[0].preferences['muted'])
        self.host.menu()
        self.open_game()
        self.assertTrue(self.game.sounds.muted)

    def test_cue_dispatch_and_ambient_cap(self):
        game = self.game
        self.assertGreaterEqual(game.interval(), 1/15)
        game.fishing.config['animation']['ambient_fps'] = 60
        self.assertGreaterEqual(game.interval(), 1/15)
        with patch.object(game.sounds, 'play') as play:
            # Tk may have painted an initial frame during setup. Start at
            # the next scheduled wave and check it only plays once.
            game.animation = max(game.animation, game.next_wave)
            game.play_effects('idle')
            game.play_effects('idle')
            game.cast()
            game.last_tick -= game.fishing.line['wait']+0.01
            game.frame_step()
            game.held = True
            game.last_tick -= 0.1
            game.frame_step()
            game.last_tick -= 4
            game.frame_step()
            self.assertEqual([call.args[0] for call in play.call_args_list],
                             ['waves', 'splash', 'bite', 'reel', 'snap'])
