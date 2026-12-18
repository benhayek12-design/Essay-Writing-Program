"""Deep Catch controls, single-frame scheduler and tension display."""
import ctypes
import math
import time
from tkinter import ttk

from ..base_game import BaseGame
from ..shared import theme
from ..shared.sound import Sounds
from . import LOCATIONS
from .fishing import Fishing
from .logbook import Logbook
from .scene import Scene, WIDTH, INK
from .tackle import aim
from .outfitters import Outfitters


FRAME_SECONDS = 1 / 30


class Meter(theme.Drawing):
    def __init__(self, parent, game):
        super().__init__(parent, width=WIDTH, height=69, bg=INK, highlightthickness=0)
        for y, title in [(21, 'TENSION'), (48, 'REEL')]:
            self.create_text(12, y, anchor='w', text=title, fill='white', font=('Segoe UI', 9, 'bold'))
        self.start_x, self.length = 87, WIDTH - 155
        end = self.start_x + self.length
        self.create_rectangle(self.start_x, 15, end, 27, fill='#DC725D', width=0)
        self.create_rectangle(self.x(game.low), 15, self.x(game.high), 27, fill='#36CE96', width=0)
        self.create_rectangle(self.start_x, 43, end, 53, fill='#335471', width=0)
        self.marker = self.create_rectangle(0, 0, 0, 0, fill='white', outline=INK)
        self.progress = self.create_rectangle(0, 0, 0, 0, fill='#70D9ED', width=0)
        self.readings = [self.create_text(WIDTH - 12, y, anchor='e', fill='#F2F6FF',
                                          font=('Segoe UI', 9, 'bold')) for y in (21, 48)]
        self.last = None

    def x(self, percent):
        return round(self.start_x + self.length * percent / 100)

    def draw(self, game):
        active = game.phase == 'fight'
        tension = round(game.line['tension']) if active else None
        progress = min(99, int(game.line['reeled'] * 100 / game.target)) if active else 0
        if game.phase == 'caught':
            progress = 100
        if self.last == (tension, progress):
            return
        self.last = (tension, progress)
        self.itemconfigure(self.marker, state='normal' if active else 'hidden')
        if active:
            x = self.x(tension)
            self.coords(self.marker, x - 3, 8, x + 3, 34)
        self.coords(self.progress, self.start_x, 43, self.x(progress), 53)
        self.itemconfigure(self.readings[0], text=f'{tension}%' if active else '—')
        self.itemconfigure(self.readings[1], text=f'{progress}%')


