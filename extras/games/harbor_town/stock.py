"""Inventory and exhibit views. Keep image references only for the visible art."""
import tkinter as tk
from tkinter import ttk

from ..pixel_studio.room import thumbnail
from ..shared import theme
from .samples import PRINTS
from .wharf import INK, TEAL, fish


ACTIONS = {'stand': 'Queue for sale', 'restaurant': 'Queue to cook',
           'gallery': 'Hang drawing', 'aquarium': 'Display fish'}


class Stock(ttk.Frame):
    def __init__(self, parent, game):
        super().__init__(parent, padding=(10, 5))
        self.game = game
        self.town = game.town
        self.placed = False
        header = ttk.Frame(self)
        header.pack(fill='x')
        self.available = theme.Button(header, command=lambda: self.show(False))
        self.available.pack(side='left')
        self.here = theme.Button(header, command=lambda: self.show(True))
        self.here.pack(side='left', padx=3)
        self.shop = theme.Button(header, kind='sand', command=self.purchase)
        self.shop.pack(side='right')
        body = ttk.Frame(self)
        body.pack(fill='x', pady=5)
        self.listing = tk.Listbox(body, width=21, height=6, font=('Segoe UI', 9),
                                  activestyle='none', borderwidth=0, highlightthickness=0,
                                  bg='#F6F0E4', selectbackground=TEAL, fg=INK, exportselection=False)
        self.listing.pack(side='left', fill='y')
        bar = ttk.Scrollbar(body, command=self.listing.yview)
        bar.pack(side='left', fill='y')
        self.listing.configure(yscrollcommand=bar.set)
        self.listing.bind('<<ListboxSelect>>', self.preview)
        self.preview_area = theme.Drawing(body, width=292, height=112, bg=INK, highlightthickness=0)
        self.preview_area.pack(side='right', padx=(6, 0))
        self.preview_area.bind('<Button-1>', self.pick_art)
        self.details = ttk.Label(self, foreground=INK)
        self.details.pack(anchor='w')
        self.move = theme.Button(self, kind='primary', command=self.transfer)
        self.move.pack(fill='x', pady=(5, 0))

    def selected(self):
        indices = self.listing.curselection()
        if indices:
            return self.keys[indices[0]]

    def show(self, placed, select=None):
        self.placed = placed
        self.name = self.game.name
        self.art = self.name == 'gallery'
        self.items = self.town.venues[self.name]['items']
        available = self.town.inventory.available('drawings' if self.art else 'fish')
        self.contents = self.items if placed else available
        self.keys = list(self.contents)
        self.available.configure(text=f'Available ({len(available)})')
        label = 'Queued' if self.name in ('stand', 'restaurant') else 'On display'
        self.here.configure(text=f'{label} ({len(self.items)}/{self.town.capacity(self.name)})')
        self.available.state(['!disabled' if placed else 'disabled'])
        self.here.state(['disabled' if placed else '!disabled'])
        rules = self.town.rules
        if self.art:
            self.shop.configure(text=f"Buy print · {rules['sample_art_cost']}")
        else:
            basic = rules['basic_fish']
            self.shop.configure(text=f"Buy {basic['name']} · {basic['cost']}")
        self.move.configure(text='Return to inventory' if placed else ACTIONS[self.name])
        self.listing.delete(0, 'end')
        for i, key in enumerate(self.keys, 1):
            if self.art:
                title = self.town.samples.get(key, f'Original · {key[:6]}')
            else:
                title = self.contents[key]['species']
            self.listing.insert('end', f'{i}. {title}')
        if self.keys:
            index = self.keys.index(select) if select in self.keys else 0
            self.listing.select_set(index)
            self.listing.see(index)
        self.preview()
        self.buttons()

    def buttons(self):
        if self.art:
            cost = self.town.rules['sample_art_cost']
            sold_out = len(self.town.samples) == len(PRINTS)
            if sold_out:
                self.shop.configure(text='All prints owned')
        else:
            cost = self.town.rules['basic_fish']['cost']
            sold_out = False
        self.shop.state(['disabled' if sold_out or self.town.wallet.coins < cost else '!disabled'])
        full = not self.placed and len(self.items) >= self.town.capacity(self.name)
        featured = self.art and self.placed and self.town.gallery.reserved(self.selected())
        if self.art and self.placed:
            self.move.configure(text='In exhibition' if featured else 'Return to inventory')
        self.move.state(['disabled' if full or not self.keys or featured else '!disabled'])

    def purchase(self):
        if self.game.running:
            key = self.town.buy_print() if self.art else self.town.buy_fish()
            if key:
                self.show(False, key)
                self.game.changed('Added to inventory. Select the item and choose where to use it.')

    def transfer(self):
        if not self.game.running:
            return
        key = self.selected()
        returning = self.placed
        operation = self.town.withdraw if returning else self.town.place
        if key and operation(self.name, key):
            self.show(self.placed if len(self.keys) > 1 else not self.placed, key)
            self.game.changed('Returned to inventory.' if returning else 'Stock updated.')

    def pick_art(self, event):
        x, y = event.x / self.preview_area.factor, event.y / self.preview_area.factor
        if self.art and self.game.running and x >= 82 and y >= 2:
            index = int((y-2)//36)*6 + int((x-82)//35)
            if index < len(self.items):
                self.show(True, list(self.items)[index])

    def picture(self, pixels, x, y, scale=1):
        image = thumbnail(self, pixels, theme.px(self, 32*scale))
        self.images.append(image)
        self.preview_area.create_image(x, y, image=image, anchor='nw')

    def preview(self, event=None):
        view = self.preview_area
        view.delete('all')
        self.images = []
        key = self.selected()
        rules = self.town.rules
        if self.art:
            for i in range(self.town.capacity(self.name)):
                x, y = 82+i%6*35, 2+i//6*36
                view.create_rectangle(x, y, x+32, y+32, fill='#294d61', width=0)
            for i, (uid, drawing) in enumerate(self.items.items()):
                x, y = 82+i%6*35, 2+i//6*36
                frame = self.town.gallery.frame(uid)
                if frame:
                    view.create_rectangle(x-1,y-1,x+33,y+33,outline=frame['color'],width=2)
                self.picture(drawing, x, y)
            if key:
                frame = self.town.gallery.frame(key)
                if frame:
                    view.create_rectangle(4,19,78,93,fill=frame['color'],outline=theme.PAPER)
                self.picture(self.contents[key], 9, 24, 2)
            rate = self.town.gallery.income(key)
            description = f'Earns +{rate} when displayed' if key else 'Save in Pixel Studio or buy a print.'
            if self.placed:
                self.buttons()
            description += f"    •    Wall earns {self.town.display_income(self.name)} / 10 min"
        elif key:
            item = self.contents[key]
            fish(view, 142, 49, 12, '#f6ac59' if key == next(iter(self.items), None) else '#5ed3cb')
            view.create_text(146, 95, text=f"{item['species']}   ·   {item['size']:g} cm",
                             fill='white', font=('Segoe UI', 10, 'bold'))
            if self.name == 'aquarium':
                description = f"Each fish earns {rules['fish_income_per_10_min']} coins / 10 min on display."
            else:
                bonus = item['value'] * self.town.plans[self.name]['fish_percent'] // 100
                description = f'One fish per customer in queue order. This fish adds {bonus} coins.'
        else:
            fish(view, 142, 40, 8, '#7495a1')
            view.create_text(146, 86, text='No fish here yet', fill='white')
            description = 'Keep a catch in Deep Catch or buy a basic fish here.'
        self.details.configure(text=description)
