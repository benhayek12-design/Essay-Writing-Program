# Connected games for Windows

## Request and acceptance example

Phase 1 covers the launcher, shared rules and an empty debug game. Open Games twice through the existing header shortcut. A single window should be available while Word types. Switching away must pause play until Resume. Closing Essay Writer must save and close the child. Killing the child must leave the editor usable.

## Implementation

- [Essay Writer](../../Essay_Writer_V19.py) retains the [Tk worker queue](../references/ui-events.md). The existing 150 ms poll checks child exit. Root destruction signals shutdown, including deferred exit after writing. Live and resumed writing, additions, sittings, preview, the Word experiment, Diagnostics opening in Word and instant export report activity. Instant export still runs synchronously on the Tk thread.
- [Parent controller](../../extras/game_menu.py) launches a child through the current interpreter. The [Windows channel](../../extras/games/channel.py) carries only open, Word activity and window activation flags. The child checks them on its own Tk thread. Python startup skips site hooks and external Python paths because pywin32 otherwise preloads bootstrap modules.
- The [launcher](../../extras/games/launcher.py), [registry](../../extras/games/registry.py) and [common controls](../../extras/games/base_game.py) support one active game. The empty game used during Phase 1 was retired in Phase 5. New game folders expose a Game class in game.py.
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

## Phase 2 · Pixel Studio

The user confirmed the Phase 1 focus pause and shutdown checks. Pixel Studio runs in the existing Windows child process. The Windows entry point, process controller, CMD launcher and Mac edition are unchanged from the start of this phase.

### Drawing and rewards

Select Pixel Studio, choose a project, read its rules and click Start. First Beacon accepts one 32-cell row of Ink and 20 Sun cells in the next row. Submitting it pays 40 coins once and 10 coins on each later completion. Each paid submission saves a finished drawing and clears the canvas and history. Free draw keeps the canvas after Save artwork. Projects share one draft. Leaving or closing saves that draft without submitting it.

