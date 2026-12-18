"""Reproducible active-play projections. Run from the repository root."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from extras.games.harbor_town.economy import Town
from extras.games.harbor_town.samples import PRINTS
from extras.games.pixel_studio.commissions import BY_KEY
from extras.games.shared.save_manager import Progress


SETTINGS = json.loads((ROOT / 'extras/games/settings.json').read_text(encoding='utf-8'))
BLOCK = 120
FISHING_PER_TEN = 959


def purchases(town):
    for name in ('gallery', 'restaurant', 'aquarium'):
        if name not in town.venues:
            return (town.plans[name]['cost'], name, None)
    options = []
    for name in town.venues:
        for group in ('staff', 'upgrades'):
            choice = town.next_purchase(name, group)
            if choice:
                options.append((choice['cost'], name, group))
    return min(options, default=None)


def simulate(mixed):
    progress = Progress()
    town = Town(progress, SETTINGS['harbor_town'])
    milestones = {'stand': 0}
    finished = {}
    waiting = []
    projects = list(BY_KEY.values())
    fishing = paintings = 0
    for second in range(24 * 3600):
        mode = second // BLOCK % 3 if mixed else 0
        if mode == 1:
            fishing += FISHING_PER_TEN
            pay, fishing = divmod(fishing, 600)
            town.wallet.earn(pay)
        elif mode == 2:
            if (second + 1) % BLOCK == 0:
                brief = projects[paintings % len(projects)]
                town.wallet.earn(brief.reward(SETTINGS['pixel_studio'], finished))
                finished[brief.key] = finished.get(brief.key, 0) + 1
                paintings += 1
                waiting.append(town.inventory.finish_drawing([f'#{paintings:06x}'] * 1024))
        else:
            while True:
                if 'gallery' in town.venues:
                    if mixed:
                        while waiting and town.place('gallery', waiting[0]):
                            waiting.pop(0)
                    else:
                        while len(town.samples) < len(PRINTS):
                            key = town.buy_print()
                            if not key:
                                break
                            if not town.place('gallery', key):
                                raise AssertionError('Could not hang sample')
                if not mixed and 'aquarium' in town.venues:
                    while len(town.venues['aquarium']['items']) < town.capacity('aquarium'):
                        fish = town.buy_fish()
                        if not fish:
                            break
                        if not town.place('aquarium', fish):
                            raise AssertionError('Could not display fish')
                choice = purchases(town)
                if choice is None:
                    if not mixed and len(town.venues['aquarium']['items']) < town.capacity('aquarium'):
                        break
                    milestones['complete'] = second
                    return town, milestones
                cost, name, group = choice
                if town.wallet.coins < cost:
                    break
                if group is None:
                    milestones[name] = second
                if not (town.buy(name, group) if group else town.open(name)):
                    raise AssertionError('Could not buy planned improvement')
            town.tick()
        if town.wallet.coins < 0:
            raise AssertionError('Debt during town simulation')
    raise AssertionError('Could not complete the town in a day')


if __name__ == '__main__':
    for mixed in (True, False):
        town, times = simulate(mixed)
        print('Mixed' if mixed else 'Standalone', {k: round(t / 60, 2) for k, t in times.items()})
        print('Town receipts', town.state['earned'], 'balance', town.wallet.coins)
        print('Mature rates per ten minutes', {name: town.rate(name) for name in town.venues})
    repeat = sum(p.reward(SETTINGS['pixel_studio'], BY_KEY) for p in BY_KEY.values()) / len(BY_KEY)
    print('Art-only per ten minutes with equal time and 15 originals',
          300 / BLOCK * repeat + 15 * town.rules['drawing_income_per_10_min'] / 2)
