"""Only an active Town.tick advances trade. No clock or offline settlements."""
from .samples import PRINTS, print_pixels

PERIOD = 600


class Town:
    def __init__(self, progress, settings):
        self.wallet = progress.wallet
        self.inventory = progress.inventory
        self.rules = settings
        self.plans = settings['buildings']
        self.state = progress.games.setdefault('harbor_town', {})
        if not self.state:
            self.state.update(venues={}, samples={}, seconds=0, earned=0, carry=0)
        self.venues = self.state['venues']
        self.samples = self.state['samples']
        if not self.venues:
            self.open('stand')
        # Reconcile old prices with any new limits from settings.json.
        for name, venue in self.venues.items():
            plan = self.plans[name]
            venue['price'] = min(plan['max_price'], max(plan['min_price'], venue['price']))

    def open(self, name):
        plan = self.plans[name]
        if name in self.venues or not self.wallet.spend(plan['cost']):
            return False
        self.venues[name] = dict(price=plan['price'], staff=0, upgrades=0, items={}, credit=0)
        return True

    def next_purchase(self, name, group):
        level = self.venues[name][group]
        choices = self.plans[name][group]
        return choices[level] if level < len(choices) else None

    def buy(self, name, group):
        if name not in self.venues or group not in ('staff', 'upgrades'):
            return False
        choice = self.next_purchase(name, group)
        if choice is None or not self.wallet.spend(choice['cost']):
            return False
        self.venues[name][group] += 1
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

    def demand(self, name):
        """Exact customer rate per ten minutes as a numerator and denominator."""
        plan, venue = self.plans[name], self.venues[name]
        volume = plan['customers_per_10_min']
        for group in ('staff', 'upgrades'):
            volume += sum(entry['customers'] for entry in plan[group][:venue[group]])
        ceiling = plan['no_demand_price']
        return volume * (ceiling - venue['price']), ceiling - plan['price']

    def customers(self, name):
        numerator, denominator = self.demand(name)
        return numerator / denominator

    def display_income(self, name):
        items = self.venues[name]['items']
        if name == 'gallery':
            return sum(self.rules['sample_income_per_10_min' if key in self.samples
                                  else 'drawing_income_per_10_min'] for key in items)
        if name == 'aquarium':
            return len(items) * self.rules['fish_income_per_10_min']
        return 0

    def rate(self, name):
        """Ongoing coins per ten minutes, excluding one-time fish sales."""
        return self.customers(name) * self.venues[name]['price'] + self.display_income(name)

    def buy_fish(self):
        fish = self.rules['basic_fish']
        if self.wallet.spend(fish['cost']):
            return self.inventory.catch(fish['name'], fish['size'], fish['value'])

    def buy_print(self):
        for name in PRINTS:
            if name not in self.samples.values() and self.wallet.spend(self.rules['sample_art_cost']):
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
        items = self.venues[name]['items']
        self.inventory.put_back(key, items[key])
        del items[key]
        return True

    def tick(self):
        """Serve one second of customers. Carry fractions across ticks and saves."""
        income = 0
        sales = {}
        for name, venue in self.venues.items():
            numerator, denominator = self.demand(name)
            visitors, venue['credit'] = divmod(venue['credit'] + numerator, PERIOD * denominator)
            income += visitors * venue['price']
            self.state['carry'] += self.display_income(name)
            items = venue['items']
            if name in ('stand', 'restaurant'):
                # One queued fish per customer in addition to regular local stock.
                for _ in range(min(visitors, len(items))):
                    fish = items.pop(next(iter(items)))
                    bonus = fish['value'] * self.plans[name]['fish_percent'] // 100
                    income += bonus
                    sales[name] = (fish['species'], bonus)
        exhibits, self.state['carry'] = divmod(self.state['carry'], PERIOD)
        income += exhibits
        self.wallet.earn(income)
        self.state['seconds'] += 1
        self.state['earned'] += income
        return sales

    def restart_shift(self):
        self.state.update(seconds=0, earned=0)
