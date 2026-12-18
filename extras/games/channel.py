"""A tiny Windows page-file mapping. Only the parent writes these flags."""
import mmap
from uuid import uuid4


class Channel:
    def __init__(self, name=None):
        self.name = name or 'Local\\EssayWriterGames-' + uuid4().hex
        self.flags = mmap.mmap(-1, 3, tagname=self.name)
        if name is None:
            self.flags[0] = 1

    @property
    def open(self):
        return bool(self.flags[0])

    @property
    def busy(self):
        return bool(self.flags[1])

    @property
    def activation(self):
        return self.flags[2]

    def report(self, busy):
        self.flags[1] = int(bool(busy))

    def show(self):
        self.flags[2] = (self.activation + 1) % 256

    def shutdown(self):
        self.flags[0] = 0
        self.flags.close()
