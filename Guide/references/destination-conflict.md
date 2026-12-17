---
type: reference
---
# Destination conflicts

`commit_document()` reserves an existing Windows destination during digest comparison and publication. A changed or locked destination receives a separate Recovery path. If another writer claims the name during publication, retain the reserved version under a Previous filename. Keep comparison and publication together.

[Verification procedure](../CONTEXT.md#verify)
