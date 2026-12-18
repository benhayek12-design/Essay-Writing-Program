"""A hand-drawn harbor with clickable buildings and keyboard-accessible signs."""
import math
import random

from .shared import theme as t


class HarborMap(t.Drawing):
    def __init__(self, parent, host):
        super().__init__(parent, width=892, height=428, highlightthickness=0, bg=t.PAPER)
        self.host = host
        self.signs = {}
        self.down = None
        self.rng = random.Random(22)
        self.coast()
        self.studio(448, 157)
        self.village(712, 211)
        self.pier(179, 228)
        self.boat(376, 322, t.CORAL)
        self.boat(785, 364, '#295673')
        self.compass(66, 63)
        for x, y in [(190,52),(215,64),(606,68),(557,324),(605,303)]:
            self.create_line(x-9,y,x-3,y+1,x,y+5,x+3,y+1,x+9,y,
                             smooth=True, width=2, fill=t.NAVY)
        self.zones = {
            'pixel_studio': (331, 43, 560, 239, 448, 217, 'pencil', 'coral'),
            'deep_catch': (63, 103, 300, 318, 179, 287, 'fish', 'navy'),
            'harbor_town': (602, 94, 828, 294, 712, 266, 'house', 'primary'),
        }
        for key, title in host.games.items():
            if key not in self.zones:
                continue
            _, _, _, _, x, y, symbol, kind = self.zones[key]
            sign = t.Button(self, text=title, kind=kind, symbol=symbol, height=37, width=22,
                            outside='#F9E1AB', command=lambda key=key: host.play(key))
            self.create_window(x, y, window=sign)
            self.signs[key] = sign
        for i, key in enumerate(k for k in host.games if k not in self.zones):
            sign = t.Button(self, text=host.games[key], command=lambda key=key: host.play(key))
            self.create_window(96+i*158, 392, window=sign)
        self.bind('<Motion>', self.point)
        self.bind('<Leave>', lambda e: self.highlight(None))
        self.bind('<ButtonPress-1>', self.press)
        self.bind('<ButtonRelease-1>', self.release)

    def target(self, event):
        x, y = event.x/self.factor, event.y/self.factor
        return next((key for key, (l, u, r, b, *_) in self.zones.items()
                     if key in self.signs and l <= x <= r and u <= y <= b), None)

    def highlight(self, key):
        for name, button in self.signs.items():
            if button.hover != (name == key):
                button.highlight(name == key)
        self.configure(cursor='hand2' if key else '')

    def point(self, event):
        self.highlight(self.target(event))

    def press(self, event):
        self.down = self.target(event)
        if self.down:
            self.signs[self.down].down(event)

    def release(self, event):
        key, self.down = self.down, None
        if key:
            self.signs[key].pressed = False
            self.signs[key].paint()
            if key == self.target(event):
                self.host.play(key)

    def rect(self, x, y, w, h, color):
        self.create_rectangle(x, y, x+w, y+h, width=0, fill=color)

    def oval(self, x, y, rx, ry, color):
        self.create_oval(x-rx,y-ry,x+rx,y+ry,fill=color,width=0)

    def poly(self, color, *points):
        self.create_polygon(*points, fill=color, outline='')

    def coast(self):
        sea = '#77D1C8'
        t.rounded(self, 0,0,892,428,22,sea)
        for i in range(145):
            x, y = self.rng.randrange(14,853), self.rng.randrange(12,418)
            self.create_line(x,y,x+6,y+2,x+12,y-1,x+17,y+2,x+24,y,
                             fill=self.rng.choice(('#B2EADF','#55C0BB')), smooth=True, width=2)
        coast = [52,195, 63,141, 197,102, 266,139, 329,51, 422,43, 529,37, 582,124,
                 658,127, 734,86, 842,150, 851,229, 804,311, 657,308, 598,260,
                 573,217, 486,263, 414,257, 366,232, 309,252, 295,334, 119,346, 72,284]
        for dx, dy, color in [(0,18,'#3BA9AD'),(0,11,'#B8F2DB'),(0,6,'#FFF4CF'),(0,0,'#F9E1AB')]:
            self.create_polygon(*[v+(dy if i%2 else dx) for i,v in enumerate(coast)],
                                smooth=True, fill=color, outline='')
        for x,y,w,h in [(168,192,109,65),(285,183,99,54),(449,140,149,87),(579,165,77,34),
                        (712,192,120,74)]:
            self.oval(x,y,w,h,'#ABD495')
        self.create_line(158,222,245,218,313,160,451,133,563,154,626,198,732,196,
                         width=23, smooth=True, fill='#F6D598', capstyle='round')
        self.create_line(158,222,245,218,313,160,451,133,563,154,626,198,732,196,
                         width=2, smooth=True, fill='#BB8356', dash=(4,7))
        for x,y in [(97,183),(121,157),(264,185),(290,156),(317,142),(350,130),
                    (538,133),(565,151),(606,181),(643,154),(798,187),(816,213)]:
            self.tree(x,y)
        for x,y in [(340,283),(409,293),(468,329),(536,358),(630,361),(711,334)]:
            self.oval(x,y,3,3,'#358E95')
        for x,y in [(78,265),(307,286),(560,206),(832,256),(367,92),(254,212)]:
            for i in range(6):
                a = i*math.pi/3
                self.oval(x+math.cos(a)*5, y+math.sin(a)*4,2,2,t.PAPER)
            self.oval(x,y,3,3,'#F4AF44')

    def tree(self, x, y):
        self.oval(x+4,y,14,5,'#78B68A')
        self.rect(x-2,y-17,4,18,'#815737')
        self.oval(x,y-24,14,18,'#267965')
        self.oval(x-3,y-29,12,15,'#439F6E')
        self.oval(x-6,y-35,5,5,'#82C66F')

    def windows(self, x, y, count):
        for i in range(count):
            dx = x+i*24
            self.rect(dx-2,y-2,18,24,t.PAPER)
            self.rect(dx,y,14,20,'#266278')
            self.rect(dx+2,y+2,10,8,'#74D0CD')
            self.rect(dx+6,y,2,20,t.PAPER)

    def studio(self, x, y):
        self.oval(x+5,y+9,101,17,'#BB9863')
        self.rect(x-68,y-54,136,69,'#E79469')
        self.rect(x-60,y-43,120,58,'#FFE5BB')
        self.rect(x+36,y-95,15,39,'#A34334')
        self.rect(x+32,y-99,23,7,'#FFB38A')
        self.poly('#C34936', x-84,y-42,x-57,y-88,x+56,y-88,x+84,y-42)
        for i in range(3):
            self.rect(x-60-i*8,y-83+i*14,120+i*16,3,'#FB9A6D')
        self.poly('#FFF2C8',x-36,y-47,x,y-95,x+36,y-47)
        self.create_line(x-38,y-46,x,y-96,x+38,y-46,width=6,fill=t.NAVY)
        self.oval(x,y-65,10,10,t.TEAL)
        self.rect(x-12,y-23,24,38,t.TEAL)
        self.oval(x+7,y-4,2,2,t.GOLD)
        self.windows(x-47,y-20,1)
        self.windows(x+33,y-20,1)
        for i in range(10):
            dx = x-70+i*14
            color = t.PAPER if i%2 else '#FC7455'
            self.rect(dx,y-42,14,12,color)
            self.oval(dx+7,y-30,7,5,color)
        for dx in (-15,15):
            self.create_line(x+83,y-25,x+83+dx,y+22,width=4,fill='#8D6039')
        self.rect(x+65,y-23,36,31,'#FFEFD0')
        self.rect(x+69,y-19,28,23,'#80D5D1')
        self.oval(x+88,y-13,4,4,t.GOLD)
        self.poly(t.TEAL,x+69,y+4,x+79,y-8,x+88,y+4)
        self.poly(t.CORAL,x+79,y+4,x+91,y-4,x+97,y+4)

    def village(self, x, y):
        self.oval(x,y+8,105,19,'#BBA472')
        for dx,dy,color,roof in [(7,-39,'#FCE6A7',t.NAVY),(-56,-3,'#FEFAE4',t.CORAL),
                                 (55,-5,'#FFD178',t.TEAL),(-4,10,'#F3AC84',t.NAVY)]:
            a,b = x+dx,y+dy
            self.rect(a-29,b-49,58,52,color)
            self.poly(roof,a-37,b-46,a-22,b-69,a+22,b-69,a+37,b-46)
            self.rect(a-35,b-47,70,5,'#195064')
            self.windows(a-19,b-37,2)
            self.rect(a-7,b-14,14,17,'#376179')
        self.rect(x+6,y-130,3,28,t.NAVY)
        self.poly(t.CORAL,x+9,y-129,x+28,y-123,x+9,y-116)

    def pier(self, x, y):
        self.oval(x+2,y+14,101,22,'#B38C5A')
        for j in range(8):
            self.rect(x-93,y-4+j*4,186,4,'#965938')
            self.rect(x-93,y-4+j*4,186,3,'#E4A965')
        for dx in (-83,-52,50,83):
            self.rect(x+dx-5,y-12,10,45,'#774939')
            self.oval(x+dx,y-12,5,3,'#F5CCA1')
        self.poly('#FFF6DA',x-33,y-6,x-20,y-84,x+20,y-84,x+33,y-6)
        for y0, w in [(-69,22),(-34,28)]:
            self.poly(t.CORAL,x-w,y+y0,x+w,y+y0,x+w+3,y+y0+17,x-w-3,y+y0+17)
        self.rect(x-25,y-88,50,9,t.NAVY)
        self.rect(x-14,y-110,28,22,t.GOLD)
        for dx in (-17,-3,12):
            self.rect(x+dx,y-109,5,22,t.NAVY)
        self.poly(t.CORAL,x-25,y-108,x,y-127,x+25,y-108)
        self.rect(x-8,y-25,16,19,t.NAVY)
        self.create_line(x+38,y+4,x+57,y-41,x+89,y-49,x+102,y-29,smooth=True,width=3,fill=t.NAVY)
        self.create_line(x+102,y-29,x+103,y+9,fill=t.NAVY)
        self.oval(x+103,y+9,4,6,t.CORAL)

    def boat(self, x, y, color):
        self.oval(x+2,y+9,40,6,'#369C9D')
        self.poly(t.NAVY,x-32,y,x+33,y,x+22,y+12,x-20,y+12)
        self.rect(x-2,y-53,3,53,t.NAVY)
        self.poly(t.PAPER,x-5,y-46,x-29,y-5,x-5,y-5)
        self.poly(color,x+4,y-35,x+24,y-6,x+4,y-6)

    def compass(self, x, y):
        self.create_oval(x-23,y-23,x+23,y+23,outline='#338589',width=2)
        self.poly(t.PAPER,x-7,y,x,y+27,x+7,y)
        self.poly(t.NAVY,x-7,y,x,y-28,x+7,y)
        self.create_text(x,y-38,text='N',font=t.BOLD,fill=t.NAVY)
