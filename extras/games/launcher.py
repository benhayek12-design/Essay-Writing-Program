"""Tk entry point for the separate games process."""
import ctypes
from collections import deque
import time
import json
from pathlib import Path
import sys
import tkinter as tk
from tkinter import ttk

from .channel import Channel
from .harbor_map import HarborMap
from .registry import entries, load_game
from .shared import theme
from .shared.player import TITLES, level, update
from .shared.sound import Sounds
from .shared.save_manager import SaveManager


class Launcher:
    def __init__(self, root, channel, storage, settings):
        self.root = root
        self.channel = channel
        self.activation = channel.activation
        self.storage = storage
        self.settings = settings
        self.progress, notice = storage.load(settings['starting_coins'])
        self.book = self.toast = self.toast_timer = self.effects = None
        self.pending = deque()
        self.player_rules = storage.player_rules = settings.get('player')
        if self.player_rules:
            # Reconcile old records silently instead of replaying a backlog of popups.
            update(self.progress, self.player_rules)
            self.announced = set(self.progress.games['player']['badges'])
            self.effects = Sounds(self.progress, settings['sound'])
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
        if self.player_rules:
            self.rank = theme.Button(header, kind='primary', symbol='star', outside=theme.SAND,
                                     command=self.open_book)
            self.rank.pack(side='right', padx=(4,8))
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

    def open_book(self, collection=False):
        from .shared.book import Book
        if self.book:
            self.book.switch(collection)
            return
        if self.game and self.game.running:
            self.game.pause('Paused while viewing progress')
        self.book = Book(self, collection)

    def close_book(self):
        if self.book:
            self.book.destroy()
            self.book = None

    def refresh_player(self):
        if not self.player_rules:
            return
        player = self.progress.games['player']
        title = f"Level {level(player, self.player_rules)}"
        if self.rank.cget('text') != title:
            self.rank.configure(text=title)
        for key in player['badges']:
            if key not in self.announced:
                self.announced.add(key)
                self.pending.append(key)
        if self.pending and self.toast is None:
            key = self.pending.popleft()
            self.toast = theme.Drawing(self.root, width=290, height=38, bg=theme.SAND, highlightthickness=0)
            theme.rounded(self.toast,0,0,290,38,15,'#FFE3A4')
            theme.icon(self.toast,'star',20,19,theme.CORAL)
            self.toast.create_text(41,19,anchor='w',font=theme.BOLD,fill=theme.NAVY,
                                   text='Achievement  ·  ' + TITLES[key])
            self.toast.place(relx=.5, y=theme.px(self.root,6),anchor='n')
            self.effects.preferences = self.progress.preferences
            self.effects.play('unlock', time.monotonic())
            self.toast_timer = self.root.after(self.player_rules['popup_ms'], self.hide_toast)

    def hide_toast(self):
        self.toast.destroy()
        self.toast = self.toast_timer = None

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
        if self.effects and self.progress.preferences.get('muted', True):
            self.effects.stop()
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
        self.refresh_player()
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
        self.close_book()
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
        if self.player_rules:
            for name, symbol, collection in [('Achievements','star',False), ('Collection book','book',True)]:
                theme.Button(self.footer, text=name, kind='sand', symbol=symbol,
                             command=lambda flag=collection:self.open_book(flag)).pack(side='left',padx=4)
        if returning:
            self.fade()

    def play(self, key):
        if self.game or key not in self.games:
            return
        self.close_book()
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
        if self.toast_timer:
            self.root.after_cancel(self.toast_timer)
        if self.effects:
            self.effects.close()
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