- [Canvas edits](../../extras/games/pixel_studio/canvas_model.py) group a drag into one step, interpolate the sampled points and fill only horizontally or vertically connected cells. Undo and redo each hold up to 50 edits in memory. [Tk controls](../../extras/games/pixel_studio/game.py) update only affected rectangles and use no gameplay timer.
- [Project selection](../../extras/games/pixel_studio/projects.py) and scoring share the [commission rules](../../extras/games/pixel_studio/commissions.py). Coverage counts occupied cells out of 1,024, using inclusive bounds. Colors exclude empty cells. The outer edge is the one-cell perimeter. The other zones split the canvas into equal halves.
- In [settings.json](../../extras/games/settings.json), edit `pixel_studio.rewards` by commission key. The rates `first_percent` and `repeat_percent` are 100 and 25 percent of the base reward. Fractions round down to whole coins. The supplied amounts are multiples of four. Close and reopen Games to reload settings.
- [Studio](../../extras/games/pixel_studio/studio.py) publishes a JSON file and [512 × 512 RGBA PNG](../../extras/games/pixel_studio/png_export.py) with matching IDs in `%LOCALAPPDATA%\EssayWriterGames\drawings\`. Drawings folder opens this directory. Each cell in the 32 × 32 grid becomes a solid 16 × 16 block. The shared save stores finished pixels for the future gallery, completion counts, current project and unfinished draft. The [package validator](../../extras/games/pixel_studio/__init__.py) lets the shared save manager recover a bad draft or invalid completion counts from backup.

### Phase 2 idle measurements

Windows desktop, Python 3.15.2, December 18, 2026. The [benchmark](../../tests/games/measure_performance.py) retained the Phase 1 sampling method. Use `python -B tests/games/measure_performance.py --idle-only` for three five-second trials and `--long-idle` for three thirty-second trials. Each launch used a fresh temporary settings directory. Both modes verify that the game controller and game modules remain unloaded. No Word task ran in these trials.

| Revision | Seconds per trial | CPU % of one logical core, trials 1–3 | Mean CPU % | Working set MiB, trials 1–3 | Mean MiB |
| --- | ---: | --- | ---: | --- | ---: |
| Phase 1 historical | 5 | 1.504, 0.622, 0.598 | 0.908 | 52.35, 52.47, 52.25 | 52.357 |
| Before Pixel Studio, 2efb377 | 5 | 1.801, 0.936, 2.694 | 1.810 | 52.34, 52.28, 52.36 | 52.327 |
| Phase 2 | 5 | 0.602, 0.903, 3.003 | 1.503 | 52.04, 52.20, 52.31 | 52.183 |
| Phase 1 rerun, c76835e | 30 | 1.762, 1.870, 1.709 | 1.780 | 52.09, 52.30, 52.38 | 52.255 |
| Phase 2 | 30 | 1.817, 1.505, 1.509 | 1.610 | 52.15, 52.25, 52.03 | 52.144 |

One short Phase 2 CPU trial exceeded the historical maximum. To check this, the same long benchmark also ran against a temporary copy of the original app from `git show c76835e:Essay_Writer_V19.py`. That revision itself exceeded the historical maximum in all three longer trials. Phase 2 had lower average CPU and working set in both current comparisons. The historical CPU range is not a reliable bound for individual runs. No specific cause for the spike was established.

### Phase 2 checks

The focused suite listed under Verification passed all 50 tests with zero skips on Windows. It included 21 new [rules and file checks](../../tests/games/test_pixel_studio.py) and [Tk checks](../../tests/games/test_pixel_ui.py). Each of 15 commissions was tested at its rule boundaries and completed three times across reloads. Tests also covered undo and redo limits, changed-cell rendering, transparency, all PNG blocks and checksums, recovery after failed saves, and resuming an unfinished drawing. The windowless child probe opened Pixel Studio without loading Essay Writer, pywin32 or python-docx. Inspected the project chooser and drawing screen on a 1152 × 720 desktop. Full document regression and native Word checks remain scheduled for Phase 5.

To run only Pixel Studio without site packages, use `python -B -S -m unittest discover -s tests/games -p "test_pixel*.py" -v` on a Windows desktop.

## Phase 3 · Deep Catch

The Phase 2 push to GitHub main was verified at 48d17c7 before this phase began. The Windows entry point, Word workers, shared wallet and Mac edition are unchanged.

### Playing and balancing

From [Deep Catch](../../extras/games/deep_catch/game.py), click Start, pick Dock, Reef or Deep water, then Cast line. Hold Space to raise tension and release to lower it. Only time in the green zone advances the reel. At 0% the fish escapes and at 100% the line snaps. A short grace period allows a reaction to the bite. Select any [collection](../../extras/games/deep_catch/logbook.py) row for habitat, hours, size and price.

- [Fishing rules](../../extras/games/deep_catch/fishing.py) advance by active monotonic time. Dawn is 06:00 and dusk is 18:00. Day and night last five minutes each. Focus loss clears the Space input, cancels the game callback and requires manual Resume. Restart discards an active line but preserves a landed catch and past progress.
- [Species selection](../../extras/games/deep_catch/fish_data.py) first rolls one of 100 slots at the selected location and then chooses uniformly among fish of that rarity active at the instant of the bite. The dock has no legendary slot. Reef and deep water have 2% and 3% legendary chances respectively. Adjust `deep_catch.fish`, `rarity_percent`, `difficulty`, `safe_tension`, the bite times, pull rates, tug period and day length in [settings.json](../../extras/games/settings.json). Each location must total 100 and each nonzero tier must have an eligible fish by day and by night.
- [Catch records](../../extras/games/deep_catch/collection.py) count each landing once, including its largest size in cm. The game saves on landing and again after Keep or Sell. The undecided catch is separate from shared inventory. Keep adds one unique fish and Sell consumes that fish through the shared wallet. [State validation](../../extras/games/deep_catch/__init__.py) covers time, location, log and in-progress rounds.

### Ten-minute estimate

`python -B -S tests/games/estimate_fishing.py` ran the [balance simulation](../../tests/games/estimate_fishing.py) with 300 seeded ten-minute sessions per location per scenario, starting at dawn. The simulated player checks tension every 0.2 seconds and holds below the midpoint. A missed bite receives no input. The player allows two seconds after each outcome and sells all landed fish. Kept fish earn no immediate coins.

| Location | Mean sold with 20% missed bites | Mean coins with 20% missed bites | Mean coins with no missed bites |
| --- | ---: | ---: | ---: |
| Dock | 40.02 | 830.30 | 991.69 |
| Reef | 39.65 | 975.47 | 1,167.94 |
| Deep water | 39.40 | 1,072.22 | 1,281.54 |
| Equal mix of locations | 39.69 | 959.33 | 1,147.06 |

These estimates are about 70% and 83% of the 1,376 coins paid for all 15 first-time Pixel Studio commissions. They are based on simulated play, with no assumed completion time for Pixel Studio.

### Phase 3 verification

Windows desktop, Python 3.15, December 18, 2026. The focused commands listed under Verification passed 70 checks, zero skips. The [15 rule tests](../../tests/games/test_deep_catch.py) also passed with site packages disabled. They cover every rarity slot, all species and size limits, day and night transitions, tension failure and recovery, keeping, selling, record sizes, reloads and damaged saves. [Five Tk tests](../../tests/games/test_fishing_ui.py) exercise keyboard input, focus loss, pause and resume, frame limits, the collection, locations and settlement. The child probe loaded Deep Catch without Office or essay imports. Inspected day, reef and night catch screens at 1152 × 720. Full document regression and native Word concurrency checks remain for Phase 5.

`python -B tests/games/measure_deep_catch.py` ran [three paired trials](../../tests/games/measure_deep_catch.py) with fresh temporary storage, the real idle Essay Writer Tk window and an animated child casting, reeling and selling. The test driver holds the child active regardless of desktop focus and supplies control input at 200 ms intervals. The production focus checks are separately exercised by tests. Each trial sampled both processes for 30 seconds, with no Word task. CPU uses kernel plus user time as a percentage of one logical core. Memory is the average working set sampled every 250 ms. Frame counts cover active animation time including startup and shutdown margins.

| Trial | Essay CPU % | Essay MiB | Games CPU % | Games MiB | Overall FPS | Reeling FPS | Peak FPS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Dock | 1.352 | 53.63 | 12.172 | 37.94 | 15.89 | 21.39 | 29.58 |
| Reef | 1.810 | 53.39 | 14.017 | 37.72 | 15.89 | 21.38 | 29.74 |
| Deep water | 0.830 | 53.44 | 12.246 | 37.93 | 16.18 | 21.41 | 29.74 |
| Mean | 1.331 | 53.49 | 12.812 | 37.86 | 15.99 | 21.39 | — |

The initial always-fast animation used 19.69% of one core in the child. The final [scene](../../extras/games/deep_catch/scene.py) moves distant elements less often and uses at most 12 updates per second between fights and 30 during reeling. Benchmark instrumentation also changed to remove a test-only mock import from the parent. The measurements include driver overhead.

## Phase 4 — Harbor Town

The [town](../../extras/games/harbor_town/game.py) starts with a free fish stand and local customers. Select a building on the [waterfront](../../extras/games/harbor_town/wharf.py) to open it, set prices, hire staff or buy upgrades. The [stock panel](../../extras/games/harbor_town/stock.py) accepts kept catches, published Pixel Studio drawings, basic fish and three [sample prints](../../extras/games/harbor_town/samples.py). A stand or restaurant customer consumes the first queued fish and pays an extra 100% or 150% of its value, respectively. An aquarium fish or gallery picture stays on display until withdrawn.

Moving an item takes its ID and contents out of the available inventory. Withdrawing it restores that same ID. The [save checks](../../extras/games/harbor_town/__init__.py) reject duplicate placements, including duplicates in inventory. Drawing files remain in the drawings folder. A restart asks before clearing only the shift clock and receipts counter. Purchases, coins, exhibits, queue order and partial earnings persist.

The [economy](../../extras/games/harbor_town/economy.py) advances one second per active callback, at least a second apart. It stores no wall-clock timestamp. A delayed callback advances once. Pausing, losing focus, switching games and closing the window stop income. Saving occurs on transactions, every 30 active seconds and when leaving.

### Balance and progression

Edit `harbor_town` in [settings.json](../../extras/games/settings.json) and reopen Games. The `buildings` entries contain purchase costs, starting and allowed prices, demand, capacity, staff and upgrade effects. Keep the stand free and `no_demand_price` above `max_price`. Base traffic plus staff and upgrade bonuses is multiplied by (no-demand price minus current price) divided by (no-demand price minus starting price). Customers decrease at every higher price. The stand and restaurant use `fish_percent` for extra sales. The three `*_income_per_10_min` rates control exhibits. Shop terms are under `basic_fish` and `sample_art_cost`. Fish values in Deep Catch and commission rewards in Pixel Studio are unchanged.

Run `python -B -S tests/games/estimate_town.py` for the [simulation](../../tests/games/estimate_town.py). These are cumulative estimates from zero coins, at default prices with instant menu changes. The mixed route cycles through two minutes each of Harbor Town, Deep Catch and Pixel Studio. It assumes 959 coins per ten fishing minutes from selling catches and one completed commission per two studio minutes, cycling all 15 briefs. The player opens the gallery, restaurant and aquarium in that order, then buys the cheapest available improvement first. The mixed route hangs originals as space opens. The standalone route buys all three shop prints and stocks the aquarium with basic fish.

| Milestone | Mixed play | Harbor Town alone |
| --- | ---: | ---: |
| Fish stand | Free at start | Free at start |
| Gallery | 24 min | 26 min 40 s |
| Restaurant | 48 min | 59 min 54 s |
| Aquarium | 1 h 13 min 20 s | 1 h 27 min 46 s |
| All buildings, eight staff and eight upgrades | 4 h | 3 h 16 min 45 s including final fish |

Each original earns 120 per ten active town minutes. Each print or aquarium fish earns 20. With 15 originals, five minutes in town earn 900 from the wall. At the assumed pace five minutes of repeat commissions average 57.33 (2.5 commissions at 344 per 15). That gives 957.33 art-related coins per ten minutes, excluding ordinary building receipts. With a fully developed town and six aquarium fish the same split grosses 2,624.33 including ordinary receipts. Only the active game pays.

Harbor Town alone grosses 450 per ten minutes initially, 1,572 on average through the standalone simulation (30,933 in 196.75 minutes), and 3,394 when fully developed with three prints and six aquarium fish. These figures exclude purchase expenses and optional fish sale bonuses. Menu time, changing prices, different purchase order and drawing pace can change actual results.

### Phase 4 verification

Windows desktop, Python 3.15, December 18, 2026. The focused commands under Verification passed 86 tests with zero skips. The ten [town rule checks](../../tests/games/test_harbor_town.py) also passed with site packages disabled. They cover progression on both routes, price effects, affordability, one-time consumption, exhibit payouts, backup recovery, queue order, reloads and offline time. Six [Tk checks](../../tests/games/test_town_ui.py) cover all three games in one session, saved exhibits, pricing, timers, pause, menu return and restart. The [child probe](../../tests/games/test_launcher.py) loaded all three without importing Essay Writer, pywin32 or python-docx. Inspected the locked building, stand, restaurant and full gallery on a 1152 × 720 desktop. Native Word concurrency and the full regression suite remain for Phase 5.

`python -B tests/games/measure_deep_catch.py --town` runs the [paired benchmark](../../tests/games/measure_deep_catch.py) with the real idle writer and an active fully upgraded town. Each 30-second trial used fresh temporary storage, a full aquarium and a visible gallery with 15 generated drawings and three prints. The driver kept the child active regardless of desktop focus. Each run recorded 30 ticks and 250 coins. CPU is process time as a percentage of one logical core. Memory is average working set sampled every 250 ms.

| Trial | Essay CPU % | Essay MiB | Games CPU % | Games MiB |
| --- | ---: | ---: | ---: | ---: |
| 1 | 1.249 | 53.26 | 1.093 | 38.81 |
| 2 | 0.725 | 53.20 | 1.191 | 38.80 |
| 3 | 0.672 | 53.16 | 1.034 | 39.12 |
| Mean | 0.882 | 53.21 | 1.106 | 38.91 |

## Pixel Studio update after Phase 4

Blank cells display white and remain `null` in drawing data. Snow and custom white paint store `#FFFFFF` and count for coverage and color rules. The eraser restores `null`. The original 16 swatches retain their RGB values and positions on the left. The right side adds 16 colors. Custom color opens the native Tk picker. As of Part A, drawing can continue immediately after closing the picker.

