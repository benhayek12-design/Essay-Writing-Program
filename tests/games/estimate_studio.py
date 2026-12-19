"""Steady art income. Five minutes painting and five in Harbor Town per ten."""
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from extras.games.harbor_town.economy import Town
from extras.games.pixel_studio.commissions import BRIEFS
from extras.games.pixel_studio.studio import Studio
from extras.games.shared.save_manager import Progress, SaveManager
from tests.games.test_pixel_studio import solution


SETTINGS = json.loads((ROOT/'extras/games/settings.json').read_text())


def simulate(style='gilt', exhibit=True):
    # Balance a full rotation of the 15 repeat rewards. Four repeats and
    # one morning prompt per 20 minutes, each piece taking two minutes.
    with tempfile.TemporaryDirectory() as directory:
        storage = SaveManager(Path(directory))
        studio = Studio(Progress(50000), SETTINGS['pixel_studio'])
        for brief in BRIEFS:
            studio.project = brief.key
            studio.grid.reset(solution(brief))
            studio.finish(storage)
        town = Town(studio.progress, SETTINGS['harbor_town'], SETTINGS['deep_catch'], seed=27)
        town.open('gallery')
        for _ in range(2):
            town.buy('gallery','upgrades')
        for key in town.inventory.available('drawings'):
            assert town.place('gallery',key)
            if style:
                assert town.gallery.fit(key,style)
        price = town.gallery.frames[style]['cost']*15 if style else 0
        gallery = direct = repeat = 0
        for day in range(15):
            for block in range(2):
                for i in range(3 if block == 0 else 2):
                    if i == 0 and block == 0:
                        studio.project = 'daily'
                    else:
                        studio.project = BRIEFS[repeat % len(BRIEFS)].key
                        repeat += 1
                    studio.grid.reset(solution(studio.brief))
                    _, coins, _ = studio.finish(storage)
                    direct += coins
                town = Town(studio.progress, SETTINGS['harbor_town'], SETTINGS['deep_catch'])
                if exhibit and not block:
                    assert town.gallery.open_show('Open water', list(town.gallery.originals)[:5])
                for _ in range(300):
                    gallery += town.display_income('gallery')
                    town.tick()
            assert not town.gallery.show
        return direct / 30, gallery / 600 / 30, price


if __name__ == '__main__':
    for style, exhibit in [(None,False),('pine',True),('shell',True),('gilt',True)]:
        direct, wall, price = simulate(style, exhibit)
        print(style, 'art per ten minutes', round(direct+wall,2), 'projects', round(direct,2),
              'display', wall, 'one-time framing', price, flush=True)
