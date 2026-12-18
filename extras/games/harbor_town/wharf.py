"""A small, static waterfront. Repaint only after a selection or an opening."""
from ..shared import theme


INK = theme.NAVY
TEAL = theme.TEAL
CREAM = '#fff4d5'
WIDTH = 856
BAY = WIDTH // 4


def fish(canvas, x, y, scale, color):
    def block(a, b, w, h, fill):
        canvas.create_rectangle(x+a*scale, y+b*scale, x+(a+w)*scale, y+(b+h)*scale,
                                fill=fill, width=0)

    block(-6, -1, 9, 3, color)
    block(-4, -2, 5, 5, color)
    block(3, 0, 2, 1, color)
    block(5, -1, 1, 3, color)
    block(6, -2, 1, 5, color)
    block(-4, -1, 1, 1, INK)
    block(-3, 1, 4, 1, CREAM)


class Wharf(theme.Drawing):
    def __init__(self, parent, select):
        super().__init__(parent, width=WIDTH, height=151, highlightthickness=0,
                         cursor='hand2', bg='#a3deed')
        self.bind('<Button-1>', lambda event: select(self.names[int(event.x/self.factor) // BAY])
                  if 0 <= event.x < WIDTH*self.factor else None)

    def block(self, x, y, w, h, color):
        self.create_rectangle(x, y, x+w, y+h, fill=color, width=0)

    def paint(self, town, selected):
        self.delete('all')
        self.names = list(town.plans)
        rect = self.block
        rect(0, 36, WIDTH, 30, '#c2ebeb')
        rect(0, 57, WIDTH, 21, '#fce4b0')
        self.create_oval(161, 9, 201, 49, fill='#ffdc81', width=0)
        for x, y in [(23, 26), (236, 16), (409, 35), (592, 14), (787, 19)]:
            rect(x, y, 54, 6, '#fff6df')
            rect(x+9, y-5, 31, 5, '#fff6df')
            rect(x+17, y-10, 13, 5, '#fff6df')
        for x in range(-20, WIDTH, 56):
            h = 8 + x % 31
            rect(x, 82-h, 68, h, '#76aba8')
            rect(x+8, 76-h, 39, 6, '#76aba8')
            rect(x+11, 83-h//2, 58, h//2, '#46898a')
        rect(0, 79, WIDTH, 49, '#42b5bf')
        rect(0, 108, WIDTH, 20, '#2e8fa6')
        for x in range(3, WIDTH, 16):
            rect(x, 82+x*5 % 41, 5+x % 16, 2, '#8ddad3')
        for i, name in enumerate(self.names):
            plan = town.plans[name]
            x = i*BAY + BAY//2
            owned = name in town.venues
            self.building(name, x, owned)
            chosen = name == selected
            rect(x-BAY//2, 122, BAY-1, 29, TEAL if chosen else INK)
            label = plan['name'] + ('   •   Open' if owned else f"   •   {plan['cost']:,} coins")
            self.create_text(x, 136, text=label, font=('Segoe UI', 10, 'bold'),
                             fill='#ffe397' if chosen else '#f5f9fb')
            if chosen:
                rect(x-BAY//2, 147, BAY-1, 4, '#ffc459')

    def building(self, name, x, owned):
        rect = self.block
        trim = INK if owned else '#496373'
        wall = CREAM if owned else '#d2ded8'
        glass = '#45b9c5' if owned else '#8eacb4'
        red = '#d95a41' if owned else '#6b8592'
        gold = '#ffbb4a' if owned else '#a6b9bd'
        for dx in (-69, -34, 26, 61):
            rect(x+dx, 96, 8, 21, trim)
        rect(x-84, 96, 168, 9, trim)
        rect(x-84, 96, 168, 4, '#cf9061')
        for dx in (-93, 82):
            rect(x+dx, 90, 10, 20, '#31566a')
            rect(x+dx-1, 89, 12, 4, wall)
        if name == 'stand':
            rect(x-54, 54, 108, 42, trim)
            rect(x-49, 56, 98, 21, glass)
            rect(x-62, 77, 124, 19, gold)
            for dx in (-50, -14, 22):
                rect(x+dx, 81, 28, 10, '#ac6642')
                fish(self, x+dx+14, 85, 2, wall)
            for i in range(9):
                color = red if i % 2 == 0 else wall
                rect(x-63+i*14, 39, 14, 17, color)
                rect(x-61+i*14, 56, 10, 4, color)
            rect(x-30, 17, 60, 22, trim)
            fish(self, x, 26, 3, gold)
        elif name == 'gallery':
            rect(x-63, 35, 126, 61, wall)
            for i in range(7):
                rect(x-70+i*9, 34-i*4, 140-i*18, 5, trim)
            rect(x-65, 39, 130, 4, gold)
            rect(x-14, 53, 28, 43, trim)
            rect(x-10, 57, 20, 27, glass)
            for dx in (-53, 21):
                rect(x+dx, 51, 32, 34, trim)
                rect(x+dx+4, 55, 24, 26, glass)
                rect(x+dx+6, 59, 8, 8, gold)
                rect(x+dx+4, 73, 24, 8, red)
                rect(x+dx+16, 67, 12, 6, red)
        elif name == 'restaurant':
            rect(x-48, 17, 16, 25, trim)
            rect(x-51, 13, 22, 6, red)
            rect(x-63, 48, 126, 48, wall)
            for i in range(5):
                rect(x-72+i*6, 48-i*5, 144-i*12, 5, red)
            rect(x-72, 52, 144, 5, trim)
            rect(x-13, 61, 26, 35, trim)
            for dx in (-55, 21):
                rect(x+dx, 62, 34, 27, trim)
                for col in (3, 18):
                    rect(x+dx+col, 65, 13, 18, gold)
            rect(x-32, 33, 64, 13, trim)
            for dx in (-17, 0, 17):
                rect(x+dx-4, 36, 8, 7, gold)
        else:
            for i in range(5):
                rect(x-59+i*8, 45-i*6, 118-i*16, 7, trim)
                rect(x-51+i*8, 47-i*6, 102-i*16, 5, glass)
            rect(x-68, 48, 136, 48, trim)
            rect(x-60, 54, 120, 34, glass)
            fish(self, x-25, 67, 4, gold)
            fish(self, x+26, 75, 3, wall)
            for dx in (-55, 10, 51):
                rect(x+dx, 75, 4, 13, TEAL)
                rect(x+dx+4, 81, 4, 7, TEAL)
