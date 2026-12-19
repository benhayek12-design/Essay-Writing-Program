"""Check WAV data, playback flags and silent fallback without changing desktop audio."""
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import wave

from extras.games.shared.save_manager import Progress, SaveManager
from extras.games.shared.sound import RATE, Sounds


SETTINGS = json.loads((Path(__file__).resolve().parents[2] / 'extras/games/settings.json').read_text())


class SoundTests(unittest.TestCase):
    def setUp(self):
        self.progress = Progress()
        self.sound = Sounds(self.progress, SETTINGS['sound'])
        self.api = SimpleNamespace(PlaySound=Mock(), SND_ASYNC=1, SND_FILENAME=2, SND_NODEFAULT=4)
        player = patch.dict(sys.modules, winsound=self.api)
        player.start()
        self.addCleanup(player.stop)
        self.addCleanup(self.sound.close)

    def test_muted_by_default_and_both_choices_survive_reloading(self):
        self.assertTrue(self.sound.muted)
        self.sound.play('waves', 0)
        self.api.PlaySound.assert_not_called()
        self.assertIsNone(self.sound.folder)
        with tempfile.TemporaryDirectory() as folder:
            storage = SaveManager(Path(folder))
            for muted in (False, True):
                self.sound.toggle()
                storage.save(self.progress)
                saved, warning = storage.load()
                self.assertFalse(warning)
                self.assertIs(Sounds(saved, SETTINGS['sound']).muted, muted)

    def test_distinct_async_wavs_mute_stops_and_close_removes_files(self):
        self.sound.toggle()
        files = {}
        for index, cue in enumerate(('splash', 'bite', 'reel', 'snap', 'waves', 'crowd', 'alert', 'register', 'unlock')):
            self.sound.play(cue, index * 3)
            path, flags = self.api.PlaySound.call_args.args
            self.assertEqual(flags, 7)
            self.assertEqual(Path(path).stem, cue)
            with wave.open(path, 'rb') as wav:
                self.assertEqual((wav.getnchannels(), wav.getsampwidth(), wav.getframerate()), (1, 2, RATE))
                expected = round(SETTINGS['sound']['duration_seconds'][cue] * RATE)
                self.assertEqual(wav.getnframes(), expected)
                samples = wav.readframes(expected)
                self.assertTrue(any(samples))
                files[path] = samples
        self.assertEqual(len(set(files.values())), 9)
        self.sound.toggle()
        self.api.PlaySound.assert_called_with(None, 0)
        self.sound.play('snap', 99)
        self.api.PlaySound.assert_called_with(None, 0)
        self.sound.close()
        self.assertFalse(any(Path(path).exists() for path in files))

    def test_clicks_do_not_cut_off_the_bite(self):
        self.sound.toggle()
        self.sound.play('bite', 0)
        self.sound.play('reel', 0.1)
        self.assertEqual(self.api.PlaySound.call_count, 1)
        self.sound.play('snap', 0.2)
        self.assertEqual(self.api.PlaySound.call_count, 2)

    def test_player_failure_disables_playback_without_losing_progress(self):
        self.api.PlaySound.side_effect = RuntimeError('No working audio device')
        self.progress.wallet.earn(20)
        self.sound.toggle()
        self.sound.play('bite', 1)
        self.sound.play('snap', 2)
        self.assertTrue(self.sound.failed)
        self.assertEqual(self.api.PlaySound.call_count, 1)
        self.sound.toggle()
        self.assertEqual(self.progress.wallet.coins, 20)

    def test_no_driver_or_unwritable_audio_folder_is_safe(self):
        for failure in (patch.dict(sys.modules, winsound=None),
                        patch('extras.games.shared.sound.TemporaryDirectory', side_effect=OSError)):
            sound = Sounds(Progress(), SETTINGS['sound'])
            with failure:
                sound.toggle()
                sound.play('splash', 0)
                self.assertTrue(sound.failed)
                sound.close()
