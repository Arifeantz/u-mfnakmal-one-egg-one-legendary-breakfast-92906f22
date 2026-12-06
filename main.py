#!/usr/bin/env python3
"""One Egg, One Sunrise — a code-drawn 1024x1024 breakfast photograph.

Draws a single-egg breakfast plate ("egg in a hole": one sunny-side-up egg
baked into a slice of toast, yolk like a rising sun) with toast soldiers,
herbs, black coffee and morning light. Pure Python stdlib: a hand-rolled
PNG writer (zlib + struct), deterministic (fixed seed, no time, no random
module state beyond a seeded LCG), no network, no external files.

Writes $MAKEFUN_OUTPUT_DIR/entry.png (default /output/entry.png).
"""
import math
import os
import struct
import zlib

W = H = 1024


# ---------------------------------------------------------------- helpers
def clamp(v, lo=0, hi=255):
    return lo if v < lo else hi if v > hi else v


def smoothstep(a, b, x):
    t = (x - a) / (b - a) if b != a else 0.0
    t = 0.0 if t < 0.0 else 1.0 if t > 1.0 else t
    return t * t * (3.0 - 2.0 * t)


def hash2(x, y):
    """Deterministic value noise in [0, 1) from integer coords."""
    h = (x * 374761393 + y * 668265263) & 0xFFFFFFFF
    h = (h ^ (h >> 13)) * 1274126177 & 0xFFFFFFFF
    h = (h ^ (h >> 16)) & 0xFFFFFFFF
    return h / 4294967296.0


def vnoise(x, y):
    """Smooth value noise, x/y floats."""
    xi, yi = int(math.floor(x)), int(math.floor(y))
    xf, yf = x - xi, y - yi
    u = xf * xf * (3 - 2 * xf)
    v = yf * yf * (3 - 2 * yf)
    a = hash2(xi, yi)
    b = hash2(xi + 1, yi)
    c = hash2(xi, yi + 1)
    d = hash2(xi + 1, yi + 1)
    return a + (b - a) * u + (c - a) * v + (a - b - c + d) * u * v


def lerp(a, b, t):
    return a + (b - a) * t


