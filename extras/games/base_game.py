"""Common controls. Subclasses schedule gameplay only through later()."""
import tkinter as tk
from tkinter import ttk
from .shared import theme


class BaseGame:
    instructions = ''
    pause_on_focus_loss = True

    def __init__(self, host, key):
        self.host = host
        self.key = key
        self.progress = host.progress
        self.state = self.progress.games.setdefault(key, {})
        self.frame = ttk.Frame(host.content)
        self.frame.pack(fill='both', expand=True)
        self.timers = set()
        self.mode = 'ready'
        self.status = tk.StringVar(value='Ready')
        ttk.Label(self.frame, textvariable=self.status, anchor='center', foreground=theme.TEAL,
                  font=theme.BOLD).pack(fill='x', pady=(0, 5))
        self.area = ttk.Frame(self.frame)
        self.area.pack(fill='both', expand=True)
        self.build(self.area)
        controls = ttk.Frame(self.frame)
        controls.pack(pady=(7, 0))
        self.action = theme.Button(controls, text='Start', command=self.start, symbol='play',
                                   kind='primary', width=16)
        self.action.pack(side='left')
        for title, symbol, callback in [('Restart', 'restart', self.confirm_restart),
                                        ('How to play', 'help', self.help), ('Exit', 'close', host.close)]:
            theme.Button(controls, text=title, symbol=symbol, command=callback).pack(side='left', padx=3)
        self.panel = ttk.Frame(self.area, padding=16)
        self.show_panel(self.instructions)

    def build(self, parent):
        """Build the play area. Input handlers must check running."""

    def on_start(self):
        """Start or resume gameplay from the current state."""

    def on_pause(self):
        """Clear held inputs and preserve remaining durations."""

    def on_save(self):
        """Store game-specific progress before saving."""

    def on_restart(self):
        """Reset the current round only."""

    @property
    def running(self):
        return self.mode == 'running'

    def later(self, milliseconds, callback):
        if not self.running:
            return

        def invoke():
            self.timers.discard(timer)
            self.host.pause_if_away()
            if self.running:
                callback()

        timer = self.frame.after(milliseconds, invoke)
        self.timers.add(timer)

    def show_panel(self, message, choices=()):
        for widget in self.panel.winfo_children():
            widget.destroy()
        ttk.Label(self.panel, text=message, font=('Segoe UI', 11), wraplength=theme.px(self.frame, 540),
                  justify='center').pack(expand=True)
        for title, callback in choices:
            theme.Button(self.panel, text=title, command=callback).pack(pady=3)
        self.panel.place(relwidth=1, relheight=1)
        self.panel.lift()

    def start(self):
        if self.running:
            return
        self.panel.place_forget()
        self.mode = 'running'
        self.status.set('Playing')
        self.action.configure(text='Pause', command=self.pause, symbol='pause')
        self.area.focus_set()
        self.on_start()

    def pause(self, reason='Paused'):
        if not self.running:
            return
        self.mode = 'paused'
        for timer in self.timers:
            self.frame.after_cancel(timer)
        self.timers.clear()
        self.on_pause()
        self.frame.focus_set()
        self.status.set(reason)
        self.action.configure(text='Resume', command=self.start, symbol='play')
        self.show_panel('Click Resume to continue.')

    def help(self):
        self.pause()
        self.show_panel(self.instructions)

    def confirm_restart(self):
        self.pause()
        self.show_panel('Restart this round? Unsaved round progress will be lost.',
                        [('Restart round', self.restart), ('Cancel', self.help)])

    def restart(self):
        self.on_restart()
        self.start()

    def save(self):
        self.on_save()
        self.host.storage.save(self.progress)

    def leave(self):
        self.pause()
        self.save()
        self.frame.destroy()
