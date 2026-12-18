import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from extras.games.shared.save_manager import Progress, SaveManager


class SaveTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.storage = SaveManager(self.directory)

    def test_first_run_and_round_trip(self):
        progress, warning = self.storage.load(4)
        self.assertFalse(warning)
        progress.inventory.catch('Example', 3, 2)
        progress.inventory.finish_drawing(['#ffff00'] * 1024)
        progress.games['test_game'] = {'round': 7}
        self.storage.save(progress)
        self.assertEqual(self.storage.primary.read_bytes(), self.storage.backup.read_bytes())
        reloaded, warning = SaveManager(self.directory).load()
        self.assertFalse(warning)
        self.assertEqual(reloaded.snapshot(), progress.snapshot())
        self.assertEqual(reloaded.snapshot()['version'], 1)

    def test_missing_or_corrupt_primary_preserves_valid_backup(self):
        progress = Progress(4)
        self.storage.save(progress)
        progress.wallet.earn(3)
        self.storage.save(progress)
        self.storage.save(progress)
        self.storage.primary.unlink()
        saved, warning = self.storage.load()
        self.assertIn('backup', warning)
        self.assertEqual(saved.wallet.coins, 4)
        self.storage.primary.write_bytes(b'not json')
        saved, warning = self.storage.load()
        self.assertEqual(saved.wallet.coins, 4)
        self.storage.save(saved)
        self.assertEqual(self.storage.primary.read_bytes(), self.storage.backup.read_bytes())

    def test_two_broken_files_start_fresh_and_warn(self):
        self.storage.primary.write_bytes(b'\xff')
        self.storage.backup.write_bytes(b'{}')
        progress, warning = self.storage.load()
        self.assertIn('Starting fresh', warning)
        self.assertEqual(progress.wallet.coins, 0)

    def test_unchanged_progress_repairs_a_missing_or_corrupt_backup(self):
        progress = Progress(9)
        self.storage.save(progress)
        self.storage.backup.unlink()
        self.storage.save(progress)
        self.assertEqual(self.storage.primary.read_bytes(), self.storage.backup.read_bytes())
        self.storage.backup.write_bytes(b'{}')
        self.storage.save(progress)
        self.assertEqual(self.storage.primary.read_bytes(), self.storage.backup.read_bytes())

    def test_invalid_data_is_rejected(self):
        for invalid in (dict(version=True), dict(version=2), dict(coins=-5), dict(coins=1.1),
                        dict(games=[]), dict(inventory={'fish': {'../bad': {}}, 'drawings': {}})):
            with self.assertRaises(ValueError):
                Progress.decode(json.dumps(Progress().snapshot() | invalid))

    def test_replace_failure_leaves_previous_save_and_no_temp_files(self):
        progress = Progress(8)
        self.storage.save(progress)
        progress.wallet.spend(2)
        replace = os.replace

        def interrupted(source, destination):
            if destination == self.storage.primary:
                raise OSError('Simulated interruption')
            replace(source, destination)

        with patch.object(os, 'replace', interrupted), self.assertRaises(OSError):
            self.storage.save(progress)
        self.assertEqual(self.storage.load()[0].wallet.coins, 8)
        self.assertCountEqual(self.directory.iterdir(), [self.storage.primary, self.storage.backup])
