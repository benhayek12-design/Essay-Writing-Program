"""Essay Writer V19 — APA-style document export and live typing in Word.

Windows + desktop Microsoft Word are required for live typing.
Install: py -m pip install python-docx pywin32
Run:     Open_Essay_Writer_V19.cmd

Formatting: **bold**, *italic*, [link](https://example.com), ## heading,
::center::Centered line, and numbered lists like 1. Item.
"""
import json
import os
import posixpath
import queue
import random
import re
import secrets
import shutil
import threading
import time
import tempfile
import traceback
import zipfile
import hashlib
import xml.etree.ElementTree as ET
from collections import Counter, deque
from contextlib import contextmanager, nullcontext
from copy import copy
from datetime import datetime, timezone
from difflib import SequenceMatcher
from io import BytesIO
import tkinter as tk
from dataclasses import dataclass
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk
from tkinter import font as tkfont
from urllib.parse import unquote, urlsplit

from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.opc.part import XmlPart
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt
from lxml import etree


@dataclass
class Part:
    text: str
    bold: bool = False
    italic: bool = False
    link: str | None = None


@dataclass
class Block:
    kind: str  # body, heading, center, references_title, reference, list
    parts: list
    table: list | None = None
    table_parts: list | None = None
    table_alignment: tuple = ()
    alignment: int | None = None
    outline: int = 10
    page_before: bool = False
    paragraph_metrics: dict | None = None


IMPORTED_LINK = r'\[\[word-link:("(?:[^"\\]|\\.)*"),("(?:[^"\\]|\\.)*")\]\]'
IMPORTED_LINK_PATTERN = re.compile(IMPORTED_LINK)
MARKUP = re.compile(IMPORTED_LINK + r'|\*\*.+?\*\*|(?<!\*)\*[^*\n]+?\*(?!\*)|\[[^\]]+\]\(https?://[^)]+\)')
LIST_PATTERN = re.compile(r'^\s*(?:\d+\\?\.|[-•])\s+')
URL_PATTERN = re.compile(r'\b(?:https?://|www\.)[^\s<>"“”]+', re.IGNORECASE)
TABLE_PREFIX = '::table::'
WORD_PARAGRAPH_PREFIX = '::word-paragraph::'
TABLE_MARKER = re.compile(r'::essay-table-[0-9a-f]{64}::')
CELL_ALIGNMENT = {'left': WD_ALIGN_PARAGRAPH.LEFT, 'center': WD_ALIGN_PARAGRAPH.CENTER,
                  'right': WD_ALIGN_PARAGRAPH.RIGHT}
WORD_TOKENS = re.compile(r"\w+(?:['’\-]\w+)*|[^\w\s]|\s+")
STRAIGHT_APOSTROPHE = re.compile(r"(?<=[^\W\d_])'(?=[^\W\d_])")
REFERENCES_HEADING = re.compile(r'^\s*(?:#{1,3}\s+)?\*{0,2}\s*References\s*\*{0,2}\s*$',
                                 re.IGNORECASE)
APA_DATE = r'(?:(?:1[5-9]|20|21)\d{2}[A-Za-z]{0,2}\b|n\.\s*d\.|in press\b)'
AUTHOR_NAME = r"[A-Z][\w'’\-]*"
NARRATIVE_NAME = rf'\b{AUTHOR_NAME}(?:\s+(?:and|&)\s+{AUTHOR_NAME}|\s+et al\.)?'
PARENTHETICAL = r'\((?:[^()\n]|\([^()\n]*\))*?\b{}(?:[^()\n]|\([^()\n]*\))*\)'
APA_CITATION = re.compile(PARENTHETICAL.format(APA_DATE), re.IGNORECASE)
NARRATIVE_AUTHOR = re.compile(rf'{NARRATIVE_NAME}\s*\({APA_DATE}')
REFERENCE_ENTRY = re.compile(rf'^\s*{AUTHOR_NAME},\s+[A-Z]\.[^()\n]*\({APA_DATE}[^()\n]*\)(?:\.|\s*$)')

# Earlier sittings need the original punctuation and boundaries to resume at the saved step.
LEGACY_AUTHOR_DATE = re.compile(r'\([^()\n]*\b(?:19|20)\d{2}[a-z]?\b[^()\n]*\)')
V8_DATE = r'(?:(?:1[5-9]|20|21)\d{2}[a-z]?\b|n\.\s*d\.|in press\b)'
V8_CITATION = re.compile(PARENTHETICAL.format(V8_DATE), re.IGNORECASE)
V8_NARRATIVE = re.compile(rf'{NARRATIVE_NAME}(?=\s*\({V8_DATE})')
QUOTED_TEXT = re.compile(r'''"[^"]*"|“[^”]*”|(?<![^\s([{—–])'(?=\S).*?'(?!\w)|‘.*?’(?!\w)''',
                         re.DOTALL)
PROSE_APOSTROPHE = re.compile(r"(?<=[^\W\d_])'(?=[^\W\d_])|(?<=s)'(?!\w)", re.IGNORECASE)


def url_spans(text, *, trim_markup=True):
    """Yield complete URLs, leaving surrounding punctuation to the typing engine."""
    for match in URL_PATTERN.finditer(text):
        start = match.start()
        link = match.group()
        while link:
            trimmed = link.rstrip('.,;:!?' + ('*' if trim_markup else ''))
            if trimmed and any(trimmed.endswith(close) and trimmed.count(close) > trimmed.count(open_)
                               for open_, close in ('()', '[]', '{}')):
                trimmed = trimmed[:-1]
            if start and text[start - 1] in "'‘" and trimmed.endswith(("'", '’')):
                trimmed = trimmed[:-1]
            if trimmed == link:
                break
            link = trimmed
        if link:
            yield start, start + len(link)


def smarten_essay_apostrophes(raw, title='', *, legacy=False, tables=True, infer_headings=False,
                              legacy_citations=False):
    """Use typographic apostrophes in prose and preserve source text."""
    lines = raw.splitlines(keepends=True)
    protected_lines = set()
    if not legacy and tables:
        for first, (end, _, _) in markdown_table_spans([line.rstrip('\r\n') for line in lines]).items():
            protected_lines.update(range(first, end))
    prose = ''.join(re.sub(r'[^\r\n]', ' ', line)
                    if tables and (index in protected_lines or line.startswith((TABLE_PREFIX, WORD_PARAGRAPH_PREFIX))) else line
                    for index, line in enumerate(lines))
    prose = IMPORTED_LINK_PATTERN.sub(lambda match: ' ' * len(match[0]), prose)
    quotes = iter(QUOTED_TEXT.finditer(prose)) if not legacy else iter(())
    quote = next(quotes, None)
    offset = 0
    for i, line in enumerate(lines):
        start_of_line = offset
        offset += len(line)
        if not legacy and tables and (i in protected_lines or line.startswith((TABLE_PREFIX, WORD_PARAGRAPH_PREFIX))):
            continue
        if title and strip_formatting(parts_from_markdown(line.strip())).casefold() == title.casefold():
            continue
        if REFERENCES_HEADING.fullmatch(line):
            break
        if legacy:
            protected = list(url_spans(line))
            protected.extend(match.span() for match in LEGACY_AUTHOR_DATE.finditer(line))
        else:
            protected = research_spans(line, legacy_citations=legacy_citations)
            protected.extend(match.span() for match in IMPORTED_LINK_PATTERN.finditer(line))
            while quote is not None and quote.start() < offset:
                protected.append((quote.start() - start_of_line, quote.end() - start_of_line))
                if quote.end() > offset:
                    break
                quote = next(quotes, None)
            blocks = parse_blocks(line, title, tables=False, infer_headings=infer_headings)
            if (not blocks or blocks[0].kind not in ('body', 'list') or
                    line.lstrip().startswith('>') or (tables and line.lstrip().startswith('|'))):
                continue
        pattern = STRAIGHT_APOSTROPHE if legacy else PROSE_APOSTROPHE
        lines[i] = pattern.sub(
            lambda match: "'" if any(start <= match.start() < end for start, end in protected) else '’',
            line,
        )
    return ''.join(lines)


def parts_from_markdown(text, *, legacy=False, native_link_labels=False):
    """Turn simple Markdown into Word runs without losing spaces or punctuation."""
    text = text.replace(r'\.', '.') if legacy else re.sub(r'^(\s*\d+)\\\.(?=\s)', r'\1.', text)
    parts = []
    last = 0
    protected = list(url_spans(text, trim_markup=False)) if not legacy else []
    for match in MARKUP.finditer(text):
        if any(first <= match.start() < end for first, end in protected):
            continue
        if match.start() > last:
            parts.append(Part(text[last:match.start()]))
        token = match.group()
        if token.startswith('[[word-link:'):
            label, target = map(json.loads, match.groups())
            parts.append(Part(label, link=target))
        elif token.startswith('**'):
            parts.append(Part(token[2:-2], bold=True))
        elif token.startswith('*'):
            parts.append(Part(token[1:-1], italic=True))
        elif token.startswith('['):
            label, url = token[1:].split('](', 1)
            if native_link_labels and list(hyperlink_spans(url[:-1])) == [(0, len(url) - 1, url[:-1])]:
                parts.append(Part(label, link=url[:-1]))
            else:
                # If link text is descriptive, preserve its URL in parentheses.
                parts.append(Part(label if label == url[:-1] else label + ' (' + url[:-1] + ')'))
        last = match.end()
    if last < len(text):
        parts.append(Part(text[last:]))
    return parts or [Part('')]


def strip_formatting(parts):
    return ''.join(p.text for p in parts).strip()


def parse_blocks(raw, title='', *, legacy=False, tables=True, infer_headings=False,
                 infer_references=False):
    """Preserve each pasted paragraph, even when Word supplies just one newline.

    A blank line is optional. This matters when copying directly from Word.
    Markdown headings, centered text, and references receive their own paragraphs.
    """
    blocks = []
    references_started = False
    lines = raw.replace('\r\n', '\n').replace('\r', '\n').split('\n')
    markdown_tables = markdown_table_spans(lines) if tables and not legacy else {}
    skip_until = 0
    for index, raw_line in enumerate(lines):
        if index < skip_until:
            continue
        if index in markdown_tables:
            skip_until, cells, alignment = markdown_tables[index]
            parts = [[parts_from_markdown(cell, native_link_labels=True) for cell in row] for row in cells]
            rows = [[''.join(part.text for part in cell).replace('\v', '\n') for cell in row]
                    for row in parts]
            blocks.append(Block('body', [Part(table_marker(rows))], rows, parts, alignment))
            continue
        line = raw_line.strip() if legacy else raw_line
        if not line.strip():
            continue
        if not legacy and line.startswith(WORD_PARAGRAPH_PREFIX):
            try:
                record = json.loads(line[len(WORD_PARAGRAPH_PREFIX):])
                parts = [Part(*values) for values in record['runs']]
                metrics = record.get('metrics')
                if (metrics and index == 0 and title and
                        strip_formatting(parts).casefold() == title.strip().casefold()):
                    continue
                blocks.append(Block('body', parts, paragraph_metrics=metrics, alignment=record['alignment'],
                                    outline=record['outline'], page_before=record['page_before']))
            except (ValueError, TypeError, KeyError) as exc:
                raise ValueError('An imported Word paragraph record is incomplete. Re-import the source document.') from exc
            continue
        if tables and not legacy and line.startswith(TABLE_PREFIX):
            rows = parse_table_rows(line[len(TABLE_PREFIX):])
            cell_parts = []
            for row in rows:
                cell_parts.append([])
                for index, cell in enumerate(row):
                    source = cell if isinstance(cell, str) else cell[0]
                    parts = imported_cell_parts(source)
                    cell_parts[-1].append(parts)
                    plain = ''.join(part.text for part in parts)
                    if isinstance(cell, str):
                        row[index] = plain
                    else:
                        cell[0] = plain
            linked = any(part.link for row in cell_parts for cell in row for part in cell)
            blocks.append(Block('body', [Part(table_marker(rows))], table=rows,
                                table_parts=cell_parts if linked else None))
            continue
        if tables and not legacy and line.lstrip().startswith('|'):
            blocks.append(Block('reference' if references_started else 'body', [Part(line)]))
            continue
        parts = parts_from_markdown(line, legacy=legacy)
        plain = strip_formatting(parts)
        if not plain:
            continue
        if plain.casefold() == title.strip().casefold() and not blocks:
            continue  # The essay title is supplied separately on page 2.
        heading = re.match(r'^(#{1,3})[ \t]+', line)
        if (legacy or infer_references) and REFERENCES_HEADING.fullmatch(line):
            if not legacy and heading:
                parts = parts_from_markdown(line[heading.end():])
            kind = 'references_title'
            references_started = True
        elif line.startswith('::center::'):
            parts = parts_from_markdown(line[len('::center::'):].strip(), legacy=legacy)
            kind = 'center'
        elif heading:
            parts = parts_from_markdown(line[heading.end():], legacy=legacy)
            kind = 'heading' if legacy else f'heading{len(heading[1])}'
        elif references_started:
            kind = 'reference'
        elif LIST_PATTERN.match(line):
            if not legacy and re.match(r'^\s*-\s+', line):
                parts = parts_from_markdown(re.sub(r'^\s*-\s+', '• ', line, count=1))
            kind = 'list'
        elif ((legacy or infer_headings) and len(plain) <= 110 and len(parts) == 1 and parts[0].bold
              and not re.search(r'[.!?]["”’)]*$', plain)):
            kind = 'heading'
        else:
            kind = 'body'
        blocks.append(Block(kind, parts))
    return blocks


def table_json(rows):
    return json.dumps(rows, ensure_ascii=True, separators=(',', ':'))


def markdown_table_row(line):
    """Split unescaped pipes and remove optional outer delimiters."""
    if line.startswith(('    ', '\t')):
        return None
    line = line.strip()
    tokens = re.findall(r'\\.|[|]|[^\\|]+|\\', line)
    cells = ['']
    for token in tokens:
        if token == '|':
            cells.append('')
        else:
            cells[-1] += '|' if token == r'\|' else token
    if len(cells) == 1:
        return None
    if tokens[0] == '|':
        cells.pop(0)
    if tokens[-1] == '|':
        cells.pop()
    return [cell.strip() for cell in cells] or None


def markdown_table_spans(lines):
    """Return complete, unambiguous table runs, keyed by header line."""
    tables = {}
    index = 0
    fenced = False
    while index < len(lines):
        if re.match(r'^\s*(?:```|~~~)', lines[index]):
            fenced = not fenced
        header = markdown_table_row(lines[index]) if not fenced else None
        separator = markdown_table_row(lines[index + 1]) if header and index + 1 < len(lines) else None
        if not separator or not all(re.fullmatch(r':?-{3,}:?', cell) for cell in separator):
            index += 1
            continue
        end = index + 2
        rows = [header]
        while end < len(lines) and (row := markdown_table_row(lines[end])) is not None:
            rows.append(row)
            end += 1
        if len(rows) > 1 and len(separator) <= 63 and all(len(row) == len(separator) for row in rows):
            align = tuple('center' if cell.startswith(':') and cell.endswith(':') else
                          'right' if cell.endswith(':') else 'left' for cell in separator)
            tables[index] = (end, rows, align)
        index = end
    return tables


def table_marker(rows):
    return '::essay-table-' + source_digest(table_json(rows)) + '::'


def parse_table_rows(source):
    try:
        rows = json.loads(source)
        if not isinstance(rows, list) or not rows:
            raise ValueError
        for row in rows:
            if not isinstance(row, list) or not row:
                raise ValueError
            for cell in row:
                if isinstance(cell, str):
                    continue
                if (not isinstance(cell, list) or len(cell) != 3 or not isinstance(cell[0], str) or
                        type(cell[1]) is not int or not 1 <= cell[1] <= 63 or
                        cell[2] not in ('', 'restart', 'continue')):
                    raise ValueError
            if sum(1 if isinstance(cell, str) else cell[1] for cell in row) > 63:
                raise ValueError
    except ValueError:
        raise ValueError('A table needs valid rows and cell text. Check the table line or reimport the Word file.') from None
    return rows


def imported_cell_parts(text):
    parts = []
    offset = 0
    for match in IMPORTED_LINK_PATTERN.finditer(text):
        if offset < match.start():
            parts.append(Part(text[offset:match.start()]))
        label, target = map(json.loads, match.groups())
        parts.append(Part(label, link=target))
        offset = match.end()
    if offset < len(text):
        parts.append(Part(text[offset:]))
    return parts


def imported_paragraph_text(paragraph, namespace, relationships):
    fragments = []
    offset = 0
    text = docx_paragraph_text(paragraph, namespace)
    # Measure starts from direct run/container order, without matching labels by text.
    for child in paragraph:
        label = docx_paragraph_text(paragraph, namespace, within=child)
        offset += len(label)
        if child.tag == namespace + 'hyperlink' and label:
            relationship = relationships.get(child.get(qn('r:id')))
            if relationship is not None and relationship.is_external:
                target = relationship.target_ref
                anchor = child.get(namespace + 'anchor')
                if anchor and '#' not in target:
                    target += '#' + anchor
                label = '[[word-link:' + json.dumps(label) + ',' + json.dumps(target) + ']]'
        fragments.append(label)
    return ''.join(fragments) if offset == len(text) else text


def word_table_rows(table, namespace, relationships=None):
    rows = []
    for row in table.findall(namespace + 'tr'):
        cells = []
        for cell in row.findall(namespace + 'tc'):
            if cell.find(namespace + 'tbl') is not None:
                raise ValueError('Nested Word tables are unsupported. Move the inner table outside its cell before importing.')
            text = '\n'.join(imported_paragraph_text(p, namespace, relationships) if relationships is not None
                             else docx_paragraph_text(p, namespace) for p in cell.findall(namespace + 'p'))
            span = cell.find(f'{namespace}tcPr/{namespace}gridSpan')
            merge = cell.find(f'{namespace}tcPr/{namespace}vMerge')
            width = int(span.get(namespace + 'val')) if span is not None else 1
            mode = merge.get(namespace + 'val', 'continue') if merge is not None else ''
            cells.append([text, width, mode] if width != 1 or mode else text)
        for tag, before in (('gridBefore', True), ('gridAfter', False)):
            omitted = row.find(f'{namespace}trPr/{namespace}{tag}')
            if omitted is not None:
                blanks = [''] * int(omitted.get(namespace + 'val'))
                cells = blanks + cells if before else cells + blanks
        rows.append(cells)
    return rows


def import_legacy_docx_text(path):
    """Convert a Word document into editable, paragraph-preserving Markdown."""
    doc = Document(path)
    lines = []
    paragraphs = iter(doc.paragraphs)
    for element in doc._element.body:
        if element.tag == qn('w:tbl'):
            namespace = '{' + etree.QName(element).namespace + '}'
            source = table_json(word_table_rows(element, namespace, doc.part.rels))
            parse_table_rows(source)
            lines.append(TABLE_PREFIX + source)
            continue
        if element.tag != qn('w:p'):
            continue
        para = next(paragraphs)
        if not para.text.strip():
            continue
        # Keep Word's manual line breaks distinct from the editor's paragraph breaks.
        namespace = '{' + etree.QName(element).namespace + '}'
        text = imported_paragraph_text(element, namespace, doc.part.rels).replace('\n', '\v')
        # Recognize bold section headings, preserving other paragraphs exactly.
        if text.casefold() == 'references':
            lines.append('**References**')
            continue
        style_name = para.style.name if para.style is not None else ''
        heading = re.fullmatch(r'(?:APA )?Heading ([123])', style_name, re.IGNORECASE)
        if heading:
            lines.append('#' * int(heading[1]) + ' ' + text)
            continue
        if (len(text) <= 110 and not IMPORTED_LINK_PATTERN.search(text) and para.runs and
                all((r.bold or not r.text.strip()) for r in para.runs)):
            lines.append('**' + text + '**')
            continue
        if para.alignment == WD_ALIGN_PARAGRAPH.CENTER:
            lines.append('::center::' + text)
            continue
        # Keep the text intact. A clear paragraph boundary is more important
        # than run-by-run Markdown conversion, which can shift punctuation.
        lines.append(text)
    return '\n\n'.join(lines)


def word_style_chain(style):
    seen = set()
    while style is not None and style.style_id not in seen:
        seen.add(style.style_id)
        yield style
        style = style.base_style


def imported_paragraph_metrics(para, styles):
    """Resolve each spacing and indent attribute from defaults through direct formatting."""
    defaults = para.part.styles.element.find(
        f"{qn('w:docDefaults')}/{qn('w:pPrDefault')}/{qn('w:pPr')}")
    metrics = dict(left=0, right=0, first=0, before=0, after=0, line=240, rule='auto')
    for props in (defaults, *(style._element.pPr for style in reversed(styles)), para._p.pPr):
        if props is None:
            continue
        ind = props.find(qn('w:ind'))
        if ind is not None:
            for attr, key in (('left', 'left'), ('start', 'left'), ('right', 'right'), ('end', 'right'),
                              ('firstLine', 'first'), ('hanging', 'first')):
                value = ind.get(qn('w:' + attr))
                if value is not None:
                    metrics[key] = int(value) * (-1 if attr == 'hanging' else 1)
        spacing = props.find(qn('w:spacing'))
        if spacing is not None:
            for attr in ('before', 'after', 'line'):
                value = spacing.get(qn('w:' + attr))
                if value is not None:
                    metrics[attr] = int(value)
            metrics['rule'] = spacing.get(qn('w:lineRule'), metrics['rule'])
    return metrics


def imported_word_paragraph(para):
    styles = list(word_style_chain(para.style))

    def property_value(name):
        for node in (para._p, *(style._element for style in styles)):
            prop = node.find(f"{qn('w:pPr')}/{qn('w:' + name)}")
            if prop is not None:
                return prop.get(qn('w:val'), '1')
        return None

    alignment = {'center': 1, 'right': 2, 'end': 2, 'both': 3, 'distribute': 4}.get(
        property_value('jc'), 0)
    level = property_value('outlineLvl')
    outline = int(level) + 1 if level is not None else 10
    page_before = property_value('pageBreakBefore') not in (None, '0', 'false', 'off')
    records = [{'alignment': alignment, 'outline': outline, 'page_before': page_before, 'runs': []}]
    for item in para.iter_inner_content():
        target = item.url if hasattr(item, 'runs') else None
        for run in item.runs if hasattr(item, 'runs') else (item,):
            fonts = [run.font, *(style.font for style in word_style_chain(run.style)),
                     *(style.font for style in styles)]
            bold, italic = (next((bool(value) for font in fonts
                                  if (value := getattr(font, name)) is not None), False)
                            for name in ('bold', 'italic'))
            pieces = []
            for node in run._element:
                tag = etree.QName(node).localname
                if tag == 'br' and node.get(qn('w:type')) == 'page':
                    if pieces:
                        records[-1]['runs'].append([''.join(pieces), bold, italic, target or None])
                        pieces.clear()
                    if records[-1]['runs'] or records[-1]['page_before']:
                        records.append({'alignment': alignment, 'outline': outline,
                                        'page_before': True, 'runs': []})
                    else:
                        records[-1]['page_before'] = True
                elif tag == 't':
                    pieces.append(node.text or '')
                elif tag in ('tab', 'br', 'cr', 'noBreakHyphen', 'softHyphen'):
                    pieces.append({'tab': '\t', 'br': '\v', 'cr': '\v',
                                   'noBreakHyphen': '\u2011', 'softHyphen': '\u00ad'}[tag])
            if pieces:
                records[-1]['runs'].append([''.join(pieces), bold, italic, target or None])
    metrics = imported_paragraph_metrics(para, styles)
    for record in records:
        record['metrics'] = metrics
    return [WORD_PARAGRAPH_PREFIX + json.dumps(record, ensure_ascii=False) for record in records]


def import_docx_text(path):
    """Store native paragraph formatting alongside the editable source."""
    doc = Document(path)
    paragraphs = iter(doc.paragraphs)
    lines = []
    for element in doc._element.body:
        if element.tag == qn('w:p'):
            lines.extend(imported_word_paragraph(next(paragraphs)))
        elif element.tag == qn('w:tbl'):
            namespace = '{' + etree.QName(element).namespace + '}'
            source = table_json(word_table_rows(element, namespace, doc.part.rels))
            parse_table_rows(source)
            lines.append(TABLE_PREFIX + source)
    return '\n'.join(lines)


APA_STYLES = {
    'cover': 'APA Cover', 'cover_title': 'APA Cover Title',
    'essay_title': 'APA Essay Title', 'first_page_title': 'APA First Page Title',
    'body': 'APA Body', 'center': 'APA Center',
    'heading': 'APA Heading 1', 'heading1': 'APA Heading 1',
    'heading2': 'APA Heading 2', 'heading3': 'APA Heading 3',
    'references_title': 'APA References Title', 'reference': 'APA Reference',
    'list': 'APA List', 'page_number': 'APA Page Number',
}
CENTERED_ROLES = {'cover', 'cover_title', 'essay_title', 'first_page_title', 'center', 'heading', 'heading1',
                  'references_title'}
BOLD_ROLES = {'cover_title', 'essay_title', 'first_page_title', 'heading', 'heading1', 'heading2', 'heading3',
              'references_title'}
PAGE_BREAK_ROLES = {'essay_title', 'references_title'}
FIRST_LINE_POINTS = {'body': 36, 'reference': -36, 'list': -18}
HEADING_LEVELS = {'heading1': 1, 'heading2': 2, 'heading3': 3, 'references_title': 1}


def set_paragraph_format(style, kind):
    paragraph = style.paragraph_format
    paragraph.line_spacing = 2
    paragraph.space_before = paragraph.space_after = Pt(0)
    paragraph.alignment = (WD_ALIGN_PARAGRAPH.RIGHT if kind == 'page_number' else
                           WD_ALIGN_PARAGRAPH.CENTER if kind in CENTERED_ROLES else
                           WD_ALIGN_PARAGRAPH.LEFT)
    paragraph.page_break_before = kind in PAGE_BREAK_ROLES
    paragraph.left_indent = Pt(36 if kind in ('reference', 'list') else 0)
    paragraph.first_line_indent = Pt(FIRST_LINE_POINTS.get(kind, 0))
    paragraph.keep_with_next = kind in BOLD_ROLES - {'cover_title'}
    if kind in HEADING_LEVELS:
        level = OxmlElement('w:outlineLvl')
        level.set(qn('w:val'), str(HEADING_LEVELS[kind] - 1))
        style._element.get_or_add_pPr().append(level)


def set_docx_properties(doc, info):
    """Use actual export properties in a fresh fallback document."""
    props = doc.core_properties
    props.author = info.get('name', '').strip()
    props.title = info['title']
    props.created = props.modified = datetime.now(timezone.utc)
    export_fields = {qn('dc:title'), qn('dc:creator'), '{http://purl.org/dc/terms/}created', qn('dcterms:modified')}
    for child in list(props._element):
        if child.tag not in export_fields or not child.text:
            props._element.remove(child)

    package = doc.part.package
    relationship = next(rel for rel in package.rels.values()
                        if rel.reltype == RELATIONSHIP_TYPE.EXTENDED_PROPERTIES)
    starter_part = relationship.target_part
    namespace = 'http://schemas.openxmlformats.org/officeDocument/2006/extended-properties'
    extended = etree.Element('{' + namespace + '}Properties', nsmap={None: namespace})
    etree.SubElement(extended, '{' + namespace + '}Application').text = 'python-docx'
    part = XmlPart(starter_part.partname, starter_part.content_type, extended, package)
    package.rels.add_relationship(relationship.reltype, part, relationship.rId)


def set_word_properties(doc, info):
    """Use the title and author supplied on the title page."""
    for name, value in (('Title', info['title']), ('Author', info.get('name', '').strip())):
        if value:
            try:
                doc.BuiltInDocumentProperties(name).Value = value
            except Exception:
                pass  # Some installations restrict editing built-in properties.


def cover_blank_count(info):
    return info.get('cover_blank_count', 3) if info.get('include_title_page', True) else 0


def title_page_lines(info):
    if not info.get('include_title_page', True):
        return []
    return [(info['title'], True)] + [(info[field], False) for field in INFO_FIELDS if info.get(field)]


def document_layout(info, blocks, blank_titles=False):
    cover = title_page_lines(info)
    layout = [Block('cover', []) for _ in range(cover_blank_count(info))]
    layout.extend(Block('cover_title' if bold else 'cover', [] if blank_titles else [Part(value)])
                  for value, bold in cover)
    kind = 'essay_title' if cover else 'first_page_title'
    layout.append(Block(kind, [] if blank_titles else [Part(info['title'])]))
    return [*layout, *blocks]


def expected_document_lines(info, blocks, *, legacy=False):
    return ([] if legacy else [''] * cover_blank_count(info)) + [
        text for text, _ in title_page_lines(info)] + [info['title']] + [
        ''.join(part.text for part in block.parts).replace('\v', '\n') for block in blocks]


def hyperlink_spans(text):
    for first, last in url_spans(text, trim_markup=False):
        url = text[first:last]
        target = 'https://' + url if url.lower().startswith('www.') else url
        try:
            parsed = urlsplit(target)
            if parsed.scheme.lower() in ('http', 'https') and parsed.hostname:
                yield first, last, target
        except ValueError:
            continue


def expected_document_links(info, blocks):
    return [target for block in document_layout(info, blocks)
            for _, _, target in part_links(block.parts)] + [
                target for block in blocks if block.table_parts is not None
                for row in block.table_parts for cell in row for _, _, target in part_links(cell)]


def part_links(parts):
    """Find explicit Markdown hyperlinks and visible URLs in their final text ranges."""
    position = 0
    explicit = []
    for part in parts:
        end = position + len(part.text)
        if part.link and end > position:
            explicit.append((position, end, part.link))
        position = end
    visible = hyperlink_spans(''.join(part.text for part in parts))
    return sorted(explicit + [span for span in visible
                              if not any(span[0] < end and first < span[1] for first, end, _ in explicit)])


def write_body_paragraph(paragraph, block):
    """Add formatted fallback runs and native external links for the same layout."""
    line = ''.join(part.text for part in block.parts)
    links = part_links(block.parts)
    boundaries = sorted({offset for first, last, _ in links for offset in (first, last)})
    elements = {}
    position = 0
    for part in block.parts:
        end = position + len(part.text)
        edges = [position, *(offset for offset in boundaries if position < offset < end), end]
        for first, last in zip(edges, edges[1:]):
            if first == last:
                continue
            run = paragraph.add_run(line[first:last].replace('\v', '\n'))
            if part.bold or block.kind in BOLD_ROLES:
                run.bold = True
            if part.italic or block.kind == 'heading3':
                run.italic = True
            link = next((item for item in links if item[0] <= first < item[1]), None)
            if link is not None:
                anchor = elements.get(link)
                if anchor is None:
                    anchor = OxmlElement('w:hyperlink')
                    anchor.set(qn('r:id'), paragraph.part.relate_to(
                        link[2], RELATIONSHIP_TYPE.HYPERLINK, is_external=True))
                    run._element.addprevious(anchor)
                    elements[link] = anchor
                anchor.append(run._element)
        position = end


def create_document(path, info, blocks, complete=True, blank_titles=False):
    """Build an APA-style DOCX using actual Word paragraph formatting."""
    doc = Document()
    sec = doc.sections[0]
    sec.top_margin = sec.bottom_margin = sec.left_margin = sec.right_margin = Inches(1)
    sec.header_distance = Inches(0.5)
    normal = doc.styles['Normal']
    normal.font.name = info['font']
    normal.font.size = Pt(info['size'])
    normal.paragraph_format.line_spacing = 2
    normal.paragraph_format.space_before = Pt(0)
    normal.paragraph_format.space_after = Pt(0)

    if info.get('page_numbers'):
        header = sec.header.paragraphs[0]
        field = OxmlElement('w:fldSimple')
        field.set(qn('w:instr'), 'PAGE')
        header._p.append(field)

    add_docx_styles(doc, info)
    for kind in CENTERED_ROLES:
        doc.styles[APA_STYLES[kind]].next_paragraph_style = doc.styles[APA_STYLES['body']]
    if info.get('page_numbers'):
        header.style = APA_STYLES['page_number']
    layout = document_layout(info, blocks if complete else [Block('body', [])], blank_titles)
    write_docx_blocks(doc, layout)
    set_docx_properties(doc, info)
    doc.save(path)


def add_docx_styles(doc, info):
    for kind, name in APA_STYLES.items():
        if kind == 'heading' or name in doc.styles:
            continue
        style = doc.styles.add_style(name, WD_STYLE_TYPE.PARAGRAPH)
        style.base_style = doc.styles['Normal']
        style.font.name, style.font.size = info['font'], Pt(info['size'])
        style.font.bold = kind in BOLD_ROLES
        style.font.italic = kind == 'heading3'
        set_paragraph_format(style, kind)


def write_docx_blocks(doc, blocks, *, before=None):
    for block in blocks:
        if block.table_parts is not None and rectangular_table(block.table):
            table = doc.add_table(rows=len(block.table), cols=len(block.table[0]))
            element = table._tbl
            table.style = 'Table Grid'
            table.autofit = False
            header = OxmlElement('w:tblHeader')
            table.rows[0]._tr.get_or_add_trPr().append(header)
            for row_index, (word_row, row) in enumerate(zip(table.rows, block.table_parts)):
                for column, (cell, parts) in enumerate(zip(word_row.cells, row)):
                    paragraph = cell.paragraphs[0]
                    alignment = block.table_alignment[column] if block.table_alignment else 'left'
                    paragraph.alignment = CELL_ALIGNMENT[alignment]
                    write_body_paragraph(paragraph, Block('cover_title' if row_index == 0 else 'body', parts))
        elif block.table is not None:
            element = make_word_table(
                block.table, block.table_parts,
                lambda target: doc.part.relate_to(target, RELATIONSHIP_TYPE.HYPERLINK, is_external=True))
            doc._element.body.insert_element_before(element, 'w:sectPr')
        else:
            paragraph = doc.add_paragraph(style=APA_STYLES[block.kind])
            element = paragraph._p
            if block.alignment is not None:
                paragraph.alignment = WD_ALIGN_PARAGRAPH(block.alignment)
                if block.alignment != 0 or block.outline != 10:
                    paragraph.paragraph_format.first_line_indent = Pt(0)
                if block.paragraph_metrics:
                    m = block.paragraph_metrics
                    fmt = paragraph.paragraph_format
                    fmt.left_indent, fmt.right_indent = Pt(m['left'] / 20), Pt(m['right'] / 20)
                    fmt.first_line_indent = Pt(m['first'] / 20)
                    fmt.space_before, fmt.space_after = Pt(m['before'] / 20), Pt(m['after'] / 20)
                    if m['rule'] == 'auto':
                        fmt.line_spacing = m['line'] / 240
                    else:
                        fmt.line_spacing = Pt(m['line'] / 20)
                        fmt.line_spacing_rule = (WD_LINE_SPACING.AT_LEAST if m['rule'] == 'atLeast'
                                                 else WD_LINE_SPACING.EXACTLY)
                paragraph.paragraph_format.page_break_before = block.page_before
                outline = OxmlElement('w:outlineLvl')
                outline.set(qn('w:val'), str(block.outline - 1))
                paragraph._p.get_or_add_pPr().append(outline)
            write_body_paragraph(paragraph, block)
        if before is not None:
            before.addprevious(element)


class WordUnavailable(RuntimeError):
    pass


class DocumentTextMismatch(ValueError):
    pass


@contextmanager
def word_application(visible):
    try:
        import pythoncom
        from win32com.client import DispatchEx
    except ImportError as exc:
        raise WordUnavailable('Microsoft Word and pywin32 are required. Install with: py -m pip install pywin32') from exc
    pythoncom.CoInitialize()
    word = None
    try:
        try:
            word = DispatchEx('Word.Application')
        except Exception as exc:
            if getattr(exc, 'hresult', None) in (-2147221164, -2147221005, -2147023584, -2146959355):
                raise WordUnavailable('Desktop Microsoft Word is unavailable.') from exc
            raise
        word.DisplayAlerts = 0
        word.Visible = visible
        yield word
    finally:
        try:
            if word is not None:
                word.Quit(SaveChanges=0)
        finally:
            pythoncom.CoUninitialize()