The bottom row recalls the eight most recently used distinct custom colors. The shared version 1 save stores them and any explicit PNG background choice with Pixel Studio progress. The default in `settings.json` is `pixel_studio.png_background` set to `"white"`. Choose White or Transparent in the studio to override it for future exports. Only empty cells change opacity. Existing drawings and PNGs remain untouched. Debug is off.

### Update verification

Windows desktop, Python 3.15, December 18, 2026. The following focused command passed 33 tests with zero skips, including all 15 commission briefs, the legacy palette, erasing and filling, both PNG modes, custom color history, the isolated child and the gallery.

```text
python -B -S -m unittest tests.games.test_pixel_studio tests.games.test_pixel_ui tests.games.test_launcher.DesktopTests.test_child_modules_console_and_shutdown tests.games.test_town_ui.TownWindowTests.test_play_all_three_through_one_menu_and_reload tests.games.test_harbor_town.TownTests.test_published_pixels_one_owner_and_more_income_per_original
```

A separate compatibility check created a disposable save using commit `850e16b`, then loaded and saved it with the new preferences. All 16 RGB values and all 1,024 cells in both the drawing and draft matched. The original PNG and drawing JSON matched byte for byte. Inspected free draw and Pocket Shell on a 1152 × 720 desktop. Tested native picker OK and Cancel, and verified a simulated parent shutdown with the picker open preserved the draft. Phase 5 remains pending.

