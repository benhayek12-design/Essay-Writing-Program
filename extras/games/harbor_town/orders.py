"""Timed requests. Only time in town counts against delivery deadlines."""
from ..pixel_studio.commissions import PALETTE


class Orders:
    def __init__(self, town, fish):
        self.town = town
        self.rules = town.rules['orders']
        self.waters = {row['name']:row['location'] for row in fish}
        self.state = town.state.setdefault('board', dict(remaining=self.rules['window_seconds'],
                                                        filled=[], licensed=[], cycle=0))

        if 'delivered' not in self.state:
            self.state['delivered'] = len(self.state['licensed']) + sum(
                k in ('local', 'reef', 'dock', 'deep') for k in self.state['filled'])

    def tick(self):
        self.state['remaining'] -= 1
        if not self.state['remaining']:
            self.state.update(remaining=self.rules['window_seconds'], filled=[],
                              cycle=(self.state['cycle'] + 1) % len(self.rules['rotation']))

    @property
    def offers(self):
        venues = self.town.venues
        fish, picture = self.rules['rotation'][self.state['cycle'] % len(self.rules['rotation'])]
        if 'aquarium' in venues:
            return [fish, picture]
        keys = ['local']
        if 'restaurant' in venues:
            keys.append(fish)
        if 'gallery' in venues:
            keys.append(picture)
        return keys

    def title(self, key):
        rule = self.rules[key]
        count = rule['count']
        if 'location' in rule:
            client = 'Restaurant' if 'restaurant' in self.town.venues else 'Aquarium'
            region = rule['location'].replace('_', ' ')
            return f'{client}  ·  Deliver {count} fish from the {region}'
        if 'colors' in rule:
            return f'Harbor arts  ·  License {count} {key} original'
        return f"Fish stand  ·  Deliver {count} {self.town.rules['basic_fish']['name']}s"

    def eligible(self, key):
        inventory = self.town.inventory
        rule = self.rules[key]
        if 'colors' in rule:
            colors = {PALETTE[name] for name in rule['colors']}
            return [uid for uid, pixels in inventory.available('drawings').items()
                    if uid not in self.town.samples and uid not in self.state['licensed']
                    and any(c and c.upper() in colors for c in pixels)]
        return [uid for uid, fish in inventory.available('fish').items()
                if (fish['species'] == self.town.rules['basic_fish']['name'] if key == 'local'
                    else self.waters.get(fish['species']) == rule['location'])]

    def deliver(self, key):
        if key not in self.offers or key in self.state['filled']:
            return False
        rule = self.rules[key]
        chosen = self.eligible(key)[:rule['count']]
        if len(chosen) < rule['count']:
            return False
        if 'colors' in rule:
            # License the image once. The owner keeps the original for the gallery.
            self.state['licensed'].extend(chosen)
        else:
            for uid in chosen:
                self.town.inventory.take(uid)
        self.state['delivered'] += 1
        self.state['filled'].append(key)
        self.town.ledger.receive('orders', rule['reward'])
        return True
