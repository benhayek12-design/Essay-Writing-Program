"""Tackle, fishing economy, legacy saves and journal progression."""
from collections import Counter
from copy import deepcopy
import json
import unittest

from extras.games.deep_catch import LOCATIONS, WEATHER
from extras.games.deep_catch.fish_data import TIERS, Waters
from extras.games.deep_catch.fishing import Fishing
from extras.games.deep_catch.tackle_box import NOTES
from extras.games.shared.save_manager import Progress
from tests.games.test_deep_catch import CONFIG, Roll, hook, land


class TackleTests(unittest.TestCase):
    def setUp(self):
        self.game = Fishing(Progress(), CONFIG, Roll(0))
        self.wallet = self.game.progress.wallet

    def test_every_bait_weight_in_each_area_weather_and_time(self):
        waters = Waters(CONFIG)
        for place in LOCATIONS:
            for weather in WEATHER:
                base = waters.weather_odds[place, weather].copy()
                for key, rule in CONFIG['bait'].items():
                    expected = base.copy()
                    if base[rule['target']]:
                        expected[rule['target']] += rule['points']
                        expected[rule['donor']] -= rule['points']
                    for period in ('day', 'night'):
                        rolls = Counter(waters.bite(place, period, Roll(i), weather, key)[0]
                                        for i in range(100))
                        self.assertEqual({tier: rolls[tier] for tier in TIERS}, expected)
                self.assertEqual(waters.weather_odds[place, weather], base)

    def test_buy_everything_from_zero_and_equip_without_double_charge(self):
        game = self.game
        for group in ('bait', 'rod'):
            for key, item in CONFIG[group].items():
                self.assertFalse(game.kit.purchase(group, key))
                for _ in range(60):
                    if self.wallet.coins >= item['cost']:
                        break
                    hook(game)
                    self.assertFalse(game.kit.purchase(group, key))
                    land(game)
                    game.decide(True)
                before = self.wallet.coins
                self.assertTrue(game.kit.purchase(group, key))
                self.assertEqual(self.wallet.coins, before-item['cost'])
                if group == 'bait':
                    self.assertEqual(game.kit.equipped, key)
                    self.assertTrue(game.kit.purchase(group, key))
                    self.assertIsNone(game.kit.equipped)
                    self.assertTrue(game.kit.purchase(group, key))
                else:
                    self.assertFalse(game.kit.purchase(group, key))
                self.assertEqual(self.wallet.coins, before-item['cost'])
                self.assertGreaterEqual(self.wallet.coins, 0)
        saved = Progress.decode(json.dumps(game.progress.snapshot()))
        self.assertEqual(Fishing(saved, CONFIG).kit.data, game.kit.data)

    def test_upgrades_change_fight_and_one_snap_save_persists(self):
        plain = Fishing(Progress(), CONFIG, Roll(0))
        hook(plain)
        game = self.game
        self.wallet.earn(2000)
        for key in CONFIG['rod']:
            game.kit.purchase('rod', key)
        hook(game)
        self.assertLess(game.target, plain.target)
        for g in (plain, game):
            g.tick(CONFIG['bite_grace_seconds'] + 0.4, True)
        self.assertLess(game.line['tension'], plain.line['tension'])
        game.tick(1.5, True)
        self.assertEqual(game.phase, 'fight')
        self.assertEqual(game.line['saves'], 0)
        loaded = Fishing(Progress.decode(json.dumps(game.progress.snapshot())), CONFIG)
        loaded.tick(2, True)
        self.assertEqual(loaded.phase, 'idle')
        self.assertTrue(loaded.snapped)

    def test_land_both_legendaries_and_all_treasure_from_zero(self):
        game = self.game
        for location, species in [('reef', 'Sunken Opal'), ('deep_water', 'Abyss Monarch')]:
            if location == 'deep_water':
                game.tick(300-game.clock, False)
            game.travel(location)
            game.rng = Roll(99)
            hook(game)
            land(game)
            self.assertEqual(game.line['fish']['species'], species)
            game.decide(False)
        results = Counter()
        for i in range(100):
            game.rng = Roll(i)
            hook(game)
            land(game)
            results[game.line.get('find')] += 1
            game.decide(True)
        for key, item in CONFIG['treasure'].items():
            self.assertEqual(results[key], item['percent'])
            self.assertGreater(game.kit.finds[key], 0)

    def test_ten_bottles_in_order_and_no_duplicate_reward_on_reload(self):
        game = self.game
        for i in range(11):
            game.rng = Roll(99)
            hook(game)
            land(game)
            self.assertEqual(game.line['find'], 'bottle')
            self.assertEqual(game.kit.notes, NOTES[:i+1])
            balance = game.progress.wallet.coins
            game = Fishing(Progress.decode(json.dumps(game.progress.snapshot())), CONFIG)
            game.decide(False)
            self.assertEqual(game.progress.wallet.coins, balance)
        self.assertEqual(len(set(game.kit.notes)), 10)

    def test_daily_award_once_and_reset_only_at_dawn(self):
        game = self.game
        hook(game)
        land(game)
        game.decide(False)
        self.assertEqual(game.kit.data['progress'], 0)
        game.tick(150-game.clock, False)
        task = game.kit.challenge
        for i in range(task['count']+1):
            hook(game)
            land(game)
            self.assertEqual(bool(game.line.get('daily')), i == task['count']-1)
            game.decide(False)
            game = Fishing(Progress.decode(json.dumps(game.progress.snapshot())), CONFIG, Roll(0))
        self.assertEqual(game.progress.wallet.coins, task['coins'])
        self.assertEqual(game.kit.data['progress'], task['count'])
        game.tick(game.day-game.clock, False)
        self.assertEqual(game.kit.data['day'], 1)
        self.assertEqual(game.kit.data['progress'], 0)
        self.assertNotEqual(game.kit.challenge, task)

    def test_pre_upgrade_save_keeps_clock_fight_log_other_games_and_wallet(self):
        old = Progress(426)
        old.preferences['muted'] = False
        old.inventory.catch('Harbor Crown', 52, 46)
        old.inventory.finish_drawing(['#10ACAB']*1024)
        old.games['pixel_studio'] = dict(project='free', draft=['#006633']*1024)
        old.games['deep_catch'] = dict(clock=364.0, location='reef',
            log={'Copper Darter': dict(count=12, largest=16.5)},
            round=dict(phase='fight', rarity='common', tension=46, reeled=2, elapsed=3,
                       fish=dict(species='Ribbon Goby', size=12, value=15)))
        snapshot = deepcopy(old.snapshot())
        restored = Progress.decode(json.dumps(snapshot))
        game = Fishing(restored, CONFIG)
        self.assertFalse(game.kit.rod)
        self.assertFalse(game.kit.notes)
        after = deepcopy(restored.snapshot())
        after['games']['deep_catch'].pop('kit')
        self.assertEqual(snapshot, after)
        land(game)

    def test_negative_counts_and_unowned_bait_are_rejected(self):
        for bad in [{'finds': {'bottle': -1}}, {'equipped': 'krill'}, {'day': -2}]:
            self.game.state['kit'] = bad
            with self.assertRaises(ValueError):
                Progress.decode(json.dumps(self.game.progress.snapshot()))
