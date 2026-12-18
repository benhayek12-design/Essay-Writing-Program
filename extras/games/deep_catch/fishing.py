"""Clock and line physics. Time advances only when the caller supplies active seconds."""
import math
import random

from . import LOCATIONS, validate_state
from .collection import record, settle
from .fish_data import Waters
from .tackle_box import TackleBox


class Fishing:
    def __init__(self, progress, settings, rng=None):
        self.progress = progress
        self.config = settings
        self.rng = rng or random.Random()
        self.waters = Waters(settings)
        self.state = progress.games.setdefault('deep_catch', {})
        validate_state(self.state)
        self.kit = TackleBox(self)
        self.log = self.state.setdefault('log', {})
        self.state.setdefault('location', 'dock')
        self.state.setdefault('clock', 0.0)
        self.message = 'Cast a line to get started.'
        self.snapped = False
        self.day = settings['day_seconds']
        self.low, self.high = settings['safe_tension']
        if not 0 < self.low < self.high < 100 or self.day <= 0:
            raise ValueError('Invalid safe zone or day length.')

    @property
    def location(self):
        return self.state['location']

    @property
    def line(self):
        return self.state.get('round', {})

    @property
    def phase(self):
        return self.line.get('phase', 'idle')

    @property
    def clock(self):
        return self.state['clock']

    @property
    def period(self):
        return 'day' if self.clock < self.day / 2 else 'night'

    @property
    def weather(self):
        cycle = self.waters.forecast
        return cycle[int(self.clock * len(cycle) / self.day) % len(cycle)]

    @property
    def jump(self):
        """The clock fixes the location and remaining opportunity across saves."""
        rules = self.config['jump']
        elapsed = self.clock - rules['first_seconds']
        turn, age = divmod(elapsed, rules['interval_seconds'])
        if elapsed >= 0 and age < rules['window_seconds']:
            return (int(turn) + list(LOCATIONS).index(self.location)) % 3, age

    @property
    def pull(self):
        """Signed fraction of peak tug, at the same phase as the tension integral."""
        if self.phase != 'fight':
            return 0
        time = max(0, self.line['elapsed'] - self.config['bite_grace_seconds'])
        return math.sin(math.tau * time / self.config['tug_period_seconds'])

    @property
    def time_text(self):
        minutes = (360 + int(self.clock * 1440 / self.day)) % 1440
        return f'{minutes // 60:02}:{minutes % 60:02}'

    @property
    def target(self):
        base = self.config['difficulty'][self.line['rarity']]['reel_seconds']
        return base * self.kit.effect('reel', 'time_percent', 100) / 100

    def travel(self, place):
        if place not in LOCATIONS or self.phase != 'idle':
            return False
        self.state['location'] = place
        self.message = 'Ready to cast.'
        return True

    def cast(self, spot=None):
        if self.phase != 'idle' or (spot is not None and spot not in range(3)):
            return False
        jump = self.jump
        rules = self.config['jump']
        early = jump and spot == jump[0] and self.rng.randrange(100) < rules['early_bite_percent']
        bounds = rules['early_bite_seconds'] if early else self.config['bite_seconds']
        self.snapped = False
        self.state['round'] = dict(phase='waiting', wait=self.rng.uniform(*bounds),
                                   spot=1 if spot is None else spot)
        return True

    def restart(self):
        # A landed fish is already logged. Preserve the player's pending decision.
        if self.phase != 'caught':
            self.state.pop('round', None)
        self.message = 'Ready to cast.'

    def decide(self, sell):
        fish = settle(self.progress, sell)
        self.message = (f"Sold {fish['species']} for {fish['value']} coins." if sell else
                        f"Kept {fish['species']} for Harbor Town.")

    def advance_clock(self, seconds):
        days, self.state['clock'] = divmod(self.clock + seconds, self.day)
        if days:
            self.kit.next_day(int(days))

    def tick(self, seconds, held):
        if seconds <= 0:
            return
        if self.phase == 'waiting':
            waited = min(seconds, self.line['wait'])
            self.advance_clock(waited)
            self.line['wait'] -= waited
            seconds -= waited
            if self.line['wait'] > 0:
                return
            # The instant of the bite determines availability, even across sunset.
            tier, fish = self.waters.bite(self.location, self.period, self.rng, self.weather, self.kit.equipped)
            self.state['round'] = dict(phase='fight', rarity=tier, fish=fish,
                                       spot=self.line.get('spot', 1),
                                       saves=self.kit.effect('line', 'snap_saves', 0),
                                       tension=(self.low + self.high) / 2, elapsed=0.0, reeled=0.0)
        self.advance_clock(seconds)
        if self.phase == 'fight':
            self._reel(seconds, held)

    def _reel(self, seconds, held):
        line = self.line
        cfg = self.config
        level = cfg['difficulty'][line['rarity']]
        grace = cfg['bite_grace_seconds']
        start = max(0, line['elapsed'] - grace)
        line['elapsed'] += seconds
        end = line['elapsed'] - grace
        if end <= 0:
            return

        rate = cfg['hold_per_second'] if held else -cfg['release_per_second']
        if held:
            rate *= self.kit.effect('drag', 'rise_percent', 100) / 100
        omega = math.tau / cfg['tug_period_seconds']
        # Integrate the fish's periodic pull instead of adding a fixed amount per frame.
        tug = level['tug_per_second'] * (math.cos(start * omega) - math.cos(end * omega)) / omega
        before = line['tension']
        after = before + (end - start) * rate * level['speed'] + tug
        line['tension'] = after
        lo, hi = sorted((before, after))
        overlap = max(0, min(hi, self.high) - max(lo, self.low))
        if hi > lo:
            line['reeled'] += (end - start) * overlap / (hi - lo)
        if line['reeled'] >= self.target:
            fish = line['fish']
            best = record(self.log, fish)
            self.state['round'] = dict(phase='caught', fish=fish, new_record=best,
                                       spot=line.get('spot', 1))
            self.kit.settle(self.line)
        elif after >= 100 and line.get('saves', 0):
            line['saves'] -= 1
            line['tension'] = self.high
        elif after >= 100 or after <= 0:
            self.snapped = after >= 100
            self.message = 'Line snapped. Release earlier.' if after >= 100 else 'Fish escaped. Hold Space sooner.'
            del self.state['round']
