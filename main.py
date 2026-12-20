#!/usr/bin/env python3
"""One Image: Santa's Reindeer Caught Napping on the Job.

A program that draws a wordless, funny Christmas Eve picture with a small
software rasterizer written from scratch (pure Python stdlib only) and writes
it to /output/entry.png (and entry.png next to this file when run locally).

The gag: a big reindeer curled up fast asleep in the snow on the biggest night
of the year, its red harness slipped half off one shoulder and dangling loose
in the snow, while the loaded sleigh waits behind it. Soft "Zzz" puffs are the
only marks in the picture - no words.

Deterministic: same bytes on every run (fixed seed, no time, no I/O input).
Canvas 896x896, rendered at 2x and box-downsampled for clean silhouettes.
"""

import math
import os
import random
import struct
import zlib

# ---------------------------------------------------------------- canvas ---
SS = 2                      # supersample factor
W = H = 896                 # final size (<= 1024x1024 gate)
W2, H2 = W * SS, H * SS     # render buffer size
buf = bytearray(W2 * H2 * 3)

RNG = random.Random(20261220)

# ------------------------------------------------------------- palette -----
SKY_TOP = (18, 30, 66)
SKY_HORIZON = (74, 95, 158)
SNOW_TOP = (214, 228, 246)
SNOW_BOTTOM = (244, 248, 255)
MOON = (250, 238, 205)
MOON_GLOW = (255, 244, 214)
REINDEER = (138, 90, 51)
REINDEER_DARK = (94, 58, 30)
REINDEER_LIGHT = (176, 124, 76)
MUZZLE = (198, 152, 104)
HARNESS = (178, 34, 34)
HARNESS_DARK = (120, 20, 20)
GOLD = (212, 160, 60)
SLEIGH_RED = (158, 28, 28)
SLEIGH_DARK = (110, 18, 18)
PINE = (22, 46, 52)
COTTAGE = (38, 36, 66)
WINDOW = (255, 205, 110)
WHITE = (255, 255, 255)
ZZZ = (232, 236, 255)