## Part A · Deep Catch atmosphere and sound

The [fishing simulation](../../extras/games/deep_catch/fishing.py) supplies the pull and tension for the [rod, float and fish shadow](../../extras/games/deep_catch/tackle.py). Click the water to aim or use Cast line for a normal cast. A jumping fish marks a gold ring for seven seconds. Click its spot for a 75% chance of a bite in 0.9–2 seconds. Ordinary bites take 3–7 seconds. The catch card shows the species, size and value. A first catch or a strictly larger one earns the record label. A tie keeps the old record.

In [settings.json](../../extras/games/settings.json), `deep_catch.weather_cycle` divides the 600-second day into eight 75-second periods. The [sky, weather and passing boat](../../extras/games/deep_catch/conditions.py) follow the active clock. The [bite calculation](../../extras/games/deep_catch/fish_data.py) applies `weather_rarity_delta` in percentage points at the instant of the bite. Keep each row's sum at zero and every adjusted chance nonnegative. Rain raises uncommon and rare chances by four and three points. Wind and fog favor common fish. Clear weather uses the original percentages. The location and hour still restrict eligible fish. Adjust `jump` for the gold ring, `animation` for visual timings and `sound` for cue lengths and intervals. Fish values and commission rewards are unchanged.

The [sound player](../../extras/games/shared/sound.py) starts muted and saves the choice in shared preferences. It generates five short WAVs on demand in a temporary folder and uses asynchronous Windows playback. Pausing stops sound. Device or file errors silence playback. The [launcher](../../extras/games/launcher.py) respects each game's focus policy. Pixel Studio retains manual Pause and stays active on focus changes. Deep Catch and Harbor Town still require Resume after losing focus.

