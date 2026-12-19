"""Windows checks for the new controls, notifications and the collection book."""
import json
import os
from pathlib import Path
import tempfile
import tkinter as tk
from types import SimpleNamespace
import unittest

from extras.games.harbor_town.economy import Town
from extras.games.launcher import Launcher
from extras.games.shared.save_manager import SaveManager
from tests.games.test_pixel_studio import solution


@unittest.skipUnless(os.name == 'nt', 'Requires Windows Tk')
class ProfileTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = tk.Tk()
        self.errors = []
        self.root.report_callback_exception = lambda kind, value, tb: self.errors.append(value)
        settings = Path(__file__).resolve().parents[2] / 'extras/games/settings.json'
        self.settings = json.loads(settings.read_text())
        self.host = Launcher(self.root, SimpleNamespace(open=True, busy=False, activation=0),
                             SaveManager(Path(folder.name)), self.settings)
        self.host.in_foreground = lambda:True
        self.addCleanup(self.host.close)
        self.root.update()

    def tearDown(self):
        self.assertFalse(self.errors, self.errors)

    def test_daily_prompt_stamp_notification_and_repeat(self):
        self.host.play('pixel_studio')
        game = self.host.game
        game.projects.selection_set('daily')
        self.root.update()
        game.action.invoke()
        self.root.update()
        self.assertIn('Daily', game.payout.cget('text'))
        game.stamps['Star'].invoke()
        game.canvas.event_generate('<Button-1>', x=2, y=3)
        game.canvas.event_generate('<ButtonRelease-1>', x=2, y=3)
        self.assertEqual(game.state['stamps'], ['Star'])
        painted = game.grid.pixels.copy()
        game.undo_button.invoke()
        self.assertFalse(any(game.grid.pixels))
        game.redo_button.invoke()
        self.assertEqual(game.grid.pixels,painted)
        self.host.refresh_player()
        self.assertIsNotNone(self.host.toast)
        self.root.after_cancel(self.host.toast_timer)
        self.host.hide_toast()
        self.host.refresh_player()
        self.assertIsNone(self.host.toast)
        game.render(game.grid.reset(solution(game.studio.brief)))
        game.refresh()
        game.finish_button.invoke()
        self.assertTrue(game.finish_button.instate(['disabled']))
        self.assertTrue(game.studio.daily_done)
        self.assertEqual(self.host.progress.wallet.coins,self.settings['pixel_studio']['daily_coins'])
        self.host.menu()
        self.host.play('pixel_studio')
        self.assertTrue(self.host.game.studio.daily_done)

    def test_rank_in_every_game_and_every_book_tab(self):
        for key in self.host.games:
            self.host.play(key)
            game = self.host.game
            game.action.invoke()
            self.root.update()
            self.assertTrue(self.host.rank.winfo_ismapped())
            self.host.rank.invoke()
            self.root.update()
            self.assertFalse(game.running)
            self.assertFalse(game.timers)
            book = self.host.book
            for i in range(3):
                book.switch(False,i)
                self.root.update()
            for i in range(6):
                book.switch(True,i)
                self.root.update()
                self.assertTrue(book.paper.winfo_ismapped())
            book.buttons['Close'].invoke()
            self.assertFalse(game.running)
            game.action.invoke()
            self.assertTrue(game.running)
            self.host.menu()

    def test_open_show_from_studio_and_visit_in_town(self):
        self.host.progress.wallet.earn(10000)
        town = Town(self.host.progress,self.settings['harbor_town'])
        town.open('gallery')
        for i in range(5):
            uid = town.inventory.finish_drawing(['#1666AF'] + [None]*1023)
            town.place('gallery',uid)
        for key in ('pixel_studio','harbor_town'):
            self.host.play(key)
            game = self.host.game
            game.action.invoke()
            game.workshop.invoke()
            self.root.update()
            self.assertFalse(game.running)
            room = game.room
            if key=='pixel_studio':
                for uid in room.wall:
                    button = room.buttons[uid]
                    self.root.update()
                    button.event_generate('<ButtonPress-1>', x=10,y=10)
                    button.event_generate('<ButtonRelease-1>', x=10,y=10)
                self.assertEqual(len(room.selected),5)
                room.buttons['pine'].invoke()
                room.buttons['start'].invoke()
                self.assertEqual(room.gallery.frame(uid)['name'],'Driftwood')
            self.assertTrue(room.gallery.show)
            self.assertTrue(room.buttons['start'].instate(['disabled']))
            game.action.invoke()
            if key=='harbor_town':
                game.select('gallery')
                self.assertTrue(game.stock.move.instate(['disabled']))
            self.host.menu()
