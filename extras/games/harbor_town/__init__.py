"""Validate buildings and report items reserved outside the shared inventory."""
from ..shared.inventory import check_drawing, check_fish, check_id
from ..shared.wallet import amount
from .samples import PRINTS


def validate_state(state):
    if not state:
        return set()
    for field in ('seconds', 'earned', 'carry'):
        amount(state[field])
    venues = state['venues']
    if (state['carry'] >= 600 or not isinstance(venues, dict) or 'stand' not in venues
            or set(venues) - {'stand', 'restaurant', 'aquarium', 'gallery'}):
        raise ValueError('Invalid harbor.')
    samples = state['samples']
    if (not isinstance(samples, dict) or len(set(samples.values())) != len(samples)
            or set(samples.values()) - set(PRINTS)):
        raise ValueError('Invalid sample collection.')
    for key in samples:
        check_id(key)
    placed = set()
    for name, venue in venues.items():
        for field in ('price', 'staff', 'upgrades', 'credit'):
            amount(venue[field])
        if not venue['price'] or not isinstance(venue['items'], dict):
            raise ValueError('Invalid building.')
        for key, item in venue['items'].items():
            check_id(key)
            if key in placed:
                raise ValueError('Duplicate harbor item.')
            (check_drawing if name == 'gallery' else check_fish)(item)
            placed.add(key)
    return placed
