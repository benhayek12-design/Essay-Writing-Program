"""The collection also acts as a field guide before a species is caught."""
from tkinter import ttk

from . import LOCATIONS


class Logbook(ttk.Frame):
    def __init__(self, parent, fishing):
        super().__init__(parent, padding=(16, 0, 0, 0))
        self.fishing = fishing
        self.heading = ttk.Label(self, font=('Segoe UI', 12, 'bold'), foreground='#183555')
        self.heading.pack(anchor='w')
        ttk.Label(self, text='Teal fish are biting here now.', foreground='#126D69').pack(anchor='w', pady=(0, 6))
        body = ttk.Frame(self)
        body.pack(fill='both', expand=True)
        self.table = ttk.Treeview(body, columns=('fish', 'count', 'largest'), show='headings',
                                  selectmode='browse', height=12)
        for key, title, width in [('fish', 'Species', 135), ('count', 'Caught', 60), ('largest', 'Best cm', 68)]:
            anchor = 'w' if key == 'fish' else 'center'
            self.table.heading(key, text=title, anchor=anchor)
            self.table.column(key, width=width, anchor=anchor)
        scroll = ttk.Scrollbar(body, orient='vertical', command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        self.table.pack(fill='both', expand=True)
        self.table.tag_configure('active', foreground='#006E6C', background='#D9F4EE')
        self.table.tag_configure('other', foreground='#475569')
        self.details = ttk.Label(self, foreground='#354B64', justify='left')
        self.details.pack(anchor='w', pady=(8, 0))
        self.fish = {fish['name']: fish for fish in fishing.waters.fish}
        for name in self.fish:
            self.table.insert('', 'end', iid=name)
        self.table.bind('<<TreeviewSelect>>', self.describe)
        self.details.configure(text='Select a fish for its habitat,\nsize range and sale price.')
        self.update_entries()

    def describe(self, event=None):
        if not self.table.selection():
            return
        fish = self.fish[self.table.selection()[0]]
        low, high = fish['cm']
        hours = {'day': 'Day only', 'night': 'Night only', 'both': 'All day'}[fish['active']]
        self.details.configure(text=f"{fish['rarity'].title()}  ·  {LOCATIONS[fish['location']]}  ·  {hours}\n"
                                    f"{low}–{high} cm  ·  {fish['value']} coins")

    def update_entries(self, landed=None):
        game = self.fishing
        self.heading.configure(text=f'Collection   {len(game.log)} / {len(self.fish)}')
        for name, fish in self.fish.items():
            entry = game.log.get(name)
            current = fish['location'] == game.location and fish['active'] in ('both', game.period)
            values = (name, entry['count'] if entry else 0, f"{entry['largest']:.1f}" if entry else '—')
            self.table.item(name, values=values, tags=('active' if current else 'other',))
        if landed in self.fish:
            self.table.selection_set(landed)
            self.table.see(landed)
