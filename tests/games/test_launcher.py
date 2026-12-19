"""Windows desktop checks with isolated game and essay storage."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

from extras.games.registry import GAMES


SETTINGS = json.loads((Path(__file__).resolve().parents[2] / 'extras/games/settings.json').read_text())


class RegistryTests(unittest.TestCase):
    def test_release_menu(self):
        self.assertIs(SETTINGS['debug'], False)
        self.assertNotIn('test_game', GAMES)
        self.assertTrue({'pixel_studio', 'deep_catch', 'harbor_town'} <= GAMES.keys())


@unittest.skipUnless(os.name == 'nt', 'Requires Windows Tk')
class DesktopTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        env = patch.dict(os.environ, LOCALAPPDATA=temp.name)
        env.start()
        self.addCleanup(env.stop)

    def test_child_modules_console_and_shutdown(self):
        # Run the production entry point with a test-only observer in the child.
        from extras.game_menu import open_menu
        probe = """
import ctypes, json, sys
from extras.games import launcher

class Probe(launcher.Launcher):
    def __init__(self, root, channel, storage, settings):
        super().__init__(root, channel, storage, settings)
        root.update()
        next(button for button in self.options.winfo_children()
             if button.cget('text') == 'Pixel Studio').invoke()
        root.update()
        self.game.action.invoke()
        self.menu()
        self.play('deep_catch')
        root.update()
        self.game.action.invoke()
        self.menu()
        self.play('harbor_town')
        root.update()
        self.game.action.invoke()
        self.pause_if_away()
        self.progress.wallet.earn(11)
        report = dict(modules=sorted(sys.modules), console=ctypes.windll.kernel32.GetConsoleWindow(),
                      busy=self.word.cget('text'), running=self.game.running,
                      foreground=self.in_foreground())
        (storage.directory / 'probe.json').write_text(json.dumps(report))

