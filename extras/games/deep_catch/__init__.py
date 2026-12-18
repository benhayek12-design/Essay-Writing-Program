"""Deep Catch save checks, without importing Tk."""
import math

from ..shared.inventory import check_fish
from .tackle_box import validate_kit


LOCATIONS = {'dock': 'Dock', 'reef': 'Reef', 'deep_water': 'Deep water'}
WEATHER = ('clear', 'rain', 'wind', 'fog')


def number(value):
    return type(value) in (float, int) and math.isfinite(value) and value >= 0


def validate_state(state):
    validate_kit(state)
    if not number(state.get('clock', 0)) or state.get('location', 'dock') not in LOCATIONS:
        raise ValueError('Invalid fishing clock or location.')
    log = state.get('log', {})
    if not isinstance(log, dict):
        raise ValueError('Invalid collection.')
    for record in log.values():
        if (not isinstance(record, dict) or type(record.get('count')) is not int or record['count'] < 1
                or not number(record.get('largest')) or record['largest'] == 0):
            raise ValueError('Invalid catch record.')
    if 'round' not in state:
        return
    line = state['round']
    if not isinstance(line, dict) or line.get('phase') not in ('waiting', 'fight', 'caught'):
        raise ValueError('Invalid fishing round.')
    if (any(type(line.get(k, 0)) is not int or line.get(k, 0) < 0 for k in ('saves', 'bonus'))
            or line.get('find') not in (None, 'boot', 'chest', 'bottle')):
        raise ValueError('Invalid fishing rewards.')
    if (type(line.get('spot', 1)) is not int or line.get('spot', 1) not in range(3)
            or type(line.get('new_record', False)) is not bool):
        raise ValueError('Invalid casting spot or record.')
    if line['phase'] == 'waiting':
        if not number(line.get('wait')):
            raise ValueError('Invalid bite time.')
        return
    check_fish(line.get('fish'))
    if line['phase'] == 'caught':
        if line['fish']['species'] not in log:
            raise ValueError('Missing catch record.')
    elif (line.get('rarity') not in ('common', 'uncommon', 'rare', 'legendary')
          or not all(number(line.get(key)) for key in ('tension', 'elapsed', 'reeled'))
          or not 0 < line['tension'] < 100):
        raise ValueError('Invalid line tension or timing.')
