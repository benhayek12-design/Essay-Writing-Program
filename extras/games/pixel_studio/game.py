"""Tk controls and incremental rendering for Pixel Studio."""
import os
import tkinter as tk
from tkinter import colorchooser, ttk

from ..base_game import BaseGame
from . import BACKGROUND_CHOICES, CUSTOM_LIMIT
from .canvas_model import SIDE
from .commissions import PALETTE
from .projects import show_projects
from .studio import Studio


class Game(BaseGame):
    instructions = (
        'Choose Free draw or a commission, then click Start.\n\n'
        'Drag the pencil to paint. Empty cells look white. Paint with Snow to count '
        'white cells or erase to empty them. Fill colors a connected area. '
        'Undo and Redo remember 50 steps each.\n\n'
        'Custom color saves your eight most recent choices. The PNG background '
        'applies only to empty cells. Submit a commission after every '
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
        self.color = PALETTE['Ink']
        self.selected = None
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
        self.payout.pack(anchor='w', pady=(1, 4))
        self.rules = [ttk.Label(sidebar, anchor='w') for _ in range(4)]
        for label in self.rules:
            label.pack(anchor='w')
        ttk.Separator(sidebar).pack(fill='x', pady=6)
        palette = ttk.Frame(sidebar)
        palette.pack(fill='x', pady=(0, 3))
        self.active = ttk.Label(palette, font=('Segoe UI', 10, 'bold'))
        self.active.pack(side='left')
        self.custom_button = ttk.Button(palette, text='Custom color…', command=self.pick_color)
        self.custom_button.pack(side='right')
        swatches = ttk.Frame(sidebar)
        swatches.pack(fill='x')
        self.swatches = {}
        for i, (name, color) in enumerate(PALETTE.items()):
            # Keep the original four-by-four palette on the left.
            column = i % 4 + 4 * (i // 16)
            swatches.columnconfigure(column, weight=1, uniform='swatch')
            r, g, b = bytes.fromhex(color[1:])
            ink = '#FFFFFF' if 299*r + 587*g + 114*b < 135000 else '#0B1928'
            button = tk.Button(swatches, text=name, bg=color, fg=ink, activebackground=color,
                               activeforeground=ink, relief='flat', bd=2, font=('Segoe UI', 9, 'bold'),
                               cursor='hand2', pady=1, command=lambda name=name: self.select_color(name))
            button.grid(row=i // 4 % 4, column=column, sticky='ew', padx=1, pady=1)
            self.swatches[name] = button
        self.recent = []
        for i in range(CUSTOM_LIMIT):
            button = tk.Button(swatches, relief='flat', bd=2, pady=0,
                               command=lambda i=i: self.use_custom(self.studio.custom_colors[i]))
            button.grid(row=4, column=i, sticky='ew', padx=1, pady=(5, 1))
            self.recent.append(button)
        self.update_recent()
        self.select_color('Ink')
        ttk.Frame(sidebar, width=self.sidebar_width, height=4).pack(expand=True)
        export = ttk.Frame(sidebar)
        export.pack(fill='x', pady=3)
        ttk.Label(export, text='PNG background').pack(side='left')
        self.background = tk.StringVar(value=self.studio.png_background)
        self.background_buttons = {}
        for value in BACKGROUND_CHOICES:
            button = ttk.Radiobutton(export, text=value.title(), value=value,
                                     variable=self.background, command=self.set_background)
            button.pack(side='left', padx=(12, 0))
            self.background_buttons[value] = button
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
        return self.grid.pixels[i] or '#FFFFFF'

    def render(self, changed):
        for i in changed:
            self.canvas.itemconfigure(self.cells[i], fill=self.cell_color(i))

    def select_color(self, name):
        if self.selected is not None:
            self.selected.configure(relief='flat')
        self.selected = self.swatches.get(name, self.recent[0])
        self.selected.configure(relief='sunken')
        self.color = PALETTE.get(name, name)
        label = name if name in PALETTE else 'Custom'
        self.active.configure(text=f'{label}   ·   {self.color}')
        if self.tool.get() == 'Eraser':
            self.tool.set('Pencil')

    def update_recent(self):
        colors = self.studio.custom_colors
        for i, button in enumerate(self.recent):
            if i < len(colors):
                button.configure(state='normal', bg=colors[i], activebackground=colors[i],
                                 text='', cursor='hand2')
            else:
                button.configure(state='disabled', bg='#E1E7ED', text='·', cursor='')

    def use_custom(self, value):
        color = self.studio.remember_color(value)
        self.update_recent()
        self.select_color(color)

    def pick_color(self):
        if not self.running:
            return
        _, value = colorchooser.askcolor(color=self.color, parent=self.host.root, title='Custom color')
        if self.host.closed:
            return
        if value:
            self.use_custom(value)
        if self.mode == 'paused':
            # A native picker can trigger the launcher's ordinary focus pause.
            message = f'Custom color {self.color} selected.' if value else 'Color unchanged.'
            self.show_panel(f'{message}\n\nClick Resume to continue.')
            tk.Frame(self.panel, width=72, height=32, bg=self.color,
                     highlightthickness=1, highlightbackground='#778899').pack(expand=True)

    def set_background(self):
        self.studio.png_background = self.background.get()

    def press(self, event):
        if not self.running:
            return
        x, y = event.x // self.cell, event.y // self.cell
        tool = self.tool.get()
        color = self.color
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
                tip = ('Empty cells look white. Paint with Snow to fill them.',
                       'The eraser returns painted cells to empty.',
                       'Fill spreads to adjoining cells of the same color.',
                       'The bottom row holds your last eight custom colors.')[i]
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