def format_word_paragraph(rng, info, kind, page_break=False):
    """Preserve the formatting convention of a resumable V18 document."""
    rng.Font.Name = info['font']
    rng.Font.Size = info['size']
    style = rng.ParagraphFormat
    style.LineSpacingRule = 2
    style.SpaceBefore = style.SpaceAfter = 0
    style.Alignment = 1 if kind in ('center', 'references_title') else 0
    style.PageBreakBefore = -1 if page_break or kind == 'references_title' else 0
    style.LeftIndent = 36 if kind in ('reference', 'list') else 0
    style.FirstLineIndent = {'body': 36, 'reference': -36, 'list': -18}.get(kind, 0)


def configure_new_word_document(word, info):
    """Create a blank Word document with the shared document-scoped APA styles."""
    doc = word.Documents.Add()
    if doc.Content.Text != '\r' or doc.Comments.Count or doc.Revisions.Count:
        raise ValueError('The default Word template contains content. A blank Word template is needed.')
    doc.TrackRevisions = False
    page = doc.PageSetup
    page.TopMargin = page.BottomMargin = page.LeftMargin = page.RightMargin = 72
    page.HeaderDistance = 36
    base = doc.Styles(-1)  # wdStyleNormal
    base.Font.Name, base.Font.Size = info['font'], info['size']
    ensure_word_styles(doc, info)
    for kind in CENTERED_ROLES:
        doc.Styles(APA_STYLES[kind]).NextParagraphStyle = APA_STYLES['body']
    if info.get('page_numbers'):
        header = doc.Sections(1).Headers(1)
        header.PageNumbers.Add(2, True)
        header.Range.Style = APA_STYLES['page_number']
    set_word_properties(doc, info)
    return doc


def ensure_word_styles(doc, info, *, missing_only=False):
    base = doc.Styles(-1)  # wdStyleNormal
    for kind, name in APA_STYLES.items():
        if kind == 'heading':
            continue
        try:
            style = doc.Styles(name)
            if missing_only:
                continue
        except Exception:
            style = doc.Styles.Add(Name=name, Type=1)  # wdStyleTypeParagraph
        style.BaseStyle = base.NameLocal
        style.AutomaticallyUpdate = False
        style.Font.Name, style.Font.Size = info['font'], info['size']
        style.Font.Bold = -1 if kind in BOLD_ROLES else 0
        style.Font.Italic = -1 if kind == 'heading3' else 0
        paragraph = style.ParagraphFormat
        paragraph.LineSpacingRule = 2  # wdLineSpaceDouble
        paragraph.SpaceBefore = paragraph.SpaceAfter = 0
        paragraph.Alignment = 2 if kind == 'page_number' else 1 if kind in CENTERED_ROLES else 0
        paragraph.PageBreakBefore = -1 if kind in PAGE_BREAK_ROLES else 0
        paragraph.LeftIndent = 36 if kind in ('reference', 'list') else 0
        paragraph.FirstLineIndent = FIRST_LINE_POINTS.get(kind, 0)
        paragraph.KeepWithNext = -1 if kind in BOLD_ROLES - {'cover_title'} else 0
        if kind in HEADING_LEVELS:
            paragraph.OutlineLevel = HEADING_LEVELS[kind]


