"""Retained Tk canvas scenery. Only moving elements change between frames."""
import math
import random
import tkinter as tk

from . import LOCATIONS


WIDTH, HEIGHT = 520, 244
INK = '#10283F'
ACCENTS = {'common': '#85E2DE', 'uncommon': '#A5E672', 'rare': '#D4AEFF', 'legendary': '#FFCC60'}


class Scene(tk.Canvas):
    def __init__(self, parent):
        super().__init__(parent, width=WIDTH, height=HEIGHT, highlightthickness=0, bg=INK)
        self.background = self.caption = self.catch = None

    def box(self, x, y, w, h, color, tag=''):
        return self.create_rectangle(x, y, x + w, y + h, width=0, fill=color, tags=tag)

    def landscape(self, place, period):
        self.delete('all')
        self.background = (place, period)
        self.caption = self.catch = None
        day = period == 'day'
        rng = random.Random(17)
        sky = (['#55ACD6', '#6BBCE0', '#83CCE7', '#9EDCEC', '#B6E6ED', '#F8E6BC'] if day else
               ['#101D46', '#1C2C5B', '#27376B', '#424579', '#67578B', '#956F97'])
        for i, color in enumerate(sky):
            self.box(0, 18 * i, WIDTH, 18, color)
        if not day:
            for _ in range(46):
                self.box(rng.randrange(WIDTH), rng.randrange(78), 2, 2, '#E5E7FF')
        self.create_oval(394, 23, 438, 67, fill='#FFE096' if day else '#F4F4DC', width=0)
        if not day:
            self.create_oval(404, 20, 440, 56, fill=sky[1], width=0)
        for x, y in [(31, 49), (247, 21), (447, 64)]:
            cloud = '#EDF9F9' if day else '#4F5789'
            for dx, dy, w, h in [(0, 0, 70, 5), (12, -5, 44, 5), (21, -10, 22, 5)]:
                self.box(x + dx, y + dy, w, h, cloud)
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
            self.create_polygon(275, 98, 302, 98, 295, 105, 281, 105, fill=INK)
            self.create_polygon(277, 95, 290, 70, 290, 95, fill='#FBF3D4')
            self.create_polygon(293, 79, 301, 95, 293, 95, fill='#EA7953')

        water = {'dock': ['#399CAE', '#26869F', '#1D7291', '#185C7D'],
                 'reef': ['#23BABA', '#13A8A9', '#148F96', '#117780'],
                 'deep_water': ['#2D83B2', '#206B9C', '#1C5488', '#163F76']}[place]
        if not day:
            water = ['#37578A', '#284571', '#1A365F', '#142D52']
        for i, color in enumerate(water):
            self.box(0, 108 + i * 34, WIDTH, 34, color)
        self.box(0, 108, WIDTH, 2, '#B6E7ED' if day else '#899BCD')
        self.wave_offsets = [0, 0, 0]
        for i in range(60):
            self.box(rng.randrange(-10, WIDTH), rng.randrange(112, HEIGHT), rng.randint(6, 30), 2,
                     ('#79D8DA' if day else '#5374AC') if i % 2 else water[-1], f'wave{i % 3}')
        for i in range(10):
            self.box(405 + rng.randrange(-14, 14), 112 + i * 5, rng.randrange(8, 32), 2,
                     '#FFE3A2' if day else '#A1B8E3', 'wave1')
        for x, y in [(207, 50), (246, 62), (268, 43)]:
            self.create_line(x - 7, y, x, y + 4, x + 7, y, width=2, fill=INK, tags='birds')
        self.bird_offset = 0
        self.next_drift = 0
        if place == 'dock':
            for x in (18, 102):
                self.box(x, 157, 15, 65, '#603F40')
                self.box(x, 157, 5, 62, '#956046')
                self.box(x - 1, 197, 17, 5, '#375B64')
            for i in range(4):
                self.box(0, 155 + i * 6, 135, 5, '#D99459')
                self.box(0, 160 + i * 6, 135, 1, '#905033')
            self.box(0, 179, 135, 9, '#663D37')
        else:
            self.create_polygon(0, 155, 157, 155, 124, 192, 5, 192, fill=INK)
            self.create_polygon(0, 155, 157, 155, 142, 169, 0, 169, fill='#EB704F')
            self.box(0, 150, 160, 5, '#FFE1A5')
            self.box(4, 210, 131, 3, '#68AFBF')
        self.box(29, 142, 36, 16, '#EB704F')
        self.box(27, 138, 40, 6, '#FEF7DA')
        self.box(43, 143, 7, 5, INK)
        self.create_line(80, 161, 138, 93, 173, 77, 201, 75, width=5, smooth=True, fill=INK)
        self.create_line(79, 161, 103, 133, width=8, fill='#9C5637')
        self.create_oval(96, 130, 117, 151, width=4, outline=INK, fill='#FFBE54')
        self.string = self.create_line(0, 0, 0, 0, 0, 0, fill='#FFF4D3', width=2, smooth=True)
        self.ripple = self.create_oval(0, 0, 0, 0, outline='#ACE6EE', width=2)
        self.float_top = self.box(0, 0, 6, 8, '#FF684B')
        self.float_body = self.box(0, 0, 14, 9, '#FFF6D9')
        self.float_base = self.box(0, 0, 14, 6, '#F04C36')
        self.box(10, 10, 175, 27, INK)
        self.label = self.create_text(21, 23, anchor='w', fill='white', font=('Segoe UI', 9, 'bold'))

    def show_catch(self, fish, tier):
        self.box(150, 60, 240, 128, INK, 'catch')
        self.box(150, 60, 240, 4, ACCENTS[tier], 'catch')
        self.create_text(270, 82, text=tier.upper(), font=('Segoe UI', 9, 'bold'), tags='catch',
                         fill=ACCENTS[tier])
        # Pixel silhouette with a species-specific stripe color.
        stripe = ('#FC865C', '#FFBF4A', '#6697E7', '#DC77BF')[sum(map(ord, fish['species'])) % 4]
        colors = {'a': ACCENTS[tier], 'b': stripe, 'w': '#FFF2D9', 'k': INK}
        for y, row in enumerate(('.......bbb......', 'a....aabaaa.....', 'aa..aabaaabaa..',
                                 'abaaabaaaabaawa.', 'abaaaabaaaabaka.', 'aa..aabaabaaaaa.',
                                 'a....wwwwwwww...', '........bb......')):
            for x, char in enumerate(row):
                if char in colors:
                    self.box(222 + x * 6, 97 + y * 6, 6, 6, colors[char], 'catch')
        self.create_text(270, 165, text=f"{fish['species']}  •  {fish['size']:.1f} cm",
                         fill='white', font=('Segoe UI', 11, 'bold'), tags='catch')

    def drift(self, seconds):
        # Move distant objects less often to limit invalidation of the whole scene.
        if seconds < self.next_drift:
            return
        self.next_drift = seconds + 0.12
        for i, old in enumerate(self.wave_offsets):
            x = round((5 + 4 * i) * math.sin(seconds * (1 + i / 4)))
            if x != old:
                self.move(f'wave{i}', x - old, 0)
                self.wave_offsets[i] = x
        offset = round(28 * math.sin(seconds / 4))
        if offset != self.bird_offset:
            self.move('birds', offset - self.bird_offset, 0)
            self.bird_offset = offset

    def draw(self, game, seconds):
        if self.background != (game.location, game.period):
            self.landscape(game.location, game.period)
        caption = f'{LOCATIONS[game.location]}   {game.time_text}   {game.period.title()}'
        if caption != self.caption:
            self.itemconfigure(self.label, text=caption)
            self.caption = caption
        self.drift(seconds)
        fighting = game.phase == 'fight'
        x = 347 + round(43 * math.sin(seconds * 3)) if fighting else 337
        y = 169 + round(7 * math.sin(seconds * 10) if fighting else 3 * math.sin(seconds * 3))
        if game.phase in ('idle', 'caught'):
            x, y = 219, 123
        slack = 14 if not fighting else 16 - game.line['tension'] / 6
        self.coords(self.string, 201, 75, (201 + x) / 2, (75 + y) / 2 + slack, x, y - 18)
        r = 22 + round(6 * math.sin(seconds * 4))
        self.coords(self.ripple, x - r, y - 4, x + r, y + 5)
        self.coords(self.float_top, x - 3, y - 19, x + 3, y - 11)
        self.coords(self.float_body, x - 7, y - 11, x + 7, y - 4)
        self.coords(self.float_base, x - 7, y - 4, x + 7, y + 2)
        fish = game.line.get('fish') if game.phase == 'caught' else None
        if self.catch != fish:
            self.delete('catch')
            self.catch = fish
            if fish:
                tier = next((f['rarity'] for f in game.waters.fish if f['name'] == fish['species']), 'common')
                self.show_catch(fish, tier)
