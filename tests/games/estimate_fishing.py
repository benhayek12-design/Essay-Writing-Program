"""Paired ten-minute trials with identical reaction patterns for each rod."""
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


def session(settings, location, seed, upgrades):
    cost = sum(settings['rod'][key]['cost'] for key in upgrades)
    game = Fishing(Progress(cost), settings, random.Random(seed))
    for key in upgrades:
        if not game.kit.purchase('rod', key):
            raise AssertionError('Could not fit upgrade')
    game.travel(location)
    remaining = 600
    sold = lost = cast = 0
    middle = (game.low + game.high) / 2
    fps = settings['animation']['fight_fps']
    while remaining > 0:
        # Model player inputs, never assign a win or a miss. Reuse each cast's
        # input stream across loadouts even when one fight finishes earlier.
        player = random.Random(100000 * seed + cast)
        game.rng.seed(100000 * seed + cast + 50000)
        cast += 1
        game.cast()
        wait = game.line['wait']
        if wait > remaining:
            break
        game.tick(wait, False)
        remaining -= wait
        frames = 0
        while game.phase == 'fight' and remaining > 0:
            if not frames:
                held = game.line['tension'] < middle
                delay = player.uniform(.2, .5)
                if player.random() < .04:
                    delay += player.uniform(.6, 1.3)
                frames = round(delay * fps)
            dt = min(remaining, 1 / fps)
            game.tick(dt, held)
            frames -= 1
            remaining -= dt
        if game.phase == 'caught':
            game.decide(sell=True)
            sold += 1
        elif game.phase == 'idle':
            lost += 1
        remaining -= 2
        game.tick(2, False)
    return sold, lost, game.progress.wallet.coins


def estimate(settings, upgrades, trials=100):
    results = [session(settings, place, seed, upgrades)
               for place in LOCATIONS for seed in range(trials)]
    sales, losses, income = zip(*results)
    return sum(losses) / (sum(sales) + sum(losses)), mean(income)


if __name__ == '__main__':
    rules = json.loads((ROOT / 'extras/games/settings.json').read_text())['deep_catch']
    for gear in [(), ('line',), ('drag',), ('reel',), tuple(rules['rod'])]:
        miss, coins = estimate(rules, gear)
        if not gear:
            base = coins
        print(gear or 'standard', f'{miss:.2%} missed, {coins:.2f} per 10 min', flush=True)
    cost = sum(item['cost'] for item in rules['rod'].values())
    print(f'Cost {cost}, payback {10 * cost / (coins - base):.2f} minutes')
