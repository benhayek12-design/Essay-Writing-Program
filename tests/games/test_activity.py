"""Check every Word activity signal without touching an Office document."""
from pathlib import Path
from queue import Queue
import sys
import unittest
from unittest.mock import Mock, call, patch

import Essay_Writer_V19 as writer


class ActivityTests(unittest.TestCase):
    def setUp(self):
        app = self.app = Mock()
        app.running = app.preview_pending = app.word_exporting = app.word_lab = False
        app.close_when_done = app.lab_running = False
        app.events = Queue()
        app.controls = []
        app.collect.return_value = ({'title': 'Sample'}, [], '')
        app.report_word_activity.side_effect = lambda: writer.EssayWriter.report_word_activity(app)
        self.report = app.game_window.report

    def test_live_sittings_and_additions_use_same_running_flag(self):
        writer.EssayWriter.set_running(self.app, True)
        writer.EssayWriter.set_running(self.app, False)
        self.assertEqual(self.report.call_args_list, [call(True), call(False)])

    def test_instant_export_reports_even_on_failure(self):
        def fail(*args):
            self.report.assert_called_once_with(True)
            raise OSError('Simulated export failure')

        with patch.object(writer, 'export_document', side_effect=fail), patch.object(writer.messagebox, 'showerror'):
            writer.EssayWriter.instant(self.app)
        self.assertEqual(self.report.call_args_list, [call(True), call(False)])

    def test_preview_overlap_and_completion(self):
        with patch.object(writer.threading, 'Thread'), patch.object(writer.messagebox, 'showerror'):
            writer.EssayWriter.preview(self.app)
            writer.EssayWriter.set_running(self.app, True)
            writer.EssayWriter.set_running(self.app, False)
            self.app.events.put(('preview_error', 'Simulated failure'))
            writer.EssayWriter.poll(self.app)
        self.assertEqual(self.report.call_args_list, [call(True)] * 3 + [call(False)])
        self.app.root.after.assert_called_once_with(150, self.app.poll)

    def test_experiment_distinguishes_word_from_powerpoint(self):
        self.app.lab_duration.get.return_value = '5 minutes'
        modules = {'pythoncom': Mock(), 'win32com': Mock(), 'win32com.client': Mock()}
        with patch.dict(sys.modules, modules), patch.object(writer.threading, 'Thread'):
            for suffix in ('.docx', '.pptx'):
                writer.EssayWriter.start_lab(self.app, 'sample' + suffix)
                writer.EssayWriter.finish_lab(self.app)
        self.assertEqual(self.report.call_args_list, [call(True), call(False), call(False), call(False)])

    @unittest.skipUnless(writer.os.name == 'nt', 'Windows diagnostics')
    def test_open_in_word(self):
        self.app.diagnostics_path = Path('example.docx')
        client = Mock()
        document = Mock(FullName='example.docx')
        client.Dispatch.return_value.Documents = [document]
        with (patch.dict(sys.modules, {'win32com': Mock(), 'win32com.client': client}),
              patch.object(writer.messagebox, 'showerror') as error):
            writer.EssayWriter.open_diagnostics_in_word(self.app)
        error.assert_not_called()
        document.Activate.assert_called_once()
        self.assertEqual(self.report.call_args_list, [call(True), call(False)])
