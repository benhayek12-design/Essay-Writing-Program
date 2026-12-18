"""Roll the rarity first, then select uniformly among active species of that rarity."""
from . import LOCATIONS
from ..shared.wallet import amount


TIERS = ('common', 'uncommon', 'rare', 'legendary')


class Waters:
    def __init__(self, settings):
        self.fish = settings['fish']
        self.odds = settings['rarity_percent']
        self.pools = {}
        for fish in self.fish:
            amount(fish['value'])
            low, high = fish['cm']
            if (not 0 < low < high or fish['location'] not in LOCATIONS
                    or fish['active'] not in ('both', 'day', 'night') or fish['rarity'] not in TIERS):
                raise ValueError('Check the fish settings.')
        for place in LOCATIONS:
            odds = self.odds[place]
            if set(odds) != set(TIERS) or sum(amount(x) for x in odds.values()) != 100:
                raise ValueError('Rarity percentages must total 100.')
            for period in ('day', 'night'):
                for tier in TIERS:
                    pool = [f for f in self.fish if f['location'] == place and f['rarity'] == tier
                            and f['active'] in ('both', period)]
                    if bool(pool) != bool(odds[tier]):
                        raise ValueError(f'Check {place} {period} odds for {tier}.')
                    self.pools[place, period, tier] = pool

    def bite(self, place, period, rng):
        roll = rng.randrange(100)
        for tier in TIERS:
            roll -= self.odds[place][tier]
            if roll < 0:
                fish = rng.choice(self.pools[place, period, tier])
                low, high = fish['cm']
                size = rng.randint(low * 10, high * 10) / 10
                return tier, dict(species=fish['name'], size=size, value=fish['value'])
