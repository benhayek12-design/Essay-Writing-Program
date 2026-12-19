"""Active business, save continuity, orders and the shared fishing day."""
from copy import deepcopy
import json
import unittest

from extras.games.deep_catch.fishing import Fishing
from extras.games.harbor_town.crowd import thought
from extras.games.harbor_town.economy import Town
from extras.games.harbor_town.ledger import profit
from extras.games.shared.save_manager import Progress
from tests.games.estimate_town import SETTINGS


RULES = SETTINGS['harbor_town']
FISH = SETTINGS['deep_catch']


class BusinessTests(unittest.TestCase):
    def setUp(self):
        self.player = Progress(80000)
        self.town = Town(self.player, RULES, seed=88)
        self.wallet = self.player.wallet

    def reload(self):
        self.player = Progress.decode(json.dumps(self.player.snapshot()))
        self.town = Town(self.player, RULES)
        self.wallet = self.player.wallet
        return self.town

    def test_exclusive_events_end_even_through_restart_and_reload(self):
        town = self.town
        for key, cfg in RULES['events']['choices'].items():
            normal = town.customers('stand')
            self.assertTrue(town.events.start(key))
            self.assertIn(cfg['name'], town.events.message())
            if key == 'storm':
                self.assertEqual(town.customers('stand'), 0)
            if key in ('boat', 'festival'):
                self.assertGreater(town.customers('stand'), normal)
            for step in range(cfg['seconds']):
                if step == 3:
                    town.restart_shift()
                    town = self.reload()
                self.assertEqual(town.events.active, key)
                self.assertEqual(town.events.data['remaining'], cfg['seconds'] - step)
                for other in RULES['events']['choices']:
                    self.assertFalse(town.events.start(other))
                town.tick()
                if key == 'storm':
                    self.assertEqual(town.served['stand'], 0)
            self.assertIsNone(town.events.active)
            self.assertFalse(town.events.message())
        for _ in range(town.events.data['remaining']):
            town.tick()
        self.assertIn(town.events.active, RULES['events']['choices'])

    def test_critic_likes_an_improved_fairly_priced_restaurant(self):
        t = self.town
        t.open('restaurant')
        t.events.start('critic')
        self.assertLess(t.rating, 0)
        for _ in range(t.events.data['remaining']):
            t.tick()
        t.buy('restaurant', 'upgrades')
        t.buy('restaurant', 'staff')
        t.events.start('critic')
        self.assertGreater(t.events.data['review'], 0)

    def test_rushes_and_shared_day_do_not_pay_for_time_outside_town(self):
        t = self.town
        f = Fishing(self.player, FISH)
        baseline = t.customers('stand')
        for hour, title in ((7, 'Morning'), (12, 'Lunch'), (17, 'Evening')):
            f.tick((hour-6)*25-f.clock, False)
            self.assertEqual(t.rush['name'], title)
            self.assertEqual(f.time_text, t.time_text)
            self.assertGreater(t.customers('stand'), baseline)
        f.tick(599-f.clock, False)
        self.assertTrue(t.night)
        f.kit.data['progress'] = 2
        t.tick()
        self.assertEqual(f.time_text, '06:00')
        self.assertEqual(f.kit.data['progress'], 0)
        self.assertFalse(t.night)
        self.assertEqual(t.day, 2)
        before = (self.wallet.coins, t.state['active'], t.board.state['remaining'])
        f.tick(850, False)
        t = self.reload()
        self.assertEqual(before, (self.wallet.coins, t.state['active'], t.board.state['remaining']))
        self.assertEqual(t.day, 3)

    def test_all_levels_decor_and_staff_with_real_wallet_debits(self):
        t = self.town
        seen = {t.level}
        self.assertFalse(t.decorate('lamp', 0))
        for name, plan in t.plans.items():
            if name != 'stand':
                self.assertTrue(t.open(name))
            seen.add(t.level)
            for group in ('staff', 'upgrades'):
                for row in plan[group]:
                    before = t.level
                    self.assertTrue(t.buy(name, group))
                    if t.level > before:
                        self.assertEqual(t.celebration, RULES['scene']['celebrate_seconds'])
                    seen.add(t.level)
        self.assertEqual(seen, set(range(1, 11)))
        for i, (key, item) in enumerate(RULES['decorations'].items()):
            old, balance = t.customers('stand'), self.wallet.coins
            self.assertTrue(t.decorate(key, i))
            self.assertGreater(t.customers('stand'), old)
            self.assertEqual(self.wallet.coins, balance - item['cost'])
        balance = self.wallet.coins
        self.assertTrue(t.decorate('fountain', 0))
        self.assertEqual(len(set(t.decor.values())), 4)
        self.assertEqual(balance, self.wallet.coins)
        self.assertEqual(self.reload().decor, t.decor)
        self.assertEqual(len({s['name'] for p in t.plans.values() for s in p['staff']}), 8)

    def test_mood_wait_quality_price_and_insufficient_wages(self):
        t = self.town
        t.buy('stand', 'staff')
        t.buy('stand', 'upgrades')
        self.assertIn('service', thought(t, 'stand', 1))
        self.assertIn('wait', thought(t, 'stand', 6))
        t.set_price('stand', 8)
        self.assertIn('pricey', thought(t, 'stand', 1))
        self.assertEqual(t.mood('stand', 0), 'Happy')
        fast = t.customers('stand')
        t.clock['clock'] = 435
        self.assertEqual(t.mood('stand', 0), 'Tired')
        self.assertLess(t.customers('stand'), fast)
        self.wallet.spend(self.wallet.coins)
        t.state['active'] = RULES['wages']['interval_seconds'] - 1
        t.tick()
        self.assertTrue(t.state['unpaid'])
        self.assertEqual(self.wallet.coins, 0)
        self.assertEqual(t.ledger.page['wages'], 0)

    def test_seven_day_ledger_balances_every_transaction_including_stock(self):
        t = self.town
        for day in range(1, 10):
            opening = self.wallet.coins
            if day == 1:
                for name in t.plans:
                    t.open(name)
                    t.buy(name, 'staff')
                    t.buy(name, 'upgrades')
                t.decorate('bench', 0)
                t.place('gallery', t.buy_print())
                t.place('aquarium', t.buy_fish())
            t.place('restaurant', t.buy_fish())
            image = t.inventory.finish_drawing(['#1666af','#FFD258','#516B34'] + [None]*1021)
            self.assertTrue(t.board.deliver(t.board.offers[1]))
            self.assertTrue(t.place('gallery', image))
            for _ in range(600):
                t.tick()
            page = t.ledger.history[-1]
            self.assertEqual(page['day'], day)
            self.assertEqual(self.wallet.coins-opening, profit(page))
            self.assertEqual(set(page['revenue']), set(t.plans))
            self.assertGreater(page['orders'], 0)
            self.assertGreater(page['wages'], 0)
            self.assertGreater(page['costs'], 0)
            self.wallet.earn(123)  # Spending or earning in another game stays off the ledger.
            t = self.reload()
        self.assertEqual([row['day'] for row in t.ledger.history], list(range(3,10)))

    def test_orders_all_building_combinations_consume_only_eligible_items(self):
        for mask in range(8):
            p = Progress(40000)
            t = Town(p, RULES)
            for bit, name in enumerate(('gallery','restaurant','aquarium')):
                if mask & (1<<bit):
                    t.open(name)
            if 'aquarium' in t.venues:
                self.assertEqual(t.board.offers, ['reef', 'blue'])
                self.assertFalse(t.board.deliver('local'))
            for key in t.board.offers:
                rule = t.board.rules[key]
                self.assertFalse(t.board.deliver(key))
                if key == 'local':
                    for _ in range(rule['count']):
                        t.buy_fish()
                elif key == 'blue':
                    t.buy_print()
                    t.inventory.finish_drawing(['#FFFFFF']*1024)
                    self.assertFalse(t.board.deliver(key))
                    t.inventory.finish_drawing(['#3e78D5'] + [None]*1023)
                else:
                    t.buy_fish()
                    for _ in range(rule['count']-1):
                        t.inventory.catch('Ribbon Goby', 7, 15)
                    self.assertFalse(t.board.deliver(key))
                    self.assertEqual(len(t.board.eligible(key)), rule['count']-1)
                    t.inventory.catch('Citrus Wrasse', 22, 28)
                before = t.wallet.coins
                self.assertTrue(t.board.deliver(key))
                self.assertFalse(t.board.deliver(key))
                self.assertEqual(t.wallet.coins, before+rule['reward'])
            t = Town(Progress.decode(json.dumps(p.snapshot())), RULES)
            for _ in range(t.board.state['remaining']):
                t.tick()
            for key in t.board.offers:
                self.assertFalse(t.board.deliver(key))

    def test_all_rotations_have_available_fish_and_palette_colors(self):
        from extras.games.pixel_studio.commissions import PALETTE
        t = self.town
        t.open('aquarium')
        for area, art in t.board.rules['rotation']:
            self.assertEqual(t.board.offers, [area, art])
            rule = t.board.rules[area]
            species = [f for f in FISH['fish'] if f['location'] == rule['location']]
            for period in ('day', 'night'):
                self.assertTrue(any(f['active'] in ('both', period) for f in species))
            for _ in range(rule['count']):
                t.inventory.catch(species[0]['name'], species[0]['cm'][0], species[0]['value'])
            t.inventory.finish_drawing([PALETTE[t.board.rules[art]['colors'][0]]] * 1024)
            self.assertTrue(t.board.deliver(area))
            self.assertTrue(t.board.deliver(art))
            for _ in range(t.board.state['remaining']):
                t.tick()
        self.assertFalse(t.board.eligible('reef'))
        self.assertFalse(t.board.eligible('blue'))

    def test_legacy_progress_and_damaged_extensions(self):
        t = self.town
        t.open('gallery')
        t.buy('gallery', 'staff')
        t.buy('gallery', 'upgrades')
        t.place('gallery', t.buy_print())
        t.state.update(carry=348, seconds=725, earned=215)
        t.venues['stand']['credit'] = 245
        before = deepcopy(self.player.snapshot())
        legacy = {k: before['games']['harbor_town'][k] for k in ('venues','samples','seconds','earned','carry')}
        before['games']['harbor_town'] = legacy
        self.player = Progress.decode(json.dumps(before))
        t = self.reload()
        self.assertEqual(legacy, {k:t.state[k] for k in legacy})
        self.assertEqual(self.wallet.coins, before['coins'])
        self.assertEqual(profit(t.ledger.page), 0)
        for field, value in [('events', {}), ('decor', {'lamp':4}), ('ledger', []),
                             ('history', [{}]*8), ('board', {'remaining':-1})]:
            damaged = deepcopy(self.player.snapshot())
            damaged['games']['harbor_town'][field] = value
            with self.assertRaises((ValueError, KeyError)):
                Progress.decode(json.dumps(damaged))
