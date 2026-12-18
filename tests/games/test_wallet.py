import unittest

from extras.games.shared.wallet import Wallet


class WalletTests(unittest.TestCase):
    def test_affordable_and_unaffordable(self):
        wallet = Wallet()
        wallet.earn(7)
        self.assertFalse(wallet.spend(8))
        self.assertEqual(wallet.coins, 7)
        self.assertTrue(wallet.spend(7))
        self.assertEqual(wallet.coins, 0)
        with self.assertRaises(AttributeError):
            wallet.coins = 10

    def test_invalid_values_are_rejected_before_mutation(self):
        wallet = Wallet(5)
        for value in (True, -1, 0.5, '1', None):
            for operation in (Wallet, wallet.spend, wallet.earn):
                with self.assertRaises(ValueError):
                    operation(value)
        self.assertEqual(wallet.coins, 5)
