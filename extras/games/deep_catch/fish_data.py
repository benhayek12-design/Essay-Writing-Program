"""Roll the rarity first, then select uniformly among active species of that rarity."""
from . import LOCATIONS, WEATHER
from ..shared.wallet import amount


TIERS = ('common', 'uncommon', 'rare', 'legendary')


class Waters:
    def __init__(self, settings):
        self.fish = settings['fish']
        self.odds = settings['rarity_percent']
        self.baits = settings['bait']
        self.forecast = settings['weather_cycle']
        if not self.forecast or set(self.forecast) != set(WEATHER):
            raise ValueError('Include all four conditions in the weather cycle.')
        self.weather_odds = {}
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
            for condition in WEATHER:
                delta = settings['weather_rarity_delta'][condition]
                adjusted = {tier: amount(odds[tier] + delta[tier]) for tier in TIERS}
                if sum(adjusted.values()) != 100 or any(adjusted[t] and not odds[t] for t in TIERS):
                    raise ValueError(f'Check {place} odds in {condition} weather.')
                self.weather_odds[place, condition] = adjusted
            for period in ('day', 'night'):
                for tier in TIERS:
                    pool = [f for f in self.fish if f['location'] == place and f['rarity'] == tier
                            and f['active'] in ('both', period)]
                    if bool(pool) != bool(odds[tier]):
                        raise ValueError(f'Check {place} {period} odds for {tier}.')
                    self.pools[place, period, tier] = pool

    def chances(self, place, weather, bait=None):
        odds = self.weather_odds[place, weather]
        rule = self.baits.get(bait)
        if not rule or not odds[rule['target']]:
            return odds
        odds = odds.copy()
        shift = min(amount(rule['points']), odds[rule['donor']])
        odds[rule['donor']] -= shift
        odds[rule['target']] += shift
        return odds

    def bite(self, place, period, rng, weather='clear', bait=None):
        odds = self.chances(place, weather, bait)
        roll = rng.randrange(100)
        for tier in TIERS:
            roll -= odds[tier]
            if roll < 0:
                fish = rng.choice(self.pools[place, period, tier])
                low, high = fish['cm']
                size = rng.randint(low * 10, high * 10) / 10
                return tier, dict(species=fish['name'], size=size, value=fish['value'])
