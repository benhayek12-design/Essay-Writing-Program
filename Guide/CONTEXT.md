# Essay Writer maintenance guide

Scope, implementation, verification, and release are steps in one change. They share this guide so a maintainer can follow a change without creating a folder or a document for each step.

## Change

1. Start with the request, the affected edition, and one example of the expected result. For a document issue, identify the paragraph, reference, table, or property that demonstrates it.
2. Find the [owning source](references/source-ownership.md) and the relevant [feature rule](references/CONTEXT.md). Trace the example from its normal entry point through to the saved file or visible result.
3. Edit the owning source or guide. Update the rule in its existing file when behavior changes. The [Windows guide](../README.md) and [Mac guide](../Mac/README.md) describe the workflows users see.

If a change needs a written plan or handoff, copy the [change record template](change-template.md) into [records](records/CONTEXT.md). Carry the example and results in the same record.

## Verify

Use the acceptance example and the [test procedure](../tests/CONTEXT.md) to select checks. Use disposable documents and isolated app storage. Record the host, command, outcome, and skips. Track outstanding desktop checks in [README Tasks](../README.md#tasks).

After editing documentation, run `py -I Guide/_tools/links.py` from the workspace root. Follow changed section links to confirm they reach the intended heading.

## Release

When packaging is requested, start from a verified change and the [Windows sharing instructions](../README.md#share-a-copy) or the [Mac manifest](../Mac/CONTEXT.md#release-and-native-checks). Preserve launcher paths and line endings. Exclude local settings, drafts, recovery files, logs, backups, and virtual environments.

Check archive integrity, compile the packaged source, and compare each member's path and bytes with the verified files. Record the result and add completed user-visible changes to the [release history](updates%20to%20app..txt).
