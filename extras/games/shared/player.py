"""Shared experience and achievements derived from permanent game records."""
from bisect import bisect_right
from functools import lru_cache

from .wallet import amount


GAMES = ('pixel_studio', 'deep_catch', 'harbor_town')
ACHIEVEMENTS = {
    'pixel_studio': (
        ('print', 'Fresh ink', 'Save an original drawing'),
        ('portfolio', 'Portfolio', 'Save five originals'),
        ('client', 'First client', 'Finish a commission'),
        ('master', 'Full catalog', 'Complete all 15 commissions'),
        ('sunrise', 'Morning light', 'Submit a daily prompt'),
        ('mark', 'Make a mark', 'Use your first stamp'),
        ('set', 'Stamp collector', 'Use all ten stamps'),
        ('trim', 'Finishing touch', 'Frame a drawing'),
        ('craft', 'Master framer', 'Collect all three frames'),
        ('curator', 'Opening night', 'Open a five-piece exhibition'),
    ),
    'deep_catch': (
        ('bite', 'First bite', 'Land your first fish'),
        ('angler', 'Steady hand', 'Land ten fish'),
        ('shoal', 'School of fish', 'Find ten species'),
        ('waters', 'All waters', 'Find all 20 species'),
        ('legend', 'Tall tales', 'Catch both legendary fish'),
        ('note', 'Post at sea', 'Find a message bottle'),
        ('keeper', 'The keeper', 'Collect all ten notes'),
        ('salvage', 'Beachcomber', 'Find all three treasures'),
        ('bait', 'Bait box', 'Own all four baits'),
        ('rod', 'Master angler', 'Fit every rod upgrade'),
    ),
    'harbor_town': (
        ('gallery', 'Art district', 'Open the gallery'),
        ('restaurant', 'Table for two', 'Open the restaurant'),
        ('aquarium', 'Under glass', 'Open the aquarium'),
        ('district', 'Waterfront', 'Open all four buildings'),
        ('hire', 'Helping hand', 'Hire a worker'),
        ('crew', 'All hands', 'Hire all eight workers'),
        ('build', 'Fully fitted', 'Buy all eight upgrades'),
        ('square', 'Town square', 'Place all four decorations'),
        ('wall', 'Full house', 'Display five originals together'),
        ('order', 'Special delivery', 'Complete a town order'),
    ),
}
TITLES = {key: title for rows in ACHIEVEMENTS.values() for key, title, _ in rows}


def validate_player(player):
    if not isinstance(player, dict) or not isinstance(player['credits'], dict):
        raise ValueError('Invalid player progress.')
    amount(player['xp'])
    for count in player['credits'].values():
        amount(count)
    awards = player['badges']
    if (not isinstance(awards, list) or set(awards) - TITLES.keys()
            or len(set(awards)) != len(awards)):
        raise ValueError('Invalid achievements.')


@lru_cache(maxsize=8)
def thresholds(first, growth):
    """Total XP at each level, rounding each cost once without compounding rounding errors."""
    totals = [0]
    for step in range(49):
        cost = round(first * (1 + growth / 100) ** step)
        totals.append(totals[-1] + cost)
    return tuple(totals)


def level_progress(player, rules):
    """Derive the level and progress bar from lifetime XP, including older saves."""
    totals = thresholds(rules['xp_per_level'], rules['xp_growth_percent'])
    xp = player['xp']
    current = bisect_right(totals, xp)
    if current == len(totals):
        return current, 1.0
    start = totals[current-1]
    return current, (xp - start) / (totals[current] - start)


def level(player, rules):
    return level_progress(player, rules)[0]


def update(progress, rules):
    """Credit only newly recorded actions, including on the first pre-profile load."""
    games = progress.games
    player = games.setdefault('player', dict(xp=0, credits={}, badges=[]))
    studio = games.get('pixel_studio', {})
    fishing = games.get('deep_catch', {})
    town = games.get('harbor_town', {})
    venues = town.get('venues', {})
    paintings = venues.get('gallery', {}).get('items', {})
    samples = town.get('samples', {})
    hanging = sum(uid not in samples for uid in paintings)
    originals = max(0, progress.inventory.drawing_count + len(paintings) - len(samples))
    client = studio.get('completed', {})
    stamps = studio.get('stamps', [])
    frames = town.get('frame_book', [])
    kit = fishing.get('kit', {})
    finds = kit.get('finds', {})
    log = fishing.get('log', {})
    catches = sum(row['count'] for row in log.values())
    staff = sum(row['staff'] for row in venues.values())
    builds = sum(row['upgrades'] for row in venues.values())
    decorations = town.get('decor', {})
    board = town.get('board', {})
    orders = board.get('delivered', 0)
    if 'delivered' not in board:
        orders = len(board.get('licensed', [])) + sum(k in ('local','reef','dock','deep')
                                                     for k in board.get('filled', []))
    investments = max(0, len(venues)-1) + staff + builds + len(decorations)
    for game, total in zip(GAMES, (originals, catches, investments + orders)):
        previous = player['credits'].get(game, 0)
        if total > previous:
            player['xp'] += (total-previous) * rules['xp_per_action']
            player['credits'][game] = total

    checks = {
        'print': originals, 'portfolio': originals >= 5, 'client': client, 'master': len(client) >= 15,
        'sunrise': studio.get('prompts'), 'mark': stamps, 'set': len(stamps) >= 10,
        'trim': frames, 'craft': len(frames) >= 3, 'curator': town.get('shows'),
        'bite': catches, 'angler': catches >= 10, 'shoal': len(log) >= 10, 'waters': len(log) >= 20,
        'legend': 'Sunken Opal' in log and 'Abyss Monarch' in log,
        'note': finds.get('bottle'), 'keeper': finds.get('bottle', 0) >= 10,
        'salvage': all(finds.get(k) for k in ('boot','chest','bottle')),
        'bait': len(kit.get('bait', [])) >= 4, 'rod': len(kit.get('rod', [])) >= 3,
        'gallery': 'gallery' in venues, 'restaurant': 'restaurant' in venues,
        'aquarium': 'aquarium' in venues, 'district': len(venues) == 4, 'hire': staff,
        'crew': staff >= 8, 'build': builds >= 8, 'square': len(decorations) >= 4,
        'wall': hanging >= 5, 'order': orders,
    }
    unlocked = [key for key in TITLES if checks[key] and key not in player['badges']]
    player['badges'].extend(unlocked)
    return unlocked