class Canvas:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.px = [bytearray(w * 3) for _ in range(h)]

    def set(self, x, y, r, g, b):
        if 0 <= x < self.w and 0 <= y < self.h:
            row = self.px[y]
            i = x * 3
            row[i] = clamp(int(r))
            row[i + 1] = clamp(int(g))
            row[i + 2] = clamp(int(b))

    def blend(self, x, y, r, g, b, a):
        """Blend colour (r,g,b) over pixel with alpha a in [0,1]."""
        if a <= 0.0 or not (0 <= x < self.w and 0 <= y < self.h):
            return
        if a >= 1.0:
            self.set(x, y, r, g, b)
            return
        row = self.px[y]
        i = x * 3
        row[i] = clamp(int(row[i] + (r - row[i]) * a))
        row[i + 1] = clamp(int(row[i + 1] + (g - row[i + 1]) * a))
        row[i + 2] = clamp(int(row[i + 2] + (b - row[i + 2]) * a))

    def get(self, x, y):
        row = self.px[y]
        i = x * 3
        return row[i], row[i + 1], row[i + 2]

    def fill_ellipse(self, cx, cy, rx, ry, color, alpha=1.0):
        r, g, b = color
        x0 = max(0, int(cx - rx) - 1)
        x1 = min(self.w - 1, int(cx + rx) + 1)
        y0 = max(0, int(cy - ry) - 1)
        y1 = min(self.h - 1, int(cy + ry) + 1)
        for y in range(y0, y1 + 1):
            dy = (y - cy) / ry
            dx = math.sqrt(max(0.0, 1.0 - dy * dy))
            xa = int(cx - dx * rx)
            xb = int(cx + dx * rx)
            if alpha >= 1.0:
                row = self.px[y]
                for x in range(max(xa, 0), min(xb, self.w - 1) + 1):
                    i = x * 3
                    row[i] = r
                    row[i + 1] = g
                    row[i + 2] = b
            else:
                for x in range(max(xa, 0), min(xb, self.w - 1) + 1):
                    self.blend(x, y, r, g, b, alpha)

    def ring_ellipse(self, cx, cy, rx, ry, width, color, alpha=1.0):
        """Soft ring: pixels whose normalised radius is within width of 1."""
        r, g, b = color
        x0 = max(0, int(cx - rx) - 2)
        x1 = min(self.w - 1, int(cx + rx) + 2)
        y0 = max(0, int(cy - ry) - 2)
        y1 = min(self.h - 1, int(cy + ry) + 2)
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                d = math.sqrt(((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2)
                a = alpha * (1.0 - smoothstep(0.0, width, abs(d - 1.0)))
                if a > 0.01:
                    self.blend(x, y, r, g, b, a)


def write_png(path, canvas):
    raw = bytearray()
    w = canvas.w
    for y in range(canvas.h):
        raw.append(0)  # filter: none
        raw += canvas.px[y]
    comp = zlib.compress(bytes(raw), 9)

    def chunk(typ, data):
        c = struct.pack(">I", len(data)) + typ + data
        c += struct.pack(">I", zlib.crc32(typ + data) & 0xFFFFFFFF)
        return c

    ihdr = struct.pack(">IIBBBBB", w, canvas.h, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", ihdr)
    png += chunk(b"IDAT", comp)
    png += chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


# ------------------------------------------------------------------- scene
def draw(c):
    W_, H_ = c.w, c.h

    # 1. Wood table: warm brown, horizontal grain, soft vertical light falloff.
    for y in range(H_):
        row = c.px[y]
        vgrad = 1.0 - 0.16 * (y / H_)          # slightly lighter at top
        for x in range(W_):
            g1 = vnoise(x * 0.012, y * 0.05)   # long grain streaks
            g2 = vnoise(x * 0.05, y * 0.35)    # fine grain
            base = 122 + 26 * g1 + 10 * g2
            r = clamp(base * 1.28 * vgrad)
            g = clamp(base * 0.82 * vgrad)
            b = clamp(base * 0.48 * vgrad)
            i = x * 3
            row[i] = int(r)
            row[i + 1] = int(g)
            row[i + 2] = int(b)

    # Warm morning light wash from the top-left.
    for y in range(H_):
        for x in range(W_):
            t = 1.0 - (x / W_ * 0.55 + y / H_ * 0.45)
            a = 0.10 * max(0.0, t)
            if a > 0.003:
                c.blend(x, y, 255, 214, 140, a)

    # faint plank seams in the wood (wavy horizontal lines)
    for seam_y in (150, 912):
        for x in range(W_):
            y = seam_y + int(6 * math.sin(x * 0.004 + seam_y))
            for dy in range(-1, 2):
                c.blend(x, y + dy, 74, 48, 24, 0.35 if dy == 0 else 0.15)

    # 2. Soft shadow under the plate.
    c.fill_ellipse(516, 592, 415, 315, (52, 30, 14), alpha=0.34)
    c.fill_ellipse(512, 584, 405, 305, (60, 36, 18), alpha=0.22)

    # 3. Ceramic plate: cream with a rim ring and inner shading.
    c.fill_ellipse(512, 566, 402, 300, (243, 233, 210))
    c.fill_ellipse(512, 566, 402, 300, (250, 242, 222), alpha=0.0)  # no-op keep
    # inner well shading
    for y in range(280, 856):
        for x in range(120, 908):
            d = math.sqrt(((x - 512) / 402.0) ** 2 + ((y - 566) / 300.0) ** 2)
            if d < 1.0:
                shade = 1.0 - 0.10 * smoothstep(0.55, 1.0, d)
                # warm tint near the bottom edge
                warm = 0.05 * smoothstep(0.6, 1.0, (y - 566) / 300.0)
                r, g, b = c.get(x, y)
                c.set(x, y, r * shade + 255 * warm * 0.4,
                      g * shade + 200 * warm * 0.4, b * shade + 120 * warm * 0.4)
    c.ring_ellipse(512, 566, 386, 286, 0.012, (196, 172, 132), alpha=0.85)
    c.ring_ellipse(512, 566, 402, 300, 0.008, (214, 192, 152), alpha=0.9)
    # plate highlight arc (upper-left)
    c.ring_ellipse(512, 566, 372, 274, 0.02, (255, 250, 235), alpha=0.35)

    # 4. Toast slice: rounded square, golden crust, toasted crumb.
    tx, ty, ts, tr = 512, 560, 420, 64  # centre, size, corner radius
    x0, x1 = tx - ts // 2, tx + ts // 2
    y0, y1 = ty - ts // 2, ty + ts // 2
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            # rounded-rect signed distance
            qx = abs(x - tx) - (ts // 2 - tr)
            qy = abs(y - ty) - (ts // 2 - tr)
            ox = max(qx, 0.0)
            oy = max(qy, 0.0)
            d = math.sqrt(ox * ox + oy * oy) - tr
            if d > 0:
                continue
            edge = smoothstep(0.0, -26.0, d)  # 0 deep inside -> 1 at edge
            n = vnoise(x * 0.09, y * 0.09)
            # crumb base, golden toward the crust
            r = lerp(232, 176, edge) + (n - 0.5) * 26
            g = lerp(196, 122, edge) + (n - 0.5) * 22
            b = lerp(128, 62, edge) + (n - 0.5) * 16
            # toasty blotches
            blot = vnoise(x * 0.03 + 7.3, y * 0.03 + 2.1)
            if blot > 0.62:
                f = (blot - 0.62) * 1.6
                r = lerp(r, 168, f * 0.7)
                g = lerp(g, 108, f * 0.7)
                b = lerp(b, 52, f * 0.7)
            c.set(x, y, r, g, b)
    # crisp crust outline around the toast
    for y in range(y0 - 2, y1 + 3):
        for x in range(x0 - 2, x1 + 3):
            qx = abs(x - tx) - (ts // 2 - tr)
            qy = abs(y - ty) - (ts // 2 - tr)
            d = math.sqrt(max(qx, 0.0) ** 2 + max(qy, 0.0) ** 2) - tr
            if -5 < d < 1:
                c.blend(x, y, 146, 92, 34, 0.55 * (1 - abs(d + 2) / 3.0))
    # toast drop shadow onto plate (bottom-right)
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            qx = abs(x - tx) - (ts // 2 - tr)
            qy = abs(y - ty) - (ts // 2 - tr)
            d = math.sqrt(max(qx, 0.0) ** 2 + max(qy, 0.0) ** 2) - tr
            if 0 < d < 14 and x > tx and y > ty - 40:
                c.blend(x, y, 90, 60, 30, 0.16 * (1 - d / 14.0))

    # 5. Egg white: irregular glossy blob filling the toast hole.
    ex, ey = 512, 556
    for y in range(ey - 185, ey + 185):
        for x in range(ex - 185, ex + 185):
            dx, dy = x - ex, y - ey
            ang = math.atan2(dy, dx)
            wob = 1.0 + 0.045 * math.sin(ang * 2.0 + 0.8) \
                + 0.03 * math.sin(ang * 5.0 + 2.6) \
                + 0.07 * (vnoise(math.cos(ang) * 2.2 + 9, math.sin(ang) * 2.2 + 4) - 0.5)
            rr = 158.0 * wob
            dist = math.sqrt(dx * dx + dy * dy)
            if dist > rr:
                continue
            edge = smoothstep(rr - 26.0, rr, dist)
            n = vnoise(x * 0.11, y * 0.11)
            r = lerp(252, 226, edge) + (n - 0.5) * 8
            g = lerp(250, 220, edge) + (n - 0.5) * 8
            b = lerp(244, 205, edge) + (n - 0.5) * 8
            # faint golden tint near the yolk
            near = smoothstep(120.0, 88.0, dist)
            r = lerp(r, 250, near * 0.5)
            g = lerp(g, 226, near * 0.5)
            b = lerp(b, 170, near * 0.5)
            c.set(x, y, r, g, b)
    # white's soft shadow ring where it meets the toast
    for y in range(ey - 175, ey + 175):
        for x in range(ex - 175, ex + 175):
            dx, dy = x - ex, y - ey
            dist = math.sqrt(dx * dx + dy * dy)
            if 138 < dist < 168:
                c.blend(x, y, 150, 110, 60, 0.05)

    # 6. Yolk: the rising sun — glossy dome, radial gradient, highlight.
    yx, yy, yr = 512, 552, 96
    for y in range(yy - yr - 2, yy + yr + 2):
        for x in range(yx - yr - 2, yx + yr + 2):
            dx, dy = x - yx, y - yy
            dist = math.sqrt(dx * dx + dy * dy)
            if dist > yr:
                continue
            t = dist / yr
            # dome shading: bright top-left, deep orange at the rim
            dome = 1.0 - 0.35 * t * t
            warm = 0.5 + 0.5 * ((dx * -0.6 + dy * -0.8) / max(dist, 1.0))
            r = lerp(255, 214, t * 0.85) * (0.92 + 0.16 * warm * dome)
            g = lerp(196, 116, t * 0.9) * (0.90 + 0.18 * warm * dome)
            b = lerp(58, 8, t) * (0.9 + 0.2 * dome)
            c.set(x, y, r, g, b)
    # yolk specular highlight (upper-left)
    c.fill_ellipse(478, 516, 34, 20, (255, 246, 214), alpha=0.85)
    c.fill_ellipse(470, 510, 18, 10, (255, 252, 235), alpha=0.9)
    # yolk rim light (lower-right crescent)
    c.ring_ellipse(514, 554, 96, 96, 0.05, (255, 170, 60), alpha=0.5)
    # a few pepper specks on the white
    for (sx, sy, sr) in [(430, 470, 2), (600, 640, 2), (452, 636, 2),
                         (596, 478, 2), (540, 452, 2), (470, 600, 1)]:
        c.fill_ellipse(sx, sy, sr, sr, (60, 45, 30), alpha=0.8)

    # 7. Herbs: chive flecks and a parsley sprig on the toast.
    herbs = [(392, 420, -0.5), (640, 420, 0.4), (400, 690, 0.9),
             (636, 692, -0.7), (352, 556, 0.2), (676, 540, -0.3),
             (560, 380, 0.6), (470, 736, -0.4)]
    for (hx, hy, rot) in herbs:
        for dy in range(-2, 3):
            for dx in range(-9, 10):
                rx = dx * math.cos(rot) - dy * math.sin(rot)
                ry = dx * math.sin(rot) + dy * math.cos(rot)
                if abs(rx) < 9 and abs(ry) < 2.2:
                    sh = 0.85 + 0.3 * hash2(hx + dx, hy + dy)
                    c.blend(int(hx + rx), int(hy + ry),
                            46 * sh, 122 * sh, 52 * sh, 0.95)
    # parsley: a few small leaves, not a blob
    for (px, py, prx, pry) in [(556, 394, 6, 3), (566, 400, 5, 3),
                               (548, 400, 5, 3), (560, 406, 6, 3),
                               (570, 392, 4, 3)]:
        c.fill_ellipse(px, py, prx, pry, (36, 104, 46), alpha=0.95)
    for (px, py) in [(556, 394), (566, 400), (548, 400)]:
        c.fill_ellipse(px, py, 2, 2, (70, 150, 70), alpha=0.9)

    # 8. Toast soldiers: two strips leaning on the plate's right rim.
    def soldier(cx, cy, length, width, angle):
        ca, sa = math.cos(angle), math.sin(angle)
        # soft shadow first so the strip sits on the plate
        for v in range(-length // 2, length // 2 + 1):
            for u in range(-width // 2, width // 2 + 1):
                x = int(cx + 5 + u * ca - v * sa)
                y = int(cy + 7 + u * sa + v * ca)
                c.blend(x, y, 90, 60, 30, 0.18)
        for v in range(-length // 2, length // 2 + 1):
            for u in range(-width // 2, width // 2 + 1):
                x = int(cx + u * ca - v * sa)
                y = int(cy + u * sa + v * ca)
                edge = abs(u) / (width / 2.0)
                n = vnoise(x * 0.12, y * 0.12)
                r = lerp(234, 178, edge) + (n - 0.5) * 20
                g = lerp(198, 124, edge) + (n - 0.5) * 16
                b = lerp(132, 64, edge) + (n - 0.5) * 12
                c.set(x, y, r, g, b)
                # dark crust along the two long edges
                if abs(u) > width / 2.0 - 3:
                    c.blend(x, y, 140, 88, 32, 0.7)
                # toasted blotches
                if vnoise(x * 0.05 + 3.1, y * 0.05 + 8.7) > 0.66:
                    c.blend(x, y, 170, 110, 54, 0.5)
        # butter patch with a soft edge on the top half
        for v in range(-length // 2 + 6, -length // 2 + 58):
            for u in range(-width // 2 + 6, width // 2 - 5):
                x = int(cx + u * ca - v * sa)
                y = int(cy + u * sa + v * ca)
                a = 0.28 * smoothstep(-width / 2.0 + 6, -width / 2.0 + 12,
                                      u) * smoothstep(width / 2.0 - 5,
                                                      width / 2.0 - 11, u)
                c.blend(x, y, 255, 240, 165, a)

    # two buttered soldiers lying on the plate, leaning on the toast
    soldier(770, 690, 150, 60, -0.50)
    soldier(800, 730, 130, 58, -0.35)

    # 9. Coffee cup, top-right: saucer, cup, black coffee, handle, steam.
    c.fill_ellipse(836, 196, 128, 46, (52, 30, 14), alpha=0.30)
    c.fill_ellipse(830, 188, 134, 48, (240, 230, 208))
    c.ring_ellipse(830, 188, 120, 42, 0.03, (198, 176, 138), alpha=0.8)
    # handle first so the cup wall overlaps its inner end (attached look)
    c.ring_ellipse(926, 176, 30, 26, 0.22, (226, 214, 188), alpha=1.0)
    c.ring_ellipse(926, 176, 30, 26, 0.12, (196, 180, 146), alpha=0.8)
    c.fill_ellipse(830, 176, 92, 62, (226, 214, 188))
    # cup wall shading
    for y in range(118, 240):
        for x in range(740, 924):
            d = math.sqrt(((x - 830) / 92.0) ** 2 + ((y - 176) / 62.0) ** 2)
            if d < 1.0:
                sh = 1.0 - 0.12 * smoothstep(0.3, 1.0, (x - 830) / 92.0)
                r, g, b = c.get(x, y)
                c.set(x, y, r * sh, g * sh, b * sh)
    # coffee surface
    c.fill_ellipse(830, 174, 76, 48, (58, 34, 18))
    c.fill_ellipse(830, 174, 76, 48, (74, 44, 24), alpha=0.0)
    for y in range(128, 224):
        for x in range(756, 908):
            d = math.sqrt(((x - 830) / 76.0) ** 2 + ((y - 174) / 48.0) ** 2)
            if d < 1.0:
                glow = 0.5 + 0.5 * ((x - 830) * -0.7 + (y - 174) * -0.7) / 90.0
                r = 58 + 46 * glow * (1 - d)
                g = 34 + 26 * glow * (1 - d)
                b = 18 + 12 * glow * (1 - d)
                c.set(x, y, r, g, b)
    # coffee highlight crescent (small, warm, upper-left)
    c.fill_ellipse(802, 156, 18, 7, (140, 92, 54), alpha=0.45)

    # 10. Steam curls above the egg and the coffee (translucent white).
    def steam(cx, y_top, y_bot, amp, phase, alpha):
        for y in range(y_top, y_bot):
            t = (y - y_top) / max(1, (y_bot - y_top))
            w = amp * (0.4 + 0.6 * t)
            xoff = w * math.sin((y_bot - y) * 0.045 + phase) \
                + 0.5 * w * math.sin((y_bot - y) * 0.013 + phase * 2.0)
            a = alpha * math.sin(math.pi * t) ** 0.7
            for dx in range(-14, 15):
                fall = 1.0 - abs(dx) / 14.0
                c.blend(int(cx + xoff + dx), y, 255, 250, 240,
                        a * fall * 0.55)

    steam(470, 300, 470, 16, 0.0, 0.26)
    steam(545, 290, 470, 18, 2.1, 0.24)
    steam(512, 260, 470, 14, 4.2, 0.22)
    steam(830, 90, 150, 12, 1.0, 0.20)

    # 11. Warm glow halo around the yolk (the "sunrise").
    for y in range(420, 700):
        for x in range(380, 650):
            d = math.sqrt((x - 512) ** 2 + (y - 552) ** 2)
            a = 0.10 * (1.0 - smoothstep(95.0, 260.0, d))
            if a > 0.003:
                c.blend(x, y, 255, 190, 90, a)

    # 12. Gentle vignette.
    for y in range(H_):
        for x in range(W_):
            d = math.sqrt(((x - 512) / 700.0) ** 2 + ((y - 512) / 700.0) ** 2)
            a = 0.16 * smoothstep(0.72, 1.05, d)
            if a > 0.003:
                c.blend(x, y, 30, 16, 8, a)


# ------------------------------------------------------------- tiny 5x7 font
FONT = {
    'O': [0x0E, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0E],
    'N': [0x11, 0x19, 0x15, 0x13, 0x11, 0x11, 0x11],
    'E': [0x1F, 0x10, 0x10, 0x1E, 0x10, 0x10, 0x1F],
    'G': [0x0E, 0x11, 0x10, 0x17, 0x11, 0x11, 0x0F],
    'S': [0x0F, 0x10, 0x10, 0x0E, 0x01, 0x01, 0x1E],
    'U': [0x11, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0E],
    'R': [0x1E, 0x11, 0x11, 0x1E, 0x14, 0x12, 0x11],
    'I': [0x0E, 0x04, 0x04, 0x04, 0x04, 0x04, 0x0E],
    ',': [0x00, 0x00, 0x00, 0x00, 0x00, 0x0C, 0x04],
    ' ': [0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00],
}


def draw_text(c, text, cx, y, scale, color, alpha=0.9):
    w = (6 * len(text) - 1) * scale
    x = int(cx - w / 2)
    for ch in text:
        glyph = FONT.get(ch, FONT[' '])
        for gy, rowbits in enumerate(glyph):
            for gx in range(5):
                if rowbits & (0x10 >> gx):
                    for dy in range(scale):
                        for dx in range(scale):
                            c.blend(x + gx * scale + dx, y + gy * scale + dy,
                                    color[0], color[1], color[2], alpha)
        x += 6 * scale


def main():
    outdir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(outdir, exist_ok=True)
    c = Canvas(W, H)
    draw(c)
    draw_text(c, "ONE EGG, ONE SUNRISE", 512, 952, 3, (92, 62, 34), 0.85)
    path = os.path.join(outdir, "entry.png")
    size = write_png(path, c)
    print(f"wrote {path} ({size} bytes)")


if __name__ == "__main__":
    main()
