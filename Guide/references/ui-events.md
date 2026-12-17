---
type: reference
---
# Worker updates

Send background results through the Tk event queue. `EssayWriter.poll()` updates widgets on the UI thread. Preserve request tokens for manual diagnostics and reschedule polling after UI errors.

[Windows implementation](../../Essay_Writer_V19.py)
