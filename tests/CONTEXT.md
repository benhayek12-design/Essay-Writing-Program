# Regression suite

## Inputs

- Working input: the changed edition and a disposable DOCX fixture.
- Reference: [suite](test_tables.py), [Windows source](../Essay_Writer_V19.py) and [verification contract](../Guide/CONTEXT.md#verify).

## Process

In a fresh PowerShell window, isolate app storage before importing the application.

```powershell
$env:LOCALAPPDATA = Join-Path ([System.IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
py tests/test_tables.py -v
py tests/test_tables.py --word -v
```

The suite generates temporary DOCX files. To enable the source-specific check, set `ESSAY_WRITER_BATMAN_DOCX` to the original source path. The native checks need an interactive Windows desktop with Word available. Compare test names and skip reasons when moving this suite.

- **References formatting**. run `test_source_layout_round_trip` and `test_no_references_section_or_inferred_format`. Check paragraph order, alignment, outline levels, blank paragraphs and explicit breaks. Use the Batman fixture for the centered label and three entries.
- **Save and recovery**. exercise destination conflicts, pending checkpoints, interrupted sittings, reopening the selected draft and table boundaries. A Word test double covers several interruption paths.
- **Diagnostics**. scan a disposable saved DOCX, inspect the comparison results, then verify its digest stayed the same.
- **Pass criteria**. every enabled check passes. Report expected skips separately. An offline package check or Word test double provides no evidence of native UI behavior.

For the Windows Office Experiment, run `py -m unittest discover -s tests -p test_powerpoint_experiment.py`. The PowerPoint automation double covers timed edits and early stopping. Disposable packages cover property reporting, slide-content verification and preserving a concurrent edit.

## Title page and existing-paper regressions

| Change | Focused tests | What to verify |
| --- | --- | --- |
| Optional title page | `test_optional_title_page_export_and_diagnostics`, `test_optional_title_page_live_plan` | Turning off the cover leaves one centered title on page one. Export verification, Diagnostics, word counts and typing steps agree. Older settings still produce the cover. |
| Prompt and recovery | `test_skip_button_bypasses_future_date_prompts`, `test_recover_single_first_page_title` | Skip clears the cover choice. Rebuilding a sitting from two DOCX files recognizes the single first-page title. |
| Offline addition | `test_add_to_paper_preserves_original_and_appends_imported_section` | The separate output keeps the original header, heading, emphasis, table, title and author. The imported section follows in order. The original file stays byte-for-byte intact. |
| Reference placement | `test_part_two_replaces_complete_list_before_appendix` | Both pasted and imported additions place prose before a separate page break and References heading, then replace the old list and its links before the appendix. `test_reference_list_inputs` covers a list alone, prose alone, a new bibliography and an empty replacement. `test_pastes_full_reference_entries_without_typing_delays` checks the immediate Word insertion path with a double. |
| Stop or failed verification | `test_in_place_addition_verification_failure_and_stop_keep_original` | When the original is the destination, a stop before writing or a failed validation leaves its bytes intact. |
| Live Word addition | `test_addition_types_only_new_paragraphs_in_word` (test double), `test_native_addition_to_existing_paper` (desktop Word with `--word`) | The double checks the paragraph range passed to typing, links and tables. The native test opens a finished paper and checks the saved result. |

The Part 2 sitting tests exercise a resumed checkpoint with a reference heading and citation fragment in the same Word paragraph. They check that the resumed progress uses the second sitting’s word count and excludes pasted references from the remaining typing estimate, that the old list survives the first sitting, the final list is complete and the appendix survives. A separate fixture checks that staging a long addition creates one insertion paragraph.

## Outputs

Record commands, host, counts and skip reasons in the verification record. For the historical edition smoke checks, see [previous runs](../Guide/records/prior-runs.md).

## Check

Compare enabled outcomes with the acceptance examples. Keep the desktop Word checks explicit in [README Tasks](../README.md#tasks).
