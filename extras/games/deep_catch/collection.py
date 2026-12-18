"""A landed fish counts once, whether sold now or kept for Harbor Town."""


def record(log, fish):
    entry = log.setdefault(fish['species'], {'count': 0, 'largest': 0})
    entry['count'] += 1
    if fish['size'] > entry['largest']:
        entry['largest'] = fish['size']
        return True
    return False


def settle(progress, sell):
    state = progress.games['deep_catch']
    line = state.get('round', {})
    if line.get('phase') != 'caught':
        raise ValueError('No catch awaiting a decision.')
    fish = line['fish']
    key = progress.inventory.catch(**fish)
    if sell:
        progress.inventory.sell(key, progress.wallet)
    del state['round']
    return fish
