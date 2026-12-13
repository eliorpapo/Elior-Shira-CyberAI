"""Small isometric room drawings derived from current simulation state."""

from base64 import b64encode

from tools import display


def illustration(room, devices):
    out = ['<svg viewBox="0 0 360 184" xmlns="http://www.w3.org/2000/svg">']

    def xy(x, y, z):
        return 180 + (x - y) * 1.55, 80 + (x + y) * 0.52 - z

    def poly(color, *points, opacity=1):
        pts = " ".join("%.2f,%.2f" % xy(*p) for p in points)
        out.append(f'<polygon points="{pts}" fill="{color}" opacity="{opacity}"/>')

    def box(x, y, z, w, d, h, colors):
        top, left, right = colors.split()
        X, Y, Z = x + w, y + d, z + h
        poly(left, (x, Y, z), (X, Y, z), (X, Y, Z), (x, Y, Z))
        poly(right, (X, y, z), (X, Y, z), (X, Y, Z), (X, y, Z))
        poly(top, (x, y, Z), (X, y, Z), (X, Y, Z), (x, Y, Z))

    def ball(x, y, z, r, s, color):
        a, b = xy(x, y, z)
        out.append(f'<ellipse cx="{a}" cy="{b}" rx="{r}" ry="{s}" fill="{color}"/>')

    white = "#fffdf4 #e0dcce #c8c6b9"
    oak = "#e2b27c #b68355 #996b4c"
    green = "#8fb5a3 #5d887c #426c66"
    navy = "#476268 #26494d #18363c"
    gold = "#ffd287 #df9c55 #c27839"
    clay = "#eaa388 #bf725a #9e5947"
    floor = "#f6e4ca #c5b49c #b5a58f"
    box(0, 0, -5, 92, 92, 5, floor)
    for i in range(10, 91, 10):
        box(i, 1, 0, 0.45, 91, 0.1, "#e6d0b1 #e6d0b1 #e6d0b1")
    box(0, 0, 0, 3, 92, 72, "#f3f3ec #b6c7c1 #d6e3dc")
    box(3, 0, 0, 89, 3, 72, "#f8f8f3 #ecf1e8 #afc4bb")
    box(4, 24, 19, 1, 45, 43, white)
    box(5, 26, 21, 1, 41, 39, "#d1eae9 #a6caca #a5cfd2")
    for y in range(26, 64, 5):
        box(6, y, 21, 1, 4, 6 + (y * 7) % 12, "#a0bfbf #8db2af #86afad")
    box(6, 46, 20, 1, 1, 41, white)
    shade = 40 * (1 - devices["blinds"] / 100)
    if shade:
        box(7, 25, 61 - shade, 1, 44, shade, oak)
        for i in range(3, int(shade), 4):
            box(8, 25, 61 - i, 0.4, 44, 0.6, white)
    box(4, 22, 18, 6, 49, 2, white)
    box(54, 3, 53, 29, 5, 11, white)
    box(56, 8, 54, 25, 0.5, 1.4, green if devices["ac"] else navy)
    if devices["ac"]:
        for x in (60, 68, 76):
            box(x, 9, 46, 1, 1, 6, "#c0eef3 #64bdcb #64bdcb")

    def plant(x, y):
        box(x - 3, y - 3, 0, 7, 7, 10, clay)
        for dx, dy, h in ((-3, 0, 14), (2, 2, 16), (0, -2, 19), (0, 0, 13)):
            ball(x + dx, y + dy, h, 4, 7, "#42765a" if dx else "#679467")

    if room == "living room":
        box(24, 22, 0, 50, 53, 0.7, "#c4d7c8 #a7c5bc #8db0a5")
        box(21, 5, 0, 50, 10, 10, oak)
        box(41, 9, 10, 10, 4, 3, navy)
        box(24, 9, 13, 44, 2, 30, navy)
        screen = "#54b6b2" if devices["tv"] else "#31444b"
        poly(screen, (26, 11.2, 15), (66, 11.2, 15), (66, 11.2, 41), (26, 11.2, 41))
        if devices["tv"]:
            poly("#fff4bf", (43, 12, 23), (43, 12, 33), (50, 12, 28))
        plant(82, 13)
        box(34, 34, 1, 23, 12, 9, oak)
        box(38, 36, 10, 7, 5, 1, white)
        box(18, 56, 2, 57, 21, 10, green)
        for x in (23, 39, 55):
            box(x, 55, 12, 15, 18, 4, green)
        box(18, 73, 9, 57, 5, 16, green)
        box(18, 55, 9, 5, 22, 10, green)
        box(70, 55, 9, 5, 22, 10, green)
        box(25, 67, 16, 9, 4, 9, gold)
        plant(10, 82)
    elif room == "bedroom":
        box(19, 20, 0, 58, 56, 1, "#e4ba96 #daa476 #cd996e")
        box(25, 6, 0, 43, 4, 28, oak)
        for x in (12, 72):
            box(x, 8, 0, 10, 11, 14, oak)
            ball(x + 5, 13, 19, 5, 5, "#ffe3b2")
        box(25, 10, 1, 43, 55, 9, oak)
        box(24, 10, 10, 45, 55, 8, white)
        for x in (27, 48):
            box(x, 12, 18, 18, 11, 4, white)
        box(24, 26, 15, 45, 40, 5, green)
        box(24, 50, 17, 45, 10, 4, white)
        box(28, 72, 0, 38, 8, 8, oak)
        box(28, 72, 8, 38, 8, 4, clay)
        plant(12, 78)
    else:
        for x in range(6, 86, 16):
            box(x, 4, 0, 15.5, 16, 21, green)
            box(x + 5, 20, 17, 6, 1, 1, navy)
        box(5, 4, 21, 82, 17, 3, white)
        box(13, 6, 24, 18, 12, 1, navy)
        for x in (17, 25):
            ball(x, 12, 25.5, 4, 1.7, "#889c98")
        box(54, 7, 24, 18, 10, 1, green)
        box(62, 6, 25, 1, 1, 8, navy)
        box(62, 6, 33, 1, 5, 1, navy)
        for x in (9, 25):
            box(x, 4, 41, 15.5, 8, 20, oak)
        box(22, 43, 0, 53, 17, 23, oak)
        box(20, 41, 23, 57, 23, 3, white)
        for x in (28, 49):
            box(x, 69, 0, 8, 8, 13, navy)
            box(x - 1, 68, 13, 10, 10, 3, clay)
        ball(32, 51, 27, 9, 4, "#af6c47")
        for x in (29, 32, 35):
            ball(x, 51, 30, 3, 3, "#fbbc4f")
        plant(12, 80)
    poly(
        "#18383f",
        (0, 92, 72),
        (0, 0, 72),
        (92, 0, 72),
        (92, 0, -5),
        (92, 92, -5),
        (0, 92, -5),
        opacity=0.32 * (1 - devices["light"] / 100),
    )
    box(37, 36, 64, 0.7, 0.7, 24, navy)
    ball(37, 36, 63, 12, 6, "#f6c266" if devices["light"] else "#839690")
    ball(37, 36, 65, 8, 6, "#f2b252" if devices["light"] else "#97a5a0")
    ball(37, 36, 61, 10, 3, "#fff5ca" if devices["light"] else "#d8dfd9")
    out.append("</svg>")
    return "data:image/svg+xml;base64," + b64encode("".join(out).encode()).decode()


def render_rooms(home):
    cards = []
    for name, devices in home.items():
        data = illustration(name, devices)
        cells = "".join(
            f"<div><small>{label}</small><strong>{display(k, devices[k])}</strong></div>"
            for k, label in (("light", "Light"), ("blinds", "Blinds"), ("ac", "AC"), ("tv", "TV"))
            if k in devices
        )
        cards.append(
            f'<section class="room"><div class="roomname">{name.title()}</div>'
            f'<img alt="{name} simulation" src="{data}"><div class="readings">{cells}</div></section>'
        )
    return '<div class="rooms">' + "".join(cards) + "</div>"
