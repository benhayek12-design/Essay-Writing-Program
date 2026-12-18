"""Tk controls and incremental rendering for Pixel Studio."""
import os
import tkinter as tk
from tkinter import ttk

from ..base_game import BaseGame
from .canvas_model import SIDE
from .commissions import PALETTE
from .projects import show_projects
from .studio import Studio


class Game(BaseGame):
    instructions = (
        'Choose Free draw or a commission, then click Start.\n\n'
        'Pick a color and drag the pencil. The eraser restores transparency. '
        'Fill colors a connected area. Undo and Redo remember 50 steps each.\n\n'
        'Save artwork keeps a copy and a PNG. Submit a commission after every '
        'rule turns green. Each submission starts a fresh canvas.\n\n'
        'Your draft follows you between projects and is saved when you leave.'
    )

    def __init__(self, host, key):
        super().__init__(host, key)
        self.previous_min = host.root.minsize()
        self.frame.update_idletasks()
        host.root.minsize(host.root.winfo_reqwidth(), host.root.winfo_reqheight())
        self.choose()

    def build(self, parent):
        self.studio = Studio(self.progress, self.host.settings[self.key])
        self.grid = self.studio.grid
        self.cell = max(10, min(16, (parent.winfo_screenheight() - 310) // SIDE))
        self.sidebar_width = max(260, parent.winfo_pixels('2.6i'))
        self.tool = tk.StringVar(value='Pencil')
        self.color = 'Ink'
        board = ttk.Frame(parent)
        board.pack(side='left', expand=True)
        sidebar = ttk.Frame(parent, padding=(18, 0, 0, 0))
        sidebar.pack(side='right', fill='y', expand=True)
        tools = ttk.Frame(board)
        tools.pack(fill='x', pady=(0, 8))
        for name in ('Pencil', 'Eraser', 'Fill'):
            ttk.Radiobutton(tools, text=name, variable=self.tool, value=name).pack(side='left', padx=(0, 6))
        self.redo_button = ttk.Button(tools, text='Redo', width=6, command=lambda: self.history(True))
        self.redo_button.pack(side='right')
        self.undo_button = ttk.Button(tools, text='Undo', width=6, command=lambda: self.history(False))
        self.undo_button.pack(side='right', padx=4)

        size = self.cell * SIDE
        self.canvas = tk.Canvas(board, width=size, height=size, highlightthickness=0,
                                bg='#CBD5DE', cursor='crosshair')
        self.canvas.pack()
        self.cells = []
        for i in range(SIDE * SIDE):
            x, y = i % SIDE * self.cell, i // SIDE * self.cell
            self.cells.append(self.canvas.create_rectangle(
                x, y, x + self.cell - 1, y + self.cell - 1, outline='', fill=self.cell_color(i)))
        self.canvas.bind('<Button-1>', self.press)
        self.canvas.bind('<B1-Motion>', self.drag)
        self.canvas.bind('<ButtonRelease-1>', self.release)

        self.heading = ttk.Label(sidebar, font=('Segoe UI', 13, 'bold'), foreground='#183555')
        self.heading.pack(anchor='w')
        self.payout = ttk.Label(sidebar, foreground='#14695B', font=('Segoe UI', 10, 'bold'))
        self.payout.pack(anchor='w', pady=(2, 8))
        self.rules = [ttk.Label(sidebar, anchor='w') for _ in range(4)]
        for label in self.rules:
            label.pack(anchor='w', pady=1)
        ttk.Separator(sidebar).pack(fill='x', pady=10)
        self.active = ttk.Label(sidebar, font=('Segoe UI', 10, 'bold'))
        self.active.pack(anchor='w', pady=(0, 4))
        swatches = ttk.Frame(sidebar)
        swatches.pack(fill='x')
        self.swatches = {}
        for i, (name, color) in enumerate(PALETTE.items()):
            swatches.columnconfigure(i % 4, weight=1, uniform='swatch')
            dark = name in ('Ink', 'Storm', 'Berry', 'Pine', 'Sea')
            ink = '#FFFFFF' if dark else '#0B1928'
            button = tk.Button(swatches, text=name, bg=color, fg=ink, activebackground=color,
                               activeforeground=ink, relief='flat', bd=2, font=('Segoe UI', 9, 'bold'),
                               cursor='hand2', pady=3, command=lambda name=name: self.select_color(name))
            button.grid(row=i // 4, column=i % 4, sticky='ew', padx=1, pady=1)
            self.swatches[name] = button
        self.select_color(self.color)
        ttk.Frame(sidebar, width=self.sidebar_width, height=6).pack(expand=True)
        self.finish_button = ttk.Button(sidebar, command=self.finish)
        self.finish_button.pack(fill='x', pady=4)
        actions = ttk.Frame(sidebar)
        actions.pack(fill='x')
        ttk.Button(actions, text='Projects', command=self.choose).pack(side='left', fill='x', expand=True)
        ttk.Button(actions, text='Drawings folder', command=self.open_folder).pack(
            side='left', fill='x', expand=True, padx=(6, 0))

    def choose(self):
        self.pause()
        self.mode = 'ready'
        self.status.set(f'Choose a project, then click Start.     •     {self.progress.wallet.coins} coins')
        self.action.configure(text='Start', command=self.start)
        self.projects = show_projects(self)

    def help(self):
        if self.mode == 'ready':
            self.show_panel(self.instructions, [('Back to projects', self.choose)])
        else:
            super().help()

    def on_start(self):
        self.refresh()

    def on_pause(self):
        self.grid.end()

    def on_restart(self):
        self.render(self.grid.reset())

    def on_save(self):
        self.studio.remember()

    def leave(self):
        super().leave()
        self.host.root.minsize(*self.previous_min)

    def cell_color(self, i):
        blank = '#F4F7FA' if (i // SIDE + i % SIDE) % 2 else '#E6EDF3'
        return self.grid.pixels[i] or blank

    def render(self, changed):
        for i in changed:
            self.canvas.itemconfigure(self.cells[i], fill=self.cell_color(i))

    def select_color(self, name):
        self.swatches[self.color].configure(relief='flat')
        self.color = name
        self.swatches[name].configure(relief='sunken')
        self.active.configure(text=f'Palette   ·   {name}')
        if self.tool.get() == 'Eraser':
            self.tool.set('Pencil')

    def press(self, event):
        if not self.running:
            return
        x, y = event.x // self.cell, event.y // self.cell
        tool = self.tool.get()
        color = PALETTE[self.color]
        if tool == 'Fill':
            self.render(self.grid.fill(x, y, color))
        else:
            self.render(self.grid.begin(x, y, None if tool == 'Eraser' else color))

    def drag(self, event):
        if self.running:
            self.render(self.grid.drag(event.x // self.cell, event.y // self.cell))

    def release(self, event):
        if self.running:
            self.grid.end()
            self.refresh()

    def history(self, redo):
        if self.running:
            self.render(self.grid.redo() if redo else self.grid.undo())
            self.refresh()

    def refresh(self):
        brief = self.studio.brief
        painted = len(self.grid.pixels) - self.grid.pixels.count(None)
        self.status.set(f'32 × 32     •     {painted} cells painted     •     {self.progress.wallet.coins} coins')
        self.undo_button.configure(state='normal' if self.grid.undo_steps else 'disabled')
        self.redo_button.configure(state='normal' if self.grid.redo_steps else 'disabled')
        self.heading.configure(text=brief.title if brief else 'Free draw')
        checks = brief.evaluate(self.grid.pixels) if brief else []
        if brief:
            kind = 'Repeat' if brief.key in self.studio.completed else 'First completion'
            self.payout.configure(text=f'{kind}  ·  {self.studio.reward} coins')
        else:
            self.payout.configure(text='Save as pixel data and a 512 × 512 PNG.')
        for i, label in enumerate(self.rules):
            if i < len(checks):
                passed, text, current = checks[i]
                mark = '✓' if passed else '○'
                label.configure(text=f'{mark}  {text}  ·  {current}', foreground='#14695B' if passed else '#455369')
            else:
                tip = ('Drag to draw. Fill spreads to adjoining', 'cells of the same color. The checkerboard',
                       'shows transparent cells.', '')[i]
                label.configure(text='' if brief else tip, foreground='#505967')
        ready = painted and all(passed for passed, _, _ in checks)
        self.finish_button.configure(text='Submit commission' if brief else 'Save artwork',
                                     state='normal' if ready else 'disabled')

    def finish(self):
        if not self.running:
            return
        try:
            key, reward, changed = self.studio.finish(self.host.storage)
        except (OSError, ValueError) as exc:
            self.status.set(f'Could not save artwork. {exc}')
            return
        self.host.progress = self.progress = self.studio.progress
        self.state = self.progress.games[self.key]
        self.render(changed)
        self.refresh()
        earned = f'Earned {reward} coins.  ' if self.studio.brief else ''
        self.status.set(f'{earned}Saved {key[:8]}… to Drawings.     •     {self.progress.wallet.coins} coins')

    def open_folder(self):
        if self.running:
            try:
                folder = self.host.storage.directory / 'drawings'
                folder.mkdir(parents=True, exist_ok=True)
                os.startfile(folder)
            except OSError as exc:
                self.status.set(f'Could not open Drawings. {exc}')
