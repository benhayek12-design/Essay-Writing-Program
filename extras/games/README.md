# Essay Writer games for Windows

## Open the harbor

In the Essay Writer header, click the four letters that spell **game** in this order. Use the small sentence below the title for steps 1, 3 and 4.

1. **g** in settin**g**s
2. **a** in Ess**a**y in the large title
3. **m** in docu**m**ent
4. **e** in s**e**ttings

If you miss a letter, start again at **g**. The same sequence brings an open Games window forward. Click the pier, studio or town on the map, then click **Start**. Only one game runs at a time. **Map** saves your progress and takes you back. **Exit** closes Games. Closing Essay Writer also asks Games to save and exit.

The top bar shows your coins and player level. Click **Level** for achievements and the collection book. Games start muted. **Unmute** changes the shared sound preference. **Pause** stops play and **Resume** continues. **Restart** asks for confirmation.

Word can keep writing while the games window is open. When you switch windows, Deep Catch and Harbor Town pause until you click **Resume**. Pixel Studio stays open for drawing. A day lasts ten minutes of active fishing or town play. Dawn is 06:00 and night starts at 18:00. Drawing, reading the book and leaving the games closed do not advance this clock.

## Pixel Studio

- Pick **Free draw**, a commission or the daily prompt. Read the rules and click **Start**. The prompt changes at dawn. Only the listed checks affect your score.
- Select a color and use Pencil, Eraser, Fill or one of ten stamps below the canvas. Click once to stamp. Undo and Redo each remember up to 50 edits. Empty cells look white. Paint with Snow to count a white cell as filled.
- **Custom color** remembers eight recent colors. Choose a white or transparent PNG background. **Save artwork** keeps a free drawing on the canvas. A paid submission clears it. Switching projects shares the same unfinished drawing.
- First commissions pay in full and repeats pay 25%. The daily prompt pays 180 coins once per game day. Each finished drawing also goes into your inventory.
- In Harbor Town, open the art gallery, choose an original and click **Hang drawing**. In **Frames & shows**, select a picture to fit a frame. A better frame earns more and credits the existing frame's cost.
- Choose a theme and select five matching originals. Gold dots mark eligible pictures. **Open show** reserves them for one game day. The exhibition pays a bonus only while the town runs. Fishing advances the exhibition clock too.

## Deep Catch

1. Choose Dock, Reef or Deep water. Click **Cast line** or a spot on the water. A jumping fish's gold ring offers a chance at a faster bite.
2. When the float dips, hold **Space** to tighten the line and release it to loosen. Stay in the green zone to fill the reel. At zero the fish escapes. At 100% the line snaps.
3. **Keep fish** sends it to your inventory. **Sell fish** pays immediately. Both count toward your log and best size.
4. Try different times and weather. Check the daily challenge, buy reusable bait or rod upgrades under **Bait & rods**, and look in the log for legendary clues. **Journal** holds the notes you find in bottles.

## Harbor Town

Start with the free stand. Click a building to manage it. The stand trades automatically. You can buy basic fish and prints in town. Increase prices with **+** and watch the queue. Higher prices bring fewer customers. Staff increase capacity for serving customers, but wages and tired shifts affect returns.

- Queue kept fish for sale at the stand or cooking at the restaurant. A sale consumes the fish. Display fish in the aquarium or drawings in the gallery for recurring income. Use **On display** or **Queued** to return available items.
- Check the **Order board** before deadlines. After opening the aquarium, orders require catches or original art from the other games. A drawing can be licensed once and still hang in the gallery.
- **Decorate** places improvements that attract customers. **Staff & level** shows the town's own ten levels. View revenue, wages, costs and the past week of profits in **Ledger**. The town earns nothing while paused or closed.

## Saves and shared progress

Paste `%LOCALAPPDATA%\EssayWriterGames\` into the File Explorer address bar. All three games use one `save.json` and one `save.backup.json`. The `drawings\` folder holds matching JSON and 512 × 512 PNG files. To back up everything, close Games and copy the entire folder. The game tries the backup if the main save is missing or damaged. If neither existing copy works, it warns you and starts fresh.

An original drawing, a landed catch, a qualifying town investment or a completed delivery each earn 10 XP. The player starts at level 1. Level 2 takes 100 XP. Each subsequent cost grows by 15%, rounded to whole XP. The maximum is level 50. Loading an older game keeps your total XP and derives your level from it. Existing records count toward achievements once.

## Adjust the balance

Close Games, make a copy of [settings.json](settings.json), edit the original as plain UTF-8 JSON, then reopen the harbor. Keep the quotes, commas and existing names. Use whole, nonnegative coin amounts and positive XP costs. Leave `debug` set to `false`.

| Section | What to change |
| --- | --- |
| `starting_coins` | Starting wallet for new saves only. |
| `player` | `xp_per_action` applies equally across games. `xp_per_level` sets the first cost and `xp_growth_percent` sets growth. Changing these costs recalculates levels from existing XP. |
| `pixel_studio` | Edit `rewards` by project key, `first_percent`, `repeat_percent` or `daily_coins`. For example, a base reward of 80 gives 20 on a 25% repeat. |
| `deep_catch` | Edit `fish` values, `difficulty`, `rod`, `bait`, `daily` and `treasure`. Location odds in `rarity_percent` must total 100. Weather changes must sum to zero and keep supported tiers valid. Treasure percentages together cannot exceed 100. |
| `harbor_town.buildings` | Each venue has its own `cost`, prices, `customers_per_10_min`, `staff` and `upgrades`. Keep the stand free and the default price within its bounds. Keep `no_demand_price` above the maximum price. |
| `harbor_town` | Adjust `drawing_income_per_10_min`, `fish_income_per_10_min`, `sample_income_per_10_min`, `frames`, `exhibition`, `orders`, `decorations`, `wages` and event weights. Frame income is extra per original per ten active town minutes. |

For timing and balance measurements see the [verification record](../../Guide/records/connected-games.md).
