"""Each entry names the folder containing a Game class in game.py."""
from importlib import import_module


GAMES = {}


def entries(settings):
    games = GAMES.copy()
    if settings['debug']:
        games['test_game'] = 'Test Game'
    return games


def load_game(key):
    return import_module(f'.{key}.game', __package__).Game
