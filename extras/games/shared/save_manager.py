"""Versioned local progress. Only a validated primary can replace the backup."""
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from ..registry import validate_states
from .inventory import Inventory
from .player import update, validate_player
from .wallet import Wallet


VERSION = 1


class Progress:
    def __init__(self, coins=0):
        self.wallet = Wallet(coins)
        self.inventory = Inventory()
        self.games = {}
        self.preferences = {}

    def snapshot(self):
        data = dict(version=VERSION, coins=self.wallet.coins,
                    inventory=self.inventory.snapshot(), games=self.games)
        if self.preferences:
            data['preferences'] = self.preferences.copy()
        return data

    @classmethod
    def decode(cls, raw):
        data = json.loads(raw)
        if (not isinstance(data, dict) or type(data.get('version')) is not int
                or data['version'] != VERSION or not isinstance(data.get('games'), dict)
                or not all(isinstance(state, dict) for state in data['games'].values())):
            raise ValueError('Invalid game save.')
        result = cls(data['coins'])
        preferences = data.get('preferences', {})
        if isinstance(preferences, dict) and type(preferences.get('muted')) is bool:
            result.preferences['muted'] = preferences['muted']
        result.inventory = Inventory.restore(data['inventory'])
        validate_states(data['games'], data['inventory'])
        if 'player' in data['games']:
            validate_player(data['games']['player'])
        result.games = data['games']
        return result


def replace_file(path, raw):
    temp = NamedTemporaryFile(dir=path.parent, delete=False)
    name = Path(temp.name)
    try:
        with temp:
            temp.write(raw)
            temp.flush()
            os.fsync(temp.fileno())
        os.replace(name, path)
    finally:
        name.unlink(missing_ok=True)


class SaveManager:
    def __init__(self, directory=None):
        self.directory = directory or Path(os.environ['LOCALAPPDATA']) / 'EssayWriterGames'
        self.primary = self.directory / 'save.json'
        self.backup = self.directory / 'save.backup.json'
        self._previous = None
        self.player_rules = None

    def load(self, starting_coins=0):
        self._previous = None
        damaged = False
        for path in (self.primary, self.backup):
            try:
                raw = path.read_bytes()
                progress = Progress.decode(raw)
            except FileNotFoundError:
                continue
            except (ValueError, KeyError, TypeError, OverflowError, RecursionError):
                damaged = True
                continue
            self._previous = raw
            return progress, 'Recovered progress from the backup.' if path == self.backup else ''
        return Progress(starting_coins), ('No usable save or backup. Starting fresh.' if damaged else '')

    def save(self, progress):
        self.directory.mkdir(parents=True, exist_ok=True)
        if self.player_rules:
            update(progress, self.player_rules)
        raw = json.dumps(progress.snapshot(), allow_nan=False, separators=(',', ':')).encode()
        if raw == self._previous and self.primary.is_file() and self.primary.read_bytes() == raw:
            try:
                Progress.decode(self.backup.read_bytes())
            except (FileNotFoundError, ValueError, KeyError, TypeError, OverflowError, RecursionError):
                replace_file(self.backup, raw)
            return
        replace_file(self.backup, self._previous or raw)
        try:
            replace_file(self.primary, raw)
        except OSError:
            # A first-ever failed submission must not grant its reward via recovery.
            if self._previous is None:
                self.backup.unlink(missing_ok=True)
            raise
        self._previous = raw
