import unittest

from extras.games.shared.inventory import Inventory
from extras.games.shared.wallet import Wallet


class InventoryTests(unittest.TestCase):
    def test_each_catch_can_only_be_spent_once(self):
        items, wallet = Inventory(), Wallet()
        first, second = [items.catch('Example', 10.5, 6) for _ in range(2)]
        self.assertEqual(items.sell(first, wallet), 6)
        self.assertEqual(items.take(second)['species'], 'Example')
        for key in (first, second):
            with self.assertRaises(KeyError):
                items.sell(key, wallet)
        self.assertEqual(wallet.coins, 6)

    def test_snapshot_owns_its_data(self):
        items = Inventory()
        pixels = [None] * 1024
        key = items.finish_drawing(pixels)
        fish = items.catch('Example', 2, 10)
        pixels[0] = '#FF0000'
        snapshot = items.snapshot()
        snapshot['fish'][fish]['value'] = 50
        self.assertEqual(items.take(fish)['value'], 10)
        self.assertIsNone(snapshot['drawings'][key][0])

    def test_invalid_items(self):
        items = Inventory()
        for size in (0, float('nan'), -3, True):
            with self.assertRaises(ValueError):
                items.catch('Example', size, 9)
        for pixels in ([None], ['#gg4411'] * 1024):
            with self.assertRaises(ValueError):
                items.finish_drawing(pixels)
