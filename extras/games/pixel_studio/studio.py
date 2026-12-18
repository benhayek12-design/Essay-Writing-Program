"""Draft, commission submission and publishing, independent of Tk."""
from copy import deepcopy
import json

from ..shared.save_manager import replace_file
from . import BACKGROUND_CHOICES, CUSTOM_LIMIT, custom_color
from .canvas_model import Grid
from .commissions import BY_KEY
from .png_export import png_bytes


class Studio:
    def __init__(self, progress, settings):
        self.progress = progress
        self.settings = settings
        state = progress.games.setdefault('pixel_studio', {})
        self.project = state.get('project', 'free')
        if self.project not in BY_KEY:
            self.project = 'free'
        self.grid = Grid(state.get('draft'))
        self.completed = state.get('completed', {})

    @property
    def png_background(self):
        default = self.settings.get('png_background', 'white')
        return self.progress.games['pixel_studio'].get('png_background', default)

    @png_background.setter
    def png_background(self, value):
        if value not in BACKGROUND_CHOICES:
            raise ValueError('Choose a white or transparent PNG background.')
        self.progress.games['pixel_studio']['png_background'] = value

    @property
    def custom_colors(self):
        return self.progress.games['pixel_studio'].get('custom_colors', [])

    def remember_color(self, value):
        """Keep the most recent eight distinct RGB choices, newest first."""
        color = custom_color(value)
        recent = [color] + [c for c in self.custom_colors if c.upper() != color]
        self.progress.games['pixel_studio']['custom_colors'] = recent[:CUSTOM_LIMIT]
        return color

    @property
    def brief(self):
        return BY_KEY.get(self.project)

    @property
    def reward(self):
        return self.brief.reward(self.settings, self.completed) if self.brief else 0

    def remember(self):
        self.grid.end()
        self.progress.games['pixel_studio'].update(project=self.project, draft=self.grid.pixels.copy())

    def finish(self, storage):
        """Stage the files and progress together. A failed save can be retried without double pay."""
        self.grid.end()
        pixels = self.grid.pixels
        if not any(pixels):
            raise ValueError('Paint some cells first.')
        if self.brief and not all(passed for passed, _, _ in self.brief.evaluate(pixels)):
            raise ValueError('Meet every requirement before submitting.')

        # Only replace the live progress after publishing the new save.
        updated = deepcopy(self.progress)
        state = updated.games['pixel_studio']
        state.update(project=self.project, draft=pixels.copy())
        key = updated.inventory.finish_drawing(pixels)
        reward = self.reward
        if self.brief:
            completed = state.setdefault('completed', {})
            completed[self.project] = completed.get(self.project, 0) + 1
            updated.wallet.earn(reward)
            state.pop('draft')

        folder = storage.directory / 'drawings'
        folder.mkdir(parents=True, exist_ok=True)
        drawing = folder / f'{key}.json'
        image = folder / f'{key}.png'
        data = dict(version=1, width=32, height=32, project=self.project, pixels=pixels)
        try:
            replace_file(drawing, json.dumps(data, separators=(',', ':')).encode())
            replace_file(image, png_bytes(pixels, self.png_background))
            storage.save(updated)
        except (OSError, ValueError):
            drawing.unlink(missing_ok=True)
            image.unlink(missing_ok=True)
            raise
        self.progress = updated
        self.completed = state.get('completed', {})
        changed = self.grid.reset() if self.brief else []
        return key, reward, changed
