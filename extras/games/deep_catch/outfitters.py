"""Pausable tackle shop and salvage journal."""
from tkinter import ttk

from ..shared import theme as t
from .tackle_box import NOTES


class Outfitters:
    def __init__(self, game):
        self.game = game
        self.kit = game.fishing.kit
        self.page = 0

    def open_panel(self, title):
        game = self.game
        game.pause()
        panel = game.panel
        for child in panel.winfo_children():
            child.destroy()
        game.status.set(f"{title}     •     Click {game.action.cget('text')} to return to the water.")
        panel.place(relwidth=1, relheight=1)
        panel.lift()
        return panel

    def shop(self):
        if self.game.fishing.phase != 'idle':
            return
        panel = self.open_panel('Pier outfitters')
        self.buttons = {}
        self.columns = []
        for group, title, subtitle in [('bait', 'Bait shop', 'Buy once. Select again to remove.'),
                                       ('rod', 'Rod upgrades', 'Each upgrade is permanent.')]:
            column = ttk.Frame(panel, padding=(5, 0))
            column.pack(side='left', fill='both', expand=True)
            self.columns.append(column)
            ttk.Label(column, text=title, font=t.HEADING).pack(anchor='w')
            ttk.Label(column, text=subtitle, foreground=t.MUTED).pack(anchor='w', pady=(1, 8))
            for key, item in self.kit.config[group].items():
                self.product(column, group, key, item)
        self.summary = ttk.Label(self.columns[1], wraplength=t.px(panel, 335), foreground=t.TEAL,
                                 font=t.BOLD)
        self.summary.pack(anchor='w', pady=6)
        self.refresh()

    def product(self, parent, group, key, item):
        row = t.Drawing(parent, width=375, height=63, highlightthickness=0, bg=t.PAPER)
        row.pack(pady=3)
        t.rounded(row, 0, 0, 375, 63, 13, t.FOAM if group == 'bait' else '#FAECCE')
        if group == 'bait':
            colors = {'crumb': '#BC7848', 'kelp': '#41965F', 'krill': t.CORAL, 'jig': '#6A55AD'}
            row.create_line(19, 15, 19, 52, 38, 49, 36, 34, smooth=True, fill=t.NAVY, width=2)
            row.create_oval(12, 17, 30, 36, fill=colors[key], outline='')
            row.create_oval(16, 20, 21, 25, fill=t.PAPER, outline='')
            description = f"+{item['points']} points for {item['target']} fish"
        else:
            row.create_line(12, 48, 35, 14, 45, 23, smooth=True, width=3, fill=t.NAVY)
            row.create_oval(16, 34, 28, 46, fill=t.CORAL, outline=t.NAVY)
            if key == 'line':
                description = f"Survive {item['snap_saves']} snap per cast"
            elif key == 'drag':
                description = f"Tension rises {100-item['rise_percent']}% slower"
            else:
                description = f"Reel in {100-item['time_percent']}% less time"
        row.create_text(51, 21, text=item['name'], anchor='w', font=('Segoe UI', 11, 'bold'), fill=t.NAVY)
        row.create_text(51, 43, text=description, anchor='w', font=t.BODY, fill=t.MUTED)
        button = t.Button(row, width=14, command=lambda: self.buy(group, key), kind='primary',
                          outside=t.FOAM if group == 'bait' else '#FAECCE')
        row.create_window(312, 32, window=button)
        self.buttons[group, key] = button

    def buy(self, group, key):
        if self.kit.purchase(group, key):
            self.game.persist()
            self.refresh()

    def refresh(self):
        fish = self.game.fishing
        for (group, key), button in self.buttons.items():
            cost = self.kit.config[group][key]['cost']
            owned = key in self.kit.data[group]
            if not owned:
                text = f'{cost} coins'
            elif group == 'rod':
                text = 'Fitted'
            else:
                text = 'Remove' if self.kit.equipped == key else 'Equip'
            disabled = (owned and group == 'rod') or (not owned and fish.progress.wallet.coins < cost)
            button.configure(text=text, state='disabled' if disabled else 'normal',
                             kind='coral' if self.kit.equipped == key else 'primary')
        odds = fish.waters.chances(fish.location, fish.weather, self.kit.equipped)
        self.summary.configure(text=f"Here now   ·   {odds['common']}% common    {odds['uncommon']}% uncommon\n"
                                    f"{odds['rare']}% rare    {odds['legendary']}% legendary\n"
                                    "Bait works where its target lives.")

    def journal(self):
        panel = self.open_panel('Bottle journal')
        self.page = max(0, len(self.kit.notes)-1)
        ttk.Label(panel, text='The keeper of the seventh buoy', font=t.TITLE).pack(pady=(4, 10))
        counters = ttk.Frame(panel)
        counters.pack()
        for key, item in self.kit.config['treasure'].items():
            badge = t.Drawing(counters, width=184, height=42, bg=t.PAPER, highlightthickness=0)
            badge.pack(side='left', padx=4)
            t.rounded(badge, 1, 1, 183, 41, 11, t.FOAM)
            badge.create_text(92, 21, text=f"{item['name']}    × {self.kit.finds.get(key, 0)}",
                              font=t.BOLD, fill=t.TEAL)
        self.letter = t.Drawing(panel, width=620, height=155, bg=t.PAPER, highlightthickness=0)
        self.letter.pack(pady=12)
        t.rounded(self.letter, 0, 0, 620, 155, 18, '#FBE9C4')
        self.letter.create_polygon(57,38,76,38,76,58,88,71,88,119,45,119,45,71,57,58,
                                   smooth=True, fill=t.TEAL, outline=t.NAVY, width=2)
        self.letter.create_rectangle(59,30,74,43,fill='#BA6A3F',outline='')
        self.letter.create_rectangle(52,77,81,103,fill=t.PAPER,outline='')
        t.icon(self.letter, 'anchor', 66, 90, t.CORAL)
        self.number = self.letter.create_text(116, 35, anchor='w', font=t.BOLD, fill=t.TEAL)
        self.text = self.letter.create_text(116, 87, anchor='w', font=('Segoe UI', 12),
                                            fill=t.NAVY, width=462)
        row = ttk.Frame(panel)
        row.pack()
        self.prev = t.Button(row, text='Previous', symbol='back', command=lambda: self.turn(-1))
        self.prev.pack(side='left', padx=4)
        self.next = t.Button(row, text='Next note', command=lambda: self.turn(1))
        self.next.pack(side='left', padx=4)
        self.turn(0)

    def turn(self, step):
        self.page += step
        notes = self.kit.notes
        number = f'NOTE {self.page+1} OF {len(NOTES)}' if notes else 'YOUR FIRST NOTE'
        self.letter.itemconfigure(self.number, text=number)
        self.letter.itemconfigure(self.text, text=notes[self.page] if notes else
                                  'A sealed bottle can turn up with any catch. Collect ten to read the whole story.')
        self.prev.state(['disabled' if self.page == 0 else '!disabled'])
        self.next.state(['disabled' if self.page+1 >= len(notes) else '!disabled'])
