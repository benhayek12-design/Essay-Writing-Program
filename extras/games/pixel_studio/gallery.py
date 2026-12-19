"""Gallery frames belong to originals. Show times use the shared dawn counter."""
import math

from ..shared.inventory import check_id
from ..shared.wallet import amount
from .commissions import PALETTE


def validate_gallery(state):
    frames = state.get('frames', {})
    found = state.get('frame_book', [])
    if not isinstance(frames, dict) or not isinstance(found, list):
        raise ValueError('Invalid frames.')
    if set(found) - {'pine', 'shell', 'gilt'} or set(frames.values()) - set(found):
        raise ValueError('Unknown frame.')
    for key in frames:
        check_id(key)
    amount(state.get('shows', 0))
    if 'show' in state:
        show = state['show']
        if (not isinstance(show, dict) or not isinstance(show['theme'], str)
                or not isinstance(show['keys'], list) or len(show['keys']) != 5
                or len(set(show['keys'])) != 5 or set(show['keys']) - state['venues']['gallery']['items'].keys()
                or set(show['keys']).intersection(state['samples'])
                or type(show['end']) not in (float, int) or not math.isfinite(show['end'])
                or show['end'] <= 0):
            raise ValueError('Invalid exhibition.')


class Gallery:
    def __init__(self, town):
        self.town = town
        self.state = town.state
        self.frames = town.rules['frames']
        self.rules = town.rules['exhibition']
        self.expire()

    @property
    def now(self):
        return (self.town.day - 1)*self.town.day_length + self.town.clock.get('clock', 0)

    @property
    def show(self):
        show = self.state.get('show')
        return show if show and self.now < show['end'] else None

    def expire(self):
        if not self.show:
            self.state.pop('show', None)

    @property
    def originals(self):
        wall = self.town.venues.get('gallery', {}).get('items', {})
        return {key: pixels for key, pixels in wall.items() if key not in self.town.samples}

    def frame(self, key):
        return self.frames.get(self.state.get('frames', {}).get(key))

    def price(self, key, style):
        old = self.frame(key)
        return self.frames[style]['cost'] - (old['cost'] if old else 0)

    def fit(self, key, style):
        if key not in self.originals or style not in self.frames:
            return False
        cost = self.price(key, style)
        if cost <= 0 or not self.town.ledger.pay(cost):
            return False
        self.state.setdefault('frames', {})[key] = style
        found = self.state.setdefault('frame_book', [])
        if style not in found:
            found.append(style)
        return True

    def eligible(self, theme):
        colors = {PALETTE[name] for name in self.rules['themes'][theme]}
        return {key for key, pixels in self.originals.items()
                if any(pixel and pixel.upper() in colors for pixel in pixels)}

    def open_show(self, theme, keys):
        if self.show or theme not in self.rules['themes'] or len(keys) != 5 or len(set(keys)) != 5:
            return False
        if set(keys) - self.eligible(theme):
            return False
        self.state.update(show=dict(theme=theme, keys=list(keys), end=self.now+self.town.day_length),
                          shows=self.state.get('shows', 0) + 1)
        return True

    def reserved(self, key):
        return bool(self.show and key in self.show['keys'])

    def income(self, key):
        if key in self.town.samples:
            return self.town.rules['sample_income_per_10_min']
        frame = self.frame(key)
        return self.town.rules['drawing_income_per_10_min'] + (frame['income'] if frame else 0)

    def rate(self):
        bonus = self.rules['income_per_day'] if self.show else 0
        return sum(self.income(key) for key in self.town.venues['gallery']['items']) + bonus
