"""Retained Tk canvas scenery. Only moving elements change between frames."""
import random
import tkinter as tk

from . import LOCATIONS
from .conditions import Conditions
from .tackle import SPOTS, SURFACE, Tackle


WIDTH, HEIGHT = 520, 244
INK = '#10283F'
ACCENTS = {'common': '#85E2DE', 'uncommon': '#A5E672', 'rare': '#D4AEFF', 'legendary': '#FFCC60'}


class Scene(tk.Canvas):
    def __init__(self, parent):
        super().__init__(parent, width=WIDTH, height=HEIGHT, highlightthickness=0, bg=INK, cursor='crosshair')
        self.background = self.caption = self.catch = None
        self.effect = None
        self.next_frame = 0

    def box(self, x, y, w, h, color, tag=''):
        return self.create_rectangle(x, y, x + w, y + h, width=0, fill=color, tags=tag)

    def landscape(self, game):
        place, period = game.location, game.period
        self.delete('all')
        self.background = (place, period)
        self.caption = self.catch = None
        day = period == 'day'
        rng = random.Random(17)
        self.conditions = Conditions(self, game)
        shore = '#367B83' if day else '#273955'
        if place == 'dock':
            self.create_polygon(0, 75, 44, 61, 92, 78, 131, 74, 242, 110, 0, 110, fill=shore)
            self.create_polygon(330, 110, 430, 94, 447, 80, 496, 82, 520, 73, 520, 110, fill=shore)
            for x in (2, 42, 80, 118):
                y = rng.randint(80, 93)
                self.box(x, y, 32, 110 - y, '#F5C396' if day else INK)
                self.create_polygon(x - 3, y, x + 16, y - 11, x + 35, y, fill='#BC5251')
                for dx in (5, 19):
                    self.box(x + dx, y + 3, 6, 6, '#345369' if day else '#FFE38A')
            self.box(460, 48, 16, 41, '#F6E6CC')
            for y in (56, 72):
                self.box(460, y, 16, 8, '#EB6552')
            self.box(457, 47, 22, 4, INK)
            self.box(462, 37, 12, 10, '#FFE284')
            self.create_polygon(457, 37, 468, 28, 479, 37, fill=INK)
        elif place == 'reef':
            for x, y in [(92, 98), (412, 91)]:
                self.create_oval(x - 98, y, x + 100, y + 35, fill='#F4CE90', width=0)
                for dx in (-28, 15, 57):
                    top = y - rng.randrange(22, 47)
                    px = x + dx
                    self.create_line(px, y + 3, px - 9, top, fill='#754F46', width=5)
                    for side in (-1, 1):
                        for slope in (-9, 5):
                            self.create_polygon(px - 9, top, px - 9 + side * 17, top + slope - 6,
                                                px - 9 + side * 32, top + slope + 6, fill=shore)
        else:
            self.create_polygon(0, 108, 43, 93, 74, 96, 100, 85, 160, 108, fill=shore)

        water = {'dock': ['#399CAE', '#26869F', '#1D7291', '#185C7D'],
                 'reef': ['#23BABA', '#13A8A9', '#148F96', '#117780'],
                 'deep_water': ['#2D83B2', '#206B9C', '#1C5488', '#163F76']}[place]
        if not day:
            water = ['#37578A', '#284571', '#1A365F', '#142D52']
        for i, color in enumerate(water):
            self.box(0, 108 + i * 34, WIDTH, 34, color)
        self.box(0, 108, WIDTH, 2, '#B6E7ED' if day else '#899BCD')
        for i in range(42):
            self.box(rng.randrange(-10, WIDTH), rng.randrange(112, HEIGHT), rng.randint(6, 30), 2,
                     ('#79D8DA' if day else '#5374AC') if i % 2 else water[-1], f'wave{i % 3}')
        for i in range(10):
            self.box(405 + rng.randrange(-14, 14), 112 + i * 5, rng.randrange(8, 32), 2,
                     '#FFE3A2' if day else '#A1B8E3', 'reflection')
        self.conditions.horizon()
        if place == 'dock':
            for x in (18, 102):
                self.box(x, 157, 15, 65, '#603F40')
                self.box(x, 157, 5, 62, '#956046')
                self.box(x - 1, 197, 17, 5, '#375B64')
            for i in range(4):
                self.box(0, 155 + i * 6, 135, 5, '#D99459')
                self.box(0, 160 + i * 6, 135, 1, '#905033')
            self.box(0, 179, 135, 9, '#663D37')
            if not day:
                self.create_oval(1, 103, 44, 147, fill='#FFB344', stipple='gray50', width=0, tags='lantern')
                self.box(6, 96, 5, 60, INK)
                self.box(6, 96, 20, 5, INK)
                self.box(21, 99, 3, 15, INK)
                self.box(15, 112, 16, 24, INK)
                self.box(17, 116, 12, 16, '#FFAA36')
                self.box(20, 119, 6, 11, '#FFF0A1')
        else:
            self.create_polygon(0, 155, 157, 155, 124, 192, 5, 192, fill=INK)
            self.create_polygon(0, 155, 157, 155, 142, 169, 0, 169, fill='#EB704F')
            self.box(0, 150, 160, 5, '#FFE1A5')
            self.box(4, 210, 131, 3, '#68AFBF')
        self.box(29, 142, 36, 16, '#EB704F')
        self.box(27, 138, 40, 6, '#FEF7DA')
        self.box(43, 143, 7, 5, INK)
        self.tackle = Tackle(self)
        self.box(10, 10, 224, 27, INK)
        self.label = self.create_text(21, 23, anchor='w', fill='white', font=('Segoe UI', 9, 'bold'))
        self.box(10, 39, 107, 22, '#245572')
        self.create_text(21, 50, anchor='w', fill='#FFEABD', text=game.weather.upper(),
                         font=('Segoe UI', 9, 'bold'))

    def show_catch(self, fish, tier, best):
        self.box(130, 35, 280, 155, INK, 'catch')
        self.box(130, 35, 280, 4, ACCENTS[tier], 'catch')
        banner = tier.upper() + ('    •    New record!' if best else '')
        self.create_text(270, 56, text=banner, font=('Segoe UI', 10, 'bold'),
                         fill=ACCENTS[tier], tags='catch')
        # Pixel silhouette with a species-specific stripe color.
        stripe = ('#FC865C', '#FFBF4A', '#6697E7', '#DC77BF')[sum(map(ord, fish['species'])) % 4]
        colors = {'a': ACCENTS[tier], 'b': stripe, 'w': '#FFF2D9', 'k': INK}
        for y, row in enumerate(('.......bbb......', 'a....aabaaa.....', 'aa..aabaaabaa..',
                                 'abaaabaaaabaawa.', 'abaaaabaaaabaka.', 'aa..aabaabaaaaa.',
                                 'a....wwwwwwww...', '........bb......')):
            for x, char in enumerate(row):
                if char in colors:
                    self.box(222 + x * 6, 75 + y * 6, 6, 6, colors[char], 'catch')
        self.create_text(270, 142, text=fish['species'], fill='white',
                         font=('Segoe UI', 13, 'bold'), tags='catch')
        self.create_text(270, 167, text=f"{fish['size']:.1f} cm    •    {fish['value']} coins",
                         fill='#FFDE8F', font=('Segoe UI', 11, 'bold'), tags='catch')

    def splash(self, game, seconds):
        self.effect = (seconds, SPOTS[game.line.get('spot', 1)],
                       211 if game.phase == 'caught' else SURFACE)

    def draw(self, game, seconds, force=False):
        changed = (self.background != (game.location, game.period)
                   or self.conditions.weather != game.weather)
        if not force and not changed and seconds < self.next_frame:
            return False
        if changed:
            self.landscape(game)
        rules = game.config['animation']
        rate = min(30, rules['fight_fps']) if game.phase == 'fight' else min(15, rules['ambient_fps'])
        self.next_frame = seconds + 1/rate
        caption = f'{LOCATIONS[game.location]}   {game.time_text}   {game.period.title()}'
        if caption != self.caption:
            self.itemconfigure(self.label, text=caption)
            self.caption = caption
        self.conditions.drift(game, seconds)
        self.tackle.draw(game, seconds, self.effect)
        fish = game.line.get('fish') if game.phase == 'caught' else None
        if self.catch != fish:
            self.delete('catch')
            self.catch = fish
            if fish:
                tier = next((f['rarity'] for f in game.waters.fish if f['name'] == fish['species']), 'common')
                self.show_catch(fish, tier, game.line.get('new_record', False))
        return True