class Game(BaseGame):
    instructions = (
        'Choose a location. Cast with the button or click the water. Click a jumping '
        'fish’s gold ring before it fades for a chance at a quicker bite.\n\n'
        'When the float dips, hold Space to tighten '
        'the line and release to loosen it. Keep the white marker in green to fill the reel. '
        'At 0% the fish escapes. At 100% the line snaps.\n\n'
        'Keep the catch for Harbor Town or sell it for coins. Both count in your collection. '
        'Select a legendary fish in the log for a clue. Look in the journal for bottle notes. '
        'Buy reusable bait or rod upgrades between casts. Land fish in the daily weather to earn a bonus.\n\n'
        'Day starts at 06:00 and night at 18:00. Rain favors rarer fish. Wind and fog favor '
        'common fish. Weather at the bite determines the odds. Pause stops the clock and sounds.'
    )

    def __init__(self, host, key):
        super().__init__(host, key)
        self.previous_min = host.root.minsize()
        self.panel.place_forget()
        self.refresh()
        self.frame.update_idletasks()
        host.root.minsize(host.root.winfo_reqwidth(), host.root.winfo_reqheight())

    def build(self, parent):
        self.fishing = Fishing(self.progress, self.host.settings[self.key])
        self.sounds = Sounds(self.progress, self.host.settings['sound'])
        self.next_wave = self.next_click = 0
        self.held = False
        self.ignore_space = False
        self.animation = 0.0
        self.last_phase = self.last_period = None
        left = ttk.Frame(parent)
        left.pack(side='left', expand=True)
        row = ttk.Frame(left)
        row.pack(fill='x', pady=(0, 8))
        self.places = {}
        for place, title in LOCATIONS.items():
            button = theme.Button(row, text=title, command=lambda place=place: self.travel(place))
            button.pack(side='left', fill='x', expand=True, padx=2)
            self.places[place] = button
        self.scene = Scene(left)
        self.scene.pack()
        self.scene.bind('<Button-1>', self.cast_at)
        self.meter = Meter(left, self.fishing)
        self.meter.pack()
        self.prompt = ttk.Label(left, font=('Segoe UI', 10, 'bold'), foreground='#16596D')
        self.prompt.pack(pady=7)
        controls = ttk.Frame(left)
        controls.pack(fill='x')
        self.cast_button = theme.Button(controls, text='Cast line', kind='coral', symbol='fish', command=self.cast)
        self.keep_button = theme.Button(controls, text='Keep fish', kind='primary',
                                        command=lambda: self.decide(False))
        self.sell_button = theme.Button(controls, text='Sell fish', command=lambda: self.decide(True))
        self.mute_button = self.host.mute_button
        for button in (self.cast_button, self.keep_button, self.sell_button):
            button.pack(side='left', expand=True, fill='x', padx=2)
        side = ttk.Frame(parent, padding=(14, 0, 0, 0))
        side.pack(side='left', fill='y', expand=True)
        tabs = ttk.Frame(side)
        tabs.pack(fill='x', pady=(0, 7))
        self.outfitters = Outfitters(self)
        self.shop_button = theme.Button(tabs, text='Bait & rods', symbol='bag', kind='primary',
                                        command=self.outfitters.shop)
        self.shop_button.pack(side='left', fill='x', expand=True)
        self.journal_button = theme.Button(tabs, text='Journal', kind='sand', symbol='book',
                                           command=self.outfitters.journal)
        self.journal_button.pack(side='left', fill='x', expand=True, padx=(6, 0))
        self.book = Logbook(side, self.fishing)
        self.book.pack(fill='both', expand=True)
        for widget in (parent, self.book.table):
            widget.bind('<KeyPress-space>', self.press)
            widget.bind('<KeyRelease-space>', self.release)
            widget.bind('<FocusOut>', self.release, add='+')

    def press(self, event):
        if self.running and not self.ignore_space and self.fishing.phase == 'fight':
            self.held = True
        return 'break'

    def release(self, event):
        self.held = self.ignore_space = False

    def travel(self, place):
        if (self.running or self.mode == 'ready') and self.fishing.travel(place):
            self.refresh()
            self.area.focus_set()

    def toggle_sound(self):
        self.sounds.toggle()
        if self.running and not self.sounds.muted:
            self.sounds.play('waves', self.animation)
            self.next_wave = self.animation + self.sounds.settings['wave_interval_seconds']
        self.persist()
        self.area.focus_set()

    def cast_at(self, event):
        spot = aim(event.x/self.scene.factor, event.y/self.scene.factor)
        if spot is not None:
            self.cast(spot)

    def cast(self, spot=None):
        if self.running and self.fishing.cast(spot):
            self.held = False
            self.scene.splash(self.fishing, self.animation)
            self.sounds.play('splash', self.animation)
            self.area.focus_set()
            self.refresh()

    def decide(self, sell):
        if self.running and self.fishing.phase == 'caught':
            self.fishing.decide(sell)
            self.persist()
            self.area.focus_set()
            self.refresh()

    def persist(self):
        try:
            self.save()
        except OSError as exc:
            self.host.notice.configure(text=f'Progress is in memory. Could not save. {exc}')

    def on_start(self):
        try:
            self.precise_timer = ctypes.windll.winmm.timeBeginPeriod(1) == 0
        except (AttributeError, OSError):
            self.precise_timer = False
        self.held = False
        # Discard keyboard auto-repeat if Space was still down when focus returned.
        self.ignore_space = bool(ctypes.windll.user32.GetKeyState(0x20) & 0x8000)
        self.last_tick = time.monotonic()
        self.late = 0
        self.refresh()
        self.later(math.ceil(self.interval() * 1000), self.frame_step)

    def on_pause(self):
        if self.precise_timer:
            ctypes.windll.winmm.timeEndPeriod(1)
            self.precise_timer = False
        self.held = self.ignore_space = False
        self.sounds.stop()

    def on_restart(self):
        self.fishing.restart()

    def leave(self):
        super().leave()
        self.sounds.close()
        self.host.root.minsize(*self.previous_min)

    def interval(self):
        if self.fishing.phase == 'fight':
            return max(FRAME_SECONDS, 1 / self.fishing.config['animation']['fight_fps'])
        return 1 / min(15, self.fishing.config['animation']['ambient_fps'])

    def play_effects(self, previous):
        game = self.fishing
        now = self.animation
        if game.phase != previous:
            if game.phase == 'caught':
                self.scene.splash(game, now)
                self.sounds.play('splash', now)
            elif game.phase == 'fight':
                self.sounds.play('bite', now)
            elif game.snapped:
                self.sounds.play('snap', now)
        elif game.phase == 'fight':
            if self.held and now >= self.next_click:
                self.sounds.play('reel', now)
                self.next_click = now + self.sounds.settings['reel_interval_seconds']
        elif now >= self.next_wave:
            self.sounds.play('waves', now)
            self.next_wave = now + self.sounds.settings['wave_interval_seconds']

    def frame_step(self):
        now = time.monotonic()
        elapsed = now - self.last_tick
        period = self.interval()
        minimum = FRAME_SECONDS if self.fishing.phase == 'fight' else 1/15
        target = max(minimum, period - self.late)
        # Windows may round after() up by a 15.6 ms tick. If it woke just
        # before the hard frame limit, finish that short wait without spinning.
        if self.late and 0 < target-elapsed <= self.fishing.config['animation']['fine_wait_ms']/1000:
            time.sleep(target-elapsed)
            now = time.monotonic()
            elapsed = now-self.last_tick
        if elapsed >= target:
            self.last_tick = now
            self.animation += elapsed
            game = self.fishing
            previous = game.phase
            game.tick(elapsed, self.held)
            # Compensate for Tk timer jitter by at most one short frame.
            # Never catch up missed frames after a pause or a change of pace.
            self.late = (min(max(0, elapsed+self.late-period), period/2)
                         if previous == game.phase else 0)
            self.play_effects(previous)
            if game.phase != self.last_phase or game.period != self.last_period:
                if game.phase != 'fight':
                    self.held = False
                if game.phase == 'caught' and self.last_phase != 'caught':
                    self.persist()
                self.refresh()
            else:
                self.draw()
        delay = self.interval() - self.late - (time.monotonic() - self.last_tick)
        self.later(max(1, math.ceil(delay * 1000)), self.frame_step)

    def draw(self, force=False):
        game = self.fishing
        if not self.scene.draw(game, self.animation, force):
            return
        self.meter.draw(game)
        if self.running and game.phase == 'fight':
            tension = game.line['tension']
            if tension < game.low:
                message = 'Too loose! Hold Space to tighten.'
            elif tension > game.high:
                message = 'Too tight! Release Space.'
            else:
                message = 'Bite! Hold and release Space to stay in green.'
            if message != self.prompt.cget('text'):
                self.prompt.configure(text=message)

    def refresh(self):
        game = self.fishing
        self.last_phase, self.last_period = game.phase, game.period
        self.shop_button.state(['!disabled' if game.phase == 'idle' else 'disabled'])
        kit = game.kit
        bait = game.config['bait'].get(kit.equipped, {}).get('name', 'Standard')
        task = kit.challenge
        self.status.set(f"Day {kit.data['day']+1}   •   Catch {task['count']} in {task['weather']}    "
                        f"{kit.data['progress']}/{task['count']}   ·   +{task['coins']} coins     |     "
                        f"Bait   {bait}     |     Rod   {len(kit.rod)}/3")
        landed = game.line.get('fish') if game.phase == 'caught' else None
        self.book.update_entries(landed['species'] if landed else None)
        for place, button in self.places.items():
            enabled = game.phase == 'idle' and place != game.location
            button.configure(state='normal' if enabled else 'disabled', kind='navy' if place == game.location else 'soft')
        self.cast_button.configure(state='normal' if self.running and game.phase == 'idle' else 'disabled')
        self.keep_button.configure(state='normal' if self.running and landed else 'disabled')
        self.sell_button.configure(state='normal' if self.running and landed else 'disabled',
                                   text=f"Sell · {landed['value']} coins" if landed else 'Sell fish')
        if not self.running:
            self.prompt.configure(text='Click Start to fish. Use Space to control tension.')
        elif landed:
            awards = []
            if game.line.get('find'):
                awards.append(game.config['treasure'][game.line['find']]['name'])
            if game.line.get('daily'):
                awards.append('Challenge complete')
            self.prompt.configure(text='  •  '.join(awards) + f"    +{game.line['bonus']} coins"
                                  if awards else 'Keep for Harbor Town or sell for coins.')
        elif game.phase == 'idle':
            self.prompt.configure(text=game.message)
        elif game.phase == 'waiting':
            self.prompt.configure(text='Line cast. Wait for the float to dip…')
        self.draw(force=True)
