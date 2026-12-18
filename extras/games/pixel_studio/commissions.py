"""Commission briefs and scoring use the same objective rules."""
from dataclasses import dataclass

from ..shared.wallet import amount
from .canvas_model import COUNT, SIDE


PALETTE = {
    'Ink': '#16243D', 'Storm': '#556987', 'Mist': '#B7CCDA', 'Snow': '#FFFFFF',
    'Berry': '#A03969', 'Coral': '#FA665C', 'Peach': '#FFA779', 'Sun': '#FFD258',
    'Pine': '#15624D', 'Jade': '#13AA83', 'Lime': '#9ED958', 'Sand': '#FFE3AE',
    'Sea': '#1666AF', 'Sky': '#51B5F4', 'Foam': '#67E2D5', 'Lilac': '#A889E8',
    'Coal': '#26272F', 'Gray': '#70737D', 'Ash': '#A5A7AD', 'Pearl': '#E1E2E6',
    'Mocha': '#60382D', 'Terra': '#A45A3F', 'Tan': '#D99566', 'Blush': '#F8CCAF',
    'Bark': '#744520', 'Ochre': '#BE832E', 'Moss': '#516B34', 'Fern': '#48A548',
    'Mint': '#A0EAC0', 'Navy': '#233875', 'Denim': '#3E78D5', 'Ice': '#B7E6FA',
}

HALF = SIDE // 2
ZONES = {
    'anywhere': range(COUNT),
    'in top half': range(COUNT // 2),
    'in bottom half': range(COUNT // 2, COUNT),
    'on left half': [i for i in range(COUNT) if i % SIDE < HALF],
    'on right half': [i for i in range(COUNT) if i % SIDE >= HALF],
    'on outer edge': [i for i in range(COUNT) if i % SIDE in (0, SIDE - 1)
                      or i // SIDE in (0, SIDE - 1)],
}


@dataclass(frozen=True)
class Coverage:
    low: int
    high: int

    def check(self, pixels):
        painted = COUNT - pixels.count(None)
        minimum = (COUNT * self.low + 99) // 100
        maximum = COUNT * self.high // 100
        return (minimum <= painted <= maximum,
                f'Fill {self.low}–{self.high}% ({minimum}–{maximum} cells)', painted)


@dataclass(frozen=True)
class Colors:
    minimum: int

    def check(self, pixels):
        used = len({color.upper() for color in pixels if color is not None})
        return used >= self.minimum, f'At least {self.minimum} colors', used


@dataclass(frozen=True)
class Paint:
    name: str
    minimum: int
    zone: str = 'anywhere'

    def check(self, pixels):
        color = PALETTE[self.name]
        painted = sum(pixels[i] is not None and pixels[i].upper() == color for i in ZONES[self.zone])
        return painted >= self.minimum, f'{self.minimum}+ {self.name} {self.zone}', painted


@dataclass(frozen=True)
class Commission:
    key: str
    title: str
    rules: tuple

    def evaluate(self, pixels):
        return [rule.check(pixels) for rule in self.rules]

    def reward(self, settings, completed):
        base = amount(settings['rewards'][self.key])
        rate = amount(settings['repeat_percent' if self.key in completed else 'first_percent'])
        if rate > 100:
            raise ValueError('Commission rates cannot exceed 100%.')
        return base * rate // 100


BRIEFS = (
    Commission('beacon', 'First Beacon', (
        Coverage(5, 30), Paint('Sun', 8), Colors(2))),
    Commission('shell', 'Pocket Shell', (
        Coverage(8, 25), Paint('Peach', 24), Paint('Snow', 12))),
    Commission('kite', 'Windward Kite', (
        Coverage(10, 35), Paint('Coral', 32, 'in top half'), Colors(3))),
    Commission('tide', 'Incoming Tide', (
        Coverage(25, 60), Paint('Sea', 96, 'in bottom half'), Paint('Foam', 24))),
    Commission('grove', 'Mangrove Bend', (
        Coverage(20, 55), Paint('Pine', 40, 'on left half'), Paint('Jade', 40, 'on right half'))),
    Commission('flag', 'Signal Pennant', (
        Coverage(15, 40), Paint('Berry', 48, 'on right half'), Paint('Sun', 48, 'on left half'), Colors(3))),
    Commission('postcard', 'Postcard Pier', (
        Coverage(35, 75), Paint('Sand', 48, 'on outer edge'), Colors(4))),
    Commission('moon', 'Moonlit Ferry', (
        Coverage(50, 85), Paint('Ink', 160, 'in top half'), Paint('Snow', 28, 'in top half'), Colors(4))),
    Commission('glass', 'Sea Glass', (
        Coverage(12, 32), Paint('Foam', 28), Paint('Lilac', 28), Colors(5))),
    Commission('shallows', 'Clear Shallows', (
        Coverage(60, 90), Paint('Sky', 180, 'in top half'), Paint('Sand', 120, 'in bottom half'), Colors(4))),
    Commission('blossom', 'Blossom Wharf', (
        Coverage(35, 65), Paint('Berry', 60, 'in top half'), Paint('Lime', 90, 'in bottom half'), Colors(5))),
    Commission('fog', 'Fog Bell', (
        Coverage(55, 80), Paint('Mist', 180), Paint('Storm', 90, 'on left half'), Paint('Sun', 24))),
    Commission('reef', 'Reef Window', (
        Coverage(70, 95), Paint('Sea', 72, 'on outer edge'), Paint('Coral', 96, 'in bottom half'), Colors(6))),
    Commission('festival', 'Lantern Parade', (
        Coverage(45, 70), Paint('Sun', 72, 'in top half'), Paint('Peach', 72, 'on right half'), Colors(7))),
    Commission('harbor', 'Harbor Mosaic', (
        Coverage(85, 100), Paint('Ink', 100, 'on outer edge'), Paint('Jade', 128, 'in bottom half'), Colors(8))),
)
BY_KEY = {brief.key: brief for brief in BRIEFS}
