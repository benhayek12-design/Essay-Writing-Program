"""Clock and line physics. Time advances only when the caller supplies active seconds."""
import math
import random

from . import LOCATIONS, validate_state
from .collection import record, settle
from .fish_data import Waters


class Fishing:
    def __init__(self, progress, settings, rng=None):
        self.progress = progress
        self.config = settings
        self.rng = rng or random.Random()
        self.waters = Waters(settings)
        self.state = progress.games.setdefault('deep_catch', {})
        validate_state(self.state)
        self.log = self.state.setdefault('log', {})
        self.state.setdefault('location', 'dock')
        self.state.setdefault('clock', 0.0)
        self.message = 'Cast a line to get started.'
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
    def time_text(self):
        minutes = (360 + int(self.clock * 1440 / self.day)) % 1440
        return f'{minutes // 60:02}:{minutes % 60:02}'

    @property
    def target(self):
        return self.config['difficulty'][self.line['rarity']]['reel_seconds']

    def travel(self, place):
        if place not in LOCATIONS or self.phase != 'idle':
            return False
        self.state['location'] = place
        self.message = 'Ready to cast.'
        return True

    def cast(self):
        if self.phase != 'idle':
            return False
        self.state['round'] = dict(phase='waiting', wait=self.rng.uniform(*self.config['bite_seconds']))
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

    def tick(self, seconds, held):
        if seconds <= 0:
            return
        if self.phase == 'waiting':
            waited = min(seconds, self.line['wait'])
            self.state['clock'] = (self.clock + waited) % self.day
            self.line['wait'] -= waited
            seconds -= waited
            if self.line['wait'] > 0:
                return
            # The instant of the bite determines availability, even across sunset.
            tier, fish = self.waters.bite(self.location, self.period, self.rng)
            self.state['round'] = dict(phase='fight', rarity=tier, fish=fish,
                                       tension=(self.low + self.high) / 2, elapsed=0.0, reeled=0.0)
        self.state['clock'] = (self.clock + seconds) % self.day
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
            record(self.log, fish)
            self.state['round'] = dict(phase='caught', fish=fish)
        elif after >= 100 or after <= 0:
            self.message = 'Line snapped. Release earlier.' if after >= 100 else 'Fish escaped. Hold Space sooner.'
            del self.state['round']
