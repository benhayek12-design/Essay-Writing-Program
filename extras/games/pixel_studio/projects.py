"""Project chooser shown before starting or switching a drawing."""
import tkinter as tk
from tkinter import ttk

from ..shared import theme
from .commissions import BRIEFS, PALETTE
from .prompts import prompt


def harbor_stamp(parent, scale):
    """A small, static harbor illustration on the project board."""
    rows = (
        '...................gggg.........',
        '.............www..gggggg........',
        '......k..........gggggggg.......',
        '.....krk.........gggggggg.......',
        '.....www..........gggggg....ww..',
        '....kkkkk..........gggg.........',
        '.....rrr........................',
        '.....www...............w........',
        '....rrrrr.............ww........',
        '...kkkwkkk...........wwww.......',
        'kkkkkkkkkkkk........kkkkkk......',
        'bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb',
        'bbbaaaabbbbbbbaabbbgggbbbbaaabbb',
        'bbbbbbbbbaabbbbbbbgggggbbbbbbbbb',
    )
    colors = dict(zip('.gwrkab', ('Lilac', 'Sun', 'Snow', 'Coral', 'Ink', 'Foam', 'Sea')))
    image = tk.PhotoImage(master=parent, width=32, height=len(rows))
    image.put(' '.join('{' + ' '.join(PALETTE[colors[ch]] for ch in row) + '}' for row in rows))
    return image.zoom(scale)


def show_projects(game):
    studio = game.studio
    panel = game.panel
    for widget in panel.winfo_children():
        widget.destroy()
    left = ttk.Frame(panel)
    left.pack(side='left', fill='both', expand=True)
    details = ttk.Frame(panel, padding=(22, 0, 0, 0))
    details.pack(side='right', fill='both', expand=True)
    stamp = harbor_stamp(details, max(4, min(8, game.cell // 2)))
    banner = ttk.Label(details, image=stamp)
    banner.image = stamp
    banner.pack(anchor='w')
    title = ttk.Label(details, font=('Segoe UI', 15, 'bold'), foreground=theme.NAVY)
    title.pack(anchor='w', pady=(10, 2))
    reward = ttk.Label(details, foreground=theme.TEAL, font=('Segoe UI', 10, 'bold'))
    reward.pack(anchor='w', pady=(0, 10))
    rules = ttk.Label(details, justify='left', wraplength=game.sidebar_width)
    rules.pack(anchor='w')
    ttk.Label(details, text='Switching projects keeps your current drawing.',
              foreground='#505967', wraplength=game.sidebar_width).pack(anchor='w', pady=12)

    listing = ttk.Treeview(left, columns=('title', 'coins'), show='headings', selectmode='browse')
    listing.heading('title', text='Project', anchor='w')
    listing.heading('coins', text='Coins', anchor='center')
    listing.column('title', width=theme.px(left, 200), minwidth=theme.px(left, 140))
    listing.column('coins', width=theme.px(left, 75), minwidth=theme.px(left, 60),
                   anchor='center', stretch=False)
    scroll = ttk.Scrollbar(left, orient='vertical', command=listing.yview)
    listing.configure(yscrollcommand=scroll.set)
    scroll.pack(side='right', fill='y')
    listing.pack(fill='both', expand=True)
    listing.insert('', 'end', iid='free', values=('Free draw', '—'))
    daily = prompt(studio.progress)
    listing.insert('', 'end', iid='daily', tags=('prompt',),
                   values=('Daily  ·  ' + daily.title, 'Done' if studio.daily_done else studio.settings['daily_coins']))
    listing.tag_configure('prompt', foreground=theme.TEAL, background=theme.FOAM)
    for brief in BRIEFS:
        payout = brief.reward(studio.settings, studio.completed)
        listing.insert('', 'end', iid=brief.key, values=(brief.title, payout))

    def select(event=None):
        if not listing.selection() or game.mode != 'ready':
            return
        studio.project = listing.selection()[0]
        brief = studio.brief
        if brief is None:
            title.configure(text='Free draw')
            reward.configure(text='No requirements')
            rules.configure(text='Draw anything you like. Save a copy for your collection '
                                 'and export a crisp 512 × 512 PNG.')
        else:
            title.configure(text=brief.title)
            kind = studio.kind
            reward.configure(text=f'{kind}  ·  {studio.reward} coins')
            lines = [text for _, text, _ in brief.evaluate(studio.grid.pixels)]
            tip = ('Resets at 06:00 on the shared fishing and town clock. Only these rules count.\n\n'
                   if brief.key == 'daily' else 'Meet all requirements\n\n')
            rules.configure(text=tip + '\n'.join('•  ' + line for line in lines))

    listing.selection_set(studio.project)
    listing.focus(studio.project)
    listing.see(studio.project)
    listing.bind('<<TreeviewSelect>>', select)
    select()
    panel.place(relwidth=1, relheight=1)
    panel.lift()
    listing.focus_set()
    return listing
