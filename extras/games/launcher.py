"""Tk entry point for the separate games process."""
import ctypes
import json
from pathlib import Path
import sys
import tkinter as tk
from tkinter import ttk

from .channel import Channel
from .harbor_map import HarborMap
from .registry import entries, load_game
from .shared import theme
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
        self.fade_cancel = None
        theme.install(root)
        root.title('Games')
        root.minsize(560, 360)
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.bind('<FocusOut>', self.check_focus, add='+')
        root.bind('<Unmap>', self.minimized, add='+')
        body = ttk.Frame(root, style='Sand.TFrame', padding=(14, 5))
        body.pack(fill='both', expand=True)
        header = ttk.Frame(body, style='Sand.TFrame')
        header.pack(fill='x', pady=(0, 5))
        self.back = theme.Button(header, text='Map', symbol='back', kind='navy',
                                 outside=theme.SAND, command=self.menu)
        self.title = ttk.Label(header, font=theme.TITLE, style='Sand.TLabel', foreground=theme.NAVY)
        self.title.pack(side='left')
        self.mute_button = theme.Button(header, kind='navy', outside=theme.SAND, command=self.toggle_sound)
        self.mute_button.pack(side='right', padx=(8, 0))
        self.balance = theme.Balance(header)
        self.balance.pack(side='right')
        self.word = ttk.Label(header, style='Sand.TLabel')
        self.word.pack(side='right', padx=8)
        self.update_sound_button()
        self.card = theme.Card(body, padding=6)
        self.card.pack(fill='both', expand=True)
        self.content = self.card.inner
        self.notice = ttk.Label(body, text=notice, style='Sand.TLabel', foreground='#875d1b', wraplength=700)
        self.notice.pack(fill='x')
        self.menu()
        self.check_parent()

    def update_sound_button(self):
        muted = self.progress.preferences.get('muted', True)
        self.mute_button.configure(text='Unmute' if muted else 'Mute',
                                   symbol='mute' if muted else 'speaker')

    def toggle_sound(self):
        if self.game and hasattr(self.game, 'toggle_sound'):
            self.game.toggle_sound()
        else:
            prefs = self.progress.preferences
            prefs['muted'] = not prefs.get('muted', True)
            try:
                if self.game:
                    self.game.save()
                else:
                    self.storage.save(self.progress)
            except OSError as exc:
                self.notice.configure(text=f'Could not save sound preference. {exc}')
        self.update_sound_button()

    def fade(self):
        if self.fade_cancel:
            self.fade_cancel()
        def apply(t):
            self.root.attributes('-alpha', 1 - 0.45*(1-t)**2)
        self.fade_cancel = theme.animate(self.root, self.settings.get('interface', {}).get('fade_ms', 180), apply)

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
        self.balance.update_coins(self.progress.wallet.coins, self.settings.get('interface', {}).get('bounce_ms', 280))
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
        returning = self.game is not None
        if self.game:
            try:
                self.game.leave()
            except OSError as exc:
                self.notice.configure(text=f'Could not save progress. {exc}')
                return
            self.game = None
        self.back.pack_forget()
        self.title.configure(text='Harbor map')
        self.options = HarborMap(self.content, self)
        self.options.pack(expand=True)
        self.footer = ttk.Frame(self.content)
        self.footer.pack(fill='x', pady=(8, 0))
        ttk.Label(self.footer, text='Choose a destination on the map.', foreground=theme.MUTED,
                  font=theme.BOLD).pack(side='left', padx=8)
        theme.Button(self.footer, text='Exit games', symbol='close', command=self.close).pack(side='right')
        if returning:
            self.fade()

    def play(self, key):
        if self.game or key not in self.games:
            return
        game = load_game(key)
        self.options.destroy()
        self.footer.destroy()
        self.back.pack(side='left', before=self.title, padx=(0, 12))
        self.title.configure(text=self.games[key])
        self.game = game(self, key)
        self.fade()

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
        if self.fade_cancel:
            self.fade_cancel()
        if self.balance.cancel:
            self.balance.cancel()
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
        theme.dpi_aware()
        root = tk.Tk()
        Launcher(root, channel, storage, settings)
        root.mainloop()


if __name__ == '__main__':
    main(sys.argv[1])
