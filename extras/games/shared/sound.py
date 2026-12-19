"""Short, original mono effects. Nothing is synthesized or played until unmuted."""
from array import array
import math
from pathlib import Path
import random
from tempfile import TemporaryDirectory
import wave


RATE = 11025


def write_clip(path, cue, duration):
    rng = random.Random(17)
    samples = array('h')
    count = round(RATE * duration)
    noise = 0
    for i in range(count):
        u = i / count
        t = i / RATE
        raw = rng.uniform(-1, 1)
        noise = 0.88 * noise + 0.12 * raw
        if cue == 'waves':
            sample = (noise + raw * 0.07) * math.sin(math.pi * u) ** 2
        elif cue == 'bite':
            sample = 0.42 * math.sin(math.tau * (610 + 470*u) * t) * math.sin(math.pi * u * 2) ** 2
        elif cue == 'reel':
            sample = (0.45 * raw + 0.5 * math.sin(2 * math.pi * 1850*t)) * (1-u) ** 6
        elif cue == 'snap':
            sample = (raw * 0.5 + math.sin(math.tau * (1200 - 560*u) * t) * 0.45) * (1-u) ** 5
        elif cue == 'splash':
            bubble = math.sin(math.tau * (330 + 650*u) * t)
            sample = (noise + raw * 0.27 + bubble * 0.13) * (1-u) ** 2
        elif cue == 'crowd':
            murmur = sum(math.sin(math.tau * pitch * t + 2*math.sin(speed*t))
                         for pitch, speed in ((143, 9), (182, 7), (247, 11), (335, 13)))
            sample = (noise*.65 + murmur*.033) * math.sin(math.pi*u)**2
        elif cue == 'register':
            bell = math.sin(math.tau*1320*t) + .4*math.sin(math.tau*1980*t)
            sample = .55*bell*(1-u)**3 + .45*raw*(1-u)**24
        elif cue == 'unlock':
            pitch = (659, 830, 988, 1318)[int(u*4)]
            sample = .35 * math.sin(math.tau*pitch*t) * math.sin(4*math.pi*u)**2
        elif cue == 'alert':
            note = min(2, int(u*3))
            sample = .46 * math.sin(math.tau*(440, 554, 659)[note]*t) * math.sin(3*math.pi*u)**2
        else:
            raise ValueError('Unknown sound.')
        samples.append(round(sample * 11200))
    with wave.open(str(path), 'wb') as wav:
        wav.setparams((1, 2, RATE, 0, 'NONE', 'not compressed'))
        wav.writeframes(samples.tobytes())


class Sounds:
    def __init__(self, progress, settings):
        self.preferences = progress.preferences
        self.settings = settings
        self.player = self.folder = None
        self.failed = False
        self.busy_until = 0

    @property
    def muted(self):
        return self.preferences.get('muted', True)

    def toggle(self):
        self.preferences['muted'] = not self.muted
        if self.muted:
            self.stop()

    def play(self, cue, now):
        if self.muted or self.failed or (cue in ('waves', 'reel', 'crowd') and now < self.busy_until):
            return
        # On Windows SND_ASYNC requires a filename, not an in-memory WAV.
        try:
            if self.player is None:
                import winsound
                self.player = winsound
                self.folder = TemporaryDirectory(prefix='essay-games-', ignore_cleanup_errors=True)
            duration = self.settings['duration_seconds'][cue]
            path = Path(self.folder.name) / f'{cue}.wav'
            if not path.exists():
                write_clip(path, cue, duration)
            api = self.player
            api.PlaySound(str(path), api.SND_FILENAME | api.SND_ASYNC | api.SND_NODEFAULT)
            self.busy_until = now + duration
        except Exception:
            # An unavailable device, driver or temporary folder cannot interrupt gameplay.
            self.failed = True

    def stop(self):
        self.busy_until = 0
        if self.player:
            try:
                self.player.PlaySound(None, 0)
            except Exception:
                self.failed = True

    def close(self):
        self.stop()
        if self.folder:
            try:
                self.folder.cleanup()
            except OSError:
                pass
