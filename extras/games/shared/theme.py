"""Coastal colors and vector controls for the games interpreter only."""
import ctypes
import math
import time
import tkinter as tk
from tkinter import font, ttk


NAVY = '#123950'
TEAL = '#087477'
CORAL = '#D5523B'
SAND = '#F4ECD9'
PAPER = '#FFFCF5'
FOAM = '#DCF1E9'
MUTED = '#486276'
GOLD = '#FFCB58'
LINE = '#D5E4DC'
BODY = ('Segoe UI', 9)
BOLD = ('Segoe UI', 9, 'bold')
HEADING = ('Segoe UI', 13, 'bold')
TITLE = ('Segoe UI', 19, 'bold')
GAP, PAD = 6, 12
STYLES = {
    'primary': (TEAL, '#065F61', '#074C50', PAPER),
    'coral': (CORAL, '#BA4333', '#953B31', PAPER),
    'navy': (NAVY, '#0A5266', '#082B40', PAPER),
    'soft': (FOAM, '#B9E5D8', '#95D5C4', NAVY),
    'sand': ('#F9E6BF', '#F9D794', '#E8BE72', NAVY),
}


def dpi_aware():
    # Called before Tk creates a window, exclusively in the separate games process.
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except (AttributeError, OSError):
        pass


def install(root):
    ratio = root.winfo_fpixels('1i') / 96
    root.game_scale = max(1, min(ratio, root.winfo_screenwidth()/975, root.winfo_screenheight()/704))
    root.tk.call('tk', 'scaling', root.game_scale * 96 / 72)
    style = ttk.Style(root)
    style.theme_use('clam')
    style.configure('.', background=PAPER, foreground=NAVY, font=BODY, borderwidth=0)
    style.configure('Sand.TFrame', background=SAND)
    style.configure('Sand.TLabel', background=SAND, foreground=MUTED)
    style.configure('TSeparator', background=LINE)
    style.configure('Treeview', background=PAPER, fieldbackground=PAPER, foreground=NAVY,
                    rowheight=px(root, 21), borderwidth=0)
    style.map('Treeview', background=[('selected', TEAL)], foreground=[('selected', PAPER)])
    style.configure('Treeview.Heading', background=FOAM, foreground=NAVY, font=BOLD, relief='flat')
    style.map('Treeview.Heading', background=[('active', '#BDE2D7')])
    style.configure('Vertical.TScrollbar', background='#A9D6CD', troughcolor='#EEF5ED',
                    arrowcolor=TEAL, bordercolor=PAPER, lightcolor=PAPER, darkcolor=PAPER)
    style.map('Vertical.TScrollbar', background=[('active', '#72B7AC')])
    root.configure(bg=SAND)


def px(widget, value):
    return round(value * getattr(widget.winfo_toplevel(), 'game_scale', 1))


class Drawing(tk.Canvas):
    """Use design coordinates for scenery, native device pixels for the canvas."""
    def __init__(self, parent, **kw):
        self.factor = getattr(parent.winfo_toplevel(), 'game_scale', 1)
        for k in ('width', 'height'):
            kw[k] = round(kw[k]*self.factor)
        super().__init__(parent, **kw)

    def _create(self, kind, args, kw):
        if self.factor != 1:
            args = tuple(v*self.factor for v in tk._flatten(args))
            if 'width' in kw:
                kw['width'] *= self.factor
        return super()._create(kind, args, kw)

    def coords(self, item, *points):
        if self.factor == 1:
            return super().coords(item, *points)
        result = super().coords(item, *(v*self.factor for v in tk._flatten(points)))
        return [v/self.factor for v in result] if result else result

    def move(self, tag, dx, dy):
        super().move(tag, dx*self.factor, dy*self.factor)


def rounded(canvas, x, y, right, bottom, radius, color, **kw):
    r = min(radius, (right-x)/2, (bottom-y)/2)
    kw.setdefault('outline', '')
    return canvas.create_polygon(x+r,y, right-r,y, right,y, right,y+r, right,bottom-r,
                                 right,bottom, right-r,bottom, x+r,bottom, x,bottom,
                                 x,bottom-r, x,y+r, x,y, smooth=True, splinesteps=16,
                                 fill=color, **kw)


class Card(tk.Canvas):
    def __init__(self, parent, surface=PAPER, outside=SAND, padding=PAD):
        super().__init__(parent, bg=outside, highlightthickness=0, width=1, height=1,
                         bd=0, relief='flat')
        self.surface = surface
        self.bind('<Configure>', self.paint)
        self.inner = ttk.Frame(self, padding=px(self, padding))
        self.inner.pack(expand=True, fill='both', padx=px(self, 6), pady=px(self, 6))

    def paint(self, event):
        self.delete('edge')
        rounded(self, 0, 0, event.width, event.height, px(self, 18), self.surface, tags='edge')


