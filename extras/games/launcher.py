"""Tk entry point for the separate games process."""
import ctypes
import json
from pathlib import Path
import sys
import tkinter as tk
from tkinter import ttk

from .channel import Channel
from .registry import entries, load_game
from .shared.save_manager import SaveManager


class Launcher:
    def __init__(self, root, channel, storage, settings):
        self.root = root
        self.channel = channel
        self.activation = channel.activation
        self.storage = storage
        self.settings = settings
        self.progress, notice = storage.load(settings['starting_coins'])
        self.games = entries(settings)
        self.game = None
        self.closed = False
        self.parent_check = None
        root.title('Games')
        root.minsize(560, 360)
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.bind('<FocusOut>', self.check_focus, add='+')
        root.bind('<Unmap>', self.minimized, add='+')
        body = ttk.Frame(root, padding=18)
        body.pack(fill='both', expand=True)
        header = ttk.Frame(body)
        header.pack(fill='x')
        self.title = ttk.Label(header, font=('Segoe UI', 18, 'bold'))
        self.title.pack(side='left')
        self.word = ttk.Label(header, foreground='#505967')
        self.word.pack(side='right')
        ttk.Separator(body).pack(fill='x', pady=10)
        self.content = ttk.Frame(body)
        self.content.pack(fill='both', expand=True)
        self.notice = ttk.Label(body, text=notice, foreground='#875d1b', wraplength=500)
        self.notice.pack(fill='x')
        self.menu()
        self.check_parent()

    def check_parent(self):
        self.parent_check = None
        if self.closed:
            return
        if not self.channel.open:
            self.close()
            return
        if self.activation != self.channel.activation:
            self.activation = self.channel.activation
            self.root.deiconify()
            self.root.lift()
        self.pause_if_away()
        text = 'Word task running' if self.channel.busy else ''
        if self.word.cget('text') != text:
            self.word.configure(text=text)
        self.parent_check = self.root.after(150, self.check_parent)

    def in_foreground(self):
        # A background process can retain Tk focus when Windows denies activation.
        foreground = ctypes.windll.user32.GetForegroundWindow
        foreground.restype = ctypes.c_void_p
        return foreground() == int(self.root.wm_frame(), 0)

    def pause_if_away(self):
        if self.game and self.game.running and self.game.pause_on_focus_loss and not self.in_foreground():
            self.game.pause('Paused while away')

    def check_focus(self, event):
        # Tk also emits FocusOut while moving between controls in this window.
        if not self.game or not self.game.running or not self.game.pause_on_focus_loss:
            return
        focused = self.root.focus_displayof()
        if focused is None or focused.winfo_toplevel() != self.root:
            self.game.pause('Paused while away')

    def minimized(self, event):
        if event.widget is self.root and self.game and self.game.pause_on_focus_loss:
            self.game.pause('Paused while away')

    def menu(self):
        if self.game:
            try:
                self.game.leave()
            except OSError as exc:
                self.notice.configure(text=f'Could not save progress. {exc}')
                return
            self.game = None
        self.title.configure(text='Games')
        self.options = ttk.Frame(self.content)
        self.options.pack(expand=True)
        if not self.games:
            ttk.Label(self.options, text='No games installed.', padding=22).pack()
        for key, title in self.games.items():
            ttk.Button(self.options, text=title, width=32,
                       command=lambda key=key: self.play(key)).pack(pady=4)
        ttk.Button(self.options, text='Exit', command=self.close).pack(pady=8)

    def play(self, key):
        if self.game or key not in self.games:
            return
        game = load_game(key)
        self.options.destroy()
        self.title.configure(text=self.games[key])
        self.game = game(self, key)

    def close(self):
        if self.closed:
            return
        try:
            if self.game:
                self.game.leave()
            else:
                self.storage.save(self.progress)
        except OSError as exc:
            if self.channel.open:
                self.notice.configure(text=f'Could not save progress. {exc}')
                return
            # The parent has already exited. Never strand this window on a failed save.
            self.root.destroy()
            self.closed = True
            raise
        if self.parent_check is not None:
            self.root.after_cancel(self.parent_check)
        self.closed = True
        self.root.destroy()


def main(name):
    import msvcrt

    channel = Channel(name)
    if not channel.open:
        return
    storage = SaveManager()
    storage.directory.mkdir(parents=True, exist_ok=True)
    # A second Essay Writer instance must never compete for the same wallet.
    with (storage.directory / 'session.lock').open('a+b') as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        settings = json.loads(Path(__file__).with_name('settings.json').read_text(encoding='utf-8'))
        root = tk.Tk()
        Launcher(root, channel, storage, settings)
        root.mainloop()


if __name__ == '__main__':
    main(sys.argv[1])
