"""Deterministic fishing rules and shared save checks."""
from collections import Counter
import json
from pathlib import Path
import random
import tempfile
import unittest

from extras.games.deep_catch import LOCATIONS
from extras.games.deep_catch.fish_data import TIERS, Waters
from extras.games.deep_catch.fishing import Fishing
from extras.games.shared.save_manager import Progress, SaveManager


SETTINGS = json.loads((Path(__file__).resolve().parents[2] / 'extras/games/settings.json').read_text())
CONFIG = SETTINGS['deep_catch']


class Roll:
    """Drive every integer bucket, species slot and size endpoint without sampling error."""
    def __init__(self, roll, slot=0, upper=False):
        self.roll, self.slot, self.upper = roll, slot, upper

    def randrange(self, stop):
        assert stop == 100
        return self.roll

    def choice(self, pool):
        return pool[self.slot % len(pool)]

    def randint(self, low, high):
        return high if self.upper else low

    def uniform(self, low, high):
        return low


class FishTests(unittest.TestCase):
    def setUp(self):
        self.waters = Waters(CONFIG)

    def test_exact_rarity_buckets_in_each_location_and_period(self):
        for location in LOCATIONS:
            for period in ('day', 'night'):
                with self.subTest(location=location, period=period):
                    counts = Counter(self.waters.bite(location, period, Roll(i))[0] for i in range(100))
                    self.assertEqual({tier: counts[tier] for tier in TIERS}, CONFIG['rarity_percent'][location])

    def test_twenty_unique_species_and_all_reachable_at_both_size_limits(self):
        catalog = {fish['name']: fish for fish in self.waters.fish}
        self.assertEqual(len(catalog), 20)
        self.assertEqual(Counter(f['rarity'] for f in self.waters.fish),
                         {'common': 8, 'uncommon': 6, 'rare': 4, 'legendary': 2})
        for place in LOCATIONS:
            for period in ('day', 'night'):
                eligible = {name for name, f in catalog.items() if f['location'] == place
                            and f['active'] in ('both', period)}
                for upper in (False, True):
                    seen = set()
                    for i in range(100):
                        for slot in range(8):
                            tier, item = self.waters.bite(place, period, Roll(i, slot, upper))
                            seen.add(item['species'])
                            species = catalog[item['species']]
                            self.assertEqual((tier, item['size'], item['value']),
                                             (species['rarity'], species['cm'][int(upper)], species['value']))
                    self.assertEqual(eligible, seen)

    def test_night_only_and_day_only_switch_at_bite(self):
        self.assertTrue(any(f['active'] == 'night' for f in self.waters.fish))
        for start, expected in [(296, 'Lemon Skipper'), (297, 'Lantern Smelt'),
                                (596, 'Lantern Smelt'), (597, 'Lemon Skipper')]:
            game = Fishing(Progress(), CONFIG, Roll(0, 1))
            game.tick(start, False)
            game.cast()
            game.tick(3.25, False)
            self.assertEqual(game.line['fish']['species'], expected)

    def test_game_clock_wraps_after_ten_minutes(self):
        game = Fishing(Progress(), CONFIG)
        for dt, period, text in [(0, 'day', '06:00'), (299, 'day', '17:57'), (1, 'night', '18:00'),
                                 (150, 'night', '00:00'), (150, 'day', '06:00')]:
            game.tick(dt, False)
            self.assertEqual((game.period, game.time_text), (period, text))
        self.assertEqual(game.clock, 0)

    def test_bad_odds_rejected(self):
        odds = dict(CONFIG['rarity_percent'], dock=dict(CONFIG['rarity_percent']['dock'], rare=4))
        with self.assertRaises(ValueError):
            Waters(dict(CONFIG, rarity_percent=odds))


def hook(game):
    assert game.cast()
    game.tick(game.line['wait'], False)
    assert game.phase == 'fight'


def land(game):
    for _ in range(160):
        if game.phase != 'fight':
            break
        game.tick(0.1, game.line['tension'] < (game.high + game.low) / 2)
    assert game.phase == 'caught'


