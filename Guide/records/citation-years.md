# Citation year suffixes

## Request and acceptance example

Preserve `O'Neil (2026B)`, `(O'Neil, 2026a)` and their matching references across essay settings in Windows and macOS. The same text must survive pasted and imported Part 2 additions, including a complete bibliography replacement before an appendix.

## Implementation

The [Windows source](../../Essay_Writer_V19.py) and [Mac source](../../Mac/Essay_Writer_V19_Mac.py) share the [document layout rule](../references/document-layout.md). Each uses its own copy of the date pattern. It accepts one or two letters after the year and preserves their case. The user supplies the suffixes. New sittings use [plan version 9](../references/plan-version.md) so older drafts retain the citation punctuation and boundaries used for their saved checkpoints.

## Verification

Windows, Python 3.15.2 and python-docx 1.2.0. Used disposable files and separate temporary `LOCALAPPDATA` and `ESSAY_WRITER_MAC_DATA` paths. Mac source ran on Windows. See [pending desktop checks](../../README.md#tasks).

- `py -I Guide/_tools/links.py` checked 128 links and inputs across 41 files with no broken paths. `git diff --check` found no whitespace errors.
- `py -B tests/test_tables.py` ran 59 checks. All 51 enabled checks passed. Seven Word checks and the optional Batman DOCX fixture were skipped. Both editions passed citation protection, preview export, import, diagnostics, versioned sitting boundaries and pasted and imported Part 2 replacement.
- `py -B tests/test_tables.py --word -v WordTableTests.test_live_citation_year_suffixes` passed again after adding support for reference entries ending immediately after the date.
- `py -B tests/test_tables.py --word -v WordTableTests.test_live_citation_year_suffixes WordTableTests.test_body_style_after_centered_heading_and_table_in_live_word WordTableTests.test_native_export` passed the live citation check with frequent corrections and the native export check. The body alignment assertion read `None` instead of explicit left alignment. Running that test with both source and test code loaded directly from Git HEAD reproduced the same failure. Other native Word tests were outside this run.
