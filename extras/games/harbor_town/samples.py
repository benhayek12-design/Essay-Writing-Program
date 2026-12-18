"""Three original miniature prints for the harbor shop."""

PRINTS = ('Amber sail', 'Dusk isles', 'North light')


def print_pixels(name):
    sky, sea, sun = (
        ('#82d5e6', '#238698', '#ffdf86'),
        ('#dc8193', '#594d86', '#ffd77d'),
        ('#6082ae', '#205375', '#f2efd8'),
    )[PRINTS.index(name)]
    pixels = [sky] * (32 * 19) + [sea] * (32 * 13)

    def bar(x, y, w, h, color):
        for row in range(y, y + h):
            start = row * 32 + x
            pixels[start:start + w] = [color] * w

    for y in range(7):
        inset = (2, 1, 0, 0, 0, 1, 2)[y]
        bar(5 + inset, 5 + y, 7 - 2 * inset, 1, sun)
    for y in range(20, 32, 3):
        bar(4 + y % 4, y, 5, 1, sun)
        bar(20 - y % 6, y + 1, 7, 1, '#a2dcd8')
    if name == PRINTS[0]:
        bar(18, 5, 1, 18, '#353952')
        for i in range(8):
            bar(19, 6 + 2*i, i+1, 2, '#fff2ca')
            bar(17-i, 14+i, i+1, 1, '#ee633d')
        bar(10, 23, 18, 2, '#633e44')
        bar(12, 25, 14, 1, '#633e44')
    elif name == PRINTS[1]:
        for x in range(32):
            h = max(0, 10 - abs(x - 22), 6 - x, x - 24)
            bar(x, 19-h, 1, h, '#41385c')
    else:
        bar(15, 19, 17, 3, '#243653')
        bar(18, 8, 7, 11, '#fff2ca')
        for y in (10, 15):
            bar(18, y, 7, 3, '#ec6950')
        bar(17, 7, 9, 2, '#243653')
        bar(19, 4, 5, 3, sun)
        bar(18, 3, 7, 1, '#243653')
    return pixels
