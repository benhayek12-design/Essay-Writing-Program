"""Equal two-minute sessions. Only town sessions collect town revenue."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from extras.games.harbor_town.economy import Town
from extras.games.harbor_town.samples import PRINTS
from extras.games.pixel_studio.commissions import BY_KEY
from extras.games.shared import game_clock
from extras.games.shared.save_manager import Progress
from tests.games.test_pixel_studio import solution


SETTINGS = json.loads((ROOT / 'extras/games/settings.json').read_text(encoding='utf-8'))
BLOCK = 120
# Standard rod, rounded equal-location result of estimate_fishing.py.
FISHING_PER_TEN = 1056


def purchases(town):
    for name in ('gallery', 'restaurant', 'aquarium'):
        if name not in town.venues:
            return town.plans[name]['cost'], name, None
    options = []
    for name in town.venues:
        for group in ('staff', 'upgrades'):
            choice = town.next_purchase(name, group)
            if choice:
                options.append((choice['cost'], name, group))
    for level in town.unlocked:
        key = level.get('decoration')
        if key and key not in town.decor:
            options.append((town.rules['decorations'][key]['cost'], key, 'decor'))
    return min(options, default=None)


def simulate(mixed, seed=17, settings=SETTINGS):
    progress = Progress()
    town = Town(progress, settings['harbor_town'], settings['deep_catch'], seed=seed)
    milestones = {'stand': 0}
    finished = {}
    waiting = []
    projects = list(BY_KEY.values())
    fishing = paintings = 0
    for second in range(24 * 3600):
        mode = second // BLOCK % 3 if mixed else 0
        if mode == 1:
            game_clock.advance(town.clock, 1, town.day_length)
            fishing += FISHING_PER_TEN
            if (second+1) % BLOCK == 0:
                pay, fishing = divmod(fishing, 600)
                # Reserve a representative two common and one rare catch.
                # Deduct their sale value from the projected fishing receipts.
                board = town.board
                for key in board.offers:
                    area = board.rules[key].get('location')
                    if not area or key in board.state['filled'] or board.eligible(key):
                        continue
                    pool = [r for r in settings['deep_catch']['fish'] if r['location'] == area]
                    for tier in ('common', 'common', 'rare'):
                        row = next(f for f in pool if f['rarity'] == tier)
                        town.inventory.catch(row['name'], row['cm'][0], row['value'])
                        pay -= row['value']
                town.wallet.earn(pay)
            continue
        if mode == 2:
            if (second + 1) % BLOCK == 0:
                brief = projects[paintings % len(projects)]
                town.wallet.earn(brief.reward(settings['pixel_studio'], finished))
                finished[brief.key] = finished.get(brief.key, 0) + 1
                paintings += 1
                pixels = solution(brief)
                if not all(ok for ok, *_ in brief.evaluate(pixels)):
                    raise AssertionError('Invalid commission')
                waiting.append(town.inventory.finish_drawing(pixels))
            continue
        if second % BLOCK == 0:
            town.ledger.rollover(town.day)
            for key in town.board.offers:
                if key == 'local' and key not in town.board.state['filled']:
                    n = town.board.rules[key]['count']
                    if town.wallet.coins >= n*town.rules['basic_fish']['cost']:
                        for _ in range(n):
                            town.buy_fish()
                town.board.deliver(key)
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
                        assert town.place('gallery', key)
            if not mixed and 'aquarium' in town.venues:
                while len(town.venues['aquarium']['items']) < town.capacity('aquarium'):
                    fish = town.buy_fish()
                    if not fish:
                        break
                    assert town.place('aquarium', fish)
            choice = purchases(town)
            if choice is None:
                milestones['complete'] = second
                return town, milestones
            cost, name, group = choice
            if town.wallet.coins < cost:
                break
            if group is None:
                milestones[name] = second
                ok = town.open(name)
            elif group == 'decor':
                ok = town.decorate(name, len(town.decor))
            else:
                ok = town.buy(name, group)
            if not ok:
                raise AssertionError('Could not buy planned improvement')
        town.tick()
        if town.wallet.coins < 0:
            raise AssertionError('Debt during town simulation')
    raise AssertionError('Could not complete the town in a day')


if __name__ == '__main__':
    for mixed in (True, False):
        trials = [simulate(mixed, seed)[1] for seed in range(10)]
        print('Mixed' if mixed else 'Standalone',
              {k: round(sum(t[k] for t in trials)/len(trials)/60, 2) for k in trials[0]})
        print('Minutes per seed', [round(t['complete']/60, 1) for t in trials])