### Part A verification

Windows desktop, Python 3.15, December 18, 2026. The focused commands under Verification passed 109 tests with zero skips. The [sound checks](../../tests/games/test_sound.py) and [fishing rules](../../tests/games/test_deep_catch.py) also passed 25 tests under `python -B -S -m unittest tests.games.test_sound tests.games.test_deep_catch`. Checks included every weather bucket, jump expiry and odds, matching tug and tension, record ties, both mute settings, WAV content, device and storage failure, and [Tk effects and controls](../../tests/games/test_fishing_ui.py). Inspected clear dawn, a windy reef, fog at sea and night rain on the dock. Native picker OK and Cancel allowed immediate drawing. The Windows API accepted an asynchronous silent WAV. Audible quality was not evaluated.

`python -B -S tests/games/estimate_fishing.py` projected 959.76 coins per ten minutes with ordinary casts, an equal location mix and 20% misses. Aiming at jumps can shorten the wait.

`python -B tests/games/measure_deep_catch.py --storm` ran three paired 30-second trials with a real idle Essay Writer and the separate games process on the rainy dock at night. Each trial began at 325 game seconds and the driver checked night rain throughout. The driver maintained focus, cast, reeled and sold with default mute and temporary storage. The storm benchmark uses Deep Catch's rain condition. CPU is a percentage of one logical core. Memory is mean working set sampled every 250 ms.

| Trial | Essay CPU % | Essay MiB | Games CPU % | Games MiB | Peak ambient FPS |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 1.402 | 53.35 | 13.813 | 38.59 | 5.93 |
| 2 | 0.728 | 53.24 | 14.088 | 38.28 | 5.97 |
| 3 | 1.345 | 53.28 | 14.483 | 38.18 | 5.93 |
| Mean | 1.158 | 53.29 | 14.128 | 38.35 | — |

The first three runs averaged 18.558% for Games. The final version updates the meter with the scene, reduces the number of moving objects, and targets six ambient, twelve fight and four distant scenery updates per second. The simulation still samples reeling up to 30 times per second. No Word task ran during measurements. Harbor Town's Part B changes and Phase 5 remain pending.

## Harbor map, coastal theme and Deep Catch progression

The [harbor map](../../extras/games/harbor_map.py) opens games through the existing registry. Select the pier, studio or town, or tab to a sign and press Enter. The [games theme](../../extras/games/shared/theme.py) draws controls in the child process. Each game shares the map button, coin total and mute preference. The default fade is 180 ms and the coin bounce is 280 ms. These are adjustable under `interface` in [settings.json](../../extras/games/settings.json). The main application, launcher bridge and Mac edition are unchanged.

Choose **Bait & rods** between casts. Buy bait once, then equip or remove it for free. The [shop](../../extras/games/deep_catch/outfitters.py) shows the resulting rarity odds in the current waters and weather. **Legendary hunt** cycles through the two clues in the collection. Open **Journal** to reread the ten notes in order. Shopping and reading pause fishing. Use Start or Resume to return.