def icon(c, name, x, y, color, s=1):
    def points(values):
        return [v*s + (x if i%2 == 0 else y) for i, v in enumerate(values)]

    def line(*p):
        c.create_line(*points(p), fill=color, width=max(2, 1.8*s), capstyle='round', joinstyle='round')

    def polygon(*p):
        c.create_polygon(*points(p), fill=color, outline='')

    if name == 'star':
        polygon(0,-9,3,-3,9,-3,5,2,6,8,0,5,-6,8,-5,2,-9,-3,-3,-3)
    elif name == 'coin':
        c.create_oval(*points((-8,-8,8,8)), fill=GOLD, outline='#B67326', width=s)
        c.create_oval(*points((-5,-5,5,5)), outline='#D8892F', width=s)
        line(-1,-2,1,-2,1,2)
    elif name in ('speaker', 'mute'):
        polygon(-8,-3,-5,-3,0,-7,0,7,-5,3,-8,3)
        if name == 'mute':
            line(3,-3,8,3)
            line(3,3,8,-3)
        else:
            line(3,-3,5,0,3,3)
            line(6,-6,9,0,6,6)
    elif name == 'play':
        polygon(-5,-7,7,0,-5,7)
    elif name == 'pause':
        line(-3,-5,-3,5)
        line(3,-5,3,5)
    elif name == 'back':
        line(0,-6,-6,0,0,6)
        line(-5,0,8,0)
    elif name == 'fish':
        polygon(-9,0,-4,-5,2,-4,5,-1,9,-5,9,5,5,1,2,4,-4,5)
        c.create_oval(*points((-5,-2,-3,0)), fill=TEAL, width=0)
    elif name == 'pencil':
        polygon(-7,3,3,-7,7,-3,-3,7,-8,8)
    elif name == 'house':
        polygon(-8,0,0,-8,8,0,6,0,6,7,1,7,1,2,-2,2,-2,7,-6,7,-6,0)
    elif name == 'bag':
        line(-6,-3,6,-3,7,6,-7,6,-6,-3)
        line(-3,-3,-3,-7,3,-7,3,-3)
    elif name == 'book':
        line(-7,-6,0,-4,7,-6,7,5,0,7,-7,5,-7,-6)
        line(0,-4,0,6)
    elif name == 'restart':
        c.create_arc(*points((-6,-6,6,6)), start=130, extent=300, style='arc',
                     width=2*s, outline=color)
        polygon(-7,-8,-7,-1,0,-3)
    elif name == 'help':
        c.create_oval(*points((-8,-8,8,8)), outline=color, width=s)
        c.create_text(x,y,text='?',fill=color,font=BOLD)
    elif name == 'close':
        line(-5,-5,5,5)
        line(-5,5,5,-5)
    elif name == 'anchor':
        c.create_oval(*points((-2,-9,2,-5)), outline=color, width=2*s)
        line(0,-5,0,8)
        line(-4,-2,4,-2)
        line(-8,2,-6,6,0,8,6,6,8,2)


