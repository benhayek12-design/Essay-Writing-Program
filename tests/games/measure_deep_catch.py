"""Three Windows desktop trials. Use --studio for active drawing. Use --storm for night rain or --town --storm for a fully built stormy town."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
SECONDS = 30


def stock_town(game, storm=False):
    """Benchmark a mature town with a full gallery, six fish and all upgrades."""
    from extras.games.harbor_town.samples import PRINTS, print_pixels

    town = game.town
    town.wallet.earn(50000)
    for name in town.plans:
        town.open(name)
        for group in ('staff', 'upgrades'):
            while town.buy(name, group):
                pass
    for i, item in enumerate(town.rules['decorations']):
        assert town.decorate(item, i)
    if storm:
        town.clock['clock'] = 335
        assert town.events.start('storm')
    for _ in PRINTS:
        town.place('gallery', town.buy_print())
    for i in range(town.capacity('gallery') - len(PRINTS)):
        pixels = print_pixels(PRINTS[i % len(PRINTS)])
        pixels[i] = '#123456'
        town.place('gallery', town.inventory.finish_drawing(pixels))
    for _ in range(town.capacity('aquarium')):
        town.place('aquarium', town.buy_fish())
    assert town.level == 10 and len(town.decor) == 4
    for name in town.plans:
        assert all(town.next_purchase(name, group) is None for group in ('staff', 'upgrades'))
    for name in ('gallery', 'aquarium'):
        assert len(town.venues[name]['items']) == town.capacity(name)
    game.select('gallery')


def play(channel, location):
    """Test driver runs only inside the normal windowless, site-disabled child."""
    from extras.games import launcher

    class Trial(launcher.Launcher):
        def __init__(self, root, signals, storage, settings):
            super().__init__(root, signals, storage, settings)
            if location.startswith('studio'):
                self.play('pixel_studio')
                self.game.studio.project = 'daily'
                self.game.start()
                self.actions = 0
                self.root.after(100, self.paint)
                (storage.directory / 'ready').touch()
                return
            if location.startswith('town'):
                self.play('harbor_town')
                stock_town(self.game, 'storm' in location)
                self.storm_ticks = 0
                town = self.game.town
                tick = town.tick

                def measured_trade():
                    result = tick()
                    if town.night and town.events.active == 'storm' and not town.served['stand']:
                        self.storm_ticks += 1
                    return result

                town.tick = measured_trade
                self.game.start()
                (storage.directory / 'ready').touch()
                return
            self.play('deep_catch')
            game = self.game
            self.storm = location.startswith('storm')
            if self.storm:
                game.fishing.state['clock'] = 325
            else:
                game.travel(location)
            game.fishing.rng.seed(19)
            self.frames = 0
            self.min_ambient = 1.0
            self.rain_frames = 0
            self.paints = 0
            draw = game.scene.draw

            def count_paints(*args):
                painted = draw(*args)
                self.paints += int(painted)
                return painted

            game.scene.draw = count_paints
            self.fight_frames = 0
            self.fight_seconds = 0
            self.minimum = 1.0
            tick = game.fishing.tick

            def measured_tick(seconds, held):
                self.frames += 1
                if game.fishing.weather == 'rain' and game.fishing.period == 'night':
                    self.rain_frames += 1
                self.minimum = min(self.minimum, seconds)
                if game.fishing.phase == 'fight':
                    self.fight_frames += 1
                    self.fight_seconds += seconds
                else:
                    self.min_ambient = min(self.min_ambient, seconds)
                tick(seconds, held)

            game.fishing.tick = measured_tick
            game.start()
            self.control()
            (storage.directory / 'ready').touch()

        # Keep the workload active even if the desktop belongs to another window.
        def in_foreground(self):
            return True

        def check_focus(self, event):
            pass

        def paint(self):
            game = self.game
            i = self.actions
            if i%12 == 10:
                game.undo_button.invoke()
            elif i%12 == 11:
                game.redo_button.invoke()
            else:
                game.swatches[list(game.swatches)[i%32]].invoke()
                game.stamps[list(game.stamps)[i%12]].invoke()
                x, y = (i*17%26+3)*game.cell, (i*11%26+3)*game.cell
                game.canvas.event_generate('<Button-1>', x=x, y=y)
                game.canvas.event_generate('<ButtonRelease-1>', x=x, y=y)
            self.actions += 1
            self.root.after(100, self.paint)

        def control(self):
            game = self.game
            if game.fishing.phase == 'idle':
                game.cast()
            elif game.fishing.phase == 'fight':
                if game.fishing.line['tension'] < 50:
                    game.press(None)
                else:
                    game.release(None)
            elif game.fishing.phase == 'caught':
                game.decide(True)
            self.root.after(200, self.control)

        def close(self):
            if location.startswith('studio'):
                stats = [self.actions, len(self.game.state['stamps'])]
            elif location.startswith('town'):
                stats = [self.game.state['seconds'], self.game.state['earned'], self.storm_ticks]
            else:
                stats = [self.frames, self.game.animation, self.minimum, self.progress.wallet.coins,
                         self.fight_frames / self.fight_seconds, self.min_ambient, self.rain_frames, self.paints,
                         (self.frames-self.fight_frames)/(self.game.animation-self.fight_seconds)]
            (self.storage.directory / 'stats.json').write_text(json.dumps(stats))
            super().close()

    launcher.Launcher = Trial
    launcher.main(channel)


def measure(location):
    import win32api
    import win32process
    import Essay_Writer_V19 as writer
    from extras.game_menu import open_menu

    def cpu(handle):
        times = win32process.GetProcessTimes(handle)
        return (times['KernelTime'] + times['UserTime']) / 10_000_000

    def memory(handle):
        return win32process.GetProcessMemoryInfo(handle)['WorkingSetSize'] / 2**20

    popen = subprocess.Popen

    def instrument(command, **options):
        # Swap the module entry point for the driver, keeping production subprocess flags.
        return popen([*command[:-3], str(Path(__file__).resolve()), 'play', command[-1], location], **options)

    root = writer.tk.Tk()
    app = writer.EssayWriter(root)
    app.include_title_page.set(False)
    root.update()
    subprocess.Popen = instrument
    try:
        controller = app.game_window = open_menu()
    finally:
        subprocess.Popen = popen
    folder = Path(os.environ['LOCALAPPDATA']) / 'EssayWriterGames'
    child = controller.process
    handles = [win32api.GetCurrentProcess(), win32api.OpenProcess(0x410, False, child.pid)]
    readings = []
    started = time.monotonic()
    try:
        while not (folder / 'ready').exists():
            if time.monotonic() - started > 25 or not controller.alive():
                raise RuntimeError('Child startup failed.')
            root.update()
            time.sleep(0.04)

        def sample():
            readings.append([memory(h) for h in handles])
            if time.monotonic() - begin < SECONDS:
                root.after(250, sample)
            else:
                root.quit()

        baseline = [cpu(h) for h in handles]
        begin = time.monotonic()
        sample()
        root.mainloop()
        duration = time.monotonic() - begin
        usage = [100 * (cpu(h) - start) / duration for h, start in zip(handles, baseline)]
        working = [sum(column) / len(column) for column in zip(*readings)]
    finally:
        root.destroy()
        handles[1].Close()
        if child.wait(timeout=15) != 0:
            raise RuntimeError('Game process failed.')
    stats = json.loads((folder / 'stats.json').read_text())
    if location.startswith('studio'):
        actions, stamps = stats
        assert actions > SECONDS*3 and stamps == 10
        print(location, 'actions', actions, 'stamps', stamps)
        print('RESULT', usage[0], working[0], usage[1], working[1])
        return
    if location.startswith('town'):
        ticks, coins, storm_ticks = stats
        if 'storm' in location:
            assert ticks == storm_ticks
        assert SECONDS - 2 <= ticks <= SECONDS + 1 and coins > 0
        print(location, 'ticks', ticks, 'coins', coins)
        print('RESULT', usage[0], working[0], usage[1], working[1])
        return
    frames, animation, minimum, coins, fight_fps, ambient, rain_frames, paints, ambient_fps = stats
    assert animation >= SECONDS - 0.5 and minimum >= 1 / 30 and coins > 0
    assert ambient >= 1 / 15 and paints >= frames and ambient_fps <= 12.01 and fight_fps <= 24.01
    if location.startswith('storm'):
        assert rain_frames == frames
        print('Night rain ticks', rain_frames, 'peak ambient FPS', round(1 / ambient, 2),
              'mean scene FPS including inputs', round(paints / animation, 2))
    print(location, 'coins', coins, 'animation seconds', round(animation, 2), 'peak FPS', round(1 / minimum, 2))
    print('RESULT', usage[0], working[0], usage[1], working[1], ambient_fps, fight_fps)


if __name__ == '__main__':
    if sys.argv[1:2] == ['play']:
        play(sys.argv[2], sys.argv[3])
    elif sys.argv[1:2] == ['measure']:
        measure(sys.argv[2])
    else:
        from statistics import mean

        rows = []
        town = '--town' in sys.argv
        places = ('town1', 'town2', 'town3') if town else ('dock', 'reef', 'deep_water')
        studio = '--studio' in sys.argv
        if studio:
            places = ('studio1','studio2','studio3')
        elif '--storm' in sys.argv:
            prefix = 'townstorm' if town else 'storm'
            places = [prefix + str(i) for i in range(1, 4)]
        for place in places:
            with tempfile.TemporaryDirectory() as temp:
                trial = subprocess.run([sys.executable, '-B', __file__, 'measure', place], text=True,
                                       env=dict(os.environ, LOCALAPPDATA=temp), stdout=subprocess.PIPE,
                                       check=True, timeout=85)
                print(trial.stdout, flush=True)
                rows.append(list(map(float, trial.stdout.split('RESULT ')[1].split())))
        print('Mean (writer CPU %, MiB, games CPU %, MiB' + (')' if town or studio else ', ambient FPS, fight FPS)'),
              *(round(mean(column), 3) for column in zip(*rows)))
