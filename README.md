# Essay Writer V19

Essay Writer formats text you provide as an APA-style DOCX. The live writing modes use desktop Microsoft Word on Windows. Word applies the document styles and saves the file through its supported automation interface.

The [Mac edition](Mac/README.md) supports import, editing, DOCX export, preview and Diagnostics. Its native installer and desktop UI still need verification. Start Writing and Draft in Sittings use desktop Word on Windows.

## Get started

1. Close any running copy of Essay Writer and extract the V19 ZIP to a folder.
2. Use Windows with Python 3.10 or later and Tkinter. Live writing requires desktop Microsoft Word. Install the Python packages with `py -m pip install "python-docx>=1.2" pywin32` in PowerShell.
3. Double-click `Open_Essay_Writer_V19.cmd`. If you need to see startup errors, run `py Essay_Writer_V19.py` from the extracted folder.

V19 uses the same local settings and recovery directory as V18. Keep your existing Word documents where they are.

## Share a copy

For someone who only wants to run Essay Writer, zip `Essay_Writer_V19.py`, `Open_Essay_Writer_V19.cmd`, the `extras` folder, and this README. Keep the launcher next to the Python file. For someone maintaining the app, include the workspace guides, tests, Mac folder and update history. Start at [AGENTS.md](AGENTS.md). The test file is optional for running the app. Leave personal documents, preferences, recovery data, and logs out of the ZIP.

## Write and save

Enter your title and essay on **Essay**. To start with the essay title and text on page one, choose **Skip title page** at the date prompt or clear **Include title page** on **Essay** or **Title Page**. The name you enter still sets the document author.

The title page is on by default. It starts after five blank lines. The date prompt suggests today's date, which you can change on **Title Page**. If you remember formatting settings, the app keeps your choice and skips the date prompt while the title page is off. Saved drafts and sessions keep their own choice.

Choose font, page numbering, and pacing in **Settings**.

| Control | What it does |
| --- | --- |
| **Add to existing paper** | Appends the text in the Essay box or the contents of another DOCX to a finished paper. Word types only the addition. The offline writer saves it immediately when Word automation is unavailable. |
| **Start** | Enters the optional title page and essay in Word at the selected speed. **Pause** holds the live session. **Save for later** stores a verified position. **Resume saved session** continues it. |
| **Draft in sittings** | Enters a section of the supplied draft into Word. You can pause a running sitting. **Save for later** keeps the last completed sitting. Use **Open a sitting draft** for the next sitting or **Finish in one sitting** to complete the remaining text. |
| **Save complete Word file** | Creates the complete document immediately. The instant-export fallback is available when Word automation is unavailable. |
| **Preview** | Creates a temporary preview with your layout settings. |

For a follow-up assignment, choose **Add to existing paper** on **Essay** and pick the source for the new section. Select your finished paper first. If you chose **Use another DOCX**, select the document containing the addition next. Essay Writer saves the verified addition directly into the selected original file and preserves its creation date in Word and on disk. If the original has changed or is locked, the app reports a separate Recovery copy. If the paper has a standalone **References** heading, Part 2 goes immediately before it. To replace the bibliography, put **References** on its own line after your new prose and paste the complete list from your citation tool, including every earlier source you still cite. The app keeps the paper’s existing heading and inserts the whole replacement list immediately in the supplied order. You can also supply just the heading and list. Omitting the heading keeps the original list. If the paper has no References heading, the entire addition goes at the end. The combined file is published after verification.

On Windows, Part 2 uses the countdown, typing speed, variation, correction mode, pauses and coffee break from Settings. Word adds each paragraph as it is written. The progress bar counts only Part 2. Choose **Add to existing paper → Draft Part 2 in sittings** for one checkpoint at a time, then **Resume Part 2 sitting** or **Finish remaining Part 2** and select the same saved paper. In sitting mode, the progress bar shows the sitting number and counts words within that sitting. The time estimate covers the typing left in that sitting and excludes pasted references. The continuous options run through the remaining checkpoints automatically. Checkpoints end at paragraph or table boundaries, targeting about 150 words. **Save for later** finishes the current checkpoint. The original reference list stays through the prose checkpoints. A supplied replacement is pasted at the end.

Start, Draft in Sittings, Preview, and Save Complete share the same layout and text preparation. New documents use curly apostrophes in prose contractions and possessives. Quoted text, URLs, citations, references, and title-page fields retain their supplied punctuation. Resumed drafts use the text rules from when they started.

For works by the same author in the same year, enter the same suffix in the citation and reference, as in `Lee (2026a)`, `(Lee, 2026b)` and `Lee, A. (2026b). Second study.` All writing modes, including Part 2, preserve one or two letters exactly as entered, including `2026B` and `2026aa`. No setting is needed.

