"""Real Tk widgets with disposable saves and deterministic focus checks."""
import json
import os
from pathlib import Path
import tempfile
import time
import tkinter as tk
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from extras.games.launcher import Launcher
from extras.games.shared.save_manager import SaveManager


@unittest.skipUnless(os.name == 'nt', 'Windows Tk desktop')
class TownWindowTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.storage = SaveManager(Path(folder.name))
        self.root = tk.Tk()
        self.errors = []
        self.root.report_callback_exception = lambda kind, value, tb: self.errors.append(value)
        settings = Path(__file__).resolve().parents[2] / 'extras/games/settings.json'
        signals = SimpleNamespace(open=True, activation=0, busy=True)
        self.host = Launcher(self.root, signals, self.storage, dict(json.loads(settings.read_text()), debug=False))
        self.addCleanup(self.host.close)
        self.host.in_foreground = lambda: True
        self.root.update()
        self.host.progress.wallet.earn(20000)
        self.open_game()

    def tearDown(self):
        self.assertFalse(self.errors)

    def open_game(self, title='Harbor Town'):
        options = self.host.options.winfo_children()
        next(button for button in options if button.cget('text') == title).invoke()
        self.root.update()
        self.game = self.host.game
        self.game.action.invoke()
        self.root.update()

    def choose(self, x, name):
        scale = self.game.wharf.factor
        self.game.wharf.event_generate('<Button-1>', x=round(x*scale), y=round(77*scale))
        self.assertEqual(self.game.name, name)
        self.game.unlock.invoke()
        self.root.update()
        self.assertIn(name, self.game.town.venues)

    def test_play_all_three_through_one_menu_and_reload(self):
        self.choose(325, 'gallery')
        self.choose(738, 'aquarium')
        self.host.menu()
        self.open_game('Pixel Studio')
        canvas = self.game.canvas
        canvas.event_generate('<Button-1>', x=1, y=1)
        canvas.event_generate('<ButtonRelease-1>', x=1, y=1)
        self.game.finish_button.invoke()
        drawing, = self.host.progress.inventory.available('drawings')
        self.host.menu()
        self.open_game('Deep Catch')
        self.game.cast_button.invoke()
        fishing = self.game.fishing
        fishing.tick(fishing.line['wait'], False)
        for _ in range(900):
            if fishing.phase != 'fight':
                break
            fishing.tick(1/30, fishing.line['tension'] < 50)
        self.assertEqual(fishing.phase, 'caught')
        self.game.decide(False)
        fish, = self.host.progress.inventory.available('fish')
        self.host.menu()
        self.open_game()
        for name, key in [('gallery', drawing), ('aquarium', fish)]:
            self.game.select(name)
            self.assertEqual(self.game.stock.selected(), key)
            self.game.stock.move.invoke()
        self.host.menu()
        saved, warning = self.storage.load()
        self.assertFalse(warning)
        venues = saved.games['harbor_town']['venues']
        self.assertIsNotNone(venues['gallery']['items'][drawing][0])
        species = venues['aquarium']['items'][fish]['species']
        self.assertEqual(saved.games['deep_catch']['log'][species]['count'], 1)
        self.assertEqual(saved.inventory.snapshot(), {'drawings': {}, 'fish': {}})

    def test_hire_set_price_and_reopen_gallery(self):
        game = self.game
        self.assertEqual(self.host.word.cget('text'), 'Word task running')
        self.choose(325, 'gallery')
        visitors = game.town.customers('gallery')
        game.plus.invoke()
        self.assertLess(game.town.customers('gallery'), visitors)
        game.minus.invoke()
        self.assertEqual(game.town.customers('gallery'), visitors)
        for group in game.purchases:
            game.purchases[group].invoke()
            self.assertEqual(game.town.venues['gallery'][group], 1)
        stock = game.stock
        for _ in range(2):
            stock.shop.invoke()
            stock.move.invoke()
        self.assertEqual(len(stock.items), 2)
        scale = stock.preview_area.factor
        stock.preview_area.event_generate('<Button-1>', x=round(84*scale), y=round(6*scale))
        self.assertEqual(stock.selected(), next(iter(stock.items)))
        self.assertEqual(len(stock.images), 3)
        self.assertEqual(stock.images[-1].width(), round(64*scale))
        self.host.menu()
        self.open_game()
        self.game.select('gallery')
        self.assertEqual(len(self.game.stock.images), 3)
        self.game.stock.move.invoke()
        self.assertEqual(len(self.game.stock.items), 1)
        self.assertEqual(len(self.host.progress.inventory.available('drawings')), 1)

    def test_queue_return_and_display_instead(self):
        game = self.game
        stock = game.stock
        stock.shop.invoke()
        key = stock.selected()
        stock.move.invoke()
        self.assertIn(key, game.town.venues['stand']['items'])
        stock.move.invoke()
        self.choose(738, 'aquarium')
        self.assertEqual(stock.selected(), key)
        stock.move.invoke()
        self.choose(538, 'restaurant')
        self.assertFalse(stock.keys)
        self.assertTrue(stock.move.instate(['disabled']))
        self.assertIn(key, game.town.venues['aquarium']['items'])

    def test_real_timer_pause_focus_menu_and_explicit_resume(self):
        game = self.game
        self.assertEqual(len(game.timers), 1)
        start = time.monotonic()
        while game.state['seconds'] == 0 and time.monotonic() - start < 3:
            self.root.update()
            time.sleep(0.01)
        self.assertEqual(game.state['seconds'], 1)
        self.assertGreaterEqual(game.last_tick-start, 0.9)
        self.host.in_foreground = lambda: False
        self.host.pause_if_away()
        self.host.in_foreground = lambda: True
        self.assertFalse(game.timers)
        self.assertFalse(game.running)
        game.tick()
        self.root.update()
        self.assertEqual(game.state['seconds'], 1)
        game.action.invoke()
        self.assertTrue(game.running)
        self.assertEqual(len(game.timers), 1)
        self.host.menu()
        self.assertFalse(game.timers)
        time.sleep(1.05)
        self.root.update()
        self.open_game()
        self.assertEqual(self.game.state['seconds'], 1)

    def test_no_catch_up_early_timer_or_background_ticks(self):
        game = self.game
        with patch.object(game, 'later') as later:
            with patch('extras.games.harbor_town.game.time.monotonic', return_value=game.last_tick+0.2):
                game.tick()
                self.assertEqual(game.state['seconds'], 0)
                self.assertGreaterEqual(later.call_args.args[0], 799)
            with patch('extras.games.harbor_town.game.time.monotonic', return_value=game.last_tick+120):
                game.tick()
                self.assertEqual(game.state['seconds'], 1)
                game.tick()
                self.assertEqual(game.state['seconds'], 1)
        game.help()
        self.assertFalse(game.timers)
        balance = game.town.wallet.coins
        game.stock.purchase()
        game.improve('staff')
        self.assertEqual(game.town.wallet.coins, balance)

    def test_restart_confirms_and_preserves_investments(self):
        game = self.game
        game.purchases['staff'].invoke()
        for _ in range(10):
            game.town.tick()
        coins = game.town.wallet.coins
        game.confirm_restart()
        game.panel.winfo_children()[-1].invoke()
        self.assertEqual(game.state['seconds'], 10)
        game.confirm_restart()
        game.panel.winfo_children()[1].invoke()
        self.assertTrue(game.running)
        self.assertEqual(game.state['seconds'], 0)
        self.assertEqual(game.state['earned'], 0)
        self.assertEqual(game.town.wallet.coins, coins)
        self.assertEqual(game.town.venues['stand']['staff'], 1)

    def test_pages_decorate_orders_and_closing_ledger(self):
        game = self.game
        town = game.town
        game.tabs['decorate'].invoke()
        game.pages.buttons['bench'].invoke()
        game.wharf.event_generate('<Button-1>', x=round(538*game.wharf.factor), y=round(77*game.wharf.factor))
        self.assertEqual(town.decor['bench'], 2)
        game.tabs['manage'].invoke()
        for _ in range(2):
            game.stock.shop.invoke()
        game.tabs['orders'].invoke()
        game.pages.buttons['local'].invoke()
        self.assertTrue(game.pages.buttons['local'].instate(['disabled']))
        self.assertFalse(town.inventory.available('fish'))
        game.tabs['team'].invoke()
        self.root.update()
        self.assertTrue(game.pages.winfo_ismapped())
        game.tabs['manage'].invoke()
        game.purchases['staff'].invoke()
        self.assertEqual(town.level, 2)
        self.assertIn('Level 2', game.feedback.cget('text'))
        town.clock['clock'] = 599
        with patch.object(game, 'later'):
            game.last_tick -= 1
            game.tick()
        self.root.update()
        self.assertEqual(game.pages.page, 'ledger')
        self.assertEqual(game.pages.selected_day, 1)
        game.pages.buttons['today'].invoke()
        self.assertIsNone(game.pages.selected_day)
        game.pages.buttons[1].invoke()
        self.assertEqual(game.pages.selected_day, 1)
        self.host.menu()
        self.open_game()
        self.assertEqual(self.game.town.ledger.history, town.ledger.history)
        self.assertEqual(self.game.town.decor, town.decor)

    def test_customers_storm_lights_and_sound_dispatch(self):
        game = self.game
        t = game.town
        t.clock['clock'] = 340
        with patch.object(game.sounds, 'play') as play, patch.object(game, 'later'):
            self.host.mute_button.invoke()
            self.assertFalse(game.sounds.muted)
            for _ in range(10):
                game.last_tick -= 1
                game.tick()
            self.assertTrue(game.wharf.crowd.lines['stand'])
            self.assertIn('Night', game.status.get())
            t.events.data['remaining'] = 1
            with patch.object(t.events, 'roll') as rng:
                rng.return_value.choices.return_value = ['storm']
                game.last_tick -= 1
                game.tick()
            self.assertIn('Dock closed', game.status.get())
            self.assertFalse(game.wharf.crowd.lines['stand'])
            self.assertTrue(game.wharf.find_withtag('life'))
            self.assertEqual({item.args[0] for item in play.call_args_list}, {'crowd', 'register', 'alert'})
            self.host.mute_button.invoke()
            self.assertTrue(self.storage.load()[0].preferences['muted'])
