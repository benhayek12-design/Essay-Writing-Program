"""Grid edits return only the changed indices. One drag is one undo step."""
from collections import deque

from ..shared.inventory import check_drawing


SIDE = 32
COUNT = SIDE * SIDE
LIMIT = 50


def line(start, end):
    """Walk the grid between mouse samples, including both endpoints."""
    x, y = start
    dx, dy = end[0] - x, end[1] - y
    steps = max(abs(dx), abs(dy), 1)
    for n in range(steps + 1):
        yield round(y + dy * n / steps) * SIDE + round(x + dx * n / steps)


def neighbors(index):
    if index % SIDE:
        yield index - 1
    if index % SIDE < SIDE - 1:
        yield index + 1
    if index >= SIDE:
        yield index - SIDE
    if index < COUNT - SIDE:
        yield index + SIDE


class Grid:
    def __init__(self, pixels=None):
        self.pixels = [None] * COUNT
        self.undo_steps = deque(maxlen=LIMIT)
        self.redo_steps = deque(maxlen=LIMIT)
        self._before = {}
        self._last = None
        if pixels is not None:
            self.reset(pixels)

    def reset(self, pixels=None):
        pixels = [None] * COUNT if pixels is None else pixels
        check_drawing(pixels)
        changed = [i for i, color in enumerate(pixels) if color != self.pixels[i]]
        self.pixels[:] = pixels
        self._last = None
        self._before.clear()
        self.undo_steps.clear()
        self.redo_steps.clear()
        return changed

    def begin(self, x, y, color):
        self.end()
        if not (0 <= x < SIDE and 0 <= y < SIDE):
            return []
        self._ink = color  # None is the eraser.
        self._last = (x, y)
        return self.drag(x, y)

    def drag(self, x, y):
        if self._last is None or not (0 <= x < SIDE and 0 <= y < SIDE):
            return []
        changed = []
        for i in line(self._last or (x, y), (x, y)):
            if self.pixels[i] != self._ink:
                self._before[i] = self.pixels[i]
                self.pixels[i] = self._ink
                changed.append(i)
        self._last = (x, y)
        return changed

    def end(self):
        self._last = None
        if self._before:
            self.undo_steps.append([(i, old, self.pixels[i]) for i, old in self._before.items()])
            self.redo_steps.clear()
            self._before.clear()

    def stamp(self, x, y, mask, color):
        self.end()
        if not (0 <= x < SIDE and 0 <= y < SIDE):
            return []
        for dy, row in enumerate(mask):
            for dx, mark in enumerate(row):
                col, line = x + dx - len(row)//2, y + dy - len(mask)//2
                if mark == '#' and 0 <= col < SIDE and 0 <= line < SIDE:
                    index = line * SIDE + col
                    if self.pixels[index] != color:
                        self._before[index] = self.pixels[index]
                        self.pixels[index] = color
        changed = list(self._before)
        self.end()
        return changed

    def fill(self, x, y, color):
        self.end()
        if not (0 <= x < SIDE and 0 <= y < SIDE):
            return []
        index = y * SIDE + x
        target = self.pixels[index]
        if target == color:
            return []
        pending = [index]
        while pending:
            i = pending.pop()
            if self.pixels[i] == target:
                self._before[i] = target
                self.pixels[i] = color
                pending.extend(neighbors(i))
        changed = list(self._before)
        self.end()
        return changed

    def undo(self):
        self.end()
        if not self.undo_steps:
            return []
        step = self.undo_steps.pop()
        self.redo_steps.append(step)
        for i, old, _ in step:
            self.pixels[i] = old
        return [i for i, _, _ in step]

    def redo(self):
        self.end()
        if not self.redo_steps:
            return []
        step = self.redo_steps.pop()
        self.undo_steps.append(step)
        for i, _, new in step:
            self.pixels[i] = new
        return [i for i, _, _ in step]
