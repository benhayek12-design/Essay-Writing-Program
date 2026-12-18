"""Lazy parent-side control. No game UI or save data belongs in Essay Writer."""
from pathlib import Path
import subprocess
import sys

from .games.channel import Channel


class GameProcess:
    def __init__(self):
        self.channel = Channel()
        try:
            # Skip site hooks (including pywin32.pth) and external Python paths.
            self.process = subprocess.Popen(
                [sys.executable, '-E', '-S', '-B', '-m', 'extras.games.launcher', self.channel.name],
                cwd=Path(__file__).resolve().parents[1],
                creationflags=subprocess.CREATE_NO_WINDOW)
        except Exception:
            self.channel.shutdown()
            raise

    def alive(self):
        return self.process.poll() is None

    @property
    def failed(self):
        return bool(self.process.returncode)

    def report(self, busy):
        self.channel.report(busy)

    def show(self):
        self.channel.show()

    def close(self):
        self.channel.shutdown()


def open_menu():
    return GameProcess()
