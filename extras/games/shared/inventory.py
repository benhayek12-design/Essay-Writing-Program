"""A unique id represents one catch or one finished drawing."""
import math
from uuid import uuid4

from .wallet import amount


def check_id(key):
    if not isinstance(key, str) or len(key) != 32 or any(c not in '0123456789abcdef' for c in key):
        raise ValueError('Invalid item id.')


def check_fish(item):
    if not isinstance(item, dict) or set(item) != {'species', 'size', 'value'}:
        raise ValueError('Invalid fish.')
    size = item['size']
    if (not isinstance(item['species'], str) or not item['species'].strip()
            or type(size) not in (int, float) or not math.isfinite(size) or size <= 0):
        raise ValueError('Invalid catch.')
    amount(item['value'])


def check_drawing(pixels):
    if not isinstance(pixels, list) or len(pixels) != 1024:
        raise ValueError('Expected a 32 by 32 drawing.')
    for color in pixels:
        if color is not None and (not isinstance(color, str) or len(color) != 7
                                  or color[0] != '#' or any(c not in '0123456789abcdefABCDEF' for c in color[1:])):
            raise ValueError('Invalid pixel color.')


class Inventory:
    def __init__(self):
        self._fish = {}
        self._drawings = {}

    def catch(self, species, size, value):
        item = dict(species=species, size=size, value=value)
        check_fish(item)
        key = uuid4().hex
        self._fish[key] = item
        return key

    def take(self, key):
        return self._fish.pop(key)

    def take_drawing(self, key):
        return self._drawings.pop(key)

    def put_back(self, key, item):
        """Return an exhibit or an unsold catch with its original identity."""
        check_id(key)
        if key in self._fish or key in self._drawings:
            raise ValueError('Item already in inventory.')
        if isinstance(item, list):
            check_drawing(item)
            self._drawings[key] = item.copy()
        else:
            check_fish(item)
            self._fish[key] = item.copy()

    def sell(self, key, wallet):
        item = self.take(key)
        wallet.earn(item['value'])
        return item['value']

    @property
    def drawing_count(self):
        return len(self._drawings)

    def finish_drawing(self, pixels):
        check_drawing(pixels)
        key = uuid4().hex
        self._drawings[key] = pixels.copy()
        return key

    def available(self, category):
        items = {'fish': self._fish, 'drawings': self._drawings}[category]
        return {key: item.copy() for key, item in items.items()}

    def snapshot(self):
        return {category: self.available(category) for category in ('fish', 'drawings')}

    @classmethod
    def restore(cls, data):
        if not isinstance(data, dict) or set(data) != {'fish', 'drawings'}:
            raise ValueError('Invalid inventory.')
        result = cls()
        for name, check, target in [('fish', check_fish, result._fish),
                                    ('drawings', check_drawing, result._drawings)]:
            if not isinstance(data[name], dict):
                raise ValueError('Invalid inventory items.')
            for key, item in data[name].items():
                check_id(key)
                check(item)
                target[key] = item.copy()
        if result._fish.keys() & result._drawings.keys():
            raise ValueError('Duplicate inventory item.')
        return result
