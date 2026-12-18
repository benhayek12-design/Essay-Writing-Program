"""Pixel Studio drawing, scoring, export and recovery checks."""
import json
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import zlib

from extras.games.pixel_studio.canvas_model import Grid, COUNT
from extras.games.pixel_studio.commissions import BRIEFS, BY_KEY, PALETTE, Colors, Coverage, Paint
from extras.games.pixel_studio.png_export import png_bytes
from extras.games.pixel_studio.studio import Studio
from extras.games.shared.save_manager import SaveManager, Progress


SETTINGS = Path(__file__).resolve().parents[2] / 'extras' / 'games' / 'settings.json'
INK = PALETTE['Ink']
SUN = PALETTE['Sun']
WHITE = '#FFFFFF'
ORIGINAL = {
    'Ink': '#16243D', 'Storm': '#556987', 'Mist': '#B7CCDA', 'Snow': '#FFFFFF',
    'Berry': '#A03969', 'Coral': '#FA665C', 'Peach': '#FFA779', 'Sun': '#FFD258',
    'Pine': '#15624D', 'Jade': '#13AA83', 'Lime': '#9ED958', 'Sand': '#FFE3AE',
    'Sea': '#1666AF', 'Sky': '#51B5F4', 'Foam': '#67E2D5', 'Lilac': '#A889E8',
}


def stroke(grid, x, y, color):
    grid.begin(x, y, color)
    grid.end()


