# Local application state


`APP_DIR` resolves to `%LOCALAPPDATA%\EssayWriterV5` on a normal Windows install. Without `LOCALAPPDATA`, it resolves to `~/.essay_writer/EssayWriterV5`.

| Relative path in `APP_DIR` | Contents |
| --- | --- |
| `preferences.json` | User settings and any title-page values the user chose to remember. |
| `recovery_draft.json` | Saved editor draft. It can contain essay text and the title. |
| `typing_session.json`, `typing_session.pending.json` | Confirmed and pending live recovery records. V19 uses format 2 with the target path, source, settings, progress, and digest. |
| `sitting_sources/<source-sha256>.json` | Original source for reconstructing the sitting plan. |
| `sitting_sessions/<docx-sha256>.json` | Saved draft text and progress after each published sitting. |
| `writing_sessions.jsonl`, `diagnostics.jsonl` | Session events and individual diagnostic results. Inspect these first when a failure is hard to reproduce. |
| `addition_sessions/<docx-sha256>.json` | Part 2 source and next block for the verified paper. |
| `document_locks/` | Files used by local path locks. The open handle owns the lock. |

Recovery files can contain the essay and title-page information. Logs can contain full document paths and diagnostic details. Reproduce bugs with a copy and share only the data the developer needs. Tests should use a temporary application data directory to protect the user's preferences and recovery files.
