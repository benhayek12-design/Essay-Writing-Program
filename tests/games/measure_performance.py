"""Windows benchmark. --matrix also measures each game under load. --idle-only skips Word. --long-idle uses 30 seconds and skips Word."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time


def open_game(app, root, location):
    """Use the active-play driver only in the child. Keep production process flags and channel."""
    from extras.game_menu import open_menu

    popen = subprocess.Popen
    driver = Path(__file__).with_name('measure_deep_catch.py')

    def launch(command, **options):
        return popen([*command[:-3], str(driver), 'play', command[-1], location], **options)

    subprocess.Popen = launch
    try:
        app.game_window = open_menu()
    finally:
        subprocess.Popen = popen
    child = app.game_window.process
    ready = Path(os.environ['LOCALAPPDATA']) / 'EssayWriterGames' / 'ready'
    deadline = time.monotonic() + 30
    while not ready.exists():
        if child.poll() is not None or time.monotonic() > deadline:
            app.game_window.close()
            raise RuntimeError('Game did not start')
        root.update()
        time.sleep(.03)
    return child


def trial(start, idle_seconds, location):
    import Essay_Writer_V19 as writer

    root = writer.tk.Tk()
    app = writer.EssayWriter(root)
    app.include_title_page.set(False)  # Skip the interactive date dialog.
    root.update()
    startup = (time.perf_counter() - start) * 1000
    assert not any(name.startswith('extras.game') for name in sys.modules)

    import win32api
    import win32process

    process = win32api.GetCurrentProcess()

    child = open_game(app, root, location) if location else None
    handle = win32api.OpenProcess(0x410, False, child.pid) if child else None

    def child_cpu():
        times = win32process.GetProcessTimes(handle)
        return (times['KernelTime'] + times['UserTime']) / 10_000_000

    def pump(seconds):
        deadline = time.perf_counter() + seconds
        while time.perf_counter() < deadline:
            root.update()
            time.sleep(0.02)

    def sample(seconds=5):
        memory = []
        child_memory = []
        if child:
            before = child_cpu()
        cpu = time.process_time()
        begin = time.perf_counter()
        while time.perf_counter() - begin < seconds:
            memory.append(win32process.GetProcessMemoryInfo(process)['WorkingSetSize'])
            if child:
                child_memory.append(win32process.GetProcessMemoryInfo(handle)['WorkingSetSize'])
            pump(0.25)
        usage = 100 * (time.process_time() - cpu) / (time.perf_counter() - begin)
        result = [usage, sum(memory) / len(memory) / 2**20]
        if child:
            result.extend([100 * (child_cpu() - before) / (time.perf_counter() - begin),
                           sum(child_memory) / len(child_memory) / 2**20])
        return result

    pump(1)
    idle = sample(idle_seconds or 5)
    print(f'Startup {startup:.1f} ms, idle {idle[0]:.3f}% {idle[1]:.2f} MiB', flush=True)
    if idle_seconds:
        assert app.game_window is None and not any(name.startswith('extras.game') for name in sys.modules)
        root.destroy()
        print('RESULT', startup, *idle)
        return
    app.current_title.set('Performance sample')
    app.essay.insert('1.0', 'A small boat came into the harbor. ' * 40)
    app.choose_path = lambda title: str(writer.APP_DIR / 'sample.docx')
    app.timing = lambda: (0, 0)
    errors = []
    writer.messagebox.showerror = lambda title, message, **kw: errors.append(message)
    entered = []
    insert = writer.insert_word_text

    def observe(*args, **kwargs):
        end = insert(*args, **kwargs)
        entered.append(end)
        return end

    writer.insert_word_text = observe
    app.start()
    try:
        deadline = time.perf_counter() + 60
        while not entered and app.running and time.perf_counter() < deadline:
            pump(0.05)
        if not entered or not app.running:
            raise RuntimeError(errors or app.status.get())
        active = sample()
        if not app.running or len(entered) < 2:
            raise RuntimeError(errors or 'No sustained Word typing')
    finally:
        app.stop()
        while app.running:
            pump(0.1)
        root.destroy()
        if child:
            handle.Close()
            if child.wait(timeout=20):
                raise RuntimeError('Game exited abnormally')
            folder = Path(os.environ['LOCALAPPDATA']) / 'EssayWriterGames'
            if not (folder / 'save.json').exists():
                raise RuntimeError('Game failed to save')
            print(location, (folder / 'stats.json').read_text(), flush=True)
    if errors:
        raise RuntimeError(errors)
    print(f'Live Word {active[0]:.3f}% {active[1]:.2f} MiB ({len(entered)} inserts)', flush=True)
    print('RESULT', startup, *idle, *active)


if __name__ == '__main__':
    idle_seconds = {'--idle-only': 5, '--long-idle': 30}.get(sys.argv[1]) if len(sys.argv) > 1 else None
    flags = [sys.argv.pop(1)] if idle_seconds else []
    if sys.argv[1:2] == ['trial']:
        sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
        trial(float(sys.argv[2]), idle_seconds, sys.argv[3])
    else:
        cases = {'closed': ['', '', '']}
        if '--matrix' in sys.argv:
            cases.update(studio=['studio']*3, fishing=['dock', 'reef', 'deep_water'], town=['townstorm']*3)
        for name, locations in cases.items():
            rows = []
            for location in locations:
                with tempfile.TemporaryDirectory() as directory:
                    env = dict(os.environ, LOCALAPPDATA=directory)
                    cmd = [sys.executable, '-B', __file__, *flags, 'trial', str(time.perf_counter()), location]
                    result = subprocess.run(cmd, env=env, stdout=subprocess.PIPE, text=True)
                    print(result.stdout, flush=True)
                    result.check_returncode()
                    rows.append(list(map(float, result.stdout.split('RESULT ')[1].split())))
            print(name, 'mean ms, then idle and typing CPU %, MiB (writer first, game second)',
                  *(round(sum(column) / len(rows), 3) for column in zip(*rows)), flush=True)
