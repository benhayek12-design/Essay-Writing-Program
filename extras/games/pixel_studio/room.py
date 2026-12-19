"""Choose originals on the gallery wall, fit frames and curate a one-day show."""
import math
import tkinter as tk

from ..shared import theme as t


def thumbnail(parent, pixels, size):
    # Match the gallery's nearest-neighbor pixels at fractional Windows scales.
    indices = [i * 32 // size for i in range(size)]
    image = tk.PhotoImage(master=parent, width=size, height=size)
    rows = ['{' + ' '.join(pixels[y*32+x] or '#FFFFFF' for x in indices) + '}'
            for y in indices]
    image.put(' '.join(rows))
    return image


def open_room(game):
    if not game.running:
        return
    game.pause()
    venues = game.progress.games.get('harbor_town', {}).get('venues', {})
    if 'gallery' not in venues:
        game.status.set('Gallery workshop')
        game.show_panel('Open the art gallery in Harbor Town, then hang original Pixel Studio drawings there. '
                        'You can frame them here or choose five for a show. Click Resume to return.')
        return
    if game.key == 'harbor_town':
        town = game.town
    else:
        from ..harbor_town.economy import Town
        town = Town(game.progress, game.host.settings['harbor_town'], game.host.settings['deep_catch'])
    if not town.gallery.originals:
        game.status.set('Gallery workshop')
        game.show_panel('Hang originals on the wall in Harbor Town under Art gallery. '
                        'Only your own pictures can be framed or exhibited. Click Resume to return.')
        return
    game.status.set('Gallery workshop   ·   Click Resume to return')
    for widget in game.panel.winfo_children():
        widget.destroy()
    game.room = Room(game, town.gallery)
    game.room.place(relx=.5, rely=.5, anchor='center')


class PictureButton(t.Button):
    def paint(self, event=None):
        super().paint(event)
        if hasattr(self, 'picture'):
            self.picture()


class Room(t.Drawing):
    def __init__(self, game, gallery):
        super().__init__(game.panel, width=726, height=378, bg=t.PAPER, highlightthickness=0)
        self.game, self.gallery = game, gallery
        self.wall = gallery.originals
        self.images = {k:thumbnail(self, pixels, t.px(self, 46)) for k, pixels in self.wall.items()}
        self.current = next(iter(self.wall))
        self.buttons = {}
        self.selected = []
        self.topic = next(iter(gallery.rules['themes']))
        if gallery.show:
            self.topic = gallery.show['theme']
            self.selected = gallery.show['keys'].copy()
        self.draw()

    def label(self, x, y, text, font=t.BODY, ink=t.NAVY, **kw):
        self.create_text(x,y,text=text,anchor='w',font=font,fill=ink,**kw)

    def button(self, key, x, y, w, label, callback, kind='soft', disabled=False, height=29, **kw):
        cls = PictureButton if key in self.images else t.Button
        btn = cls(self, text=label, kind=kind, command=callback, height=height, **kw)
        if disabled:
            btn.state(['disabled'])
        self.create_window(x,y,window=btn,width=w)
        self.buttons[key] = btn
        return btn

    def select(self, key):
        self.current = key
        if not self.gallery.show and key in self.gallery.eligible(self.topic):
            if key in self.selected:
                self.selected.remove(key)
            elif len(self.selected) < 5:
                self.selected.append(key)
        self.draw()

    def choose(self, topic):
        if self.gallery.show:
            return
        self.topic = topic
        self.selected.clear()
        self.draw()

    def change(self, action):
        if not action():
            return
        try:
            self.game.save()
        except OSError as exc:
            self.game.host.notice.configure(text=f'Could not save gallery. {exc}')
        self.draw()

    def draw(self):
        self.delete('all')
        for button in self.buttons.values():
            button.destroy()
        self.buttons.clear()
        g = self.gallery
        self.label(3,15,'Gallery wall',t.HEADING)
        self.label(3,41,'Click an original to frame it. Matching pictures also toggle selection.',ink=t.MUTED)
        matches = g.eligible(self.topic)
        for index in range(18):
            x, y = 34+67*(index%6), 86+65*(index//6)
            t.rounded(self,x-31,y-30,x+31,y+30,10,'#EDE8DC')
        for index, (key, image) in enumerate(self.images.items()):
            x, y = 34+67*(index%6), 86+65*(index//6)
            frame = g.frame(key)
            kind = 'primary' if key in self.selected else 'navy' if key == self.current else 'soft'
            button = self.button(key,x,y,64,'',lambda k=key:self.select(k),kind,height=62)
            def art(btn=button, photo=image, frame=frame, uid=key):
                w,h = btn.winfo_width(),btn.winfo_height()
                btn.delete('art')
                if frame:
                    btn.create_rectangle(w/2-photo.width()/2,h/2-photo.height()/2,
                                         w/2+photo.width()/2,h/2+photo.height()/2,
                                         outline=frame['color'],width=t.px(btn,7),tags='art')
                btn.create_image(w/2,h/2,image=photo,tags='art')
                if uid in self.selected or uid in matches:
                    btn.create_oval(w-17*self.factor,1,w-1,17*self.factor,fill=t.TEAL if uid in self.selected
                                    else t.GOLD,outline=t.PAPER,tags='art')
                    if uid in self.selected:
                        btn.create_text(w-9*self.factor,9*self.factor,text='✓',font=t.BOLD,fill='white',tags='art')
            button.picture = art
        t.rounded(self,412,5,725,248,17,t.FOAM)
        current = g.frame(self.current)
        number = list(self.wall).index(self.current)+1
        self.label(429,27,f"Picture {number}   ·   " + (current['name'] if current else 'Unframed'),t.HEADING)
        self.label(429,53,f"{g.income(self.current)} coins per 10 minutes on display",t.BOLD,t.TEAL)
        for i,(style,item) in enumerate(g.frames.items()):
            y = 89+i*47
            cost = g.price(self.current,style)
            self.create_rectangle(430,y-10,451,y+10,fill=t.PAPER,outline=item['color'],width=4)
            self.label(464,y-6,item['name'],t.BOLD)
            self.label(464,y+10,f"+{item['income']} / 10 min",ink=t.MUTED)
            label = f'{cost} coins' if cost>0 else ('Fitted' if not cost else 'Surpassed')
            self.button(style,647,y,115,label,lambda s=style:self.change(lambda:g.fit(self.current,s)),
                        'primary',cost<=0 or cost>g.town.wallet.coins,outside=t.FOAM)
        self.label(428,229,'Upgrade prices credit the current frame.',ink=t.MUTED)
        self.label(3,270,'Exhibition',t.HEADING)
        for i, topic in enumerate(g.rules['themes']):
            self.button(topic,177+124*i,270,120,topic,lambda k=topic:self.choose(k),
                        'navy' if topic==self.topic else 'soft',bool(g.show and topic!=self.topic))
        self.label(3,307,'Each picture needs one of these colors  ·  ' + ', '.join(g.rules['themes'][self.topic]),t.BOLD)
        bonus = g.rules['income_per_day']
        if g.show:
            seconds = math.ceil(g.show['end']-g.now)
            note = f'On show   ·   {seconds//60}:{seconds%60:02} left on the shared clock. Pictures stay on display until closing.'
        else:
            note = f'Gold dots mark eligible work. Pick five for a day. Earn up to {bonus} extra coins while in town.'
        self.label(3,336,note,ink=t.MUTED,width=710)
        self.button('start',622,270,194,'On show' if g.show else f'Open show   {len(self.selected)} / 5',
                    lambda:self.change(lambda:g.open_show(self.topic,self.selected)), 'coral',
                    bool(g.show) or len(self.selected)!=5)
        self.label(3,363,'The shared clock advances in Deep Catch and Harbor Town.',ink=t.TEAL)
