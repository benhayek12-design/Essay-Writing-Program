"""PowerPoint experiment checks using disposable presentation packages."""

import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from queue import Queue
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import Essay_Writer_V19 as writer


def presentation(path, text='Sample title', notes='Speaker notes', minutes=7):
    office = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
    p = 'http://schemas.openxmlformats.org/presentationml/2006/main'
    a = 'http://schemas.openxmlformats.org/drawingml/2006/main'

    def rels(*entries):
        items = ''.join(f'<Relationship Id="{key}" Type="{office}/{kind}" Target="{target}"/>'
                        for key, kind, target in entries)
        return f'<Relationships xmlns="{writer.PACKAGE_RELS[1:-1]}">{items}</Relationships>'

    with zipfile.ZipFile(path, 'w') as z:
        z.writestr('[Content_Types].xml', f'<Types xmlns="{writer.PACKAGE_TYPES[1:-1]}">'
                   '<Default Extension="xml" ContentType="application/xml"/>'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Override PartName="/ppt/presentation.xml" '
                   'ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>'
                   '</Types>')
        z.writestr('_rels/.rels', rels(('r1', 'officeDocument', 'ppt/presentation.xml'),
                                        ('r2', 'extended-properties', 'docProps/app.xml')))
        z.writestr('docProps/app.xml', f'<Properties><TotalTime>{minutes}</TotalTime></Properties>')
        z.writestr('ppt/presentation.xml', f'<p:presentation xmlns:p="{p}" xmlns:r="{office}">'
                   '<p:sldIdLst><p:sldId id="256" r:id="r1"/></p:sldIdLst></p:presentation>')
        z.writestr('ppt/_rels/presentation.xml.rels', rels(('r1', 'slide', 'slides/slide1.xml')))
        z.writestr('ppt/slides/slide1.xml', f'<p:sld xmlns:p="{p}" xmlns:a="{a}"><a:p><a:r>'
                   f'<a:t>{text}</a:t></a:r></a:p></p:sld>')
        z.writestr('ppt/slides/_rels/slide1.xml.rels', rels(('r1', 'notesSlide', '../notesSlides/notesSlide1.xml')))
        z.writestr('ppt/notesSlides/notesSlide1.xml', f'<p:notes xmlns:p="{p}" xmlns:a="{a}">'
                   f'<a:p><a:r><a:t>{notes}</a:t></a:r></a:p></p:notes>')


class PowerPointExperimentTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / 'original.pptx'
        presentation(self.path)

    def experiment(self, edit):
        events = Queue()
        with (patch.object(writer, 'APP_DIR', self.root / 'state'),
              patch.object(writer, 'edit_powerpoint_copy', side_effect=edit)):
            writer.run_powerpoint_experiment(300, Event(), events, self.path)
        return list(events.queue)[-1]

    def test_reports_observed_values_after_save(self):
        def edit(path, *_args):
            self.assertNotEqual(path, self.path)
            self.assertEqual(path.read_bytes(), self.path.read_bytes())
            presentation(path, minutes=8)
            return 2, 35

        kind, report, output, _ = self.experiment(edit)
        self.assertEqual(kind, 'lab_done')
        self.assertRegex(report, r'Editing time \(minutes\)\s+7\s+8')
        self.assertEqual(writer.inspect_pptx_metadata(output)['editing_minutes'], '8')
        if os.name == 'nt':
            self.assertEqual(Path(output), self.path)
        self.assertFalse(list(self.root.glob('ppt-experiment-*')))

    def test_changed_notes_prevent_publication(self):
        original = self.path.read_bytes()
        def edit(path, *_args):
            presentation(path, notes='Different notes')
            return 1, 30
        kind, reason = self.experiment(edit)
        self.assertEqual(kind, 'lab_error')
        self.assertIn('speaker notes changed', reason)
        self.assertEqual(self.path.read_bytes(), original)

    def test_concurrent_change_is_preserved(self):
        def edit(path, *_args):
            presentation(self.path, text='User edit')
            presentation(path, minutes=9)
            return 2, 60
        kind, report, output, _ = self.experiment(edit)
        self.assertEqual(kind, 'lab_done')
        self.assertNotEqual(Path(output), self.path)
        self.assertIn('recovery', report.lower())
        self.assertEqual(writer.inspect_pptx_metadata(self.path)['slides'][0][1], ('User edit',))

    def test_stop_finishes_native_cycle_and_closes_only_experiment_deck(self):
        app, com, stop = Mock(), Mock(), Event()
        deck = app.Presentations.Open.return_value
        deck.ReadOnly = False
        deck.Slides.Count = 1
        deck.Slides.AddSlide.return_value.Delete.side_effect = stop.set
        modules = {'pythoncom': com, 'win32com': Mock(),
                   'win32com.client': SimpleNamespace(DispatchEx=Mock(return_value=app))}
        with patch.dict(sys.modules, modules):
            count, elapsed = writer.edit_powerpoint_copy(self.path, 300, stop, Queue())
        self.assertEqual(count, 1)
        self.assertLess(elapsed, 5)
        deck.Save.assert_called_once()
        deck.Close.assert_called_once()
        app.Quit.assert_not_called()
        com.CoUninitialize.assert_called_once()

    def test_file_selection_routes_to_the_native_worker(self):
        for suffix, worker in (('.PPTX', writer.run_powerpoint_experiment), ('.docx', writer.run_original_word_experiment)):
            with self.subTest(suffix=suffix):
                ui = Mock()
                ui.running = ui.lab_running = False
                ui.lab_duration.get.return_value = '5 minutes'
                ui.start_lab.side_effect = lambda path: writer.EssayWriter.start_lab(ui, path)
                selected = str(self.path.with_suffix(suffix))
                with (patch.object(writer.filedialog, 'askopenfilename', return_value=selected),
                      patch.object(writer.messagebox, 'askyesno', return_value=True),
                      patch.object(writer, 'inspect_docx_metadata') as inspect_word,
                      patch.dict(sys.modules, {'pythoncom': Mock(), 'win32com': Mock(), 'win32com.client': Mock()}),
                      patch.object(writer.threading, 'Thread') as thread):
                    writer.EssayWriter.run_lab_from_copy(ui)
                self.assertIs(thread.call_args.kwargs['target'], worker)
                self.assertEqual(thread.call_args.kwargs['args'], (300, ui.lab_stop, ui.events, selected))
                self.assertEqual(inspect_word.called, suffix == '.docx')
