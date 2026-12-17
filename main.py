#!/usr/bin/env python3
"""World's Worst Alarm Clock: Wake the Cat.

Draws one caption-free cartoon with nothing but the Python standard
library: a frantic red alarm clock shouting through a megaphone and
offering coffee to an orange cat that sleeps through all of it,
earmuffs on, dreaming of fish. Deterministic: same bytes every run.
Writes /output/entry.png (1024x1024), falling back to ./entry.png
when /output is not writable (local runs).
"""

import math
import os
import struct
import zlib

SS = 2            # supersampling factor for antialiasing
SIZE = 1024       # final image is SIZE x SIZE
W = SIZE * SS

INK = (58, 42, 32)          # warm brown outline used everywhere
WALL_TOP = (250, 236, 205)
WALL_BOT = (243, 214, 168)
FLOOR = (201, 141, 95)
FLOOR_LINE = (176, 118, 74)
SKY = (168, 216, 240)
SUN = (255, 205, 66)
HILL = (140, 199, 130)
RUG = (46, 140, 150)
RUG_IN = (74, 170, 178)
CUSHION = (124, 92, 191)
CUSHION_D = (102, 72, 165)
CAT = (245, 155, 60)
CAT_D = (201, 106, 27)
CREAM = (255, 227, 179)
PINK = (242, 139, 168)
PINK_D = (224, 105, 143)
RED = (226, 59, 59)
RED_D = (190, 40, 44)
FACE = (255, 246, 224)
GOLD = (246, 196, 83)
GOLD_D = (219, 160, 44)
TEAL = (38, 128, 160)
TEAL_D = (27, 99, 128)
WHITE = (255, 255, 255)
COFFEE = (110, 72, 45)
FISH = (84, 160, 220)


