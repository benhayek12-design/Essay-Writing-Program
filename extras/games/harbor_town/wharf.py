"""Retain the shops, sky and pier. Update the crowd and weather once per town tick."""
from ..shared import theme
from .crowd import Crowd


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
        super().__init__(parent, width=WIDTH, height=198, highlightthickness=0,
                         cursor='hand2', bg='#a3deed')
        self.signature = None
        self.crowd = Crowd(self)
        self.bind('<Button-1>', lambda event: select(self.names[int(event.x/self.factor) // BAY])
                  if 0 <= event.x < WIDTH*self.factor else None)

    def block(self, x, y, w, h, color):
        self.create_rectangle(x, y, x+w, y+h, fill=color, width=0)

    def paint(self, town, selected):
        self.names = list(town.plans)
        key = (town.night, town.events.active, tuple(town.venues), tuple(town.decor.items()), selected)
        if self.signature != key:
            self.signature = key
            self.delete('all')
            self.background(town, selected)
        self.delete('life')
        self.weather(town)
        self.crowd.update(town, BAY)

    def background(self, town, selected):
        rect = self.block
        night = town.night
        storm = town.events.active == 'storm'
        sky = ('#172B4D' if night else '#94DCE6') if not storm else ('#1C2840' if night else '#637E95')
        rect(0,0,WIDTH,112,sky)
        if night:
            for i in range(48):
                rect(13+i*127%WIDTH, i*23%58+4,2,2,'#EBF7FF')
        self.create_oval(176,11,211,46,fill='#FFF2C0' if night else '#FFDB78',width=0)
        if night:
            self.create_oval(186,6,216,35,fill=sky,width=0)
        for x,y in [(3,33),(252,15),(377,40),(628,14),(810,32)]:
            color = '#465975' if night else ('#8399A8' if storm else '#F1FDFA')
            rect(x,y,64,5,color)
            rect(x+10,y-6,35,7,color)
            rect(x+21,y-10,15,5,color)
        for x in range(-5,WIDTH,39):
            h = 9 + (x*7)%35
            rect(x,81-h,38,h,'#274760' if night else '#6CA8A8')
            rect(x+9,76-h,15,5,'#274760' if night else '#6CA8A8')
            if night:
                rect(x+5,86-h,5,4,'#FEC776')
        sea = '#153F5C' if night else '#238598'
        rect(0,80,WIDTH,90,sea)
        for i in range(86):
            rect(i*131%WIDTH,81+i*7%88,9+i%12,2,'#4282A0' if night else '#76DBCD')
        for j in range(7):
            rect(0,106+j*7,WIDTH,7,'#4C3D4B' if night else '#AC6943')
            rect(0,106+j*7,WIDTH,6,'#795C52' if night else '#DBA264')
            for x in range((j*37)%73,WIDTH,79):
                rect(x,106+j*7,2,6,'#60434A' if night else '#BC8052')
        for x in range(8,WIDTH,65):
            rect(x,147,8,15,INK)
            rect(x,146,8,4,'#E1B069')
        for i, name in enumerate(self.names):
            x = i*BAY + BAY//2
            owned = name in town.venues
            self.building(name, x, owned, night)
            if night and owned:
                for dx in (-55,52):
                    rect(x+dx,91,3,18,INK)
                    rect(x+dx-2,87,7,9,'#FFE797')
                    rect(x+dx-4,86,11,3,INK)
            chosen = name == selected
            rect(x-BAY//2,169,BAY-1,29,TEAL if chosen else INK)
            plan = town.plans[name]
            label = plan['name'] + (('   ·   Closed' if storm and name=='stand' else '   ·   Open')
                                    if owned else f"   ·   {plan['cost']:,} coins")
            self.create_text(x,182,text=label,font=('Segoe UI',10,'bold'),
                             fill='#FFE497' if chosen else theme.PAPER)
            if chosen:
                rect(x-BAY//2,194,BAY-1,4,theme.GOLD)
        for name, spot in town.decor.items():
            self.decoration(name, spot*BAY+27, 139, night)
        if town.events.active == 'festival':
            for i in range(39):
                x = i*22
                y = 4+abs(5-i%11)
                self.create_polygon(x,y,x+15,y,x+7,y+11,fill=(theme.GOLD,theme.CORAL,'#70E8CB')[i%3])
        if town.events.active == 'boat':
            for x in (182,610):
                rect(x,64,55,10,'#FFF5D4')
                rect(x+12,51,31,13,'#D9694F')
                for j in range(4):
                    rect(x+14+j*7,54,5,6,INK)
                self.create_polygon(x-6,74,x+61,74,x+50,83,x+3,83,fill=INK)

    def weather(self, town):
        tick = town.state['active']
        if town.celebration:
            for i in range(45):
                x = (i * 113 + tick * 3) % WIDTH
                y = (i * 43 + tick * 7) % 68
                self.create_rectangle(x, y, x+4, y+6, width=0, tags='life',
                                      fill=(theme.GOLD, theme.CORAL, theme.PAPER)[i%3])
        if town.events.active == 'storm':
            for i in range(98):
                x = (i*193 - tick*9)%WIDTH
                y = (i*71 + tick*town.rules['scene']['rain_stride'])%147
                self.create_line(x,y,x-4,y+9,fill='#A4C9E4',tags='life')
        if 'fountain' in town.decor:
            x = town.decor['fountain']*BAY+27
            for dx in (-12,12):
                self.create_line(x,122,x+dx,104+tick%3*3,x+dx,128,smooth=True,width=2,
                                 fill='#B7EEFE',tags='life')

    def decoration(self, key, x, y, night):
        rect = self.block
        if key == 'bench':
            for dx in (-14,9):
                rect(x+dx,y-14,4,14,INK)
            for dy in (-16,-11,-6):
                rect(x-18,y+dy,36,4,'#A54E37')
            rect(x-19,y-7,38,3,'#FFCC7B')
        elif key == 'lamp':
            rect(x-2,y-46,5,46,INK)
            rect(x-6,y-5,13,5,INK)
            if night:
                self.create_oval(x-21,y-64,x+21,y-22,fill='#FFB434',stipple='gray50',outline='')
            rect(x-7,y-54,15,17,INK)
            rect(x-4,y-51,9,11,'#FFF489' if night else '#FAE5B5')
            rect(x-9,y-56,19,4,INK)
        elif key == 'flowers':
            for i in range(5):
                dx = x-16+i*7
                rect(dx,y-15,5,12,'#28755C')
                rect(dx-1,y-19+i%2*3,7,7,(theme.CORAL,theme.GOLD,theme.PAPER)[i%3])
            rect(x-17,y-9,35,9,'#AD4B36')
            rect(x-19,y-10,39,3,'#F88B51')
        else:
            rect(x-4,y-21,8,19,'#E3DFC1')
            for dy, w in ((-8,36),(-20,16)):
                rect(x-w//2,y+dy,w,8,'#517994')
                rect(x-w//2,y+dy,w,4,'#74E1F2')

    def building(self, name, x, owned, night):
        rect = self.block
        trim = INK if owned else '#496373'
        wall = CREAM if owned else '#d2ded8'
        glass = '#45b9c5' if owned else '#8eacb4'
        red = '#d95a41' if owned else '#6b8592'
        gold = '#ffbb4a' if owned else '#a6b9bd'
        if night:
            wall = '#9F8B84' if owned else '#435875'
            glass = '#FFD26D' if owned else '#34485F'
            gold = '#FFE091' if owned else '#677590'
            red = '#AF4E4B' if owned else '#4F586F'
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
