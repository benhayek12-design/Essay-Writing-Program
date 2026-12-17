---
type: reference
---
# Document locks

`active_document()` locks the destination across processes. Windows uses `msvcrt` and other platforms use `fcntl`. Start also locks the shared session file. The open handle owns the lock.