class DrawingTests(unittest.TestCase):
    def test_painted_white_is_a_fill_boundary_until_erased(self):
        grid = Grid()
        stroke(grid, 0, 0, WHITE)
        self.assertEqual(len(grid.fill(1, 0, SUN)), COUNT-1)
        self.assertEqual(grid.pixels[0], WHITE)
        stroke(grid, 0, 0, None)
        self.assertIsNone(grid.pixels[0])
        grid.undo()
        self.assertEqual(grid.pixels[0], WHITE)
        grid.redo()
        self.assertIsNone(grid.pixels[0])

    def test_drag_interpolates_and_undoes_as_a_unit(self):
        grid = Grid()
        self.assertEqual(grid.begin(0, 0, INK), [0])
        self.assertEqual(grid.drag(4, 4), [33, 66, 99, 132])
        self.assertEqual(grid.drag(0, 0), [])
        grid.end()
        self.assertEqual(grid.undo(), [0, 33, 66, 99, 132])
        self.assertEqual(grid.pixels, [None] * COUNT)
        self.assertEqual(len(grid.redo()), 5)
        self.assertEqual(grid.pixels[132], INK)

    def test_fill_stops_at_diagonals_and_row_edges(self):
        grid = Grid([INK] * COUNT)
        for index in [30, 31, 32, 61, 64]:
            grid.pixels[index] = None
        self.assertCountEqual(grid.fill(31, 0, SUN), [30, 31])
        self.assertEqual(grid.fill(31, 0, SUN), [])
        self.assertCountEqual(grid.fill(0, 1, SUN), [32, 64])
        self.assertIsNone(grid.pixels[61])

    def test_fill_erase_and_restart(self):
        grid = Grid()
        self.assertEqual(len(grid.fill(0, 0, SUN)), COUNT)
        stroke(grid, 31, 31, None)
        self.assertIsNone(grid.pixels[-1])
        self.assertEqual(grid.undo(), [COUNT - 1])
        self.assertEqual(grid.pixels[-1], SUN)
        self.assertEqual(len(grid.undo()), COUNT)
        self.assertEqual(grid.reset(), [])
        self.assertEqual(grid.redo(), [])

    def test_outside_coords_and_inactive_drag_are_ignored(self):
        grid = Grid()
        self.assertFalse(grid.begin(-1, 0, INK))
        self.assertFalse(grid.drag(1, 2))
        self.assertFalse(grid.fill(32, 0, SUN))
        self.assertFalse(grid.undo())

    def test_undo_and_redo_each_keep_fifty_edits(self):
        grid = Grid()
        for i in range(70):
            stroke(grid, i % 32, i // 32, INK)
        self.assertEqual(len(grid.undo_steps), 50)
        for _ in range(50):
            self.assertTrue(grid.undo())
        self.assertFalse(grid.undo())
        self.assertEqual(grid.pixels.count(INK), 20)
        self.assertEqual(len(grid.redo_steps), 50)
        self.assertEqual(grid.redo_steps.maxlen, 50)
        for _ in range(50):
            self.assertTrue(grid.redo())
        self.assertFalse(grid.redo())
        self.assertEqual(grid.pixels.count(INK), 70)

    def test_only_a_real_change_discards_redo(self):
        grid = Grid()
        stroke(grid, 0, 0, SUN)
        stroke(grid, 1, 0, SUN)
        grid.undo()
        stroke(grid, 0, 0, SUN)
        self.assertEqual(grid.redo(), [1])
        grid.undo()
        stroke(grid, 2, 0, INK)
        self.assertEqual(grid.redo(), [])


def zone_indices(zone):
    for i in range(COUNT):
        y, x = divmod(i, 32)
        if {'anywhere': True, 'in top half': y < 16, 'in bottom half': y >= 16,
                'on left half': x < 16, 'on right half': x >= 16,
                'on outer edge': x in (0, 31) or y in (0, 31)}[zone]:
            yield i


def solution(brief):
    """Construct a valid piece independently of the scoring functions."""
    pixels = [None] * COUNT
    for rule in brief.rules:
        if isinstance(rule, Paint):
            available = [i for i in zone_indices(rule.zone) if not pixels[i]]
            for i in available[:rule.minimum]:
                pixels[i] = PALETTE[rule.name]
    for color in PALETTE.values():
        if color not in pixels:
            pixels[pixels.index(None)] = color
    low = next(rule.low for rule in brief.rules if isinstance(rule, Coverage))
    while (COUNT - pixels.count(None)) * 100 < low * COUNT:
        pixels[pixels.index(None)] = INK
    return pixels


class CommissionTests(unittest.TestCase):
    def setUp(self):
        self.settings = json.loads(SETTINGS.read_text())['pixel_studio']

    def test_all_briefs_have_a_solution_and_explicit_rewards(self):
        self.assertGreaterEqual(len(BRIEFS), 15)
        self.assertEqual(len(BY_KEY), len(BRIEFS))
        self.assertEqual(set(BY_KEY), set(self.settings['rewards']))
        for brief in BRIEFS:
            with self.subTest(brief=brief.key):
                results = brief.evaluate(solution(brief))
                self.assertTrue(all(passed for passed, _, _ in results), results)
                self.assertFalse(any(ok for ok, _, _ in brief.evaluate([None] * COUNT)))
                first = brief.reward(self.settings, {})
                self.assertEqual(first, self.settings['rewards'][brief.key])
                self.assertGreater(first, 0)
                self.assertEqual(brief.reward(self.settings, {brief.key: 1}) * 4, first)

    def test_every_rule_at_its_boundary_and_just_outside(self):
        for brief in BRIEFS:
            for rule in brief.rules:
                with self.subTest(brief=brief.key, rule=rule):
                    if isinstance(rule, Coverage):
                        low = (COUNT * rule.low + 99) // 100
                        high = COUNT * rule.high // 100
                        for n in (low - 1, low, high, min(high + 1, COUNT)):
                            pixels = [SUN] * n + [None] * (COUNT - n)
                            self.assertEqual(rule.check(pixels)[0], low <= n <= high)
                    elif isinstance(rule, Colors):
                        colors = list(PALETTE.values())[:rule.minimum]
                        pixels = colors + [colors[0]] * (COUNT - len(colors))
                        self.assertTrue(rule.check(pixels)[0])
                        pixels[len(colors) - 1] = None
                        self.assertFalse(rule.check(pixels)[0])
                    else:
                        self.assertIsInstance(rule, Paint)
                        indices = list(zone_indices(rule.zone))
                        ink = PALETTE[rule.name]
                        pixels = [ink] * COUNT
                        for i in indices:
                            pixels[i] = None
                        for i in indices[:rule.minimum - 1]:
                            pixels[i] = ink
                        self.assertFalse(rule.check(pixels)[0])
                        pixels[indices[-1]] = ink
                        self.assertTrue(rule.check(pixels)[0])

    def test_white_and_empty_for_every_brief(self):
        for brief in BRIEFS:
            for rule in brief.rules:
                with self.subTest(brief=brief.key, rule=rule):
                    pixels = [None] * COUNT
                    self.assertEqual(rule.check(pixels)[2], 0)
                    if isinstance(rule, Coverage):
                        minimum = (COUNT * rule.low + 99) // 100
                        pixels[:minimum] = [WHITE] * minimum
                        self.assertTrue(rule.check(pixels)[0])
                        self.assertEqual(rule.check(pixels)[2], minimum)
                        pixels[0] = None
                        self.assertFalse(rule.check(pixels)[0])
                    elif isinstance(rule, Colors):
                        others = list(PALETTE.values())[16:16 + rule.minimum - 1]
                        pixels[:len(others)] = others
                        self.assertFalse(rule.check(pixels)[0])
                        pixels[-1] = WHITE
                        self.assertTrue(rule.check(pixels)[0])
                        self.assertEqual(rule.check(pixels)[2], rule.minimum)
                    else:
                        for i in list(zone_indices(rule.zone))[:rule.minimum]:
                            pixels[i] = WHITE
                        passed, _, count = rule.check(pixels)
                        self.assertEqual(passed, rule.name == 'Snow')
                        self.assertEqual(count, rule.minimum if passed else 0)

    def test_same_rgb_from_picker_counts_as_one_named_color(self):
        pixels = [SUN.lower(), SUN, '#13aa83', PALETTE['Jade']] + [None] * (COUNT-4)
        self.assertEqual(Colors(2).check(pixels)[2], 2)
        self.assertTrue(Paint('Sun', 2).check(pixels)[0])
        self.assertFalse(Paint('Sun', 3).check(pixels)[0])

    def test_custom_rates_and_rewards(self):
        brief = BRIEFS[0]
        self.settings.update(first_percent=80, repeat_percent=10)
        self.settings['rewards'][brief.key] = 100
        self.assertEqual(brief.reward(self.settings, {}), 80)
        self.assertEqual(brief.reward(self.settings, {brief.key: 2}), 10)


class ExportTests(unittest.TestCase):
    def test_exact_png_blocks_both_backgrounds_and_checksums(self):
        pixels = (([None, WHITE, '#aa1056'] + list(PALETTE.values())) * 32)[:COUNT]
        original = pixels.copy()
        self.assertEqual(png_bytes(pixels), png_bytes(pixels, 'white'))
        for background, blank in [('white', b'\xff'*4), ('transparent', bytes(4))]:
            with self.subTest(background=background):
                self.check_blocks(png_bytes(pixels, background), original, blank)
                self.assertEqual(pixels, original)
        with self.assertRaises(ValueError):
            png_bytes(pixels, 'gray')

    def check_blocks(self, raw, pixels, blank):
        self.assertEqual(raw[:8], b'\x89PNG\r\n\x1a\n')
        offset = 8
        chunks = {}
        while offset < len(raw):
            length, name = struct.unpack_from('>I4s', raw, offset)
            data = raw[offset + 8:offset + 8 + length]
            crc, = struct.unpack_from('>I', raw, offset + 8 + length)
            self.assertEqual(crc, zlib.crc32(name + data))
            chunks[name] = data
            offset += 12 + length
        self.assertEqual(offset, len(raw))
        self.assertEqual(list(chunks), [b'IHDR', b'IDAT', b'IEND'])
        self.assertEqual(struct.unpack('>IIBBBBB', chunks[b'IHDR']), (512, 512, 8, 6, 0, 0, 0))
        rows = zlib.decompress(chunks[b'IDAT'])
        self.assertEqual(len(rows), 512 * 2049)
        for y in range(512):
            row = rows[y * 2049:(y + 1) * 2049]
            self.assertEqual(row[0], 0)
            for x in range(32):
                color = pixels[(y // 16) * 32 + x]
                expected = bytes.fromhex(color[1:] + 'ff') if color else blank
                self.assertEqual(row[1 + x * 64:1 + (x + 1) * 64], expected * 16)

    def test_reject_invalid_grid(self):
        for bad in ([], ['not a color'] * COUNT):
            with self.assertRaises(ValueError):
                png_bytes(bad)


class StudioTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.storage = SaveManager(self.folder)
        self.settings = json.loads(SETTINGS.read_text())['pixel_studio']
        self.studio = Studio(Progress(10), self.settings)

    def reopen(self):
        progress, warning = SaveManager(self.folder).load()
        self.assertFalse(warning)
        return Studio(progress, self.settings)

    def test_pre_update_draft_and_finished_drawing_preserve_rgb(self):
        self.assertEqual(len(PALETTE), 32)
        self.assertEqual(len(set(PALETTE.values())), 32)
        self.assertEqual({key: PALETTE[key] for key in ORIGINAL}, ORIGINAL)
        key = '12' * 16
        # Version 1 save with no custom colors or background preferences.
        pixels = (list(ORIGINAL.values()) + [None] * 16) * 32
        data = dict(version=1, coins=27, inventory=dict(fish={}, drawings={key: pixels}),
                    games=dict(pixel_studio=dict(project='moon', draft=pixels[::-1],
                                                 completed={'shell': 1})))
        self.storage.primary.write_text(json.dumps(data))
        studio = self.reopen()
        self.assertEqual(studio.grid.pixels, pixels[::-1])
        self.assertEqual(studio.progress.inventory.available('drawings')[key], pixels)
        self.assertEqual(studio.completed, {'shell': 1})
        self.assertEqual(studio.png_background, 'white')
        self.assertEqual(studio.custom_colors, [])
        studio.remember()
        self.storage.save(studio.progress)
        self.assertEqual(self.reopen().progress.snapshot(), data)

    def test_last_eight_custom_colors_and_background_across_publish_and_reload(self):
        studio = self.studio
        colors = [f'#ab00{i:02x}' for i in range(10)]
        for color in colors:
            studio.remember_color(color)
        self.assertEqual(studio.custom_colors, [c.upper() for c in colors[-8:][::-1]])
        newest = studio.remember_color(colors[3].upper())
        self.assertEqual(len(studio.custom_colors), 8)
        self.assertEqual(studio.custom_colors[:2], [newest, '#AB0009'])
        studio.png_background = 'transparent'
        stroke(studio.grid, 0, 0, newest)
        stroke(studio.grid, 1, 0, WHITE)
        key, _, _ = studio.finish(self.storage)
        image = self.folder / 'drawings' / f'{key}.png'
        self.assertEqual(image.read_bytes(), png_bytes(studio.grid.pixels, 'transparent'))
        loaded = self.reopen()
        self.assertEqual(loaded.png_background, 'transparent')
        self.assertEqual(loaded.custom_colors, studio.custom_colors)
        self.assertEqual(loaded.grid.pixels[:3], [newest, WHITE, None])
        loaded.png_background = 'white'
        loaded.remember_color('#aaff00')
        loaded.remember()
        self.storage.save(loaded.progress)
        self.assertEqual(self.reopen().custom_colors[0], '#AAFF00')
        self.assertEqual(self.reopen().png_background, 'white')
        self.assertEqual(image.read_bytes(), png_bytes(studio.grid.pixels, 'transparent'))

    def test_configured_png_default_and_invalid_choices(self):
        self.assertEqual(self.settings['png_background'], 'white')
        configured = Studio(Progress(), dict(self.settings, png_background='transparent'))
        self.assertEqual(configured.png_background, 'transparent')
        with self.assertRaises(ValueError):
            configured.png_background = 'gray'
        for value in (None, [], '#aabbcg', '123456', '#1234'):
            with self.assertRaises(ValueError):
                configured.remember_color(value)
        self.assertFalse(configured.custom_colors)

    def test_free_draw_pair_inventory_and_draft(self):
        pixels = solution(BRIEFS[0])
        self.studio.grid.reset(pixels)
        key, paid, changed = self.studio.finish(self.storage)
        self.assertEqual((paid, changed), (0, []))
        files = self.folder / 'drawings'
        self.assertEqual(json.loads((files / f'{key}.json').read_text())['pixels'], pixels)
        self.assertEqual((files / f'{key}.png').read_bytes(), png_bytes(pixels))
        self.studio.grid.reset()
        reloaded = self.reopen()
        self.assertEqual(reloaded.progress.wallet.coins, 10)
        self.assertEqual(reloaded.grid.pixels, pixels)
        self.assertEqual(reloaded.progress.inventory.snapshot()['drawings'][key], pixels)

    def test_every_commission_pays_once_then_quarter_even_after_reopening(self):
        coins = 10
        for brief in BRIEFS:
            pixels = solution(brief)
            for count in range(3):
                with self.subTest(brief=brief.key, count=count):
                    self.studio.project = brief.key
                    self.studio.grid.reset(pixels)
                    key, paid, changed = self.studio.finish(self.storage)
                    expected = self.settings['rewards'][brief.key] // (1 if count == 0 else 4)
                    coins += expected
                    self.assertEqual(paid, expected)
                    self.assertEqual(len(changed), COUNT - pixels.count(None))
                    self.assertFalse(self.studio.grid.undo())
                    with self.assertRaises(ValueError):
                        self.studio.finish(self.storage)
                    self.studio = self.reopen()
                    self.assertEqual(self.studio.project, brief.key)
                    self.assertEqual(self.studio.progress.wallet.coins, coins)
                    self.assertEqual(self.studio.completed[brief.key], count + 1)
                    self.assertEqual(self.studio.progress.inventory.snapshot()['drawings'][key], pixels)

    def test_invalid_submission_has_no_side_effects(self):
        self.studio.project = 'beacon'
        self.studio.grid.fill(0, 0, SUN)
        with self.assertRaises(ValueError):
            self.studio.finish(self.storage)
        self.assertEqual(self.studio.progress.wallet.coins, 10)
        self.assertEqual(self.studio.completed, {})
        self.assertFalse(list(self.folder.iterdir()))

    def test_failed_save_can_retry_without_double_pay(self):
        self.studio.project = 'beacon'
        pixels = solution(BRIEFS[0])
        self.studio.grid.reset(pixels)
        with patch.object(self.storage, 'save', side_effect=OSError('disk full')), self.assertRaises(OSError):
            self.studio.finish(self.storage)
        self.assertEqual(self.studio.grid.pixels, pixels)
        self.assertEqual(self.studio.progress.wallet.coins, 10)
        self.assertFalse(self.studio.completed)
        self.assertFalse(self.studio.progress.inventory.snapshot()['drawings'])
        self.assertEqual(list((self.folder / 'drawings').iterdir()), [])
        self.assertEqual(self.studio.finish(self.storage)[1], 40)
        self.assertEqual(self.reopen().progress.wallet.coins, 50)

    def test_leave_recovers_unfinished_draft_without_publishing(self):
        self.studio.project = 'moon'
        self.studio.grid.begin(3, 1, SUN)
        self.studio.remember()
        self.storage.save(self.studio.progress)
        studio = self.reopen()
        self.assertEqual(studio.project, 'moon')
        self.assertEqual(studio.grid.pixels[35], SUN)
        self.assertFalse((self.folder / 'drawings').exists())

    def test_bad_draft_or_completion_count_uses_backup(self):
        self.studio.grid.begin(0, 0, SUN)
        self.studio.remember()
        self.storage.save(self.studio.progress)
        for invalid in ({'draft': [None]}, {'completed': {'beacon': -1}}, {'project': []},
                        {'custom_colors': [None]}, {'custom_colors': ['#gg23ab']},
                        {'custom_colors': ['#abcdef', '#ABCDEF']}, {'png_background': 'yellow'},
                        {'custom_colors': [f'#{i:06x}' for i in range(9)]}):
            data = self.studio.progress.snapshot()
            data['games'] = {'pixel_studio': invalid}
            self.storage.primary.write_text(json.dumps(data))
            progress, warning = self.storage.load()
            self.assertIn('backup', warning)
            self.assertEqual(Studio(progress, self.settings).grid.pixels[0], SUN)

    def test_first_failed_primary_cannot_pay_via_backup(self):
        self.studio.project = 'beacon'
        self.studio.grid.reset(solution(BRIEFS[0]))
        replace = os.replace

        def interrupt(source, destination):
            if destination == self.storage.primary:
                raise OSError('Failed first save')
            replace(source, destination)

        with patch.object(os, 'replace', interrupt), self.assertRaises(OSError):
            self.studio.finish(self.storage)
        recovered, _ = self.storage.load(10)
        self.assertEqual(recovered.wallet.coins, 10)
        self.assertEqual(list((self.folder / 'drawings').iterdir()), [])
