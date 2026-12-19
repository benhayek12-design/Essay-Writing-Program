"""Canvas pages below the boardwalk, sharing the main game controls and clock."""
from ..shared import theme as t
from .ledger import profit
from .wharf import WIDTH


PAGES = {'manage': 'Manage', 'orders': 'Order board', 'decorate': 'Decorate',
         'team': 'Staff & level', 'ledger': 'Ledger'}


class Pages(t.Drawing):
    def __init__(self, parent, game):
        super().__init__(parent, width=WIDTH, height=216, bg=t.PAPER, highlightthickness=0)
        self.game = game
        self.town = game.town
        self.choice = None
        self.selected_day = None
        self.buttons = {}
        self.page = 'manage'
        self.last = None

    def label(self, x, y, text, font=t.BODY, ink=t.NAVY, anchor='w', **opts):
        return self.create_text(x, y, anchor=anchor, text=text, fill=ink, font=font, **opts)

    def panel(self, x, y, width, height, color=t.FOAM):
        t.rounded(self, x,y,x+width,y+height,16,color)

    def button(self, key, x, y, title, command, enabled=True, kind='primary', width=0, outside=t.PAPER):
        button = t.Button(self, text=title, command=command, height=28, width=width,
                          kind=kind, outside=outside)
        if not enabled:
            button.state(['disabled'])
        self.create_window(x, y, window=button)
        self.buttons[key] = button

    def show(self, page):
        self.page = page
        if page != 'decorate':
            self.choice = None
        if page == 'manage':
            self.grid_remove()
            return
        self.grid(row=0, column=0)
        self.refresh(True)

    def refresh(self, force=False):
        if self.page == 'manage':
            return
        town = self.town
        if self.page == 'orders':
            seconds = town.board.state['remaining']
            if not force:
                self.itemconfigure('countdown', text=self.remaining(seconds))
            # No need to rebuild cards while the clock counts down.
            state = (tuple(town.board.offers), tuple(town.board.state['filled']))
        elif self.page == 'ledger':
            state = (self.selected_day, town.day, town.state['earned'], profit(town.ledger.page))
        elif self.page == 'team':
            state = (town.hour, town.events.active, town.state['unpaid'])
        else:
            state = (self.choice, tuple(town.wallet.coins >= d['cost'] for d in town.rules['decorations'].values()))
        if not force and self.last == state:
            return
        self.last = state
        self.delete('all')
        for button in self.buttons.values():
            button.destroy()
        self.buttons.clear()
        getattr(self, self.page)()

    @staticmethod
    def remaining(seconds):
        return f'New orders in {seconds//60}:{seconds%60:02} of town time'

    def orders(self):
        board = self.town.board
        self.label(10,19,'Harbor deliveries',t.HEADING)
        self.label(840,19,self.remaining(board.state['remaining']),t.BOLD,t.TEAL,'e',tags='countdown')
        for i, key in enumerate(board.offers):
            y = 39 + 52*i
            self.panel(6,y,844,48,t.FOAM)
            rule = board.rules[key]
            filled = key in board.state['filled']
            ready = len(board.eligible(key))
            self.label(19,y+14,board.title(key),t.BOLD)
            if key == 'local':
                tip = 'Buy basic fish at the stand. Keep them in Available stock.'
            elif 'location' in rule:
                tip = 'Keep your catches in Deep Catch. Delivery uses the fish.'
            else:
                tip = 'Use one of these Pixel Studio colors — ' + ', '.join(rule['colors']) + '.'
            self.label(19,y+33,tip,t.BODY,t.MUTED)
            self.label(555,y+24,'Paid' if filled else f"{ready}/{rule['count']} ready",t.BOLD,t.TEAL)
            self.label(645,y+24,f"+{rule['reward']} coins",t.BOLD)
            self.button(key,788,y+24,'Done' if filled else ('License' if 'colors' in rule else 'Deliver'),
                        lambda key=key: self.deliver(key), not filled and ready >= rule['count'],
                        width=13, outside=t.FOAM)
        self.label(12,204,'Only available items qualify. Each original can be licensed once. The countdown stops outside town.',
                   t.BODY,t.MUTED)

    def deliver(self, key):
        if self.game.running and self.town.board.deliver(key):
            if self.game.name in self.town.venues:
                self.game.stock.show(self.game.stock.placed)
            self.game.sound('register')
            self.game.changed(f"Order complete!   +{self.town.board.rules[key]['reward']} coins")
            self.refresh(True)

    def decorate(self):
        town = self.town
        self.label(10,19,'Town square',t.HEADING)
        self.label(840,19,f"Each rating point attracts {town.rules['rating_percent_per_point']}% more visitors.",
                   t.BOLD,t.TEAL,'e')
        for i, (key, item) in enumerate(town.rules['decorations'].items()):
            pos = 7+i*212
            selected = self.choice == key
            placed = key in town.decor
            color = '#FDE5AC' if selected else t.FOAM
            self.panel(pos,39,204,112,color)
            level = next(n for n, row in enumerate(town.rules['levels'], 1) if row.get('decoration') == key)
            locked = town.level < level
            self.label(pos+12,57,item['name'],t.BOLD)
            self.label(pos+189,57,f"+{item['rating']} rating",t.BOLD,t.TEAL,'e')
            self.label(pos+12,83,('By ' + list(town.plans.values())[town.decor[key]]['name']
                                  if placed else f"Price   {item['cost']} coins"))
            title = f'Level {level}' if locked else ('Move' if placed else 'Place')
            self.button(key,pos+102,122,title,lambda key=key: self.pick(key),
                        not locked and (placed or town.wallet.coins >= item['cost']),
                        'navy' if selected else 'primary',22,color)
        if self.choice:
            for i, plan in enumerate(town.plans.values()):
                occupied = i in town.decor.values()
                allowed = not occupied or self.choice in town.decor and town.decor[self.choice]!=i
                self.button(i,109+i*212,180,plan['name'],lambda i=i:self.place_at(i),allowed,'sand',23)
        else:
            self.label(12,181,'Choose a decoration, then select a spot by a shop. Moving or swapping decorations is free.')

    def pick(self, key):
        self.choice = key
        self.game.feedback.configure(text='Click a shop on the boardwalk or its name below to place the decoration.')
        self.refresh(True)

    def place_at(self, position):
        if self.game.running and self.choice and self.town.decorate(self.choice, position):
            self.choice = None
            self.game.changed('Decoration placed. Your new rating applies to all open buildings.')
            self.refresh(True)
        elif self.game.running:
            self.game.feedback.configure(text='Choose an empty spot or move a decoration that you own.')

    def team(self):
        town = self.town
        self.panel(6,6,410,204)
        self.label(19,26,'On shift',t.HEADING)
        wages = town.rules['wages']
        self.label(400,26,f"{wages['per_staff']} coins each / {wages['interval_seconds']}s",t.BOLD,t.TEAL,'e')
        row = 0
        for name, venue in town.venues.items():
            for i, staff in enumerate(town.plans[name]['staff'][:venue['staff']]):
                y = 53+row*19
                self.label(20,y,staff['name'],t.BOLD)
                self.label(182,y,town.plans[name]['name'])
                mood = town.mood(name, i)
                self.label(396,y,mood,t.BOLD, t.CORAL if mood=='Tired' else t.TEAL,'e')
                row += 1
        if not row:
            self.label(20,76,'Hire a worker in Manage to see them here.')
        self.panel(428,6,422,204,'#F9EACA')
        self.label(445,26,f'Town level  {town.level} / 10',t.HEADING)
        self.label(445,58,'Latest unlock',t.BOLD,t.TEAL)
        self.label(445,78,town.unlock_text(town.unlocked[-1]),t.BOLD)
        if town.level < len(town.rules['levels']):
            goal = town.rules['levels'][town.level]
            self.label(445,107,f"Next in {goal['investments']-town.investments} purchases",t.BOLD,t.TEAL)
            self.label(445,127,town.unlock_text(goal))
        else:
            self.label(445,115,'All ten levels unlocked!',t.BOLD,t.TEAL)
        self.label(445,171,'Buildings, hires and upgrades raise your level. Night shifts and missed wages tire staff. Upgrades lift morale.',
                   width=380)

    def view_day(self, day):
        self.selected_day = day
        self.refresh(True)

    def ledger(self):
        book = self.town.ledger
        page = next((p for p in book.history if p['day'] == self.selected_day), book.page)
        self.panel(5,4,383,208)
        title = f"Day {page['day']}   ·   " + ('In progress' if page is book.page else 'Closing ledger')
        self.label(18,23,title,t.HEADING)
        for i, (key, plan) in enumerate(self.town.plans.items()):
            y = 49+18*i
            self.label(18,y,plan['name'])
            self.label(370,y,f"{page['revenue'].get(key,0):+,}",t.BOLD,t.TEAL,'e')
        for i, key in enumerate(('orders','wages','costs')):
            y = 121+18*i
            self.label(18,y,'Orders' if not i else ('Wages' if i==1 else 'Purchases & stock'))
            value = page[key] * (1 if not i else -1)
            self.label(370,y,f'{value:+,}',t.BOLD,t.CORAL if value < 0 else t.TEAL,'e')
        self.create_line(18,174,370,174,fill='#97BCAD')
        self.label(18,191,'Net profit',t.HEADING)
        self.label(370,191,f'{profit(page):+,} coins',t.HEADING,t.NAVY,'e')
        self.label(414,23,'Last 7 closed days',t.HEADING)
        self.button('today',798,22,'Today',lambda:self.view_day(None),kind='sand')
        if not book.history:
            self.label(415,95,'The first bar appears at dawn (06:00).')
            self.label(415,121,'Only transactions in Harbor Town count here.')
            return
        values = [profit(row) for row in book.history]
        top = max(0,max(values))
        low = min(0,min(values))
        factor = 80 / max(1, top-low)
        zero = 63 + top*factor
        self.create_line(408,zero,848,zero,fill=t.MUTED)
        for i, (old, amount) in enumerate(zip(book.history, values)):
            x = 440+i*62
            y = zero - amount*factor
            color = t.CORAL if amount < 0 else t.TEAL
            self.create_rectangle(x-17,zero,x+17,y,fill=color,width=0)
            self.label(x,y+(12 if amount<0 else -12),f'{amount:+,}',t.BOLD,color,'center')
            day = old['day']
            self.button(day,x,189,f'D{day}',lambda d=day:self.view_day(d),
                        kind='navy' if old is page else 'soft')