- Under `deep_catch.bait`, each item's `points` moves that many percentage points from `donor` to `target` when the target lives there. The four baits favor common, uncommon, rare and legendary fish respectively.
- Under `deep_catch.rod`, the three permanent upgrades cost 1,400 coins together. The braided line saves one snap per cast. The drag reduces tension rise by 20% and the reel reduces required time in the green zone by 25%.
- Under `deep_catch.treasure`, a landed fish can bring one additional find. The default chances are 5% for a bottle, 2% for a chest and 3% for a boot. Each of the first ten bottles unlocks another note. The [tackle box](../../extras/games/deep_catch/tackle_box.py) awards coins once on landing and preserves the pending fish for Keep or Sell.
- Under `deep_catch.daily`, each task specifies weather at landing, required catches and a one-time reward. Tasks rotate at 06:00 on the ten-minute game clock. Pauses and time outside the game do not advance the challenge.
- Under `deep_catch.animation`, the targets are 12 ambient and 24 fight frames per second. The single game timer compensates for Windows timer jitter. The existing upper bounds on individual frame rates remain 15 and 30 respectively. Faster timer resolution is requested only during active fishing and released on pause or exit.

### Verification of the harbor map and tackle

Windows desktop, Python 3.15, December 18, 2026. The focused commands under Verification passed 121 checks with no skips in isolated storage. [Tackle tests](../../tests/games/test_tackle_box.py) enumerate every bait across locations, weather, time periods and all 100 rarity rolls. They cover buying all gear from zero, landing both legends, finding each treasure and all ten notes, daily reset, pending catches and legacy progress. [Map tests](../../tests/games/test_harbor_map.py) exercise the landmarks, button states, shared controls, timing, journal and device coordinates. [Launcher tests](../../tests/games/test_launcher.py) compare the editor's window dimensions, title, theme, colors, fonts and top-level widget classes before launch, while Games is open and after a forced child crash.

A separate temporary save made with the game sources from `55c9d82` retained every existing field after opening all three models and saving with this revision. Only the new tackle data was added. This covered the wallet, sound setting, artwork, draft, inventory, aquarium, staff, upgrades, log and a pending fish. The simulated 150% and 200% Tk checks covered screen sizes, button labels and selecting art in the gallery. The physical display was 1152 × 720 at 96 DPI. No physical high-DPI display or live Word task was tested for this update.

[Harbor map](harbor-screens/map.png) · [Pixel Studio](harbor-screens/studio.png) · [Deep Catch](harbor-screens/fishing.png) · [Pier outfitters](harbor-screens/outfitters.png) · [Harbor Town](harbor-screens/town.png). Captures use temporary sample progress and a drawing created for this check.

`python -B -S tests/games/estimate_fishing.py` simulated 300 ten-minute sessions per location and rod setup. Each session starts at dawn, uses standard casts without purchased bait or jump targeting, misses 20% of attempts on average and allows two seconds between attempts. The amounts include sales, salvage and the first daily challenge. The one-time rod purchases occur before measurement.

| Rod | Dock | Reef | Deep water | Equal mix, coins per 10 minutes |
| --- | ---: | ---: | ---: | ---: |
| Standard | 986.25 | 1,128.87 | 1,228.93 | 1,114.68 |
| All three upgrades | 1,058.85 | 1,219.32 | 1,327.78 | 1,201.98 |

`python -B tests/games/measure_deep_catch.py --storm` ran three paired 30-second trials. The main program was idle while a separate muted games process repeatedly cast, reeled and sold on the dock in night rain. The driver maintained focus and checked conditions throughout. CPU is a percentage of one logical core. Memory is mean working set sampled every 250 ms.

| Trial | Essay CPU % | Essay MiB | Games CPU % | Games MiB | Ambient FPS | Fight FPS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 1.293 | 53.44 | 19.552 | 39.81 | 11.98 | 23.92 |
| 2 | 0.827 | 53.44 | 21.391 | 39.49 | 11.95 | 23.93 |
| 3 | 0.934 | 53.46 | 21.794 | 39.78 | 11.91 | 23.91 |
| Mean | 1.018 | 53.44 | 20.912 | 39.69 | 11.95 | 23.92 |

The higher animation rates increased average games CPU use from 14.13% to 20.91% of one core in this workload, within the new 25% budget. Harbor Town received the shared interface and display scaling changes only. Its Part B gameplay and Phase 5 remain pending.

## Phase 5 · Windows release verification

The [games guide](../../extras/games/README.md) covers the header shortcut, controls, shared save, backup and [balance settings](../../extras/games/settings.json). The three games run one at a time in a separate, muted-by-default process. Pixel Studio stays available on focus loss. Deep Catch and Harbor Town pause and require Resume. No Word automation lives in the games package. The main Windows source, parent controller and Mac edition remain unchanged in Phase 5.