launcher.Launcher = Probe
launcher.main(sys.argv[1])
"""
        report = self.directory / 'EssayWriterGames' / 'probe.json'
        pythonw = Path(sys.executable).with_name('pythonw.exe')
        popen = subprocess.Popen

        def observe(command, **kwargs):
            self.assertEqual(command[0], str(pythonw))
            self.assertEqual(command[-3:-1], ['-m', 'extras.games.launcher'])
            self.assertTrue(kwargs['creationflags'] & subprocess.CREATE_NO_WINDOW)
            return popen([*command[:-3], '-c', probe, command[-1]], **kwargs)

        with patch.object(sys, 'executable', str(pythonw)), patch.object(subprocess, 'Popen', observe):
            controller = open_menu()
        controller.report(True)
        child = controller.process
        try:
            deadline = time.monotonic() + 20
            while not report.exists() and child.poll() is None and time.monotonic() < deadline:
                time.sleep(0.05)
        finally:
            controller.close()
            self.wait_for_exit(child)
        data = json.loads(report.read_text())
        self.assertEqual(data['busy'], 'Word task running')
        self.assertFalse(data['console'])
        self.assertEqual(data['running'], data['foreground'])
        self.assertNotIn('extras.games.test_game.game', data['modules'])
        self.assertIn('extras.games.pixel_studio.game', data['modules'])
        self.assertIn('extras.games.deep_catch.game', data['modules'])
        self.assertIn('extras.games.harbor_town.game', data['modules'])
        forbidden = ('essay_writer_v19', 'pythoncom', 'pywintypes', 'win32', 'pywin32', 'docx')
        self.assertFalse([m for m in data['modules'] if m.lower().startswith(forbidden)])
        self.assertEqual(json.loads(report.with_name('save.json').read_text())['coins'], 11)

    def wait_for_exit(self, child):
        try:
            self.assertEqual(child.wait(timeout=15), 0)
        finally:
            if child.poll() is None:
                child.kill()
                child.wait()

    def test_focus_pause_restart_and_menu(self):
        from extras.games.launcher import Launcher, tk, SaveManager
        root = tk.Tk()
        signals = Mock(open=True, busy=False, activation=0)
        host = Launcher(root, signals, SaveManager(), SETTINGS)
        self.addCleanup(host.close)
        # Exercise real Tk focus events even if Windows keeps the test in the background.
        host.in_foreground = Mock(return_value=True)
        other = tk.Toplevel(root)
        root.update()
        host.play('deep_catch')
        game = host.game
        host.play('harbor_town')
        self.assertIs(host.game, game)
        root.focus_force()
        game.action.invoke()
        root.update()
        self.assertTrue(game.running)
        game.action.focus_set()
        root.update()
        self.assertTrue(game.running)
        game.later(60000, self.fail)
        self.assertTrue(game.timers)
        other.focus_force()
        root.update()
        self.assertFalse(game.running)
        self.assertFalse(game.timers)
        root.focus_force()
        root.update()
        self.assertFalse(game.running)
        self.assertEqual(game.action.cget('text'), 'Resume')
        game.action.invoke()
        self.assertTrue(game.running)
        host.in_foreground.return_value = False
        advance = Mock()
        game.later(0, advance)
        root.update()
        advance.assert_not_called()
        self.assertFalse(game.running)
        host.in_foreground.return_value = True
        root.update()
        self.assertFalse(game.running)
        game.action.invoke()
        root.withdraw()
        root.update()
        self.assertFalse(game.running)
        root.deiconify()
        root.update()
        self.assertFalse(game.running)
        game.action.invoke()
        game.on_restart = Mock()
        game.confirm_restart()
        game.on_restart.assert_not_called()
        game.panel.winfo_children()[-1].invoke()
        game.on_restart.assert_not_called()
        game.confirm_restart()
        game.panel.winfo_children()[1].invoke()
        game.on_restart.assert_called_once()
        self.assertTrue(game.running)
        host.menu()
        self.assertIsNone(host.game)
        self.assertFalse(game.frame.winfo_exists())
        self.assertTrue(host.storage.primary.exists())

    def test_forced_crash_and_relaunch_with_real_writer(self):
        import win32gui
        import win32process
        import Essay_Writer_V19 as writer

        root = writer.tk.Tk()
        app = writer.EssayWriter(root)
        app.include_title_page.set(False)
        root.update()

        def writer_appearance():
            style = writer.ttk.Style(root)
            return (root.title(), root.winfo_width(), root.winfo_height(), root.cget('bg'),
                    style.theme_use(), style.lookup('TButton', 'background'), style.lookup('TLabel', 'font'),
                    app.essay.cget('background'), app.essay.cget('font'),
                    tuple(child.winfo_class() for child in root.winfo_children()))

        original = writer_appearance()

        def unlock():
            # Exercise the actual header bindings, including the lazy import.
            labels = [widget for frame in root.winfo_children() if isinstance(frame, writer.ttk.Frame)
                      for widget in frame.winfo_children() if isinstance(widget, writer.ttk.Label)]
            clicks = [('settings', 6), ('Essay', 3), ('document', 4), ('settings', 1)]
            for step, (word, offset) in enumerate(clicks, 1):
                label = next(widget for widget in labels if word in widget.cget('text'))
                text = label.cget('text')
                face = label.cget('font') or writer.ttk.Style(root).lookup('TLabel', 'font')
                font = writer.tkfont.Font(root=root, font=face)
                left = (label.winfo_width() - font.measure(text)) // 2
                index = text.index(word) + offset
                x = left + (font.measure(text[:index]) + font.measure(text[:index + 1])) // 2
                label.event_generate('<Button-1>', x=x, y=label.winfo_height() // 2)
                self.assertEqual(app.header_sequence, step % len(clicks), f'Header click {step}')
            self.assertIsNotNone(app.game_window, app.status.get())
            return app.game_window.process

        def wait_for(predicate):
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                root.update()
                if predicate():
                    return
                time.sleep(0.03)
            self.fail('Timed out waiting for games process')

        def visible():
            found = []
            def visit(hwnd, _):
                if (win32process.GetWindowThreadProcessId(hwnd)[1] == child.pid
                        and win32gui.IsWindowVisible(hwnd) and win32gui.GetWindowText(hwnd) == 'Games'):
                    found.append(hwnd)
                return True
            win32gui.EnumWindows(visit, None)
            return found

        child = None
        try:
            child = unlock()
            wait_for(visible)
            self.assertEqual(writer_appearance(), original)
            self.assertIs(unlock(), child)
            child.kill()
            child.wait(timeout=10)
            wait_for(lambda: app.game_window is None)
            self.assertTrue(root.winfo_exists())
            self.assertEqual(writer_appearance(), original)
            self.assertIn('unexpectedly', app.status.get())
            app.essay.insert('1.0', 'Still responsive')
            self.assertEqual(app.essay.get('1.0', 'end-1c'), 'Still responsive')
            child = unlock()
            wait_for(visible)
        finally:
            # The test runner may create more Tk roots in this interpreter.
            for timer in root.tk.call('after', 'info'):
                root.after_cancel(timer)
            root.destroy()
            if child is not None and child.poll() is None:
                self.wait_for_exit(child)
        self.assertTrue((self.directory / 'EssayWriterGames' / 'save.json').exists())
