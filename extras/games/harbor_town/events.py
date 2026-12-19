"""One scheduled harbor event, including its remaining lifetime, survives a reload."""
import random


class Events:
    def __init__(self, town, seed):
        self.town = town
        self.rules = town.rules['events']
        self.choices = self.rules['choices']
        if 'events' not in town.state:
            if seed is None:
                seed = random.randrange(2**32)
            town.state['events'] = dict(seed=seed, active=None, rating=0, review=0, remaining=0)
        self.data = town.state['events']
        if not self.data['remaining']:
            self.schedule()

    @property
    def active(self):
        return self.data['active']

    def roll(self):
        # Persist a small seed instead of the full random generator state.
        rng = random.Random(self.data['seed'])
        self.data['seed'] = rng.getrandbits(32)
        return rng

    def schedule(self):
        self.data.update(active=None, remaining=self.roll().randint(*self.rules['gap_seconds']))

    def start(self, key):
        if self.active or key not in self.choices:
            return False
        self.data.update(active=key, remaining=self.choices[key]['seconds'])
        if key == 'critic':
            name = 'restaurant' if 'restaurant' in self.town.venues else 'stand'
            venue = self.town.venues[name]
            quality = venue['staff'] + venue['upgrades']
            approved = (quality >= self.rules['critic_quality']
                        and venue['price'] <= self.town.plans[name]['price'])
            delta = self.rules['critic_rating_change'] * (1 if approved else -1)
            limit = self.rules['critic_limit']
            old = self.data['rating']
            rating = max(-limit, min(old + delta, limit))
            self.data.update(rating=rating, review=rating-old)
        return True

    def tick(self):
        self.data['remaining'] -= 1
        if self.data['remaining']:
            return
        if self.active:
            self.schedule()
        else:
            weights = [item['weight'] for item in self.choices.values()]
            self.start(self.roll().choices(list(self.choices), weights=weights)[0])

    def percent(self, venue):
        if self.active == 'storm' and venue == 'stand':
            return 0
        return self.choices[self.active]['percent'] if self.active else 100

    def message(self):
        if not self.active:
            return ''
        effects = {'storm': 'Dock closed · fewer visitors', 'festival': 'Extra visitors',
                   'boat': 'Crowds arriving', 'critic': f"Rating {self.data['review']:+d}"}
        return f"{self.choices[self.active]['name']}  ·  {effects[self.active]}  ·  {self.data['remaining']}s"