Start keeps the five-minute checkpoint interval. When a save is due, it looks for a nearby sentence or paragraph end and falls back to a whole-word boundary. The correction setting allows a small number of temporary substitutions in body prose in Word's working copy. The app checks and restores those characters before saving. It skips substitutions while Track Changes or AutoSave is enabled.

Text review runs automatically. Start checks the entered text at checkpoints, at halfway, and before References when present. It checks again at the final save. Clear single-character typing errors are repaired against the supplied text. Unclear differences pause for review in Word and leave the previous verified save available. Mixed apostrophes in ordinary prose appear once in Diagnostics.

DOCX import preserves paragraph alignment, bold and italic runs, outline levels, intentional blank paragraphs, and explicit page breaks. Imported paragraph records carry that formatting through the Essay editor. A centered References label stays centered and keeps its original outline level and pagination.

Use heading markup such as `# Heading` to create a heading. Bold text written as `**bold text**` stays in the body, without a heading outline level.

### Tables

Paste a Markdown table into the Essay editor where you want it to appear. Include a header, one separator cell per column, and at least one data row. Keep the same number of cells in every row.

```markdown
| Year | Revenue | Growth |
| --- | ---: | ---: |
| 2024 | $120,000 | 5% |
| 2025 | $132,000 | 10% |
```

Use `---` or `:---` for left alignment, `:---:` for center, and `---:` for right. Leave a cell empty between its pipes, or type `\|` for a literal pipe in a cell. Bold, italic, and links use the same Markdown syntax as the surrounding essay. Malformed tables stay as text.

Start, Draft in Sittings, Preview, and Save Complete produce editable Word tables. Headers repeat across pages. In live writing, Word creates the table in the document already on screen and types its cells character by character, starting with the header and using the selected speed. Word's normal table tools remain available. The app verifies and saves the complete table before continuing. Preview and Save Complete fill cells immediately.

## Recovery and Word properties

New documents use the supplied title and author and their actual creation date. Word manages its own save history, including revision counts, last editor, and editing time. Settings, recovery points, and logs stay outside the DOCX in `%LOCALAPPDATA%\EssayWriterV5`. Session events are recorded in `writing_sessions.jsonl` and scan details in `diagnostics.jsonl`. A new fallback export records its actual export timestamps and identifies `python-docx` as the saving application.

After an interruption, open the last saved file through the matching recovery command. The app checks the saved text before continuing. If someone edited the file outside the session, review the differences in Word before resuming. **Clean existing DOCX** remains available for legacy files with an embedded Essay Writer recovery entry.

To continue a sitting, close the draft in other Word windows, choose **Open a sitting draft** or **Finish in one sitting**, and select the draft. Essay Writer opens that exact file in Word and continues from the last completed checkpoint. If local resume data is missing, select the original source DOCX when prompted. Essay Writer matches the saved paragraphs, tables, and links without relying on Word style names or blank cover lines.

If Word has changed or locked the destination during a save, Essay Writer saves the verified output under a separate Recovery filename and shows both paths. The live resume point follows the file actually saved.

## Diagnostics

Completed documents are scanned automatically. The summary separates **Passed**, **Need Review**, **Failed**, and **Could Not Be Checked**. **Needs Attention** shows warnings and errors first with a suggested action. Expand **Document Properties**, **Package and XML**, **Text and Links**, or **APA Formatting** for details.

- **Select DOCX** chooses a saved document.
- **Run Full Diagnostics** scans the selected document.
- **Refresh** scans the file again after changes.
- **Open in Word** opens the selected document for review.
- **Export Report** writes a separate plain-text report.

Scans read the DOCX as saved. When the original source is unavailable, text comparison is **Not Checked**. The package section lists custom XML by location and identifies known records such as Word bibliography data. **Recorded dates** calls attention to a creation date that matches a known template default, including December 23, 2013. Stored names, application labels, revision counts, and editing time describe file properties. Establishing authorship takes other evidence. The Windows **Office Experiment** runs for a selected duration with a Word document (.docx) or PowerPoint presentation (.pptx) and reports the editing minutes recorded before and after.

## Verification and limitations

Run `py tests/test_tables.py` for automated checks of DOCX generation, formatting, table and link handling, and recovery. The standard run uses test doubles for live Word operations. Use `py tests/test_tables.py --word` on a Windows desktop with Word installed to include the native automation checks.

Desktop Word and the Windows launcher still need testing. Live entry uses Word automation. Word on Windows and its version history providers control their own interactive and save behavior.

## Windows test sample

Use **Layout and link test** as the title, **Sample Author** as the author, and **Arial, 11 pt** with page numbers. Paste the sample below. For the manual typing comparison, apply the same heading and emphasis styles in Word and use the same text and hyperlink target.

