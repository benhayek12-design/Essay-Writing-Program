"""Earn the entire profile from a new game. Check time, rewards and old data."""
from copy import deepcopy
import json
from pathlib import Path
import random
import tempfile
import unittest
from unittest.mock import patch

from extras.games.deep_catch.fishing import Fishing
from extras.games.harbor_town.economy import Town
from extras.games.pixel_studio.canvas_model import Grid
from extras.games.pixel_studio.commissions import BRIEFS, PALETTE
from extras.games.pixel_studio.prompts import PROMPTS
from extras.games.pixel_studio.stamps import MASKS
from extras.games.pixel_studio.studio import Studio
from extras.games.shared.book import album
from extras.games.shared.player import TITLES, level, level_progress, update
from extras.games.shared.save_manager import Progress, SaveManager
from tests.games.test_deep_catch import hook, land
from tests.games.test_pixel_studio import solution


SETTINGS = json.loads((Path(__file__).resolve().parents[2]/'extras/games/settings.json').read_text())
STUDIO = SETTINGS['pixel_studio']
TOWN = SETTINGS['harbor_town']
FISHING = SETTINGS['deep_catch']
RULES = SETTINGS['player']


class SharedTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.storage = SaveManager(Path(directory.name))
        self.storage.player_rules = RULES

    def test_every_stamp_is_a_single_bounded_edit_even_on_an_edge(self):
        self.assertEqual(len(MASKS), 10)
        for name, mask in MASKS.items():
            for x, y in ((16,16),(0,0),(31,31),(31,0),(0,31)):
                g = Grid(['#FFFFFF', '#141414', None, '#FF2345']*256)
                before = g.pixels.copy()
                changed = g.stamp(x,y,mask,'#FFFFFF')
                after = g.pixels.copy()
                expected = {i for i, (a,b) in enumerate(zip(before,after)) if a != b}
                self.assertEqual(expected, set(changed), name)
                self.assertTrue(all(abs(i%32-x)<=3 and abs(i//32-y)<=3 for i in changed))
                self.assertEqual(g.stamp(x,y,mask,'#FFFFFF'), [])
                self.assertEqual(len(g.undo_steps), int(bool(expected)))
                self.assertEqual(set(g.undo()), expected)
                self.assertEqual(g.pixels, before)
                self.assertEqual(set(g.redo()), expected)
                self.assertEqual(g.pixels, after)
        self.assertFalse(g.stamp(-1,0,mask,'#FFFFFF'))

    def test_prompts_rotate_at_dawn_and_pay_once(self):
        p = Progress()
        titles = set()
        for index in range(len(PROMPTS)):
            studio = Studio(p, STUDIO)
            studio.project = 'daily'
            title = studio.brief.title
            titles.add(title)
            studio.grid.reset([PALETTE['Sun']]*1024)
            with self.assertRaises(ValueError):
                studio.finish(self.storage)
            studio.grid.reset(solution(studio.brief))
            studio.finish(self.storage)
            p, warning = self.storage.load()
            self.assertFalse(warning)
            self.assertEqual(p.wallet.coins, (index+1)*STUDIO['daily_coins'])
            retry = Studio(p, STUDIO)
            retry.grid.reset(solution(retry.brief))
            self.assertTrue(retry.daily_done)
            with self.assertRaises(ValueError):
                retry.finish(self.storage)
            fish = Fishing(p, FISHING)
            fish.tick(599, False)
            self.assertEqual(retry.brief.title, title)
            Town(p, TOWN).tick()
            self.assertFalse(retry.daily_done)
            self.assertNotEqual(retry.brief.title, title)
        self.assertEqual(len(titles), len(PROMPTS))

    def test_failure_cannot_grant_xp_or_the_prompt(self):
        studio = Studio(Progress(), STUDIO)
        studio.project = 'daily'
        studio.grid.reset(solution(studio.brief))
        old = deepcopy(studio.progress.snapshot())
        with patch('extras.games.shared.save_manager.replace_file', side_effect=OSError):
            with self.assertRaises(OSError):
                studio.finish(self.storage)
        self.assertEqual(studio.progress.snapshot(), old)
        self.assertFalse(studio.daily_done)

    def test_xp_curve_boundaries_and_cap(self):
        from decimal import Decimal

        total = 0
        for previous in range(1, 50):
            cost = round(100 * Decimal('1.15') ** (previous-1))
            self.assertEqual(level_progress({'xp':total}, RULES), (previous, 0))
            self.assertEqual(level_progress({'xp':total+cost-1}, RULES),
                             (previous, (cost-1)/cost))
            total += cost
        for xp in (total, total+1, 10**9):
            self.assertEqual(level_progress({'xp':xp}, RULES), (50, 1))

    def test_existing_xp_is_preserved_and_releveled_without_new_credits(self):
        old = Progress()
        old.games['player'] = dict(xp=520, credits={'deep_catch':52}, badges=['bite','angler'])
        self.storage.primary.write_text(json.dumps(old.snapshot()))
        loaded, warning = self.storage.load()
        self.assertFalse(warning)
        self.assertFalse(update(loaded, RULES))
        self.assertEqual(level(loaded.games['player'], RULES), 5)
        self.storage.save(loaded)
        self.assertEqual(self.storage.load()[0].snapshot(), old.snapshot())

    def test_identical_xp_and_level_credit_across_games(self):
        rules = dict(RULES, xp_per_action=17, xp_per_level=34)
        p = Progress(5000)
        f = Fishing(p, FISHING, random.Random(17))
        town = Town(p,TOWN)
        hook(f)
        land(f)
        update(p,rules)
        data = p.games['player']
        self.assertEqual(data['xp'], 17)
        self.assertEqual(level(data,rules), 1)
        self.assertTrue(town.buy('stand','staff'))
        update(p,rules)
        self.assertEqual(data['xp'], 34)
        self.assertEqual(level(data,rules), 2)
        p.inventory.finish_drawing(['#abcdef']*1024)
        update(p,rules)
        self.assertEqual(data['xp'], 51)
        self.assertFalse(update(p,rules))
        self.assertEqual(data['xp'], 51)
        self.assertEqual(set(data['credits'].values()), {1})

    def test_earn_every_achievement_from_zero_without_granting_items_or_coins(self):
        p = Progress()
        self.assertFalse(update(p,RULES))
        fish = Fishing(p,FISHING,random.Random(27))
        for i in range(2400):
            fish.travel(('dock','reef','deep_water')[i%3])
            hook(fish)
            land(fish)
            fish.decide(True)
            if len(fish.log)==20 and len(fish.kit.notes)==10 and p.wallet.coins >= 44000:
                break
        for group in ('bait','rod'):
            for key in FISHING[group]:
                self.assertTrue(fish.kit.purchase(group,key))
        studio = Studio(p,STUDIO)
        for i, name in enumerate(MASKS):
            self.assertTrue(studio.stamp(name, 5+i%5*5, 8+i//5*12, '#1666AF'))
        for key in ['daily']+[brief.key for brief in BRIEFS]:
            studio.project = key
            studio.grid.reset(solution(studio.brief))
            studio.finish(self.storage)
        p = studio.progress
        t = Town(p, TOWN)
        for _ in range(t.board.rules['local']['count']):
            t.buy_fish()
        self.assertTrue(t.board.deliver('local'))
        for name, plan in t.plans.items():
            if name!='stand':
                self.assertTrue(t.open(name))
            for group in ('staff','upgrades'):
                for _ in plan[group]:
                    self.assertTrue(t.buy(name,group))
        for i, decoration in enumerate(TOWN['decorations']):
            self.assertTrue(t.decorate(decoration,i))
        keys = list(t.inventory.available('drawings'))[:5]
        for key in keys:
            self.assertTrue(t.place('gallery',key))
        for style in t.gallery.frames:
            self.assertTrue(t.gallery.fit(keys[0],style))
        self.assertTrue(t.gallery.open_show('Open water',keys))
        self.storage.save(p)
        restored, message = self.storage.load()
        self.assertFalse(message)
        self.assertEqual(len(TITLES), 30)
        self.assertEqual(set(restored.games['player']['badges']), set(TITLES))
        for category, rows in album(restored,SETTINGS).items():
            self.assertTrue(all(found for _,found in rows),category)
        self.assertFalse(update(restored,RULES))

    def test_pre_profile_progress_credited_once_and_no_sample_art_xp(self):
        old = Progress(5000)
        town = Town(old,TOWN)
        town.open('gallery')
        town.place('gallery',town.buy_print())
        town.place('gallery',town.inventory.finish_drawing(['#EEEEEE']*1024))
        fish = Fishing(old, FISHING, random.Random(78))
        hook(fish)
        land(fish)
        old.games['pixel_studio'] = dict(completed={'tide':1},draft=['#FFFFFF']*1024)
        raw = deepcopy(old.snapshot())
        loaded = Progress.decode(json.dumps(raw))
        new = update(loaded,RULES)
        self.assertTrue({'gallery','bite','client','print'}.issubset(new))
        self.assertEqual(loaded.games['player']['xp'], 3*RULES['xp_per_action'])
        self.storage.save(loaded)
        reloaded, warning = self.storage.load()
        self.assertFalse(warning)
        self.assertFalse(update(reloaded,RULES))
        self.assertEqual(reloaded.snapshot(),loaded.snapshot())
        reloaded.games.pop('player')
        self.assertEqual(reloaded.snapshot(),raw)


class ExhibitionTests(unittest.TestCase):
    def setUp(self):
        self.p = Progress(10000)
        self.t = Town(self.p,TOWN,seed=5)
        self.t.open('gallery')
        self.gallery = self.t.gallery
        self.keys = []
        for i in range(5):
            key = self.p.inventory.finish_drawing([PALETTE['Sea']]*1024)
            self.assertTrue(self.t.place('gallery',key))
            self.keys.append(key)
        self.topic = 'Open water'

    def test_invalid_shows_and_no_stacking_or_removal(self):
        g = self.gallery
        sample = self.t.buy_print()
        self.t.place('gallery',sample)
        for keys in (self.keys[:4],self.keys[:4]+[sample],[self.keys[0]]*5,self.keys+[sample]):
            self.assertFalse(g.open_show(self.topic,keys))
        self.assertFalse(g.open_show('Sunset',self.keys))
        self.assertTrue(g.open_show(self.topic,self.keys))
        self.assertFalse(g.open_show(self.topic,self.keys))
        self.assertFalse(self.t.withdraw('gallery',self.keys[1]))
        self.assertFalse(g.fit(sample,'pine'))

    def test_framing_upgrades_preserve_art_and_charge_only_the_difference(self):
        key = self.keys[0]
        before = self.p.wallet.coins
        last = self.gallery.income(key)
        for style,item in self.gallery.frames.items():
            self.assertTrue(self.gallery.fit(key,style))
            self.assertFalse(self.gallery.fit(key,style))
            self.assertEqual(before - self.p.wallet.coins, item['cost'])
            self.assertGreater(self.gallery.income(key),last)
            last = self.gallery.income(key)
        self.assertTrue(self.t.withdraw('gallery',key))
        self.assertEqual(self.p.inventory.available('drawings')[key],[PALETTE['Sea']]*1024)
        self.assertTrue(self.t.place('gallery',key))
        self.assertEqual(self.gallery.income(key),last)

    def test_exact_bonus_and_expiry_after_reload_and_restart(self):
        self.t.clock['clock'] = 120.5
        base = self.gallery.rate()
        self.assertTrue(self.gallery.open_show(self.topic,self.keys))
        control = Progress.decode(json.dumps(self.p.snapshot()))
        control.games['harbor_town'].pop('show')
        other = Town(control,TOWN)
        town = self.t
        for tick in range(600):
            if tick == 355:
                town.restart_shift()
                town = Town(Progress.decode(json.dumps(self.p.snapshot())),TOWN)
            self.assertGreater(town.gallery.rate(),base)
            town.tick()
            other.tick()
        self.assertEqual(town.wallet.coins-other.wallet.coins,TOWN['exhibition']['income_per_day'])
        self.assertFalse(town.gallery.show)
        self.assertEqual(town.gallery.rate(),base)
        self.assertTrue(town.withdraw('gallery',self.keys[0]))

    def test_time_fishing_ends_show_without_offline_pay(self):
        self.assertTrue(self.gallery.open_show(self.topic,self.keys))
        coins = self.p.wallet.coins
        Fishing(self.p,FISHING).tick(600,False)
        self.assertFalse(self.gallery.show)
        self.assertEqual(self.p.wallet.coins,coins)
        self.assertNotIn('show',Town(self.p,TOWN).state)
