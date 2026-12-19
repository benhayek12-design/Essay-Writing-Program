"""Only active town ticks advance business. One tick represents one second."""
from functools import lru_cache
import json
from pathlib import Path

from ..pixel_studio.gallery import Gallery
from ..shared import game_clock
from .events import Events
from .ledger import Ledger
from .orders import Orders
from .samples import PRINTS, print_pixels

PERIOD = 600


@lru_cache(maxsize=1)
def fishing_rules():
    return json.loads(Path(__file__).parents[1].joinpath('settings.json').read_text(encoding='utf-8'))['deep_catch']


class Town:
    def __init__(self, progress, settings, fishing=None, seed=None):
        self.wallet = progress.wallet
        self.inventory = progress.inventory
        self.rules = settings
        self.plans = settings['buildings']
        self.state = progress.games.setdefault('harbor_town', {})
        if not self.state:
            self.state.update(venues={}, samples={}, seconds=0, earned=0, carry=0)
        self.venues = self.state['venues']
        self.samples = self.state['samples']
        fishing = fishing or fishing_rules()
        self.clock = progress.games.setdefault('deep_catch', {})
        self.day_length = fishing['day_seconds']
        self.ledger = Ledger(self.wallet, self.state, self.day)
        self.events = Events(self, seed)
        self.board = Orders(self, fishing['fish'])
        self.gallery = Gallery(self)
        self.decor = self.state.setdefault('decor', {})
        self.state.setdefault('active', self.state['seconds'])
        self.state.setdefault('unpaid', False)
        self.celebration = 0
        if not self.venues:
            self.open('stand')
        for name, venue in self.venues.items():
            plan = self.plans[name]
            venue['price'] = min(plan['max_price'], max(plan['min_price'], venue['price']))
        self.update_level(celebrate=False)

    @property
    def day(self):
        return self.clock.get('kit', {}).get('day', 0) + 1

    @property
    def hour(self):
        return game_clock.minutes(self.clock.get('clock', 0), self.day_length) // 60

    @property
    def time_text(self):
        return game_clock.display(self.clock.get('clock', 0), self.day_length)

    @property
    def night(self):
        return self.clock.get('clock', 0) >= self.day_length / 2

    @property
    def rush(self):
        hour = self.hour
        return next((r for r in self.rules['rushes'] if r['start'] <= hour < r['end']), None)

    def update_level(self, celebrate=True):
        self.investments = sum(1 + v['staff'] + v['upgrades'] for v in self.venues.values())
        self.unlocked = [row for row in self.rules['levels'] if row['investments'] <= self.investments]
        if celebrate and len(self.unlocked) > getattr(self, 'level', 1):
            self.celebration = self.rules['scene']['celebrate_seconds']
        self.level = len(self.unlocked)

    def unlock_text(self, entry):
        if 'decoration' in entry:
            return self.rules['decorations'][entry['decoration']]['name']
        return f"{entry['name']}  ·  +{entry['customers']} visitors at {self.plans[entry['venue']]['name']}"

    def decorate(self, key, position):
        if (type(position) is not int or position not in range(len(self.plans))
                or not any(row.get('decoration') == key for row in self.unlocked)):
            return False
        other = next((name for name, spot in self.decor.items() if spot == position), None)
        if other == key:
            return False
        if key not in self.decor:
            if other or not self.ledger.pay(self.rules['decorations'][key]['cost']):
                return False
        elif other:
            self.decor[other] = self.decor[key]
        self.decor[key] = position
        return True

    @property
    def rating(self):
        return self.events.data['rating'] + sum(self.rules['decorations'][k]['rating'] for k in self.decor)

    def open(self, name):
        plan = self.plans[name]
        if name in self.venues or not self.ledger.pay(plan['cost']):
            return False
        self.venues[name] = dict(price=plan['price'], staff=0, upgrades=0, items={}, credit=0)
        self.update_level()
        return True

    def next_purchase(self, name, group):
        level = self.venues[name][group]
        choices = self.plans[name][group]
        return choices[level] if level < len(choices) else None

    def buy(self, name, group):
        if name not in self.venues or group not in ('staff', 'upgrades'):
            return False
        choice = self.next_purchase(name, group)
        if choice is None or not self.ledger.pay(choice['cost']):
            return False
        self.venues[name][group] += 1
        self.update_level()
        return True

    def capacity(self, name):
        plan = self.plans[name]
        upgrades = plan['upgrades'][:self.venues[name]['upgrades']]
        return plan['slots'] + sum(u['slots'] for u in upgrades)

    def set_price(self, name, price):
        plan = self.plans[name]
        if (name not in self.venues or type(price) is not int
                or not plan['min_price'] <= price <= plan['max_price']):
            return False
        self.venues[name]['price'] = price
        return True

    def mood(self, name, index):
        start, end = self.rules['wages']['late_hours']
        if self.state['unpaid'] or (self.hour >= start or self.hour < end) and index == 0:
            return 'Tired'
        if self.venues[name]['upgrades'] > index or self.events.active == 'festival':
            return 'Happy'
        return 'Steady'

    def demand(self, name):
        """Visitors per ten minutes. Keep the original credit denominator for old saves."""
        plan, venue = self.plans[name], self.venues[name]
        volume = plan['customers_per_10_min']
        volume += sum(u['customers'] for u in plan['upgrades'][:venue['upgrades']])
        volume += sum(u['customers'] for u in self.unlocked if u.get('venue') == name)
        for i, worker in enumerate(plan['staff'][:venue['staff']]):
            speed = self.rules['wages'].get(self.mood(name, i).lower() + '_percent', 100)
            volume += worker['customers'] * speed / 100
        ceiling = plan['no_demand_price']
        rush = self.rush
        factor = (rush['percent'] if rush else 100) * self.events.percent(name)
        factor *= 100 + self.rating * self.rules['rating_percent_per_point']
        return volume * (ceiling - venue['price']) * factor / 1000000, ceiling - plan['price']

    def customers(self, name):
        numerator, denominator = self.demand(name)
        return numerator / denominator

    def display_income(self, name):
        items = self.venues[name]['items']
        if name == 'gallery':
            return self.gallery.rate()
        if name == 'aquarium':
            return len(items) * self.rules['fish_income_per_10_min']
        return 0

    def rate(self, name):
        return self.customers(name) * self.venues[name]['price'] + self.display_income(name)

    def buy_fish(self):
        fish = self.rules['basic_fish']
        if self.ledger.pay(fish['cost']):
            return self.inventory.catch(fish['name'], fish['size'], fish['value'])

    def buy_print(self):
        for name in PRINTS:
            if name not in self.samples.values() and self.ledger.pay(self.rules['sample_art_cost']):
                key = self.inventory.finish_drawing(print_pixels(name))
                self.samples[key] = name
                return key

    def place(self, name, key):
        if name not in self.venues or len(self.venues[name]['items']) >= self.capacity(name):
            return False
        try:
            item = self.inventory.take_drawing(key) if name == 'gallery' else self.inventory.take(key)
        except KeyError:
            return False
        self.venues[name]['items'][key] = item
        return True

    def withdraw(self, name, key):
        if name not in self.venues or key not in self.venues[name]['items']:
            return False
        if name == 'gallery' and self.gallery.reserved(key):
            return False
        items = self.venues[name]['items']
        self.inventory.put_back(key, items[key])
        del items[key]
        return True

    def tick(self):
        sales = {}
        self.served = {}
        for name, venue in self.venues.items():
            numerator, denominator = self.demand(name)
            whole, venue['fraction'] = divmod(venue.get('fraction', 0) + round(numerator * 1000000), 1000000)
            visitors, venue['credit'] = divmod(venue['credit'] + whole, PERIOD * denominator)
            self.served[name] = visitors
            income = visitors * venue['price']
            if name in ('gallery', 'aquarium'):
                # Preserve any unfinished display coin from the original pooled counter.
                exhibits, venue['carry'] = divmod(venue.get('carry', 0) + self.state['carry']
                                                   + self.display_income(name), PERIOD)
                self.state['carry'] = 0
                income += exhibits
            items = venue['items']
            if name in ('stand', 'restaurant'):
                for _ in range(min(visitors, len(items))):
                    fish = items.pop(next(iter(items)))
                    bonus = fish['value'] * self.plans[name]['fish_percent'] // 100
                    income += bonus
                    sales[name] = (fish['species'], bonus)
            self.ledger.receive(name, income)
        self.state['seconds'] += 1
        self.state['active'] += 1
        wages = self.rules['wages']
        if self.state['active'] % wages['interval_seconds'] == 0:
            due = sum(v['staff'] for v in self.venues.values()) * wages['per_staff']
            paid = min(due, self.wallet.coins)
            self.ledger.pay(paid, 'wages')
            self.state['unpaid'] = paid < due
        self.board.tick()
        self.events.tick()
        self.celebration = max(0, self.celebration - 1)
        game_clock.advance(self.clock, 1, self.day_length)
        self.gallery.expire()
        self.day_ended = self.ledger.rollover(self.day)
        return sales

    def restart_shift(self):
        self.state.update(seconds=0, earned=0)
