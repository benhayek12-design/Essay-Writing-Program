"""Harbor Town rules, full progression and cross-game save integrity."""
from copy import deepcopy
import json
import os
from pathlib import Path
import tempfile
import unittest

from extras.games.deep_catch.fishing import Fishing
from extras.games.harbor_town.economy import Town
from extras.games.harbor_town.samples import PRINTS
from extras.games.pixel_studio.studio import Studio
from extras.games.shared.save_manager import Progress, SaveManager
from tests.games.estimate_town import simulate, SETTINGS


RULES = SETTINGS['harbor_town']
# Isolate the original exact-credit checks from the new variable trading conditions.
STEADY = deepcopy(RULES)
STEADY['rushes'] = []
STEADY['events']['gap_seconds'] = [10000, 10000]
STEADY['levels'] = STEADY['levels'][:1]
STEADY['wages'].update(per_staff=0, tired_percent=100, happy_percent=100)
GALLERY = RULES['buildings']['gallery']['cost']
ORIGINAL = RULES['drawing_income_per_10_min']


def advance(town, seconds):
    before = town.wallet.coins
    for _ in range(seconds):
        town.tick()
    return town.wallet.coins - before


class TownTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.storage = SaveManager(Path(folder.name))
        self.progress = Progress()
        self.town = Town(self.progress, STEADY)
        self.wallet = self.progress.wallet

    def test_free_stand_and_insufficient_funds(self):
        town = self.town
        self.assertEqual(list(town.venues), ['stand'])
        self.assertEqual(self.wallet.coins, 0)
        self.assertFalse(town.open('stand'))
        for name in town.plans:
            self.assertFalse(town.open(name))
            for group in ('staff', 'upgrades'):
                self.assertFalse(town.buy(name, group))
        self.assertFalse(town.buy_fish())
        self.assertFalse(town.buy_print())
        self.assertEqual(self.progress.inventory.snapshot(), dict(fish={}, drawings={}))
        self.assertEqual(self.wallet.coins, 0)
        self.assertEqual(advance(town, 600), 450)

    def test_entire_town_reachable_both_ways_and_survives_reload(self):
        times_by_mode = {}
        for mixed in (False, True):
            town, times = simulate(mixed)
            times_by_mode[mixed] = times['complete']
            self.assertEqual(set(town.venues), set(RULES['buildings']))
            if mixed:
                self.assertAlmostEqual(times['complete'] / 60, 240, delta=10)
            else:
                self.assertEqual(len(town.samples), len(PRINTS))
                self.assertEqual(len(town.venues['aquarium']['items']), town.capacity('aquarium'))
            progress = Progress()
            progress.wallet, progress.inventory = town.wallet, town.inventory
            progress.games['harbor_town'] = town.state
            progress.games['deep_catch'] = town.clock
            self.assertEqual(town.level, 10)
            self.assertEqual(set(town.decor), set(RULES['decorations']))
            self.storage.save(progress)
            restored, warning = self.storage.load()
            self.assertFalse(warning)
            loaded = Town(restored, RULES)
            self.assertEqual(progress.snapshot(), restored.snapshot())
            for name, plan in town.plans.items():
                for group in ('staff', 'upgrades'):
                    self.assertEqual(loaded.venues[name][group], len(plan[group]))
                    self.assertIsNone(loaded.next_purchase(name, group))
                    self.assertFalse(loaded.buy(name, group))
                self.assertEqual(loaded.rate(name), town.rate(name))
            self.assertEqual(advance(town, 600), advance(loaded, 600))
        self.assertLess(times_by_mode[True], times_by_mode[False])

    def test_prices_at_every_level_and_integer_receipts(self):
        town = self.town
        self.wallet.earn(50000)
        for name, plan in town.plans.items():
            town.open(name)
            for invalid in (plan['min_price']-1, plan['max_price']+1, True, 3.5):
                self.assertFalse(town.set_price(name, invalid))
            for level in range(3):
                previous = float('inf')
                for price in range(plan['min_price'], plan['max_price']+1):
                    self.assertTrue(town.set_price(name, price))
                    self.assertGreater(previous, town.customers(name))
                    previous = town.customers(name)
                    self.assertGreater(previous, 0)
                town.set_price(name, plan['price'])
                if level < 2:
                    for group in ('staff', 'upgrades'):
                        before = town.customers(name)
                        cost = town.next_purchase(name, group)['cost']
                        balance = self.wallet.coins
                        self.assertTrue(town.buy(name, group))
                        self.assertEqual(self.wallet.coins, balance-cost)
                        self.assertGreater(town.customers(name), before)
        self.assertEqual(advance(town, 600), sum(map(town.rate, town.venues)))

    def test_exact_funds_no_repeat_purchase_or_overdraft(self):
        for name, plan in self.town.plans.items():
            if name != 'stand':
                self.wallet.earn(plan['cost'])
                self.assertTrue(self.town.open(name))
                self.assertFalse(self.town.open(name))
                self.assertEqual(self.wallet.coins, 0)
            for group in ('staff', 'upgrades'):
                for item in plan[group]:
                    self.wallet.earn(item['cost']-1)
                    self.assertFalse(self.town.buy(name, group))
                    self.wallet.earn(1)
                    self.assertTrue(self.town.buy(name, group))
                    self.assertEqual(self.wallet.coins, 0)
                self.wallet.earn(10000)
                self.assertFalse(self.town.buy(name, group))
                self.assertEqual(self.wallet.coins, 10000)
                self.wallet.spend(10000)

    def test_keep_display_retrieve_then_cook_a_deep_catch(self):
        fishing = Fishing(self.progress, SETTINGS['deep_catch'])
        fish = dict(species='Copper Darter', size=12, value=14)
        fishing.state['round'] = dict(phase='caught', fish=fish)
        fishing.log[fish['species']] = dict(count=1, largest=12)
        fishing.decide(False)
        inv = self.progress.inventory
        key, = inv.available('fish')
        self.wallet.earn(sum(p['cost'] for p in RULES['buildings'].values()))
        town = self.town
        town.open('aquarium')
        town.open('restaurant')
        self.assertTrue(town.place('aquarium', key))
        self.assertFalse(town.place('stand', key))
        self.assertFalse(town.place('restaurant', key))
        with self.assertRaises(KeyError):
            inv.sell(key, self.wallet)
        self.assertEqual(advance(town, 600), 450+420+200+20)
        self.assertTrue(town.withdraw('aquarium', key))
        self.assertEqual(inv.available('fish')[key], fish)
        self.assertTrue(town.place('restaurant', key))
        self.assertEqual(advance(town, 600), 450+420+200+21)
        self.assertFalse(town.withdraw('restaurant', key))
        self.assertFalse(town.place('stand', key))
        self.assertEqual(advance(town, 600), 450+420+200)

    def test_stand_sells_once_in_order_through_reload(self):
        town = self.town
        self.wallet.earn(6)
        first = town.buy_fish()
        second = town.inventory.catch('Copper Darter', 11, 14)
        self.assertTrue(town.place('stand', first))
        self.assertTrue(town.place('stand', second))
        self.assertEqual(advance(town, 6), 0)
        self.storage.save(self.progress)
        loaded = Town(self.storage.load()[0], STEADY)
        self.assertEqual(advance(loaded, 1), 5+8)
        self.assertEqual(list(loaded.venues['stand']['items']), [second])
        self.assertEqual(advance(loaded, 7), 5+14)
        self.assertEqual(advance(loaded, 7), 5)
        self.assertFalse(loaded.withdraw('stand', first))

    def test_published_pixels_one_owner_and_more_income_per_original(self):
        self.wallet.earn(GALLERY)
        self.town.open('gallery')
        studio = Studio(self.progress, SETTINGS['pixel_studio'])
        studio.grid.pixels[0] = '#ffc043'
        first, _, _ = studio.finish(self.storage)
        studio.grid.pixels[7] = '#ff4040'
        second, _, _ = studio.finish(self.storage)
        town = Town(studio.progress, STEADY)
        self.assertFalse(town.place('stand', first))
        self.assertTrue(town.place('gallery', first))
        self.assertFalse(town.place('gallery', first))
        self.assertEqual(advance(town, 600), 450+150+ORIGINAL)
        self.assertTrue(town.place('gallery', second))
        self.assertEqual(advance(town, 600), 450+150+2*ORIGINAL)
        self.storage.save(studio.progress)
        loaded = Town(self.storage.load()[0], STEADY)
        self.assertFalse(loaded.inventory.available('drawings'))
        self.assertEqual(loaded.venues['gallery']['items'][first][0], '#ffc043')
        self.assertTrue(loaded.withdraw('gallery', first))
        self.assertFalse(loaded.withdraw('gallery', first))
        self.assertEqual(loaded.inventory.available('drawings')[first][0], '#ffc043')
        self.assertTrue((self.storage.directory / 'drawings' / f'{first}.png').is_file())
        self.assertEqual(advance(loaded, 600), 450+150+ORIGINAL)

    def test_sample_prices_capacity_and_rehanging(self):
        town = self.town
        self.wallet.earn(5000)
        town.open('gallery')
        for i in range(len(PRINTS)):
            key = town.buy_print()
            self.assertTrue(town.place('gallery', key))
            self.assertEqual(town.display_income('gallery'), (i+1)*20)
        self.assertFalse(town.buy_print())
        self.assertEqual(self.wallet.coins, 5000-GALLERY-3*60)
        town.withdraw('gallery', key)
        self.assertFalse(town.buy_print())
        self.assertTrue(town.place('gallery', key))
        for i in range(3):
            self.assertTrue(town.place('gallery', town.inventory.finish_drawing([f'#{i:06x}']*1024)))
        extra = town.inventory.finish_drawing(['#ffffff']*1024)
        self.assertFalse(town.place('gallery', extra))
        self.assertIn(extra, town.inventory.available('drawings'))
        self.assertTrue(town.buy('gallery', 'upgrades'))
        self.assertTrue(town.place('gallery', extra))
        self.assertEqual(town.display_income('gallery'), 3*20+4*ORIGINAL)

    def test_no_income_while_closed_or_on_restart(self):
        self.wallet.earn(GALLERY + RULES['sample_art_cost'])
        self.town.open('gallery')
        self.town.place('gallery', self.town.buy_print())
        advance(self.town, 29)
        self.storage.save(self.progress)
        old = deepcopy(self.progress.snapshot())
        os.utime(self.storage.primary, (1, 1))
        loaded, warning = self.storage.load()
        self.assertFalse(warning)
        town = Town(loaded, STEADY)
        self.assertEqual(loaded.snapshot(), old)
        town.restart_shift()
        self.assertEqual(town.wallet.coins, old['coins'])
        self.assertEqual(town.state['earned'], 0)
        self.assertEqual(town.state['seconds'], 0)
        self.assertEqual(advance(town, 1), 1)

    def test_duplicate_ownership_or_damaged_town_recovers_backup(self):
        self.wallet.earn(RULES['buildings']['aquarium']['cost'])
        town = self.town
        town.open('aquarium')
        key = town.inventory.catch('Test', 11, 12)
        town.place('aquarium', key)
        self.storage.save(self.progress)
        for problem in ('shared', 'placed', 'negative', 'pixels'):
            data = deepcopy(self.progress.snapshot())
            venues = data['games']['harbor_town']['venues']
            item = venues['aquarium']['items'][key]
            if problem == 'shared':
                data['inventory']['fish'][key] = item
            elif problem == 'placed':
                venues['stand']['items'][key] = item
            elif problem == 'negative':
                venues['stand']['staff'] = -1
            else:
                venues['aquarium']['items'][key] = []
            self.storage.primary.write_text(json.dumps(data))
            recovered, message = self.storage.load()
            self.assertIn('backup', message)
            self.assertEqual(self.progress.snapshot(), recovered.snapshot())
