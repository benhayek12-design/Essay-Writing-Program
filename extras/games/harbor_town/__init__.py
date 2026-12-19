"""Validate buildings and report items reserved outside the shared inventory."""
from ..pixel_studio.gallery import validate_gallery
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
    validate_gallery(state)
    validate_business(state)
    return placed


def validate_business(state):
    # Old saves predate the ledger, events and order board.
    for key in ('ledger', 'history', 'events', 'board', 'decor', 'active', 'unpaid'):
        if key not in state:
            continue
        if key == 'active':
            amount(state[key])
        elif key == 'unpaid':
            if type(state[key]) is not bool:
                raise ValueError('Invalid payroll.')
        elif not isinstance(state[key], list if key == 'history' else dict):
            raise ValueError('Invalid town data.')
    for venue in state['venues'].values():
        if amount(venue.get('fraction', 0)) >= 1000000 or amount(venue.get('carry', 0)) >= 600:
            raise ValueError('Invalid sales remainder.')
    history = state.get('history', [])
    if len(history) > 7:
        raise ValueError('Too many days.')
    for page in history + ([state['ledger']] if 'ledger' in state else []):
        if not isinstance(page, dict) or not isinstance(page['revenue'], dict):
            raise ValueError('Invalid ledger.')
        for key in ('day', 'wages', 'costs', 'orders'):
            amount(page[key])
        for key, value in page['revenue'].items():
            if key not in state['venues']:
                raise ValueError('Unknown revenue.')
            amount(value)
    decor = state.get('decor', {})
    if (set(decor) - {'bench', 'lamp', 'flowers', 'fountain'}
            or len(set(decor.values())) != len(decor) or any(amount(i) >= 4 for i in decor.values())):
        raise ValueError('Invalid plaza.')
    if 'events' in state:
        event = state['events']
        if (event['active'] not in (None, 'boat', 'storm', 'festival', 'critic')
                or not amount(event['remaining']) or type(event['rating']) is not int
                or type(event['review']) is not int):
            raise ValueError('Invalid event.')
        amount(event['seed'])
    if 'board' in state:
        board = state['board']
        amount(board['cycle'])
        amount(board.get('delivered', 0))
        if (not amount(board['remaining']) or not isinstance(board['filled'], list)
                or set(board['filled']) - {'local', 'blue', 'reef', 'gold', 'green', 'dock', 'deep'}
                or not isinstance(board['licensed'], list)
                or len(board['licensed']) != len(set(board['licensed']))):
            raise ValueError('Invalid order.')
        for uid in board['licensed']:
            check_id(uid)