def checked_word_range(doc, start, text, first, last):
    """Map Python text indices to positions in the Word story."""
    for size in (lambda value: len(value.encode('utf-16-le')) // 2, len):
        result = doc.Range(start + size(text[:first]), start + size(text[:last]))
        if result.Text == text[first:last]:
            return result
    raise ValueError('Word could not align a text range with the source.')


def apply_word_links(doc, blocks=(), *, first_paragraph=1, last_paragraph=None):
    """Give complete visible URLs native Word hyperlink relationships."""
    pending = deque(reversed(blocks))
    for number in range(last_paragraph or doc.Paragraphs.Count, first_paragraph - 1, -1):
        paragraph = doc.Paragraphs(number).Range
        if doc.Tables.Count and paragraph.Information(12):  # wdWithInTable
            continue
        text = paragraph.Text.rstrip('\r')
        while pending and pending[0].table is not None and pending[0].parts[0].text != text:
            pending.popleft()
        parts = pending[0].parts if pending and ''.join(part.text for part in pending[0].parts) == text else None
        if parts is not None:
            pending.popleft()
        for first, last, target in reversed(part_links(parts) if parts is not None else list(hyperlink_spans(text))):
            anchor = checked_word_range(doc, paragraph.Start, text, first, last)
            if not anchor.Hyperlinks.Count:
                doc.Hyperlinks.Add(Anchor=anchor, Address=target)


def rectangular_table(rows):
    return all(len(row) == len(rows[0]) and all(isinstance(cell, str) for cell in row) for row in rows)


def materialize_native_tables(doc, blocks, stop_event=None, *, pace_from=None,
                              letter_delay=0, control=None, character_entered=None, first_paragraph=1, last_paragraph=None):
    """Create and fill tables in the supplied Word document without switching windows."""
    slots = {}
    for block in blocks:
        if block.table is not None:
            slots.setdefault(table_marker(block.table), deque()).append(block)
    if not slots:
        return True
    replacements = []
    for index in range(first_paragraph, (last_paragraph or doc.Paragraphs.Count) + 1):
        paragraph = doc.Paragraphs(index).Range
        marker = paragraph.Text.removesuffix('\r')
        if marker in slots and slots[marker] and not paragraph.Information(12):
            replacements.append((index, slots[marker].popleft()))
    if not replacements:
        return True
    native_tables = []
    for ordinal in reversed(range(len(replacements))):
        index, block = replacements[ordinal]
        if stop_event is not None and stop_event.is_set():
            return False
        rows = block.table
        columns = len(rows[0])
        if not rectangular_table(rows):
            continue  # Imported merged tables retain their grid and merge definitions.
        paragraph = doc.Paragraphs(index).Range
        table = doc.Tables.Add(Range=paragraph, NumRows=len(rows), NumColumns=columns)
        table.Style = 'Table Grid'
        table.AutoFitBehavior(2)  # wdAutoFitWindow
        table.AutoFitBehavior(0)  # wdAutoFitFixed, keeping the page-width grid
        normal_font = doc.Styles(-1).Font
        table.Range.Font.Name = normal_font.Name
        table.Range.Font.Size = normal_font.Size
        table.Rows(1).HeadingFormat = -1
        native_tables.append((ordinal, table, block))
    for ordinal, table, block in reversed(native_tables):
        paced = pace_from is not None and ordinal >= pace_from
        for row_index, row in enumerate(block.table):
            if stop_event is not None and stop_event.is_set():
                return False
            for column, value in enumerate(row):
                if stop_event is not None and stop_event.is_set():
                    return False
                cell = table.Cell(row_index + 1, column + 1).Range
                alignment = block.table_alignment[column] if block.table_alignment else 'left'
                cell.ParagraphFormat.Alignment = int(CELL_ALIGNMENT[alignment])
                parts = block.table_parts[row_index][column] if block.table_parts is not None else [Part(value)]
                start = cursor = cell.Start
                for part in parts:
                    text = part.text.replace('\n', '\v')
                    for value_to_type in (text if paced else (text,)):
                        if not value_to_type:
                            continue
                        if paced and control is not None and not control():
                            return False
                        if stop_event is not None and stop_event.is_set():
                            return False
                        cursor = insert_word_text(doc, cursor, value_to_type,
                                                  row_index == 0 or part.bold, part.italic)
                        if paced:
                            doc.Range(cursor, cursor).Select()
                            if character_entered is not None:
                                character_entered()
                            if stop_event is not None and stop_event.wait(letter_delay):
                                return False
                if block.table_parts is not None:
                    text = value.replace('\n', '\v')
                    for first, last, target in reversed(part_links(parts)):
                        anchor = checked_word_range(doc, start, text, first, last)
                        doc.Hyperlinks.Add(Anchor=anchor, Address=target)
    if ((stop_event is not None and stop_event.is_set()) or
            (pace_from is not None and control is not None and not control())):
        return False
    return True


def insert_word_text(doc, position, value, bold, italic):
    insertion = doc.Range(position, position)
    insertion.InsertAfter(value)
    insertion.Font.Bold = -1 if bold else 0
    insertion.Font.Italic = -1 if italic else 0
    return insertion.End


def apply_word_paragraph_style(paragraph, style):
    paragraph.Style = style
    paragraph.ParagraphFormat.Reset()


def apply_word_block_style(paragraph, kind, alignment=None, outline=10, page_before=False, metrics=None):
    apply_word_paragraph_style(paragraph, APA_STYLES[kind])
    if alignment is not None:
        fmt = paragraph.ParagraphFormat
        fmt.Alignment = alignment
        fmt.OutlineLevel = outline
        fmt.PageBreakBefore = -1 if page_before else 0
        if alignment != 0 or outline != 10:
            fmt.FirstLineIndent = 0
        if metrics:
            fmt.LeftIndent = metrics['left'] / 20
            fmt.RightIndent = metrics['right'] / 20
            fmt.FirstLineIndent = metrics['first'] / 20
            fmt.SpaceBefore = metrics['before'] / 20
            fmt.SpaceAfter = metrics['after'] / 20
            line = metrics['line']
            if metrics['rule'] == 'auto' and line in (240, 360, 480):
                fmt.LineSpacingRule = {240: 0, 360: 1, 480: 2}[line]
            else:
                fmt.LineSpacingRule = {'auto': 5, 'atLeast': 3, 'exact': 4}[metrics['rule']]
                fmt.LineSpacing = line / 20


def new_word_document(word, info, blocks, blank_titles=False):
    """Lay out the document in Word, including empty slots for live typing."""
    doc = configure_new_word_document(word, info)
    layout = document_layout(info, blocks, blank_titles)
    doc.Range(0, 0).InsertAfter('\r' * (len(layout) - 1))
    for number, block in enumerate(layout, start=1):
        rng = doc.Paragraphs(number).Range
        apply_word_block_style(rng, block.kind, block.alignment, block.outline, block.page_before, block.paragraph_metrics)
        position = rng.Start
        for part in block.parts:
            if part.text:
                position = insert_word_text(
                    doc, position, part.text,
                    part.bold or block.kind in BOLD_ROLES, part.italic or block.kind == 'heading3')
    return doc


def export_document(path, info, blocks):
    created_at = datetime.now(timezone.utc)
    path = Path(path).resolve()
    original_hash = saved_file_digest(path)
    with tempfile.TemporaryDirectory(dir=path.parent) as directory:
        working = Path(directory) / path.name
        try:
            if os.name != 'nt':
                raise WordUnavailable('Desktop Word automation requires Windows.')
            with word_application(visible=False) as word:
                doc = new_word_document(word, info, blocks)
                apply_word_links(doc, blocks)
                materialize_native_tables(doc, blocks)
                doc.SaveAs2(str(working), FileFormat=16)
                doc.Close(SaveChanges=0)
            working = with_creation_timestamp(working, created_at)
            working = with_word_tables(working, blocks)
        except WordUnavailable:
            create_document(working, info, blocks)
        notes = check_saved_docx(working, expected_document_lines(info, blocks),
                                 expected_info=info, expected_links=expected_document_links(info, blocks),
                                 table_blocks=blocks)
        return notes, commit_document(path, working, original_hash)


def build_preview(info, blocks, events):
    """Generate and verify the preview without blocking Tk."""
    directory = None
    try:
        APP_DIR.mkdir(parents=True, exist_ok=True)
        directory = Path(tempfile.mkdtemp(prefix='preview_', dir=APP_DIR))
        path = directory / 'Preview.docx'
        notes, saved = export_document(path, info, blocks)
        events.put(('preview_ready', saved.path, notes))
    except Exception as exc:
        if directory is not None:
            try:
                directory.rmdir()
            except OSError:
                pass
        events.put(('preview_error', str(exc)))


def word_count(blocks):
    return sum(sum(len(line.split()) for line in block_text_lines(block)) for block in blocks)


def block_text_lines(block):
    if block.table is None:
        return [''.join(part.text for part in block.parts)]
    return [cell if isinstance(cell, str) else cell[0] for row in block.table for cell in row]


def live_word_count(info, blocks):
    cover_words = sum(len(text.split()) for text, _ in title_page_lines(info))
    return cover_words + len(info['title'].split()) + word_count(blocks)


def estimate_typing_seconds(info, blocks, letter_delay, sentence_pause, paragraph_pause,
                            coffee_enabled, coffee_minutes, countdown):
    """Approximate live Word typing, including the title page.

    This calculates configured waits, rather than assuming a fixed word length.
    Word startup, per-character COM overhead, and disk saves can add extra time.
    """
    cover = [line for line, _ in title_page_lines(info) if line.strip()]
    title_lines = cover + [info['title']]
    essay_lines = [block_text_lines(block)[0] for block in blocks if block.table is None]
    table_characters = sum(len(cell) for block in blocks if block.table is not None for cell in block_text_lines(block))
    sequences = title_lines + essay_lines
    links = [span for line in sequences for span in url_spans(line)]
    total_characters = sum(len(line) for line in sequences) - sum(end - start for start, end in links)

    sentence_endings = sum(len(sentence_end_indexes(line, paced=True)) for line in sequences)

    # Cover page: pause after every nonempty line. Essay: between blocks only.
    paragraph_pauses = len(cover) + max(0, len(blocks) - 1)
    break_seconds = float(coffee_minutes) * 60 if coffee_enabled and word_count(blocks) > 1 else 0.0
    total = ((total_characters + table_characters) * float(letter_delay) + len(links) * LINK_PAUSE_SECONDS
             + sentence_endings * float(sentence_pause)
             + paragraph_pauses * float(paragraph_pause)
             + break_seconds + int(countdown))
    return max(0.0, total)


def format_duration(seconds):
    """Compact, readable total time for the Essay tab."""
    seconds = max(0, round(seconds))
    hours, remainder = divmod(seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    if hours:
        return f'{hours} hr {minutes} min'
    if minutes:
        return f'{minutes} min {seconds:02d} sec' if minutes < 3 else f'{minutes} min'
    return f'{seconds} sec'



# Saved files stay in the current Windows user's local AppData folder.
APP_DIR = Path(os.getenv('LOCALAPPDATA') or (Path.home() / '.essay_writer')) / 'EssayWriterV5'
PREFERENCES_FILE = APP_DIR / 'preferences.json'
DRAFT_FILE = APP_DIR / 'recovery_draft.json'
INFO_FIELDS = ('name', 'department', 'school', 'course', 'professor', 'date')
FONTS = ('Times New Roman, 12 pt', 'Arial, 11 pt', 'Calibri, 11 pt')
# WPM is based on a standard five characters (including spaces) per word.
# Presets are indicative typing rates; composing original prose often takes longer.
TYPING_PRESETS = {
    'Very Slow (10 WPM)': 1.20,
    'Slow (20 WPM)': 0.60,
    'Normal (40 WPM)': 0.30,
    'Fast (60 WPM)': 0.20,
}


# --- V12 resumable Word typing engine ---
CORRECTION_CHOICES = {
    'Off': 0.0,
    'Rare (1%)': 0.01,
    'Occasional (3%)': 0.03,
    'Frequent (6%)': 0.06,
}
EARLIER_CORRECTION_GAPS = {
    'Rare (1%)': (120, 210),
    'Occasional (3%)': (55, 105),
    'Frequent (6%)': (30, 65),
}
LINK_PAUSE_SECONDS = 0.4
RECOVERY_SAVE_INTERVAL = 5 * 60
# Nearby keys are used for temporary inline typos.
NEARBY_KEYS = {
    'a': 'sqw', 'b': 'vgn', 'c': 'xvd', 'd': 'sfec', 'e': 'wrs',
    'f': 'dgrv', 'g': 'fhtb', 'h': 'gjyn', 'i': 'uok', 'j': 'hkun',
    'k': 'jlio', 'l': 'kop', 'm': 'njk', 'n': 'bhjm', 'o': 'ipl',
    'p': 'ol', 'q': 'wa', 'r': 'etf', 's': 'awed', 't': 'ryg',
    'u': 'yij', 'v': 'cbf', 'w': 'qase', 'x': 'zcs', 'y': 'tuh',
    'z': 'xas',
}

SESSION_FILE = APP_DIR / 'typing_session.json'


def pending_session_file():
    return SESSION_FILE.with_suffix('.pending.json')


def read_live_session():
    """Recover a verified save if the app stopped between publishing and journaling."""
    pending = read_json(pending_session_file())
    if pending.get('format') == 2 and pending.get('file_digest') and pending.get('path'):
        try:
            if saved_file_digest(Path(pending['path'])) == pending['file_digest']:
                return pending
        except OSError:
            pass
    return read_json(SESSION_FILE)


def serialize_plan(info, blocks, paragraph_pause, *, legacy=False):
    """Build a deterministic sequence of Word steps, including the cover page."""
    if not legacy:
        plan = []
        layout = document_layout(info, blocks)
        body_start = len(layout) - len(blocks)
        for index, block in enumerate(layout):
            if index < cover_blank_count(info):
                plan.append({'action': 'blank'})
                continue
            if index > body_start:
                plan.append({'action': 'wait', 'seconds': paragraph_pause})
            plan.append({'action': 'paragraph', 'kind': block.kind,
                         'parts': block.parts, 'essay': index >= body_start,
                         'alignment': block.alignment, 'outline': block.outline,
                         'page_before': block.page_before, 'metrics': block.paragraph_metrics,
                         'table': block if block.table is not None else None})
            if index < body_start - 1:
                plan.append({'action': 'wait', 'seconds': paragraph_pause})
        return plan

    plan = [{'action': 'blank'} for _ in range(3)]
    cover_lines = [(info['title'], True)] + [
        (info.get(k, ''), False)
        for k in ('name', 'department', 'school', 'course', 'professor', 'date')]
    for value, is_title in cover_lines:
        if value.strip():
            plan.append({'action': 'paragraph', 'kind': 'cover',
                         'parts': [Part(value)], 'bold': is_title, 'essay': False})
            plan.append({'action': 'wait', 'seconds': paragraph_pause})
    plan.append({'action': 'pagebreak'})
    plan.append({'action': 'paragraph', 'kind': 'center',
                 'parts': [Part(info['title'])], 'bold': True, 'essay': False})
    for i, block in enumerate(blocks):
        if i:
            plan.append({'action': 'wait', 'seconds': paragraph_pause})
        if block.kind == 'references_title':
            plan.append({'action': 'pagebreak'})
        plan.append({'action': 'paragraph', 'kind': block.kind,
                     'parts': block.parts, 'bold': False, 'essay': True})
    return plan


def flatten_parts(step):
    """Return visible character, bold and italic flags without changing the input."""
    return [(char, bool(part.bold or step.get('bold') or step['kind'] in BOLD_ROLES),
             bool(part.italic or step['kind'] == 'heading3'))
            for part in step['parts'] for char in part.text]


def word_end_indexes(text):
    """Indexes just after the final character of each whitespace-separated word."""
    return [match.end() for match in re.finditer(r'\S+\s*', text)]


SENTENCE_END = re.compile(r'''[.!?…]+["'”’»)}\]]*(?:\s+|$)''')
ABBREVIATION = re.compile(r'\b(?:Mr|Mrs|Ms|Dr|Prof|Sr|Jr|St|vs|e\.g|i\.e|[A-Za-z](?:\.[A-Za-z])+)\.$',
                          re.IGNORECASE)
CHECKPOINT_ABBREVIATION = re.compile(
    r'\b(?:etc|figs?|nos?|pp?|eds?|vols?|inc|ltd|co|approx|dept|rev|gen|rep|sen|al)\.$', re.IGNORECASE)
CHECKPOINT_LOOKAHEAD = 100


def sentence_end_indexes(text, paced=False):
    if not paced:
        return [word.end() for word in re.finditer(r'\S+\s*', text)
                if re.search(r'''[.!?]["'”’)]*$''', word.group().rstrip())]
    return [match.end() for match in SENTENCE_END.finditer(text)
            if match.end() == len(text) or match.group()[0] != '.' or
            not (ABBREVIATION.search(text[max(0, match.start() - 16):match.start() + 1]) or
                 re.search(r'\b[A-HJ-Z]$', text[max(0, match.start() - 2):match.start()]))]


def research_spans(text, *, legacy_citations=False):
    if not legacy_citations and REFERENCE_ENTRY.match(text):
        return [(0, len(text))]
    patterns = (V8_CITATION, V8_NARRATIVE) if legacy_citations else (APA_CITATION, NARRATIVE_AUTHOR)
    return [*url_spans(text), *(match.span() for pattern in patterns for match in pattern.finditer(text))]


def checkpoint_breaks(text, protected):
    """Find sentence ends suitable for a save, with the paragraph end as a fallback."""
    ends = []
    for match in SENTENCE_END.finditer(text):
        start = match.start()
        if any(first <= start < last for first, last in protected):
            continue
        if match[0][0] == '.':
            prefix = text[max(0, start - 24):start + 1]
            if (ABBREVIATION.search(prefix) or CHECKPOINT_ABBREVIATION.search(prefix) or
                    re.search(r'\b[A-Z]\.$', prefix)):
                continue
        ends.append(match.end())
    if not ends or ends[-1] != len(text):
        ends.append(len(text))
    return ends


@dataclass
class SittingStep:
    addition: str
    revisions: tuple = ()


SITTING_HISTORY_TAG = '{urn:essay-writer:drafting-history:1}history'
SITTING_SOURCES_DIR = APP_DIR / 'sitting_sources'
SITTING_STATE_DIR = APP_DIR / 'sitting_sessions'


def source_digest(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def normalize_sitting_source(text, *, legacy=True):
    normalized = text.replace('\r\n', '\n').replace('\r', '\n')
    return normalized.strip() if legacy else normalized


def build_sitting_plan(source, title='', protect_research=True, *, legacy_revisions=False,
                       tables=False, table_checkpoints=False, infer_references=True, legacy_citations=False):
    """Divide unchanged source into sitting-sized segments at meaningful boundaries."""
    boundaries = set()
    required_boundaries = set()
    references_start = len(source)
    table_lines = {}
    if tables:
        source_lines = source.split('\n')
        offsets = [0]
        for line in source_lines:
            offsets.append(offsets[-1] + len(line) + 1)
        for first, (end, _, _) in markdown_table_spans(source_lines).items():
            for index in range(first, end):
                table_lines[offsets[index]] = index == end - 1
    for line in re.finditer(r'[^\n]+', source):
        text = line.group()
        if not text.strip():
            continue
        if line.start() in table_lines:
            if table_lines[line.start()]:
                end = line.start() + len(text.rstrip())
                boundaries.add(end)
                if table_checkpoints:
                    required_boundaries.add(end)
            continue
        if text.startswith(WORD_PARAGRAPH_PREFIX):
            if line.start() == 0 and title and not parse_blocks(text, title):
                continue  # The layout already supplies the essay title.
            boundaries.add(line.end())
            continue
        if table_checkpoints and text.startswith(TABLE_PREFIX):
            required_boundaries.add(line.start() + len(text.rstrip()))
        if line.start() == 0 and strip_formatting(parts_from_markdown(text)).casefold() == title.casefold():
            continue
        if infer_references and protect_research and REFERENCES_HEADING.fullmatch(text):
            references_start = min(references_start, line.start())
        if line.start() < references_start and not (tables and text.startswith(TABLE_PREFIX)):
            protected = [match.span() for match in MARKUP.finditer(text)]
            if protect_research and not legacy_citations:
                protected.extend(research_spans(text))
            elif protect_research:
                protected.extend(url_spans(text))
                protected.extend(match.span() for match in LEGACY_AUTHOR_DATE.finditer(text))
            for end in sentence_end_indexes(text, paced=True):
                end = len(text[:end].rstrip())
                if not any(start < end < stop for start, stop in protected):
                    boundaries.add(line.start() + end)
        boundaries.add(line.start() + len(text.rstrip()))

    boundaries.discard(len(source))
    ordered = sorted(boundaries)
    if len(ordered) > 4:
        ordered = sorted({min(ordered, key=lambda end: abs(end - len(source) * fraction))
                          for fraction in (0.17, 0.46, 0.59, 0.86)})
    if table_checkpoints:
        ordered = sorted(set(ordered) | (required_boundaries - {len(source)}))
    edges = [0, *ordered, len(source)]
    steps = [SittingStep(source[start:end]) for start, end in zip(edges, edges[1:])]
    if not legacy_revisions:
        return steps

    # Recognize the indices and text of old saved V18 sessions.
    revision_after = min(2, len(steps))
    revisions = []
    for index, step in enumerate(steps[:revision_after]):
        if len(step.addition.split()) < 8:
            continue
        protected = [match.span() for match in MARKUP.finditer(step.addition)]
        if protect_research:
            protected.extend(url_spans(step.addition))
            protected.extend(match.span() for match in LEGACY_AUTHOR_DATE.finditer(step.addition))
        for phrase in re.finditer(r'\b([A-Za-z]{3,}) ([A-Za-z]{4,}) ([A-Za-z]{3,})\b',
                                  step.addition):
            if (edges[index] + phrase.end() > references_start or
                    any(start < phrase.end() and phrase.start() < stop for start, stop in protected)):
                continue
            provisional = f'{phrase[1]} {phrase[3]}'
            if (source.count(phrase.group()) != 1 or provisional in source or
                    any(previous == provisional for previous, _ in revisions)):
                continue
            step.addition = step.addition[:phrase.start()] + provisional + step.addition[phrase.end():]
            revisions.append((provisional, phrase.group()))
            break
    if revisions:
        steps.insert(revision_after, SittingStep('', tuple(revisions)))
    return steps


def remaining_sitting_plan(source, history):
    """Continue an old plan while only correcting provisional text already present."""
    version = history.get('plan_version', 1)
    steps = build_sitting_plan(source, history['info']['title'], protect_research=version >= 2,
                               legacy_revisions=version < 3, tables=version >= 5,
                               table_checkpoints=version >= 6, infer_references=version < 8,
                               legacy_citations=version < 9)
    if version >= 3:
        return steps
    index = history['next_step']
    corrections = [revision for step in steps for revision in step.revisions]
    result = list(steps[:index])
    for step in steps[index:]:
        addition = step.addition
        for provisional, original in corrections:
            addition = addition.replace(provisional, original)
        already_saved = tuple((provisional, original) for provisional, original in step.revisions
                              if history['draft'].count(provisional) == 1)
        result.append(SittingStep(addition, already_saved))
    return result


def stage_sitting_text(draft, step):
    for provisional, revised in step.revisions:
        if draft.count(provisional) == 1:
            draft = draft.replace(provisional, revised, 1)
    return draft + step.addition


def word_change_opcodes(before, after, before_styles=None, after_styles=None):
    """Compare complete words and URLs, returning offsets in the source strings."""
    def tokenize(text, styles):
        spans = []
        offset = 0
        for start, end in url_spans(text):
            spans.extend(match.span() for match in WORD_TOKENS.finditer(text, offset, start))
            spans.append((start, end))
            offset = end
        spans.extend(match.span() for match in WORD_TOKENS.finditer(text, offset))
        if styles is None:
            tokens = [text[start:end] for start, end in spans]
        else:
            tokens = [tuple(styles[start:end]) for start, end in spans]
        return tokens, [start for start, _ in spans] + [len(text)]

    old, old_offsets = tokenize(before, before_styles)
    new, new_offsets = tokenize(after, after_styles)
    matcher = SequenceMatcher(None, old, new, autojunk=max(len(old), len(new)) >= 2000)
    return [(kind, old_offsets[i], old_offsets[j], new_offsets[k], new_offsets[l])
            for kind, i, j, k, l in matcher.get_opcodes() if kind != 'equal']


def align_sitting_changes(doc, paragraph, old_text, new_text, changes):
    """Map draft offsets to Word's live range before changing a paragraph."""
    start, end = paragraph.Start, paragraph.End - 1
    positions = {len(old_text): end, 0: start}
    aligned = []
    for _, old_start, old_end, new_start, new_end in changes:
        for offset in (old_start, old_end):
            if offset in positions:
                continue
            prefix = old_text[:offset]
            # Word positions and Python string offsets can differ around Unicode.
            utf16_length = len(prefix.encode('utf-16-le')) // 2
            if end - start == len(old_text):
                lengths = (len(prefix), utf16_length)
            else:
                lengths = (utf16_length, len(prefix))
            for length in dict.fromkeys(lengths):
                candidate = start + length
                if candidate <= end and doc.Range(start, candidate).Text == prefix:
                    positions[offset] = candidate
                    break
        if (old_start not in positions or old_end not in positions or
                (doc.Range(positions[old_start], positions[old_end]).Text or '') != old_text[old_start:old_end]):
            # The full paragraph was matched by the caller. Its boundaries
            # remain usable when Word can't resolve a smaller text range.
            if (doc.Range(start, end).Text or '') == old_text:
                return [(start, end, 0, len(new_text))]
            raise ValueError('Word could not align a saved paragraph for this revision.')
        aligned.append((positions[old_start], positions[old_end], new_start, new_end))
    return aligned


def corrections_available(doc):
    """Temporary effects are safe only when they cannot make retained revisions."""
    try:
        return not doc.TrackRevisions and not getattr(doc, 'AutoSaveOn', False)
    except Exception:
        return False


class TemporaryCorrections:
    """Track substitutions in a disposable Word copy until they can be verified and restored."""

    def __init__(self, doc, rng):
        self.doc = doc
        self.rng = rng
        self.pending = []
        self.remaining = 8

    def substitute(self, position, letter, rate=1.0):
        if (not self.remaining or len(self.pending) >= 3 or not rate or
                letter.lower() not in NEARBY_KEYS or self.rng.random() >= rate or
                not corrections_available(self.doc)):
            return letter
        wrong = self.rng.choice(NEARBY_KEYS[letter.lower()])
        if letter.isupper():
            wrong = wrong.upper()
        self.pending.append((position, letter, wrong))
        self.remaining -= 1
        return wrong

    def restore(self):
        if not self.pending:
            return
        if not corrections_available(self.doc):
            raise ValueError('Word enabled Track Changes or AutoSave during a temporary correction.')
        for position, letter, wrong in self.pending:
            if self.doc.Range(position, position + 1).Text != wrong:
                continue  # Whole-document verification will classify the unexpected difference.
            self.doc.Range(position, position + 1).Text = letter
        self.pending.clear()


def correction_protected_spans(text):
    return research_spans(text) + [match.span() for match in QUOTED_TEXT.finditer(text)]


def clear_character_edits(actual, intended):
    """Return isolated typing corrections, or None if the text needs review."""
    changes = []
    for operation, start, end, first, last in SequenceMatcher(None, actual, intended, autojunk=False).get_opcodes():
        if operation == 'equal':
            continue
        old, new = actual[start:end], intended[first:last]
        if max(len(old), len(new)) != 1 or any(char in '\r\n\v\x07' for char in old + new):
            return None
        inside_word = (first > 0 and last < len(intended) and
                       intended[first - 1].isalpha() and intended[last].isalpha())
        if old and new:
            clear = (old.lower() in NEARBY_KEYS.get(new.lower(), '') or
                     old.casefold() == new.casefold() or {old, new} == {"'", '’'})
        elif old:
            clear = (inside_word and old.isalpha()) or old in intended[max(0, first - 1):first + 1]
        else:
            clear = inside_word and new.isalpha()
        if not clear:
            return None
        changes.append((start, end, new))
    return changes


def repair_live_text(doc, lines, blocks):
    """Check all entered paragraphs and editable cells before touching any character."""
    ranges = []
    tables = doc.Tables.Count
    body = [doc.Paragraphs(number).Range for number in range(1, doc.Paragraphs.Count + 1)]
    if tables:
        body = [paragraph for paragraph in body if not paragraph.Information(12)]
    # Imported grids that need conversion are still represented by a working paragraph.
    placeholders = {paragraph.Text.removesuffix('\r') for paragraph in body
                    if TABLE_MARKER.fullmatch(paragraph.Text.removesuffix('\r'))}
    intended = [line for line in lines if not TABLE_MARKER.fullmatch(line) or line in placeholders]
    if (lines and TABLE_MARKER.fullmatch(lines[-1]) and len(body) == len(intended) + 1 and
            body[-1].Text == '\r'):
        body.pop()
    if len(body) != len(intended):
        return False
    for paragraph, text in zip(body, intended):
        ranges.append((paragraph.Start, paragraph.Text.removesuffix('\r'), text))
    planned_tables = [block for block in blocks if block.table is not None]
    present = [line for line in lines if TABLE_MARKER.fullmatch(line) and line not in placeholders]
    if tables != len(present):
        return False
    for number, marker in enumerate(present, 1):
        block = next((block for block in planned_tables if block.parts[0].text == marker), None)
        if block is None or not rectangular_table(block.table):
            continue  # The package verifier still checks merged table content and shape.
        table = doc.Tables(number)
        if table.Rows.Count != len(block.table) or table.Columns.Count != len(block.table[0]):
            return False
        for row, cells in enumerate(block.table, 1):
            for column, text in enumerate(cells, 1):
                cell = table.Cell(row, column).Range
                ranges.append((cell.Start, cell.Text.removesuffix('\r\x07'), text))
    repairs = []
    for position, raw, text in ranges:
        actual = raw.replace('\v', '\n').replace('\r', '\n')
        if actual == text:
            continue
        edits = clear_character_edits(actual, text)
        if edits is None:
            return False
        repairs.extend((position, raw, first, last, replacement) for first, last, replacement in edits)
    for position, raw, first, last, replacement in sorted(
            repairs, key=lambda item: (item[0], item[2]), reverse=True):
        target = checked_word_range(doc, position, raw, first, last)
        target.Text = replacement
        if replacement and doc.Range(target.Start, target.Start + len(replacement)).Text != replacement:
            return False
    return True


def play_word_sitting(doc, previous, blocks, timings, stop_event, titles=(), control=None, review=None,
                      *, slots=None):
    """Type the first sitting's titles and changed body text in Word."""
    delay = timings['letter_delay']
    typo_rate = CORRECTION_CHOICES.get(timings['correction_mode'], 0)
    corrections = TemporaryCorrections(doc, random)
    paragraph_count = doc.Paragraphs.Count
    first = paragraph_count - len(blocks) + 1
    expected = {}

    def insert_at(position, value, bold, italic):
        end = insert_word_text(doc, position, value, bold, italic)
        doc.Range(end, end).Select()
        return end

    if slots is None:
        paragraphs = list(enumerate(zip(previous, blocks), start=first))
    else:
        paragraphs = [(number, (before, after)) for number, before, after in zip(slots, previous, blocks)
                      if number is not None]
    if titles:
        title_paragraphs = enumerate(titles, start=first - len(titles))
        paragraphs = [
            (number, (Block('center', []), Block('center', [Part(text, bold=bold)])))
            for number, (text, bold) in title_paragraphs
        ] + paragraphs

    for number, (before, after) in paragraphs:
        if stop_event.is_set() or (control is not None and not control()):
            return False
        old = flatten_parts({'parts': before.parts, 'kind': before.kind})
        new = flatten_parts({'parts': after.parts, 'kind': after.kind})
        old_text = ''.join(char for char, _, _ in old)
        text = ''.join(char for char, _, _ in new)
        expected[number] = text + '\r'
        paragraph = doc.Paragraphs(number).Range
        while paragraph.Text != old_text + '\r':
            if repair_word_paragraph(doc, paragraph, old_text) and paragraph.Text == old_text + '\r':
                break
            if review is None:
                raise ValueError(f'Word paragraph {number} differs from the last saved draft.')
            if not review():
                return False
        if old == new:
            continue
        sentence_ends = set(sentence_end_indexes(text, paced=True))
        advance = timings.get('advance') if after.table is None else None
        word_ends = set(word_end_indexes(text)) if advance else set()
        links = dict(url_spans(text))
        protected = correction_protected_spans(text)
        if after.table is not None:
            changes = [('replace', 0, len(old), 0, len(new))]
        elif not old or (old == new[:len(old)] and text[len(old):len(old) + 1].isspace()):
            changes = [('insert', len(old), len(old), len(old), len(new))]
        else:
            changes = word_change_opcodes(old_text, text, old, new)
        aligned = align_sitting_changes(doc, paragraph, old_text, text, changes)
        for cursor, end, first_new, last_new in reversed(aligned):
            if end > cursor:
                doc.Range(cursor, end).Delete()
            index = first_new
            while index < last_new:
                if stop_event.is_set() or (control is not None and not control()):
                    return False
                char, bold, italic = new[index]
                is_link = index in links
                end_index = last_new if after.table is not None else links.get(index, index + 1)
                value = text[index:end_index]
                if (after.kind == 'body' and after.table is None and not is_link and index + 5 < last_new and
                        not any(start <= index < end for start, end in protected)):
                    value = corrections.substitute(cursor, char, typo_rate)
                cursor = insert_at(cursor, value, bold, italic)
                if advance and end_index in word_ends:
                    advance(1)
                index = end_index
                pause = 0 if after.table is not None else LINK_PAUSE_SECONDS if is_link and delay else delay
                if timings['variation']:
                    pause *= random.uniform(0.85, 1.15)
                if index in sentence_ends:
                    pause += timings['sentence_pause']
                if stop_event.wait(pause):
                    return False
            # Earlier changes can shift these ranges, so restore before moving left.
            corrections.restore()
        if number < paragraph_count and stop_event.wait(timings['paragraph_pause']):
            return False
    while True:
        if doc.Paragraphs.Count == paragraph_count and all(
                repair_word_paragraph(doc, doc.Paragraphs(number).Range, text.removesuffix('\r'))
                for number, text in expected.items()):
            break
        if review is None:
            raise ValueError('Word did not produce the expected text for this sitting.')
        if not review():
            return False
    return not stop_event.is_set()


def repair_word_paragraph(doc, paragraph, intended):
    actual = paragraph.Text.removesuffix('\r')
    if actual == intended:
        return True
    edits = clear_character_edits(actual, intended)
    if edits is None:
        return False
    for first, last, replacement in reversed(edits):
        checked_word_range(doc, paragraph.Start, actual, first, last).Text = replacement
    return paragraph.Text == intended + '\r'


def sitting_history_part(document):
    """Recognize files written by older Essay Writer releases."""
    for relationship in document.part.rels.values():
        if relationship.reltype == RELATIONSHIP_TYPE.CUSTOM_XML and not relationship.is_external:
            part = relationship.target_part
            root = ET.fromstring(part.blob)
            if root.tag == SITTING_HISTORY_TAG:
                return part, root
    return None, None


def private_sitting_state(history):
    keys = ('version', 'info', 'source_sha256', 'smart_apostrophes', 'plan_version',
            'next_step', 'step_count', 'draft', 'rebuild_layout', 'cover_lines')
    state = {key: history[key] for key in keys if key in history}
    state['saved_sittings'] = history.get('saved_sittings', len(history.get('sittings', [])))
    return state


def read_sitting_history(path):
    return sitting_history_from_bytes(Path(path).read_bytes())


class SittingResumeMissing(ValueError):
    pass


def sitting_history_from_bytes(payload):
    fingerprint = hashlib.sha256(payload).hexdigest()
    local = read_json(SITTING_STATE_DIR / (fingerprint + '.json'))
    if local.get('version') == 1:
        return local, fingerprint

    document = Document(BytesIO(payload))
    _, root = sitting_history_part(document)
    if root is not None:
        history = json.loads(root.text or '{}')
        if isinstance(history, dict) and history.get('version') == 1:
            if history.get('body_sha256') != source_digest(document.element.body.xml):
                raise ValueError('The legacy draft was edited outside Essay Writer. Use the last saved copy.')
            return {**private_sitting_state(history), 'legacy_file': True}, fingerprint
    raise SittingResumeMissing('No resume data was found on this computer for this saved version of the DOCX.')


def sitting_info_from_document(document, source_title):
    """Infer a cover from its text. Word may rename or remove the original styles."""
    paragraphs = [p for p in document.paragraphs if p.text.strip()]
    stored_title = (document.core_properties.title or '').strip()
    stored_author = (document.core_properties.author or '').strip()
    fields = []
    cover_length = 0
    title = stored_title or source_title
    if paragraphs:
        first = paragraphs[0]
        first_text = first.text.strip()
        if first.style.name == APA_STYLES['first_page_title']:
            title = first_text
            cover_length = 1
        else:
            for index, paragraph in enumerate(paragraphs[1:len(INFO_FIELDS) + 2], 1):
                if paragraph.text.strip() == first_text:
                    title = first_text
                    fields = [p.text for p in paragraphs[1:index]]
                    cover_length = index + 1
                    break
    author = fields.pop(0) if fields and (not stored_author or fields[0].strip() == stored_author
                                        or len(fields) == len(INFO_FIELDS)) else ''
    if cover_length == 1:
        author = stored_author
    fields = fields[:len(INFO_FIELDS) - 1]
    fonts = [document.styles[name].font for name in (APA_STYLES['body'], 'Normal')
             if name in document.styles]
    fonts.extend(run.font for paragraph in paragraphs[cover_length:cover_length + 1] for run in paragraph.runs)
    font_name = next((font.name for font in fonts if font.name), 'Times New Roman')
    font_size = next((font.size.pt for font in fonts if font.size is not None), 12)

    page_numbers = False
    for relationship in document.part.rels.values():
        if relationship.is_external or not relationship.reltype.endswith('/header'):
            continue
        for node in relationship.target_part.element.iter(qn('w:fldSimple'), qn('w:instrText')):
            instruction = node.get(qn('w:instr'), '') if node.tag == qn('w:fldSimple') else node.text or ''
            page_numbers |= bool(re.match(r'\s*PAGE\b', instruction, re.IGNORECASE))
    return ({'title': title, 'name': author, 'font': font_name, 'size': font_size,
             'include_title_page': cover_length > 1,
             'page_numbers': page_numbers, **dict(zip(INFO_FIELDS[1:], fields))}, cover_length)


def recover_sitting_from_documents(original_path, draft_path):
    """Rebuild a lost resume point only when the two DOCX files prove a matching prefix."""
    original_path, draft_path = Path(original_path), Path(draft_path)
    if original_path.samefile(draft_path):
        raise ValueError('Select the original source DOCX and the sitting draft as two separate files.')
    original = import_docx_text(original_path)
    legacy_original = import_legacy_docx_text(original_path)
    payload = draft_path.read_bytes()
    fingerprint = hashlib.sha256(payload).hexdigest()
    info, cover_length = sitting_info_from_document(Document(BytesIO(payload)), original_path.stem)
    with zipfile.ZipFile(BytesIO(payload)) as archive:
        xml, relationships, main = read_docx_package(archive)
    saved = comparable_docx_lines(xml[main], ())
    actual_body = saved[cover_length:]
    cover_lines = sitting_cover_lines(xml[main], cover_length)
    actual_links, link_issues = inspect_package_links(xml, relationships, main)
    if link_issues:
        raise ValueError('The sitting draft contains unreadable links. The draft was left unchanged.')
    matches = {}
    for version in (9, 8, 7, 6, 5, 4, 3):
        source = normalize_sitting_source(original if version >= 8 else legacy_original, legacy=False)
        if version >= 4:
            source = smarten_essay_apostrophes(source, info['title'], tables=version >= 5,
                                               infer_headings=version < 7, legacy_citations=version < 9)
        steps = build_sitting_plan(source, info['title'], tables=version >= 5,
                                   table_checkpoints=version >= 6, infer_references=version < 8,
                                   legacy_citations=version < 9)
        draft = ''
        for index, step in enumerate(steps, 1):
            draft = stage_sitting_text(draft, step)
            blocks = parse_blocks(draft, info['title'], tables=version >= 5, infer_headings=version < 7,
                                  infer_references=version < 8)
            if not blocks:
                continue
            lines = [''.join(part.text for part in block.parts).replace('\v', '\n') for block in blocks]
            if version >= 8:
                raw = comparable_docx_lines(xml[main], cover_lines + lines, preserve_blank=True)
                raw_body = raw[len(cover_lines):]
                if raw_body != lines:
                    continue
            elif actual_body != [line for line in lines if line]:
                continue
            try:
                verify_table_links(xml[main], package_relationship_map(xml, relationships).get(main, {}),
                                   lines, blocks)
            except DocumentTextMismatch:
                continue
            links = expected_document_links(info, blocks)
            if not cover_length:
                cover_links = Counter(expected_document_links(info, []))
                links = list((Counter(links) - cover_links).elements())
            if not links_match(actual_links, links):
                continue
            remaining = ''.join(item.addition for item in steps[index:])
            if not remaining.strip():
                index = len(steps)
            # The supported text preparations keep character offsets stable. For a
            # shared boundary, prefer the current V19 rules for the remaining text.
            matches.setdefault(len(draft.rstrip()), ({
                'version': 1, 'info': info, 'source_sha256': source_digest(source),
                'smart_apostrophes': version >= 4, 'plan_version': version, 'next_step': index,
                'step_count': len(steps), 'draft': draft, 'saved_sittings': index, 'cover_lines': cover_lines,
            }, source))
        if matches:
            break
    if not matches:
        raise ValueError('The sitting draft does not match a completed checkpoint in this original document. '
                         'Check that you selected the exact source used for the draft.')
    if len(matches) != 1:
        raise ValueError('The two documents match more than one continuation. The draft was left unchanged.')
    history, source = next(iter(matches.values()))
    return history, fingerprint, source


def sitting_cover_lines(root, nonempty_cover_count):
    """Keep the existing cover paragraphs and spacing, including a missing cover."""
    lines = comparable_docx_lines(root, ('',))
    end = 0
    remaining = nonempty_cover_count
    for index, line in enumerate(lines):
        if remaining == 0 and line:
            break
        if line:
            remaining -= 1
        end = index + 1
    return lines[:end]


def sitting_expected_lines(history, blocks, *, legacy=False):
    if 'cover_lines' not in history:
        return expected_document_lines(history['info'], blocks, legacy=legacy)
    return history['cover_lines'] + [
        ''.join(part.text for part in block.parts).replace('\v', '\n') for block in blocks]


def sitting_expected_links(history, blocks):
    info = history['info']
    links = expected_document_links(info, blocks)
    if 'cover_lines' not in history:
        return links
    body_links = Counter(links) - Counter(expected_document_links(info, []))
    return list(body_links.elements()) + [
        target for line in history['cover_lines'] for _, _, target in hyperlink_spans(line)]


def checked_sitting_bytes(path, expected_hash):
    data = Path(path).read_bytes()
    if hashlib.sha256(data).hexdigest() != expected_hash:
        raise ValueError('The Word file changed after you opened it. Reopen the draft before saving.')
    return data


def prepare_word_body(doc, info, old_blocks, blocks, *, native_styles=False):
    """Adjust only the body slots in the Word working copy."""
    first = doc.Paragraphs.Count - len(old_blocks) + 1
    difference = len(blocks) - len(old_blocks)
    end = doc.Content.End - 1
    if difference > 0:
        doc.Range(end, end).InsertAfter('\r' * difference)
    elif difference < 0:
        last = doc.Paragraphs(first + len(blocks) - 1).Range
        doc.Range(last.End - 1, end).Delete()
    if doc.Paragraphs.Count != first + len(blocks) - 1:
        raise ValueError('Word could not prepare the saved paragraphs for this sitting.')
    for i, block in enumerate(blocks):
        if (i >= len(old_blocks) or old_blocks[i] != block or
                (difference < 0 and i == len(blocks) - 1)):
            paragraph = doc.Paragraphs(first + i).Range
            if native_styles:
                apply_word_block_style(paragraph, block.kind, block.alignment, block.outline, block.page_before, block.paragraph_metrics)
            else:
                format_word_paragraph(paragraph, info, block.kind)
    return [old_blocks[i] if i < len(old_blocks) else Block(block.kind, [])
            for i, block in enumerate(blocks)]


def prepare_continued_body(doc, history, old_blocks, blocks, *, native_styles):
    """Keep existing Word tables in place and allocate paragraphs only where needed."""
    info = history['info']
    if not doc.Tables.Count:
        previous = prepare_word_body(doc, info, old_blocks, blocks, native_styles=native_styles)
        first = doc.Paragraphs.Count - len(blocks) + 1
        return previous, list(range(first, first + len(blocks)))
    existing_tables = [index for index, block in enumerate(old_blocks) if block.table is not None]
    if any(index >= len(blocks) or blocks[index] != old_blocks[index] for index in existing_tables):
        raise ValueError('A saved table has changed in the writing plan. Edit that table directly in Word.')
    if len(blocks) < len(old_blocks):
        raise ValueError('Remove existing paragraphs from this table draft directly in Word.')
    cover_count = len(sitting_expected_lines(history, old_blocks, legacy=not native_styles)) - len(old_blocks)
    numbers = [index for index in range(1, doc.Paragraphs.Count + 1)
               if not doc.Paragraphs(index).Range.Information(12)]
    needed = cover_count + len(blocks) - len(existing_tables)
    if len(numbers) < needed:
        end = doc.Content.End - 1
        doc.Range(end, end).InsertAfter('\r' * (needed - len(numbers)))
        numbers = [index for index in range(1, doc.Paragraphs.Count + 1)
                   if not doc.Paragraphs(index).Range.Information(12)]
    if len(numbers) != needed:
        raise ValueError('The saved paragraphs could not be aligned with the sitting draft.')
    available = iter(numbers[cover_count:])
    slots = [None if index in existing_tables else next(available) for index in range(len(blocks))]
    previous = [old_blocks[index] if index < len(old_blocks) else Block(block.kind, [])
                for index, block in enumerate(blocks)]
    for number, before, after in zip(slots, previous, blocks):
        if number is None or before == after:
            continue
        paragraph = doc.Paragraphs(number).Range
        if native_styles:
            apply_word_block_style(paragraph, after.kind, after.alignment, after.outline, after.page_before, after.paragraph_metrics)
        else:
            format_word_paragraph(paragraph, info, after.kind)
    return previous, slots


def saved_file_digest(path):
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except FileNotFoundError:
        return None


def publish_new_file(candidate, target):
    """Publish without overwriting a name that another writer may have claimed."""
    if os.name == 'nt':
        candidate.rename(target)
    else:
        os.link(candidate, target)


def replace_guarded(candidate, path, expected_hash):
    """On Windows, reserve and inspect the exact file before moving its name."""
    if os.name != 'nt':
        return False
    import ctypes
    from ctypes import wintypes
    import msvcrt

    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    create = kernel.CreateFileW
    create.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                       wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
    create.restype = wintypes.HANDLE
    rename = kernel.SetFileInformationByHandle
    rename.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD)
    rename.restype = wintypes.BOOL

    class RenameInfo(ctypes.Structure):
        _fields_ = [('ReplaceIfExists', wintypes.BYTE), ('RootDirectory', wintypes.HANDLE),
                    ('FileNameLength', wintypes.DWORD), ('FileName', wintypes.WCHAR * 1)]

    handle = create(str(path), 0x80010000, 1, None, 3, 0x80, None)  # read/delete, share read only
    if handle == ctypes.c_void_p(-1).value:
        return False

    def move_reserved_file(target):
        name = str(target).encode('utf-16-le')
        offset = RenameInfo.FileName.offset
        buffer = ctypes.create_string_buffer(max(ctypes.sizeof(RenameInfo), offset + len(name) + 2))
        ctypes.cast(buffer, ctypes.POINTER(RenameInfo)).contents.FileNameLength = len(name)
        ctypes.memmove(ctypes.addressof(buffer) + offset, name, len(name))
        return bool(rename(handle, 3, buffer, ctypes.sizeof(buffer)))  # FileRenameInfo

    backup = path.with_name(f'{path.stem} - Previous {secrets.token_hex(4)}{path.suffix}')
    try:
        descriptor = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except OSError:
        kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
        kernel.CloseHandle(handle)
        return False
    with os.fdopen(descriptor, 'rb') as original:
        digest = hashlib.sha256()
        for chunk in iter(lambda: original.read(1024 * 1024), b''):
            digest.update(chunk)
        if digest.hexdigest() != expected_hash or not move_reserved_file(backup):
            return False
        try:
            publish_new_file(candidate, path)
        except OSError:
            if not move_reserved_file(path):
                return backup
            return False
    try:
        backup.unlink()
    except OSError:
        pass
    return True


@dataclass(frozen=True)
class DocumentSave:
    path: Path
    digest: str
    requested_path: Path
    previous_path: Path | None = None

    @property
    def recovery_message(self):
        if self.path == self.requested_path:
            return ''
        preserved = f'\nPrevious version also kept at {self.previous_path}' if self.previous_path else ''
        return f'Original location: {self.requested_path}\nVerified recovery file: {self.path}{preserved}'


def commit_document(path, working, expected_hash, state=None, *, before_publish=None):
    """Publish a verified file and associate recovery with the name actually used."""
    path = Path(path).resolve()
    with tempfile.TemporaryDirectory(dir=path.parent) as directory:
        candidate = Path(directory) / path.name
        shutil.copy2(working, candidate)
        fingerprint = saved_file_digest(candidate)
        if state is not None:
            write_json(SITTING_STATE_DIR / (fingerprint + '.json'), private_sitting_state(state))
        if before_publish is not None:
            before_publish(path, fingerprint)
        previous = None
        if expected_hash is None:
            try:
                publish_new_file(candidate, path)
                return DocumentSave(path, fingerprint, path)
            except OSError:
                pass
        else:
            try:
                previous = replace_guarded(candidate, path, expected_hash)
            except OSError:
                previous = None
            if previous is True:
                return DocumentSave(path, fingerprint, path)
        recovery = path.with_name(f'{path.stem} - Recovery {secrets.token_hex(4)}{path.suffix}')
        if before_publish is not None:
            before_publish(recovery, fingerprint)
        publish_new_file(candidate, recovery)
        return DocumentSave(recovery, fingerprint, path, previous if isinstance(previous, Path) else None)


@contextmanager
def active_document(path):
    """Prevent a second app process from writing the same destination."""
    directory = APP_DIR / 'document_locks'
    directory.mkdir(parents=True, exist_ok=True)
    identity = source_digest(os.path.normcase(str(Path(path).resolve())))
    with (directory / identity).open('a+b') as handle:
        try:
            if os.name == 'nt':
                import msvcrt
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ValueError('This Word file is already in an Essay Writer session.') from exc
        yield


def record_writing_event(path, mode, action, position=None):
    """Record only observed events in local storage for recovery diagnostics."""
    event = {'time': datetime.now(timezone.utc).isoformat(), 'document': str(path),
             'mode': mode, 'event': action}
    if position is not None:
        event['position'] = position
    try:
        APP_DIR.mkdir(parents=True, exist_ok=True)
        with (APP_DIR / 'writing_sessions.jsonl').open('a', encoding='utf-8') as handle:
            handle.write(json.dumps(event, ensure_ascii=False) + '\n')
    except OSError:
        pass


def save_word_sitting(path, history, updated, expected_hash, timings, stop_event, visible,
                      *, control=None, review=None, events=None):
    """Use Word for the working copy and save only after the body is complete."""
    if stop_event.is_set():
        return None
    path = Path(path).resolve()
    info = history['info']
    native_styles = history.get('plan_version', 1) >= 3
    tables = history.get('plan_version', 1) >= 5
    infer_headings = history.get('plan_version', 1) < 7
    infer_references = history.get('plan_version', 1) < 8
    old_blocks = parse_blocks(history['draft'], info['title'], legacy=not native_styles, tables=tables,
                              infer_headings=infer_headings, infer_references=infer_references)
    blocks = parse_blocks(updated['draft'], info['title'], legacy=not native_styles, tables=tables,
                          infer_headings=infer_headings, infer_references=infer_references)
    continuing = history['next_step'] > 0
    titles = () if continuing else [*title_page_lines(info), (info['title'], True)]
    recovered_layout = 'cover_lines' in history or history.get('rebuild_layout', False)
    created_at = datetime.now(timezone.utc) if titles else None
    APP_DIR.mkdir(parents=True, exist_ok=True)
    temporary = nullcontext(None) if continuing else tempfile.TemporaryDirectory(dir=APP_DIR)
    with active_document(path), temporary as directory:
        working = path if continuing else Path(directory) / path.name
        with word_application(visible=visible) as word:
            if titles:
                doc = new_word_document(word, info, old_blocks, blank_titles=True)
            else:
                data = checked_sitting_bytes(path, expected_hash)
                if recovered_layout and 'cover_lines' not in history:
                    _, cover_length = sitting_info_from_document(Document(BytesIO(data)), info['title'])
                    with zipfile.ZipFile(BytesIO(data)) as archive:
                        xml, _, main = read_docx_package(archive)
                    history['cover_lines'] = sitting_cover_lines(xml[main], cover_length)
                if recovered_layout:
                    updated['cover_lines'] = history['cover_lines']
                doc = word.Documents.Open(str(path), AddToRecentFiles=False)
            if doc.ReadOnly:
                raise ValueError('Word opened the sitting draft as read-only. Close the draft in other Word windows before resuming.')
            if continuing and getattr(doc, 'AutoSaveOn', False):
                doc.AutoSaveOn = False
                if doc.AutoSaveOn:
                    raise ValueError('Turn off AutoSave for the sitting draft before resuming.')
            doc.Activate()
            if recovered_layout and native_styles:
                ensure_word_styles(doc, info, missing_only=True)
            if continuing:
                if any(block.table is not None and not rectangular_table(block.table) and block not in old_blocks
                       for block in blocks):
                    raise ValueError('A new merged table cannot be added directly to this sitting draft.')
                previous, slots = prepare_continued_body(doc, history, old_blocks, blocks,
                                                         native_styles=native_styles)
            else:
                previous = prepare_word_body(doc, info, old_blocks, blocks, native_styles=native_styles)
                slots = None
            completed = play_word_sitting(doc, previous, blocks, timings, stop_event, titles, control, review,
                                          slots=slots)
            if completed:
                old_table_count = sum(block.table is not None for block in old_blocks)
                tables_to_write = [block for block in blocks if block.table is not None][old_table_count:]
                total = sum(sum(map(len, block_text_lines(block))) for block in tables_to_write)
                entered = 0

                def report_character():
                    nonlocal entered
                    entered += 1
                    if events is not None and (entered == 1 or entered == total or entered % 5 == 0):
                        events.put(('table_progress', entered, total,
                                    round((total - entered) * timings['letter_delay'])))

                completed = materialize_native_tables(
                    doc, blocks, stop_event,
                    pace_from=(0 if continuing else old_table_count) if visible and tables_to_write else None,
                    letter_delay=timings['letter_delay'], control=control,
                    character_entered=report_character)
            if completed and native_styles:
                lines = sitting_expected_lines(history, blocks)
                while not repair_live_text(doc, lines, blocks):
                    if review is None:
                        raise ValueError('The Word text or table differs from the intended sitting.')
                    if not review():
                        completed = False
                        break
            completed = completed and not stop_event.is_set()
            if completed:
                if native_styles:
                    apply_word_links(doc, blocks)
                if continuing:
                    checked_sitting_bytes(path, expected_hash)
                    doc.Save()
                elif not working.exists():
                    doc.SaveAs2(str(working), FileFormat=16)
                else:
                    doc.Save()
            doc.Close(SaveChanges=0)
        if not completed:
            return None
        published_state = {key: value for key, value in updated.items() if key != 'rebuild_layout'}
        if continuing:
            digest = saved_file_digest(path)
            try:
                notes = check_saved_docx(path, sitting_expected_lines(history, blocks, legacy=not native_styles),
                                         expected_info=info if native_styles and not recovered_layout else None,
                                         expected_links=sitting_expected_links(history, blocks) if native_styles else None,
                                         table_blocks=blocks, allow_legacy_sitting=history.get('legacy_file', False))
            except Exception as exc:
                # Keep the prior verified sitting available if Word's saved package fails validation.
                with tempfile.TemporaryDirectory(dir=APP_DIR) as rollback_dir:
                    rollback = Path(rollback_dir) / path.name
                    rollback.write_bytes(data)
                    restoration = commit_document(path, rollback, digest)
                detail = restoration.recovery_message or 'The previous checkpoint was restored.'
                raise ValueError(f'{exc}\n\n{detail}') from exc
            write_json(SITTING_STATE_DIR / (digest + '.json'), private_sitting_state(published_state))
            return notes, DocumentSave(path, digest, path)
        working = with_creation_timestamp(working, created_at)
        working = with_word_tables(working, blocks)
        notes = check_saved_docx(working, sitting_expected_lines(history, blocks, legacy=not native_styles),
                                 expected_info=info if native_styles and not recovered_layout else None,
                                 expected_links=sitting_expected_links(history, blocks) if native_styles else None,
                                 table_blocks=blocks)
        if stop_event.is_set():
            return None
        return notes, commit_document(path, working, expected_hash, published_state)


def reference_list_label(text):
    return bool(REFERENCES_HEADING.fullmatch(text.strip().removesuffix(':').rstrip()))


def existing_reference_label(line):
    # Word can put the heading and the start of the first citation in one paragraph.
    label = re.split(r'[\n\v\t]', line, maxsplit=1)[0]
    if reference_list_label(label):
        return label
    inline = re.match(r'^\s*(References:?) +(?=[A-Z][\w’\'-]+,\s+[A-Z]\.)', line, re.IGNORECASE)
    return inline[1] if inline else None


def addition_groups(items, original_lines, blocks, styles):
    """Plan prose entry and an optional complete replacement bibliography."""
    heading = next((i for i in reversed(range(len(items))) if existing_reference_label(original_lines[i])), None)
    split = next((i for i, block in enumerate(blocks) if block.table is None and
                  reference_list_label(''.join(part.text for part in block.parts))), len(blocks))

    def before_spacing(index):
        # Preserve the spacing and page break that introduce the following heading.
        while index and not original_lines[index - 1].strip() and items[index - 1].tag == qn('w:p'):
            index -= 1
        return index

    offset = len(items) if heading is None else before_spacing(heading)
    groups = [(offset, blocks[:split], False)] if split else []
    if split == len(blocks):
        return groups, range(0)

    entries = blocks[split + 1:]
    if not any(b.table or any(p.text.strip() for p in b.parts) for b in entries):
        raise ValueError('Paste the complete reference list below References, or omit the heading to keep the existing list.')
    if heading is None:
        groups.append((offset, blocks[split:], True))
        return groups, range(0)

    end = len(items)
    for i in range(heading + 1, len(items)):
        node = items[i]
        if node.tag != qn('w:p') or not original_lines[i].strip():
            continue
        _, chain = styles.paragraph(node)
        properties = styles.properties('pPr', chain, node.find(qn('w:pPr')))
        outline = styles.attributes(properties, 'outlineLvl').get(qn('w:val'), '9')
        heading_style = styles.paragraph(node)[0]
        if (not (i == heading + 1 and original_lines[heading] != existing_reference_label(original_lines[heading]))
                and outline != '9' and heading_style != styles.paragraph(items[heading])[0]
                and re.fullmatch(r'Heading [1-9]', heading_style, re.IGNORECASE)
                and not re.search(APA_DATE, original_lines[i], re.IGNORECASE)) or re.fullmatch(
                r'Append(?:ix|ices)(?:\s+(?:[A-Z]|\d+))?(?:\s*[:\u2013\u2014]\s*.+)?',
                original_lines[i].strip(), re.IGNORECASE):
            end = before_spacing(i)
            break
    groups.append((heading + 1, entries, True))
    return groups, range(heading + 1, end)


def write_working_package(path, output_path, main, root):
    with zipfile.ZipFile(path) as source, zipfile.ZipFile(output_path, 'w') as output:
        for item in source.infolist():
            data = (etree.tostring(root, encoding='UTF-8', xml_declaration=True) if item.filename == main
                    else source.read(item))
            output.writestr(copy(item), data)


def stage_addition_slots(path, main, groups, staged):
    """Reserve paragraphs in a private Word copy, leaving all other package parts intact."""
    markers = []
    with zipfile.ZipFile(path) as source:
        root = etree.fromstring(source.read(main))
    body = root.find(qn('w:body'))
    items = [node for node in body if node.tag in (qn('w:p'), qn('w:tbl'))]
    for offset, blocks, _ in groups:
        marker = 'EssayWriter-' + secrets.token_hex(16)
        markers.append(marker)
        anchor = items[offset] if offset < len(items) else body.find(qn('w:sectPr'))
        paragraph = OxmlElement('w:p')
        paragraph.add_r().add_t(marker)
        if anchor is None:
            body.append(paragraph)
        else:
            anchor.addprevious(paragraph)
    write_working_package(path, staged, main, root)
    return staged, markers


def type_added_section(doc, marker, info, blocks, timings, stop_event, *, paste=False):
    ensure_word_styles(doc, info, missing_only=True)
    control = timings.get('control')
    number = next((i for i in range(1, doc.Paragraphs.Count + 1)
                   if doc.Paragraphs(i).Range.Text == marker + '\r'), None)
    if number is None:
        raise ValueError('Word could not locate the insertion point for the new section.')
    start = doc.Paragraphs(number).Range.Start
    doc.Range(start, start + len(marker)).Delete()
    for index, block in enumerate(blocks):
        if stop_event.is_set() or (control and not control()):
            return False
        paragraph = doc.Paragraphs(number).Range
        if paragraph.Text != '\r':
            raise ValueError('The insertion point changed in Word.')
        apply_word_block_style(paragraph, block.kind, block.alignment, block.outline,
                               block.page_before, block.paragraph_metrics)
        if paste:
            position = paragraph.Start
            for part in block.parts:
                position = insert_word_text(doc, position, part.text, part.bold or block.kind in BOLD_ROLES,
                                            part.italic or block.kind == 'heading3')
        else:
            options = {'control': control} if control else {}
            if not play_word_sitting(doc, [Block('body', [])], [block], timings, stop_event,
                                     slots=[number], **options):
                return False
        if block.table is None:
            formatted = doc.Paragraphs(number).Range
            formatted.Font.Name, formatted.Font.Size = info['font'], info['size']
        apply_word_links(doc, [block], first_paragraph=number, last_paragraph=number)
        if index + 1 < len(blocks):
            end = doc.Paragraphs(number).Range.End - 1
            doc.Range(end, end).InsertAfter('\r')
        before_tables = doc.Paragraphs.Count
        if not materialize_native_tables(doc, [block], stop_event, pace_from=None if paste else 0,
                                         letter_delay=timings['letter_delay'], control=control,
                                         first_paragraph=number, last_paragraph=number):
            return False
        if (paste or block.table is not None) and timings.get('advance'):
            timings['advance'](word_count([block]))
        number += 1 + doc.Paragraphs.Count - before_tables
    return True


@contextmanager
def open_paper_for_update(path):
    """Hold the selected file during the final digest check and write."""
    if os.name == 'nt':
        import ctypes
        import msvcrt
        from ctypes import wintypes
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        create = kernel.CreateFileW
        create.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                           wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
        create.restype = wintypes.HANDLE
        handle = create(str(path), 0xC0000000, 0, None, 3, 0, None)  # Read/write, exclusive, OPEN_EXISTING.
        if handle == ctypes.c_void_p(-1).value:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            fd = msvcrt.open_osfhandle(handle, os.O_RDWR | os.O_BINARY)
        except OSError:
            kernel.CloseHandle(wintypes.HANDLE(handle))
            raise
        with os.fdopen(fd, 'r+b') as file:
            yield file
    else:
        import fcntl
        with path.open('r+b') as file:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            yield file


def save_extended_paper(path, working, original):
    """Update the existing file object so its filesystem creation time survives."""
    payload = working.read_bytes()
    digest = hashlib.sha256(payload).hexdigest()
    try:
        with open_paper_for_update(path) as file:
            if file.read() != original:
                raise FileExistsError('The paper changed during the addition.')
            with tempfile.NamedTemporaryFile(prefix='original-paper-', suffix='.docx', dir=APP_DIR,
                                             delete=False) as backup:
                backup.write(original)
                backup.flush()
                os.fsync(backup.fileno())
            def write_verified(data):
                file.seek(0)
                file.write(data)
                file.truncate()
                file.flush()
                os.fsync(file.fileno())
                file.seek(0)
                if file.read() != data:
                    raise OSError('File verification failed.')
            keep_backup = False
            try:
                write_verified(payload)
                if os.name != 'nt' and not os.path.samestat(os.fstat(file.fileno()), path.stat()):
                    raise FileExistsError('The destination moved during the save.')
            except OSError:
                try:
                    write_verified(original)
                except OSError as exc:
                    keep_backup = True
                    raise ValueError(f'The original paper can be recovered from {backup.name}') from exc
                raise
            finally:
                # Retain the durable backup if restoration or the process itself failed.
                if not keep_backup:
                    Path(backup.name).unlink(missing_ok=True)
        return DocumentSave(path, digest, path)
    except OSError:
        recovery = path.with_name(f'{path.stem} - Recovery {secrets.token_hex(4)}{path.suffix}')
        saved = commit_document(recovery, working, None)
        return DocumentSave(saved.path, saved.digest, path)


def preserve_paper_creation(path, original_created):
    """Carry forward the original stored creation field, including its absence."""
    with zipfile.ZipFile(path) as archive:
        xml, relationships, _ = read_docx_package(archive)
    if properties_from_package(xml, relationships).get('created') == original_created:
        return path
    core = next(target for link, target in relationships[ROOT_RELS_FILE][1]
                if link.get('Type') == RELATIONSHIP_TYPE.CORE_PROPERTIES)
    node = xml[core].find('{http://purl.org/dc/terms/}created')
    if original_created is None:
        xml[core].remove(node)
    else:
        if node is None:
            node = etree.SubElement(xml[core], '{http://purl.org/dc/terms/}created')
            node.set('{http://www.w3.org/2001/XMLSchema-instance}type', 'dcterms:W3CDTF')
        node.text = original_created
    corrected = path.with_name('preserved-creation.docx')
    write_working_package(path, corrected, core, xml[core])
    return corrected


def addition_session_path(digest):
    return APP_DIR / 'addition_sessions' / (digest + '.json')


def addition_sitting_ends(blocks, reference):
    """End each sitting at a whole block and include the bibliography in the last sitting."""
    ends = []
    words = 0
    for index in range(reference):
        words += word_count([blocks[index]])
        if words >= 150 and index + 1 < reference:
            ends.append(index + 1)
            words = 0
    return [*ends, len(blocks)]


def run_addition_session(base, raw, blocks, start, digest, font, timings, stop, pause, later, events, one_sitting):
    """Keep each verified Part 2 checkpoint resumable without replaying the original."""
    total = max(1, word_count(blocks))
    done = word_count(blocks[:start])
    reference = next((i for i, b in enumerate(blocks) if b.table is None and
                      reference_list_label(''.join(p.text for p in b.parts))), len(blocks))
    coffee_taken = done >= total / 2

    def report_progress(*, verified=False):
        entered = min(max(0, done - first_word), scope_words)
        percent = min(100 if verified else 99, int(100 * entered / max(1, scope_words)))
        events.put(('addition_progress', label, percent, entered, scope_words, max(0, typing_end - done)))

    def control():
        while pause.is_set() and not stop.wait(0.1):
            pass
        return not stop.is_set()

    def advance(count):
        nonlocal done, coffee_taken
        done += count
        report_progress()
        if (not coffee_taken and timings['coffee_enabled'] and done >= total / 2 and done < total
                and start < reference and not later.is_set()):
            coffee_taken = True
            events.put(('notice', 'Part 2 coffee break…'))
            deadline = time.monotonic() + timings['coffee_minutes'] * 60
            while not later.is_set() and control() and time.monotonic() < deadline:
                stop.wait(min(0.2, max(0, deadline - time.monotonic())))

    def remember(fingerprint, position):
        if position < len(blocks):
            write_json(addition_session_path(fingerprint), {'source': raw, 'next_block': position})

    try:
        if reference < len(blocks) and not any(b.table or any(p.text.strip() for p in b.parts)
                                               for b in blocks[reference + 1:]):
            raise ValueError('Paste the complete list below References, or omit the heading to keep the old list.')
        ends = addition_sitting_ends(blocks, reference)
        if not 0 <= start < len(blocks):
            raise ValueError('The Part 2 checkpoint is outside the supplied addition.')
        index = next(i for i, end in enumerate(ends) if start < end)
        label = f'Part 2 sitting {index + 1} of {len(ends)}' if one_sitting else 'Part 2 (continuous)'
        first_block = ends[index - 1] if one_sitting and index else 0
        last_block = ends[index] if one_sitting else len(blocks)
        first_word = word_count(blocks[:first_block])
        scope_words = word_count(blocks[first_block:last_block])
        typing_end = word_count(blocks[:min(reference, last_block)])
        initial = start
        remember(digest, start)
        report_progress()
        for seconds in range(timings['countdown'], 0, -1):
            if not control() or later.is_set():
                break
            events.put(('notice', f'{label} starts in {seconds} seconds…'))
            if stop.wait(1):
                break
        timings = dict(timings, control=control, advance=advance)
        while start < last_block and not later.is_set() and control():
            # Commit the final prose before replacing references, even in the same sitting.
            end = min(ends[index], reference) if start < reference else len(blocks)
            report_progress()
            saved = add_to_paper(base, base, blocks[start:end], font, timings, stop, events,
                                 session_digest=digest, checkpoint=lambda h: remember(h, end),
                                 final=end == len(blocks))
            if saved is None:
                return
            base, digest, start = saved.path, saved.digest, end
            done = word_count(blocks[:end])
            if saved.recovery_message:
                break
            if start == ends[index]:
                index += 1
        report_progress(verified=start == last_block)
        if start == len(blocks):
            message = f'{label} complete. Combined paper saved.'
        elif start == last_block:
            message = f'{label} saved. Use Resume Part 2 sitting to continue.'
        elif start == initial:
            message = f'{label} stopped before the next save. Use Resume Part 2 sitting to continue.'
        else:
            message = 'Part 2 checkpoint saved. Use Resume Part 2 sitting to continue.'
        events.put(('done', message, str(base)))
    except Exception as exc:
        events.put(('addition_error', str(exc)))


def add_to_paper(base, destination, blocks, font, timings, stop_event, events, *,
                 session_digest=None, checkpoint=None, final=True):
    """Append to a disposable copy and publish after checking the combined document."""
    try:
        with active_document(destination), tempfile.TemporaryDirectory(dir=APP_DIR) as directory:
            working = Path(directory) / 'paper.docx'
            data = base.read_bytes()
            if session_digest and hashlib.sha256(data).hexdigest() != session_digest:
                raise ValueError('The selected paper differs from the verified Part 2 checkpoint.')
            expected_hash = (hashlib.sha256(data).hexdigest() if base == destination
                             else saved_file_digest(destination))
            working.write_bytes(data)
            with zipfile.ZipFile(working) as archive:
                xml, relationships, main = read_docx_package(archive)
            prefix = comparable_docx_lines(xml[main], (), preserve_blank=True)
            ns = '{' + etree.QName(xml[main]).namespace + '}'
            body = xml[main].find(ns + 'body')
            items = [node for node in body if node.tag in (ns + 'p', ns + 'tbl')]
            style_part = dict(related_parts(relationships, main)).get('styles')
            styles = WordStyles(ns, xml.get(style_part), None)
            groups, replaced = addition_groups(items, prefix, blocks, styles)
            cleaned_heading = False
            for offset, _, paste in groups:
                if paste and offset:
                    label = existing_reference_label(prefix[offset - 1])
                    if label is not None and label != prefix[offset - 1]:
                        node = items[offset - 1]
                        # Word soft breaks can put part of entry one in the heading itself.
                        run = OxmlElement('w:r')
                        original_format = node.find('.//' + ns + 'rPr')
                        if original_format is not None:
                            run.append(copy(original_format))
                        run.add_t(label)
                        for child in list(node):
                            if child.tag != ns + 'pPr':
                                node.remove(child)
                        node.append(run)
                        prefix[offset - 1] = label
                        cleaned_heading = True
            if replaced or cleaned_heading:
                for i in replaced:
                    body.remove(items[i])
                del items[replaced.start:replaced.stop]
                del prefix[replaced.start:replaced.stop]
                cleaned = working.with_name('reference-list-replacement.docx')
                write_working_package(working, cleaned, main, xml[main])
                working = cleaned
            original_links, issues = inspect_package_links(xml, relationships, main)
            if issues:
                raise ValueError(issues[0])
            original_tables = {i: Block('body', [], table=word_table_rows(node, ns))
                               for i, node in enumerate(items) if node.tag == ns + 'tbl'}
            props = properties_from_package(xml, relationships)
            info = {'title': props.get('title') or '', 'name': props.get('author') or '',
                    'font': font[0], 'size': font[1]}
            lines, table_blocks, added_tables = [], [], set()
            additions = {}
            for offset, section, _ in groups:
                additions.setdefault(offset, []).extend(section)
            for i in range(len(items) + 1):
                for block in additions.get(i, ()):
                    if block.table is not None:
                        added_tables.add(len(lines))
                        table_blocks.append(block)
                    lines.append(''.join(part.text for part in block.parts).replace('\v', '\n'))
                if i < len(items):
                    lines.append(prefix[i])
                    if i in original_tables:
                        table_blocks.append(original_tables[i])
            blocks = [b for _, section, _ in groups for b in section]
            links = original_links + [target for b in blocks for _, _, target in part_links(b.parts)]
            links.extend(target for b in blocks if b.table_parts for row in b.table_parts
                         for cell in row for _, _, target in part_links(cell))
            if stop_event.is_set():
                events.put(('done', 'Addition stopped.', ''))
                return
            try:
                if os.name != 'nt':
                    raise WordUnavailable()
                with word_application(visible=True) as word:
                    visible_copy = Path(directory) / 'Word' / base.name
                    visible_copy.parent.mkdir()
                    _, markers = stage_addition_slots(working, main, groups, visible_copy)
                    doc = word.Documents.Open(str(visible_copy), AddToRecentFiles=False)
                    try:
                        for marker, (_, section, paste) in zip(markers, groups):
                            if not type_added_section(doc, marker, info, section, timings, stop_event, paste=paste):
                                events.put(('done', 'Addition stopped.', ''))
                                return
                        doc.Save()
                    finally:
                        doc.Close(SaveChanges=0)
                visible_copy.replace(working)
                working = with_word_tables(working, blocks, table_positions=added_tables)
            except WordUnavailable:
                events.put(('notice', 'Saving the combined DOCX with the offline writer…'))
                doc = Document(working)
                add_docx_styles(doc, info)
                items = [node for node in doc._element.body if node.tag in (qn('w:p'), qn('w:tbl'))]
                for offset, section, _ in groups:
                    write_docx_blocks(doc, section, before=items[offset] if offset < len(items) else None)
                doc.save(working)
            working = preserve_paper_creation(working, props.get('created'))
            with zipfile.ZipFile(working) as archive:
                saved_xml, saved_rels, _ = read_docx_package(archive)
            if properties_from_package(saved_xml, saved_rels).get('created') != props.get('created'):
                raise ValueError('The updated paper has a different creation date.')
            check_saved_docx(working, lines, expected_info=info, expected_links=links,
                             table_blocks=table_blocks)
            if stop_event.is_set():
                events.put(('done', 'Addition stopped.', ''))
                return
            if checkpoint:
                checkpoint(saved_file_digest(working))
            saved = (save_extended_paper(base, working, data) if base == destination else
                     commit_document(destination, working, expected_hash))
            if saved.recovery_message:
                events.put(('recovery_saved', saved.recovery_message))
            if final:
                queue_diagnostics(events, saved.path, expected_lines=lines, expected_links=links)
            if checkpoint is None:
                events.put(('done', 'Combined paper saved.', str(saved.path)))
            return saved
    except Exception as exc:
        events.put(('addition_error', str(exc)))


def run_word_sitting(path, history, expected_hash, step, timings, stop_event, events,
                     remaining_steps=(), pause_event=None, later_event=None):
    """Replay a sitting in Word and commit the file only at the sitting boundary."""
    def control():
        if pause_event is not None and pause_event.is_set():
            record_writing_event(path, 'sittings', 'paused', history['next_step'])
            events.put(('notice', 'Sitting paused. Resume or save from the last completed sitting.'))
            while pause_event.is_set() and not stop_event.wait(0.1):
                pass
            if not stop_event.is_set():
                record_writing_event(path, 'sittings', 'resumed', history['next_step'])
                events.put(('resumed',))
        return not stop_event.is_set()

    def review():
        if pause_event is None:
            return False
        pause_event.set()
        events.put(('text_review',))
        while pause_event.is_set() and not stop_event.wait(0.1):
            pass
        return not stop_event.is_set()

    record_writing_event(path, 'sittings', 'started', history['next_step'])
    try:
        text = history['draft']
        first_step = history['next_step'] + 1
        status = ('Word is finishing the draft.' if remaining_steps
                  else f'Word is typing sitting {first_step}.')
        events.put(('notice', status))
        planned_steps = (step, *remaining_steps)
        notes = None
        for index, planned_step in enumerate(planned_steps):
            text = stage_sitting_text(text, planned_step)
            table_boundary = history.get('plan_version', 1) >= 6 and any(
                block.table is not None for block in parse_blocks(planned_step.addition))
            if index != len(planned_steps) - 1 and not table_boundary:
                continue
            last_step = first_step + index
            updated = {
                **history, 'draft': text, 'next_step': last_step,
                'saved_sittings': history.get('saved_sittings', 0) + 1,
            }
            saved = save_word_sitting(path, history, updated, expected_hash, timings, stop_event,
                                      visible=True, control=control, review=review, events=events)
            if saved is None:
                notes = None
                break
            notes, publication = saved
            if publication.recovery_message:
                events.put(('recovery_saved', publication.recovery_message))
            path, expected_hash = publication.path, publication.digest
            updated.pop('rebuild_layout', None)
            history = updated
        if notes is not None:
            total = history['step_count']
            events.put(('sitting_progress', last_step, total))
            message = ('Draft complete.' if last_step == total
                       else f'Sitting {first_step} saved. Open a sitting draft to continue later.')
            record_writing_event(path, 'sittings', 'saved', last_step)
            if last_step == total:
                native = history.get('plan_version', 1) >= 3
                blocks = parse_blocks(text, history['info']['title'], legacy=not native,
                                      tables=history.get('plan_version', 1) >= 5,
                                      infer_headings=history.get('plan_version', 1) < 7,
                                      infer_references=history.get('plan_version', 1) < 8)
                queue_diagnostics(events, path, expected_lines=sitting_expected_lines(
                                      history, blocks, legacy=not native),
                                  expected_info=history['info'] if native and 'cover_lines' not in history else None,
                                  expected_links=sitting_expected_links(history, blocks) if native else None)
        else:
            record_writing_event(path, 'sittings', 'interrupted', history['next_step'])
            message = ('Paused for later. Resume from the last completed sitting.'
                       if later_event is not None and later_event.is_set()
                       else 'Sitting stopped before saving. Reopen the saved draft to retry.')
        events.put(('done', message, str(path)))
    except Exception as exc:
        record_writing_event(path, 'sittings', 'error', history['next_step'])
        recovery = ''
        if history['next_step']:
            recovery = '\n\nSelect the last saved DOCX in Open a sitting draft or Finish in one sitting.'
        events.put(('error', f'Word sitting could not finish.\n\n{type(exc).__name__}: {exc}{recovery}'))
    finally:
        record_writing_event(path, 'sittings', 'ended')


def substitute_earlier_text(doc, caret, candidates, corrections):
    """Queue a substitution in previously typed prose."""
    eligible = [(position, letter) for position, letter in candidates if position + 22 <= caret]
    if not eligible or not corrections_available(doc):
        return
    position, letter = corrections.rng.choice(eligible)
    candidates.remove((position, letter))
    target = doc.Range(position, position + 1)
    if target.Text != letter:
        return  # The next verification pass checks the full prefix against the writing plan.
    wrong = corrections.substitute(position, letter)
    if wrong != letter:
        target.Text = wrong


def play_typing_plan(doc, sel, info, blocks, plan, state, timings, signals, events,
                     checkpoint, save_path, *, legacy=False, write_table=None):
    """Type into Word and save the exact character offset between writes."""
    letter_delay = float(timings['letter_delay'])
    variation = timings['variation']
    sentence_pause = float(timings['sentence_pause'])
    typo_rate = CORRECTION_CHOICES.get(timings['correction_mode'], 0)
    correction_gap = EARLIER_CORRECTION_GAPS.get(timings['correction_mode'])
    stop_event, pause_event, later_event = signals
    total_words = max(1, live_word_count(info, blocks))
    essay_total = word_count(blocks)
    half_essay = (essay_total + 1) // 2
    midpoint_checked = state['essay_done'] >= half_essay
    rng = random.Random()
    corrections = TemporaryCorrections(doc, rng)
    earlier_text = deque(maxlen=128)
    characters_to_correction = rng.randint(*correction_gap) if correction_gap else 0
    last_checkpoint = time.monotonic()
    last_saved_state = dict(state)
    last_progress = -1
    cursor = doc.Content.End - 1

    def save_progress():
        nonlocal last_checkpoint, last_saved_state, cursor
        corrections.restore()
        if state != last_saved_state:
            checkpoint(state)
            last_saved_state = dict(state)
            cursor = doc.Content.End - 1
        last_checkpoint = time.monotonic()

    def check_controls():
        if stop_event.is_set() or later_event.is_set():
            return False
        if pause_event.is_set():
            save_progress()
            record_writing_event(save_path, 'start', 'paused', dict(state))
            events.put(('paused', save_path))
            while pause_event.is_set() and not stop_event.is_set() and not later_event.is_set():
                time.sleep(0.1)
            if stop_event.is_set() or later_event.is_set():
                return False
            record_writing_event(save_path, 'start', 'resumed', dict(state))
            events.put(('resumed',))
        return True

    def wait_seconds(seconds, at_boundary=True, *, between_paragraphs=False):
        left = max(0.0, float(seconds))
        if not at_boundary:
            time.sleep(left)
            return True
        while left > 0:
            if not check_controls():
                return False
            if between_paragraphs and time.monotonic() - last_checkpoint >= RECOVERY_SAVE_INTERVAL:
                save_progress()
            tick = min(0.12, left)
            start = time.monotonic()
            if stop_event.wait(tick):
                return False
            left -= time.monotonic() - start
        return check_controls()

    def paragraph_style(kind, alignment=None, outline=10, page_before=False, metrics=None):
        paragraph = doc.Range(cursor, cursor).Paragraphs(1).Range
        if legacy:
            format_word_paragraph(paragraph, info, kind)
            paragraph.ParagraphFormat.PageBreakBefore = 0
        else:
            apply_word_block_style(paragraph, kind, alignment, outline, page_before, metrics)

    def insert(value, bold=False, italic=False):
        nonlocal cursor
        cursor = insert_word_text(doc, cursor, value, bold, italic)
        doc.Range(cursor, cursor).Select()

    def paragraph_break():
        nonlocal cursor
        boundary = doc.Range(cursor, cursor)
        boundary.InsertBefore('\r')
        cursor = boundary.End
        doc.Range(cursor, cursor).Select()

    def update_counts(step, words):
        nonlocal last_progress
        state['done'] += words
        if step['essay']:
            state['essay_done'] += words
        if state['done'] != last_progress:
            progress = int(state['done'] * 100 / total_words)
            events.put(('progress', progress, state['done'], total_words))
            last_progress = state['done']

    def take_coffee_break(step):
        if (step['essay'] and timings['coffee_enabled'] and
                not state['coffee_taken'] and
                state['essay_done'] >= half_essay and state['essay_done'] < essay_total):
            state['coffee_taken'] = True
            save_progress()
            remaining = round(float(timings['coffee_minutes']) * 60)
            events.put(('coffee_start', remaining))
            while remaining > 0:
                if not wait_seconds(min(1, remaining)):
                    return False
                remaining -= 1
                if remaining == 0 or remaining % 5 == 0:
                    events.put(('coffee_tick', remaining))
            events.put(('coffee_end',))
        return True

    while state['step'] < len(plan):
        if not state['offset'] and not check_controls():
            break
        step = plan[state['step']]
        action = step['action']
        if (step.get('essay') and not state['offset'] and
                (step.get('kind') == 'references_title' or
                 ''.join(part.text for part in step['parts']).strip().casefold() == 'references')):

            save_progress()
            if not check_controls():
                break
        if action == 'blank':
            paragraph_style('cover')
            paragraph_break()
        elif action == 'pagebreak':
            doc.Range(cursor, cursor).InsertBreak(Type=7)
            cursor = doc.Content.End - 1
        elif action == 'wait':
            if not wait_seconds(step['seconds'], between_paragraphs=True):
                break
        elif step.get('table') and write_table is not None:
            save_progress()
            if not check_controls():
                break
            if not state['offset']:
                paragraph_style(step['kind'], step.get('alignment'), step.get('outline', 10), step.get('page_before', False), step.get('metrics'))
                insert(step['parts'][0].text)
                paragraph_break()
                if not write_table(step['table']):
                    break
                update_counts(step, word_count([step['table']]))
            cursor = doc.Content.End - 1
        elif action == 'paragraph':
            paragraph_style(step['kind'], step.get('alignment'), step.get('outline', 10), step.get('page_before', False), step.get('metrics'))
            chars = flatten_parts(step)
            text = ''.join(char for char, _, _ in chars)
            word_ends = set(word_end_indexes(text))
            save_boundaries = word_ends if step['essay'] else {len(chars)}
            links = {max(start, state['offset']): end for start, end in url_spans(text)
                     if state['offset'] < end}
            is_table = step.get('table', False)
            body = step['essay'] and step['kind'] == 'body' and not is_table
            replay_corrections = body
            protected = correction_protected_spans(text)
            natural_breaks = checkpoint_breaks(text, research_spans(text))
            automatic_break = None
            sentence_ends = set(sentence_end_indexes(text, paced=True))
            while state['offset'] < len(chars):
                i = state['offset']
                if (i == 0 or i in save_boundaries) and not check_controls():
                    break
                char, bold, italic = chars[i]
                is_link = i in links
                end = len(chars) if is_table else links.get(i, i + 1)
                at_boundary = end in save_boundaries
                ordinary_prose = (body and not is_link and
                                  not any(first <= i < last for first, last in protected))
                value = text[i:end]
                if ordinary_prose and not replay_corrections and i + 5 < len(chars):
                    value = corrections.substitute(cursor, char, typo_rate)
                insert(value, bold, italic)
                state['offset'] = end
                if end in word_ends:
                    update_counts(step, 1)

                if sentence_pause and end in sentence_ends and not wait_seconds(sentence_pause, at_boundary):
                    break
                if ordinary_prose and correction_gap and replay_corrections:
                    if char.lower() in NEARBY_KEYS and (i == 0 or text[i - 1].isspace()):
                        earlier_text.append((cursor - 1, char))
                    characters_to_correction -= 1
                    if characters_to_correction <= 0:
                        substitute_earlier_text(doc, cursor, earlier_text, corrections)
                        characters_to_correction = rng.randint(*correction_gap)

                if at_boundary and not is_table:
                    if not midpoint_checked and state['essay_done'] >= half_essay:
                        save_progress()
                        midpoint_checked = True
                        if not check_controls():
                            break
                    if not take_coffee_break(step):
                        break
                    if time.monotonic() - last_checkpoint < RECOVERY_SAVE_INTERVAL:
                        automatic_break = None
                    elif automatic_break is None:
                        automatic_break = next((point for point in natural_breaks
                                                if end <= point <= end + CHECKPOINT_LOOKAHEAD), end)
                    if automatic_break is not None and end >= automatic_break:
                        save_progress()
                        automatic_break = None
                pause = 0 if is_table else LINK_PAUSE_SECONDS if is_link else letter_delay
                if variation:
                    pause *= rng.uniform(0.85, 1.15)
                if not wait_seconds(pause, at_boundary):
                    break
            if state['offset'] < len(chars) or stop_event.is_set() or later_event.is_set():
                break
            if legacy or state['step'] != len(plan) - 1:
                paragraph_break()
        state['step'] += 1
        state['offset'] = 0
        if not legacy and (step.get('kind') in CENTERED_ROLES or step.get('table')):
            next_step = next((item for item in plan[state['step']:] if item['action'] != 'wait'), None)
            if next_step is not None and next_step['action'] == 'paragraph':
                paragraph_style(next_step['kind'], next_step.get('alignment'),
                                next_step.get('outline', 10), next_step.get('page_before', False), next_step.get('metrics'))
        if step.get('table'):
            save_progress()
            midpoint_checked = midpoint_checked or state['essay_done'] >= half_essay
    corrections.restore()
    return state['step'] == len(plan)


def expected_live_text(plan, state, *, legacy=False):
    stop, offset = state['step'], state['offset']
    if not 0 <= stop <= len(plan) or not isinstance(offset, int) or offset < 0:
        raise ValueError('The saved writing position is invalid.')
    segments = []
    for index, step in enumerate(plan[:stop]):
        action = step['action']
        if action == 'blank':
            segments.append('\r')
        elif action == 'pagebreak':
            segments.append('\f')
        elif action == 'paragraph':
            segments.append(''.join(part.text for part in step['parts']))
            if legacy or index != len(plan) - 1:
                segments.append('\r')
    if offset:
        if stop == len(plan) or plan[stop]['action'] != 'paragraph':
            raise ValueError('The saved writing position is outside a paragraph.')
        paragraph = ''.join(part.text for part in plan[stop]['parts'])
        if offset > len(paragraph):
            raise ValueError('The saved writing position is outside a paragraph.')
        segments.append(paragraph[:offset])
    return ''.join(segments) + '\r'


def word_progress_lines(text, *, legacy=False):
    lines = text.removesuffix('\r').replace('\f', '').replace('\v', '\n').split('\r')
    return [line for line in lines if line] if legacy else lines


def type_with_word_com_v12(path, info, raw_essay, blocks, timings, signals, events,
                           initial_state=None):
    """Create or reopen Word; an unfinished session can be continued days later."""
    stop_event, pause_event, later_event = signals
    stage = 'initializing Word'
    path = Path(path).resolve()
    record_writing_event(path, 'start', 'started' if initial_state is None else 'resumed')
    try:
        state = (dict(initial_state) if initial_state is not None else
                 {'step': 0, 'offset': 0, 'done': 0, 'essay_done': 0, 'coffee_taken': False})
        legacy = state.pop('_legacy_plan', initial_state is not None)
        table_plan = state.pop('_table_plan', initial_state is None)
        infer_headings = state.pop('_infer_headings', initial_state is not None)
        count_cells = state.pop('_count_cells', initial_state is None)
        resume_digest = state.pop('_file_digest', None)
        plan = serialize_plan(info, blocks, float(timings['paragraph_pause']), legacy=legacy)
        if not count_cells:
            counted = state['step']
            if state['offset'] and counted < len(plan) and plan[counted].get('table'):
                counted += 1
            adjustment = sum(word_count([step['table']]) - 1 for step in plan[:counted]
                             if step.get('table'))
            state['done'] += adjustment
            state['essay_done'] += adjustment
        if path.suffix.lower() != '.docx':
            raise ValueError('Choose a .docx filename for live writing.')
        APP_DIR.mkdir(parents=True, exist_ok=True)
        with active_document(SESSION_FILE), active_document(path), \
                tempfile.TemporaryDirectory(dir=APP_DIR) as directory, word_application(visible=True) as word:
            working = Path(directory) / path.name
            destination_hash = saved_file_digest(path)
            stage = 'opening the Word document'
            created_at = None
            if initial_state is not None:
                if destination_hash is None or (resume_digest and resume_digest != destination_hash):
                    raise ValueError('The saved DOCX changed since the last checkpoint. Review it in Word before resuming.')
                working.write_bytes(checked_sitting_bytes(path, destination_hash))
                doc = word.Documents.Open(str(working), AddToRecentFiles=False)
            else:
                created_at = datetime.now(timezone.utc)
                doc = configure_new_word_document(word, info)
            try:
                if doc.ReadOnly or doc.ProtectionType != -1:
                    raise ValueError('Word opened the working document in a protected or read-only mode.')
                doc.Activate()
                last_saved_state = dict(state) if initial_state is not None else None
                table_save_interrupted = False

                def table_control():
                    while pause_event.is_set() and not (stop_event.is_set() or later_event.is_set()):
                        stop_event.wait(0.1)
                    return not (stop_event.is_set() or later_event.is_set())

                def write_table(block):
                    nonlocal table_save_interrupted, stage
                    stage = 'typing a Word table'
                    total = sum(map(len, block_text_lines(block)))
                    entered = 0
                    delay = float(timings['letter_delay'])

                    def table_progress():
                        nonlocal entered
                        entered += 1
                        if entered == 1 or entered == total or entered % 5 == 0:
                            events.put(('table_progress', entered, total, round((total - entered) * delay)))

                    table_save_interrupted = not materialize_native_tables(
                        doc, [block], stop_event, pace_from=0,
                        letter_delay=delay, control=table_control, character_entered=table_progress)
                    return not table_save_interrupted

                def verified_lines(position):
                    intended = expected_live_text(plan, position, legacy=legacy)
                    lines = word_progress_lines(intended, legacy=legacy)
                    has_tables = any(TABLE_MARKER.fullmatch(line) for line in lines)
                    while True:
                        actual = doc.Content.Text
                        if not has_tables and (word_progress_lines(actual, legacy=True) == lines
                                               if legacy else actual == intended):
                            return lines
                        if not legacy and repair_live_text(doc, lines, blocks):
                            if has_tables or doc.Content.Text == intended:
                                return lines
                        if not review_difference():
                            return None

                def review_difference():
                    nonlocal table_save_interrupted
                    if not (stop_event.is_set() or later_event.is_set()):
                        pause_event.set()
                        events.put(('text_review',))
                        while pause_event.is_set() and not (stop_event.is_set() or later_event.is_set()):
                            stop_event.wait(0.1)
                    table_save_interrupted = stop_event.is_set() or later_event.is_set()
                    return not table_save_interrupted

                def checkpoint(position, *, complete=False):
                    nonlocal path, destination_hash, last_saved_state, stage
                    if table_save_interrupted or (position == last_saved_state and not complete):
                        return
                    stage = 'verifying the next writing checkpoint'
                    while True:
                        lines = verified_lines(position)
                        if lines is None:
                            return
                        if complete and not legacy:
                            apply_word_links(doc, blocks)
                        if working.exists():
                            doc.Save()
                        else:
                            doc.SaveAs2(str(working), FileFormat=16)
                        snapshot_dir = working.parent / 'verified'
                        snapshot_dir.mkdir(exist_ok=True)
                        snapshot = snapshot_dir / working.name
                        shutil.copyfile(working, snapshot)
                        candidate = with_creation_timestamp(snapshot, created_at)
                        candidate = with_word_tables(candidate, blocks)
                        try:
                            check_saved_docx(
                                candidate, lines, expected_info=info if not legacy else None,
                                expected_links=expected_document_links(info, blocks) if complete and not legacy else None,
                                table_blocks=blocks)
                        except DocumentTextMismatch:
                            if not review_difference():
                                return
                        else:
                            break
                    resume = {
                        'format': 2, 'path': str(path), 'info': info, 'essay': raw_essay,
                        'timings': timings, 'state': dict(position), 'legacy_plan': legacy,
                        'table_plan': table_plan,
                        'infer_headings': infer_headings, 'count_cells': True,
                        'file_digest': saved_file_digest(candidate),
                        'saved_at': datetime.now(timezone.utc).isoformat(),
                    }
                    def journal(target, digest):
                        resume.update(path=str(target), file_digest=digest)
                        write_json(pending_session_file(), resume)

                    publication = commit_document(path, candidate, destination_hash, before_publish=journal)
                    path, destination_hash = publication.path, publication.digest
                    write_json(SESSION_FILE, resume)
                    pending_session_file().unlink(missing_ok=True)
                    if publication.recovery_message:
                        events.put(('recovery_saved', publication.recovery_message))
                    record_writing_event(path, 'start', 'saved', dict(position))
                    last_saved_state = dict(position)
                    stage = 'typing the essay'

                verified_lines(state)
                if initial_state is None:
                    checkpoint(state)
                stage = 'typing the essay'
                finished = play_typing_plan(doc, None, info, blocks, plan, state, timings, signals,
                                            events, checkpoint, str(path), legacy=legacy, write_table=write_table)
                checkpoint(state, complete=finished)
                finished = finished and not table_save_interrupted
                if finished:
                    SESSION_FILE.unlink(missing_ok=True)
            finally:
                doc.Close(SaveChanges=0)
        if finished:
            queue_diagnostics(events, path, expected_lines=expected_document_lines(info, blocks, legacy=legacy),
                              expected_info=info if not legacy else None,
                              expected_links=expected_document_links(info, blocks) if not legacy else None)
            if os.name == 'nt':
                try:
                    os.startfile(str(path))
                except OSError:
                    pass
            events.put(('done', 'Finished typing. Word document saved.', str(path)))
        else:
            record_writing_event(path, 'start', 'interrupted', dict(state))
            if later_event.is_set():
                events.put(('saved_session', 'Session saved. Select Resume saved session to continue.', str(path)))
            else:
                events.put(('done', 'Stopped. Your verified Word checkpoint was saved.', str(path)))
    except Exception as exc:
        record_writing_event(path, 'start', 'error')
        description = f'Failed while {stage}.\n\n{type(exc).__name__}: {exc}'
        if getattr(exc, 'excepinfo', None):
            description += f'\nOffice details: {exc.excepinfo}'
        events.put(('error', description))
    finally:
        record_writing_event(path, 'start', 'ended')


def read_json(path):
    try:
        value = json.loads(path.read_text(encoding='utf-8'))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def write_json(path, data):
    """Write through a temporary file so an interrupted save won't corrupt it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    serialized = json.dumps(data, ensure_ascii=False, indent=2)
    file = tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False)
    temporary = Path(file.name)
    try:
        with file:
            file.write(serialized)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


# --- V15 Word editing experiment ---
LAB_DURATIONS = {
    '5 minutes': 300, '10 minutes': 600, '30 minutes': 1800,
}
LAB_SAMPLE = 'Temporary sample text for a document metadata experiment. '
OOXML_W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
WORD_NAMESPACES = {OOXML_W, '{http://purl.oclc.org/ooxml/wordprocessingml/main}'}
HYPERLINK_TAGS = {ns + 'hyperlink' for ns in WORD_NAMESPACES}
RELATIONSHIP_NAMESPACES = {
    'http://schemas.openxmlformats.org/officeDocument/2006/relationships',
    'http://purl.oclc.org/ooxml/officeDocument/relationships',
}
PACKAGE_RELS = '{http://schemas.openxmlformats.org/package/2006/relationships}'
PACKAGE_TYPES = '{http://schemas.openxmlformats.org/package/2006/content-types}'
CONTENT_TYPES_FILE = '[Content_Types].xml'
ROOT_RELS_FILE = '_rels/.rels'


def read_office_package(archive, kind):
    """Check the ZIP, XML parts, declared content types, and internal links."""
    files = [item.filename for item in archive.infolist() if not item.is_dir()]
    names = set(files)
    if len(names) != len(files) or not {CONTENT_TYPES_FILE, ROOT_RELS_FILE} <= names:
        raise ValueError(f'The {kind} has duplicate entries or missing package information.')
    bad_entry = archive.testzip()
    if bad_entry is not None:
        raise ValueError(f'Damaged {kind} entry: {bad_entry}')

    parser = etree.XMLParser(resolve_entities=False, no_network=True)
    types = etree.fromstring(archive.read(CONTENT_TYPES_FILE), parser)
    if types.tag != PACKAGE_TYPES + 'Types':
        raise ValueError(f'The {kind} has an invalid content types file.')
    default_nodes = types.findall(PACKAGE_TYPES + 'Default')
    override_nodes = types.findall(PACKAGE_TYPES + 'Override')
    defaults = {node.get('Extension', '').lower(): node.get('ContentType') for node in default_nodes}
    overrides = {node.attrib['PartName'].lstrip('/'): node.get('ContentType') for node in override_nodes}
    if len(defaults) != len(default_nodes) or len(overrides) != len(override_nodes):
        raise ValueError(f'The {kind} has duplicate content type declarations.')
    if overrides.keys() - names:
        raise ValueError(f'The {kind} has a content type for a missing part.')

    xml = {CONTENT_TYPES_FILE: types}
    for name in files:
        if name == CONTENT_TYPES_FILE:
            continue
        extension = name.rsplit('.', 1)[-1].lower()
        mime = overrides.get(name, defaults.get(extension))
        if not mime:
            raise ValueError(f'Missing content type for {name}.')
        if extension in ('xml', 'rels', 'vml') or mime.endswith(('+xml', '/xml')):
            xml[name] = etree.fromstring(archive.read(name), parser)

    relationships = {}
    for name, root in xml.items():
        if not name.endswith('.rels'):
            continue
        directory, entry = posixpath.split(name)
        source = posixpath.join(posixpath.dirname(directory), entry[:-5])
        if (root.tag != PACKAGE_RELS + 'Relationships' or posixpath.basename(directory) != '_rels' or
                (name != ROOT_RELS_FILE and source not in names)):
            raise ValueError(f'Invalid {kind} relationships part: {name}.')
        links = []
        ids = set()
        for link in root.findall(PACKAGE_RELS + 'Relationship'):
            identity, target = link.attrib['Id'], link.attrib['Target']
            if identity in ids or not target or not link.get('Type'):
                raise ValueError(f'Invalid {kind} relationship in {name}.')
            ids.add(identity)
            if link.get('TargetMode') == 'External':
                continue
            part = target.split('#', 1)[0]
            resolved = source
            if part:
                resolved = posixpath.normpath(posixpath.join('/', posixpath.dirname(source), part)).lstrip('/')
            if resolved not in names:
                resolved = unquote(resolved)
            if resolved not in names:
                raise ValueError(f'A {kind} relationship points to a missing part: {target}.')
            links.append((link, resolved))
        relationships[name] = (source, links)

    main = [target for link, target in relationships[ROOT_RELS_FILE][1]
            if link.get('Type', '').endswith('/officeDocument')]
    if len(main) != 1 or main[0] not in xml:
        raise ValueError(f'The package does not contain a {kind} main part.')
    return xml, relationships, main[0]


def read_docx_package(archive):
    xml, relationships, main = read_office_package(archive, 'DOCX')
    root = xml[main]
    if not any(root.tag == ns + 'document' and root.find(ns + 'body') is not None
               for ns in WORD_NAMESPACES):
        raise ValueError('The package does not contain a Word document body.')
    return xml, relationships, main


def sitting_parts(xml):
    return {name for name, root in xml.items()
            if name.startswith('customXml/') and root.tag == SITTING_HISTORY_TAG}


def docx_body_paragraphs(root):
    namespace = '{' + etree.QName(root).namespace + '}'
    return namespace, list(root.find(namespace + 'body').iter(namespace + 'p'))


def docx_paragraph_text(paragraph, namespace, *, within=None, mask_links=False):
    text_tag = namespace + 't'
    specials = {namespace + 'tab': '\t', namespace + 'br': '\n', namespace + 'cr': '\n',
                namespace + 'noBreakHyphen': '\u2011', namespace + 'softHyphen': '\u00ad'}
    excluded = {namespace + tag for tag in ('del', 'moveFrom')}
    text = []
    source = paragraph if within is None else within
    for node in source.iter(text_tag, *specials):
        if any(parent.tag in excluded for parent in node.iterancestors()):
            continue
        if next(node.iterancestors(namespace + 'p'), None) is not paragraph:
            continue
        if node.get(namespace + 'type') in ('page', 'column'):
            continue
        value = (node.text or '') if node.tag == text_tag else specials[node.tag]
        if mask_links and next(node.iterancestors(namespace + 'hyperlink'), None) is not None:
            value = ' ' * len(value)
        text.append(value)
    return ''.join(text)


def comparable_docx_lines(root, expected_lines, *, preserve_blank=False):
    """Read actual paragraph text without stripping source punctuation or spaces."""
    namespace = '{' + etree.QName(root).namespace + '}'
    body = root.find(namespace + 'body')
    expect_tables = any(TABLE_MARKER.fullmatch(line) for line in expected_lines)
    lines = []
    for node in body:
        if node.tag == namespace + 'p':
            text = docx_paragraph_text(node, namespace)
            if expect_tables and TABLE_MARKER.fullmatch(text):
                text = None  # A placeholder paragraph cannot verify as a native table.
            lines.append(text)
        elif node.tag == namespace + 'tbl':
            lines.append(table_marker(word_table_rows(node, namespace)))
    if (expect_tables and len(lines) == len(expected_lines) + 1 and lines[-1] == '' and
            TABLE_MARKER.fullmatch(expected_lines[-1])):
        lines.pop()  # Word can add its required terminal paragraph after a final table.
    if preserve_blank or '' in expected_lines:
        return lines
    return [line for line in lines if line]


def package_relationship_map(xml, relationships):
    return {
        source: {node.attrib['Id']: node for node in xml[name].findall(PACKAGE_RELS + 'Relationship')}
        for name, (source, _) in relationships.items()
    }


def inspect_package_links(xml, relationships, main):
    """Check references without opening external URLs or embedded content."""
    by_source = package_relationship_map(xml, relationships)
    main_links = []
    issues = []
    for name, root in xml.items():
        if name.endswith('.rels') or (name != main and not name.startswith('word/')):
            continue
        source_links = by_source.get(name, {})
        for node in root.iter():
            links = []
            for field, identity in node.attrib.items():
                attribute = etree.QName(field)
                if (attribute.namespace not in RELATIONSHIP_NAMESPACES or
                        attribute.localname not in ('id', 'embed', 'link')):
                    continue
                relationship = source_links.get(identity)
                if relationship is None:
                    issues.append(f'{name} refers to missing relationship {identity or "(blank)"}.')
                else:
                    links.append(relationship)

            if node.tag not in HYPERLINK_TAGS:
                continue
            for relationship in links:
                if not relationship.get('Type', '').endswith('/hyperlink'):
                    issues.append(f'{name} refers to a non-hyperlink package relationship.')
                    continue
                target = relationship.get('Target', '')
                ns = '{' + etree.QName(node).namespace + '}'
                anchor = node.get(ns + 'anchor')
                if anchor and '#' not in target and relationship.get('TargetMode') == 'External':
                    target += '#' + anchor
                try:
                    url = urlsplit(target)
                    if ((url.scheme.casefold() in ('http', 'https') and not url.hostname) or
                            (target.casefold().startswith(('http:', 'https:')) and not url.netloc)):
                        issues.append(f'{name} has a hyperlink with a missing web host.')
                except ValueError:
                    issues.append(f'{name} has a malformed hyperlink target.')
                if name == main and relationship.get('TargetMode') == 'External':
                    main_links.append(target)
    return main_links, list(dict.fromkeys(issues))


def normalize_link_target(target):
    # Word can normalize scheme/host case or percent-encode a literal space.
    try:
        link = urlsplit(target)
    except ValueError:
        return target
    return link._replace(scheme=link.scheme.casefold(), netloc=link.netloc.casefold()).geturl().replace(' ', '%20')


def links_match(actual, expected):
    return Counter(map(normalize_link_target, actual)) == Counter(map(normalize_link_target, expected))


def document_property_mismatches(properties, expected_info):
    if not expected_info:
        return []
    fields = (('title', 'title'), ('name', 'author'))
    return [property_name for key, property_name in fields
            if expected_info.get(key, '').strip()
            and properties.get(property_name) != expected_info[key].strip()]


MARKDOWN_LEFTOVER = re.compile(r'(?m)^[ \t]{0,3}(?:#{1,6}[ \t]+\S|[-+*][ \t]+\S|\x60{3,}|~{3,})'
                               r'|\*\*[^*\n]+\*\*')
CURVED_APOSTROPHE = re.compile(r'(?<=[^\W\d_])’(?=[^\W\d_])')
UNUSUAL_SPACES = {
    '\u00a0': 'Nonbreaking spaces',
    '\u202f': 'Narrow nonbreaking spaces',
    '\u200b': 'Zero-width spaces',
    '\u00ad': 'Soft hyphens',
}


def docx_text_notes(lines):
    text = '\n'.join(lines)
    notes = []
    marked = sum(bool(MARKDOWN_LEFTOVER.search(line)) for line in lines)
    if marked:
        notes.append(f'Possible unrendered Markdown or plain-text bullets in {marked} paragraph(s).')
    for char, label in UNUSUAL_SPACES.items():
        count = text.count(char)
        if count:
            notes.append(f'{label} in the body — {count}')
    breaks = sum(line.count('\n') for line in lines)
    if breaks:
        notes.append(f'Manual line breaks inside paragraphs — {breaks}')
    if '"' in text and ('“' in text or '”' in text):
        notes.append('The body uses both straight and curly double quotes.')
    return notes


def mixed_prose_apostrophes(xml, relationships, main):
    root = xml[main]
    ns = '{' + etree.QName(root).namespace + '}'
    parts = dict(related_parts(relationships, main))
    styles = WordStyles(ns, xml.get(parts.get('styles')), xml.get(parts.get('theme')))
    prose = '\n'.join(docx_paragraph_text(paragraph, ns, mask_links=True)
                      for paragraph in root.find(ns + 'body').findall(ns + 'p')
                      if styles.paragraph(paragraph)[0].casefold() == APA_STYLES['body'].casefold())
    quotes = [match.span() for match in QUOTED_TEXT.finditer(prose)]
    offset = 0
    forms = set()
    for line in prose.split('\n'):
        if line.lstrip().startswith(('>', '|')):
            offset += len(line) + 1
            continue
        protected = research_spans(line)
        for pattern, form in ((STRAIGHT_APOSTROPHE, "'"), (CURVED_APOSTROPHE, '’')):
            for match in pattern.finditer(line):
                if (not any(start <= match.start() < end for start, end in protected) and
                        not any(start <= offset + match.start() < end for start, end in quotes)):
                    forms.add(form)
        offset += len(line) + 1
    return len(forms) == 2


def docx_content_notes(xml):
    notes = set()
    tracked = {ns + tag for ns in WORD_NAMESPACES for tag in (
        'ins', 'del', 'moveFrom', 'moveTo', 'rPrChange', 'pPrChange', 'sectPrChange', 'tblPrChange')}
    comments = {ns + tag for ns in WORD_NAMESPACES for tag in ('comment', 'commentReference')}
    hidden = {ns + tag: ns + 'val' for ns in WORD_NAMESPACES for tag in ('vanish', 'webHidden')}
    body_text = {ns + tag for ns in WORD_NAMESPACES for tag in ('t', 'delText')}
    for name, root in xml.items():
        if not name.startswith('word/'):
            continue
        text = []
        for node in root.iter():
            if node.tag in comments:
                notes.add('The file contains Word comments.')
            elif node.tag in tracked:
                notes.add('The file contains tracked changes.')
            elif node.tag in hidden and node.get(hidden[node.tag]) not in ('0', 'false', 'off'):
                notes.add('The file contains hidden-text formatting.')
            elif node.tag in body_text:
                text.append(node.text or '')
        if LAB_SAMPLE.strip() in ''.join(text):
            notes.add('The file contains text from the Word Experiment sample.')
    return sorted(notes)


def with_creation_timestamp(path, created_at):
    """Prepare a new document's publication copy with its actual creation time."""
    if created_at is None:
        return path
    timestamp = created_at.isoformat(timespec='seconds').replace('+00:00', 'Z')
    with zipfile.ZipFile(path) as original:
        xml, relationships, _ = read_docx_package(original)
        core_name = next((target for link, target in relationships[ROOT_RELS_FILE][1]
                          if link.get('Type') == RELATIONSHIP_TYPE.CORE_PROPERTIES), None)
        if core_name not in xml:
            raise ValueError('The new DOCX is missing its core document properties.')
        core = xml[core_name]
        tag = '{http://purl.org/dc/terms/}created'
        created = core.find(tag)
        if created is None:
            created = etree.SubElement(core, tag, nsmap={'dcterms': 'http://purl.org/dc/terms/'})
            created.set('{http://www.w3.org/2001/XMLSchema-instance}type', 'dcterms:W3CDTF')
        if created.text == timestamp:
            return path
        created.text = timestamp
        corrected_dir = path.parent / 'publication'
        corrected_dir.mkdir(exist_ok=True)
        corrected = corrected_dir / path.name
        with zipfile.ZipFile(corrected, 'w') as output:
            output.comment = original.comment
            for item in original.infolist():
                data = (etree.tostring(core, encoding='UTF-8', xml_declaration=True)
                        if item.filename == core_name else original.read(item))
                output.writestr(copy(item), data)
    return corrected


def make_word_table(rows, parts=None, add_link=None):
    """Build a Word table from its cell text and merge information."""
    def add(parent, name, **attributes):
        node = OxmlElement('w:' + name)
        for key, value in attributes.items():
            node.set(qn('w:' + key), str(value))
        parent.append(node)
        return node

    table = OxmlElement('w:tbl')
    properties = add(table, 'tblPr')
    add(properties, 'tblW', w=0, type='auto')
    borders = add(properties, 'tblBorders')
    for side in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'):
        add(borders, side, val='single', sz=4, color='auto')
    grid = add(table, 'tblGrid')
    columns = max(sum(1 if isinstance(cell, str) else cell[1] for cell in row) for row in rows)
    for _ in range(columns):
        add(grid, 'gridCol', w=9360 // columns)
    for row_index, row in enumerate(rows):
        word_row = add(table, 'tr')
        for column, cell in enumerate(row):
            text, width, merge = (cell, 1, '') if isinstance(cell, str) else cell
            word_cell = add(word_row, 'tc')
            cell_properties = add(word_cell, 'tcPr')
            add(cell_properties, 'tcW', w=width * (9360 // columns), type='dxa')
            if width > 1:
                add(cell_properties, 'gridSpan', val=width)
            if merge:
                add(cell_properties, 'vMerge', val=merge)
            links = part_links(parts[row_index][column]) if parts is not None else []
            offset = 0
            for line in text.split('\n'):
                paragraph = add(word_cell, 'p')
                end = offset + len(line)
                spans = [(max(offset, first), min(end, last), url) for first, last, url in links
                         if first < end and offset < last]
                cursor = offset
                for first, last, url in [*spans, (end, end, None)]:
                    if cursor < first:
                        paragraph.add_r().text = text[cursor:first]
                    if url:
                        hyperlink = add(paragraph, 'hyperlink')
                        hyperlink.set(qn('r:id'), add_link(url))
                        run = OxmlElement('w:r')
                        hyperlink.append(run)
                        run.text = text[first:last]
                    cursor = last
                offset = end + 1
    return table


def with_word_tables(path, blocks, *, restore_lines=None, table_positions=None):
    """Convert verified paragraph slots and tables on a disposable DOCX copy."""
    tables = {}
    for block in blocks:
        if block.table is not None and (restore_lines is not None or not rectangular_table(block.table)):
            tables.setdefault(table_marker(block.table), deque()).append(block)
    if not tables:
        return path
    restore = restore_lines is not None
    with zipfile.ZipFile(path) as original:
        xml, relationships, main = read_docx_package(original)
        root = xml[main]
        namespace = '{' + etree.QName(root).namespace + '}'
        body = root.find(namespace + 'body')
        changed = False
        directory, filename = posixpath.split(main)
        rels_name = posixpath.join(directory, '_rels', filename + '.rels')
        rels = xml.get(rels_name)
        added_links = False

        def add_link(target):
            nonlocal rels, added_links
            if rels is None:
                rels = etree.Element(PACKAGE_RELS + 'Relationships')
            identity = 'rIdEssay' + secrets.token_hex(8)
            etree.SubElement(rels, PACKAGE_RELS + 'Relationship', Id=identity,
                             Type=RELATIONSHIP_TYPE.HYPERLINK, Target=target, TargetMode='External')
            added_links = True
            return identity
        if restore and restore_lines and TABLE_MARKER.fullmatch(restore_lines[-1]):
            content = [node for node in body if node.tag in (namespace + 'p', namespace + 'tbl')]
            if (len(content) == len(restore_lines) + 1 and content[-1].tag == namespace + 'p' and
                    not docx_paragraph_text(content[-1], namespace)):
                body.remove(content[-1])
        items = [node for node in body if node.tag in (namespace + 'p', namespace + 'tbl')]
        for position, node in enumerate(items):
            if table_positions is not None and position not in table_positions:
                continue
            if restore and node.tag == namespace + 'tbl':
                marker = table_marker(word_table_rows(node, namespace))
                if marker not in tables:
                    raise ValueError('A saved table differs from the original writing plan.')
                paragraph = OxmlElement('w:p')
                paragraph.add_r().add_t(marker)
                body.replace(node, paragraph)
                changed = True
            elif not restore and node.tag == namespace + 'p':
                marker = docx_paragraph_text(node, namespace)
                if marker in tables and tables[marker]:
                    block = tables[marker].popleft()
                    body.replace(node, make_word_table(block.table, block.table_parts, add_link))
                    changed = True
        if not changed:
            return path
        directory = path.parent / ('table-working' if restore else 'table-output')
        directory.mkdir(exist_ok=True)
        converted = directory / path.name
        with zipfile.ZipFile(converted, 'w') as output:
            output.comment = original.comment
            for item in original.infolist():
                replacement = root if item.filename == main else rels if added_links and item.filename == rels_name else None
                data = (etree.tostring(replacement, encoding='UTF-8', xml_declaration=True)
                        if replacement is not None else original.read(item))
                output.writestr(copy(item), data)
            if added_links and rels_name not in original.namelist():
                output.writestr(rels_name, etree.tostring(rels, encoding='UTF-8', xml_declaration=True))
    return converted


def verify_table_links(root, source_links, expected_lines, blocks):
    namespace = '{' + etree.QName(root).namespace + '}'
    tables = root.find(namespace + 'body').findall(namespace + 'tbl')
    slots = {}
    for block in blocks:
        if block.table is not None:
            slots.setdefault(table_marker(block.table), deque()).append(block)
    for table, marker in zip(tables, (line for line in expected_lines if TABLE_MARKER.fullmatch(line))):
        if marker not in slots or not slots[marker]:
            raise DocumentTextMismatch('A saved Word table is outside the writing plan.')
        block = slots[marker].popleft()
        if block.table_parts is None:
            continue
        for row, expected_row in zip(table.findall(namespace + 'tr'), block.table_parts):
            for cell, expected_cell in zip(row.findall(namespace + 'tc'), expected_row):
                actual = []
                for hyperlink in cell.iter(namespace + 'hyperlink'):
                    relationship = source_links.get(hyperlink.get(qn('r:id')))
                    if relationship is None or relationship.get('TargetMode') != 'External':
                        raise DocumentTextMismatch('A saved Word table has an invalid hyperlink.')
                    target = relationship.get('Target', '')
                    anchor = hyperlink.get(namespace + 'anchor')
                    actual.append(target + '#' + anchor if anchor and '#' not in target else target)
                if not links_match(actual, [target for _, _, target in part_links(expected_cell)]):
                    raise DocumentTextMismatch('A saved Word table cell has different hyperlinks.')


def check_saved_docx(path, expected_lines=None, *, expected_info=None, expected_links=None, table_blocks=(),
                     allow_legacy_sitting=False):
    with zipfile.ZipFile(path) as archive:
        xml, relationships, main = read_docx_package(archive)
    if not allow_legacy_sitting and sitting_parts(xml):
        raise ValueError('The saved DOCX still contains older Essay Writer recovery data.')
    if expected_lines is not None:
        expected_lines = list(expected_lines)
        if comparable_docx_lines(xml[main], expected_lines) != expected_lines:
            raise DocumentTextMismatch('The saved DOCX text differs from the intended document. Review it in Word.')
        if any(TABLE_MARKER.fullmatch(line) for line in expected_lines):
            verify_table_links(xml[main], package_relationship_map(xml, relationships).get(main, {}),
                               expected_lines, table_blocks)
    if expected_info:
        properties = properties_from_package(xml, relationships)
        mismatches = document_property_mismatches(properties, expected_info)
        if mismatches:
            raise ValueError('The saved DOCX has different values for ' + ', '.join(mismatches) + '.')
    if expected_links is not None:
        actual_links, issues = inspect_package_links(xml, relationships, main)
        if issues or not links_match(actual_links, expected_links):
            raise DocumentTextMismatch('The saved DOCX has missing or different hyperlinks.')
    namespace, paragraphs = docx_body_paragraphs(xml[main])
    return docx_content_notes(xml) + docx_text_notes(
        [docx_paragraph_text(paragraph, namespace) for paragraph in paragraphs])


def remove_sitting_parts(payload, working):
    """Remove the known app parts and their links from a temporary DOCX."""
    with zipfile.ZipFile(BytesIO(payload)) as original:
        xml, relationships, _ = read_docx_package(original)
        removed = sitting_parts(xml)
        if not removed:
            return False, docx_content_notes(xml)
        if any(link.get('Type', '').endswith('/digital-signature/origin')
               for link, _ in relationships[ROOT_RELS_FILE][1]):
            raise ValueError('This DOCX is digitally signed. Changing its package would invalidate the signature.')

        app_properties = set()
        other_targets = set()
        for source, links in relationships.values():
            for link, target in links:
                if source in removed and link.get('Type') == RELATIONSHIP_TYPE.CUSTOM_XML_PROPS:
                    app_properties.add(target)
                elif source not in removed:
                    other_targets.add(target)
        removed.update(app_properties - other_targets)

        changes = set()
        for name, (source, links) in relationships.items():
            if source in removed:
                removed.add(name)
                continue
            for link, target in links:
                if target in removed:
                    xml[name].remove(link)
                    changes.add(name)
        types = xml[CONTENT_TYPES_FILE]
        for node in types.findall(PACKAGE_TYPES + 'Override'):
            if node.attrib['PartName'].lstrip('/') in removed:
                types.remove(node)
                changes.add(CONTENT_TYPES_FILE)

        with zipfile.ZipFile(working, 'w') as output:
            output.comment = original.comment
            for item in original.infolist():
                name = item.filename
                if name in removed:
                    continue
                if name in changes:
                    data = etree.tostring(xml[name], encoding='UTF-8', xml_declaration=True)
                else:
                    data = original.read(item)
                output.writestr(copy(item), data)

        notes = check_saved_docx(working)
        with zipfile.ZipFile(working) as checked:
            for name in set(original.namelist()) - removed - changes:
                if original.read(name) != checked.read(name):
                    raise ValueError(f'Cleanup changed a part outside the recovery data: {name}.')
    return True, notes


def clean_existing_docx(path):
    path = Path(path).resolve()
    payload = path.read_bytes()
    expected_hash = hashlib.sha256(payload).hexdigest()
    publication = None
    with tempfile.TemporaryDirectory(dir=path.parent) as directory:
        working = Path(directory) / path.name
        changed, notes = remove_sitting_parts(payload, working)
        if changed:
            try:
                state, _ = sitting_history_from_bytes(payload)
            except (ValueError, KeyError, TypeError):
                state = None
            shutil.copymode(path, working)
            publication = commit_document(path, working, expected_hash, state)
    return changed, notes, publication


def show_document_notes(notes):
    if notes:
        messagebox.showinfo('Document check', '\n'.join(notes))


def saved_docx_properties(core, application):
    def value(root, name):
        node = root.find('{*}' + name) if root is not None else None
        return node.text.strip() if node is not None and node.text else None

    return {
        'title': value(core, 'title'),
        'author': value(core, 'creator'),
        'last_modified_by': value(core, 'lastModifiedBy'),
        'created': value(core, 'created'),
        'modified': value(core, 'modified'),
        'revision_property': value(core, 'revision'),
        'editing_minutes': value(application, 'TotalTime'),
        'application': value(application, 'Application'),
        'app_version': value(application, 'AppVersion'),
        'saved_words': value(application, 'Words'),
    }


def properties_from_package(xml, relationships):
    root_parts = {link.get('Type', '').rsplit('/', 1)[-1]: xml.get(target)
                  for link, target in relationships[ROOT_RELS_FILE][1]}
    return saved_docx_properties(root_parts.get('core-properties'), root_parts.get('extended-properties'))


@dataclass(frozen=True)
class DiagnosticCheck:
    group: str
    label: str
    status: str
    summary: str
    detail: str = ''
    action: str = ''


@dataclass(frozen=True)
class DocumentDiagnostics:
    path: Path
    scanned_at: datetime
    file_size: int | None
    word_count: int | None
    properties: dict
    checks: tuple[DiagnosticCheck, ...]
    expected_lines: tuple[str, ...] | None = None
    expected_info: dict | None = None
    expected_links: tuple[str, ...] | None = None

    @property
    def status_counts(self):
        return Counter(check.status for check in self.checks)

    @property
    def attention(self):
        errors = (check for check in self.checks if check.status == 'Error')
        reviews = [check for check in self.checks if check.status == 'Review']
        reviews.sort(key=lambda check: check.label != 'Recorded dates')
        return (*errors, *reviews)


DIAGNOSTIC_PROPERTIES = (
    ('Document title', 'title', 'The stored file title. The visible title is checked separately.'),
    ('Author', 'author', 'The stored creator label. It can come from a profile, template, or editable property.'),
    ('Last modified by', 'last_modified_by', 'The editor label stored at the last save, often from the saving application’s profile.'),
    ('Created', 'created', 'The document creation timestamp recorded in the file.'),
    ('Last modified', 'modified', 'The modification timestamp recorded in the file.'),
    ('Editing time (minutes)', 'editing_minutes',
     'The application-reported total in minutes. It can include idle time and does not measure time spent typing.'),
    ('Revision count', 'revision_property',
     'The application’s stored revision number. It does not count individual edits or keystrokes.'),
    ('Application', 'application',
     'The application label stored in the package. A template or later save can supply it.'),
    ('Application version', 'app_version', 'The version label recorded in the package, which can be inherited from a template.'),
    ('Application word count', 'saved_words',
     'The count recorded at a save. The overview also counts words in the current main body.'),
)
DIAGNOSTICS_LOG_LOCK = threading.Lock()


def diagnostic_result(group, label, issues, when_clear, status='Review', *, action=''):
    issues = list(issues)
    if issues:
        summary = issues[0] if len(issues) == 1 else f'{issues[0]} ({len(issues) - 1} more)'
        return DiagnosticCheck(group, label, status, summary, '\n'.join(issues), action)
    return DiagnosticCheck(group, label, 'Pass', when_clear)


def recorded_date_check(properties):
    group, label = 'Document properties', 'Recorded dates'
    action = 'Verify the date against the original file or version history if the date matters.'
    timestamps = {}
    unavailable = []
    for key, field in (('created', 'Creation'), ('modified', 'Last modified')):
        stored = properties.get(key)
        if not stored:
            unavailable.append(f'{field} timestamp is absent.')
            continue
        try:
            timestamps[key] = datetime.fromisoformat(stored.replace('Z', '+00:00'))
        except ValueError:
            unavailable.append(f'{field} timestamp could not be interpreted as a date.')

    created, modified = timestamps.get('created'), timestamps.get('modified')
    issues = []
    if created is not None:
        template_default = datetime(2013, 12, 23, 23, 15, tzinfo=timezone.utc)
        date = created.date()
        if (date == template_default.date() or
                (created.utcoffset() is not None and created == template_default)):
            issues.append('Creation date December 23, 2013 matches an older DOCX template default.')
            issues.append('The date may have been inherited from the template used to create the document.')
        elif (date.year, date.month, date.day) in {(1, 1, 1), (1601, 1, 1), (1970, 1, 1)}:
            issues.append(f'Creation date {date.isoformat()} matches a common placeholder date.')
            issues.append('The value may come from a template or a default used by the saving application.')

    if created is not None and modified is not None:
        try:
            if modified < created:
                issues.append('The stored modification date is earlier than the creation date.')
        except TypeError:
            unavailable.append('The date values use different time-zone formats.')

    detail = '\n'.join((*issues, *unavailable))
    if issues:
        return DiagnosticCheck(group, label, 'Review', issues[0], detail, action)
    if unavailable:
        return DiagnosticCheck(group, label, 'Not Checked', 'Date consistency could not be fully checked.', detail)
    return DiagnosticCheck(group, label, 'Pass',
                           'The stored dates are consistent and do not match a known template default.')


def related_parts(relationships, source):
    return [(link.get('Type', '').rsplit('/', 1)[-1], target)
            for path, links in relationships.values() if path == source
            for link, target in links]


def custom_xml_check(xml, relationships):
    group, label = 'Package and XML', 'Custom XML parts'
    bibliography_namespaces = {
        'http://schemas.openxmlformats.org/officeDocument/2006/bibliography',
        'http://purl.oclc.org/ooxml/officeDocument/bibliography',
    }
    datastore_namespaces = {
        'http://schemas.openxmlformats.org/officeDocument/2006/customXml',
        'http://purl.oclc.org/ooxml/officeDocument/customXml',
    }
    related = {target for _, links in relationships.values() for link, target in links
               if link.get('Type', '').rsplit('/', 1)[-1] in ('customXml', 'customXmlProps')}
    paths = sorted(name for name in xml if not name.casefold().endswith('.rels') and
                   (name.casefold().startswith('customxml/') or name in related))
    purposes, props, app_data = {}, set(), []
    for path in paths:
        root = etree.QName(xml[path])
        if root.text == SITTING_HISTORY_TAG:
            app_data.append(path)
            purposes[path] = 'Legacy Essay Writer recovery data'
        elif root.namespace in bibliography_namespaces and root.localname in ('Sources', 'Source'):
            purposes[path] = 'Word bibliography sources'
        elif root.namespace in datastore_namespaces and root.localname == 'datastoreItem':
            props.add(path)
            purposes[path] = 'Custom XML data-store properties'
        else:
            purposes[path] = f'Purpose not recognized (root {root.text})'

    for path in sorted(props):
        owners = sorted(source for source, links in relationships.values() if source in purposes
                        for link, target in links if target == path
                        and link.get('Type', '').endswith('/customXmlProps'))
        if owners:
            classes = ', '.join(dict.fromkeys(purposes[owner] for owner in owners if owner not in props))
            if classes:
                purposes[path] += f' for {classes}'
            purposes[path] += ' (' + ', '.join(owners) + ')'

    inventory = '\n'.join(f'{path} — {purposes[path]}' for path in paths)
    if app_data:
        return DiagnosticCheck(group, label, 'Review',
                               'Legacy Essay Writer recovery data is embedded in this document.',
                               inventory,
                               'If you only need the essay, review the recovery information in a separate copy before sharing.')
    summary = f'{len(paths)} custom XML parts inventoried.' if paths else 'No custom XML parts found.'
    return DiagnosticCheck(group, label, 'Pass', summary, inventory)


def document_markup_check(xml):
    """Separate Word review markup from hidden or temporary text in live stories."""
    group, label = 'Package and XML', 'Comments, hidden text, and tracked changes'
    story_kinds = {'document', 'hdr', 'ftr', 'footnotes', 'endnotes', 'comments'}
    comments, tracked, hidden, sample = False, False, False, False
    for root in xml.values():
        name = etree.QName(root)
        ns = '{' + (name.namespace or '') + '}'
        if ns not in WORD_NAMESPACES or name.localname not in story_kinds:
            continue
        comments |= next(root.iter(ns + 'comment', ns + 'commentReference'), None) is not None
        tracked |= next(root.iter(*(ns + tag for tag in (
            'ins', 'del', 'moveFrom', 'moveTo', 'rPrChange', 'pPrChange',
            'sectPrChange', 'tblPrChange'))), None) is not None
        for run in root.iter(ns + 'r'):
            if not any((node.text or '').strip() for node in run.iter(ns + 't')):
                continue
            properties = run.find(ns + 'rPr')
            if properties is not None:
                hidden |= any(node.get(ns + 'val') not in ('0', 'false', 'off')
                              for node in properties.iter(ns + 'vanish', ns + 'webHidden'))
        sample |= LAB_SAMPLE.strip() in ''.join(node.text or '' for node in root.iter(ns + 't', ns + 'delText'))
    observations = []
    if comments:
        observations.append('Word comments are present.')
    if tracked:
        observations.append('Tracked changes are present.')
    issues = []
    if hidden:
        issues.append('Some stored text has explicit hidden-text formatting.')
    if sample:
        issues.append('Text from the Word Experiment sample is present.')
    if issues:
        return DiagnosticCheck(group, label, 'Review', issues[0], '\n'.join((*issues, *observations)),
                               'Review the hidden or temporary text in Word and confirm it belongs in the document.')
    summary = 'Ordinary Word review markup was inventoried.' if observations else 'No review markup was found.'
    return DiagnosticCheck(group, label, 'Pass', summary, '\n'.join(observations))


def package_part_checks(xml, relationships, main, nsp):
    kinds = {'styles': 'styles', 'numbering': 'numbering', 'header': 'hdr', 'footer': 'ftr'}
    parts = related_parts(relationships, main)
    issues = [f'{target} has an unexpected root for a {kind} part.'
              for kind, target in parts if kind in kinds
              if target not in xml or xml[target].tag != nsp + kinds[kind]]
    single_parts = dict(parts)
    numbering = xml.get(single_parts.get('numbering'))
    styles = xml.get(single_parts.get('styles'))
    actual_ids = ({part.get(nsp + 'numId') for part in numbering.findall(nsp + 'num')}
                  if numbering is not None else set())
    sources = [xml[main]] + ([styles] if styles is not None else [])
    required_ids = {ref.get(nsp + 'val') for root in sources for ref in root.iter(nsp + 'numId')}
    missing = required_ids - actual_ids - {'0', None}
    if missing:
        issues.append('Numbering IDs lack definitions: ' + ', '.join(sorted(missing)) + '.')
    if numbering is not None:
        abstract_ids = {part.get(nsp + 'abstractNumId') for part in numbering.findall(nsp + 'abstractNum')}
        required_ids = {part.get(nsp + 'val') for part in numbering.iter(nsp + 'abstractNumId')}
        missing = required_ids - abstract_ids - {None}
        if missing:
            issues.append('Abstract numbering IDs lack definitions: ' + ', '.join(sorted(missing)) + '.')
    return diagnostic_result('Package and XML', 'Word document parts', issues,
                             'Declared styles, numbering, headers, and footers are readable.', 'Error',
                             action='Open the file in Word to check the affected component. Keep a copy before repairing it.')


class WordStyles:
    """Resolve paragraph and character styles used by a saved Word document."""

    def __init__(self, namespace, root, theme):
        self.namespace = namespace
        self.styles = {}
        self.default_paragraph = None
        self.defaults = None
        self.theme_fonts = {}
        if root is not None:
            self.styles = {item.get(namespace + 'styleId'): item for item in root.findall(namespace + 'style')}
            self.default_paragraph = next((identity for identity, item in self.styles.items()
                                           if item.get(namespace + 'default') in ('1', 'true', 'on')
                                           and item.get(namespace + 'type') == 'paragraph'), None)
            self.defaults = root.find(namespace + 'docDefaults')
        if theme is not None:
            scheme = theme.find('.//{*}fontScheme')
            if scheme is not None:
                for prefix in ('major', 'minor'):
                    font = scheme.find('{*}' + prefix + 'Font/{*}latin')
                    if font is not None and font.get('typeface'):
                        self.theme_fonts[prefix] = font.get('typeface')

    def inheritance(self, identity):
        collected = []
        visited = set()
        while identity in self.styles and identity not in visited:
            visited.add(identity)
            style = self.styles[identity]
            collected.append(style)
            base = style.find(self.namespace + 'basedOn')
            identity = base.get(self.namespace + 'val') if base is not None else None
        return list(reversed(collected))

    def paragraph(self, paragraph):
        ns = self.namespace
        selected = paragraph.find(ns + 'pPr/' + ns + 'pStyle')
        identity = selected.get(ns + 'val') if selected is not None else self.default_paragraph
        chosen = self.styles.get(identity)
        name = chosen.find(ns + 'name') if chosen is not None else None
        return name.get(ns + 'val', identity) if name is not None else identity, self.inheritance(identity)

    def properties(self, kind, styles, direct):
        ns = self.namespace
        defaults = self.defaults.find(ns + kind + 'Default/' + ns + kind) if self.defaults is not None else None
        values = (defaults, *(style.find(ns + kind) for style in styles), direct)
        return [value for value in values if value is not None]

    def attributes(self, properties, name):
        ns = self.namespace
        result = {}
        for node in properties:
            child = node.find(ns + name)
            if child is not None:
                result.update(child.attrib)
        return result

    def font(self, properties):
        ns = self.namespace
        fonts = self.attributes(properties, 'rFonts')
        themed = fonts.get(ns + 'asciiTheme') or fonts.get(ns + 'hAnsiTheme') or ''
        typeface = next((self.theme_fonts[prefix] for prefix in self.theme_fonts
                         if themed.startswith(prefix)), None)
        # A later explicit font in the same channel overrides an inherited theme font.
        for node in reversed(properties):
            font = node.find(ns + 'rFonts')
            if font is None:
                continue
            own_theme = font.get(ns + 'asciiTheme') or font.get(ns + 'hAnsiTheme')
            own_name = font.get(ns + 'ascii') or font.get(ns + 'hAnsi')
            if own_theme:
                typeface = next((self.theme_fonts[prefix] for prefix in self.theme_fonts
                                 if own_theme.startswith(prefix)), None)
                break
            if own_name:
                typeface = own_name
                break
        size = self.attributes(properties, 'sz').get(ns + 'val')
        try:
            return typeface, int(size) / 2
        except (TypeError, ValueError):
            return typeface, None


def apa_diagnostic_checks(xml, relationships, main, expected_info):
    group = 'APA formatting'
    root = xml[main]
    ns = '{' + etree.QName(root).namespace + '}'
    parts = dict(related_parts(relationships, main))
    styles = WordStyles(ns, xml.get(parts.get('styles')), xml.get(parts.get('theme')))
    layout = []
    for index, paragraph in enumerate(root.find(ns + 'body').findall(ns + 'p'), start=1):
        text = docx_paragraph_text(paragraph, ns)
        if not text.strip():
            continue
        name, chain = styles.paragraph(paragraph)
        ppr = styles.properties('pPr', chain, paragraph.find(ns + 'pPr'))
        runs = []
        for run in paragraph.iter(ns + 'r'):
            if next(run.iterancestors(ns + 'p'), None) is not paragraph:
                continue
            if not any((item.text or '').strip() for item in run.iter(ns + 't')):
                continue
            if any(node.tag in (ns + 'del', ns + 'moveFrom') for node in run.iterancestors()):
                continue
            direct_run = run.find(ns + 'rPr')
            selected = direct_run.find(ns + 'rStyle') if direct_run is not None else None
            rchain = styles.inheritance(selected.get(ns + 'val')) if selected is not None else []
            runs.append(styles.properties('rPr', [*chain, *rchain], direct_run))
        layout.append((index, name, ppr, runs))

    def attr(properties, name, attribute='val'):
        return styles.attributes(properties, name).get(ns + attribute)

    def enabled(properties, name):
        for node in reversed(properties):
            item = node.find(ns + name)
            if item is not None:
                return item.get(ns + 'val') not in ('0', 'false', 'off')
        return False

    bad = 'Error' if expected_info else 'Review'
    action = 'Open the document in Word and compare this setting with the intended APA formatting.'
    sections = [section for section in root.iter(ns + 'sectPr')
                if all(node.tag != ns + 'sectPrChange' for node in section.iterancestors())]
    margins = [(index, section.find(ns + 'pgMar')) for index, section in enumerate(sections, 1)]
    sides = tuple(ns + side for side in ('top', 'bottom', 'left', 'right'))
    issues = [f'Section {index} specifies a margin other than one inch.'
              for index, margin in margins if margin is not None
              and any(margin.get(side) not in (None, '1440') for side in sides)]
    if not issues and (not margins or any(margin is None or any(side not in margin.attrib for side in sides)
                                          for _, margin in margins)):
        checks = [DiagnosticCheck(group, 'One-inch margins', 'Not Checked',
                                  'The stored section margins could not all be resolved.')]
    else:
        checks = [diagnostic_result(group, 'One-inch margins', issues,
                                    'All sections specify one-inch margins.', bad, action=action)]

    if expected_info and expected_info.get('font') and expected_info.get('size'):
        allowed_fonts = {(expected_info['font'].casefold(), float(expected_info['size']))}
    else:
        allowed_fonts = {('times new roman', 12), ('arial', 11), ('calibri', 11),
                         ('georgia', 11), ('lucida sans unicode', 10), ('computer modern', 10)}
    fonts = {styles.font(run) for _, _, _, runs in layout for run in runs}
    mismatched_fonts = [f'{name}, {size:g} pt' for name, size in sorted(fonts, key=str)
                        if name and size is not None and (name.casefold(), size) not in allowed_fonts]
    if mismatched_fonts:
        expectation = 'the intended font' if expected_info else 'the common APA options'
        issues = [f'Text uses {font}, which differs from {expectation}.' for font in mismatched_fonts]
        checks.append(diagnostic_result(group, 'Body font and size', issues, '', bad, action=action))
    elif not fonts or any(not name or size is None for name, size in fonts):
        checks.append(DiagnosticCheck(group, 'Body font and size', 'Not Checked',
                                      'The font and size could not be resolved for all body text.'))
    else:
        checks.append(DiagnosticCheck(group, 'Body font and size', 'Pass',
                                      'Text uses the intended or supported APA font and point size.'))

    body_role = APA_STYLES['body']
    bodies = [(index, ppr) for index, name, ppr, _ in layout if name == body_role]
    if not bodies:
        checks.append(DiagnosticCheck(group, 'Body spacing and first-line indent', 'Not Checked',
                                      'The expected APA body style did not identify paragraphs to check.'))
    else:
        issues = [f'Paragraph {index} differs from double spacing or a half-inch first-line indent.'
                  for index, ppr in bodies if attr(ppr, 'spacing', 'line') != '480'
                  or attr(ppr, 'spacing', 'lineRule') not in (None, 'auto')
                  or attr(ppr, 'ind', 'firstLine') != '720']
        checks.append(diagnostic_result(group, 'Body spacing and first-line indent', issues,
                                        'Body paragraphs are double spaced with a half-inch first-line indent.', bad,
                                        action=action))

    first_title = APA_STYLES['first_page_title']
    cover = [(name, ppr, runs) for _, name, ppr, runs in layout
             if name in {APA_STYLES['cover'], APA_STYLES['cover_title'], APA_STYLES['essay_title'], first_title}]
    if not cover:
        checks.append(DiagnosticCheck(group, 'Title page and essay title', 'Not Checked',
                                      'The title roles could not be identified by their paragraph styles.'))
    else:
        issues = []
        names = [name for name, _, _ in cover]
        include_cover = (expected_info or {}).get('include_title_page', first_title not in names)
        if not include_cover:
            if names != [first_title] or layout[0][1] != first_title or enabled(cover[0][1], 'pageBreakBefore'):
                issues.append('Expected the essay title on the first page without a separate title page.')
        elif not {APA_STYLES['cover_title'], APA_STYLES['essay_title']} <= set(names):
            issues.append('The cover title or repeated essay title is missing.')
        for name, ppr, runs in cover:
            if attr(ppr, 'jc') != 'center':
                issues.append(f'{name} is not centered.')
            if name != APA_STYLES['cover'] and (not runs or not all(enabled(run, 'b') for run in runs)):
                issues.append(f'{name} is not bold.')
            if name == APA_STYLES['essay_title'] and not enabled(ppr, 'pageBreakBefore'):
                issues.append('The repeated title has no page break before it.')
        checks.append(diagnostic_result(group, 'Title page and essay title', dict.fromkeys(issues),
                                        'Cover text and both title styles match the intended setup.' if include_cover
                                        else 'The essay title starts on the first page.', bad, action=action))

    def is_page_field(header):
        if header is None:
            return False
        instructions = [item.get(ns + 'instr', '') for item in header.iter(ns + 'fldSimple')]
        instructions.extend(''.join(node.text or '' for node in p.iter(ns + 'instrText'))
                            for p in header.iter(ns + 'p'))
        return any(re.search(r'\bPAGE(?:\s|$)', word, re.IGNORECASE) for word in instructions)

    headers = [xml.get(target) for kind, target in related_parts(relationships, main) if kind == 'header']
    page_field = any(map(is_page_field, headers))
    require_pages = (expected_info or {}).get('page_numbers')
    if require_pages is None:
        checks.append(DiagnosticCheck(group, 'Page numbering', 'Pass' if page_field else 'Not Checked',
                                      'A PAGE field is present in the Word headers.' if page_field else
                                      'No header PAGE field was found and intended numbering was not supplied.'))
    else:
        issues = ([] if page_field == require_pages else
                  ['No PAGE field was found in the Word headers.' if require_pages else
                   'A PAGE field was found despite page numbering being disabled.'])
        checks.append(diagnostic_result(group, 'Page numbering', issues,
                                        'Page numbering follows the selected layout.', bad, action=action))

    refs = [(index, ppr) for index, name, ppr, _ in layout if name == APA_STYLES['reference']]
    if refs:
        issues = [f'Reference paragraph {index} lacks a half-inch hanging indent.'
                  for index, ppr in refs if attr(ppr, 'ind', 'hanging') != '720'
                  or (attr(ppr, 'ind', 'left') or attr(ppr, 'ind', 'start')) != '720']
        checks.append(diagnostic_result(group, 'Reference entries', issues,
                                        'Reference entries use a half-inch hanging indent.', bad, action=action))
    else:
        checks.append(DiagnosticCheck(group, 'Reference entries', 'Not Checked',
                                      'No entries use the named APA reference style.'))

    heading_roles = {APA_STYLES[kind]: kind for kind in ('heading1', 'heading2', 'heading3')}
    headings = [(index, heading_roles[name], ppr, runs) for index, name, ppr, runs in layout
                if name in heading_roles]
    if headings:
        issues = [f'Heading paragraph {index} does not match the selected heading level.'
                  for index, kind, ppr, runs in headings
                  if attr(ppr, 'jc') != ('center' if kind == 'heading1' else 'left')
                  or not runs or not all(enabled(run, 'b') for run in runs)
                  or (kind == 'heading3' and not all(enabled(run, 'i') for run in runs))]
        checks.append(diagnostic_result(group, 'Heading levels', issues,
                                        'Recognized heading styles have the expected alignment and emphasis.', bad,
                                        action=action))
    else:
        checks.append(DiagnosticCheck(group, 'Heading levels', 'Not Checked',
                                      'No headings use the named APA heading styles.'))
    return checks


def scan_docx(path, *, expected_lines=None, expected_info=None, expected_links=None):
    """Inspect a file read-only and retain trusted source expectations for Refresh."""
    path = Path(path).resolve()
    scanned_at = datetime.now(timezone.utc)
    file_size = None
    expected_lines = tuple(expected_lines) if expected_lines is not None else None
    expected_info = dict(expected_info) if expected_info is not None else None
    expected_links = tuple(expected_links) if expected_links is not None else None
    try:
        file_size = path.stat().st_size
        with zipfile.ZipFile(path) as archive:
            xml, relationships, main = read_docx_package(archive)
    except (OSError, ValueError, KeyError, RuntimeError, zipfile.BadZipFile, etree.XMLSyntaxError) as exc:
        check = DiagnosticCheck('Package and XML', 'Readable DOCX package', 'Error',
                                'The selected file could not be read as a valid DOCX.', str(exc),
                                'Confirm that you selected a DOCX. If Word can open it, save a new copy and scan that copy.')
        return DocumentDiagnostics(path, scanned_at, file_size, None, {}, (check,),
                                   expected_lines, expected_info, expected_links)

    checks = [DiagnosticCheck('Package and XML', 'Readable DOCX package', 'Pass',
                              'The ZIP, XML, content types, and internal relationship targets were read successfully.')]
    properties = properties_from_package(xml, relationships)
    namespace, paragraphs = docx_body_paragraphs(xml[main])
    lines = [docx_paragraph_text(paragraph, namespace) for paragraph in paragraphs]
    actual_links, link_issues = inspect_package_links(xml, relationships, main)
    checks.append(package_part_checks(xml, relationships, main, namespace))
    checks.append(diagnostic_result('Package and XML', 'Hyperlinks and relationship references', link_issues,
                                    'Package references resolve and recognized web hyperlinks are well formed.', 'Error',
                                    action='Review the affected links or objects in Word. Use a copy if a repair is needed.'))
    checks.extend((document_markup_check(xml), custom_xml_check(xml, relationships)))
    embedded = {target for _, links in relationships.values() for link, target in links
                if link.get('Type', '').rsplit('/', 1)[-1] in ('image', 'oleObject', 'package', 'chart')}
    checks.append(DiagnosticCheck('Package and XML', 'Embedded content', 'Pass',
                                  f'{len(embedded)} embedded targets were inventoried.',
                                  'Package targets were checked. Embedded files were not opened.'))
    if any((expected_info or {}).get(key, '').strip() for key in ('title', 'name')):
        mismatches = document_property_mismatches(properties, expected_info)
        checks.append(diagnostic_result('Document properties', 'Title and author',
                                        [f'The saved {name} differs from the supplied value.' for name in mismatches],
                                        'The supplied values agree with the saved properties.', 'Error',
                                        action='Check the title and author settings against Document Properties in Word.'))
    else:
        checks.append(DiagnosticCheck('Document properties', 'Title and author', 'Not Checked',
                                      'No expected title or author was supplied for comparison.',
                                      'The values stored in the file are listed under Document Properties.'))
    checks.append(recorded_date_check(properties))
    if expected_lines is None:
        checks.append(DiagnosticCheck('Text and links', 'Source text comparison', 'Not Checked',
                                      'The original essay source is unavailable for comparison.'))
    else:
        actual_lines = comparable_docx_lines(xml[main], expected_lines)
        differences = next((i for i, (actual, expected) in enumerate(zip(actual_lines, expected_lines), 1)
                            if actual != expected), None)
        issues = []
        if differences is not None:
            issues.append(f'Paragraph {differences} differs from the intended essay.')
        if len(actual_lines) != len(expected_lines):
            issues.append(f'Saved paragraphs counted {len(actual_lines)}, expected {len(expected_lines)}.')
        checks.append(diagnostic_result('Text and links', 'Source text comparison', issues,
                                        'The saved paragraph text matches the supplied source.', 'Error',
                                        action='Compare the affected paragraph in Word with the original source.'))
    if expected_links is not None:
        issues = [] if links_match(actual_links, expected_links) else [
            'The saved hyperlink targets differ from the supplied source.']
        checks.append(diagnostic_result('Text and links', 'Source hyperlink comparison', issues,
                                        f'{len(actual_links)} hyperlink targets match the source.', 'Error',
                                        action='Compare Word’s hyperlink addresses with the intended URLs.'))
    else:
        checks.append(DiagnosticCheck('Text and links', 'Source hyperlink comparison', 'Not Checked',
                                      'Expected hyperlink targets are unavailable for comparison.'))

    observations = [note for note in docx_text_notes(lines) if not note.startswith('Possible unrendered Markdown')]
    leftover = re.compile(r'(?m)^[ \t]{0,3}(?:#{1,6}[ \t]+\S|\x60{3,}|~{3,})|\*\*[^*\n]+\*\*')
    issues = []
    if expected_lines is None:
        marked = sum(bool(leftover.search(line)) for line in lines)
        if marked:
            issues.append(f'{marked} paragraph(s) contain possible unrendered Markdown.')
        prose = Counter(' '.join(line.split()) for line in lines if len(line.split()) >= 10)
        repeated = sum(count - 1 for count in prose.values() if count > 1)
        if repeated:
            observations.append(f'{repeated} long paragraph(s) repeat text found elsewhere in the body.')
    if issues:
        checks.append(DiagnosticCheck('Text and links', 'Text and paragraph markers', 'Review', issues[0],
                                      '\n'.join((*issues, *observations)),
                                      'Review the indicated formatting in Word and keep any intentional characters.'))
    else:
        checks.append(DiagnosticCheck('Text and links', 'Text and paragraph markers', 'Pass',
                                      'Paragraph markers inventoried.', '\n'.join(observations)))
    if mixed_prose_apostrophes(xml, relationships, main):
        checks.append(DiagnosticCheck('Text and links', 'Prose apostrophes', 'Review',
                                      'Ordinary body prose mixes straight and curly apostrophes.'))
    checks.extend(apa_diagnostic_checks(xml, relationships, main, expected_info))
    count = sum(len(line.split()) for line in lines)
    return DocumentDiagnostics(path, scanned_at, file_size, count, properties, tuple(checks),
                               expected_lines, expected_info, expected_links)


def diagnostic_count_summary(report):
    counts = report.status_counts
    return (f'{len(report.checks)} checks · {counts["Pass"]} Passed · {counts["Review"]} Need Review · '
            f'{counts["Error"]} Failed · {counts["Not Checked"]} Could Not Be Checked')


def format_diagnostic_attention(report):
    if not report.attention:
        return 'No warnings or errors need attention.'
    return '\n\n'.join(
        f'{check.label} — {check.status}\n{check.summary}\nRecommended action — {check.action}'
        for check in report.attention)


def format_diagnostics(report):
    lines = ['Essay Writer V19 diagnostics', '',
             f'File                 {report.path.name}',
             f'Location             {report.path.parent}',
             f'Scanned (UTC)         {report.scanned_at:%Y-%m-%d %H:%M:%S}',
             f'File size            {report.file_size:,} bytes' if report.file_size is not None else
             'File size            Unavailable',
             f'Body words (counted) {report.word_count:,}' if report.word_count is not None else
             'Body words (counted) Unavailable',
             diagnostic_count_summary(report), '',
             'Needs Attention', format_diagnostic_attention(report), '']
    if report.properties:
        lines.extend(['Stored document properties'])
        for label, key, description in DIAGNOSTIC_PROPERTIES:
            lines.extend([f'{label:<24} {report.properties.get(key) or "(not recorded)"}', '  ' + description])
    for group in dict.fromkeys(check.group for check in report.checks):
        lines.extend(['', group])
        for check in report.checks:
            if check.group == group:
                lines.append(f'{check.status:<11} {check.label} — {check.summary}')
                if check.detail and check.detail != check.summary:
                    lines.extend('  ' + line for line in check.detail.splitlines())
                if check.action:
                    lines.append('  Recommended action — ' + check.action)
    return '\n'.join(lines) + '\n'


def queue_diagnostics(events, path, *, expected_lines=None, expected_info=None, expected_links=None, request=None):
    """Run a read-only check on the calling worker, publish to Tk through its queue."""
    try:
        report = scan_docx(path, expected_lines=expected_lines, expected_info=expected_info,
                           expected_links=expected_links)
    except Exception as exc:
        check = DiagnosticCheck('Diagnostics', 'Inspect document', 'Error',
                                'The scan could not finish.', f'{type(exc).__name__}: {exc}',
                                'Refresh the scan and use the technical detail if the problem persists.')
        report = DocumentDiagnostics(Path(path), datetime.now(timezone.utc), None, None, {}, (check,))
    record = {'utc': report.scanned_at.isoformat(), 'path': str(report.path),
              'checks': [check.__dict__ for check in report.checks]}
    try:
        with DIAGNOSTICS_LOG_LOCK:
            APP_DIR.mkdir(parents=True, exist_ok=True)
            with (APP_DIR / 'diagnostics.jsonl').open('a', encoding='utf-8') as log:
                log.write(json.dumps(record, ensure_ascii=False) + '\n')
    except OSError:
        # A local logging problem must not turn a verified Word save into a failure.
        pass
    events.put(('diagnostics', report, request))
    return report


def compare_saved_docx(earlier, later):
    texts = []
    for path in (earlier, later):
        with zipfile.ZipFile(path) as archive:
            xml, _, main = read_docx_package(archive)
        namespace, paragraphs = docx_body_paragraphs(xml[main])
        texts.append('\n'.join(docx_paragraph_text(p, namespace) for p in paragraphs).strip())
    before, after = texts
    changes = word_change_opcodes(before, after)
    added = [len(after[start:end].split()) for _, _, _, start, end in changes]
    return '\n'.join([
        'Saved DOCX comparison', '',
        f'Earlier file  {earlier}', f'Later file    {later}', '',
        f'Words in earlier file             {len(before.split())}',
        f'Words in later file               {len(after.split())}',
        f'Changed text ranges               {len(changes)}',
        f'Largest added or replaced range   {max(added, default=0)} words', '',
        'The comparison uses these two snapshots. Keystrokes and their timing are unavailable.',
    ])


def inspect_docx_metadata(path):
    """Read the stored properties and revision markup, without modifying a DOCX.

    A standard DOCX is a ZIP package. Report counts of *preserved* markup,
    not an inferred history of all the edits that may have occurred in Word.
    """
    path = Path(path).resolve()
    if not zipfile.is_zipfile(path):
        raise ValueError('Not a valid DOCX/ZIP document.')
    result = {'path': str(path), 'bytes': path.stat().st_size,
              'sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
              'word_xml_parts': 0, 'tracked_insertions': 0,
              'tracked_deletions': 0, 'tracked_moves': 0,
              'hidden_text_flags': 0, 'comment_anchors': 0,
              'stored_visible_chars': 0, 'stored_deleted_chars': 0,
              'sample_text_found_in_xml': False, 'main_body_text_sha256': None}

    with zipfile.ZipFile(path, 'r') as archive:
        names = set(archive.namelist())
        core = ET.fromstring(archive.read('docProps/core.xml')) if 'docProps/core.xml' in names else None
        app = ET.fromstring(archive.read('docProps/app.xml')) if 'docProps/app.xml' in names else None
        result.update(saved_docx_properties(core, app))
        for name in names:
            if not name.startswith('word/') or not name.endswith('.xml'):
                continue
            # Exclude layout and style parts, which contain markup unrelated to
            # the text's revision record (e.g. appearance settings).
            if not (name == 'word/document.xml' or name.startswith('word/header')
                    or name.startswith('word/footer') or name in (
                        'word/footnotes.xml', 'word/endnotes.xml', 'word/comments.xml')):
                continue
            payload = archive.read(name)
            result['word_xml_parts'] += 1
            root = ET.fromstring(payload)
            preserved_text = []
            for node in root.iter():
                kind = node.tag
                if kind == OOXML_W + 'ins':
                    result['tracked_insertions'] += 1
                elif kind == OOXML_W + 'del':
                    result['tracked_deletions'] += 1
                elif kind in (OOXML_W + 'moveFrom', OOXML_W + 'moveTo'):
                    result['tracked_moves'] += 1
                elif kind == OOXML_W + 'vanish':
                    result['hidden_text_flags'] += 1
                elif kind == OOXML_W + 'commentRangeStart':
                    result['comment_anchors'] += 1
                elif kind == OOXML_W + 't' and node.text:
                    preserved_text.append(node.text)
                    result['stored_visible_chars'] += len(node.text)
                elif kind == OOXML_W + 'delText' and node.text:
                    preserved_text.append(node.text)
                    result['stored_deleted_chars'] += len(node.text)
            if LAB_SAMPLE.strip() in ''.join(preserved_text):
                result['sample_text_found_in_xml'] = True
            if name == 'word/document.xml':
                # Text-only fingerprint of the primary document body. It is NOT
                # a complete check of formatting, comments, or embedded items.
                visible = ''.join(node.text or '' for node in root.iter()
                                  if node.tag == OOXML_W + 't')
                result['main_body_text_sha256'] = hashlib.sha256(
                    visible.encode('utf-8')).hexdigest()
    return result


def inspect_pptx_metadata(path):
    with zipfile.ZipFile(path) as archive:
        xml, relationships, main = read_office_package(archive, 'PPTX')
    presentation_type = 'application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml'
    if not any(node.get('PartName') == '/' + main and node.get('ContentType') == presentation_type
               for node in xml[CONTENT_TYPES_FILE]):
        raise ValueError('Select a standard .pptx presentation.')
    if any(link.get('Type', '').endswith('/vbaProject')
           for _, links in relationships.values() for link, _ in links):
        raise ValueError('Select a macro-free .pptx presentation.')
    root = xml[main]
    if etree.QName(root).localname != 'presentation':
        raise ValueError('The file has no presentation body.')
    by_source = {source: links for source, links in relationships.values()}
    slide_parts = {link.get('Id'): target for link, target in by_source.get(main, ())
                   if link.get('Type', '').endswith('/slide')}

    def paragraphs(part):
        return tuple(''.join('\n' if etree.QName(node).localname == 'br' else node.text or ''
                             for node in paragraph.iter('{*}t', '{*}br'))
                     for paragraph in xml[part].iter('{*}p'))

    slide_id_attributes = {f'{{{ns}}}id' for ns in RELATIONSHIP_NAMESPACES}
    slides = []
    for entry in root.findall('{*}sldIdLst/{*}sldId'):
        rel = next((value for key, value in entry.attrib.items()
                    if key in slide_id_attributes), None)
        if rel not in slide_parts:
            raise ValueError('A slide in the presentation is missing.')
        part = slide_parts[rel]
        notes = tuple(paragraphs(target) for link, target in by_source.get(part, ())
                      if link.get('Type', '').endswith('/notesSlide'))
        slides.append((entry.get('id'), paragraphs(part), notes))
    return dict(properties_from_package(xml, relationships), path=str(path), slides=slides)


def format_metadata_report(before, after, operation_count=None, elapsed=None,
                           source_info=None, source_unchanged=None, body_unchanged=None):
    """Compact factual report for the Word editing experiment."""
    def display(value):
        return 'Not available' if value is None or value == '' else str(value)

    powerpoint = 'slides' in after
    application = 'PowerPoint' if powerpoint else 'Word'
    lines = [application.upper() + ' EDITING EXPERIMENT', '=' * 46, 'File: ' + after['path'], '']
    if powerpoint:
        lines.append(f"Verified slide order, slide text and speaker notes ({len(after['slides'])} slides).")
    if body_unchanged is not None:
        lines.append('Main document text unchanged: ' + ('YES' if body_unchanged else 'NO - REVIEW DOCUMENT'))
    if operation_count is not None:
        lines.append('Temporary editing cycles: ' + str(operation_count))
    if elapsed is not None:
        lines.append(f'Experiment duration: {elapsed / 60:.1f} minutes')

    lines.extend(['', f'{"PROPERTY":<24} {"BEFORE":<22} AFTER', '-' * 66])
    properties = [
        ('Editing time (minutes)', 'editing_minutes'),
        ('Revision number', 'revision_property'),
        ('Created', 'created'),
        ('Last saved', 'modified'),
        ('Author', 'author'),
    ]
    for label, key in properties:
        old = display(before.get(key)) if before else '-'
        new = display(after.get(key))
        lines.append(f'{label:<24} {old:<22} {new}')
    lines.extend(['', f'Editing time is the value saved by {application} after temporary experiment activity.'])
    if after.get('sample_text_found_in_xml'):
        lines.append('The file contains Word Experiment sample text. Review the document in Word.')
    return '\n'.join(lines)


def time_edit_cycles(seconds, stop_signal, events, edit):
    operations = 0
    events.put(('lab_notice', 'Running low-frequency editing activity (at most one cycle every 30 seconds).'))
    started = time.monotonic()
    events.put(('lab_started', started))
    deadline = started + seconds
    next_notice = started + 10
    while not stop_signal.is_set() and time.monotonic() < deadline:
        edit()
        operations += 1
        if time.monotonic() >= next_notice:
            events.put(('lab_notice', f'Experiment active: {operations} temporary edit cycles.'))
            next_notice = time.monotonic() + 10
        remaining = deadline - time.monotonic()
        if remaining > 0:
            stop_signal.wait(min(30.0, remaining))
    elapsed = time.monotonic() - started
    return operations, elapsed


def run_original_word_experiment(seconds, stop_signal, events, source_path):
    """Timed Word editing experiment on a selected, existing original DOCX.

    Saves at the original path. Does not set metadata values manually.
    Temporary sample text is inserted and deleted; it is verified afterward.
    """
    source = Path(source_path).resolve()
    word = document = pythoncom = None
    saved = False
    try:
        if not source.is_file() or source.suffix.lower() != '.docx':
            raise ValueError('Select an existing DOCX file.')
        if source.name.startswith('~$'):
            raise ValueError('Select the document, not a temporary Word lock file.')
        before = inspect_docx_metadata(source)
        try:
            import pythoncom
            from win32com.client import DispatchEx
        except ImportError as exc:
            raise RuntimeError('Microsoft Word for Windows and pywin32 are required.') from exc
        pythoncom.CoInitialize()
        word = DispatchEx('Word.Application')
        word.Visible = True
        word.DisplayAlerts = 0
        document = word.Documents.Open(str(source), ReadOnly=False, AddToRecentFiles=False)
        if document.ReadOnly:
            raise RuntimeError('The document opened read-only. Close other Word windows and check permissions.')
        if document.TrackRevisions:
            raise RuntimeError('Track Changes is enabled. Disable it first to avoid retaining temporary edits.')
        # Baseline from the live Word document; no file copy or SaveAs is made.
        original_text = document.Content.Text
        def edit():
            end = document.Content.End - 1
            document.Range(end, end).InsertAfter(LAB_SAMPLE)
            document.Range(end, end + len(LAB_SAMPLE)).Delete()

        operations, elapsed = time_edit_cycles(seconds, stop_signal, events, edit)
        if document.Content.Text != original_text:
            raise RuntimeError('The visible document text differs from its starting state; original was NOT saved. Review the open Word document.')
        # A normal Word Save lets Word decide how to update built-in properties.
        document.Save()
        saved = True
        document.Close(SaveChanges=0)
        document = None
        word.Quit()
        word = None
        after = inspect_docx_metadata(source)
        body_unchanged = before['main_body_text_sha256'] == after['main_body_text_sha256']
        if not body_unchanged:
            events.put(('lab_notice', 'WARNING: saved document text fingerprint differs from before; inspect the original.'))
        report = format_metadata_report(before, after, operations, elapsed,
                                        body_unchanged=body_unchanged)
        events.put(('lab_done', report, str(source), ''))
    except Exception as exc:
        events.put(('lab_error', f'{type(exc).__name__}: {exc}'))
    finally:
        if document is not None:
            try:
                # If an error occurs, leave the original Word document open
                # and unsaved so the user can inspect any temporary changes.
                if saved:
                    document.Close(SaveChanges=0)
                else:
                    events.put(('lab_notice', 'Word document left open for inspection after error.'))
            except Exception:
                pass
        if word is not None and (document is None or saved):
            try:
                word.Quit()
            except Exception:
                pass
        if pythoncom is not None:
            pythoncom.CoUninitialize()


def edit_powerpoint_copy(path, seconds, stop_signal, events):
    import pythoncom
    from win32com.client import DispatchEx

    pythoncom.CoInitialize()
    app = deck = layout = None
    try:
        try:
            app = DispatchEx('PowerPoint.Application')
        except Exception as exc:
            raise RuntimeError(f'Could not start desktop PowerPoint in this Windows session: {exc}') from exc
        deck = app.Presentations.Open(str(path), 0, 0, -1)  # Writable, titled, visible in PowerPoint.
        if deck.ReadOnly:
            raise RuntimeError('PowerPoint opened the experiment copy read-only.')
        layout = deck.SlideMaster.CustomLayouts.Item(1)

        def edit():
            deck.Slides.AddSlide(deck.Slides.Count + 1, layout).Delete()

        operations, elapsed = time_edit_cycles(seconds, stop_signal, events, edit)
        deck.Save()
        return operations, elapsed
    finally:
        try:
            if deck is not None:
                # Discard any incomplete cycle on the private copy.
                deck.Saved = -1
                deck.Close()
        finally:
            # PowerPoint can share its application instance with unrelated open decks.
            layout = deck = app = None
            pythoncom.CoUninitialize()


def run_powerpoint_experiment(seconds, stop_signal, events, source_path):
    source = Path(source_path).resolve()
    try:
        if source.suffix.lower() != '.pptx' or source.name.startswith('~$') or not source.is_file():
            raise ValueError('Select an existing .pptx presentation.')
        if not os.access(source, os.W_OK):
            raise PermissionError('The selected presentation is read-only.')
        with active_document(source):
            # Keep relative links based in the same folder as the original.
            with tempfile.NamedTemporaryFile(dir=source.parent, prefix='ppt-experiment-', suffix='.pptx',
                                             delete=False) as temporary:
                working = Path(temporary.name)
            try:
                shutil.copyfile(source, working)
                original_hash = saved_file_digest(working)
                before = inspect_pptx_metadata(working)
                operations, elapsed = edit_powerpoint_copy(working, seconds, stop_signal, events)
                after = inspect_pptx_metadata(working)
                if after['slides'] != before['slides']:
                    raise ValueError('Slide order, text or speaker notes changed. The original was not updated.')
                saved = commit_document(source, working, original_hash)
            finally:
                working.unlink(missing_ok=True)
        after['path'] = str(saved.path)
        report = format_metadata_report(before, after, operations, elapsed)
        if saved.recovery_message:
            report += '\n' + saved.recovery_message
        events.put(('lab_done', report, str(saved.path), ''))
    except Exception as exc:
        events.put(('lab_error', f'{type(exc).__name__}: {exc}'))


class TitlePageDialog(simpledialog.Dialog):
    skip = False

    def body(self, master):
        ttk.Label(master, text='What date belongs on the title page?').pack(anchor='w')
        today = datetime.now()
        self.date = ttk.Entry(master, width=36)
        self.date.insert(0, f'{today:%B} {today.day}, {today.year}')
        self.date.selection_range(0, 'end')
        self.date.pack(fill='x', pady=(6, 0))
        return self.date

    def buttonbox(self):
        buttons = ttk.Frame(self, padding=8)
        buttons.pack()
        ttk.Button(buttons, text='OK', command=self.ok, default='active').pack(side='left')
        ttk.Button(buttons, text='Skip title page', command=self.skip_page).pack(side='left', padx=6)
        ttk.Button(buttons, text='Cancel', command=self.cancel).pack(side='left')
        self.bind('<Return>', self.ok)
        self.bind('<Escape>', self.cancel)

    def skip_page(self):
        self.skip = True
        self.cancel()

    def apply(self):
        self.result = self.date.get().strip()


class EssayWriter:
    def __init__(self, root):
        self.root = root
        root.title('Essay Writer V19 — Microsoft Word')
        root.geometry('1050x760')
        root.minsize(900, 650)

        self.lab_running = False
        self.lab_stop = threading.Event()
        self.lab_duration = tk.StringVar(value=next(iter(LAB_DURATIONS)))
        self.lab_last_path = None
        self.lab_source_path = None
        self.lab_status = tk.StringVar(value='Select a Word document or PowerPoint presentation for a timed experiment.')
        self.events = queue.Queue()
        self.stop_event = threading.Event()
        self.pause_event = threading.Event()
        self.later_event = threading.Event()
        self.running = False
        self.preview_pending = False
        self.worker_started = False
        self.sitting_running = False
        self.addition_running = False
        self.close_when_done = False
        self.controls = []
        self.fields = {}
        self.status = tk.StringVar(value='Ready. Fill in the tabs, then Start or Save.')
        self.progress_info = tk.StringVar(value='Essay • Ready')
        self.essay_progress = (0, '0% • 0 words')
        self.lab_progress_started = None
        self.lab_progress_seconds = 0
        self.lab_progress_done = False

        self.font = tk.StringVar(value=FONTS[0])
        self.typing_preset = tk.StringVar(value='Very Slow (10 WPM)')
        self.sentence_pause = tk.DoubleVar(value=0.8)
        self.paragraph_pause = tk.DoubleVar(value=1.5)
        self.variation = tk.BooleanVar(value=True)
        self.correction_mode = tk.StringVar(value='Occasional (3%)')
        self.coffee_enabled = tk.BooleanVar(value=True)
        self.coffee_minutes = tk.StringVar(value='2')
        self.delay = tk.StringVar(value='10')
        self.page_numbers = tk.BooleanVar(value=True)
        self.include_title_page = tk.BooleanVar(value=True)
        self.remember_info = tk.BooleanVar(value=False)
        self.remember_settings = tk.BooleanVar(value=True)
        self.current_title = tk.StringVar()
        self.estimated_time = tk.StringVar(value='Paste an essay to calculate time')
        self.estimated_details = tk.StringVar(value='')
        self._estimate_after_id = None
        self.load_preferences()

        # The header and footer do not move when the user switches tabs.
        header = ttk.Frame(root, padding=(18, 14, 18, 8))
        header.pack(fill='x')
        self.tools_button = ttk.Button(header, text='Tools', command=self.show_tools_tab)
        title_font = ('Segoe UI', 19, 'bold')
        heading = ttk.Label(header, text='Essay Writer', font=title_font, takefocus=True, padding=0)
        heading.pack(anchor='w')
        initial_width = tkfont.Font(root=root, font=title_font).measure('E')
        def title_press(event):
            if 0 <= event.x < initial_width:
                self.header_sequence = 0
                return self.unlock_tools_tab(event)
        heading.bind('<Button-1>', title_press)
        for gesture in ('<Return>', '<space>'):
            heading.bind(gesture, self.unlock_tools_tab)
        subtitle = ttk.Label(header, text='Write in Word, save an APA-style document, and keep your preferred settings.',
                             foreground='#505967', anchor='center', padding=0)
        subtitle.pack(anchor='w')
        self.header_sequence = 0
        self.game_window = None
        self.word_exporting = False
        self.word_lab = False
        root.bind('<Destroy>', self.close_games, add='+')
        root.bind('<Button-1>', lambda event: self.check_header_sequence(event, heading, subtitle), add='+')

        footer = ttk.Frame(root, padding=(18, 8, 18, 13))
        footer.pack(side='bottom', fill='x')
        ttk.Separator(footer).pack(fill='x', pady=(0, 9))
        ttk.Label(footer, textvariable=self.status, wraplength=980).pack(anchor='w')
        status_row = ttk.Frame(footer)
        status_row.pack(fill='x', pady=(5, 5))
        self.progress = ttk.Progressbar(status_row, maximum=100)
        self.progress.pack(side='left', expand=True, fill='x', padx=(0, 12))
        ttk.Label(status_row, textvariable=self.progress_info, anchor='e').pack(side='right')

        button_row = ttk.Frame(footer)
        button_row.pack(fill='x', pady=(4, 0))
        self.start_button = ttk.Button(button_row, text='Start in 10 seconds', command=self.start)
        self.start_button.pack(side='left')
        self.stop_button = ttk.Button(button_row, text='Stop', command=self.stop, state='disabled')
        self.stop_button.pack(side='left', padx=(8, 0))
        self.pause_button = ttk.Button(button_row, text='Pause', command=self.toggle_pause, state='disabled')
        self.pause_button.pack(side='left', padx=(8, 0))
        self.later_button = ttk.Button(button_row, text='Save for later', command=self.save_for_later,
                                       state='disabled')
        self.later_button.pack(side='left', padx=(8, 0))
        self.resume_saved_button = ttk.Button(button_row, text='Resume saved session',
                                               command=self.resume_saved,
                                               state='normal' if SESSION_FILE.exists() else 'disabled')
        self.resume_saved_button.pack(side='left', padx=(8, 0))
        self.preview_button = ttk.Button(button_row, text='Preview', command=self.preview)
        self.preview_button.pack(side='right', padx=(7, 0))
        self.instant_button = ttk.Button(button_row, text='Save complete Word file', command=self.instant)
        self.instant_button.pack(side='right')
        self.draft_button = ttk.Button(button_row, text='Save draft', command=self.save_draft_button)
        self.draft_button.pack(side='right', padx=(0, 8))

        main = ttk.Frame(root, padding=(18, 0, 18, 0))
        main.pack(fill='both', expand=True)
        self.tabs = ttk.Notebook(main)
        self.tabs.pack(fill='both', expand=True)
        self.essay_tab = ttk.Frame(self.tabs, padding=13)
        self.cover_tab = ttk.Frame(self.tabs, padding=13)
        self.settings_tab = ttk.Frame(self.tabs, padding=13)
        self.tabs.add(self.essay_tab, text='  Essay  ')
        self.tabs.add(self.cover_tab, text='  Title Page  ')
        self.tabs.add(self.settings_tab, text='  Settings  ')
        self.tools_unlock_presses = 0
        self.tools_tab = ttk.Frame(self.tabs, padding=6)
        self.tools_tabs = ttk.Notebook(self.tools_tab)
        self.tools_tabs.pack(fill='both', expand=True)
        self.diagnostics_tab = ttk.Frame(self.tools_tabs, padding=13)
        self.lab_tab = ttk.Frame(self.tools_tabs, padding=13)
        self.tools_tabs.add(self.diagnostics_tab, text='  Diagnostics  ')
        self.tools_tabs.add(self.lab_tab, text='  Office Experiment  ')
        self.build_essay_tab()
        self.build_cover_tab()
        self.build_settings_tab()
        self.build_diagnostics_tab()
        self.build_metadata_lab_tab()
        self.tabs.bind('<<NotebookTabChanged>>', self.update_tab_progress)
        self.tools_tabs.bind('<<NotebookTabChanged>>', self.update_tab_progress)
        self.restore_preferences_into_fields()
        self.delay.trace_add('write', self.refresh_start_label)
        self.refresh_start_label()
        self.current_title.trace_add('write', self.queue_time_estimate)
        self.include_title_page.trace_add('write', self.queue_time_estimate)
        for setting in (self.typing_preset, self.sentence_pause, self.paragraph_pause,
                        self.coffee_enabled, self.coffee_minutes, self.delay,
                        self.correction_mode):
            setting.trace_add('write', self.queue_time_estimate)
        for key in INFO_FIELDS:
            self.fields[key].bind('<KeyRelease>', self.queue_time_estimate)
            self.fields[key].bind('<<Paste>>', self.queue_time_estimate)
        self.essay.bind('<<Modified>>', self.on_essay_changed)
        self.update_time_estimate()
        self.root.protocol('WM_DELETE_WINDOW', self.on_close)
        self.root.after(150, self.poll)
        self.root.after(250, self.refresh_tab_progress_timer)
        self.root.after_idle(self.prompt_title_page_date)
        self.update_tab_progress()

    def prompt_title_page_date(self):
        if not self.include_title_page.get():
            return
        dialog = TitlePageDialog(self.root, 'Title page date')
        if dialog.skip:
            self.include_title_page.set(False)
        elif dialog.result is not None:
            self.fields['date'].delete(0, 'end')
            self.fields['date'].insert(0, dialog.result)
            self.queue_time_estimate()

    def check_header_sequence(self, event, heading, subtitle):
        widget = event.widget
        if not self.header_sequence and widget is not subtitle:
            return
        key = ''
        if widget is heading or widget is subtitle:
            text = widget.cget('text')
            font = tkfont.Font(root=widget, font=widget.cget('font') or ttk.Style(widget).lookup('TLabel', 'font'))
            left = (widget.winfo_width() - font.measure(text)) // 2
            targets = [('Essay', 3)] if widget is heading else [('settings', 6), ('document', 4), ('settings', 1)]
            for word, offset in targets:
                i = text.index(word) + offset
                if font.measure(text[:i]) <= event.x - left < font.measure(text[:i + 1]):
                    key = text[i]
                    break
        elif self.header_sequence == 3 and widget is self.tabs:
            # Also accept the e in the Settings tab. ttk supplies the themed label bounds.
            point = f'@{event.x},{event.y}'
            if (widget.identify(event.x, event.y) == 'label'
                    and widget.index(point) == widget.index(self.settings_tab)):
                left = event.x
                while left > 0 and widget.identify(left - 1, event.y) == 'label':
                    left -= 1
                text = widget.tab(self.settings_tab, 'text')
                i = text.index('e')
                font = tkfont.Font(root=widget, font=ttk.Style(widget).lookup('TNotebook.Tab', 'font') or 'TkDefaultFont')
                if font.measure(text[:i]) <= event.x - left < font.measure(text[:i + 1]):
                    key = 'e'

        if key != 'game'[self.header_sequence]:
            self.header_sequence = int(key == 'g')
            return
        self.header_sequence += 1
        if self.header_sequence == 4:
            self.header_sequence = 0
            if self.game_window is not None and self.game_window.alive():
                self.game_window.show()
                return
            try:
                from extras.game_menu import open_menu
                self.game_window = open_menu()
                self.report_word_activity()
            except (ImportError, OSError, ValueError) as exc:
                self.status.set(f'Could not open Games. Check the extras folder. {exc}')

    def report_word_activity(self):
        if self.game_window is not None:
            self.game_window.report(self.running or self.preview_pending or self.word_lab or self.word_exporting)

    def close_games(self, event):
        if event.widget is self.root and self.game_window is not None:
            self.game_window.close()
            self.game_window = None

    def unlock_tools_tab(self, _event=None):
        if self.tools_unlock_presses < 3:
            self.tools_unlock_presses += 1
        if self.tools_unlock_presses == 3:
            self.show_tools_tab()
        return 'break'

    def show_tools_tab(self):
        if self.tools_unlock_presses != 3:
            return
        if not self.tools_button.winfo_manager():
            self.tools_button.pack(side='right', anchor='n')
        if str(self.tools_tab) not in self.tabs.tabs():
            self.tabs.add(self.tools_tab, text='  Tools  ', state='normal')
        else:
            self.tabs.tab(self.tools_tab, state='normal')
        self.tabs.select(self.tools_tab)

    def update_tab_progress(self, _event=None):
        current = self.tabs.select()
        if current == str(self.tools_tab):
            current = self.tools_tabs.select()
        if current == str(self.essay_tab):
            amount, label = self.essay_progress
        elif current == str(self.cover_tab) and not self.include_title_page.get():
            amount, label = 100, 'Title page • Off'
        elif current == str(self.cover_tab):
            filled = sum(bool(self.fields[key].get().strip()) for key in INFO_FIELDS)
            total = len(INFO_FIELDS)
            amount = int(filled * 100 / total)
            label = f'Title page • {filled}/{total} fields'
        elif current == str(self.settings_tab):
            amount, label = 100, 'Settings • Ready to use'
        elif current == str(self.diagnostics_tab):
            if self.diagnostics_request is not None:
                amount, label = 0, 'Diagnostics • Checking'
            elif self.diagnostics_report is not None:
                amount, label = 100, 'Diagnostics • Complete'
            else:
                amount, label = 0, 'Diagnostics • Ready'
        else:
            if self.lab_running:
                if self.lab_progress_started is None:
                    amount, label = 0, 'Experiment • Opening file'
                else:
                    elapsed = min(time.monotonic() - self.lab_progress_started, self.lab_progress_seconds)
                    amount = min(99, int(100 * elapsed / max(1, self.lab_progress_seconds)))
                    label = f'Experiment • {int(elapsed)}s / {self.lab_progress_seconds}s'
            elif self.lab_progress_done:
                amount, label = 100, 'Experiment • Complete'
            else:
                amount, label = 0, 'Experiment • Not started'
        self.progress['value'] = amount
        self.progress_info.set(label)

    def refresh_tab_progress_timer(self):
        self.update_tab_progress()
        self.root.after(500, self.refresh_tab_progress_timer)

    def load_preferences(self):
        self.saved_prefs = read_json(PREFERENCES_FILE)
        flags = self.saved_prefs
        self.remember_info.set(bool(flags.get('remember_info', False)))
        self.remember_settings.set(bool(flags.get('remember_settings', True)))
        if self.remember_settings.get():
            types = {
                'font': (self.font, str), 'typing_preset': (self.typing_preset, str),
                'sentence_pause': (self.sentence_pause, float),
                'paragraph_pause': (self.paragraph_pause, float),
                'variation': (self.variation, bool),
                'correction_mode': (self.correction_mode, str),
                'coffee_enabled': (self.coffee_enabled, bool),
                'coffee_minutes': (self.coffee_minutes, str),
                'delay': (self.delay, str),
                'include_title_page': (self.include_title_page, bool),
                'page_numbers': (self.page_numbers, bool)
            }
            for key, (var, converter) in types.items():
                if key in flags.get('settings', {}):
                    try:
                        var.set(converter(flags['settings'][key]))
                    except (ValueError, TypeError, tk.TclError):
                        pass
        if self.typing_preset.get() not in TYPING_PRESETS:
            self.typing_preset.set('Very Slow (10 WPM)')

    def restore_preferences_into_fields(self):
        if not self.remember_info.get():
            return
        for key in INFO_FIELDS:
            value = self.saved_prefs.get('title_page', {}).get(key, '')
            if value:
                self.fields[key].insert(0, str(value))

    def save_preferences(self):
        result = {
            'remember_info': self.remember_info.get(),
            'remember_settings': self.remember_settings.get()
        }
        if self.remember_info.get():
            result['title_page'] = {k: self.fields[k].get().strip() for k in INFO_FIELDS}
        if self.remember_settings.get():
            result['settings'] = {
                'font': self.font.get(), 'typing_preset': self.typing_preset.get(),
                'sentence_pause': self.sentence_pause.get(),
                'paragraph_pause': self.paragraph_pause.get(),
                'variation': self.variation.get(),
                'correction_mode': self.correction_mode.get(),
                'coffee_enabled': self.coffee_enabled.get(),
                'coffee_minutes': self.coffee_minutes.get(),
                'delay': self.delay.get(),
                'include_title_page': self.include_title_page.get(),
                'page_numbers': self.page_numbers.get()
            }
        try:
            write_json(PREFERENCES_FILE, result)
        except OSError as exc:
            messagebox.showwarning('Preferences', f'Could not save preferences:\n{exc}')

    def build_essay_tab(self):
        tab = self.essay_tab
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(3, weight=1)
        top = ttk.Frame(tab)
        top.grid(row=0, column=0, sticky='ew', pady=(0, 5))
        ttk.Label(top, text='Essay title', font=('Segoe UI', 10, 'bold')).pack(side='left')
        include = ttk.Checkbutton(top, text='Include title page', variable=self.include_title_page)
        include.pack(side='left', padx=(16, 0))
        self.controls.append(include)
        self.restore_button = ttk.Button(top, text='Restore last draft', command=self.restore_draft)
        self.restore_button.pack(side='right')
        self.import_button = ttk.Button(top, text='Import Word file', command=self.import_word_file)
        self.import_button.pack(side='right', padx=(0, 8))
        add = ttk.Menubutton(top, text='Add to existing paper')
        menu = tk.Menu(add, tearoff=False)
        menu.add_command(label='Use text from Essay box (continuous)', command=lambda: self.start_addition(False))
        menu.add_command(label='Use another DOCX (continuous)…', command=lambda: self.start_addition(True))
        sitting_menu = tk.Menu(menu, tearoff=False)
        sitting_menu.add_command(label='Use text from Essay box', command=lambda: self.start_addition(False, sitting=True))
        sitting_menu.add_command(label='Use another DOCX…', command=lambda: self.start_addition(True, sitting=True))
        menu.add_cascade(label='Draft Part 2 in sittings', menu=sitting_menu)
        menu.add_command(label='Resume Part 2 sitting…', command=lambda: self.start_addition(False, sitting=True, resume=True))
        menu.add_command(label='Finish remaining Part 2…', command=lambda: self.start_addition(False, resume=True))
        add.configure(menu=menu)
        add.pack(side='right', padx=(0, 8))
        self.controls.append(add)

        # Always-visible time estimate directly beside the title on the Essay tab.
        title_row = ttk.Frame(tab)
        title_row.grid(row=1, column=0, sticky='ew', pady=(0, 13))
        title_row.columnconfigure(0, weight=1)
        self.fields['title'] = ttk.Entry(title_row, textvariable=self.current_title)
        self.fields['title'].grid(row=0, column=0, sticky='ew', padx=(0, 12), pady=(8, 0))
        self.controls.append(self.fields['title'])
        estimate = ttk.LabelFrame(title_row, text='Estimated typing time', padding=(12, 5))
        estimate.grid(row=0, column=1, sticky='e')
        ttk.Label(estimate, textvariable=self.estimated_time,
                  font=('Segoe UI', 13, 'bold'), foreground='#175b88').pack(anchor='w')
        ttk.Label(estimate, textvariable=self.estimated_details,
                  font=('Segoe UI', 9), foreground='#505967', wraplength=320).pack(anchor='w')
        ttk.Label(tab, text='Paste your essay here (each line is a paragraph; blank lines are optional).',
                  font=('Segoe UI', 10, 'bold')).grid(row=2, column=0, sticky='w')
        text_frame = ttk.Frame(tab)
        text_frame.grid(row=3, column=0, sticky='nsew', pady=(6, 5))
        text_frame.columnconfigure(0, weight=1)
        text_frame.rowconfigure(0, weight=1)
        self.essay = tk.Text(text_frame, wrap='word', undo=True, font=('Segoe UI', 10),
                             padx=10, pady=9)
        self.essay.grid(row=0, column=0, sticky='nsew')
        sb = ttk.Scrollbar(text_frame, orient='vertical', command=self.essay.yview)
        sb.grid(row=0, column=1, sticky='ns')
        self.essay.configure(yscrollcommand=sb.set)
        ttk.Label(tab, text='Formatting: **bold**, *italic*, ## heading, 1. list item, '
                  'or ::center::Centered line. Regular text works too.',
                  foreground='#505967', wraplength=880).grid(row=4, column=0, sticky='w')
        sittings = ttk.Frame(tab)
        sittings.grid(row=5, column=0, sticky='w', pady=(8, 0))
        start_sitting = ttk.Button(sittings, text='Draft in sittings', command=self.start_sitting)
        start_sitting.pack(side='left')
        resume_sitting = ttk.Button(sittings, text='Open a sitting draft', command=self.open_sitting)
        resume_sitting.pack(side='left', padx=(8, 0))
        finish_sitting = ttk.Button(sittings, text='Finish in one sitting',
                                    command=lambda: self.open_sitting(finish=True))
        finish_sitting.pack(side='left', padx=(8, 0))
        cleanup = ttk.Button(sittings, text='Clean existing DOCX', command=self.clean_docx)
        cleanup.pack(side='left', padx=(8, 0))
        self.controls.extend((start_sitting, resume_sitting, finish_sitting, cleanup))

    def on_essay_changed(self, _event=None):
        if self.essay.edit_modified():
            self.essay.edit_modified(False)
            self.queue_time_estimate()

    def queue_time_estimate(self, *_args):
        # Debounce pasted long essays so the interface remains responsive.
        if self._estimate_after_id is not None:
            self.root.after_cancel(self._estimate_after_id)
        self._estimate_after_id = self.root.after(180, self.update_time_estimate)

    def update_time_estimate(self):
        self._estimate_after_id = None
        if self.addition_running:
            return
        raw = self.essay.get('1.0', 'end-1c')
        title = self.current_title.get().strip()
        try:
            blocks = parse_blocks(raw, title)
        except ValueError:
            self.estimated_time.set('Check the essay formatting')
            self.estimated_details.set('')
            return
        cover = 'title page, ' if self.include_title_page.get() else ''
        if not blocks:
            self.estimated_time.set('Paste an essay to calculate time')
            self.estimated_details.set(f'Includes {cover}sentence/paragraph pauses, countdown and break')
            return
        info = {'title': title, 'include_title_page': self.include_title_page.get()}
        info.update({key: self.fields[key].get().strip() for key in INFO_FIELDS})
        try:
            countdown = max(0, int(self.delay.get()))
        except ValueError:
            countdown = 10
        try:
            coffee = max(0, float(self.coffee_minutes.get()))
        except ValueError:
            coffee = 2
        seconds = estimate_typing_seconds(
            info, blocks, TYPING_PRESETS.get(self.typing_preset.get(), 1.2),
            self.sentence_pause.get(), self.paragraph_pause.get(),
            self.coffee_enabled.get(), coffee, countdown)
        self.estimated_time.set('About ' + format_duration(seconds))
        essay_words = word_count(blocks)
        extra = ' + coffee break' if self.coffee_enabled.get() and essay_words > 1 else ''
        self.estimated_details.set(
            f'{essay_words:,} essay words  •  {self.typing_preset.get()}\n'
            f'Includes {cover}configured pauses, {countdown}s countdown{extra} (not manual pauses)')

    def import_word_file(self):
        if self.running:
            return
        filename = filedialog.askopenfilename(title='Import your original essay',
                                              filetypes=[('Word documents', '*.docx')])
        if not filename:
            return
        try:
            imported = import_docx_text(filename)
            if self.essay.get('1.0', 'end-1c').strip():
                if not messagebox.askyesno('Replace current text?',
                                           'Importing replaces the essay in the text box. Continue?'):
                    return
            self.essay.delete('1.0', 'end')
            self.essay.insert('1.0', imported)
            self.status.set('Imported Word paragraphs and tables. Check the title and cover information.')
        except Exception as exc:
            messagebox.showerror('Import failed', str(exc))

    def build_cover_tab(self):
        tab = self.cover_tab
        tab.columnconfigure(0, weight=1)
        tab.columnconfigure(1, weight=1)
        include = ttk.Checkbutton(tab, text='Include title page', variable=self.include_title_page)
        include.grid(row=0, column=1, sticky='w', padx=(8, 0), pady=(0, 12))
        self.controls.append(include)
        ttk.Label(tab, text='APA student title page',
                  font=('Segoe UI', 13, 'bold')).grid(row=0, column=0, sticky='w', pady=(0, 12))
        fields = [
            ('name', 'Full name'), ('department', 'Department (optional)'),
            ('school', 'School / university'), ('course', 'Course name and number'),
            ('professor', 'Professor / instructor'), ('date', 'Due date')
        ]
        for i, (key, label) in enumerate(fields):
            r = 1 + i // 2 * 2
            c = i % 2
            cell = ttk.Frame(tab, padding=(0 if c == 0 else 8, 0, 8 if c == 0 else 0, 12))
            cell.grid(row=r, column=c, rowspan=2, sticky='ew')
            ttk.Label(cell, text=label).pack(anchor='w')
            entry = ttk.Entry(cell)
            entry.pack(fill='x', pady=(5, 0))
            if key == 'course':
                ttk.Label(cell, text='Enter the full course title and number.',
                          foreground='#505967').pack(anchor='w')
            self.fields[key] = entry
            self.controls.append(entry)
        ttk.Separator(tab).grid(row=8, column=0, columnspan=2, sticky='ew', pady=(4, 12))
        chk = ttk.Checkbutton(tab, text='Remember my title-page information on this computer',
                              variable=self.remember_info)
        chk.grid(row=9, column=0, columnspan=2, sticky='w')
        self.controls.append(chk)
        ttk.Label(tab, text='Turn off Include title page to start with the essay title on page one. '
                  'Your name still sets the document author. '
                  'Name, course, professor and date are only remembered when this box is checked. '
                  'Uncheck it to clear stored title-page details on closing.',
                  foreground='#505967', wraplength=800).grid(row=10, column=0, columnspan=2,
                                                             sticky='w', pady=(10, 0))

    def build_settings_tab(self):
        tab = self.settings_tab
        tab.columnconfigure(0, weight=1)
        tab.columnconfigure(1, weight=1)
        # Two columns keep everything visible without a hidden, long settings panel.
        left = ttk.LabelFrame(tab, text='Typing timing', padding=15)
        left.grid(row=0, column=0, sticky='nsew', padx=(0, 7), pady=(0, 10))
        right = ttk.LabelFrame(tab, text='Break and document options', padding=15)
        right.grid(row=0, column=1, sticky='nsew', padx=(7, 0), pady=(0, 10))

        ttk.Label(left, text='Letter-by-letter typing speed').pack(anchor='w')
        speed_box = ttk.Combobox(left, textvariable=self.typing_preset,
                                 values=tuple(TYPING_PRESETS), state='readonly')
        speed_box.pack(fill='x', pady=(5, 4))
        self.controls.append(speed_box)
        self.speed_description = ttk.Label(left, foreground='#505967')
        self.speed_description.pack(anchor='w', pady=(0, 9))
        self.typing_preset.trace_add('write', self.update_speed_description)
        self.update_speed_description()
        varied = ttk.Checkbutton(left, text='Vary timing slightly', variable=self.variation)
        varied.pack(anchor='w', pady=(0, 9))
        self.controls.append(varied)
        ttk.Label(left, text='Temporary typing mistakes to correct').pack(anchor='w')
        mistake_box = ttk.Combobox(left, textvariable=self.correction_mode,
                                    values=tuple(CORRECTION_CHOICES), state='readonly')
        mistake_box.pack(fill='x', pady=(4, 9))
        self.controls.append(mistake_box)
        ttk.Label(left, text='The Essay tab checkbox moves temporary corrections to earlier text during Start.',
                  foreground='#505967', wraplength=380).pack(anchor='w', pady=(0, 8))
        ttk.Label(left, text='Extra pause after sentences (seconds)').pack(anchor='w')
        sentence = tk.Scale(left, from_=0, to=5, resolution=0.1, orient='horizontal',
                            variable=self.sentence_pause)
        sentence.pack(fill='x')
        self.controls.append(sentence)
        ttk.Label(left, text='Extra pause between paragraphs (seconds)').pack(anchor='w')
        paragraph = tk.Scale(left, from_=0, to=10, resolution=0.5, orient='horizontal',
                             variable=self.paragraph_pause)
        paragraph.pack(fill='x')
        self.controls.append(paragraph)

        coffee_chk = ttk.Checkbutton(right, text='Coffee break halfway through',
                                     variable=self.coffee_enabled)
        coffee_chk.pack(anchor='w', pady=(0, 11))
        self.controls.append(coffee_chk)
        coffee_line = ttk.Frame(right)
        coffee_line.pack(fill='x', pady=(0, 11))
        ttk.Label(coffee_line, text='Break duration (minutes)').pack(side='left')
        coffee_box = ttk.Spinbox(coffee_line, from_=0.25, to=30, increment=0.25,
                                 width=7, textvariable=self.coffee_minutes)
        coffee_box.pack(side='left', padx=(9, 0))
        self.controls.append(coffee_box)
        countdown_line = ttk.Frame(right)
        countdown_line.pack(fill='x', pady=(0, 14))
        ttk.Label(countdown_line, text='Start countdown (seconds)').pack(side='left')
        countdown_box = ttk.Spinbox(countdown_line, from_=3, to=60, increment=1,
                                    width=7, textvariable=self.delay)
        countdown_box.pack(side='left', padx=(9, 0))
        self.controls.append(countdown_box)
        ttk.Label(right, text='Document font').pack(anchor='w')
        font_box = ttk.Combobox(right, textvariable=self.font, values=FONTS,
                                state='readonly')
        font_box.pack(fill='x', pady=(3, 9))
        self.controls.append(font_box)
        pages = ttk.Checkbutton(right, text='Include APA page numbers',
                                variable=self.page_numbers)
        pages.pack(anchor='w')
        self.controls.append(pages)
        ttk.Separator(tab).grid(row=1, column=0, columnspan=2, sticky='ew', pady=(5, 12))
        remember = ttk.Checkbutton(tab, text='Remember these typing and formatting settings',
                                   variable=self.remember_settings)
        remember.grid(row=2, column=0, columnspan=2, sticky='w')
        self.controls.append(remember)
        ttk.Label(tab, text='Settings are saved locally. Pause / Resume works while Word is typing. '
                  'Save for later saves your current Word file and progress; Resume saved session continues another day. '
                  'Do not manually edit an unfinished Word document before resuming.',
                  foreground='#505967', wraplength=850).grid(row=3, column=0,
                                                             columnspan=2, sticky='w', pady=(12, 0))

    def build_diagnostics_tab(self):
        self.diagnostics_path = None
        self.diagnostics_report = None
        self.diagnostics_request = None
        self.diagnostics_items = {}
        tab = self.diagnostics_tab
        ttk.Label(tab, text='Document diagnostics', font=('Segoe UI', 14, 'bold')).pack(anchor='w')
        ttk.Label(tab, text='Inspect a saved DOCX without changing it. Completed essays are checked automatically.',
                  wraplength=870).pack(anchor='w', pady=(4, 10))
        actions = ttk.Frame(tab)
        actions.pack(fill='x')
        self.diagnostics_buttons = {}
        for label, command in (('Select DOCX', self.select_diagnostics_file),
                               ('Run Full Diagnostics', self.run_diagnostics),
                               ('Refresh', self.run_diagnostics),
                               ('Open in Word', self.open_diagnostics_in_word),
                               ('Export Report', self.export_diagnostics)):
            button = ttk.Button(actions, text=label, command=command)
            button.pack(side='left', padx=(0, 8))
            self.diagnostics_buttons[label] = button

        self.diagnostics_overview = tk.StringVar(value='Select a DOCX to get started.')
        ttk.Label(tab, textvariable=self.diagnostics_overview, wraplength=870,
                  justify='left').pack(anchor='w', fill='x', pady=(12, 8))
        attention = ttk.LabelFrame(tab, text='Needs Attention', padding=(8, 5))
        attention.pack(fill='x', pady=(0, 8))
        self.diagnostics_attention = tk.Text(attention, height=5, wrap='word', state='disabled',
                                             padx=4, pady=4, font=('Segoe UI', 9))
        attention_scroll = ttk.Scrollbar(attention, orient='vertical', command=self.diagnostics_attention.yview)
        self.diagnostics_attention.configure(yscrollcommand=attention_scroll.set)
        attention_scroll.pack(side='right', fill='y')
        self.diagnostics_attention.pack(side='left', fill='both', expand=True)
        self.set_diagnostics_text(self.diagnostics_attention, 'Run Full Diagnostics to see any warnings or errors.')

        results = ttk.Frame(tab)
        results.pack(fill='both', expand=True)
        results.columnconfigure(0, weight=1)
        results.rowconfigure(0, weight=1)
        self.diagnostics_tree = ttk.Treeview(results, columns=('status', 'summary'),
                                             selectmode='browse', height=6)
        self.diagnostics_tree.heading('#0', text='Check or property')
        self.diagnostics_tree.heading('status', text='Result')
        self.diagnostics_tree.heading('summary', text='Summary')
        self.diagnostics_tree.column('#0', width=255, minwidth=165)
        self.diagnostics_tree.column('status', width=100, minwidth=90, stretch=False)
        self.diagnostics_tree.column('summary', width=495, minwidth=260)
        self.diagnostics_tree.tag_configure('Error', foreground='#9b2424')
        self.diagnostics_tree.tag_configure('Review', foreground='#79531a')
        self.diagnostics_tree.tag_configure('Not Checked', foreground='#555555')
        self.diagnostics_tree.grid(row=0, column=0, sticky='nsew')
        scroll = ttk.Scrollbar(results, orient='vertical', command=self.diagnostics_tree.yview)
        scroll.grid(row=0, column=1, sticky='ns')
        self.diagnostics_tree.configure(yscrollcommand=scroll.set)
        self.diagnostics_tree.bind('<<TreeviewSelect>>', self.show_diagnostic_detail)
        details = ttk.Frame(tab)
        details.pack(fill='x', pady=(7, 0))
        self.diagnostics_detail = tk.Text(details, height=4, wrap='word', state='disabled',
                                          padx=6, pady=5)
        detail_scroll = ttk.Scrollbar(details, orient='vertical', command=self.diagnostics_detail.yview)
        self.diagnostics_detail.configure(yscrollcommand=detail_scroll.set)
        detail_scroll.pack(side='right', fill='y')
        self.diagnostics_detail.pack(side='left', fill='both', expand=True)
        self.set_diagnostics_text(self.diagnostics_detail, 'Expand a category and select a row to read its details.')
        self.update_diagnostics_controls()

    def update_diagnostics_controls(self):
        has_file = self.diagnostics_path is not None
        scanning = self.diagnostics_request is not None
        for label in ('Run Full Diagnostics', 'Refresh'):
            self.diagnostics_buttons[label].configure(state='normal' if has_file and not scanning else 'disabled')
        self.diagnostics_buttons['Open in Word'].configure(state='normal' if has_file else 'disabled')
        self.diagnostics_buttons['Export Report'].configure(
            state='normal' if self.diagnostics_report is not None and not scanning else 'disabled')

    @staticmethod
    def set_diagnostics_text(widget, text):
        widget.configure(state='normal')
        widget.delete('1.0', 'end')
        widget.insert('1.0', text)
        widget.configure(state='disabled')
        widget.yview_moveto(0)

    def show_diagnostic_detail(self, _event=None):
        selection = self.diagnostics_tree.selection()
        detail = (self.diagnostics_items.get(selection[0], '') if selection else
                  'Expand a category and select a row to read its details.')
        self.set_diagnostics_text(self.diagnostics_detail, detail)

    def select_diagnostics_file(self):
        picked = filedialog.askopenfilename(title='Select a DOCX to inspect',
                                            filetypes=[('Word documents', '*.docx'), ('All files', '*')])
        if not picked:
            return False
        self.diagnostics_path = Path(picked).resolve()
        self.diagnostics_report = None
        self.diagnostics_request = None
        self.diagnostics_tree.delete(*self.diagnostics_tree.get_children())
        self.diagnostics_items.clear()
        self.diagnostics_overview.set(f'{self.diagnostics_path}\nReady to scan.')
        self.set_diagnostics_text(self.diagnostics_attention, 'Run Full Diagnostics to see any warnings or errors.')
        self.set_diagnostics_text(self.diagnostics_detail, 'Run Full Diagnostics to see the document report.')
        self.update_diagnostics_controls()
        self.update_tab_progress()
        return True

    def run_diagnostics(self):
        if self.diagnostics_path is None or self.diagnostics_request is not None:
            return
        self.diagnostics_request = object()
        previous = self.diagnostics_report
        inputs = {'request': self.diagnostics_request}
        if previous is not None:
            inputs.update(expected_lines=previous.expected_lines, expected_info=previous.expected_info,
                          expected_links=previous.expected_links)
        threading.Thread(target=queue_diagnostics, args=(self.events, self.diagnostics_path),
                         kwargs=inputs, daemon=True).start()
        self.diagnostics_overview.set(f'{self.diagnostics_path}\nScanning document…')
        self.update_diagnostics_controls()
        self.update_tab_progress()

    def show_diagnostics_report(self, report, request=None):
        if request is not None and request is not self.diagnostics_request:
            return
        if request is None and self.diagnostics_request is not None:
            return  # Keep a manual scan visible if a writing session finishes concurrently.
        self.diagnostics_request = None
        self.diagnostics_report = report
        self.diagnostics_path = report.path
        size = f'{report.file_size:,} bytes' if report.file_size is not None else 'size unavailable'
        words = f'{report.word_count:,} words in body' if report.word_count is not None else 'word count unavailable'
        self.diagnostics_overview.set(
            f'{report.path.name}   ·   {size}   ·   {words}\n'
            f'{report.path.parent}\n'
            f'{report.scanned_at.astimezone():%Y-%m-%d %H:%M %Z}   ·   {diagnostic_count_summary(report)}')
        self.set_diagnostics_text(self.diagnostics_attention, format_diagnostic_attention(report))
        self.diagnostics_tree.delete(*self.diagnostics_tree.get_children())
        self.diagnostics_items.clear()
        groups = {}
        if report.properties:
            parent = self.diagnostics_tree.insert('', 'end', text='Document properties')
            groups['Document properties'] = parent
            for label, key, description in DIAGNOSTIC_PROPERTIES:
                value = report.properties.get(key) or 'Not recorded'
                row = self.diagnostics_tree.insert(parent, 'end', text=label, values=('', value))
                self.diagnostics_items[row] = f'{label} — {value}\n{description}'
        for check in report.checks:
            if check.group not in groups:
                groups[check.group] = self.diagnostics_tree.insert('', 'end', text=check.group)
            group = groups[check.group]
            row = self.diagnostics_tree.insert(group, 'end', text=check.label,
                                               values=(check.status, check.summary), tags=(check.status,))
            detail = check.detail or check.summary
            if check.action:
                detail += '\n\nRecommended action — ' + check.action
            self.diagnostics_items[row] = detail
            if check.status == 'Error':
                self.diagnostics_tree.item(group, open=True)
        self.set_diagnostics_text(self.diagnostics_detail, 'Expand a category and select a row to read its details.')
        self.update_diagnostics_controls()
        self.update_tab_progress()

    def open_diagnostics_in_word(self):
        if self.diagnostics_path is None:
            return
        if os.name != 'nt':
            messagebox.showinfo('Word unavailable', 'Opening in desktop Microsoft Word requires Windows.')
            return
        self.word_exporting = True
        self.report_word_activity()
        try:
            from win32com.client import Dispatch
            word = Dispatch('Word.Application')
            path = str(self.diagnostics_path)
            for document in word.Documents:
                if os.path.normcase(document.FullName) == os.path.normcase(path):
                    break
            else:
                document = word.Documents.Open(path, ReadOnly=True, AddToRecentFiles=False)
            word.Visible = True
            document.Activate()
        except Exception as exc:
            messagebox.showerror('Could not open in Word', str(exc))
        finally:
            self.word_exporting = False
            self.report_word_activity()

    def export_diagnostics(self):
        report = self.diagnostics_report
        if report is None:
            return
        picked = filedialog.asksaveasfilename(title='Export diagnostics report', defaultextension='.txt',
                                              initialfile=f'{report.path.stem}_diagnostics.txt',
                                              filetypes=[('Text reports', '*.txt')])
        if not picked:
            return
        try:
            path = Path(picked)
            if path.suffix.casefold() != '.txt' or (path.exists() and path.samefile(report.path)):
                raise ValueError('Choose a separate .txt filename for the report.')
            path.write_text(format_diagnostics(report), encoding='utf-8')
        except (OSError, ValueError) as exc:
            messagebox.showerror('Could not export report', str(exc))
        else:
            self.status.set(f'Diagnostics report saved: {path}')

    def build_metadata_lab_tab(self):
        tab = self.lab_tab
        ttk.Label(tab, text='Word and PowerPoint Editing Experiment',
                  font=('Segoe UI', 14, 'bold')).pack(anchor='w', pady=(2, 7))
        ttk.Label(tab, text='Choose a Word document (.docx) or PowerPoint presentation (.pptx). '
                  'The experiment makes and removes a temporary edit at most once every 30 seconds. '
                  'For PowerPoint, it checks slide order, slide text and speaker notes before updating the selected file.',
                  wraplength=900, justify='left').pack(fill='x', pady=(0, 8))
        ttk.Label(tab, text='Close the selected file and save your work first. The experiment updates the original. '
                  'The report shows the editing time recorded by Word or PowerPoint, which may stay the same.',
                  foreground='#875d1b', wraplength=900, justify='left').pack(fill='x', pady=(0, 14))
        row = ttk.Frame(tab)
        row.pack(fill='x')
        ttk.Label(row, text='Experiment duration:').pack(side='left')
        self.lab_duration_combo = ttk.Combobox(row, textvariable=self.lab_duration,
                                               values=list(LAB_DURATIONS),
                                               width=14, state='readonly')
        self.lab_duration_combo.pack(side='left', padx=(8, 12))
        self.lab_copy_button = ttk.Button(row, text='Select file and run',
                                          command=self.run_lab_from_copy)
        self.lab_copy_button.pack(side='left')
        self.lab_stop_button = ttk.Button(row, text='Stop and save', command=self.stop_lab,
                                          state='disabled')
        self.lab_stop_button.pack(side='left', padx=(8, 0))
        review_row = ttk.Frame(tab)
        review_row.pack(fill='x', pady=(12, 0))
        compare_button = ttk.Button(review_row, text='Compare DOCX versions', command=self.review_docx_versions)
        compare_button.pack(side='left')
        self.controls.append(compare_button)
        ttk.Label(tab, textvariable=self.lab_status, foreground='#505967',
                  wraplength=900).pack(anchor='w', pady=(15, 7))
        report_frame = ttk.Frame(tab)
        report_frame.pack(fill='both', expand=True)
        self.lab_output = tk.Text(report_frame, font=('Consolas', 9), wrap='none', height=18)
        lab_scroll_y = ttk.Scrollbar(report_frame, orient='vertical', command=self.lab_output.yview)
        lab_scroll_x = ttk.Scrollbar(report_frame, orient='horizontal', command=self.lab_output.xview)
        self.lab_output.configure(yscrollcommand=lab_scroll_y.set,
                                  xscrollcommand=lab_scroll_x.set)
        self.lab_output.grid(row=0, column=0, sticky='nsew')
        lab_scroll_y.grid(row=0, column=1, sticky='ns')
        lab_scroll_x.grid(row=1, column=0, sticky='ew')
        report_frame.columnconfigure(0, weight=1)
        report_frame.rowconfigure(0, weight=1)
        self.show_lab_report('Compare DOCX versions reads two saved files.\n'
                             'For a full read-only check of one document, use the Diagnostics tab.')

    def show_lab_report(self, report):
        self.lab_output.configure(state='normal')
        self.lab_output.delete('1.0', 'end')
        self.lab_output.insert('1.0', report)
        self.lab_output.configure(state='disabled')

    def review_docx_versions(self):
        if self.running or self.lab_running:
            return
        filetypes = [('Word documents', '*.docx')]
        earlier = filedialog.askopenfilename(title='Select the earlier DOCX version', filetypes=filetypes)
        if not earlier:
            return
        later = filedialog.askopenfilename(title='Select the later DOCX version', filetypes=filetypes)
        if not later:
            return
        try:
            report = compare_saved_docx(earlier, later)
        except Exception as exc:
            messagebox.showerror('Could not compare DOCX versions', str(exc))
        else:
            self.show_lab_report(report)
            self.lab_status.set('DOCX comparison complete.')

    def run_lab_from_copy(self):
        if self.running or self.lab_running:
            messagebox.showinfo('Busy', 'Finish the current operation first.')
            return
        source = filedialog.askopenfilename(title='Select a file for the editing experiment',
                                            filetypes=[('Word or PowerPoint', '*.docx *.pptx'),
                                                       ('Word documents', '*.docx'), ('PowerPoint presentations', '*.pptx')])
        if not source:
            return
        suffix = Path(source).suffix.lower()
        if suffix not in ('.docx', '.pptx'):
            messagebox.showerror('Unsupported file', 'Choose a .docx document or a .pptx presentation.')
            return
        if suffix == '.docx':
            try:
                inspect_docx_metadata(source)
            except Exception as exc:
                messagebox.showerror('Could not read document', str(exc))
                return
        if not messagebox.askyesno('Save changes to the original file?',
                                   f'The experiment will update {Path(source).name}. Office may change the editing '
                                   'time, revision count and modified date. Keep a backup if you need the previous version. Continue?'):
            return
        self.start_lab(source)

    def start_lab(self, source_path):
        if self.running or self.lab_running:
            messagebox.showinfo('Busy', 'Finish the current operation first.')
            return
        seconds = LAB_DURATIONS.get(self.lab_duration.get())
        if not seconds:
            messagebox.showwarning('Duration', 'Choose a test duration.')
            return
        try:
            import pythoncom
            import win32com.client
        except ImportError:
            messagebox.showerror('Additional library required',
                                 'Install pywin32: py -m pip install pywin32')
            return
        self.lab_running = True
        self.lab_progress_started = None
        self.lab_progress_seconds = seconds
        self.lab_progress_done = False
        self.lab_stop.clear()
        self.lab_copy_button.configure(state='disabled')
        self.lab_stop_button.configure(state='normal')
        self.start_button.configure(state='disabled')
        self.resume_saved_button.configure(state='disabled')
        powerpoint = Path(source_path).suffix.lower() == '.pptx'
        self.word_lab = not powerpoint
        self.report_word_activity()
        self.lab_status.set('Opening the presentation in PowerPoint…' if powerpoint else 'Opening your document in Word…')
        worker = run_powerpoint_experiment if powerpoint else run_original_word_experiment
        threading.Thread(target=worker,
                         args=(seconds, self.lab_stop, self.events, source_path),
                         daemon=True).start()

    def stop_lab(self):
        if self.lab_running:
            self.lab_stop.set()
            self.lab_status.set('Stopping experiment and saving the original...')
            self.lab_stop_button.configure(state='disabled')

    def finish_lab(self):
        self.lab_running = False
        self.word_lab = False
        self.report_word_activity()
        self.lab_progress_started = None
        self.lab_copy_button.configure(state='normal' if not self.running else 'disabled')
        self.lab_stop_button.configure(state='disabled')
        self.start_button.configure(state='normal' if not self.running else 'disabled')
        self.resume_saved_button.configure(
            state='normal' if not self.running and SESSION_FILE.exists() else 'disabled')

    def update_speed_description(self, *_args):
        delay = TYPING_PRESETS.get(self.typing_preset.get(), 1.2)
        wpm = round(60 / (5 * delay))
        self.speed_description.config(
            text=f'About {delay:.2f}s per character ({wpm} WPM); includes spaces.')

    def collect(self):
        info = {key: entry.get().strip() for key, entry in self.fields.items()}
        try:
            font, pt = self.font.get().rsplit(', ', 1)
            info['font'], info['size'] = font, int(pt.split()[0])
        except (ValueError, IndexError):
            messagebox.showerror('Font', 'Choose a font from Settings.')
            return None, None, None
        info['page_numbers'] = self.page_numbers.get()
        info['include_title_page'] = self.include_title_page.get()
        info['cover_blank_count'] = 5
        source = normalize_sitting_source(self.essay.get('1.0', 'end-1c'), legacy=False)
        source = smarten_essay_apostrophes(source, info['title'])
        try:
            blocks = parse_blocks(source, info['title'])
        except ValueError as exc:
            messagebox.showerror('Invalid essay formatting', str(exc))
            return None, None, None
        if not info['title'] or not blocks:
            self.tabs.select(self.essay_tab)
            messagebox.showwarning('Missing content', 'Enter an essay title and paste your essay.')
            return None, None, None
        return info, blocks, source

    def choose_path(self, title):
        filename = re.sub(r'[^\w -]', '', title).strip()[:55] or 'Essay'
        return filedialog.asksaveasfilename(
            defaultextension='.docx', initialfile=filename + '.docx',
            filetypes=[('Word documents', '*.docx')], title='Save your Word document')

    def start_addition(self, from_document, *, sitting=False, resume=False, selected_path=None):
        if self.running or self.lab_running:
            return
        kinds = [('Word documents', '*.docx')]
        base = selected_path or filedialog.askopenfilename(title='Select the original paper to update in place', filetypes=kinds)
        if not base:
            return
        base = Path(base).resolve()
        try:
            digest = saved_file_digest(base)
            start = 0
            if resume:
                record = read_json(addition_session_path(digest))
                if not record:
                    raise ValueError('Choose the verified paper from the last Part 2 sitting.')
                raw, start = record['source'], record['next_block']
            elif from_document:
                source = filedialog.askopenfilename(title='Select the DOCX containing the new section',
                                                   filetypes=kinds)
                if not source:
                    return
                if base.samefile(source):
                    raise ValueError('Choose the document containing Part 2 as the new section.')
                raw = import_docx_text(source)
            else:
                raw = self.essay.get('1.0', 'end-1c')
            blocks = parse_blocks(smarten_essay_apostrophes(raw))
            if not any(b.table or any(p.text.strip() for p in b.parts) for b in blocks):
                raise ValueError('Enter the new section in the Essay box or choose a DOCX containing it.')
            font, size = self.font.get().rsplit(', ', 1)
            settings = self.timing()
            if settings is None:
                return
            countdown, coffee = settings
            timings = dict(self.selected_timings(coffee), countdown=countdown)
            self.stop_event.clear()
            self.pause_event.clear()
            self.later_event.clear()
            self.addition_running = self.worker_started = True
            mode = 'Part 2 sitting' if sitting else 'Part 2 (continuous)'
            self.essay_progress = (0, mode)
            self.estimated_time.set('Preparing addition…')
            self.estimated_details.set(mode)
            self.update_tab_progress()
            self.set_running(True)
            self.status.set(f'Preparing Part 2 for {base.name}…')
            threading.Thread(target=run_addition_session,
                             args=(base, raw, blocks, start, digest, (font, int(size.split()[0])), timings,
                                   self.stop_event, self.pause_event, self.later_event, self.events, sitting),
                             daemon=True).start()
        except Exception as exc:
            self.addition_running = False
            self.set_running(False)
            messagebox.showerror('Could not add to paper', str(exc))

    def start_sitting(self):
        if self.running or self.lab_running:
            return
        info, _, source = self.collect()
        if not info:
            return
        path = self.choose_path(info['title'] + ' Draft')
        if not path:
            return
        steps = build_sitting_plan(source, info['title'], tables=True, table_checkpoints=True,
                                   infer_references=False)
        history = {
            'version': 1, 'info': info, 'source_sha256': source_digest(source),
            'smart_apostrophes': True, 'plan_version': 9,
            'next_step': 0, 'step_count': len(steps), 'draft': '',
            'saved_sittings': 0,
        }
        try:
            target = Path(path)
            expected_hash = hashlib.sha256(target.read_bytes()).hexdigest() if target.exists() else None
        except OSError as exc:
            messagebox.showerror('Could not open draft path', str(exc))
            return
        self.save_draft()
        try:
            write_json(SITTING_SOURCES_DIR / (history['source_sha256'] + '.json'), {'source': source})
        except OSError:
            # The general draft recovery file can also restore this source.
            pass
        self.edit_sitting(path, history, expected_hash, steps[0])

    def open_sitting(self, finish=False):
        if self.running or self.lab_running:
            return
        path = filedialog.askopenfilename(title='Open a sitting draft',
                                         filetypes=[('Word documents', '*.docx')])
        if not path:
            return
        try:
            if addition_session_path(saved_file_digest(Path(path))).exists():
                self.start_addition(False, sitting=not finish, resume=True, selected_path=path)
                return
            try:
                history, expected_hash = read_sitting_history(path)
            except SittingResumeMissing:
                original = filedialog.askopenfilename(
                    title='Resume data is missing. Select the original source Word document.',
                    filetypes=[('Word documents', '*.docx')])
                if not original:
                    return
                history, expected_hash, source = recover_sitting_from_documents(original, path)
                if not messagebox.askyesno(
                        'Recovered sitting draft',
                        f"The draft matches checkpoint {history['next_step']} of {history['step_count']}. "
                        "Restore this resume point and continue in the selected draft?"):
                    return
                write_json(SITTING_SOURCES_DIR / (history['source_sha256'] + '.json'), {'source': source})
                write_json(SITTING_STATE_DIR / (expected_hash + '.json'), private_sitting_state(history))
            index = history['next_step']
            step = None
            remaining_steps = ()
            if index < history['step_count']:
                digest = history['source_sha256']
                if not isinstance(digest, str) or not re.fullmatch(r'[0-9a-f]{64}', digest):
                    raise ValueError('This draft has an invalid source identifier.')
                raw = self.essay.get('1.0', 'end-1c')
                version = history.get('plan_version', 1)
                if version >= 4:
                    raw = normalize_sitting_source(raw, legacy=False)
                if history.get('smart_apostrophes'):
                    raw = smarten_essay_apostrophes(raw, history['info']['title'],
                                                   legacy=version < 4, tables=version >= 5,
                                                   infer_headings=version < 7, legacy_citations=version < 9)
                source = normalize_sitting_source(raw, legacy=version < 3)
                if source_digest(source) != digest:
                    source = read_json(SITTING_SOURCES_DIR / (digest + '.json')).get('source', '')
                if not isinstance(source, str) or source_digest(source) != digest:
                    messagebox.showinfo('Original essay needed',
                                        'Put the original source text back in the Essay tab. '
                                        'You can use Restore last draft if it holds that source. '
                                        'Then open this sitting draft again.')
                    return
                steps = remaining_sitting_plan(source, history)
                step = steps[index]
                if finish:
                    remaining_steps = steps[index + 1:]
            elif finish:
                messagebox.showinfo('Draft complete', 'All planned sittings are already saved in this DOCX.')
                return
            self.edit_sitting(path, history, expected_hash, step, remaining_steps)
        except Exception as exc:
            messagebox.showerror('Could not open sitting draft', str(exc))

    def clean_docx(self):
        if self.running or self.lab_running:
            return
        path = filedialog.askopenfilename(title='Select the Word document to clean',
                                          filetypes=[('Word documents', '*.docx')])
        if not path:
            return
        try:
            changed, notes, publication = clean_existing_docx(path)
        except PermissionError:
            messagebox.showerror('Could not clean DOCX', 'Close this file in Word and check its write permissions.')
        except Exception as exc:
            messagebox.showerror('Could not clean DOCX', str(exc))
        else:
            message = ('Removed the old Essay Writer recovery entry from the existing file.' if changed
                       else 'DOCX checked. Found zero Essay Writer recovery entries.')
            if publication is not None and publication.recovery_message:
                message = 'Saved a cleaned recovery copy.'
                notes.insert(0, publication.recovery_message)
            self.status.set(f'{message} {publication.path if publication is not None else path}')
            show_document_notes([message, *notes])

    def edit_sitting(self, path, history, expected_hash, step, remaining_steps=()):
        if step is not None:
            self.sitting_running = True
            self.worker_started = True
            self.stop_event.clear()
            self.pause_event.clear()
            self.later_event.clear()
            self.set_running(True)
            message = ('Opening Word to finish the draft…' if remaining_steps
                       else f'Opening Word for sitting {history["next_step"] + 1}…')
            self.status.set(message)
            threading.Thread(target=run_word_sitting,
                             args=(path, history, expected_hash, step, self.selected_timings(0),
                                   self.stop_event, self.events, remaining_steps, self.pause_event,
                                   self.later_event), daemon=True).start()
            return
        original = history['draft']
        number = history['saved_sittings'] + 1
        window = tk.Toplevel(self.root)
        window.title(f'{history["info"]["title"]} — Sitting {number}')
        window.geometry('780x550')
        window.minsize(480, 320)
        window.transient(self.root)
        frame = ttk.Frame(window, padding=14)
        frame.pack(fill='both', expand=True)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(1, weight=1)
        ttk.Label(frame, text='Revise the completed draft, then save this sitting.',
                  wraplength=440).grid(row=0, column=0, columnspan=2, sticky='w', pady=(0, 8))
        editor = tk.Text(frame, wrap='word', undo=True, padx=10, pady=9)
        editor.grid(row=1, column=0, sticky='nsew')
        scrollbar = ttk.Scrollbar(frame, orient='vertical', command=editor.yview)
        scrollbar.grid(row=1, column=1, sticky='ns')
        editor.configure(yscrollcommand=scrollbar.set)
        editor.insert('1.0', original)
        editor.edit_reset()
        buttons = ttk.Frame(frame)
        buttons.grid(row=2, column=0, columnspan=2, sticky='ew', pady=(9, 0))

        def cancel():
            if editor.get('1.0', 'end-1c') != original and not messagebox.askyesno(
                'Discard changes?', 'Close this sitting without saving your edits?', parent=window
            ):
                return
            window.destroy()

        def save():
            text = editor.get('1.0', 'end-1c')
            info = history['info']
            version = history.get('plan_version', 1)
            if history.get('smart_apostrophes'):
                text = smarten_essay_apostrophes(text, info['title'], legacy=version < 4, tables=version >= 5,
                                               infer_headings=version < 7, legacy_citations=version < 9)
            try:
                blocks = parse_blocks(text, info['title'], legacy=version < 3, tables=version >= 5,
                                      infer_headings=version < 7, infer_references=version < 8)
            except ValueError as exc:
                messagebox.showerror('Invalid table', str(exc), parent=window)
                return
            if not blocks or text == original:
                messagebox.showinfo('Draft text needed',
                                    'Enter draft text or make a revision before saving.', parent=window)
                return
            next_history = {**history, 'draft': text, 'saved_sittings': number}
            timings = dict(letter_delay=0, correction_mode='Off', variation=False,
                           sentence_pause=0, paragraph_pause=0)
            try:
                notes, publication = save_word_sitting(path, history, next_history, expected_hash, timings,
                                             threading.Event(), visible=False)
            except Exception as exc:
                messagebox.showerror('Could not save sitting', str(exc), parent=window)
                return
            done = next_history['next_step']
            total = next_history['step_count']
            self.essay_progress = (round(done * 100 / total), f'Draft step {done}/{total}')
            self.update_tab_progress()
            self.status.set(f'Sitting {number} saved. Open the sitting draft to continue later. {publication.path}')
            window.destroy()
            if publication.recovery_message:
                messagebox.showinfo('Recovery file saved', publication.recovery_message)
            show_document_notes(notes)

        ttk.Button(buttons, text='Save sitting', command=save).pack(side='right')
        ttk.Button(buttons, text='Cancel', command=cancel).pack(side='right', padx=(0, 8))
        window.protocol('WM_DELETE_WINDOW', cancel)
        window.grab_set()
        editor.focus_set()

    def save_draft(self, show_message=False):
        draft = {
            'title': self.current_title.get(),
            'include_title_page': self.include_title_page.get(),
            'essay': self.essay.get('1.0', 'end-1c'),
            'saved_at': time.strftime('%Y-%m-%d %H:%M:%S')
        }
        if not draft['title'].strip() and not draft['essay'].strip():
            if show_message:
                messagebox.showinfo('Draft', 'There is no essay text to save yet.')
            return False
        try:
            write_json(DRAFT_FILE, draft)
            if show_message:
                self.status.set('Draft saved locally. Use Restore last draft to open it next time.')
            return True
        except OSError as exc:
            messagebox.showwarning('Draft could not be saved', str(exc))
            return False

    def save_draft_button(self):
        self.save_draft(show_message=True)
        self.save_preferences()

    def restore_draft(self):
        draft = read_json(DRAFT_FILE)
        if not draft.get('essay') and not draft.get('title'):
            messagebox.showinfo('No draft', 'No saved draft is available on this computer.')
            return
        if self.current_title.get().strip() or self.essay.get('1.0', 'end-1c').strip():
            if not messagebox.askyesno('Replace current essay?',
                                       'Restore the last saved draft and replace the essay currently in the window?'):
                return
        self.current_title.set(draft.get('title', ''))
        self.include_title_page.set(draft.get('include_title_page', True))
        self.essay.delete('1.0', 'end')
        self.essay.insert('1.0', draft.get('essay', ''))
        self.status.set('Restored draft saved ' + draft.get('saved_at', 'previously') + '.')

    def preview(self):
        if self.running or self.preview_pending:
            return
        info, blocks, _ = self.collect()
        if not info:
            return
        try:
            self.save_preferences()
            self.status.set('Building preview…')
            self.preview_pending = True
            self.report_word_activity()
            self.preview_button.configure(state='disabled')
            threading.Thread(target=build_preview, args=(info, blocks, self.events), daemon=True).start()
        except Exception as exc:
            self.preview_pending = False
            self.report_word_activity()
            self.preview_button.configure(state='normal')
            messagebox.showerror('Preview error', str(exc))

    def instant(self):
        if self.running:
            return
        info, blocks, _ = self.collect()
        if not info:
            return
        path = self.choose_path(info['title'])
        if not path:
            return
        self.save_preferences()
        self.save_draft()  # The essay can be recovered if Word crashes later.
        self.word_exporting = True
        self.report_word_activity()
        try:
            _, publication = export_document(path, info, blocks)
            path = str(publication.path)
            if publication.recovery_message:
                messagebox.showinfo('Recovery file saved', publication.recovery_message)
            n = word_count(blocks)
            self.essay_progress = (100, f'Essay • {n}/{n} words')
            self.update_tab_progress()
            self.status.set('Word document saved: ' + path)
            threading.Thread(target=queue_diagnostics, args=(self.events, path), kwargs={
                'expected_lines': expected_document_lines(info, blocks),
                'expected_info': info,
                'expected_links': expected_document_links(info, blocks),
            }, daemon=True).start()
            if os.name == 'nt':
                os.startfile(path)
        except Exception as exc:
            messagebox.showerror('Could not save Word document', str(exc))
        finally:
            self.word_exporting = False
            self.report_word_activity()

    def set_running(self, value):
        self.running = value
        self.report_word_activity()
        if hasattr(self, 'lab_copy_button'):
            self.lab_copy_button.configure(state='disabled' if value or self.lab_running else 'normal')
        self.start_button.configure(state='disabled' if value else 'normal')
        self.stop_button.configure(state='normal' if value else 'disabled')
        self.pause_button.configure(state='normal' if value and self.worker_started else 'disabled',
                                    text='Resume' if self.pause_event.is_set() else 'Pause')
        self.later_button.configure(state='normal' if value and self.worker_started else 'disabled')
        self.resume_saved_button.configure(state='disabled' if value or not SESSION_FILE.exists()
                                           else 'normal')
        for widget in (self.instant_button, self.preview_button, self.draft_button, self.import_button,
                       self.restore_button):
            widget.configure(state='disabled' if value else 'normal')
        for control in self.controls:
            try:
                if value:
                    state = 'disabled'
                elif isinstance(control, ttk.Combobox):
                    state = 'readonly'
                else:
                    state = 'normal'
                control.configure(state=state)
            except (tk.TclError, AttributeError):
                pass
        self.essay.configure(state='disabled' if value else 'normal')

    def timing(self):
        try:
            countdown = int(self.delay.get())
            if not 3 <= countdown <= 60:
                raise ValueError('Countdown must be 3–60 seconds.')
            coffee = 0.0
            if self.coffee_enabled.get():
                coffee = float(self.coffee_minutes.get())
                if not 0.25 <= coffee <= 30:
                    raise ValueError('Coffee break must be 0.25–30 minutes.')
        except ValueError as exc:
            self.tabs.select(self.settings_tab)
            messagebox.showwarning('Check Settings', str(exc) or 'Enter valid timing values.')
            return None
        return countdown, coffee

    def refresh_start_label(self, *_args):
        try:
            self.start_button.configure(text=f'Start in {int(self.delay.get())} seconds')
        except (ValueError, tk.TclError):
            pass

    def selected_timings(self, coffee_minutes):
        return {
            'letter_delay': TYPING_PRESETS.get(self.typing_preset.get(), 1.2),
            'variation': self.variation.get(),
            'correction_mode': self.correction_mode.get(),
            'sentence_pause': self.sentence_pause.get(),
            'paragraph_pause': self.paragraph_pause.get(),
            'coffee_enabled': self.coffee_enabled.get(),
            'coffee_minutes': coffee_minutes,
        }

    def begin_worker(self, path, info, raw, blocks, timings, initial_state=None):
        self.worker_started = True
        self.pause_button.configure(state='normal')
        self.later_button.configure(state='normal')
        self.status.set('Opening Word for live typing...')
        threading.Thread(target=type_with_word_com_v12,
                         args=(path, info, raw, blocks, timings,
                               (self.stop_event, self.pause_event, self.later_event),
                               self.events, initial_state), daemon=True).start()

    def start(self):
        if self.running or self.lab_running:
            return
        if read_live_session():
            if not messagebox.askyesno('Unfinished session',
                                       'A previous writing session is saved. Starting a new one replaces its '
                                       'resume point (but keeps the old Word file). Continue?'):
                return
        info, blocks, source = self.collect()
        if not info:
            return
        timing = self.timing()
        if timing is None:
            return
        try:
            import pythoncom  # noqa: F401
            import win32com.client  # noqa: F401
        except ImportError:
            messagebox.showerror('Additional library required',
                                 'Install pywin32 with: py -m pip install pywin32')
            return
        path = self.choose_path(info['title'])
        if not path:
            return
        self.save_preferences()
        self.save_draft()
        self.essay_progress = (0, f'Essay • 0/{live_word_count(info, blocks)} words')
        self.update_tab_progress()
        self.stop_event.clear()
        self.pause_event.clear()
        self.later_event.clear()
        self.worker_started = False
        self.set_running(True)
        countdown, coffee_minutes = timing
        self.run_countdown(countdown, path, info, source, blocks, self.selected_timings(coffee_minutes))

    def run_countdown(self, remaining, path, info, raw, blocks, timings, initial_state=None):
        if self.stop_event.is_set():
            self.set_running(False)
            self.status.set('Cancelled countdown. Your essay draft is saved.')
            return
        if remaining > 0:
            self.status.set(f'Starting Word in {remaining} seconds. Press Stop to cancel.')
            self.root.after(1000, self.run_countdown, remaining - 1,
                            path, info, raw, blocks, timings, initial_state)
        else:
            self.begin_worker(path, info, raw, blocks, timings, initial_state)

    def toggle_pause(self):
        if not self.running or not self.worker_started:
            return
        if self.pause_event.is_set():
            self.pause_event.clear()
            self.pause_button.configure(text='Pause')
            self.status.set('Resuming from the saved position...')
        else:
            self.pause_event.set()
            self.pause_button.configure(text='Resume')
            self.status.set('Part 2 paused. Press Resume to continue.' if self.addition_running else
                            'Finishing the current word or title-page line before pausing...')

    def save_for_later(self):
        if not self.running:
            return
        if not self.worker_started:
            self.save_draft()
            self.stop_event.set()
            self.status.set('Countdown cancelled; draft saved.')
            return
        self.later_event.set()
        self.pause_event.clear()
        self.pause_button.configure(state='disabled')
        self.later_button.configure(state='disabled')
        if self.addition_running:
            self.status.set('Finishing the current Part 2 checkpoint for later…')
            return
        if self.sitting_running:
            self.stop_event.set()
            self.status.set('Keeping the last completed sitting for later...')
        else:
            self.status.set('Finishing the current word or title-page line before saving...')

    def stop(self):
        if not self.running:
            return
        self.stop_event.set()
        self.pause_event.clear()
        if self.sitting_running:
            self.status.set('Stopping this sitting. Earlier saved sittings are intact.')
        else:
            self.status.set('Finishing the current word or title-page line before stopping...')

    def resume_saved(self):
        if self.running or self.lab_running:
            return
        session = read_live_session()
        if session.get('format') not in (1, 2):
            messagebox.showerror('No session', 'No compatible saved session was found.')
            return
        path = session.get('path', '')
        if not path or not Path(path).is_file():
            messagebox.showerror('Word file missing',
                                 'The saved Word document could not be found. It must remain at:\n' + path)
            return
        info = session['info']
        raw = session['essay']
        legacy = session.get('legacy_plan', session['format'] == 1)
        table_plan = session.get('table_plan', False)
        infer_headings = session.get('infer_headings', True)
        blocks = parse_blocks(raw, info['title'], legacy=legacy, tables=table_plan, infer_headings=infer_headings,
                              infer_references='cover_blank_count' not in info)
        timings = session['timings']
        progress = {**session['state'], '_legacy_plan': legacy, '_table_plan': table_plan,
                    '_infer_headings': infer_headings, '_count_cells': session.get('count_cells', False),
                    '_file_digest': session.get('file_digest')}
        # Sessions resume the exact saved input. Editing the editor later does not
        # silently change what is typed into an already started Word document.
        if not messagebox.askyesno('Resume saved session',
                                   f'Resume typing into:\n{path}\n\n'
                                   f'Saved at: {session.get("saved_at", "unknown")}\n'
                                   'This uses the essay and settings from when the session was saved. '
                                   'Do not edit that Word document while it is typing.'):
            return
        self.current_title.set(info['title'])
        self.include_title_page.set(info.get('include_title_page', True))
        self.essay.delete('1.0', 'end')
        self.essay.insert('1.0', raw)
        for key in INFO_FIELDS:
            self.fields[key].delete(0, 'end')
            self.fields[key].insert(0, info.get(key, ''))
        self.stop_event.clear()
        self.pause_event.clear()
        self.later_event.clear()
        self.worker_started = False
        pct = int(100 * progress['done'] / max(1, live_word_count(info, blocks)))
        self.essay_progress = (pct, f'Essay • {progress["done"]}/{live_word_count(info, blocks)} words')
        self.update_tab_progress()
        self.set_running(True)
        try:
            countdown = max(3, min(60, int(self.delay.get())))
        except (TypeError, ValueError):
            countdown = 10
        self.run_countdown(countdown, path, info, raw, blocks, timings, initial_state=progress)

    def poll(self):
        try:
            if self.game_window is not None and not self.game_window.alive():
                if self.game_window.failed:
                    self.status.set('Games closed unexpectedly. You can reopen them.')
                self.game_window.close()
                self.game_window = None
            while True:
                event = self.events.get_nowait()
                kind = event[0]
                if kind == 'preview_ready':
                    if self.running:
                        self.root.after(250, self.events.put, event)
                        continue
                    _, path, notes = event
                    self.preview_pending = False
                    self.report_word_activity()
                    self.preview_button.configure(state='normal')
                    try:
                        if os.name == 'nt':
                            os.startfile(str(path))
                            self.status.set('Preview opened in Word.')
                        else:
                            self.status.set('Preview saved.')
                            messagebox.showinfo('Preview saved', str(path))
                        show_document_notes(notes)
                    except OSError as exc:
                        self.status.set('Preview saved. Windows could not open it.')
                        messagebox.showerror('Preview could not open', f'{exc}\n\nPreview saved at {path}')
                elif kind == 'preview_error':
                    self.preview_pending = False
                    self.report_word_activity()
                    if not self.running:
                        self.preview_button.configure(state='normal')
                    self.status.set('Preview could not be created.')
                    messagebox.showerror('Preview error', event[1])
                elif kind == 'lab_started':
                    self.lab_progress_started = event[1]
                    self.update_tab_progress()
                elif kind == 'lab_notice':
                    self.lab_status.set(event[1])
                elif kind == 'lab_done':
                    _, report, path, report_path = event
                    self.finish_lab()
                    self.lab_progress_done = True
                    self.update_tab_progress()
                    self.lab_last_path = path
                    self.show_lab_report(report)
                    self.lab_status.set('Finished. Saved: ' + path)
                elif kind == 'lab_error':
                    self.finish_lab()
                    self.lab_progress_done = False
                    self.update_tab_progress()
                    self.lab_status.set('Editing experiment ended with an error.')
                    messagebox.showerror('Editing experiment error', event[1])
                elif kind == 'addition_progress':
                    _, label, percent, done, total, typing_left = event
                    self.essay_progress = (percent, f'{label} • {done:,}/{total:,} words')
                    self.update_tab_progress()
                    self.estimated_details.set(label)
                    if os.name == 'nt' and typing_left:
                        delay = TYPING_PRESETS.get(self.typing_preset.get(), 1.2)
                        self.estimated_time.set('About ' + format_duration(typing_left * (5 * delay + 0.1))
                                                + ' of typing left')
                    else:
                        self.estimated_time.set('Saving checkpoint…' if os.name == 'nt' else 'Offline DOCX writer')
                    if not (self.pause_event.is_set() or self.later_event.is_set() or self.stop_event.is_set()):
                        self.status.set(f'{label} in progress • {total - done:,} words left')
                elif kind == 'progress':
                    _, percent, done, total = event
                    self.essay_progress = (percent, f'Essay • {done}/{total} words')
                    self.update_tab_progress()
                    # WPM convention: five keystrokes make one standardized word.
                    delay = TYPING_PRESETS.get(self.typing_preset.get(), 1.2)
                    remaining = max(0, int((total - done) * (5 * delay + 0.1)))
                    minutes, seconds = divmod(remaining, 60)
                    self.status.set(f'Typing word {done}/{total} — approximately {minutes}m {seconds:02d}s remaining.')
                elif kind == 'notice':
                    self.status.set(event[1])
                elif kind == 'table_progress':
                    _, entered, total, seconds = event
                    self.status.set(f'Typing table: {entered}/{total} characters · about {seconds}s remaining')
                elif kind == 'text_review':
                    self.pause_button.configure(text='Resume')
                    self.status.set('Paused for a text difference. Review the working document in Word, then press Resume to recheck.')
                elif kind == 'recovery_saved':
                    messagebox.showinfo('Recovery file saved', event[1])
                elif kind == 'diagnostics':
                    _, report, request = event
                    self.show_diagnostics_report(report, request)
                elif kind == 'coffee_start':
                    self.status.set(f'Coffee break started ({event[1]} seconds). '
                                    'The document has been saved; it resumes automatically.')
                elif kind == 'coffee_tick':
                    minutes, seconds = divmod(event[1], 60)
                    self.status.set(f'Coffee break: {minutes}:{seconds:02d} left. Stop cancels the break.')
                elif kind == 'coffee_end':
                    self.status.set('Coffee break complete. Typing resumes now.')
                elif kind == 'paused':
                    self.status.set('Paused. Word and your position are saved. Press Resume or Save for later.')
                elif kind == 'resumed':
                    self.status.set('Resumed typing from the exact saved position.')
                elif kind == 'saved_session':
                    self.set_running(False)
                    self.status.set(f'{event[1]} {event[2]}')
                    if self.close_when_done:
                        self.root.destroy()
                        return
                elif kind == 'sitting_progress':
                    _, done, total = event
                    self.essay_progress = (round(done * 100 / total), f'Draft step {done}/{total}')
                    self.update_tab_progress()
                elif kind == 'addition_error':
                    self.addition_running = False
                    self.queue_time_estimate()
                    self.set_running(False)
                    self.status.set('Could not save the combined paper.')
                    messagebox.showerror('Could not add to paper', event[1])
                    if self.close_when_done:
                        self.root.destroy()
                        return
                elif kind == 'done':
                    if self.addition_running:
                        self.addition_running = False
                        self.queue_time_estimate()
                    self.sitting_running = False
                    self.set_running(False)
                    if self.close_when_done:
                        self.root.destroy()
                        return
                    self.status.set(f'{event[1]} {event[2]}')
                elif kind == 'error':
                    was_sitting = self.sitting_running
                    self.sitting_running = False
                    self.set_running(False)
                    if self.close_when_done:
                        self.root.destroy()
                        return
                    self.status.set('Sitting ended. Reopen the last saved draft to continue.' if was_sitting else
                                    'Live typing hit an error. Your essay draft is still saved locally.')
                    messagebox.showerror('Word typing error', event[1])
        except queue.Empty:
            pass
        finally:
            if not (self.close_when_done and not self.running):
                self.root.after(150, self.poll)

    def on_close(self):
        if self.lab_running:
            messagebox.showinfo('Metadata test running',
                                'Press Stop and save, then wait for the experiment to finish before closing.')
            return
        if self.running:
            if self.addition_running:
                if messagebox.askyesno('Stop addition and exit?', 'Discard the unfinished addition and close?'):
                    self.close_when_done = True
                    self.stop_event.set()
                return
            if self.sitting_running:
                if self.close_when_done:
                    if messagebox.askyesno('Word is still stopping',
                                           'Exit now and check the last saved draft in Word?'):
                        self.root.destroy()
                    return
                if messagebox.askyesno('Stop sitting and exit?',
                                      'Stop the current Word sitting and keep the last saved draft?'):
                    self.close_when_done = True
                    self.stop()
                return
            if not messagebox.askyesno('Save session and exit?',
                                       'Save the current Word document and typing position so you '
                                       'can continue another day?'):
                return
            self.save_preferences()
            if self.worker_started:
                self.close_when_done = True
                self.save_for_later()
                return
            # During the initial countdown Word has not opened yet.
            self.stop_event.set()
            self.save_draft()
            self.root.destroy()
            return
        self.save_preferences()
        self.root.destroy()


if __name__ == '__main__':
    app_root = tk.Tk()
    EssayWriter(app_root)
    app_root.mainloop()
