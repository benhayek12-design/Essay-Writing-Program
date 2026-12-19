"""A single, on-demand album for all three games."""
from tkinter import ttk

from . import theme as t
from .player import ACHIEVEMENTS, GAMES, level
from ..deep_catch.tackle_box import NOTES
from ..pixel_studio.stamps import MASKS, paint_icon


SECTIONS = ('Fish', 'Treasure', 'Bottle notes', 'Stamps', 'Decorations', 'Frames')


def album(progress, settings):
    games = progress.games
    fishing = games.get('deep_catch', {})
    kit = fishing.get('kit', {})
    town = games.get('harbor_town', {})
    finds = kit.get('finds', {})
    tackle = settings['deep_catch']
    shops = settings['harbor_town']
    return {
        'Fish': [(f['name'], f['name'] in fishing.get('log', {})) for f in tackle['fish']],
        'Treasure': [(item['name'], bool(finds.get(k))) for k, item in tackle['treasure'].items()],
        'Bottle notes': [(f'Note {i+1}', i < finds.get('bottle', 0)) for i in range(len(NOTES))],
        'Stamps': [(name, name in games.get('pixel_studio', {}).get('stamps', [])) for name in MASKS],
        'Decorations': [(d['name'], k in town.get('decor', {})) for k, d in shops['decorations'].items()],
        'Frames': [(d['name'], k in town.get('frame_book', [])) for k, d in shops['frames'].items()],
    }


def medal(c, x, y, found, size=1):
    ribbon = t.CORAL if found else '#ABBEB9'
    c.create_polygon(x-8*size,y+3*size,x-10*size,y+17*size,x,y+12*size,
                     x+10*size,y+17*size,x+8*size,y+3*size,fill=ribbon)
    for radius, color in ((12,'#C78929'), (10,t.GOLD)):
        r = radius*size
        c.create_oval(x-r,y-r,x+r,y+r,fill=color if found else '#D8E2DA',
                      outline='' if found else '#ADBFBA')
    paint_icon(c,'Star',x,y,1.8*size,t.NAVY if found else '#98ADA9')


def collectible(c, section, index, x, y, found):
    """Tiny silhouettes for the three salvage finds and four plaza items."""
    def block(dx, dy, width, height, color):
        c.create_rectangle(x+dx, y+dy, x+dx+width, y+dy+height, width=0,
                           fill=color if found else '#A9B9B7')

    if section == 'Treasure':
        if index == 0:
            block(-6,-35,12,10,'#A96B40')
            block(-10,-27,20,20,t.TEAL)
            block(-16,-13,32,42,t.TEAL)
            block(-11,-7,22,26,t.PAPER)
            block(-7,0,14,3,t.CORAL)
            block(-7,7,9,3,t.CORAL)
        elif index == 1:
            block(-33,-21,66,48,'#9B5336')
            block(-28,-26,56,14,'#C77C48')
            for dx in (-27,20):
                block(dx,-24,7,50,t.GOLD)
            block(-33,-5,66,6,t.NAVY)
            block(-7,-5,14,14,t.GOLD)
            block(-2,-2,4,7,t.NAVY)
        else:
            block(-20,-25,26,49,'#965238')
            block(-23,-30,32,9,'#C9844B')
            block(4,8,21,14,'#965238')
            block(-21,20,50,7,t.NAVY)
            for dy in (-11,-4,3):
                block(-3,dy,11,3,t.GOLD)
    elif index == 0:
        for dx in (-28,21):
            block(dx,-19,7,47,t.NAVY)
        for dy in (-22,-10,2):
            block(-35,dy,70,9,'#BF7447')
        block(-37,9,74,5,t.GOLD)
    elif index == 1:
        for i in range(5):
            dx = -28+i*14
            block(dx-2,-8,4,29,t.TEAL)
            paint_icon(c,'Bloom',x+dx,y-12-i%2*9,2,
                       (t.CORAL if i%2 else '#D79925') if found else t.MUTED)
        block(-34,13,68,16,'#AB593B')
        block(-37,10,74,6,'#DC8953')
    elif index == 2:
        block(-4,-4,8,36,t.NAVY)
        block(-10,27,20,6,t.NAVY)
        block(-15,-28,30,28,t.NAVY)
        block(-10,-23,20,18,t.GOLD)
        block(-19,-31,38,6,t.TEAL)
        block(-6,-36,12,6,t.NAVY)
    else:
        block(-6,-6,12,32,'#61859B')
        for offset, width in ((-8,36),(15,72)):
            block(-width/2,offset,width,12,'#61859B')
            block(-width/2,offset,width,5,'#42C5CC')
        for dx in (-20,20):
            c.create_line(x,y-5,x+dx,y-44,x+dx,y+9,smooth=True,width=4,
                          fill='#45B5D4' if found else t.MUTED)


