"""Move the fishing gear, underwater shadow and short-lived water effects in place."""
import math


SPOTS = (251, 337, 423)
SURFACE = 169


def aim(x, y):
    if 122 <= y <= 211 and SPOTS[0]-43 <= x <= SPOTS[-1]+43:
        return min(range(len(SPOTS)), key=lambda i: abs(x-SPOTS[i]))


class Tackle:
    def __init__(self, scene):
        self.scene = scene
        self.visible = {}
        self.last_x = 0
        self.last_float = self.last_rod = None
        self.direction = -1
        self.rod = scene.create_line(80, 161, 138, 93, 173, 77, 201, 75, width=5,
                                     smooth=True, fill='#10283F')
        scene.create_line(79, 161, 103, 133, width=8, fill='#9C5637')
        scene.create_oval(96, 130, 117, 151, width=4, outline='#10283F', fill='#FFBE54')
        self.leader = scene.create_line(0, 0, 0, 0, fill='#78A7B4', tags='hooked')
        self.shadow = scene.create_polygon(0, 0, 1, 0, 1, 1, fill='#082C49', tags='hooked')
        self.fin = scene.create_line(0, 0, 0, 0, width=2, fill='#37647A', tags='hooked')
        self.string = scene.create_line(0, 0, 0, 0, 0, 0, fill='#FFF4D3', width=2, smooth=True)
        self.ripple = scene.create_oval(0, 0, 0, 0, outline='#ACE6EE', width=2)
        self.float_top = scene.box(0, 0, 6, 8, '#FF684B')
        self.float_body = scene.box(0, 0, 14, 9, '#FFF6D9')
        self.float_base = scene.box(0, 0, 14, 6, '#F04C36')
        self.ring = scene.create_oval(0, 0, 0, 0, width=2, outline='#FFDB70', tags='spot')
        self.prompt = scene.create_text(0, 0, fill='#FFEA97', font=('Segoe UI', 9, 'bold'), tags='spot')
        self.jumper = scene.create_polygon(0, 0, 1, 0, 1, 1, fill='#FFB849', outline='#FFF3BF', tags='jump')
        self.drops = [scene.box(0, 0, 3, 5, '#CAFAFF', 'drops') for _ in range(10)]
        self.spray = scene.create_oval(0, 0, 0, 0, width=2, outline='#A5E7F0', tags='drops')

    def show(self, tag, visible):
        if self.visible.get(tag) != visible:
            self.scene.itemconfigure(tag, state='normal' if visible else 'hidden')
            self.visible[tag] = visible

    def shoal(self, game, wave):
        jump = game.jump if game.phase == 'idle' else None
        self.show('spot', bool(jump))
        rules = game.config['jump']
        self.show('jump', bool(jump and jump[1] < rules['leap_seconds']))
        if not jump:
            return
        index, age = jump
        x, y = SPOTS[index], SURFACE
        radius = round(29 + 5*math.sin(wave))
        self.scene.coords(self.ring, x-radius, y-8, x+radius, y+8)
        self.scene.coords(self.prompt, x, y+25)
        remaining = math.ceil(rules['window_seconds']-age)
        self.scene.itemconfigure(self.prompt, text=f'Cast here · {remaining}s')
        if self.visible['jump']:
            t = age / rules['leap_seconds']
            x += round(44*t-22)
            y -= round(120*t*(1-t))
            self.scene.coords(self.jumper, x-14, y-6, x-6, y-2, x, y-6, x+9, y-4,
                              x+15, y, x+8, y+5, x, y+6, x-6, y+2, x-14, y+6, x-11, y)

    def splash(self, effect, seconds, rules):
        if effect is None:
            self.show('drops', False)
            return
        start, x, y = effect
        t = (seconds-start) / rules['splash_seconds']
        self.show('drops', 0 <= t < 1)
        if not self.visible['drops']:
            return
        radius = 8+42*t
        self.scene.coords(self.spray, x-radius, y-6, x+radius, y+6)
        for i, drop in enumerate(self.drops):
            dx = x + (i-4.5)*10*t
            dy = y - (70+33*(i % 4))*t*(1-t)
            self.scene.coords(drop, dx, dy, dx+3, dy+5)

    def hooked(self, game, x, y, load):
        # The same signed tug that changes tension moves the fish away from the float.
        fx = x + round(game.pull * (19 + load*21))
        fy = 212 - round(15 * game.line['reeled']/game.target) + round(5*game.pull)
        if fx != self.last_x:
            self.direction = 1 if fx < self.last_x else -1
        direction = self.direction
        self.last_x = fx
        scale = min(1.6, 0.8 + game.line['fish']['size']/120)
        outline = [(-22, 0), (-17, -5), (-6, -8), (3, -12), (6, -6), (16, -2),
                   (25, -9), (23, 0), (25, 9), (16, 2), (5, 6), (-4, 8), (-15, 5)]
        points = [(fx+dx*scale*direction, fy+dy*scale) for dx, dy in outline]
        self.scene.coords(self.shadow, *[v for point in points for v in point])
        self.scene.coords(self.leader, x, y, *points[0])
        self.scene.coords(self.fin, fx-11*direction, fy-3, fx, fy-5)

    def draw(self, game, seconds, effect):
        rules = game.config['animation']
        wave = math.tau*seconds/rules['float_period_seconds']
        self.shoal(game, wave)
        self.splash(effect, seconds, rules)
        fighting = game.phase == 'fight'
        self.show('hooked', fighting)
        load = game.line['tension']/100 if fighting else 0
        x = SPOTS[game.line.get('spot', 1)]
        y = SURFACE + round(3*math.sin(wave))
        if fighting:
            age = game.line['elapsed']
            dip = math.sin(math.pi * min(1, age/rules['dip_seconds']))
            x += round(game.pull * 21)
            y += round(15*dip + 6*load + 3*game.pull)
            self.hooked(game, x, y, load)
        elif game.phase != 'waiting':
            x, y = 199, 133

        tip_x, tip_y = 201 + 14*load, 75 + 47*load
        if self.last_rod != load:
            self.scene.coords(self.rod, 80, 161, 133, 98, 167, 76-9*load, 191, 75, tip_x, tip_y)
            self.last_rod = load
        r = 22 + round(6*math.sin(wave))
        self.scene.coords(self.ripple, x-r, y-4, x+r, y+5)
        if self.last_float == (x,y,load):
            return
        self.last_float = (x,y,load)
        self.scene.coords(self.string, tip_x, tip_y, (tip_x+x)/2, (tip_y+y)/2+14*(1-load), x, y-18)
        self.scene.coords(self.float_top, x-3, y-19, x+3, y-11)
        self.scene.coords(self.float_body, x-7, y-11, x+7, y-4)
        self.scene.coords(self.float_base, x-7, y-4, x+7, y+2)