class TensionTests(unittest.TestCase):
    def setUp(self):
        self.game = Fishing(Progress(), CONFIG, random.Random(3))

    def test_bite_delay_location_lock_and_grace(self):
        game = self.game
        self.assertTrue(game.travel('reef'))
        self.assertTrue(game.cast())
        self.assertFalse(game.cast())
        self.assertFalse(game.travel('dock'))
        wait = game.line['wait']
        self.assertTrue(3 <= wait <= 7)
        game.tick(wait - 0.125, False)
        self.assertEqual(game.phase, 'waiting')
        game.tick(0.125, False)
        self.assertEqual(game.phase, 'fight')
        game.tick(CONFIG['bite_grace_seconds'], False)
        self.assertEqual((game.line['tension'], game.line['reeled']), (50, 0))

    def test_holding_snaps_and_releasing_loses_without_credit(self):
        for held, outcome in [(True, 'snapped'), (False, 'escaped')]:
            hook(self.game)
            self.game.tick(4, held)
            self.assertEqual(self.game.phase, 'idle')
            self.assertIn(outcome, self.game.message)
            self.assertFalse(self.game.log)
            self.assertFalse(self.game.progress.inventory.snapshot()['fish'])
            self.assertEqual(self.game.progress.wallet.coins, 0)

    def test_only_safe_time_advances_reel_and_outside_can_recover(self):
        game = self.game
        hook(game)
        game.tick(CONFIG['bite_grace_seconds'] + 0.05, True)
        self.assertGreater(game.line['tension'], 50)
        self.assertAlmostEqual(game.line['reeled'], 0.05)
        game.line['tension'] = game.high + 10
        game.tick(0.1, False)
        self.assertAlmostEqual(game.line['reeled'], 0.05)
        game.tick(0.4, False)
        self.assertGreater(game.line['reeled'], 0.05)
        self.assertLess(game.line['reeled'], 0.45)

    def test_land_all_difficulties_with_controlled_tension(self):
        for roll, tier in [(0, 'common'), (65, 'uncommon'), (90, 'rare'), (99, 'legendary')]:
            game = Fishing(Progress(), CONFIG, Roll(roll))
            game.travel('reef')
            hook(game)
            self.assertEqual(game.line['rarity'], tier)
            start = game.clock
            land(game)
            self.assertGreaterEqual(game.clock - start + 1e-6, CONFIG['bite_grace_seconds'] +
                                    CONFIG['difficulty'][tier]['reel_seconds'])

    def test_restart_abandons_only_active_line(self):
        hook(self.game)
        self.game.restart()
        self.assertEqual(self.game.phase, 'idle')
        self.assertFalse(self.game.log)
        hook(self.game)
        land(self.game)
        self.game.restart()
        self.assertEqual(self.game.phase, 'caught')


class SaveTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.storage = SaveManager(Path(tmp.name))
        progress = Progress(40)
        progress.inventory.finish_drawing([None] * 1024)
        self.game = Fishing(progress, CONFIG, Roll(0))

    def reload(self):
        self.storage.save(self.game.progress)
        progress, warning = self.storage.load()
        self.assertFalse(warning)
        self.game = Fishing(progress, CONFIG, Roll(0))
        self.assertEqual(len(progress.inventory.snapshot()['drawings']), 1)
        return self.game

    def test_wait_clock_and_fight_restore_without_offline_time(self):
        game = self.game
        game.travel('deep_water')
        game.tick(340, False)
        game.cast()
        game.tick(1, False)
        game = self.reload()
        self.assertEqual((game.phase, game.line['wait'], game.clock, game.location),
                         ('waiting', 2, 341, 'deep_water'))
        game.tick(3.1, True)
        before = game.line.copy()
        game = self.reload()
        self.assertEqual(game.line, before)
        land(game)
        self.assertEqual(game.line['fish']['species'], 'Drift Lantern')

    def test_sell_pending_after_reload_no_double_sale(self):
        hook(self.game)
        land(self.game)
        fish = self.game.line['fish']
        game = self.reload()
        self.assertEqual(game.phase, 'caught')
        self.assertFalse(game.cast())
        self.assertEqual(game.progress.wallet.coins, 40)
        self.assertFalse(game.progress.inventory.snapshot()['fish'])
        game.decide(True)
        game = self.reload()
        self.assertEqual(game.progress.wallet.coins, 40 + fish['value'])
        self.assertFalse(game.progress.inventory.snapshot()['fish'])
        with self.assertRaises(ValueError):
            game.decide(True)
        self.assertEqual(game.log[fish['species']], dict(count=1, largest=fish['size']))

    def test_keep_fish_and_sell_once_through_shared_inventory(self):
        hook(self.game)
        land(self.game)
        fish = self.game.line['fish']
        self.game.decide(False)
        game = self.reload()
        with self.assertRaises(ValueError):
            game.decide(False)
        self.assertEqual(game.progress.wallet.coins, 40)
        items = game.progress.inventory
        (key, stored), = items.snapshot()['fish'].items()
        self.assertEqual(stored, fish)
        self.assertEqual(items.sell(key, game.progress.wallet), fish['value'])
        with self.assertRaises(KeyError):
            items.take(key)

    def test_collection_counts_both_outcomes_and_maximum(self):
        for upper in (False, True, False):
            self.game.rng = Roll(0, upper=upper)
            hook(self.game)
            land(self.game)
            self.game.decide(sell=upper)
            self.reload()
        self.assertEqual(self.game.log['Copper Darter'], dict(count=3, largest=19))
        self.assertEqual(len(self.game.progress.inventory.snapshot()['fish']), 2)

    def test_invalid_round_and_log_fall_back_to_backup(self):
        hook(self.game)
        self.storage.save(self.game.progress)
        for bad in ({'round': {'phase': 'waiting', 'wait': -1}}, {'clock': 'dawn'},
                    {'log': {'lost': {'count': True, 'largest': -3}}}, {'location': 'elsewhere'},
                    {'round': dict(self.game.line, tension=101)}):
            data = self.game.progress.snapshot()
            data['games'] = {'deep_catch': bad}
            self.storage.primary.write_text(json.dumps(data))
            progress, message = self.storage.load()
            self.assertIn('backup', message)
            self.assertEqual(progress.games['deep_catch']['round'], self.game.line)
