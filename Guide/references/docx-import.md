---
type: reference
---
# Imported paragraph fidelity

Trace `import_docx_text()` and `imported_word_paragraph()` into `parse_blocks()`. Imported records carry alignment, emphasis, outline levels, blank paragraphs, explicit page breaks and link targets. Compare `apply_word_block_style()` with `write_docx_blocks()` when a round trip changes them.

[Regression cases](../../tests/CONTEXT.md#title-page-and-existing-paper-regressions)
