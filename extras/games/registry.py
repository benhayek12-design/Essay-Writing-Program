"""Each entry names the folder containing a Game class in game.py."""
from importlib import import_module


GAMES = {'pixel_studio': 'Pixel Studio', 'deep_catch': 'Deep Catch', 'harbor_town': 'Harbor Town'}


def entries(settings):
    games = GAMES.copy()
    if settings['debug']:
        games['test_game'] = 'Test Game'
    return games


def load_game(key):
    return import_module(f'.{key}.game', __package__).Game


def validate_states(states, inventory):
    """Only registered packages can validate their part of a shared save."""
    occupied = set(inventory['fish']) | set(inventory['drawings'])
    for key in GAMES.keys() & states.keys():
        package = import_module(f'.{key}', __package__)
        validate = getattr(package, 'validate_state', None)
        if validate:
            reserved = validate(states[key]) or set()
            if occupied.intersection(reserved):
                raise ValueError('A game item has multiple owners.')
            occupied.update(reserved)
