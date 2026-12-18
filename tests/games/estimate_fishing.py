"""Reproducible ten-minute estimates, with a two-second turnaround per cast."""
import json
from pathlib import Path
import random
from statistics import mean
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from extras.games.deep_catch import LOCATIONS
from extras.games.deep_catch.fishing import Fishing
from extras.games.shared.save_manager import Progress


def session(settings, location, seed, miss_chance):
    player = random.Random(100000 + seed)
    game = Fishing(Progress(), settings, random.Random(seed))
    game.travel(location)
    remaining = 600
    sold = 0
    middle = (game.low + game.high) / 2
    while remaining > 0:
        game.cast()
        wait = game.line['wait']
        if wait > remaining:
            break
        game.tick(wait, False)
        remaining -= wait
        missed = player.random() < miss_chance
        while game.phase == 'fight' and remaining > 0:
            dt = min(remaining, 0.2)
            game.tick(dt, not missed and game.line['tension'] < middle)
            remaining -= dt
        if remaining < 2:
            break
        game.tick(2, False)
        remaining -= 2
        if game.phase == 'caught':
            game.decide(sell=True)
            sold += 1
    return sold, game.progress.wallet.coins


if __name__ == '__main__':
    config = json.loads((ROOT / 'extras/games/settings.json').read_text())
    print('First commissions:', sum(config['pixel_studio']['rewards'].values()))
    for misses in (0.2, 0):
        returns = []
        for place in LOCATIONS:
            trials = [session(config['deep_catch'], place, i, misses) for i in range(300)]
            caught, coins = zip(*trials)
            returns.extend(coins)
            print(place, 'miss rate', misses, 'sold', round(mean(caught), 2), 'coins', round(mean(coins), 2))
        print('Equal location mix', round(mean(returns), 2))
