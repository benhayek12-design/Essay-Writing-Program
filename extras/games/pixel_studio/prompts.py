"""Titles provide ideas. Only coverage, color count and paint counts are scored."""
from .commissions import Colors, Commission, Coverage, Paint


PROMPTS = (
    ('Lighthouse at dawn', 6, 'Sun', 'Sky'),
    ('Shells on the tide', 4, 'Peach', 'Sea'),
    ('Lantern garden', 5, 'Jade', 'Sun'),
    ('Moonlit crossing', 4, 'Snow', 'Navy'),
    ('Coral gardens', 6, 'Coral', 'Foam'),
    ('Winter pier', 3, 'Ice', 'Storm'),
    ('Festival kites', 7, 'Berry', 'Lime'),
)


def day(progress):
    return progress.games.get('deep_catch', {}).get('kit', {}).get('day', 0)


def prompt(progress):
    title, count, first, second = PROMPTS[day(progress) % len(PROMPTS)]
    return Commission('daily', title, (Colors(count), Coverage(10,100), Paint(first,8), Paint(second,8)))
