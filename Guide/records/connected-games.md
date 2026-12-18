# Connected games for Windows

## Request and acceptance example

Phase 1 covers the launcher, shared rules and an empty debug game. Open Games twice through the existing header shortcut. A single window should be available while Word types. Switching away must pause play until Resume. Closing Essay Writer must save and close the child. Killing the child must leave the editor usable.

## Implementation

- [Essay Writer](../../Essay_Writer_V19.py) retains the [Tk worker queue](../references/ui-events.md). The existing 150 ms poll checks child exit. Root destruction signals shutdown, including deferred exit after writing. Live and resumed writing, additions, sittings, preview, the Word experiment, Diagnostics opening in Word and instant export report activity. Instant export still runs synchronously on the Tk thread.
- [Parent controller](../../extras/game_menu.py) launches a child through the current interpreter. The [Windows channel](../../extras/games/channel.py) carries only open, Word activity and window activation flags. The child checks them on its own Tk thread. Python startup skips site hooks and external Python paths because pywin32 otherwise preloads bootstrap modules.
- [Launcher](../../extras/games/launcher.py), [registry](../../extras/games/registry.py), [common controls](../../extras/games/base_game.py) and [empty game](../../extras/games/test_game/game.py) support one active game. Set `debug` to `true` in [settings.json](../../extras/games/settings.json) and reopen Games for the empty game. The default is hidden. New game folders expose a Game class in game.py.
- [Save manager](../../extras/games/shared/save_manager.py), [wallet](../../extras/games/shared/wallet.py) and [inventory](../../extras/games/shared/inventory.py) use version 1 of save.json and one save.backup.json in `%LOCALAPPDATA%\EssayWriterGames`. A session.lock file protects the save from a second writer. Temporary files are flushed and replaced within the same directory. A missing or invalid primary falls back to the backup. An unusable pair produces a fresh start with a warning.
- Source distribution still includes the extras directory. A future PyInstaller build needs a separate child entry point or early dispatch before importing Essay Writer. A frozen sys.executable starts the bundled program. Include settings.json as data and collect dynamically loaded game packages.

## Verification

Windows desktop, Python 3.15.2, python-docx 1.2.0, pywin32 and desktop Word, December 18, 2026. Each benchmark child used a new temporary LOCALAPPDATA directory and disposable document. No game was open. `python -B tests/games/measure_performance.py` ran three times per revision in fresh processes. Startup covers process launch through the first Tk update, with the date dialog skipped. Both five-second samples measure Essay Writer process CPU time as a percentage of one logical CPU and average working set in MiB. The harness pumps Tk every 20 ms. The active sample starts at the first successful Word text insertion and the harness stops typing after the sample. Word's own process is excluded.

| Revision and trial | Startup ms | Idle CPU % | Idle MiB | Typing CPU % | Typing MiB |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original 1 | 3095.3 | 2.423 | 52.35 | 2.441 | 58.60 |
| Original 2 | 2847.6 | 2.130 | 52.45 | 1.812 | 58.51 |
| Original 3 | 2892.4 | 1.817 | 52.25 | 3.878 | 58.97 |
| Original mean | 2945.114 | 2.123 | 52.348 | 2.711 | 58.697 |
| Phase 1 trial 1 | 1790.7 | 1.504 | 52.35 | 3.297 | 59.09 |
| Phase 1 trial 2 | 2724.8 | 0.622 | 52.47 | 2.999 | 58.68 |
| Phase 1 trial 3 | 1585.5 | 0.598 | 52.25 | 1.784 | 59.01 |
| Phase 1 mean | 2033.689 | 0.908 | 52.357 | 2.693 | 58.925 |

The increases of 0.009 MiB idle and 0.228 MiB typing fall within the observed spread. The benchmark checks for unloaded game modules at startup. With the games closed, the main changes are a shutdown binding, activity flags and a conditional in the existing poll. Three trials cannot establish a speedup or attribute small working-set changes to one cause.

The focused unittest run passed all 29 checks with zero skips. It covered [header behavior](../../tests/test_games.py), [desktop launcher](../../tests/games/test_launcher.py), [activity signals](../../tests/games/test_activity.py), [wallet](../../tests/games/test_wallet.py), [inventory](../../tests/games/test_inventory.py), [save recovery](../../tests/games/test_save_manager.py), the five PowerPoint regressions and two existing poll regressions. Reproduce with a fresh temporary LOCALAPPDATA and these commands from the workspace root, using the same Python installation.

```powershell
$env:LOCALAPPDATA = Join-Path ([System.IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
python -B -m unittest discover -s tests/games -v
python -B tests/test_games.py -v
python -B tests/test_powerpoint_experiment.py -v
python -B tests/test_tables.py WordTableTests.test_part_two_progress_displays_sitting_and_local_estimate WordTableTests.test_sitting_done_accepts_a_path_and_keeps_polling -v
```

The first child probe detected pywin32_bootstrap and pywin32_system32. The final probe loaded the debug game and found no Essay Writer, pywin32 or docx modules and no console. A separate pyw.exe -3.15 launch used pythonw.exe, started the production child and saved on shutdown. The crash test forcibly stopped an actual child, edited text in the surviving Tk application and reopened Games. Focus transfer between Tk windows and hiding the game paused play. The activity unit tests used doubles.

During a combined desktop check, Word typed in the background. Windows declined a request to bring the disposable document forward. Both Python processes could report Tk focus while another window was in front. The launcher now compares its own window handle to the Windows foreground handle and checks again before each scheduled game update. The final in-memory test harness used the real Start path and launched the debug game during live typing. With the game in the background, it paused before its first scheduled update, Word continued inserting text, and root destruction saved and closed the child. The full regression suite and a direct foreground handoff from the game to Word remain for Phase 5.

## Phase 1 launcher repair

The three tracked integration files had returned to their original versions while the new games package remained on disk. The cause is unknown. Restored the controller, Word activity reporting, exit handling and shortcut tests. The [desktop test](../../tests/games/test_launcher.py) now sends clicks to the actual header widgets, checks window reuse, terminates the child and reopens it through the same shortcut.

Reran the focused suite above on Windows with isolated storage. All 29 passed with zero skips. The desktop crash and relaunch test also passed separately under the default pyw.exe, which selected Python 3.15 pythonw.exe with no console. The [recovery patch](phase-1-launcher.patch) covers only the three tracked integration files for the original revision ee7039f. It requires the extras/games package. Both git apply --check --cached against the original index and git apply --check --reverse against the repaired working files passed.
