"""Windows desktop benchmark. Run from the repository root with the games closed."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time


def trial(start):
    import Essay_Writer_V19 as writer

    root = writer.tk.Tk()
    app = writer.EssayWriter(root)
    app.include_title_page.set(False)  # Skip the interactive date dialog.
    root.update()
    startup = (time.perf_counter() - start) * 1000
    assert not any(name.startswith('extras.games') for name in sys.modules)

    import win32api
    import win32process

    process = win32api.GetCurrentProcess()

    def pump(seconds):
        deadline = time.perf_counter() + seconds
        while time.perf_counter() < deadline:
            root.update()
            time.sleep(0.02)

    def sample():
        memory = []
        cpu = time.process_time()
        begin = time.perf_counter()
        while time.perf_counter() - begin < 5:
            memory.append(win32process.GetProcessMemoryInfo(process)['WorkingSetSize'])
            pump(0.25)
        usage = 100 * (time.process_time() - cpu) / (time.perf_counter() - begin)
        return usage, sum(memory) / len(memory) / 2**20

    pump(1)
    idle = sample()
    print(f'Startup {startup:.1f} ms, idle {idle[0]:.3f}% {idle[1]:.2f} MiB', flush=True)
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
    if errors:
        raise RuntimeError(errors)
    print(f'Live Word {active[0]:.3f}% {active[1]:.2f} MiB ({len(entered)} inserts)', flush=True)
    print('RESULT', startup, *idle, *active)


if __name__ == '__main__':
    if len(sys.argv) == 2:
        sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
        trial(float(sys.argv[1]))
    else:
        rows = []
        for _ in range(3):
            with tempfile.TemporaryDirectory() as directory:
                env = dict(os.environ, LOCALAPPDATA=directory)
                result = subprocess.run([sys.executable, '-B', __file__, str(time.perf_counter())],
                                        env=env, stdout=subprocess.PIPE, text=True)
                print(result.stdout, flush=True)
                result.check_returncode()
                rows.append(list(map(float, result.stdout.split('RESULT ')[1].split())))
        print('Mean (ms, idle CPU %, MiB, typing CPU %, MiB):',
              *(round(sum(column) / len(rows), 3) for column in zip(*rows)))
