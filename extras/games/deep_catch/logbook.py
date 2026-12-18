"""The collection also acts as a field guide before a species is caught."""
from tkinter import ttk

from . import LOCATIONS
from ..shared import theme


class Logbook(ttk.Frame):
    def __init__(self, parent, fishing):
        super().__init__(parent)
        self.fishing = fishing
        self.heading = ttk.Label(self, font=('Segoe UI', 12, 'bold'), foreground=theme.NAVY)
        self.heading.pack(anchor='w')
        ttk.Label(self, text='Teal fish are biting here now.', foreground=theme.TEAL).pack(anchor='w', pady=(0, 6))
        body = ttk.Frame(self)
        body.pack(fill='x')
        self.table = ttk.Treeview(body, columns=('fish', 'count', 'largest'), show='headings',
                                  selectmode='browse', height=10)
        for key, title, width in [('fish', 'Species', 150), ('count', 'Caught', 62), ('largest', 'Best cm', 72)]:
            anchor = 'w' if key == 'fish' else 'center'
            self.table.heading(key, text=title, anchor=anchor)
            self.table.column(key, width=theme.px(self, width), anchor=anchor)
        scroll = ttk.Scrollbar(body, orient='vertical', command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        self.table.pack(fill='both', expand=True)
        self.table.tag_configure('active', foreground='#006E6C', background='#D9F4EE')
        self.table.tag_configure('other', foreground='#475569')
        self.details = ttk.Label(self, foreground=theme.NAVY, justify='left', wraplength=theme.px(self, 300),
                                 anchor='w', width=1)
        self.details.pack(fill='both', expand=True, pady=(5, 0))
        self.fish = {fish['name']: fish for fish in fishing.waters.fish}
        for name in self.fish:
            self.table.insert('', 'end', iid=name)
        self.table.bind('<<TreeviewSelect>>', self.describe)
        self.details.configure(text='Select a species for its habitat and value.')
        self.legends = [name for name, entry in self.fish.items() if entry['rarity'] == 'legendary']
        self.hunt = theme.Button(self, text='Legendary hunt', symbol='anchor', kind='sand',
                                 command=self.clue, height=27)
        self.hunt.pack(fill='x', pady=(5, 0))
        self.update_entries()

    def clue(self):
        selected = self.table.selection()
        i = self.legends.index(selected[0])+1 if selected and selected[0] in self.legends else 0
        name = self.legends[i % len(self.legends)]
        self.table.selection_set(name)
        self.table.see(name)
        self.describe()

    def describe(self, event=None):
        if not self.table.selection():
            return
        fish = self.fish[self.table.selection()[0]]
        low, high = fish['cm']
        hours = {'day': 'Day only', 'night': 'Night only', 'both': 'All day'}[fish['active']]
        if fish['rarity'] == 'legendary':
            clue = ('Search the reef beyond the coral.' if fish['location'] == 'reef'
                    else 'Follow the current into deep water.')
            self.details.configure(text=f"{clue} Try the Moon jig.\n"
                                        f"{hours}  ·  {low}–{high} cm  ·  {fish['value']} coins")
            return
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