def lerp(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def sky_color(y):
    """Night-blue gradient, y in 896-space."""
    t = max(0.0, min(1.0, y / 620.0))
    return lerp(SKY_TOP, SKY_HORIZON, t)


def snow_color(y):
    t = max(0.0, min(1.0, (y - 600.0) / 296.0))
    return lerp(SNOW_TOP, SNOW_BOTTOM, t)


# --------------------------------------------------------- rasterizer ------
def fill_span(y, x0, x1, c):
    """Fill one row of the 2x buffer between 2x-coords x0 (incl) and x1 (excl)."""
    if x0 < 0:
        x0 = 0
    if x1 > W2:
        x1 = W2
    if x0 >= x1 or y < 0 or y >= H2:
        return
    n = x1 - x0
    buf[y * W2 * 3 + x0 * 3: y * W2 * 3 + x1 * 3] = bytes(c) * n


def S(v):
    return int(round(v * SS))


def fill_rect(x0, y0, x1, y1, c):
    for y in range(S(y0), S(y1)):
        fill_span(y, S(x0), S(x1), c)


def fill_circle(cx, cy, r, c):
    cx2, cy2, R = S(cx), S(cy), S(r)
    for yy in range(cy2 - R, cy2 + R + 1):
        dy = yy - cy2
        dx = int(math.sqrt(max(0, R * R - dy * dy)))
        fill_span(yy, cx2 - dx, cx2 + dx + 1, c)


def fill_circle_alpha(cx, cy, r, c, alpha, bgfunc):
    """Translucent circle blended over a background known analytically."""
    cx2, cy2, R = S(cx), S(cy), S(r)
    for yy in range(cy2 - R, cy2 + R + 1):
        dy = yy - cy2
        dx = int(math.sqrt(max(0, R * R - dy * dy)))
        base = bgfunc(yy / SS)
        fill_span(yy, cx2 - dx, cx2 + dx + 1, lerp(base, c, alpha))


def fill_ellipse(cx, cy, rx, ry, c):
    cx2, cy2, RX, RY = S(cx), S(cy), S(rx), S(ry)
    for yy in range(cy2 - RY, cy2 + RY + 1):
        dy = (yy - cy2) / RY
        dx = int(RX * math.sqrt(max(0.0, 1.0 - dy * dy)))
        fill_span(yy, cx2 - dx, cx2 + dx + 1, c)


def fill_ellipse_alpha(cx, cy, rx, ry, c, alpha, bgfunc):
    cx2, cy2, RX, RY = S(cx), S(cy), S(rx), S(ry)
    for yy in range(cy2 - RY, cy2 + RY + 1):
        dy = (yy - cy2) / RY
        dx = int(RX * math.sqrt(max(0.0, 1.0 - dy * dy)))
        base = bgfunc(yy / SS)
        fill_span(yy, cx2 - dx, cx2 + dx + 1, lerp(base, c, alpha))


def fill_poly(pts, c):
    """Scanline polygon fill. pts are (x, y) in 896-space."""
    P = [(x * SS, y * SS) for x, y in pts]
    n = len(P)
    ymin = max(0, int(math.floor(min(p[1] for p in P))))
    ymax = min(H2 - 1, int(math.ceil(max(p[1] for p in P))))
    for y in range(ymin, ymax + 1):
        xs = []
        yc = y + 0.5
        for i in range(n):
            x0, y0 = P[i]
            x1, y1 = P[(i + 1) % n]
            if (y0 <= yc < y1) or (y1 <= yc < y0):
                t = (yc - y0) / (y1 - y0)
                xs.append(x0 + t * (x1 - x0))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            fill_span(y, int(math.ceil(xs[i])), int(math.floor(xs[i + 1])) + 1, c)


def rot_ellipse_pts(cx, cy, rx, ry, deg, n=48):
    a = math.radians(deg)
    ca, sa = math.cos(a), math.sin(a)
    pts = []
    for i in range(n):
        t = 2 * math.pi * i / n
        x = rx * math.cos(t)
        y = ry * math.sin(t)
        pts.append((cx + x * ca - y * sa, cy + x * sa + y * ca))
    return pts


def fill_rot_ellipse(cx, cy, rx, ry, deg, c):
    fill_poly(rot_ellipse_pts(cx, cy, rx, ry, deg), c)


def thick_line(p0, p1, w, c):
    x0, y0 = p0
    x1, y1 = p1
    dx, dy = x1 - x0, y1 - y0
    L = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / L * w / 2, dx / L * w / 2
    fill_poly([(x0 + nx, y0 + ny), (x1 + nx, y1 + ny),
               (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)], c)
    fill_circle(x0, y0, w / 2, c)
    fill_circle(x1, y1, w / 2, c)


def arc_dots(cx, cy, r, a0, a1, dot_r, c, n=14):
    for i in range(n + 1):
        a = math.radians(a0 + (a1 - a0) * i / n)
        fill_circle(cx + r * math.cos(a), cy + r * math.sin(a), dot_r, c)


def z_shape(cx, cy, s, c):
    """A soft capital Z (the sleep symbol), s = overall size."""
    w = s * 0.9
    t = s * 0.22
    pts = [
        (cx - w / 2, cy - s / 2), (cx + w / 2, cy - s / 2),
        (cx + w / 2, cy - s / 2 + t), (cx - w / 2 + t * 1.6, cy + s / 2 - t),
        (cx + w / 2, cy + s / 2 - t), (cx + w / 2, cy + s / 2),
        (cx - w / 2, cy + s / 2), (cx - w / 2, cy + s / 2 - t),
        (cx + w / 2 - t * 1.6, cy - s / 2 + t), (cx - w / 2, cy - s / 2 + t),
    ]
    fill_poly(pts, c)


# -------------------------------------------------------------- scene ------
def draw_sky():
    for y in range(0, S(640)):
        fill_span(y, 0, W2, sky_color(y / SS))
    # stars
    for _ in range(90):
        x = RNG.uniform(10, 886)
        y = RNG.uniform(10, 520)
        r = RNG.uniform(1.0, 2.6)
        b = RNG.choice([(255, 255, 255), (220, 228, 255), (255, 240, 200)])
        fill_circle(x, y, r, b)
    for _ in range(10):  # a few bright four-point stars
        x = RNG.uniform(40, 860)
        y = RNG.uniform(30, 400)
        s = RNG.uniform(5, 9)
        fill_circle(x, y, 1.6, WHITE)
        thick_line((x - s, y), (x + s, y), 1.6, WHITE)
        thick_line((x, y - s), (x, y + s), 1.6, WHITE)


def draw_moon():
    # smooth glow: many faint rings so no hard edge shows
    for r, a in ((210, 0.02), (185, 0.03), (160, 0.04), (135, 0.05),
                 (112, 0.07), (92, 0.10), (76, 0.14)):
        fill_circle_alpha(700, 150, r, MOON_GLOW, a, sky_color)
    fill_circle(700, 150, 62, MOON)
    fill_circle(682, 138, 9, (232, 218, 178))
    fill_circle(716, 168, 12, (232, 218, 178))
    fill_circle(700, 128, 6, (238, 226, 190))


def pine_tree(x, y, h):
    w = h * 0.42
    for i, (f, top) in enumerate(((0.55, 0.0), (0.75, 0.30), (1.0, 0.58))):
        ty = y - h * top
        fill_poly([(x, ty - h * 0.42), (x - w * f, ty), (x + w * f, ty)], PINE)
    fill_rect(x - 4, y - 6, x + 4, y + 4, (20, 34, 40))


def draw_background():
    draw_sky()
    draw_moon()
    # distant pines along the horizon
    for x, h in ((40, 90), (95, 120), (150, 80), (830, 110), (865, 75)):
        pine_tree(x, 615, h)
    # distant cottage, left, warm window glowing
    fill_circle_alpha(108, 566, 46, WINDOW, 0.22, sky_color)
    fill_poly([(66, 566), (108, 532), (150, 566)], (30, 28, 54))          # roof
    fill_rect(72, 566, 144, 612, COTTAGE)                                  # walls
    fill_rect(132, 566, 142, 612, (26, 24, 48))                            # chimney
    fill_rect(98, 576, 118, 596, WINDOW)                                   # lit window
    fill_rect(106, 576, 110, 596, (38, 36, 66))                            # window cross
    fill_rect(98, 584, 118, 588, (38, 36, 66))
    fill_circle(140, 540, 7, (200, 205, 220))                              # smoke puffs
    fill_circle(146, 522, 9, (200, 205, 220))
    fill_circle(154, 502, 11, (200, 205, 220))


def draw_snow():
    # rolling snow ground
    pts = [(0, 640), (120, 618), (300, 606), (480, 612), (660, 622),
           (896, 610), (896, 896), (0, 896)]
    fill_poly(pts, SNOW_TOP)
    for y in range(S(612), H2):
        t = (y / SS - 612) / 284.0
        fill_span(y, 0, W2, lerp(SNOW_TOP, SNOW_BOTTOM, min(1.0, t)))
    # soft drifts
    fill_ellipse(150, 700, 190, 26, (238, 244, 252))
    fill_ellipse(760, 780, 220, 30, (238, 244, 252))
    fill_ellipse(480, 860, 320, 34, (240, 246, 253))
    # sparkles on the snow
    for _ in range(40):
        x = RNG.uniform(10, 886)
        y = RNG.uniform(640, 890)
        fill_circle(x, y, RNG.uniform(1.0, 2.2), (255, 255, 255))


def draw_sleigh():
    # soft shadow under the sleigh
    fill_ellipse_alpha(690, 726, 150, 20, (120, 140, 190), 0.35, snow_color)
    # runners (curved, gold)
    thick_line((566, 700), (700, 712), 8, GOLD)
    thick_line((700, 712), (812, 690), 8, GOLD)
    fill_poly([(566, 700), (560, 668), (574, 668), (580, 700)], GOLD)     # front curl
    fill_poly([(812, 690), (818, 660), (806, 660), (800, 690)], GOLD)     # back curl
    # body
    fill_poly([(566, 668), (576, 620), (596, 596), (800, 596), (818, 620),
               (826, 668), (790, 680), (600, 680)], SLEIGH_RED)
    fill_poly([(560, 668), (548, 636), (556, 612), (572, 620), (578, 668)],
              SLEIGH_RED)                                                   # curled prow
    fill_poly([(576, 620), (596, 596), (800, 596), (818, 620), (818, 636),
               (596, 636)], (126, 24, 24))                                 # inner rim
    fill_poly([(572, 636), (824, 636), (824, 652), (572, 652)], GOLD)     # gold trim
    # presents piled in the sleigh
    def gift(x, y, w, h, col, ribbon):
        fill_rect(x, y, x + w, y + h, col)
        fill_rect(x + w / 2 - 3, y, x + w / 2 + 3, y + h, ribbon)
        fill_rect(x, y + h / 2 - 3, x + w, y + h / 2 + 3, ribbon)
        fill_circle(x + w / 2 - 7, y - 4, 6, ribbon)
        fill_circle(x + w / 2 + 7, y - 4, 6, ribbon)

    gift(640, 560, 52, 40, (46, 120, 70), GOLD)                            # green box
    gift(700, 544, 56, 56, (200, 160, 60), (158, 28, 28))                 # gold box
    gift(760, 566, 44, 34, (50, 80, 160), (240, 240, 240))                # blue box
    # one present tipped over on the snow beside the sleigh (the night stalled)
    gift(838, 700, 40, 30, (46, 120, 70), GOLD)


def draw_reindeer():
    # soft shadow
    fill_ellipse_alpha(360, 790, 210, 26, (120, 140, 190), 0.35, snow_color)
    # tail
    fill_rot_ellipse(528, 628, 26, 14, -30, REINDEER_DARK)
    # hind leg folded (haunch + hoof resting on snow)
    fill_rot_ellipse(480, 700, 62, 34, -18, REINDEER)
    fill_rot_ellipse(520, 736, 34, 14, -8, REINDEER_DARK)
    # body, curled up asleep
    fill_ellipse(360, 660, 175, 98, REINDEER)
    fill_ellipse(370, 690, 130, 62, REINDEER_LIGHT)                        # belly
    fill_ellipse(470, 640, 70, 52, REINDEER_DARK)                          # haunch shade
    # front legs folded under the chest, hooves poking out
    fill_rot_ellipse(240, 742, 58, 20, 6, REINDEER)
    fill_rot_ellipse(300, 752, 52, 18, 2, REINDEER_DARK)
    fill_circle(292, 754, 9, (40, 28, 20))                                 # hoof
    fill_circle(344, 754, 9, (40, 28, 20))
    # neck + head resting on the folded legs
    fill_rot_ellipse(255, 668, 66, 40, -28, REINDEER)
    fill_rot_ellipse(212, 700, 74, 50, -12, REINDEER)                      # head
    fill_rot_ellipse(158, 716, 42, 28, -10, MUZZLE)                        # muzzle
    fill_circle(140, 706, 13, (150, 30, 30))                               # red nose
    fill_circle(136, 702, 4, (255, 120, 120))                              # nose shine
    # ear, flopped down in sleep
    fill_rot_ellipse(240, 644, 30, 14, -38, REINDEER_DARK)
    fill_rot_ellipse(240, 646, 18, 8, -38, MUZZLE)
    # closed eye: a peaceful downward curve
    arc_dots(212, 688, 15, 25, 155, 3.2, REINDEER_DARK)
    # antlers: two big branching racks, snow-dusted at the tips
    thick_line((246, 646), (276, 560), 13, REINDEER_DARK)
    thick_line((276, 560), (232, 528), 9, REINDEER_DARK)
    thick_line((276, 560), (316, 516), 9, REINDEER_DARK)
    thick_line((276, 560), (292, 596), 8, REINDEER_DARK)
    thick_line((258, 600), (226, 588), 8, REINDEER_DARK)
    thick_line((268, 640), (300, 548), 12, REINDEER_DARK)
    thick_line((300, 548), (340, 522), 8, REINDEER_DARK)
    thick_line((300, 548), (330, 580), 8, REINDEER_DARK)
    thick_line((300, 548), (292, 506), 8, REINDEER_DARK)
    for tx, ty in ((232, 528), (316, 516), (340, 522), (292, 506)):
        fill_circle(tx, ty, 6, WHITE)
    # harness: one strap still on across the chest...
    fill_poly([(300, 596), (330, 590), (352, 742), (322, 748)], HARNESS)
    for sy in (620, 650, 680, 710):
        fill_circle(315 + (sy - 620) * 0.06, sy, 2.2, (255, 200, 180))  # stitching
    fill_circle(316, 672, 7, GOLD)                                         # bell on strap
    fill_circle(316, 672, 3, (120, 90, 20))
    # ...and the shoulder strap slipped off, looping loose in the snow
    thick_line((322, 592), (352, 640), 12, HARNESS)
    thick_line((352, 640), (340, 700), 12, HARNESS)
    thick_line((340, 700), (312, 748), 12, HARNESS)
    thick_line((312, 748), (318, 792), 12, HARNESS)
    fill_poly([(304, 772), (330, 772), (330, 796), (304, 796)], GOLD)     # buckle
    fill_poly([(310, 778), (324, 778), (324, 790), (310, 790)], HARNESS_DARK)
    # slack trace from the reindeer to the waiting sleigh, sagging in the snow
    thick_line((500, 690), (545, 736), 7, HARNESS)
    thick_line((545, 736), (600, 692), 7, HARNESS)


def draw_zzz():
    z_shape(292, 540, 22, ZZZ)
    z_shape(330, 496, 30, ZZZ)
    z_shape(378, 444, 40, ZZZ)


def draw_flakes():
    for _ in range(46):
        x = RNG.uniform(10, 886)
        y = RNG.uniform(20, 600)
        fill_circle(x, y, RNG.uniform(1.5, 3.2), (255, 255, 255))


def render():
    draw_background()
    draw_snow()
    draw_sleigh()
    draw_reindeer()
    draw_zzz()
    draw_flakes()


# ------------------------------------------------------------ PNG out -------
def encode_png(rgb_rows, w, h):
    """Minimal deterministic PNG encoder (zlib, filter 0)."""
    raw = bytearray()
    for row in rgb_rows:
        raw.append(0)
        raw.extend(row)
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


def downsample():
    rows = []
    for y in range(H):
        row = bytearray()
        for x in range(W):
            r = g = b = 0
            for dy in (0, 1):
                for dx in (0, 1):
                    i = ((y * SS + dy) * W2 + (x * SS + dx)) * 3
                    r += buf[i]
                    g += buf[i + 1]
                    b += buf[i + 2]
            row += bytes((r // 4, g // 4, b // 4))
        rows.append(bytes(row))
    return rows


def main():
    render()
    png = encode_png(downsample(), W, H)
    here = os.path.dirname(os.path.abspath(__file__))
    out_dir = "/output"
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "entry.png"), "wb") as f:
        f.write(png)
    try:  # best-effort local copy; /output stays the authoritative write
        with open(os.path.join(here, "entry.png"), "wb") as f:
            f.write(png)
    except OSError:
        pass
    print("wrote entry.png: %dx%d, %d bytes" % (W, H, len(png)))


if __name__ == "__main__":
    main()