class Canvas:
    def __init__(self):
        self.rows = [bytearray(W * 3) for _ in range(W)]

    def _put(self, x, y, color, alpha=255):
        if 0 <= x < W and 0 <= y < W:
            row = self.rows[y]
            i = x * 3
            if alpha >= 255:
                row[i], row[i + 1], row[i + 2] = color
            else:
                a = alpha / 255.0
                row[i] = int(row[i] * (1 - a) + color[0] * a)
                row[i + 1] = int(row[i + 1] * (1 - a) + color[1] * a)
                row[i + 2] = int(row[i + 2] * (1 - a) + color[2] * a)

    def _span(self, y, x0, x1, color, alpha=255):
        if y < 0 or y >= W:
            return
        x0 = max(0, x0)
        x1 = min(W - 1, x1)
        if x1 < x0:
            return
        row = self.rows[y]
        if alpha >= 255:
            row[x0 * 3:(x1 + 1) * 3] = bytes(color) * (x1 - x0 + 1)
        else:
            for x in range(x0, x1 + 1):
                self._put(x, y, color, alpha)

    def rect(self, x0, y0, x1, y1, color, alpha=255):
        for y in range(int(y0 * SS), int(y1 * SS) + 1):
            self._span(y, int(x0 * SS), int(x1 * SS), color, alpha)

    def ellipse(self, cx, cy, rx, ry, color, rot=0.0, alpha=255):
        """Filled ellipse, optionally rotated by rot degrees."""
        r = math.hypot(rx, ry)
        ca, sa = math.cos(math.radians(rot)), math.sin(math.radians(rot))
        for y in range(int((cy - r) * SS), int((cy + r) * SS) + 1):
            dy = y / SS - cy
            # scan the row in segments using the quadratic form
            # solve ( (dx*ca+dy*sa)/rx )^2 + ( (-dx*sa+dy*ca)/ry )^2 = 1
            A = (ca / rx) ** 2 + (sa / ry) ** 2
            B = 2 * dy * (ca * sa / rx ** 2 - sa * ca / ry ** 2)
            C = (dy * sa / rx) ** 2 + (dy * ca / ry) ** 2 - 1
            disc = B * B - 4 * A * C
            if disc < 0:
                continue
            sq = math.sqrt(disc)
            xa = (-B - sq) / (2 * A)
            xb = (-B + sq) / (2 * A)
            self._span(y, int((cx + xa) * SS), int((cx + xb) * SS),
                       color, alpha)

    def disc(self, cx, cy, r, color, alpha=255):
        self.ellipse(cx, cy, r, r, color, alpha=alpha)

    def ring(self, cx, cy, r, width, color, a0=0.0, a1=360.0, alpha=255):
        """Arc stroke: angles in degrees, 0 = east, growing clockwise
        (screen coordinates, y down)."""
        ro = r + width / 2
        ri = max(0.0, r - width / 2)
        full = (a1 - a0) >= 360.0
        for y in range(int((cy - ro) * SS), int((cy + ro) * SS) + 1):
            dy = y / SS - cy
            if abs(dy) > ro:
                continue
            xo = math.sqrt(max(0.0, ro * ro - dy * dy))
            xi = math.sqrt(max(0.0, ri * ri - dy * dy)) if abs(dy) < ri else 0.0
            spans = [(-xo, -xi), (xi, xo)] if xi > 0 else [(-xo, xo)]
            for xa, xb in spans:
                if full:
                    self._span(y, int((cx + xa) * SS), int((cx + xb) * SS),
                               color, alpha)
                else:
                    for x in range(int((cx + xa) * SS),
                                   int((cx + xb) * SS) + 1):
                        ang = math.degrees(math.atan2(dy, x / SS - cx)) % 360
                        lo, hi = a0 % 360, a1 % 360
                        inside = (lo <= ang <= hi) if lo <= hi else \
                            (ang >= lo or ang <= hi)
                        if inside:
                            self._put(x, y, color, alpha)

    def polygon(self, pts, color, alpha=255):
        ys = [p[1] for p in pts]
        for y in range(int(min(ys) * SS), int(max(ys) * SS) + 1):
            fy = y / SS
            xs = []
            n = len(pts)
            for i in range(n):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % n]
                if (y1 <= fy < y2) or (y2 <= fy < y1):
                    xs.append(x1 + (fy - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self._span(y, int(xs[i] * SS), int(xs[i + 1] * SS),
                           color, alpha)

    def capsule(self, x1, y1, x2, y2, width, color, alpha=255):
        r = width / 2
        dx, dy = x2 - x1, y2 - y1
        length2 = dx * dx + dy * dy
        for y in range(int((min(y1, y2) - r) * SS),
                       int((max(y1, y2) + r) * SS) + 1):
            fy = y / SS
            for x in range(int((min(x1, x2) - r) * SS),
                           int((max(x1, x2) + r) * SS) + 1):
                fx = x / SS
                t = 0.0 if length2 == 0 else max(
                    0.0, min(1.0, ((fx - x1) * dx + (fy - y1) * dy) / length2))
                px, py = x1 + t * dx, y1 + t * dy
                if (fx - px) ** 2 + (fy - py) ** 2 <= r * r:
                    self._put(x, y, color, alpha)

    def curve(self, pts, width, color, alpha=255):
        """Smooth thick stroke through points (Catmull-Rom sampling)."""
        if len(pts) < 3:
            for a, b in zip(pts, pts[1:]):
                self.capsule(a[0], a[1], b[0], b[1], width, color, alpha)
            return
        ext = [pts[0]] + list(pts) + [pts[-1]]
        samples = []
        for i in range(len(ext) - 3):
            p0, p1, p2, p3 = ext[i:i + 4]
            for j in range(16):
                t = j / 16
                t2, t3 = t * t, t * t * t
                samples.append((
                    0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t +
                           (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2 +
                           (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3),
                    0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t +
                           (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2 +
                           (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)))
        samples.append(pts[-1])
        for a, b in zip(samples, samples[1:]):
            self.capsule(a[0], a[1], b[0], b[1], width, color, alpha)

    # -- outlined shapes: ink silhouette first, fill on top -------------
    def oellipse(self, cx, cy, rx, ry, color, rot=0.0, w=7):
        self.ellipse(cx, cy, rx + w / 2, ry + w / 2, INK, rot)
        self.ellipse(cx, cy, rx - w / 2, ry - w / 2, color, rot)

    def odisc(self, cx, cy, r, color, w=7):
        self.oellipse(cx, cy, r, r, color, w=w)

    def opolygon(self, pts, color, w=7):
        self.polygon(pts, color)
        n = len(pts)
        for i in range(n):
            a, b = pts[i], pts[(i + 1) % n]
            self.capsule(a[0], a[1], b[0], b[1], w, INK)

    def ocapsule(self, x1, y1, x2, y2, width, color, w=6):
        self.capsule(x1, y1, x2, y2, width + w, INK)
        self.capsule(x1, y1, x2, y2, width, color)

    def to_png(self):
        # box-downsample SS x SS, then encode with Sub filtering
        raw = bytearray()
        prev = None
        for y in range(SIZE):
            row = bytearray(SIZE * 3)
            for x in range(SIZE):
                r = g = b = 0
                for dy in range(SS):
                    src = self.rows[y * SS + dy]
                    for dx in range(SS):
                        i = (x * SS + dx) * 3
                        r += src[i]
                        g += src[i + 1]
                        b += src[i + 2]
                n = SS * SS
                row[x * 3:x * 3 + 3] = bytes((r // n, g // n, b // n))
            filt = bytearray(SIZE * 3)
            for i in range(SIZE * 3):
                left = row[i - 3] if i >= 3 else 0
                filt[i] = (row[i] - left) & 0xFF
            raw.append(1)
            raw += filt
            prev = row
        def chunk(kind, data):
            return (struct.pack(">I", len(data)) + kind + data +
                    struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))
        ihdr = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0)
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
                chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
                chunk(b"IEND", b""))


def rot_pt(x, y, cx, cy, deg):
    a = math.radians(deg)
    dx, dy = x - cx, y - cy
    return (cx + dx * math.cos(a) - dy * math.sin(a),
            cy + dx * math.sin(a) + dy * math.cos(a))


def draw_room(c):
    # wall with a soft vertical gradient, floor with plank lines
    for y in range(0, 768, 4):
        t = y / 768
        col = tuple(int(WALL_TOP[i] + (WALL_BOT[i] - WALL_TOP[i]) * t)
                    for i in range(3))
        c.rect(0, y, SIZE, y + 4, col)
    c.rect(0, 768, SIZE, SIZE, FLOOR)
    for x in range(-200, SIZE + 200, 170):
        c.capsule(x, 768, x - 90, SIZE, 4, FLOOR_LINE)
    c.rect(0, 752, SIZE, 772, (255, 244, 220))
    c.capsule(0, 752, SIZE, 752, 5, INK)
    c.capsule(0, 772, SIZE, 772, 5, INK)

    # round-topped window, morning sun already up
    c.opolygon([(96, 392), (96, 196), (150, 108), (250, 76),
                (350, 108), (404, 196), (404, 392)], SKY, w=9)
    c.disc(322, 168, 44, SUN)
    c.ring(322, 168, 44, 6, INK)
    for ang in range(0, 360, 45):
        a = math.radians(ang)
        c.capsule(322 + 56 * math.cos(a), 168 + 56 * math.sin(a),
                  322 + 74 * math.cos(a), 168 + 74 * math.sin(a), 7, GOLD_D)
    for (hcx, hcy, hrx, hry, col) in [(180, 402, 170, 66, HILL),
                                       (368, 414, 150, 58, (116, 184, 112))]:
        pts = []
        for i in range(37):
            a = math.radians(180 + i * 5)
            pts.append((min(400, max(100, hcx + hrx * math.cos(a))),
                        min(390, hcy + hry * math.sin(a))))
        c.polygon(pts + [(400, 390), (100, 390)], col)
    c.capsule(250, 84, 250, 392, 9, INK)
    c.capsule(96, 268, 404, 268, 9, INK)
    c.rect(78, 392, 422, 414, (255, 244, 220))
    c.capsule(78, 392, 422, 392, 6, INK)
    c.capsule(78, 414, 422, 414, 6, INK)
    # sunlight spilling toward the cat
    c.polygon([(404, 300), (760, 700), (560, 760), (300, 414)],
              (255, 226, 140), alpha=70)

    # rug
    c.oellipse(545, 888, 452, 104, RUG, w=8)
    c.ellipse(545, 888, 392, 78, RUG_IN)
    c.ring(545, 888, 0, 0, RUG)  # no-op keeps helper exercised
    for ang in range(0, 360, 24):
        a = math.radians(ang)
        c.disc(545 + 420 * math.cos(a), 888 + 90 * math.sin(a), 9,
               (255, 214, 120))


def draw_cat(c):
    # cushion the cat has melted into
    c.oellipse(715, 805, 300, 108, CUSHION, w=8)
    c.ellipse(715, 782, 262, 80, CUSHION_D)
    c.ellipse(715, 768, 248, 72, CUSHION)
    for x in range(500, 950, 76):
        c.disc(x, 838, 10, (255, 214, 120))
        c.disc(x + 38, 862, 10, PINK)

    # tail wrapped around the front, striped, tip flicking lazily
    c.curve([(905, 760), (880, 850), (760, 892), (620, 884),
             (520, 852), (478, 806)], 58, INK)
    c.curve([(905, 760), (880, 850), (760, 892), (620, 884),
             (520, 852), (478, 806)], 46, CAT)
    c.disc(478, 806, 25, CREAM)
    c.ring(478, 806, 25, 6, INK)

    # body: one big contented loaf, belly up a little
    c.oellipse(738, 672, 256, 186, CAT, rot=-6, w=9)
    c.ellipse(748, 730, 168, 104, CREAM, rot=-6)
    # back stripes
    for (x, y, tilt) in [(640, 512, -18), (724, 494, -6),
                         (806, 506, 8), (876, 544, 22)]:
        c.capsule(x, y, x + tilt, y + 52, 17, CAT_D)
    # side stripes
    for (x, y) in [(912, 650), (896, 716)]:
        c.capsule(x, y, x - 48, y + 14, 15, CAT_D)

    # one hind paw kicked up in the air, pink pads showing
    c.ocapsule(872, 640, 946, 540, 62, CAT, w=8)
    c.oellipse(958, 512, 52, 62, CAT, rot=18, w=8)
    c.ellipse(962, 528, 26, 30, PINK, rot=18)
    for (x, y) in [(928, 472), (958, 458), (988, 470)]:
        c.disc(x, y, 12, PINK)
        c.ring(x, y, 12, 4, INK)

    # front paws stretched out under the chin, toward the clock
    c.ocapsule(620, 752, 500, 788, 58, CAT, w=8)
    c.oellipse(486, 792, 46, 34, CREAM, rot=-8, w=7)
    for dx in (-18, 0, 18):
        c.capsule(486 + dx, 774, 486 + dx, 792, 5, CAT_D)
    c.ocapsule(650, 790, 548, 826, 54, CAT, w=8)
    c.oellipse(534, 830, 42, 31, CREAM, rot=-6, w=7)
    for dx in (-16, 0, 16):
        c.capsule(534 + dx, 814, 534 + dx, 830, 5, CAT_D)

    # head resting sideways on the paws
    hx, hy = 618, 602
    # far ear, flopped flat
    c.oellipse(hx + 96, hy - 108, 62, 30, CAT, rot=38, w=8)
    c.ellipse(hx + 96, hy - 108, 38, 16, PINK, rot=38)
    # near ear, upright but unbothered
    c.opolygon([(hx - 118, hy - 78), (hx - 128, hy - 196),
                (hx - 28, hy - 128)], CAT, w=8)
    c.polygon([(hx - 104, hy - 96), (hx - 110, hy - 168),
               (hx - 52, hy - 120)], PINK)
    # forehead stripes
    c.odisc(hx, hy, 140, CAT, w=9)
    for dx in (-44, 0, 44):
        c.capsule(hx + dx, hy - 140, hx + dx, hy - 104, 13, CAT_D)
    # muzzle
    c.ellipse(hx - 52, hy + 62, 74, 52, CREAM)
    c.ellipse(hx + 34, hy + 70, 60, 44, CREAM)
    # blissfully shut eyes: two deep downward curves
    c.ring(hx - 62, hy - 6, 34, 11, INK, a0=15, a1=165)
    c.ring(hx + 62, hy - 6, 34, 11, INK, a0=15, a1=165)
    # nose and tiny contented mouth
    c.opolygon([(hx - 20, hy + 38), (hx + 20, hy + 38),
                (hx, hy + 62)], PINK_D, w=5)
    c.ring(hx - 17, hy + 58, 17, 7, INK, a0=10, a1=170)
    c.ring(hx + 17, hy + 58, 17, 7, INK, a0=10, a1=170)
    # blush and whiskers
    c.ellipse(hx - 112, hy + 48, 26, 15, PINK, alpha=170)
    c.ellipse(hx + 112, hy + 48, 26, 15, PINK, alpha=170)
    for (dy, tilt) in [(-8, -14), (12, 0), (32, 14)]:
        c.capsule(hx - 96, hy + 44 + dy, hx - 196, hy + 44 + dy + tilt,
                  5, INK)
        c.capsule(hx + 96, hy + 44 + dy, hx + 188, hy + 44 + dy + tilt,
                  5, INK)

    # fluffy pink earmuffs: the whole defence, and it is enough
    c.ring(hx, hy + 6, 150, 20, PINK_D, a0=195, a1=345)
    for ex in (hx - 142, hx + 142):
        for ang in range(0, 360, 40):
            a = math.radians(ang)
            c.disc(ex + 40 * math.cos(a), hy + 18 + 40 * math.sin(a),
                   26, PINK)
        c.odisc(ex, hy + 18, 52, PINK, w=7)
        c.disc(ex, hy + 18, 30, (255, 196, 214))
        c.disc(ex, hy + 18, 13, PINK_D)

    # dream bubble: fish, obviously
    for (x, y, r) in [(700, 392, 16), (742, 348, 24), (792, 306, 34)]:
        c.odisc(x, y, r, WHITE, w=6)
    for (x, y, r) in [(846, 232, 84), (768, 262, 58), (920, 262, 60),
                      (846, 292, 66)]:
        c.disc(x, y, r, WHITE)
    for (x, y, r) in [(846, 232, 84), (768, 262, 58), (920, 262, 60)]:
        c.ring(x, y, r, 7, INK, a0=180, a1=360)
    c.ring(846, 292, 66, 7, INK, a0=20, a1=160)
    # the fish itself
    c.oellipse(836, 248, 62, 36, FISH, w=7)
    c.opolygon([(892, 248), (944, 214), (944, 282)], TEAL, w=7)
    c.disc(806, 240, 9, INK)
    c.disc(809, 237, 3, WHITE)
    c.ring(852, 248, 20, 6, TEAL_D, a0=110, a1=250)
    c.opolygon([(832, 272), (856, 296), (818, 292)], TEAL, w=5)
    for (x, y, r) in [(762, 216, 9), (740, 192, 7), (722, 172, 5)]:
        c.ring(x, y, r, 4, TEAL)


def draw_clock(c):
    cx, cy = 218, 648
    tilt = -8  # leaning into the effort

    def P(x, y):
        return rot_pt(x, y, cx, cy, tilt)

    def cap(x1, y1, x2, y2, w, col):
        a, b = P(x1, y1), P(x2, y2)
        c.capsule(a[0], a[1], b[0], b[1], w, col)

    def ocap(x1, y1, x2, y2, w, col, ow=6):
        a, b = P(x1, y1), P(x2, y2)
        c.ocapsule(a[0], a[1], b[0], b[1], w, col, w=ow)

    # legs: one planted, one kicking mid-rattle, big shoes
    ocap(cx - 62, cy + 138, cx - 96, cy + 226, 26, INK, ow=0)
    ocap(cx + 60, cy + 130, cx + 116, cy + 182, 26, INK, ow=0)
    for (x, y, rot) in [(cx - 116, cy + 238, -6), (cx + 140, cy + 192, 24)]:
        p = P(x, y)
        c.oellipse(p[0], p[1], 52, 26, (70, 52, 44), rot=rot + tilt, w=7)
        q = P(x - 6, y - 12)
        c.ellipse(q[0], q[1], 34, 12, (110, 86, 72), rot=rot + tilt)

    # arm with the megaphone, aimed straight at the cat's earmuff
    ocap(cx + 108, cy - 30, cx + 138, cy - 122, 30, RED, ow=7)
    # arm offering coffee, the last resort
    ocap(cx - 112, cy + 66, cx - 140, cy + 140, 30, RED, ow=7)
    mug = (98, 816)
    c.opolygon([(mug[0] - 40, mug[1] - 34), (mug[0] + 40, mug[1] - 34),
                (mug[0] + 32, mug[1] + 40), (mug[0] - 32, mug[1] + 40)],
               TEAL, w=7)
    c.ellipse(mug[0], mug[1] - 34, 40, 12, COFFEE)
    c.ring(mug[0], mug[1] - 34, 40, 5, INK)
    c.ring(mug[0] - 52, mug[1] + 2, 22, 11, TEAL_D, a0=90, a1=270)
    # steam curls
    for dx in (-16, 14):
        sx, sy = mug[0] + dx, mug[1] - 58
        c.curve([(sx, sy), (sx - 12, sy - 26), (sx + 10, sy - 52),
                 (sx - 6, sy - 80)], 7, (170, 190, 205))
    # little white-gloved hand under the mug
    hand = (128, 796)
    c.odisc(hand[0], hand[1], 24, WHITE, w=6)

    # bells on top, shaking hard enough to blur
    for side in (-1, 1):
        bx, by = cx + side * 104, cy - 168
        cap(cx + side * 66, cy - 118, bx, by + 26, 16, INK)
        p = P(bx, by)
        c.oellipse(p[0], p[1], 66, 48, GOLD, rot=side * 32 + tilt, w=8)
        q = P(bx - side * 18, by - 18)
        c.ellipse(q[0], q[1], 30, 15, (255, 226, 150),
                  rot=side * 32 + tilt)
        # motion arcs around each bell
        for r in (86, 112):
            c.ring(p[0], p[1], r, 8, TEAL_D,
                   a0=(150 if side < 0 else 300),
                   a1=(215 if side < 0 else 30))
    # crack in the right bell: this is not its first failure
    pts = [P(cx + 128, cy - 196), P(cx + 112, cy - 172),
           P(cx + 132, cy - 158), P(cx + 118, cy - 136)]
    for a, b in zip(pts, pts[1:]):
        c.capsule(a[0], a[1], b[0], b[1], 6, INK)
    # hammer between the bells, mid-swing, spring popped out
    cap(cx, cy - 138, cx + 30, cy - 196, 13, INK)
    hp = P(cx + 36, cy - 202)
    c.odisc(hp[0], hp[1], 19, RED_D, w=6)
    spring = [(cx - 30 + 14 * math.sin(i * 1.9), cy - 150 - i * 13)
              for i in range(6)]
    c.curve([P(x, y) for x, y in spring], 7, (120, 120, 130))

    # body and face
    c.odisc(cx, cy, 142, RED, w=10)
    c.ellipse(cx - 58, cy - 96, 62, 30, (244, 116, 106), rot=-32)
    c.odisc(cx, cy, 114, FACE, w=8)
    # tick marks only -- no numerals, no text anywhere
    for i in range(12):
        a = math.radians(i * 30 - 90)
        big = i % 3 == 0
        r1 = 84 if big else 92
        cap(cx + r1 * math.cos(a), cy + r1 * math.sin(a),
            cx + 103 * math.cos(a), cy + 103 * math.sin(a),
            11 if big else 7, INK)
    # hands flung up in despair
    cap(cx, cy + 6, cx - 52, cy - 74, 15, INK)
    cap(cx, cy + 6, cx + 76, cy - 40, 11, RED_D)
    c.odisc(cx, cy + 6, 15, GOLD, w=6)

    # the face: bulging eyes locked on the cat, shouting mouth
    for side in (-1, 1):
        ex, ey = P(cx + side * 46, cy - 34)
        c.odisc(ex, ey, 30, WHITE, w=7)
        px, py = P(cx + side * 46 + 13, cy - 30)
        c.disc(px, py, 12, INK)
        c.disc(px + 4, py - 4, 4, WHITE)
        # desperate angled brows
        cap(cx + side * 18, cy - 84, cx + side * 74, cy - 66, 12, INK)
    mx, my = P(cx + 6, cy + 72)
    c.oellipse(mx, my, 42, 34, (122, 44, 44), rot=tilt, w=7)
    tx, ty = P(cx + 6, cy + 88)
    c.ellipse(tx, ty, 26, 15, PINK_D, rot=tilt)
    for side in (-1, 1):
        bx, by = P(cx + side * 92, cy + 34)
        c.ellipse(bx, by, 22, 13, PINK, alpha=150)

    # sweat flying off: maximum effort, zero effect
    for (x, y, rot) in [(cx - 168, cy - 96, -30), (cx - 182, cy + 6, -70),
                        (cx - 128, cy - 196, -45)]:
        p = P(x, y)
        c.oellipse(p[0], p[1], 15, 24, (120, 200, 240), rot=rot, w=5)
        q = P(x, y - 30)
        c.opolygon([(p[0] - 11, p[1] - 12), (p[0] + 11, p[1] - 12),
                    (q[0], q[1])], (120, 200, 240), w=5)

    # megaphone cone, blasting diagonally up at the cat's earmuff
    base = P(cx + 138, cy - 122)
    tip = (base[0] + 96, base[1] + 44)      # centre of the wide mouth
    perp = (-0.44, 0.90)                     # across the cone's axis
    mouth_top = (tip[0] + perp[0] * 68, tip[1] + perp[1] * 68)
    mouth_bot = (tip[0] - perp[0] * 68, tip[1] - perp[1] * 68)
    c.opolygon([base, mouth_top, mouth_bot], TEAL, w=8)
    c.oellipse(tip[0], tip[1], 20, 68, TEAL_D, rot=26, w=8)
    c.ellipse(tip[0], tip[1], 11, 48, (18, 70, 92), rot=26)
    c.capsule(base[0] + 30, base[1] + 2, base[0] + 44, base[1] + 34,
              12, GOLD)
    hand2 = (base[0] + 4, base[1] + 14)
    c.odisc(hand2[0], hand2[1], 23, WHITE, w=6)

    # sound waves rolling out -- and bouncing off the earmuff
    sx, sy = tip[0] + 26, tip[1] + 12
    for r in (32, 62, 92):
        c.ring(sx, sy, r, 12, RED, a0=-24, a1=58)
    # impact star where the noise dies on the earmuff
    ex, ey = 472, 596
    star = []
    for i in range(16):
        a = math.radians(i * 22.5)
        r = 34 if i % 2 == 0 else 14
        star.append((ex + r * math.cos(a), ey + r * math.sin(a)))
    c.opolygon(star, GOLD, w=6)
    # deflected squiggles drifting away, defeated
    c.curve([(500, 520), (528, 494), (506, 468), (536, 444)], 8, TEAL_D)
    c.curve([(452, 706), (424, 732), (448, 758), (422, 784)], 8, TEAL_D)

    # vibration lines at the feet
    for (x, y) in [(cx - 160, cy + 232), (cx + 196, cy + 128)]:
        c.capsule(x - 26, y, x + 26, y, 9, TEAL_D)


def draw_defeated(c):
    # two earlier alarm clocks that already gave up, in a heap
    for (x, y, r, rot) in [(308, 950, 46, -18), (388, 970, 36, 24)]:
        c.odisc(x, y, r, (150, 160, 175), w=7)
        c.odisc(x, y, r - 14, (226, 230, 238), w=6)
        for side in (-1, 1):
            ex, ey = x + side * r * 0.36, y - r * 0.22
            s = r * 0.17
            c.capsule(ex - s, ey - s, ex + s, ey + s, 7, INK)
            c.capsule(ex - s, ey + s, ex + s, ey - s, 7, INK)
        c.ring(x, y + r * 0.52, r * 0.3, 7, INK, a0=200, a1=340)
        bx, by = rot_pt(x - r * 0.7, y - r * 1.05, x, y, rot)
        c.oellipse(bx, by, r * 0.42, r * 0.3, GOLD_D, rot=rot - 30, w=6)


def main():
    c = Canvas()
    draw_room(c)
    draw_defeated(c)
    draw_cat(c)
    draw_clock(c)
    png = c.to_png()
    out = "/output/entry.png"
    try:
        os.makedirs("/output", exist_ok=True)
        with open(out, "wb") as fh:
            fh.write(png)
    except OSError:
        out = "entry.png"
        with open(out, "wb") as fh:
            fh.write(png)
    print(f"wrote {out} ({len(png)} bytes)")


if __name__ == "__main__":
    main()
