"""Run DOCX output and recovery checks, with optional desktop Word automation."""
import sys
import os
import tempfile
import threading
import unittest
from itertools import product
from queue import Queue
from pathlib import Path
from unittest.mock import Mock, patch

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Inches

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import Essay_Writer_V19 as writer
from Mac import Essay_Writer_V19_Mac as mac_writer


WITH_WORD = '--word' in sys.argv
if WITH_WORD:
    sys.argv.remove('--word')

INFO = {'title': 'Table test', 'name': 'Sample Author', 'font': 'Arial',
        'size': 11, 'page_numbers': False}
SOURCE = r"""Before the table.

| Year | Revenue | Growth |
| :---: | ---: | --- |
| **2024** | $120,000 | *5%* |
| A\|B | | [Results](https://example.org/results) |

After the table.
"""


class WordTableTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.path = self.directory / 'result.docx'
        self.blocks = writer.parse_blocks(SOURCE, INFO['title'])

    def check_document(self):
        doc = Document(self.path)
        self.assertEqual(len(doc.tables), 1)
        table = doc.tables[0]
        self.assertEqual(len(table.rows), 3)
        self.assertEqual(len(table.columns), 3)
        self.assertEqual(table.cell(1, 1).text, '$120,000')
        self.assertEqual(table.cell(2, 0).text, 'A|B')
        self.assertEqual(table.cell(2, 1).text, '')
        self.assertEqual(table.cell(2, 2).text, 'Results')
        self.assertEqual(table.cell(0, 0).paragraphs[0].alignment, WD_ALIGN_PARAGRAPH.CENTER)
        self.assertEqual(table.cell(1, 1).paragraphs[0].alignment, WD_ALIGN_PARAGRAPH.RIGHT)
        self.assertTrue(table.cell(1, 0).paragraphs[0].runs[0].bold)
        self.assertTrue(table.cell(1, 2).paragraphs[0].runs[0].italic)
        header = table.rows[0]._tr.find(f"{qn('w:trPr')}/{qn('w:tblHeader')}")
        self.assertIsNotNone(header)
        previous, following = table._tbl.getprevious(), table._tbl.getnext()
        self.assertEqual(''.join(previous.itertext(qn('w:t'))), 'Before the table.')
        self.assertEqual(''.join(following.itertext(qn('w:t'))), 'After the table.')
        writer.check_saved_docx(self.path, writer.expected_document_lines(INFO, self.blocks),
                                expected_links=['https://example.org/results'], table_blocks=self.blocks)

    def test_fallback_structure_and_recovery(self):
        writer.create_document(self.path, INFO, self.blocks)
        self.check_document()
        restored = writer.with_word_tables(
            self.path, self.blocks, restore_lines=writer.expected_document_lines(INFO, self.blocks))
        doc = Document(restored)
        self.assertEqual(len(doc.tables), 0)
        self.assertEqual(sum(bool(writer.TABLE_MARKER.fullmatch(p.text)) for p in doc.paragraphs), 1)

    def test_malformed_table_stays_in_paragraphs(self):
        source = '| A | B |\n| --- | --- |\n| 1 | 2 |\n| 3 |'
        blocks = writer.parse_blocks(source)
        self.assertTrue(all(block.table is None for block in blocks))
        self.assertEqual([''.join(part.text for part in block.parts) for block in blocks],
                         source.splitlines())
        self.assertTrue(all(block.table is None for block in writer.parse_blocks(SOURCE, tables=False)))

    def test_sittings_keep_table_together(self):
        steps = writer.build_sitting_plan(SOURCE, INFO['title'], tables=True)
        self.assertEqual(''.join(step.addition for step in steps), SOURCE)
        self.assertEqual(sum(any(block.table is not None for block in writer.parse_blocks(step.addition))
                             for step in steps), 1)

    def test_long_table_retains_all_rows_and_repeating_header(self):
        source = '| Row | Text |\n| --- | --- |\n' + '\n'.join(
            f'| {index} | A row that must survive pagination |' for index in range(150))
        blocks = writer.parse_blocks(source, INFO['title'])
        writer.create_document(self.path, INFO, blocks)
        table = Document(self.path).tables[0]
        self.assertEqual(len(table.rows), 151)
        self.assertEqual(table.cell(150, 0).text, '149')
        self.assertIsNotNone(table.rows[0]._tr.find(f"{qn('w:trPr')}/{qn('w:tblHeader')}"))

    def test_cancelled_table_copy_is_never_saved(self):
        self.path.write_bytes(b'unchanged checkpoint')
        stop = threading.Event()
        doc = Mock()
        doc.Paragraphs.Count = 1
        doc.Paragraphs.return_value.Range.Text = self.blocks[1].parts[0].text + '\r'
        doc.Paragraphs.return_value.Range.Information.return_value = False

        def interrupt(*args):
            stop.set()
            return 1

        with patch.object(writer, 'insert_word_text', side_effect=interrupt):
            self.assertFalse(writer.materialize_native_tables(doc, self.blocks, stop))
        doc.Tables.Add.assert_called_once()
        doc.Save.assert_not_called()
        doc.Close.assert_not_called()
        self.assertEqual(self.path.read_bytes(), b'unchanged checkpoint')

    def test_visible_table_types_each_cell_character_at_selected_speed(self):
        self.path.write_bytes(b'working copy')
        doc = Mock()
        doc.Paragraphs.Count = 1
        doc.Paragraphs.return_value.Range.Text = self.blocks[1].parts[0].text + '\r'
        doc.Paragraphs.return_value.Range.Information.return_value = False
        table = doc.Tables.Add.return_value
        table.Cell.return_value.Range.Start = 0
        stop = Mock()
        stop.is_set.return_value = False
        stop.wait.return_value = False
        typed = []

        def insert(document, cursor, value, bold, italic):
            self.assertIs(document, doc)
            typed.append(value)
            return cursor + len(value)

        with (patch.object(writer, 'insert_word_text', side_effect=insert),
              patch.object(writer, 'checked_word_range', return_value=Mock())):
            self.assertTrue(writer.materialize_native_tables(doc, self.blocks, stop,
                                                             pace_from=0, letter_delay=0.35))

        self.assertEqual(typed, list('YearRevenueGrowth2024$120,0005%A|BResults'))
        self.assertEqual([call.args for call in table.Cell.call_args_list],
                         [(row, column) for row in range(1, 4) for column in range(1, 4)])
        self.assertEqual([call.args for call in stop.wait.call_args_list], [(0.35,)] * len(typed))
        doc.Save.assert_not_called()
        doc.Close.assert_not_called()

    def test_add_to_paper_preserves_original_and_appends_imported_section(self):
        base = self.directory / 'Part 1.docx'
        original = Document()
        original.core_properties.title = 'Finished assignment'
        original.core_properties.author = 'Original Author'
        original.sections[0].header.paragraphs[0].text = 'Course header'
        original.add_heading('Original heading', level=2)
        original.add_paragraph().add_run('Old text').italic = True
        original.add_table(rows=1, cols=1).cell(0, 0).text = 'Old table'
        original.save(base)
        before = base.read_bytes()
        section = self.directory / 'Part 2.docx'
        source = Document()
        source.add_heading('New heading', level=3)
        source.add_paragraph()
        source.add_paragraph('New text').runs[0].bold = True
        source.save(section)
        blocks = writer.parse_blocks(writer.import_docx_text(section)) + self.blocks
        events = Queue()
        with patch.object(writer, 'word_application', side_effect=writer.WordUnavailable):
            writer.add_to_paper(base, self.path, blocks, ('Arial', 11), {}, threading.Event(), events)
        self.assertEqual(list(events.queue)[-1], ('done', 'Combined paper saved.', str(self.path)), list(events.queue))
        self.assertEqual(base.read_bytes(), before)
        result = Document(self.path)
        self.assertEqual(result.core_properties.author, 'Original Author')
        self.assertEqual(result.core_properties.title, 'Finished assignment')
        self.assertEqual(result.sections[0].header.paragraphs[0].text, 'Course header')
        self.assertEqual([p.text for p in result.paragraphs],
                         ['Original heading', 'Old text', 'New heading', '', 'New text',
                          'Before the table.', 'After the table.'])
        self.assertTrue(result.paragraphs[1].runs[0].italic)
        self.assertTrue(result.paragraphs[4].runs[0].bold)
        self.assertEqual(len(result.tables), 2)
        self.assertEqual(result.tables[0].cell(0, 0).text, 'Old table')

    def test_extend_original_keeps_file_identity_and_both_creation_dates(self):
        from datetime import datetime, timezone
        doc = Document()
        created = datetime(2018, 3, 4, 15, 20, 30, tzinfo=timezone.utc)
        doc.core_properties.created = created
        doc.add_paragraph('Original.')
        doc.save(self.path)
        before = self.path.stat()
        events = Queue()
        with patch.object(writer, 'word_application', side_effect=writer.WordUnavailable):
            writer.add_to_paper(self.path, self.path, writer.parse_blocks('Part two.'), ('Arial', 11),
                                {}, threading.Event(), events)
        self.assertEqual(list(events.queue)[-1], ('done', 'Combined paper saved.', str(self.path)), list(events.queue))
        after = self.path.stat()
        self.assertTrue(os.path.samestat(before, after))
        if hasattr(before, 'st_birthtime'):
            self.assertEqual(before.st_birthtime, after.st_birthtime)
        result = Document(self.path)
        self.assertEqual(result.core_properties.created, created)
        self.assertEqual([p.text for p in result.paragraphs], ['Original.', 'Part two.'])

    def test_extend_conflict_preserves_external_edit(self):
        self.path.write_bytes(b'Externally edited')
        working = self.directory / 'verified.docx'
        writer.create_document(working, INFO, self.blocks)
        saved = writer.save_extended_paper(self.path, working, b'Original snapshot')
        self.assertNotEqual(saved.path, self.path)
        self.assertEqual(saved.path.read_bytes(), working.read_bytes())
        self.assertEqual(self.path.read_bytes(), b'Externally edited')

    def test_in_place_addition_verification_failure_and_stop_keep_original(self):
        writer.create_document(self.path, INFO, self.blocks)
        before = self.path.read_bytes()
        stop = threading.Event()
        for stopped in (False, True):
            if stopped:
                stop.set()
            events = Queue()
            with patch.object(writer, 'word_application', side_effect=writer.WordUnavailable), \
                 patch.object(writer, 'check_saved_docx', side_effect=ValueError('fixture mismatch')):
                writer.add_to_paper(self.path, self.path, self.blocks, ('Arial', 11), {}, stop, events)
            self.assertEqual(self.path.read_bytes(), before)
            self.assertEqual(list(events.queue)[-1][0], 'done' if stopped else 'addition_error')

    def test_addition_types_only_new_paragraphs_in_word(self):
        blocks = writer.parse_blocks('New material.')
        doc = Mock()
        doc.Paragraphs.Count = 3
        inserted = Mock()
        inserted.Range.Start = 20
        paragraphs = [Mock(), inserted, Mock()]
        paragraphs[0].Range.Text = 'Original.\r'
        paragraphs[1].Range.Text = 'slot\r'
        paragraphs[2].Range.Text = 'References\r'
        doc.Paragraphs.side_effect = lambda index: paragraphs[index - 1]
        doc.Range.return_value.Delete.side_effect = lambda: setattr(inserted.Range, 'Text', '\r')
        stop = threading.Event()
        with (patch.object(writer, 'ensure_word_styles'),
              patch.object(writer, 'apply_word_block_style'),
              patch.object(writer, 'play_word_sitting', return_value=True) as play,
              patch.object(writer, 'apply_word_links') as links,
              patch.object(writer, 'materialize_native_tables', return_value=True) as tables):
            timings = {'letter_delay': 0}
            self.assertTrue(writer.type_added_section(doc, 'slot', INFO, blocks, timings, stop))
        self.assertEqual(list(play.call_args.kwargs['slots']), [2])
        links.assert_called_once_with(doc, blocks, first_paragraph=2, last_paragraph=2)
        self.assertEqual(tables.call_args.kwargs['last_paragraph'], 2)

    def test_part_two_replaces_complete_list_before_appendix(self):
        base = self.directory / 'original.docx'
        doc = Document()
        doc.add_paragraph('Edited Part 1 mentions references.')
        doc.add_page_break()
        doc.add_paragraph(' REFERENCES ')
        doc.add_heading('Lee, A. (2026AA). Old entry with an outline level.', level=2)
        writer.write_body_paragraph(doc.add_paragraph(), writer.Block('body', [
            writer.Part('Old link', link='https://example.org/old')]))
        doc.add_table(rows=1, cols=1).cell(0, 0).text = 'Old reference table.'
        doc.add_heading('Appendix A', level=1)
        doc.add_paragraph('Appendix text.')
        doc.save(base)
        before = base.read_bytes()
        for edition, imported in product((writer, mac_writer), (False, True)):
            with self.subTest(edition=edition.__name__, imported=imported):
                source = 'Part 2 (Lee, 2026b).\nReferences\nLee, A. (2026b). Second source. https://example.org/source'
                if imported:
                    addition = Document()
                    for line in source.splitlines():
                        addition.add_paragraph(line)
                    addition.save(self.directory / 'section.docx')
                    source = edition.import_docx_text(self.directory / 'section.docx')
                blocks = edition.parse_blocks(edition.smarten_essay_apostrophes(source))
                events = Queue()
                with (patch.object(edition, 'APP_DIR', self.directory),
                      patch.object(edition, 'word_application', side_effect=edition.WordUnavailable)):
                    edition.add_to_paper(base, self.path, blocks, ('Arial', 11), {}, threading.Event(), events)
                self.assertEqual(list(events.queue)[-1][1], 'Combined paper saved.', list(events.queue))
                result = Document(self.path)
                self.assertEqual([p.text for p in result.paragraphs],
                                 ['Edited Part 1 mentions references.', 'Part 2 (Lee, 2026b).', '', ' REFERENCES ',
                                  'Lee, A. (2026b). Second source. https://example.org/source', 'Appendix A',
                                  'Appendix text.'])
                self.assertEqual(base.read_bytes(), before)
                self.assertEqual(len(result.tables), 0)
                self.assertTrue(result.paragraphs[2]._p.xpath('.//w:br[@w:type="page"]'))

    def test_part_two_sittings_retain_old_list_until_final_checkpoint(self):
        doc = Document()
        doc.add_paragraph('Edited original.')
        doc.add_paragraph('References\nOld first source fragment')
        doc.add_paragraph('Rest of the first citation.', style='Heading 2')
        doc.add_paragraph('Old second source.')
        doc.add_heading('Appendix A', level=1)
        doc.save(self.path)
        raw = ('first ' * 151).rstrip() + '\nSecond sitting.\nReferences\nNew complete reference.'
        blocks = writer.parse_blocks(raw)
        params = dict(countdown=0, coffee_enabled=False)
        def sitting(index, label, expected_total, expected_typing):
            digest = writer.saved_file_digest(self.path)
            events = Queue()
            writer.run_addition_session(self.path, raw, blocks, index, digest, ('Arial', 11), params,
                                        threading.Event(), threading.Event(), threading.Event(), events, True)
            messages = list(events.queue)
            progress = [event for event in messages if event[0] == 'addition_progress']
            self.assertEqual(progress[0], ('addition_progress', label, 0, 0, expected_total, expected_typing))
            self.assertEqual(progress[-1], ('addition_progress', label, 100, expected_total, expected_total, 0))
            self.assertEqual(messages[-1][0], 'done', messages)
            self.assertIn(label, messages[-1][1])
            return [p.text for p in Document(self.path).paragraphs]
        with (patch.object(writer, 'APP_DIR', self.directory / 'isolated'),
              patch.object(writer, 'word_application', side_effect=writer.WordUnavailable)):
            first = sitting(0, 'Part 2 sitting 1 of 2', 151, 151)
            self.assertEqual(first[2:5], ['References\nOld first source fragment', 'Rest of the first citation.',
                                          'Old second source.'])
            state = writer.read_json(writer.addition_session_path(writer.saved_file_digest(self.path)))
            self.assertEqual(state['next_block'], 1)
            last = sitting(state['next_block'], 'Part 2 sitting 2 of 2', 6, 2)
            self.assertEqual(last, [first[0], first[1], 'Second sitting.', 'References', 'New complete reference.',
                                    'Appendix A'])

    def test_long_addition_stages_one_paragraph(self):
        doc = Document()
        doc.add_paragraph('Original.')
        doc.save(self.path)
        with writer.zipfile.ZipFile(self.path) as archive:
            _, _, main = writer.read_docx_package(archive)
        blocks = writer.parse_blocks('\n'.join('Paragraph.' for _ in range(150)))
        folder = self.directory / 'Word'
        folder.mkdir()
        staged, markers = writer.stage_addition_slots(self.path, main, [(1, blocks, False)], folder / self.path.name)
        self.assertEqual(staged.name, self.path.name)
        self.assertEqual([p.text for p in Document(self.path).paragraphs], ['Original.'])
        self.assertEqual([p.text for p in Document(staged).paragraphs], ['Original.', markers[0]])

    def test_reference_list_inputs(self):
        cases = [
            (['Edited body.', 'References', 'Old.'], 'New prose.', ['Edited body.', 'New prose.', 'References', 'Old.']),
            (['Edited body.', 'References', 'Old.'], 'References\nZ.\nA.', ['Edited body.', 'References', 'Z.', 'A.']),
            (['Edited body.'], 'New prose.\nReferences\nZ.\nA.', ['Edited body.', 'New prose.', 'References', 'Z.', 'A.']),
            (['Edited body.', 'References', 'Old.'], 'New prose.\nReferences', None),
        ]
        for index, (original, source, expected) in enumerate(cases):
            with self.subTest(source=source, original=original):
                base = self.directory / f'base-{index}.docx'
                out = self.directory / f'out-{index}.docx'
                doc = Document()
                for line in original:
                    doc.add_paragraph(line)
                doc.save(base)
                events = Queue()
                with patch.object(writer, 'word_application', side_effect=writer.WordUnavailable):
                    writer.add_to_paper(base, out, writer.parse_blocks(source), ('Arial', 11), {}, threading.Event(), events)
                if expected is None:
                    self.assertFalse(out.exists())
                    self.assertEqual(list(events.queue)[-1][0], 'addition_error')
                else:
                    self.assertEqual(list(events.queue)[-1][0], 'done', list(events.queue))
                    self.assertEqual([p.text for p in Document(out).paragraphs], expected)

    def test_pastes_full_reference_entries_without_typing_delays(self):
        doc = Mock()
        doc.Paragraphs.Count = 1
        slot = doc.Paragraphs.return_value.Range
        slot.Start = 4
        slot.Text = 'slot\r'
        doc.Range.return_value.Delete.side_effect = lambda: setattr(slot, 'Text', '\r')
        blocks = writer.parse_blocks('Author. (2025). Complete reference.')
        with (patch.object(writer, 'ensure_word_styles'), patch.object(writer, 'apply_word_block_style'),
              patch.object(writer, 'play_word_sitting') as type_text,
              patch.object(writer, 'insert_word_text') as insert, patch.object(writer, 'apply_word_links')):
            self.assertTrue(writer.type_added_section(doc, 'slot', INFO, blocks, {'letter_delay': 1},
                                                     threading.Event(), paste=True))
            type_text.assert_not_called()
            insert.assert_called_once_with(doc, 4, blocks[0].parts[0].text, False, False)

    @unittest.skipUnless(WITH_WORD, 'requires desktop Word and pywin32')
    def test_native_addition_to_existing_paper(self):
        base = self.directory / 'finished.docx'
        writer.create_document(base, INFO, [*self.blocks, *writer.parse_blocks('References\nOld source.')])
        original = base.read_bytes()
        blocks = writer.parse_blocks('## Part 2\nFirst new paragraph.\nReferences\nNew source.')
        events = Queue()
        timings = dict(letter_delay=0, sentence_pause=0, paragraph_pause=0,
                       correction_mode='Off', variation=False)
        with patch.object(writer, 'write_docx_blocks', side_effect=AssertionError('Expected desktop Word')):
            writer.add_to_paper(base, self.path, blocks, ('Arial', 11), timings, threading.Event(), events)
        self.assertEqual(list(events.queue)[-1][1], 'Combined paper saved.', list(events.queue))
        self.assertEqual(base.read_bytes(), original)
        result = Document(self.path)
        self.assertEqual([p.text for p in result.paragraphs],
                         [p.text for p in Document(base).paragraphs[:-2]] +
                         ['Part 2', 'First new paragraph.', 'References', 'New source.'])

    def test_optional_title_page_export_and_diagnostics(self):
        info = {**INFO, 'include_title_page': False, 'cover_blank_count': 5,
                'course': 'https://example.org/course', 'date': 'May 1', 'page_numbers': True}
        writer.create_document(self.path, info, self.blocks)
        doc = Document(self.path)
        self.assertEqual([p.text for p in doc.paragraphs], [INFO['title'], 'Before the table.', 'After the table.'])
        title = doc.paragraphs[0]
        self.assertEqual(title.style.paragraph_format.alignment, WD_ALIGN_PARAGRAPH.CENTER)
        self.assertTrue(title.style.font.bold)
        self.assertFalse(title.style.paragraph_format.page_break_before)
        self.assertEqual(doc.core_properties.author, INFO['name'])
        links = writer.expected_document_links(info, self.blocks)
        self.assertEqual(links, ['https://example.org/results'])
        writer.check_saved_docx(self.path, writer.expected_document_lines(info, self.blocks),
                                expected_info=info, expected_links=links, table_blocks=self.blocks)
        for baseline in (None, info):
            report = writer.scan_docx(self.path, expected_info=baseline)
            self.assertEqual([c.status for c in report.checks if c.label == 'Title page and essay title'], ['Pass'])

    def test_optional_title_page_live_plan(self):
        info = {**INFO, 'cover_blank_count': 5, 'include_title_page': False}
        blocks = writer.parse_blocks(INFO['title'] + '\nBody text.', INFO['title'])
        plan = writer.serialize_plan(info, blocks, 1)
        self.assertEqual([s['kind'] for s in plan], ['first_page_title', 'body'])
        self.assertEqual(writer.expected_live_text(plan, {'step': len(plan), 'offset': 0}),
                         'Table test\rBody text.\r')
        self.assertEqual(writer.live_word_count(info, blocks), 4)
        self.assertEqual(writer.estimate_typing_seconds(info, blocks, 1, 0, 1, False, 0, 0),
                         len('Table testBody text.'))
        self.assertEqual(writer.sitting_expected_lines({'info': info}, blocks), ['Table test', 'Body text.'])
        self.assertEqual(writer.serialize_plan(INFO, blocks, 1),
                         writer.serialize_plan({**INFO, 'include_title_page': True}, blocks, 1))

    def test_recover_single_first_page_title(self):
        original = self.directory / 'source.docx'
        source = Document()
        source.add_paragraph('First paragraph belongs to this essay.')
        source.add_paragraph('The next paragraph is still unwritten.')
        source.save(original)
        info = {**INFO, 'include_title_page': False}
        writer.create_document(self.path, info, writer.parse_blocks(source.paragraphs[0].text))
        history, _, _ = writer.recover_sitting_from_documents(original, self.path)
        self.assertFalse(history['info']['include_title_page'])
        self.assertEqual(history['cover_lines'], [INFO['title']])
        self.assertEqual(history['next_step'], 1)

    def test_skip_button_bypasses_future_date_prompts(self):
        ui = Mock()
        ui.include_title_page.get.side_effect = [True, False]
        with patch.object(writer, 'TitlePageDialog') as dialog:
            dialog.return_value.skip = True
            writer.EssayWriter.prompt_title_page_date(ui)
            writer.EssayWriter.prompt_title_page_date(ui)
            dialog.assert_called_once()
        ui.include_title_page.set.assert_called_once_with(False)

    def test_source_layout_round_trip(self):
        original = self.directory / 'layout.docx'
        source = Document()
        source.add_heading('Actual outline', level=4)
        body = source.add_paragraph('Ordinary text with ')
        body.add_run('selective bold').bold = True
        body.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        source.add_paragraph()
        source.add_page_break()
        label = source.add_paragraph('References')
        label.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for entry in ('Entry 1', 'Entry 2', 'Entry 3'):
            source.add_paragraph(entry)
        source.save(original)

        text = writer.import_docx_text(original)
        blocks = writer.parse_blocks(text)
        info = {**INFO, 'cover_blank_count': 5, 'date': 'December 6, 2026'}
        writer.create_document(self.path, info, blocks)
        writer.check_saved_docx(self.path, writer.expected_document_lines(info, blocks))
        paragraphs = Document(self.path).paragraphs
        self.assertEqual([p.text for p in paragraphs[:6]], [''] * 5 + [INFO['title']])
        self.assertEqual(paragraphs[7].text, info['date'])
        heading, body, blank, page_break, label, *entries = paragraphs[-8:]
        self.assertEqual(heading._p.pPr.find(qn('w:outlineLvl')).get(qn('w:val')), '3')
        self.assertEqual(body.alignment, WD_ALIGN_PARAGRAPH.JUSTIFY)
        self.assertTrue(body.runs[-1].bold)
        self.assertEqual(blank.text, '')
        self.assertTrue(page_break.paragraph_format.page_break_before)
        self.assertEqual(label.alignment, WD_ALIGN_PARAGRAPH.CENTER)
        self.assertEqual(label._p.pPr.find(qn('w:outlineLvl')).get(qn('w:val')), '9')
        self.assertFalse(label.paragraph_format.page_break_before)
        self.assertEqual([p.text for p in entries], ['Entry 1', 'Entry 2', 'Entry 3'])
        plan = writer.serialize_plan(info, blocks, 0)
        self.assertEqual([step['outline'] for step in plan if step.get('essay')], [4] + [10] * 7)
        steps = writer.build_sitting_plan(text, tables=True, table_checkpoints=True)
        self.assertEqual(''.join(step.addition for step in steps), text)
        for step in steps:
            writer.parse_blocks(step.addition)

    def test_inherited_spacing_and_source_indents(self):
        from docx.enum.style import WD_STYLE_TYPE
        from docx.shared import Pt

        source = Document()
        normal = source.styles['Normal']
        normal.paragraph_format.space_after = Pt(8)
        normal.paragraph_format.line_spacing = 2
        style = source.styles.add_style('Source reference', WD_STYLE_TYPE.PARAGRAPH)
        style.base_style = normal
        style.paragraph_format.left_indent = Inches(0.5)
        style.paragraph_format.first_line_indent = Inches(-0.5)
        source.add_paragraph('Section').add_run(' label').bold = True
        source.add_paragraph('Body').paragraph_format.first_line_indent = Inches(0.5)
        source.add_paragraph('Entry', style)
        source.save(self.path)
        blocks = writer.parse_blocks(writer.import_docx_text(self.path))
        writer.create_document(self.path, INFO, blocks)
        saved = Document(self.path).paragraphs[-3:]
        plan = [s for s in writer.serialize_plan(INFO, blocks, 0) if s.get('essay')]
        for paragraph, step, (left, first) in zip(saved, plan, [(0, 0), (0, 36), (36, -36)]):
            fmt = paragraph.paragraph_format
            self.assertEqual((fmt.left_indent.pt, fmt.first_line_indent.pt), (left, first))
            self.assertEqual((fmt.space_after.pt, fmt.line_spacing), (8, 2))
            target = Mock()
            writer.apply_word_block_style(target, step['kind'], step['alignment'], step['outline'],
                                          step['page_before'], step['metrics'])
            native = target.ParagraphFormat
            self.assertEqual((native.LeftIndent, native.FirstLineIndent), (left, first))
            self.assertEqual((native.SpaceAfter, native.LineSpacingRule), (8, 2))

    def test_no_references_section_or_inferred_format(self):
        original = self.directory / 'no-references.docx'
        source = Document()
        source.add_paragraph('A source (Author, 2024).')
        source.add_paragraph('https://example.org/References')
        source.save(original)
        blocks = writer.parse_blocks(writer.import_docx_text(original))
        writer.create_document(self.path, INFO, blocks)
        actual = Document(self.path).paragraphs[-2:]
        self.assertEqual([p.text for p in actual], ['A source (Author, 2024).', 'https://example.org/References'])
        for paragraph in actual:
            self.assertFalse(paragraph.paragraph_format.page_break_before)
            self.assertEqual(paragraph._p.pPr.find(qn('w:outlineLvl')).get(qn('w:val')), '9')

    def test_interrupted_second_sitting_keeps_last_saved_file(self):
        writer.create_document(self.path, INFO, writer.parse_blocks('First sitting.'))
        before = self.path.read_bytes()
        history = {'info': INFO, 'draft': 'First sitting.', 'next_step': 1, 'plan_version': 8}
        events = Queue()
        with (patch.object(writer, 'record_writing_event'),
              patch.object(writer, 'save_word_sitting', side_effect=RuntimeError('Word disconnected'))):
            writer.run_word_sitting(self.path, history, writer.saved_file_digest(self.path),
                                    writer.SittingStep('\nSecond sitting.'), {}, threading.Event(), events)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(events.get_nowait()[0], 'notice')
        kind, message = events.get_nowait()
        self.assertEqual(kind, 'error')
        self.assertIn('Word disconnected', message)
        self.assertIn('last saved DOCX', message)

    def test_batman_source_when_supplied(self):
        fixture = os.environ.get('ESSAY_WRITER_BATMAN_DOCX')
        if not fixture:
            self.skipTest('set ESSAY_WRITER_BATMAN_DOCX to the original Batman DOCX')
        blocks = writer.parse_blocks(writer.import_docx_text(fixture))
        writer.export_document(self.path, INFO, blocks)
        paragraphs = Document(self.path).paragraphs
        index = next(i for i, p in enumerate(paragraphs) if p.text.strip() == 'References')
        label = paragraphs[index]
        self.assertEqual(label.alignment, WD_ALIGN_PARAGRAPH.CENTER)
        outline = label._p.pPr.find(qn('w:outlineLvl'))
        self.assertTrue(outline is None or outline.get(qn('w:val')) == '9')
        self.assertFalse(label.paragraph_format.page_break_before)
        self.assertEqual(len([p for p in paragraphs[index + 1:] if p.text.strip()]), 3)

    def test_part_two_progress_displays_sitting_and_local_estimate(self):
        app = Mock()
        app.events = Queue()
        app.pause_event, app.later_event, app.stop_event = (threading.Event() for _ in range(3))
        app.close_when_done = False
        app.typing_preset.get.return_value = 'Very Slow (10 WPM)'
        app.events.put(('addition_progress', 'Part 2 sitting 2 of 3', 50, 75, 150, 75))
        writer.EssayWriter.poll(app)
        self.assertEqual(app.essay_progress, (50, 'Part 2 sitting 2 of 3 • 75/150 words'))
        app.status.set.assert_called_once_with('Part 2 sitting 2 of 3 in progress • 75 words left')
        app.estimated_details.set.assert_called_once_with('Part 2 sitting 2 of 3')
        expected_time = 'About 7 min of typing left' if os.name == 'nt' else 'Offline DOCX writer'
        app.estimated_time.set.assert_called_once_with(expected_time)

    def test_sitting_done_accepts_a_path_and_keeps_polling(self):
        app = Mock()
        app.events = Queue()
        app.events.put(('done', 'Sitting saved.', self.path))
        app.close_when_done = False
        writer.EssayWriter.poll(app)
        app.set_running.assert_called_once_with(False)
        self.assertFalse(app.sitting_running)
        app.status.set.assert_called_once_with(f'Sitting saved. {self.path}')
        app.root.after.assert_called_once_with(150, app.poll)

    def test_sitting_checkpoint_precedes_following_paragraph(self):
        source = SOURCE + '\n'.join(f'\nParagraph {index}. Extra sentence.' for index in range(20))
        steps = writer.build_sitting_plan(source, INFO['title'], tables=True, table_checkpoints=True)
        step_with_table = next(step for step in steps if any(
            block.table is not None for block in writer.parse_blocks(step.addition)))
        self.assertTrue(step_with_table.addition.rstrip().endswith('|'))
        self.assertEqual(''.join(step.addition for step in steps), source)

    def test_sitting_resume_can_be_rebuilt_from_only_the_two_documents(self):
        original = self.directory / 'original.docx'
        source_doc = Document()
        for text in ('The introduction is complete.', 'The second paragraph explains the trial.',
                     'The authors don\'t claim more than the data supports.',
                     'The final paragraph summarizes the results.'):
            source_doc.add_paragraph(text)
        source_doc.save(original)
        source = writer.smarten_essay_apostrophes(writer.import_docx_text(original), INFO['title'])
        steps = writer.build_sitting_plan(source, INFO['title'], tables=True, table_checkpoints=True)
        prefix = ''.join(step.addition for step in steps[:2])
        draft_info = {**INFO, 'department': 'Economics', 'course': 'ECON 101', 'page_numbers': True}
        writer.create_document(self.path, draft_info, writer.parse_blocks(prefix, INFO['title']))
        before = self.path.read_bytes()
        with patch.object(writer, 'SITTING_STATE_DIR', self.directory / 'missing-local-state'):
            with self.assertRaises(writer.SittingResumeMissing):
                writer.read_sitting_history(self.path)
            history, digest, recovered_source = writer.recover_sitting_from_documents(original, self.path)
        self.assertEqual(history['draft'], prefix)
        self.assertEqual(history['next_step'], 2)
        self.assertEqual(recovered_source, source)
        self.assertTrue(history['info']['page_numbers'])
        self.assertEqual(digest, writer.saved_file_digest(self.path))
        self.assertEqual(self.path.read_bytes(), before)
        continued = writer.remaining_sitting_plan(recovered_source, history)[history['next_step']:]
        self.assertEqual(prefix + ''.join(step.addition for step in continued), source)

    def test_two_document_recovery_refuses_an_edited_draft(self):
        original = self.directory / 'original.docx'
        source = Document()
        source.add_paragraph('Original first paragraph.')
        source.add_paragraph('Original second paragraph.')
        source.save(original)
        writer.create_document(self.path, INFO, writer.parse_blocks('Edited material from a different draft.'))
        before = self.path.read_bytes()
        with self.assertRaisesRegex(ValueError, 'does not match a completed checkpoint'):
            writer.recover_sitting_from_documents(original, self.path)
        self.assertEqual(self.path.read_bytes(), before)

    def test_two_document_recovery_ignores_missing_styles_and_cover_spacing(self):
        source_path = self.directory / 'source.docx'
        source = Document()
        source.add_paragraph('First paragraph belongs to this essay.')
        source.add_paragraph('The next paragraph is still unwritten.')
        source.save(source_path)
        draft = Document()
        draft.add_paragraph()
        draft.add_paragraph('An essay title')
        draft.add_paragraph('Sample Author')
        draft.add_paragraph()
        draft.add_paragraph('An essay title')
        draft.add_paragraph('First paragraph belongs to this essay.')
        draft.save(self.path)
        before = self.path.read_bytes()
        history, _, _ = writer.recover_sitting_from_documents(source_path, self.path)
        self.assertEqual(history['next_step'], 1)
        self.assertEqual(history['info']['title'], 'An essay title')
        self.assertIn('An essay title', history['cover_lines'])
        self.assertEqual(self.path.read_bytes(), before)

    def test_two_document_recovery_accepts_a_draft_without_a_cover(self):
        source_path = self.directory / 'source.docx'
        source = Document()
        source.add_paragraph('First paragraph belongs to this essay.')
        source.add_paragraph('The next paragraph is still unwritten.')
        source.save(source_path)
        draft = Document()
        draft.add_paragraph('First paragraph belongs to this essay.')
        draft.save(self.path)
        history, _, _ = writer.recover_sitting_from_documents(source_path, self.path)
        self.assertEqual(history['next_step'], 1)
        self.assertEqual(history['cover_lines'], [])

    @unittest.skipUnless(os.name == 'nt', 'requires guarded publication on Windows')
    def test_recovered_sitting_updates_the_selected_draft(self):
        source_path = self.directory / 'source.docx'
        source = Document()
        source.add_paragraph('The first sitting is complete.')
        source.add_paragraph('This is the next sitting.')
        source.save(source_path)
        draft = Document()
        draft.add_paragraph('The first sitting is complete.')
        draft.save(self.path)
        history, digest, text = writer.recover_sitting_from_documents(source_path, self.path)
        steps = writer.remaining_sitting_plan(text, history)
        updated = {**history, 'next_step': 2, 'draft': writer.stage_sitting_text(history['draft'], steps[1])}
        blocks = writer.parse_blocks(updated['draft'], history['info']['title'])
        doc = Mock(ReadOnly=False, AutoSaveOn=False)
        word = Mock()
        word.Documents.Open.return_value = doc

        def save_in_place():
            existing = Document(self.path)
            existing.add_paragraph('This is the next sitting.')
            existing.save(self.path)

        doc.Save.side_effect = save_in_place
        timings = dict(letter_delay=0)
        from contextlib import nullcontext
        with (patch.object(writer, 'APP_DIR', self.directory),
              patch.object(writer, 'SITTING_STATE_DIR', self.directory / 'sessions'),
              patch.object(writer, 'word_application', return_value=nullcontext(word)),
              patch.object(writer, 'new_word_document') as new_document,
              patch.object(writer, 'ensure_word_styles'),
              patch.object(writer, 'prepare_continued_body', return_value=(blocks, [1, 2])),
              patch.object(writer, 'play_word_sitting', return_value=True),
              patch.object(writer, 'apply_word_links'),
              patch.object(writer, 'repair_live_text', return_value=True)):
            _, publication = writer.save_word_sitting(
                self.path, history, updated, digest, timings, threading.Event(), visible=False)
            recovered, _ = writer.read_sitting_history(self.path)
        self.assertEqual(publication.path, self.path)
        new_document.assert_not_called()
        word.Documents.Open.assert_called_once_with(str(self.path), AddToRecentFiles=False)
        doc.Save.assert_called_once()
        doc.SaveAs2.assert_not_called()
        self.assertFalse(list(self.directory.glob('*Recovery*.docx')))
        self.assertEqual(Document(self.path).paragraphs[-1].text, 'This is the next sitting.')
        self.assertNotIn('rebuild_layout', recovered)

    def test_two_document_recovery_keeps_existing_table_and_named_link(self):
        original = self.directory / 'original-with-table.docx'
        source_doc = Document()
        source_doc.add_paragraph('The paragraph introducing the table.')
        table = source_doc.add_table(2, 1)
        table.cell(0, 0).text = 'Resources'
        target = 'https://example.org/results'
        writer.write_body_paragraph(table.cell(1, 0).paragraphs[0],
                                    writer.Block('body', [writer.Part('Results', link=target)]))
        source_doc.add_paragraph('Text still to be entered.')
        source_doc.save(original)
        source = writer.import_docx_text(original)
        saved_prefix = '\n'.join(source.splitlines()[:-1])
        writer.create_document(self.path, INFO, writer.parse_blocks(saved_prefix, INFO['title']))
        history, _, recovered_source = writer.recover_sitting_from_documents(original, self.path)
        self.assertEqual(history['draft'], saved_prefix)
        pending = writer.remaining_sitting_plan(recovered_source, history)[history['next_step']:]
        self.assertEqual(writer.block_text_lines(writer.parse_blocks(
            ''.join(step.addition for step in pending))[0]), ['Text still to be entered.'])
        self.assertEqual(Document(self.path).tables[0].cell(1, 0).paragraphs[0].hyperlinks[0].url, target)

    def test_start_checkpoints_table_before_typing_following_paragraph(self):
        doc = Mock()
        doc.Content.End = 1
        blocks = self.blocks
        plan = writer.serialize_plan(INFO, blocks, 0)
        typed = []
        saved = []
        materialized = []
        timings = dict(letter_delay=0, variation=False, sentence_pause=0,
                       correction_mode='Off', coffee_enabled=False)
        state = dict(step=0, offset=0, done=0, essay_done=0, coffee_taken=False)

        def insert(document, cursor, value, bold, italic):
            typed.append(value)
            return cursor + len(value)

        def word_range(start, end):
            result = Mock()

            def insert_before(value):
                typed.append(value)
                result.End = end + len(value)

            result.InsertBefore.side_effect = insert_before
            return result

        doc.Range.side_effect = word_range
        with patch.object(writer, 'insert_word_text', side_effect=insert):
            self.assertTrue(writer.play_typing_plan(
                doc, None, INFO, blocks, plan, state, timings,
                [threading.Event() for _ in range(3)], Mock(),
                lambda _: saved.append(''.join(typed)), str(self.path),
                write_table=lambda block: materialized.append(block) or True))
        self.assertEqual(materialized, [blocks[1]])
        self.assertEqual(len(saved), 2)
        self.assertTrue(saved[-1].endswith(blocks[1].parts[0].text + '\r'))
        self.assertTrue(''.join(typed).endswith('After the table.'))

    def assert_body_styles(self, native_alignment=None):
        doc = Document(self.path)
        heading = next(p for p in doc.paragraphs if p.text == 'Centered heading')
        self.assertEqual(heading.style.paragraph_format.alignment, WD_ALIGN_PARAGRAPH.CENTER)
        markdown_heading = next(p for p in doc.paragraphs if p.text == 'Markdown heading')
        self.assertEqual(markdown_heading.style.paragraph_format.alignment, WD_ALIGN_PARAGRAPH.CENTER)
        for text in ('Body after heading.', 'Body after Markdown heading.', 'Body after table.'):
            paragraph = next(p for p in doc.paragraphs if p.text == text)
            self.assertEqual(paragraph.style.name, writer.APA_STYLES['body'])
            formatting = paragraph.paragraph_format
            style_formatting = paragraph.style.paragraph_format
            alignment = formatting.alignment if formatting.alignment is not None else style_formatting.alignment
            if native_alignment is not None:
                # Word can omit w:jc when the paragraph inherits the default.
                # Check the reopened document's actual alignment even when XML is silent.
                self.assertEqual(native_alignment[text], WD_ALIGN_PARAGRAPH.LEFT)
                if alignment is None:
                    alignment = native_alignment[text]
            indent = (formatting.first_line_indent if formatting.first_line_indent is not None
                      else style_formatting.first_line_indent)
            self.assertEqual(alignment, WD_ALIGN_PARAGRAPH.LEFT)
            self.assertEqual(indent, Inches(0.5))

    def style_test_blocks(self):
        return writer.parse_blocks(
            '::center::Centered heading\nBody after heading.\n\n'
            '# Markdown heading\nBody after Markdown heading.\n\n'
            '| Header |\n| ---: |\n| 1 |\n\nBody after table.')

    def test_body_style_after_centered_heading_and_table_in_fallback(self):
        writer.create_document(self.path, INFO, self.style_test_blocks())
        self.assert_body_styles()

    @unittest.skipUnless(WITH_WORD, 'requires desktop Word and pywin32')
    def test_body_style_after_centered_heading_and_table_in_live_word(self):
        self.type_in_word(self.style_test_blocks())
        with writer.word_application(visible=False) as word:
            doc = word.Documents.Open(str(self.path), ReadOnly=True, AddToRecentFiles=False)
            try:
                alignment = {p.Range.Text.rstrip('\r'): p.Format.Alignment for p in doc.Paragraphs}
            finally:
                doc.Close(SaveChanges=0)
        self.assert_body_styles(alignment)

    @unittest.skipUnless(WITH_WORD, 'requires desktop Word and pywin32')
    def test_live_citation_year_suffixes(self):
        source = ("O'Neil et al. (2026B) agree (Lee, 2026a, 2026c).\nReferences\n"
                  "O'Neil, J. (2026B). Study.\nLee, A. (2026a). First.\nLee, A. (2026c). Third.")
        self.type_in_word(writer.parse_blocks(writer.smarten_essay_apostrophes(source)), 'Frequent (6%)')
        lines = source.splitlines()
        self.assertEqual([p.text for p in Document(self.path).paragraphs][-len(lines):], lines)

    def type_in_word(self, blocks, correction_mode='Off'):
        plan = writer.serialize_plan(INFO, blocks, 0)
        timings = dict(letter_delay=0, variation=False, sentence_pause=0,
                       correction_mode=correction_mode, coffee_enabled=False)
        state = dict(step=0, offset=0, done=0, essay_done=0, coffee_taken=False)
        with writer.word_application(visible=False) as word:
            doc = writer.configure_new_word_document(word, INFO)
            try:
                self.assertTrue(writer.play_typing_plan(
                    doc, None, INFO, blocks, plan, state, timings,
                    [threading.Event() for _ in range(3)], Mock(), lambda _: None,
                    str(self.path), write_table=lambda block: writer.materialize_native_tables(doc, [block])))
                doc.SaveAs2(str(self.path), FileFormat=16)
            finally:
                doc.Close(SaveChanges=0)

    def test_preview_creates_verified_docx_at_fresh_path(self):
        events = Queue()
        with (patch.object(writer, 'APP_DIR', self.directory),
              patch.object(writer, 'word_application', side_effect=writer.WordUnavailable('offline'))):
            writer.build_preview(INFO, self.blocks, events)
        kind, path, _ = events.get_nowait()
        self.assertEqual(kind, 'preview_ready')
        self.assertEqual(path.name, 'Preview.docx')
        self.assertEqual(len(Document(path).tables), 1)

    def test_new_export_keeps_diagnostics_and_recovery_outside_the_docx(self):
        writer.create_document(self.path, INFO, self.blocks)
        before = self.path.read_bytes()
        events = Queue()
        with patch.object(writer, 'APP_DIR', self.directory):
            writer.queue_diagnostics(events, self.path)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertTrue((self.directory / 'diagnostics.jsonl').is_file())
        with writer.zipfile.ZipFile(self.path) as archive:
            xml, relationships, main = writer.read_docx_package(archive)
        self.assertFalse(writer.sitting_parts(xml))
        self.assertFalse(any(name.startswith('word/comments') for name in xml))
        self.assertEqual({writer.etree.QName(node).localname for node in xml['docProps/core.xml']},
                         {'title', 'creator', 'created', 'modified'})
        props = writer.properties_from_package(xml, relationships)
        self.assertEqual(props['author'], INFO['name'])
        self.assertEqual(props['application'], 'python-docx')

    @unittest.skipUnless(os.name == 'nt', 'requires the Windows file reservation')
    def test_existing_destination_can_be_safely_updated(self):
        self.path.write_bytes(b'previous checkpoint')
        verified = self.directory / 'verified.docx'
        verified.write_bytes(b'next checkpoint')
        saved = writer.commit_document(self.path, verified, writer.saved_file_digest(self.path))
        self.assertEqual(saved.path, self.path)
        self.assertEqual(self.path.read_bytes(), verified.read_bytes())
        self.assertEqual(list(self.directory.glob('*Previous*')), [])

    @unittest.skipUnless(os.name == 'nt', 'requires the Windows file reservation')
    def test_word_edit_between_reservation_and_publish_is_preserved(self):
        self.path.write_bytes(b'original Word version')
        verified = self.directory / 'verified.docx'
        verified.write_bytes(b'verified Essay Writer version')
        expected = writer.saved_file_digest(self.path)
        session = self.directory / 'typing_session.json'
        publish = writer.publish_new_file

        def race(candidate, target):
            if target == self.path:
                self.path.write_bytes(b'new save from Word')
            return publish(candidate, target)

        def journal(path, digest):
            writer.write_json(writer.pending_session_file(),
                              {'format': 2, 'path': str(path), 'file_digest': digest})

        with (patch.object(writer, 'publish_new_file', side_effect=race),
              patch.object(writer, 'SESSION_FILE', session)):
            saved = writer.commit_document(self.path, verified, expected,
                                           before_publish=journal)
            pending = writer.read_live_session()
        self.assertEqual(self.path.read_bytes(), b'new save from Word')
        self.assertEqual(saved.previous_path.read_bytes(), b'original Word version')
        self.assertEqual(saved.path.read_bytes(), verified.read_bytes())
        self.assertIn('Recovery', saved.path.name)
        self.assertEqual((pending['path'], pending['file_digest']), (str(saved.path), saved.digest))

    def test_start_warns_with_only_valid_pending_recovery(self):
        self.path.write_bytes(b'checkpoint')
        session = self.directory / 'typing_session.json'
        pending = session.with_suffix('.pending.json')
        writer.write_json(pending, {'format': 2, 'file_digest': writer.saved_file_digest(self.path),
                                    'path': str(self.path)})
        app = Mock(running=False, lab_running=False)
        with (patch.object(writer, 'SESSION_FILE', session),
              patch.object(writer.messagebox, 'askyesno', return_value=False, create=True) as question):
            self.assertEqual(writer.read_live_session()['path'], str(self.path))
            writer.EssayWriter.start(app)
        question.assert_called_once()
        app.collect.assert_not_called()

    def test_citation_year_suffixes(self):
        for edition in (writer, mac_writer):
            for date in ('2026', '2026a', '2026b', '2026A', '2026B', '2026z', '2026AA', '2026ab',
                         'n.d.', 'in press'):
                with self.subTest(edition=edition.__name__, date=date):
                    narrative = f"O'Neil et al. ({date})"
                    parenthetical = f"(O'Neil et al., {date}, p. 7)"
                    entry = f"O'Neil, J. ({date}). A study."
                    body = f"{narrative} can't disagree {parenthetical}."
                    expected = body.replace("can't", "can’t")
                    self.assertEqual(edition.smarten_essay_apostrophes(body), expected)
                    for text in (narrative, parenthetical, entry, f"O'Neil, J. ({date})"):
                        spans = edition.correction_protected_spans(text)
                        self.assertTrue(all(any(a <= i < b for a, b in spans) for i in range(len(text))))
                    steps = edition.build_sitting_plan(expected + '\n' + entry, infer_references=False)
                    self.assertEqual([s.addition for s in steps], [expected, '\n' + entry])
            self.assertFalse(edition.research_spans("(O'Neil, 2026report)"))

    def test_citation_years_in_preview_export_import_and_live_plan(self):
        lines = ["O'Neil (2026B) can’t agree (O'Neil, 2026a, 2026B).", 'References',
                 "O'Neil, J. (2026a). First study.", "O'Neil, J. (2026B). Second study."]
        raw = '\n'.join(lines).replace('can’t', "can't")
        for edition in (writer, mac_writer):
            with self.subTest(edition=edition.__name__):
                blocks = edition.parse_blocks(edition.smarten_essay_apostrophes(raw))
                plan = edition.serialize_plan(INFO, blocks, 0)
                live = edition.expected_live_text(plan, {'step': len(plan), 'offset': 0})
                self.assertTrue(live.endswith('\r'.join(lines) + '\r'))
                events = Queue()
                with (patch.object(edition, 'APP_DIR', self.directory),
                      patch.object(edition, 'word_application', side_effect=edition.WordUnavailable)):
                    edition.build_preview(INFO, blocks, events)
                event = events.get_nowait()
                self.assertEqual(event[0], 'preview_ready', event)
                path = event[1]
                self.assertEqual([p.text for p in Document(path).paragraphs][-len(lines):], lines)
                self.assertFalse(any(c.label == 'Prose apostrophes' for c in edition.scan_docx(path).checks))
                imported = edition.parse_blocks(edition.smarten_essay_apostrophes(edition.import_docx_text(path)))
                self.assertEqual([''.join(p.text for p in b.parts) for b in imported][-len(lines):], lines)

    def test_saved_citation_boundaries_use_original_plan_version(self):
        raw = "O'Neil (2026B) agrees (Smith et al. 2026A). Next sentence."
        for edition in (writer, mac_writer):
            with self.subTest(edition=edition.__name__):
                old = edition.smarten_essay_apostrophes(raw, legacy_citations=True)
                self.assertTrue(old.startswith('O’Neil'))
                history = {'info': INFO, 'plan_version': 8}
                self.assertEqual(edition.remaining_sitting_plan(old, history)[0].addition,
                                 'O’Neil (2026B) agrees (Smith et al.')
                history['plan_version'] = 9
                self.assertEqual(edition.remaining_sitting_plan(raw, history)[0].addition,
                                 "O'Neil (2026B) agrees (Smith et al. 2026A).")

    def test_checkpoint_notes_keep_protected_apostrophes_quiet(self):
        source = 'We don’t agree. “I don\'t,” they wrote (O\'Neil, 2024).\n\nThe company’s result held.'
        blocks = writer.parse_blocks(source)
        for index in range(1, len(blocks) + 1):
            writer.create_document(self.path, INFO, blocks[:index])
            notes = writer.check_saved_docx(self.path, writer.expected_document_lines(INFO, blocks[:index]))
            self.assertFalse(any('apostrophe' in note for note in notes))
            self.assertFalse(any(check.label == 'Prose apostrophes' for check in writer.scan_docx(self.path).checks))
        writer.create_document(self.path, INFO, writer.parse_blocks("We don't agree, but we can’t leave."))
        checks = writer.scan_docx(self.path).checks
        self.assertEqual(sum(check.label == 'Prose apostrophes' for check in checks), 1)

    def test_unexpected_missing_misplaced_and_incomplete_tables_fail_verification(self):
        prose = [self.blocks[0], self.blocks[-1]]
        scenarios = (
            ('unexpected', self.blocks, prose, None),
            ('missing', prose, self.blocks, None),
            ('misplaced', [*prose, self.blocks[1]], self.blocks, None),
            ('incomplete', self.blocks, self.blocks, lambda doc: doc.tables[0]._tbl.remove(doc.tables[0].rows[-1]._tr)),
        )
        for name, actual, expected, mutate in scenarios:
            with self.subTest(name=name):
                writer.create_document(self.path, INFO, actual)
                if mutate:
                    doc = Document(self.path)
                    mutate(doc)
                    doc.save(self.path)
                with self.assertRaisesRegex(ValueError, 'text differs'):
                    writer.check_saved_docx(self.path, writer.expected_document_lines(INFO, expected),
                                            table_blocks=expected)

    def test_named_word_links_round_trip_in_paragraph_and_cell(self):
        source = Document()
        target = 'https://example.org/results'
        block = writer.Block('body', [writer.Part('Results', link=target)])
        writer.write_body_paragraph(source.add_paragraph(), block)
        writer.write_body_paragraph(source.add_table(1, 1).cell(0, 0).paragraphs[0], block)
        original = self.directory / 'import.docx'
        source.save(original)
        blocks = writer.parse_blocks(writer.import_docx_text(original))
        writer.create_document(self.path, INFO, blocks)
        output = Document(self.path)
        paragraph = output.paragraphs[-1]
        cell_paragraph = output.tables[0].cell(0, 0).paragraphs[0]
        for entry in (paragraph, cell_paragraph):
            self.assertEqual(entry.text, 'Results')
            self.assertEqual(entry.hyperlinks[0].url, target)
        writer.check_saved_docx(self.path, writer.expected_document_lines(INFO, blocks),
                                expected_links=[target, target], table_blocks=blocks)

    def test_link_survives_import_of_a_merged_cell(self):
        source = Document()
        target = 'https://example.org/merged#results'
        table = source.add_table(2, 2)
        merged = table.cell(0, 0).merge(table.cell(0, 1))
        writer.write_body_paragraph(merged.paragraphs[0], writer.Block('body', [writer.Part('Results', link=target)]))
        original = self.directory / 'merged.docx'
        source.save(original)
        blocks = writer.parse_blocks(writer.import_docx_text(original))
        writer.create_document(self.path, INFO, blocks)
        cell = Document(self.path).tables[0].cell(0, 0)
        self.assertEqual(cell.grid_span, 2)
        self.assertEqual(cell.paragraphs[0].hyperlinks[0].url, target)
        writer.check_saved_docx(self.path, writer.expected_document_lines(INFO, blocks),
                                expected_links=[target], table_blocks=blocks)

    def test_table_visible_text_drives_words_and_typing_estimate(self):
        left = writer.parse_blocks('| A |\n| --- |\n| Small |')
        right = writer.parse_blocks('| A |\n| --- |\n| A much longer value |')
        self.assertEqual(writer.word_count(left), 2)
        self.assertEqual(writer.word_count(right), 5)
        estimate = lambda blocks: writer.estimate_typing_seconds(INFO, blocks, 0.5, 0, 0, False, 0, 0)
        self.assertEqual(estimate(right) - estimate(left), (len('A much longer value') - len('Small')) * 0.5)

    def test_short_bold_text_remains_body_and_clear_edits_are_distinguished(self):
        self.assertEqual(writer.parse_blocks('**Just bold**')[0].kind, 'body')
        self.assertEqual(writer.parse_blocks('**Just bold**', infer_headings=True)[0].kind, 'heading')
        self.assertEqual(writer.parse_blocks('# Explicit heading')[0].kind, 'heading1')
        self.assertEqual(writer.clear_character_edits('Their tesr passed.', 'Their test passed.'), [(9, 10, 't')])
        self.assertIsNone(writer.clear_character_edits('Their plan passed.', 'Their test passed.'))

    def test_live_repair_checks_earlier_text_and_leaves_ambiguous_review_unchanged(self):
        class Range:
            def __init__(self, doc, first, last):
                self.doc, self.Start, self.End = doc, first, last

            @property
            def Text(self):
                return self.doc.text[self.Start:self.End]

            @Text.setter
            def Text(self, value):
                self.doc.text = self.doc.text[:self.Start] + value + self.doc.text[self.End:]

        class Word:
            def __init__(self, text):
                self.text = text
                self.Tables = Mock(Count=0)
                self.Paragraphs = Mock(Count=2, side_effect=self.paragraph)

            def Range(self, first, last):
                return Range(self, first, last)

            def paragraph(self, number):
                boundary = self.text.index('\r') + 1
                segment = (0, boundary) if number == 1 else (boundary, len(self.text))
                return Mock(Range=self.Range(*segment))

        intended = ['Their test passed.', 'The trial ended.']
        doc = Word('Their tesr passed.\rThe trial endedd.\r')
        self.assertTrue(writer.repair_live_text(doc, intended, []))
        self.assertEqual(doc.text, '\r'.join(intended) + '\r')
        doc = Word('Their tesr passed.\rThe writers disagree.\r')
        before = doc.text
        self.assertFalse(writer.repair_live_text(doc, intended, []))
        self.assertEqual(doc.text, before)

    def test_start_checks_halfway_and_before_references(self):
        blocks = writer.parse_blocks('One two three four five six seven eight.\n\n## References\n\nEntry.')
        plan = writer.serialize_plan(INFO, blocks, 0)
        state = dict(step=0, offset=0, done=0, essay_done=0, coffee_taken=False)
        timings = dict(letter_delay=0, variation=False, sentence_pause=0,
                       correction_mode='Off', coffee_enabled=False)
        doc = Mock()
        doc.Content.End = 1
        checks = []

        def word_range(start, end):
            result = Mock()
            result.InsertBefore.side_effect = lambda value: setattr(result, 'End', end + len(value))
            return result

        doc.Range.side_effect = word_range
        with patch.object(writer, 'insert_word_text', side_effect=lambda _, position, text, *_args: position + len(text)):
            self.assertTrue(writer.play_typing_plan(
                doc, None, INFO, blocks, plan, state, timings,
                [threading.Event() for _ in range(3)], Mock(),
                lambda position: checks.append(writer.expected_live_text(plan, position)), str(self.path)))
        self.assertTrue(any('One two three four five ' in text and 'six' not in text for text in checks))
        self.assertTrue(any('seven eight.' in text and 'References' not in text for text in checks))

    @unittest.skipUnless(WITH_WORD, 'requires desktop Word and pywin32')
    def test_native_export(self):
        writer.export_document(self.path, INFO, self.blocks)
        self.check_document()

    @unittest.skipUnless(WITH_WORD, 'requires desktop Word and pywin32')
    def test_native_table_spans_pages(self):
        source = '| Row | Text |\n| --- | --- |\n' + '\n'.join(
            f'| {index} | A row that must survive pagination |' for index in range(150))
        blocks = writer.parse_blocks(source, INFO['title'])
        writer.export_document(self.path, INFO, blocks)
        with writer.word_application(visible=False) as word:
            doc = word.Documents.Open(str(self.path), ReadOnly=True, AddToRecentFiles=False)
            try:
                doc.Repaginate()
                table = doc.Tables(1)
                self.assertEqual(table.Rows.Count, 151)
                self.assertGreater(table.Cell(151, 1).Range.Information(3),
                                   table.Cell(1, 1).Range.Information(3))
                self.assertTrue(table.Rows(1).HeadingFormat)
            finally:
                doc.Close(SaveChanges=0)

    @unittest.skipUnless(WITH_WORD, 'requires desktop Word and pywin32')
    def test_interrupt_native_table_creation(self):
        stop = threading.Event()
        original_insert = writer.insert_word_text

        def interrupt(*args):
            result = original_insert(*args)
            stop.set()
            return result

        with writer.word_application(visible=False) as word:
            doc = writer.new_word_document(word, INFO, self.blocks)
            doc.SaveAs2(str(self.path), FileFormat=16)
            before = self.path.read_bytes()
            with patch.object(writer, 'insert_word_text', side_effect=interrupt):
                self.assertFalse(writer.materialize_native_tables(doc, self.blocks, stop, pace_from=0))
            doc.Close(SaveChanges=0)
            self.assertEqual(self.path.read_bytes(), before)
            self.assertEqual(len(Document(self.path).tables), 0)

    @unittest.skipUnless(WITH_WORD, 'requires desktop Word and pywin32')
    def test_native_table_keeps_the_same_active_document_and_window(self):
        original_insert = writer.insert_word_text
        with writer.word_application(visible=True) as word:
            doc = writer.new_word_document(word, INFO, self.blocks)
            doc.SaveAs2(str(self.path), FileFormat=16)
            doc.Activate()
            identity = word.ActiveDocument.FullName, word.ActiveWindow.Hwnd

            def insert(document, *args):
                self.assertEqual((word.ActiveDocument.FullName, word.ActiveWindow.Hwnd), identity)
                return original_insert(document, *args)

            try:
                with patch.object(writer, 'insert_word_text', side_effect=insert):
                    self.assertTrue(writer.materialize_native_tables(
                        doc, self.blocks, threading.Event(), pace_from=0))
                self.assertEqual((word.ActiveDocument.FullName, word.ActiveWindow.Hwnd), identity)
                doc.Save()
            finally:
                doc.Close(SaveChanges=0)
        self.check_document()


if __name__ == '__main__':
    unittest.main()