class Book(ttk.Frame):
    def __init__(self, host, collection):
        super().__init__(host.content, takefocus=True)
        self.host = host
        self.player = host.progress.games['player']
        self.collections = album(host.progress, host.settings)
        self.tab = 0
        self.collection = collection
        self.place(relwidth=1, relheight=1)
        self.lift()
        self.focus_set()
        self.bind('<Escape>', lambda e:host.close_book())
        self.paper = t.Drawing(self, width=748, height=414, bg=t.PAPER, highlightthickness=0)
        self.paper.place(relx=.5, rely=.5, anchor='center')
        self.buttons = {}
        self.draw()

    def text(self, x, y, text, font=t.BODY, ink=t.NAVY, anchor='w', **kw):
        self.paper.create_text(x,y,text=text,font=font,fill=ink,anchor=anchor,**kw)

    def button(self, x, y, width, text, command, active=False):
        face = t.Button(self.paper, text=text, height=30, kind='navy' if active else 'soft',
                        command=command)
        self.buttons[text] = face
        self.paper.create_window(x,y,window=face,width=width)

    def switch(self, collection, index=0):
        self.tab, self.collection = index, collection
        self.draw()

    def draw(self):
        p = self.paper
        p.delete('all')
        for button in self.buttons.values():
            button.destroy()
        self.buttons.clear()
        self.button(78,16,154,'Achievements',lambda:self.switch(False),not self.collection)
        self.button(235,16,150,'Collection book',lambda:self.switch(True),self.collection)
        self.button(704,16,86,'Close',self.host.close_book)
        rules = self.host.settings['player']
        xp = self.player['xp']
        n = level(self.player, rules)
        stride = rules['xp_per_level']
        self.text(339,15,f'Level {n}    ·    {xp:,} XP',t.BOLD)
        t.rounded(p,474,10,633,21,6,t.FOAM)
        if xp % stride:
            t.rounded(p,474,10,474+159*(xp%stride)/stride,21,6,t.TEAL)
        if self.collection:
            self.items()
        else:
            self.achievements()

    def banner(self, title, subtitle, tally):
        p = self.paper
        t.rounded(p,1,43,747,112,18,t.NAVY)
        for i in range(13):
            x = 534+i*17
            p.create_line(x,100,x+4,104,x+9,104,x+15,100,fill='#33738A',width=2,smooth=True)
        medal(p,34,74,True,1.4)
        self.text(68,65,title,t.HEADING,t.PAPER)
        self.text(68,89,subtitle,t.BODY,'#C7EBE5')
        self.text(723,72,tally,t.HEADING,t.GOLD,'e')

    def achievements(self):
        badges = self.player['badges']
        reward = self.host.settings['player']['xp_per_action']
        self.banner('Harbor honors',f'+{reward} XP per original, catch, town investment or delivery.',
                    f'{len(badges)} / 30 earned')
        for i, game in enumerate(GAMES):
            rows = ACHIEVEMENTS[game]
            total = sum(key in badges for key, _, _ in rows)
            self.button(124+i*250,135,244,f'{self.host.games[game]}    {total}/10',
                        lambda i=i:self.switch(False,i),i==self.tab)
        for i, (key, title, description) in enumerate(ACHIEVEMENTS[GAMES[self.tab]]):
            x, y = 2+375*(i//5), 157+52*(i%5)
            found = key in badges
            t.rounded(self.paper,x,y,x+369,y+47,11,t.FOAM if found else '#F4EFE2')
            medal(self.paper,x+24,y+21,found)
            self.text(x+49,y+14,title,t.BOLD,t.TEAL if found else t.NAVY)
            self.text(x+49,y+32,description,t.BODY,t.MUTED)
            self.text(x+356,y+14,'Earned' if found else 'Locked',t.BODY,t.TEAL if found else t.MUTED,'e')

    def items(self):
        section = SECTIONS[self.tab]
        rows = self.collections[section]
        found = sum(done for _, done in rows)
        total = sum(len(data) for data in self.collections.values())
        seen = sum(done for data in self.collections.values() for _,done in data)
        hints = ('Land a fish in Deep Catch to record it here.', 'Find salvage when landing fish.',
                 'Find bottles in Deep Catch. Open the Journal to reread the story.',
                 'Place a stamp on the Pixel Studio canvas.', 'Place a decoration in Harbor Town.',
                 'Fit a frame to an original on the gallery wall.')
        self.banner(f'{section}    ·    {found} / {len(rows)}',hints[self.tab],f'{seen} / {total} found')
        for i, name in enumerate(SECTIONS):
            self.button(62+125*i,135,121,name,lambda i=i:self.switch(True,i),i==self.tab)
        cols = 4 if len(rows)==20 else 2 if len(rows)==10 else len(rows)
        width = 748/cols
        for i, (name, done) in enumerate(rows):
            x, y = 2+(i%cols)*width, 157+(i//cols)*52
            tall = len(rows)<5
            h = 167 if tall else 47
            t.rounded(self.paper,x,y,x+width-6,y+h,14,t.FOAM if done else '#F4EFE2')
            color = t.TEAL if done else t.MUTED
            if tall:
                cx = x+width/2-3
                if section=='Frames':
                    frame = list(self.host.settings['harbor_town']['frames'].values())[i]
                    self.paper.create_rectangle(cx-40,y+27,cx+40,y+91,fill=t.PAPER,
                                                outline=frame['color'] if done else '#B8C5BF',width=7)
                    paint_icon(self.paper, 'Boat', cx, y+59, 6, color)
                else:
                    collectible(self.paper,section,i,cx,y+60,done)
                self.text(cx,y+119,name,t.HEADING,color,'center')
                self.text(cx,y+144,'Found' if done else 'Missing',t.BOLD,color,'center')
            else:
                shape = name if section=='Stamps' else 'Fish' if section=='Fish' else 'Anchor'
                paint_icon(self.paper,shape,x+23,y+23,4 if section=='Stamps' else 3,
                           color if done else '#A3B3B2')
                if done and section=='Bottle notes':
                    self.text(x+45,y+23,f'{i+1}.  {NOTES[i]}',ink=color,width=310)
                    continue
                self.text(x+45,y+14,name,t.BOLD,color)
                label = 'Found' if done else 'Missing'
                if done and section=='Fish':
                    entry = self.host.progress.games['deep_catch']['log'][name]
                    label = f"{entry['count']} caught   ·   {entry['largest']:g} cm"
                self.text(x+45,y+32,label,t.BODY,color)
