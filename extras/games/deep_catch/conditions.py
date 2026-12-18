"""Clock-driven sky, passing traffic, seabirds and weather on a retained canvas."""
import math
import random


DAY = ('#55ACD6', '#6BBCE0', '#83CCE7', '#9EDCEC', '#B6E6ED', '#F8E6BC')
DUSK = ('#615E9C', '#9872A1', '#C97C94', '#EB8980', '#FFAE77', '#FFE394')
NIGHT = ('#101D46', '#1C2C5B', '#27376B', '#424579', '#67578B', '#956F97')


def blend(first, second, amount):
    a, b = bytes.fromhex(first[1:]), bytes.fromhex(second[1:])
    return '#' + bytes(round(x + (y-x)*amount) for x, y in zip(a, b)).hex()


class Conditions:
    def __init__(self, scene, game):
        self.canvas = scene
        self.rules = game.config['animation']
        self.weather = game.weather
        self.day = game.period == 'day'
        self.next_drift = 0
        self.last_sky = None
        self.offsets = {}
        self.sky = [scene.box(0, i*18, 520, 18, color) for i, color in enumerate(DAY)]
        self.rng = random.Random(19)
        if not self.day:
            for _ in range(42):
                scene.box(self.rng.randrange(520), self.rng.randrange(82), 2, 2, '#E5E7FF', 'stars')
        scene.create_oval(-17, -17, 17, 17, fill='#FFE096' if self.day else '#FFF6D8',
                          width=0, tags='orb')
        if not self.day:
            for x, y, r in [(5, -9, 4), (-8, -4, 3), (3, 6, 5)]:
                scene.create_oval(x-r, y-r, x+r, y+r, fill='#E8DBC0', width=0, tags='orb')
        for x, y in [(31, 49), (270, 21), (439, 62)]:
            cloud = '#EDF9F9' if self.day else '#4F5789'
            if self.weather == 'rain':
                cloud = '#657C93' if self.day else '#394563'
            for dx, dy, w, h in [(0, 0, 70, 5), (12, -5, 44, 5), (21, -10, 22, 5)]:
                scene.box(x+dx, y+dy, w, h, cloud, 'clouds')

    def horizon(self):
        scene = self.canvas
        self.gulls = [scene.create_line(0, 0, 0, 0, 0, 0, width=2,
                                        fill='#163950' if self.day else '#A6BCE3') for _ in range(3)]
        hull = '#172D46'
        scene.create_polygon(-25, 0, 24, 0, 16, 8, -17, 8, fill=hull, tags='boat')
        scene.box(-14, -10, 24, 10, '#FFDDAC', 'boat')
        scene.box(-16, -13, 28, 4, '#D45547', 'boat')
        scene.box(4, -18, 4, 5, hull, 'boat')
        for dx in (-10, 0):
            scene.box(dx, -7, 6, 5, hull if self.day else '#FFBB43', 'boat')
        scene.box(-28, 8, 63, 2, '#91D6DC', 'boat')
        if self.weather == 'rain':
            # Identical strips wrap into one another using one canvas move.
            for _ in range(12):
                x, y = self.rng.randrange(-35, 530), self.rng.randrange(62)
                for i in range(-1, 5):
                    dx, dy = x-17*i, y+62*i
                    scene.create_line(dx, dy, dx-4, dy+14, fill='#A5D7E4' if self.day else '#758BB4',
                                      tags='rain')
        elif self.weather == 'wind':
            for x, y in [(47, 55), (229, 43), (274, 81), (137, 99), (385, 67)]:
                scene.create_line(x-39, y, x+20, y, x+24, y-6, x+19, y-8, x+17, y-4,
                                  smooth=True, fill='#D4EEEC', tags='wind')
                scene.box(x-53, y+4, 32, 1, '#D4EEEC', 'wind')
        elif self.weather == 'fog':
            for i in range(6):
                x = self.rng.randrange(-200, 300)
                y = 46+i*12
                scene.create_oval(x, y, x+650, y+27, width=0, stipple='gray50', tags='fog',
                                  fill='#DBEEEB' if self.day else '#939DB8')

    def move_to(self, tag, x, y=0):
        x, y = round(x), round(y)
        old_x, old_y = self.offsets.get(tag, (0, 0))
        if (old_x, old_y) != (x, y):
            self.canvas.move(tag, x-old_x, y-old_y)
            self.offsets[tag] = x, y

    def light(self, game):
        step = int(game.clock / self.rules['sky_step_seconds'])
        if step == self.last_sky:
            return
        self.last_sky = step
        half = game.day / 2
        phase = (game.clock % half) / half
        twilight = max(0, 1 - min(phase, 1-phase)*half / self.rules['twilight_seconds'])
        tint, shade = {'clear': ('#FFFFFF', 0), 'wind': ('#94BCC8', 0.1),
                       'rain': ('#314466', 0.47), 'fog': ('#CAD7DC', 0.51)}[self.weather]
        for item, color, dusk in zip(self.sky, DAY if self.day else NIGHT, DUSK):
            base = blend(color, dusk, twilight * (1 if self.day else 0.5))
            self.canvas.itemconfigure(item, fill=blend(base, tint, shade))
        x = 378 - 206*phase
        self.move_to('orb', x, 78 - 51*math.sin(phase*math.pi))
        self.move_to('reflection', x-415)

    def drift(self, game, seconds):
        if seconds < self.next_drift:
            return
        self.next_drift = seconds + 1 / min(self.rules['drift_fps'], 15)
        self.light(game)
        wave = math.tau * seconds / self.rules['wave_period_seconds']
        for i in range(3):
            strength = 2 if self.weather == 'wind' else 1
            self.move_to(f'wave{i}', strength * (5 + 4*i) * math.sin(wave * (1+i/4)))
        step = seconds / self.rules['weather_loop_seconds']
        if self.weather == 'rain':
            self.move_to('rain', -17*(step % 1), 62*(step % 1))
        elif self.weather == 'wind':
            self.move_to('wind', math.sin(wave)*53)
        elif self.weather == 'fog':
            self.move_to('fog', math.sin(wave/2)*43)
        self.move_to('clouds', math.sin(wave/2)*(45 if self.weather == 'wind' else 10))
        flight = math.tau * seconds / self.rules['gull_period_seconds']
        for i, bird in enumerate(self.gulls):
            x = round(237 + (i-1)*31 + 106*math.sin(flight))
            y = round(45 + 9*(i % 2) + 5*math.cos(flight + i))
            tip = round(4*math.sin(math.tau*step + i))
            self.canvas.coords(bird, x-7, y-tip, x, y+2, x+7, y-tip)
        crossing = game.clock % self.rules['boat_interval_seconds'] / self.rules['boat_pass_seconds']
        self.move_to('boat', 560 - 610*min(1, crossing), 113 + math.sin(wave))