```text
## A heading
Élodie measured α and β — twice (Lee, 2024). “It’s repeatable,” she wrote.
The **bold phrase** and *italic phrase* should retain their formatting.
The result is listed at https://example.com/results?lang=fr&sample=2.

## References
Lee, A. (2024). Sample reference entry. https://example.com/references
```

## Tasks

- [ ] On macOS, preview and save a paper with `O'Neil (2026B)` and `(O'Neil, 2026a)`. Check both dates and the author's apostrophe after replacing the reference list in Part 2.

- [ ] Investigate the native Word body alignment check after a centered heading and table. The original regression test also reads an unspecified alignment instead of explicit left alignment on this Windows host.

- [ ] On a Windows desktop with PowerPoint, run Office Experiment against a disposable .pptx for five minutes. Check the before-and-after editing minutes, repeat with Stop and save, and reopen the deck to check its slides and speaker notes.

- [ ] In desktop Word, check Part 2 pagination during typing, pause and resume progress, a coffee break, reopening a later sitting, and final bibliography replacement when the first citation shares a paragraph with the heading.

- [ ] In desktop Word, extend a finished paper from the Essay box and from a DOCX. Check prose placement before References, complete list replacement before an appendix, a paper ending in a table, Stop during entry, in-place saving with the original creation date, and Recovery output on a conflict.

- [ ] With **Include title page** off, verify that Start, resumed sittings, Preview and Save Complete show a single title on page one in desktop Word. Check the date prompt and both checkboxes on Windows and macOS. Re-enable the title page and verify the standard cover returns.

- [ ] On desktop Word, import Scenario 3.docx and check Start, two successive sittings, and native Save Complete. Compare the four flush-left labels, half-inch body and reference indents, double spacing with 8 pt after, blank paragraphs around References, seven links, cover, repeated title, and page numbers.

- [ ] On macOS, extract the existing Mac ZIP in Finder and verify all four files land together in the Mac folder. The ZIP member names contain Windows backslashes. Keep this item open until extraction is tested on macOS.
- [ ] On a real Mac, check first installation, repeat launch, title-page prompt, DOCX export, preview and Diagnostics. See [Mac maintainer checks](Mac/CONTEXT.md).

- [ ] Run the layout round trip with `Undue Influence in Batmans Will.docx` on desktop Word. Verify the centered References label and three entries, with no collapse arrow or forced break. Repeat Start, Draft in Sittings, and Save Complete with a blank line, explicit page break, and a real outline heading.
- [ ] Close Word during sitting 2 and check that Stop and Close respond and the last verified draft reopens at the saved position.

- [ ] In desktop Word, introduce a clear mistype before halfway and an ambiguous change before References. Check that the clear one is repaired, the ambiguous one pauses with the previous save intact, and no repeated apostrophe dialog appears. Review the Navigation pane for short bold body text.

- [ ] In desktop Word, confirm that body paragraphs after centered headings and tables are left-aligned with a half-inch first-line indent. The offline DOCX check passed.

- [ ] Run `py tests/test_tables.py --word` with desktop Word to check native table creation, page spanning, and interruption while creating a table. Confirm the same Word document and window stay active before, during, and after table entry. Verify that the table saves before the next paragraph, resuming shows it once, and Preview opens a verified copy.

- [ ] Run Diagnostics on the original Common Stock Essay DOCX when available and confirm where the creation-date finding appears.
- [ ] Run the same sample through **Start**, **Draft in sittings**, and **Save complete Word file** in desktop Word. Compare title and author, headings, margins, font, spacing, page numbers, references, and hyperlinks. Reopen each DOCX and check for repair prompts. Confirm Diagnostics shows the current creation date for each new file and that another sitting or a resumed session keeps the original creation date.
- [ ] Exercise **Pause**, **Resume**, **Stop**, and **Save for later** during long documents. Check checkpoint timing near abbreviations, decimals, links, and citations. Edit a queued substitution in the working copy and verify that the previous checkpoint stays intact. Repeat with Track Changes and AutoSave enabled to check that substitutions are skipped.
- [ ] Resume an actual V18 typing session and a V18 sitting draft. Try a document that was edited in Word after the last checkpoint and confirm the warning preserves the user's changes.
- [ ] Compare manual typing with Word automation using the same Word version, template, and settings. Record text accuracy, timing, AutoCorrect behavior, and recovery. Include accented characters, non-English text, academic symbols, quotation marks, tabs, and page and paragraph breaks.
- [ ] Check the Windows launcher and the Diagnostics controls on an existing DOCX. Verify the report export and confirm the scan leaves the input file byte-for-byte intact.
