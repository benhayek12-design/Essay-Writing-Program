"""Permanent tackle purchases, one settlement per landing and the bottle journal."""
from ..shared.wallet import amount


NOTES = (
    'The lamp went dark on the north reef. I saw a second light under the water.',
    'At low tide I found a brass key caught in the kelp. It was warm.',
    'The key fits the lock on the old ferry bell. Inside was a folded chart.',
    'Someone marked a trail of seven buoys. There are only six in the bay.',
    'Tonight the seventh buoy rose out of the fog. I followed its green light.',
    'Beyond it lay a little island with a lighthouse carved from sea glass.',
    'The keeper had been sending our boats home by reflecting the moon.',
    'I carried her spare lens back to the reef in the lining of my coat.',
    'At dawn we fitted it to the lamp. The whole harbor shone green.',
    'Now two lights guide us home. When you sail past the reef, wave to the keeper.',
)


def validate_kit(state):
    kit = state.get('kit', {})
    if not isinstance(kit, dict):
        raise ValueError('Invalid tackle box.')
    for name in ('bait', 'rod'):
        items = kit.get(name, [])
        if not isinstance(items, list) or not all(isinstance(x, str) for x in items) or len(set(items)) != len(items):
            raise ValueError('Invalid fishing gear.')
    if kit.get('equipped') is not None and kit['equipped'] not in kit.get('bait', []):
        raise ValueError('Missing bait.')
    finds = kit.get('finds', {})
    if not isinstance(finds, dict):
        raise ValueError('Invalid treasure.')
    for count in finds.values():
        amount(count)
    for key in ('day', 'progress'):
        amount(kit.get(key, 0))


class TackleBox:
    def __init__(self, fishing):
        self.game = fishing
        self.config = fishing.config
        self.data = fishing.state.setdefault('kit', {})
        self.data.setdefault('day', 0)
        self.data.setdefault('progress', 0)
        self.finds = self.data.setdefault('finds', {})
        self.baits = self.data.setdefault('bait', [])
        self.rod = self.data.setdefault('rod', [])
        if sum(amount(row['percent']) for row in self.config['treasure'].values()) > 100:
            raise ValueError('Treasure odds exceed 100 percent.')

    @property
    def equipped(self):
        return self.data.get('equipped')

    def purchase(self, group, key):
        if self.game.phase != 'idle' or group not in ('bait', 'rod'):
            return False
        item = self.config[group].get(key)
        if not item:
            return False
        owned = self.data[group]
        if key not in owned:
            if not self.game.progress.wallet.spend(item['cost']):
                return False
            owned.append(key)
        elif group == 'rod':
            return False
        if group == 'bait':
            self.data['equipped'] = None if self.equipped == key else key
        return True

    def effect(self, key, field, default):
        return self.config['rod'][key][field] if key in self.rod else default

    @property
    def challenge(self):
        daily = self.config['daily']
        return daily[self.data['day'] % len(daily)]

    @property
    def notes(self):
        return NOTES[:self.finds.get('bottle', 0)]

    def next_day(self, days):
        self.data['day'] += days
        self.data['progress'] = 0

    def settle(self, catch):
        """Award salvage and the daily bonus once, before Keep or Sell."""
        rules = self.config['treasure']
        roll = self.game.rng.randrange(100)
        boundary = 100
        coins = 0
        for key, item in rules.items():
            boundary -= item['percent']
            if roll >= boundary:
                self.finds[key] = self.finds.get(key, 0) + 1
                coins = item['coins']
                catch['find'] = key
                break
        daily = self.challenge
        if self.game.weather == daily['weather'] and self.data['progress'] < daily['count']:
            self.data['progress'] += 1
            if self.data['progress'] == daily['count']:
                coins += daily['coins']
                catch['daily'] = True
        if coins:
            self.game.progress.wallet.earn(coins)
            catch['bonus'] = coins