class Button(tk.Canvas):
    """Keyboard and mouse control with a drawn face, focus ring and press depth."""
    def __init__(self, parent, text='', command=None, width=0, kind='soft', symbol=None,
                 outside=PAPER, height=31, small=False, **kw):
        self.text, self.command, self.kind, self.symbol = text, command, kind, symbol
        self.minimum = width
        self.tint = kw.pop('bg', None)
        self.ink = kw.pop('fg', NAVY)
        self.selected = self.disabled = self.hover = self.pressed = False
        self.face = font.Font(root=parent, font=('Segoe UI', 8 if small else 9, 'bold'))
        super().__init__(parent, bg=outside, takefocus=1, highlightthickness=0,
                         bd=0, cursor='hand2', height=px(parent, height))
        self.resize()
        self.bind('<Configure>', self.paint)
        self.bind('<Enter>', lambda event: self.highlight(True))
        self.bind('<Leave>', lambda event: self.highlight(False))
        self.bind('<ButtonPress-1>', self.down)
        self.bind('<ButtonRelease-1>', self.up)
        self.bind('<FocusIn>', self.paint)
        self.bind('<FocusOut>', self.paint)
        self.bind('<Return>', self.invoke)
        self.bind('<space>', self.invoke)

    def resize(self):
        label = self.face.measure(self.text)
        space = (26 if self.symbol else 0) + (8 if self.tint else 20)
        width = max(px(self, self.minimum*7), label+px(self, space))
        super().configure(width=width)

    def configure(self, **options):
        if not options:
            return super().configure()
        old = self.text
        self.text = options.pop('text', self.text)
        self.command = options.pop('command', self.command)
        self.symbol = options.pop('symbol', self.symbol)
        self.kind = options.pop('kind', self.kind)
        self.tint = options.pop('bg', self.tint)
        self.ink = options.pop('fg', self.ink)
        if 'state' in options:
            self.disabled = options.pop('state') == 'disabled'
        if 'relief' in options:
            self.selected = options.pop('relief') == 'sunken'
        if old != self.text:
            self.resize()
        super().configure(cursor='' if self.disabled else 'hand2', takefocus=int(not self.disabled))
        self.paint()

    def cget(self, key):
        if key == 'text':
            return self.text
        if key == 'bg' and self.tint:
            return self.tint
        if key == 'state':
            return 'disabled' if self.disabled else 'normal'
        return super().cget(key)

    def state(self, flags):
        if self.disabled != ('disabled' in flags):
            self.configure(state='disabled' if 'disabled' in flags else 'normal')

    def instate(self, flags):
        return ('disabled' in flags) == self.disabled

    def highlight(self, inside):
        self.hover = inside
        self.paint()

    def down(self, event):
        if not self.disabled:
            self.pressed = True
            self.paint()

    def up(self, event):
        active = self.pressed and 0 <= event.x < self.winfo_width() and 0 <= event.y < self.winfo_height()
        self.pressed = False
        self.paint()
        if active:
            self.invoke()

    def invoke(self, event=None):
        if not self.disabled and self.command:
            self.command()
        return 'break'

    def paint(self, event=None):
        self.delete('all')
        w, h = self.winfo_width(), self.winfo_height()
        if w < 2:
            return
        s = px(self, 100)/100
        fill, over, down, ink = STYLES[self.kind]
        if self.disabled and self.kind != 'navy':
            fill, ink = '#EAEDE4', '#697E80'
        elif self.pressed and self.hover:
            fill = down
        elif self.hover:
            fill = over
        if self.tint:
            fill, ink = self.tint, self.ink
        focus = self.focus_get() == self or self.selected or (self.tint and self.hover)
        drop = 2*s if self.pressed and self.hover else 0
        rounded(self, s, s+drop, w-s, h-s, 8*s, fill, outline=NAVY if focus else '',
                width=2*s if focus else 0)
        if self.symbol:
            icon(self, self.symbol, (w-self.face.measure(self.text))/2-7*s, h/2+drop, ink, s*0.86)
        self.create_text(w/2 + (10*s if self.symbol else 0), h/2+drop, text=self.text,
                         fill=ink, font=self.face)


class Choice(Button):
    def __init__(self, parent, text, variable, value, command=None):
        def update(*args):
            self.kind = 'navy' if variable.get() == value else 'soft'
            self.paint()

        def select():
            variable.set(value)
            if command:
                command()
        super().__init__(parent, text=text, command=select, height=27, small=True)
        token = variable.trace_add('write', update)
        self.bind('<Destroy>', lambda e: variable.trace_remove('write', token))
        update()


def animate(root, duration, apply):
    """A finite UI transition. Return a cancellation function for rapid screen changes."""
    start = time.monotonic()
    timer = None

    def step():
        nonlocal timer
        fraction = min(1, (time.monotonic()-start)*1000 / max(1, min(450, duration)))
        apply(fraction)
        timer = root.after(67, step) if fraction < 1 else None

    def cancel():
        if timer is not None:
            root.after_cancel(timer)

    step()
    return cancel


class Balance(tk.Canvas):
    def __init__(self, parent):
        super().__init__(parent, width=px(parent, 122), height=px(parent, 42),
                         highlightthickness=0, bg=SAND)
        self.coins = None
        self.cancel = None

    def update_coins(self, value, duration):
        if self.coins == value:
            return
        gain = self.coins is not None and value > self.coins
        self.coins = value
        if self.cancel:
            self.cancel()
        self.delete('all')
        s = px(self, 100)/100
        rounded(self, 0, 6*s, 122*s, 39*s, 17*s, '#FDE3A6')
        icon(self, 'coin', 16*s, 22*s, NAVY, s)
        self.create_text(69*s, 22*s, text=f'{value:,} coins', fill=NAVY, font=BOLD)
        if gain:
            def bounce(t):
                self.move('all', 0, -round(5*s*math.sin(math.pi*t))-self.offset)
                self.offset = -round(5*s*math.sin(math.pi*t))
            self.offset = 0
            self.cancel = animate(self, duration, bounce)