The final release includes the harbor map, fishing weather and equipment, town events, staff, decorations, order board, ledger, daily drawing prompts, stamps, frames, exhibitions, the shared collection and 30 achievements. The empty Phase 1 game and debug registration have been removed. The launcher tests now exercise a real fishing session. `debug` is false. No sample saves ship with the games. Test storage was disposable.

### Progression and player XP

`python -B -S tests/games/estimate_town.py` models ten seeds per route. The mixed route rotates through two-minute sessions in town, fishing and drawing. It uses 1,056 coins per ten minutes of standard fishing, deducts fish reserved for orders, completes a commission per drawing session and hangs originals as space permits. The model uses 120 coins per original per ten active town minutes, without optional frames or shows. Completion includes four venues, eight staff, eight upgrades and four decorations. These are estimates, not timed human play.

The first rerun averaged 252.00 minutes mixed and 265.01 minutes town-only. The mixed average exceeded the four-hour target's ten-minute tolerance. Lowering only the aquarium from 6,000 to 4,500 coins gave the following means. Mixed play finished first in all ten pairs.

| Milestone | Mixed minutes | Town-only minutes |
| --- | ---: | ---: |
| Free stand | 0 | 0 |
| Gallery | 48.00 | 57.14 |
| Restaurant | 85.63 | 121.55 |
| Aquarium | 117.81 | 157.36 |
| Complete | 242.70 | 253.09 |

The [player rules](../../extras/games/shared/player.py) award 10 XP per original, catch, town investment or delivery. Level 1 starts at zero. Each step from level `n` costs `round(100 × 1.15 ** (n − 1))` XP. Each cost is rounded independently before summing. The cap is level 50. The saved total and credited actions remain unchanged when recalculating the level and progress bar. A temporary save built with Part D commit `67d2122` retained all fields after two reloads. Its 520 XP mapped from level 6 to level 5. Entering town after a day elapsed in fishing moved the complete prior ledger into history without earning coins.

The [standard fishing simulation](../../tests/games/estimate_fishing.py) averaged 38.983 catches and 1,056.39 coins in ten minutes across 100 seeds in each of three locations. At 20 minutes per game per hour, 77.97 catches, ten originals and 12.93 completed orders per hour yield about 1,009 XP per hour. The order rate is the mean of deliveries per elapsed hour in the ten mixed runs. This steady-rate projection omits one-time investment XP, assumes continued play at that pace and excludes pauses. The cap takes considerably longer than the town unlocks.

| Player level | Cumulative XP | Estimated mixed play |
| --- | ---: | ---: |
| 10 | 1,678 | 1 h 40 min |
| 25 | 18,417 | 18 h 15 min |
| 50 | 627,541 | 622 h |

### Final regressions

Windows, December 19, 2026, Python 3.15.2 and desktop Microsoft Word 16.0. Each test process received a temporary `LOCALAPPDATA` before importing Essay Writer. All generated documents, saves and benchmark fixtures were temporary. Commands ran from the project root with the installed Python interpreter.

| Command | Passed | Skipped |
| --- | ---: | ---: |
| `python -B tests/test_tables.py --word -v` | 58 | 1 initially |
| `python -B -m unittest discover -s tests -p test_powerpoint_experiment.py -v` | 5 | 0 |
| `python -B tests/test_games.py -v` | 2 | 0 |
| `python -B -m unittest discover -s tests/games` | 138 | 0 |
| `python -B tests/test_tables.py --word WordTableTests.test_batman_source_when_supplied -v` | 1 | 0 |
| Unique tests after the fixture run | 204 | 0 outstanding |

All seven native Word checks ran. The first run lacked the optional fixture path. A local copy with a shorter filename matched the topic and the centered References label with three entries. The final standalone check used `ESSAY_WRITER_BATMAN_DOCX` pointing to a temporary copy. It verified the label, absence of an outline heading and forced page break, and three entries. The input and its copy remained byte-identical. The PowerPoint suite uses test doubles and disposable packages.

Two checks needed correction during verification.

- When Word omitted the default left alignment from both paragraph and style XML, the layout test read a missing value. Reopening the actual file in Word showed alignment 0 and a 36-point first line indent after both headings and the table. The test now checks the reopened Word paragraphs as well as the stored styles. The document writer is unchanged.
- Under load, the fishing test pumped the event loop after resuming, so the waiting clock advanced by a legitimate frame. The test now reloads the disk save, checks the waiting state before starting and again before the first scheduled frame, and verifies that exactly one timer starts.

