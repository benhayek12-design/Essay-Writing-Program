"""Harbor Town controls. The only gameplay timer belongs to the active shift."""
import math
import time
from tkinter import ttk

from ..base_game import BaseGame
from ..shared import theme
from .economy import Town
from .stock import Stock
from .wharf import INK, TEAL, WIDTH, Wharf


ABOUT = {
    'stand': 'Local stock sells automatically. Queue extra fish for a bonus on the next sales.',
    'gallery': 'Hang your Pixel Studio originals or shop prints. Every picture earns coins over time.',
    'restaurant': 'Serve meals from local stock. Queue your own fish for a cooking bonus.',
    'aquarium': 'Display fish to earn extra coins over time. You can take them back at any time.',
}


class Game(BaseGame):
    instructions = (
        'Start a shift, then click a waterfront building. The free stand serves local customers '
        'automatically. Raising prices attracts fewer customers. Hire staff and upgrade to serve more.\n\n'
        'Select an available item and use the button below it. A customer consumes the first queued '
        'fish. Visit Queued or On display to return unsold fish or exhibits. Each gallery picture and '
        'aquarium fish pays while displayed. Click a picture on the wall to inspect it.\n\n'
        'Income stops on pause, focus loss or leaving town. Click Resume to continue.'
    )

    def __init__(self, host, key):
        super().__init__(host, key)
        self.previous_min = host.root.minsize()
        self.panel.place_forget()
        self.select('stand')
        self.status.set('Click Start to open the stand. Then choose a building on the waterfront.')
        self.frame.update_idletasks()
        host.root.minsize(host.root.winfo_reqwidth(), host.root.winfo_reqheight())

    def build(self, parent):
        self.town = Town(self.progress, self.host.settings[self.key])
        self.wharf = Wharf(parent, self.select)
        self.wharf.pack(pady=(0, 6))
        holder = ttk.Frame(parent)
        holder.pack(fill='x')
        holder.rowconfigure(0, minsize=theme.px(parent, 216))
        holder.columnconfigure(0, minsize=theme.px(parent, WIDTH), weight=1)
        self.body = ttk.Frame(holder)
        self.body.grid(sticky='nsew')
        self.manage = ttk.Frame(self.body, padding=(8, 5))
        self.manage.pack(side='left', fill='both', expand=True)
        self.title = ttk.Label(self.manage, font=('Segoe UI', 12, 'bold'), foreground=INK)
        self.title.pack(anchor='w')
        self.about = ttk.Label(self.manage, wraplength=theme.px(parent, 332), justify='left')
        self.about.pack(anchor='w', pady=3)
        self.unlock = theme.Button(self.manage, kind='coral', command=self.open_building)
        self.controls = ttk.Frame(self.manage)
        pricing = ttk.Frame(self.controls)
        pricing.pack(fill='x')
        self.minus = theme.Button(pricing, text='−', width=3, command=lambda: self.adjust(-1))
        self.minus.pack(side='left')
        self.price = ttk.Label(pricing, width=10, anchor='center', foreground=TEAL)
        self.price.pack(side='left')
        self.plus = theme.Button(pricing, text='+', width=3, command=lambda: self.adjust(1))
        self.plus.pack(side='left')
        self.traffic = ttk.Label(pricing)
        self.traffic.pack(side='right')
        self.purchases = {}
        for group in ('staff', 'upgrades'):
            button = theme.Button(self.controls, command=lambda group=group: self.improve(group))
            button.pack(fill='x', pady=(5, 0))
            self.purchases[group] = button
        self.levels = ttk.Label(self.controls, foreground=TEAL)
        self.levels.pack(anchor='w', pady=4)
        self.stock = Stock(self.body, self)
        self.locked = ttk.Label(self.body, anchor='center', wraplength=theme.px(parent, 380), foreground=TEAL)
        self.feedback = ttk.Label(parent, foreground=TEAL, anchor='center')
        self.feedback.pack(fill='x')

    def select(self, name):
        if self.mode == 'paused':
            return
        self.name = name
        plan = self.town.plans[name]
        self.wharf.paint(self.town, name)
        self.about.configure(text=ABOUT[name])
        self.feedback.configure(text='')
        if name in self.town.venues:
            self.locked.pack_forget()
            self.unlock.pack_forget()
            self.controls.pack(fill='x', pady=3)
            self.stock.pack(side='right', fill='y')
            self.stock.show(bool(self.town.venues[name]['items']))
            self.describe()
        else:
            self.controls.pack_forget()
            self.stock.pack_forget()
            self.title.configure(text=plan['name'])
            self.unlock.configure(text=f"Open for {plan['cost']:,} coins")
            self.unlock.pack(fill='x', pady=12)
            rate = plan['customers_per_10_min'] * plan['price']
            self.locked.configure(text=f"Opening price   {plan['price']} coins\n"
                                       f"Base income   {rate} coins / 10 min\n"
                                       f"Starting capacity   {plan['slots']} items")
            self.locked.pack(side='right', fill='both', expand=True, padx=50)
        self.refresh()

    def describe(self):
        name = self.name
        plan = self.town.plans[name]
        venue = self.town.venues[name]
        self.title.configure(text=f"{plan['name']}    ·    {self.town.rate(name):,.0f} coins / 10 min")
        self.price.configure(text=f"{venue['price']} coins")
        self.traffic.configure(text=f'{self.town.customers(name):.1f} customers / 10 min')
        for group, button in self.purchases.items():
            item = self.town.next_purchase(name, group)
            if item:
                verb = 'Hire' if group == 'staff' else 'Build'
                effect = f"+{item['customers']} visitors"
                if 'slots' in item:
                    effect += f", +{item['slots']} slots"
                title = f"{verb} {item['name']} · {item['cost']:,}  ({effect})"
            else:
                title = 'All staff hired' if group == 'staff' else 'Fully upgraded'
            button.configure(text=title)
        self.levels.configure(text=f"Staff   {venue['staff']}/{len(plan['staff'])}       "
                                   f"Upgrades   {venue['upgrades']}/{len(plan['upgrades'])}")

    def refresh(self):
        town = self.town
        coins = town.wallet.coins
        if self.running:
            minutes, seconds = divmod(town.state['seconds'], 60)
            self.status.set(f"Shift {minutes:02}:{seconds:02}   +{town.state['earned']:,}"
                            f"      •      Town earns {sum(map(town.rate, town.venues)):,.0f} / 10 min")
        plan = town.plans[self.name]
        if self.name not in town.venues:
            self.unlock.state(['!disabled' if coins >= plan['cost'] else 'disabled'])
            self.feedback.configure(text=f"Need {max(0, plan['cost']-coins):,} more coins."
                                    if coins < plan['cost'] else 'Ready to open.')
            return
        price = town.venues[self.name]['price']
        self.minus.state(['disabled' if price <= plan['min_price'] else '!disabled'])
        self.plus.state(['disabled' if price >= plan['max_price'] else '!disabled'])
        for group, button in self.purchases.items():
            choice = town.next_purchase(self.name, group)
            button.state(['!disabled' if choice and coins >= choice['cost'] else 'disabled'])
        self.stock.buttons()

    def open_building(self):
        if self.running and self.town.open(self.name):
            self.select(self.name)
            self.changed('Open for business.')

    def adjust(self, change):
        if self.running and self.town.set_price(self.name, self.town.venues[self.name]['price'] + change):
            self.changed('Higher prices bring fewer customers. The estimate excludes queued fish.')

    def improve(self, group):
        if self.running and self.town.buy(self.name, group):
            self.stock.show(self.stock.placed, self.stock.selected())
            self.changed('New capacity and customer estimates are shown above.')

    def checkpoint(self):
        try:
            self.save()
        except OSError as exc:
            self.host.notice.configure(text=f'Progress is in memory. Could not save. {exc}')

    def changed(self, message):
        self.feedback.configure(text=message)
        self.describe()
        self.refresh()
        self.checkpoint()

    def on_start(self):
        self.refresh()
        self.last_tick = time.monotonic()
        self.later(1000, self.tick)

    def tick(self):
        if not self.running:
            return
        now = time.monotonic()
        remaining = 1 - (now - self.last_tick)
        if remaining > 0:
            self.later(math.ceil(remaining * 1000), self.tick)
            return
        self.last_tick = now
        sales = self.town.tick()
        if self.name in sales:
            species, bonus = sales[self.name]
            self.feedback.configure(text=f'{species} served. Earned {bonus} extra coins.')
            if self.stock.placed:
                self.stock.show(True, self.stock.selected())
            else:
                self.stock.here.configure(text=f'Queued ({len(self.stock.items)}/{self.town.capacity(self.name)})')
        self.refresh()
        if sales or self.town.state['seconds'] % 30 == 0:
            self.checkpoint()
        self.later(1000, self.tick)

    def confirm_restart(self):
        self.pause()
        self.show_panel('Start a new shift? This clears only the shift clock and earnings counter. '
                        'You keep your coins, town, stock and exhibits.',
                        [('Restart shift', self.restart), ('Cancel', self.help)])

    def on_restart(self):
        self.town.restart_shift()
        self.feedback.configure(text='New shift started.')

    def leave(self):
        super().leave()
        self.host.root.minsize(*self.previous_min)
