---
type: contract
---

<a id="title-pages-and-additions-on-macos"></a>
# Maintain the Mac edition

## Inputs

- Working input: the change brief and `Essay_Writer_V19_Mac.py` when Mac behavior is affected.
- Reference: [Mac user guide](README.md), [Part 2 save contract](../Guide/references/part-two-save.md) and [platform ownership](../Guide/references/source-ownership.md).

## Process

1. Follow the control from the Mac UI. macOS uses the offline writer for exports and additions. Preview opens in the default DOCX app.
2. Use `ESSAY_WRITER_MAC_DATA` for disposable editor state. The default is `~/Library/Application Support/Essay Writer V19`. The launcher manages its private Python environment separately there.
3. For launcher work, run `bash -n Mac/Open_Essay_Writer.command` from the workspace root.

## Outputs

Mac source, launcher or user instructions for the affected workflow.

## Check

Exercise the changed path on the appropriate host and record the result under [verification](../Guide/CONTEXT.md#verify).

## Release and native checks

The four shipped members are [Mac source](Essay_Writer_V19_Mac.py), [launcher](Open_Essay_Writer.command), [requirements](requirements.txt) and [user guide](README.md). Compare them against the [existing archive](../Essay_Writer_V19_Mac.zip). See [release status](../Guide/records/mac-package.md) and [open native checks](../README.md#tasks).
