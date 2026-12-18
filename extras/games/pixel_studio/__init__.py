"""Pixel Studio, a local 32 by 32 drawing workshop."""
from ..shared.inventory import check_drawing


def validate_state(state):
    if 'draft' in state:
        check_drawing(state['draft'])
    if not isinstance(state.get('project', 'free'), str):
        raise ValueError('Invalid studio project.')
    completed = state.get('completed', {})
    if not isinstance(completed, dict) or any(type(n) is not int or n <= 0 for n in completed.values()):
        raise ValueError('Invalid commission history.')
