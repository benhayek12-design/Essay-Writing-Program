"""Amounts are whole coins. Refuse invalid transactions before changing state."""


def amount(value):
    if type(value) is not int or value < 0:
        raise ValueError('Expected a nonnegative whole number of coins.')
    return value


class Wallet:
    def __init__(self, coins=0):
        self._coins = amount(coins)

    @property
    def coins(self):
        return self._coins

    def earn(self, value):
        self._coins += amount(value)

    def spend(self, value):
        if amount(value) > self._coins:
            return False
        self._coins -= value
        return True
