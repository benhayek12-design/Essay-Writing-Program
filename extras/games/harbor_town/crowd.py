"""Project incoming customers from demand and advance their lines on actual sales."""
import math

from ..shared import theme


def thought(town, name, wait_seconds):
    venue = town.venues[name]
    if wait_seconds >= town.rules['scene']['long_wait_seconds']:
        return 'Long wait…'
    price = venue['price'] - town.plans[name]['price']
    if price > 0:
        return 'Too pricey!'
    if price < 0:
        return 'What a deal!'
    if venue['staff'] + venue['upgrades'] >= town.rules['events']['critic_quality']:
        return 'Great service!'
    return 'Looks good!'


class Crowd:
    def __init__(self, scene):
        self.scene = scene
        self.lines = {}
        self.serial = 0
        self.last = -1

    def update(self, town, width):
        s = self.scene
        rules = town.rules['scene']
        tick = town.state['active']
        fresh = tick != self.last
        self.last = tick
        for i, name in enumerate(town.plans):
            if name not in town.venues:
                continue
            line = self.lines.setdefault(name, [])
            if fresh:
                del line[:getattr(town, 'served', {}).get(name, 0)]
            demand = town.customers(name)
            target = min(rules['max_queue'], math.ceil(demand * rules['queue_seconds'] / 600))
            del line[target:]
            while len(line) < target:
                self.serial += 1
                line.append((self.serial, tick))
            x = width*i + width//2
            waiting = 0
            for j, (person, joined) in enumerate(line):
                walk = rules['walk_seconds']
                t = min(1, (tick-joined)/walk)
                if t == 1:
                    waiting += 1
                # Approach from the lower boardwalk and queue at the door.
                px = x-19 + 17*j + round((1-t)*28)
                py = 128 + (j%2)*4 + round((1-t)*25)
                self.visitor(px, py, person, (tick+person)%2 if t < 1 else 0)
            if waiting and (tick//rules['thought_seconds'] + i) % 2 == 0:
                text = thought(town, name, tick - line[0][1] - rules['walk_seconds'])
                theme.rounded(s, x-64, 70, x+44, 94, 12, theme.PAPER, tags='life')
                s.create_polygon(x-23,92,x-16,101,x-13,92, fill=theme.PAPER, tags='life')
                s.create_text(x-10,82,text=text,font=theme.BOLD,fill=theme.NAVY,tags='life')

    def visitor(self, x, y, person, stride):
        c = self.scene
        shirt = ('#ED624C','#48C8C4','#FFD262','#9076C2','#F7F1D9','#60B46C')[person%6]
        skin = ('#FAC18C','#C88558','#8A5037','#FFCF99')[person%4]
        hair = ('#613841','#4B3841','#D78334','#172F41','#744638')[person%5]

        def block(dx, dy, w, h, color):
            c.create_rectangle(x+dx,y+dy,x+dx+w,y+dy+h,fill=color,width=0,tags='life')

        c.create_oval(x-8,y-2,x+8,y+3,fill='#72545B',outline='',tags='life')
        block(-4,-8,3,8,theme.NAVY)
        block(1+stride,-8,3,8-stride*2,theme.NAVY)
        block(-6,-14,12,8,shirt)
        block(-6,-8,12,2,'#326177')
        block(-7,-12+stride,2,5,skin)
        block(5,-11-stride,2,5,skin)
        block(-5,-22,10,9,skin)
        block(-3,-19,2,2,theme.NAVY)
        block(-5,-24,11,5,hair)
        block(2,-21,4,6,hair)
        if person%3 == 0:
            block(-7,-23,13,3,shirt)
            block(-4,-26,8,3,shirt)
