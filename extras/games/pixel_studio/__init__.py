"""Pixel Studio, a local 32 by 32 drawing workshop."""
import re

from ..shared.inventory import check_drawing
from ..shared.wallet import amount
from .stamps import MASKS


CUSTOM_LIMIT = 8
BACKGROUND_CHOICES = ('white', 'transparent')


def custom_color(value):
    if not isinstance(value, str) or not re.fullmatch(r'#[0-9a-fA-F]{6}', value):
        raise ValueError('Invalid custom color.')
    return value.upper()


def validate_state(state):
    stamps = state.get('stamps', [])
    if not isinstance(stamps, list) or len(stamps) != len(set(stamps)) or set(stamps) - MASKS.keys():
        raise ValueError('Invalid stamp collection.')
    amount(state.get('last_prompt', 0))
    amount(state.get('prompts', 0))
    if 'draft' in state:
        check_drawing(state['draft'])
    if not isinstance(state.get('project', 'free'), str):
        raise ValueError('Invalid studio project.')
    completed = state.get('completed', {})
    if not isinstance(completed, dict) or any(type(n) is not int or n <= 0 for n in completed.values()):
        raise ValueError('Invalid commission history.')
    if state.get('png_background', 'white') not in BACKGROUND_CHOICES:
        raise ValueError('Invalid PNG background.')
    recent = state.get('custom_colors', [])
    if (not isinstance(recent, list) or len(recent) > CUSTOM_LIMIT
            or len({custom_color(color) for color in recent}) != len(recent)):
        raise ValueError('Invalid custom palette.')