A clean-interpreter import observer saw no attempt to load game modules at startup or after the first three header clicks. The last click loaded only `extras.game_menu`, `extras.games` and `extras.games.channel` in the parent. The separate windowless child probe opened all three games and checked for forbidden Word and document modules.

### Live Word checks

An isolated Tk driver used Essay Writer's Start command. For game runs it clicked the four header letters and selected a game in the separate process. The same four-paragraph essay (137 words including the title, with bold and italic text) went through Essay Writer's Start worker and a fresh desktop Word instance each time. The driver supplied a disposable path, skipped the interactive date prompt and countdown, and set letter delays, corrections and breaks to zero. All 762 native insertions and the midpoint and completion saves ran. The driver suppressed the final Windows shell reopen to keep test documents out of the user's Word session.

Each completed DOCX passed the writer's text, metadata and link checks. The comparison used paragraph text, paragraph styles, alignment, indentation, spacing, run formatting, headers, page dimensions and margins. It excluded package timestamps and other variable file metadata. Each normal run displayed Word activity. The automatic focus pause remained enabled. Essay Writer's ordinary close handler ended each child with exit code zero. Decoded on-disk saves matched the child's final state, including the stamped draft, Reef location and adjusted fish stand price respectively.

| Run | Result |
| --- | --- |
| Games closed | Complete control document |
| Pixel Studio | Matched control. Native instant export also passed. The synchronous export kept the main interface busy for 14.73 seconds. |
| Deep Catch | Matched control |
| Harbor Town | Matched control |
| Forced crash | Terminated the isolated Deep Catch child after insertion 50. The existing poll noticed the crash while Word was still writing. The next 712 insertions completed and the saved essay matched the control. |

### Final performance

`python -B tests/games/measure_performance.py --matrix` ran three fresh processes per configuration. Each used a new temporary app directory and a disposable document. Startup measures process creation through the first Tk update, before any game opens, with the interactive date prompt skipped. Each run checks that game imports are absent at startup. Differences in startup across configurations reflect separate launches.

The original row uses the historical three-run mean under Verification. Each cell after startup pairs CPU as a percent of one logical core with average working set in MiB. Samples last five seconds each, with memory taken about every 250 ms. The Word sample starts at the first successful native insertion and requires sustained typing. Word's own process is excluded. The editor was idle or typing while the separate, muted game process stayed active. The benchmark driver bypasses focus pause only in the test process. Its workloads are repeated stamps and undo/redo, fishing in each location, and a fully built town in a nighttime storm.

| Configuration | Start ms | Editor idle | Editor typing | Game with idle editor | Game during typing |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original baseline | 2,945.1 | 2.123% / 52.348 | 2.711% / 58.697 | — | — |
| Games closed | 2230.6 | 0.601% / 52.316 | 1.507% / 58.617 | — | — |
| Pixel Studio | 2097.9 | 1.420% / 53.531 | 2.727% / 59.594 | 19.811% / 43.758 | 16.971% / 44.125 |
| Deep Catch | 2059.5 | 1.511% / 53.399 | 1.814% / 59.551 | 12.869% / 40.142 | 14.303% / 40.288 |
| Harbor Town | 2048.8 | 1.303% / 53.440 | 2.008% / 59.461 | 8.408% / 47.334 | 8.639% / 47.344 |

With games closed, mean editor working set was 0.032 MiB lower idle and 0.080 MiB lower typing than the original. The short runs do not establish a speedup. With a game active the editor used about 1.1–1.2 MiB more than the current closed run when idle and 0.8–1.0 MiB more while typing, consistent with opening the parent process controller, communication channel and process monitoring handle. Most additional memory belongs to the separate child. Each game averaged under 25% of one core in both conditions. Night storm ticks matched the full town run in all three trials (45, 47, 47).

### Manual repeat checks

All requested live checks ran on desktop Word. To repeat on another Windows setup, use a disposable app profile and separate output paths. Keep unsaved personal documents out of the test.

1. Save the same short essay through Start once with Games closed and once with each game open. Compare the saved paragraphs, formatting, margins and headers. The test harness skipped automatic shell reopening. Check that Word also opens the finished file normally on your PC.
2. With Pixel Studio open, use **Save complete Word file** and check the saved text and the Word activity indicator. When Word comes to the front, verify that fishing and town play pause until Resume.
3. Make a drawing edit, select a fishing location or change a stand price. Close Essay Writer with each game open in turn. Reopen it and confirm that the game window closed and the last edit survived.
4. For a repeat crash test only in disposable storage, identify the Games child by its window and process ID. End only that child during Start. Verify that Word completes the same document and the secret sequence can reopen Games.
