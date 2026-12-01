#!/usr/bin/env python3
"""Tiny Robot Coffee Buddy Art Jam — entry program (program/v1).

Draws one square picture of the cutest tiny robot buddy holding a cup of
coffee, from scratch, with a tiny software rasterizer written in pure
Python stdlib. No network, no fonts on disk, no external files: every
pixel is computed here, deterministically, and written to
/output/entry.png as a PNG (<= 1 MiB, 1024x1024).

Scene: a tiny round robot behind a wooden cafe table, cradling a
terracotta mug of coffee in both hands, steam curling up, a cookie on a
plate and a potted plant beside it, warm morning light.
"""

import math
import os
import struct
import zlib

W = 1024
H = 1024
SS = 2            # supersampling factor (rendered at 2048, downsampled to 1024)
SW = W * SS
OUT_PATH = os.environ.get("ENTRY_OUTPUT", "/output/entry.png")



# ---------------------------------------------------------------- rasterizer

def _lerp(a, b, t):
    return int(round(a + (b - a) * t))


def mix(c1, c2, t):
    """Blend two RGB colours, t=0 -> c1, t=1 -> c2."""
    return (_lerp(c1[0], c2[0], t), _lerp(c1[1], c2[1], t), _lerp(c1[2], c2[2], t))


class Canvas:
    def __init__(self):
        self.buf = bytearray(SW * SW * 3)

    # -- low level ------------------------------------------------------
    def _span(self, y, x0, x1, col):
        """Fill one supersampled row span [x0, x1) with an RGB colour."""
        if y < 0 or y >= SW:
            return
        if x0 < 0:
            x0 = 0
        if x1 > SW:
            x1 = SW
        if x1 <= x0:
            return
        n = x1 - x0
        base = (y * SW + x0) * 3
        self.buf[base:base + n * 3] = bytes(col) * n

    # -- primitives (coords in 1024 output space) ----------------------
    def rect(self, x0, y0, x1, y1, col):
        ya = max(0, int(math.floor(y0 * SS)))
        yb = min(SW, int(math.ceil(y1 * SS)))
        xa = int(round(x0 * SS))
        xb = int(round(x1 * SS))
        for y in range(ya, yb):
            self._span(y, xa, xb, col)

    def vgrad(self, x0, y0, x1, y1, c_top, c_bot):
        """Vertical linear gradient rectangle."""
        ya = max(0, int(math.floor(y0 * SS)))
        yb = min(SW, int(math.ceil(y1 * SS)))
        xa = int(round(x0 * SS))
        xb = int(round(x1 * SS))
        span = max(1, (y1 - y0))
        for y in range(ya, yb):
            t = (y / SS - y0) / span
            if t < 0.0:
                t = 0.0
            elif t > 1.0:
                t = 1.0
            self._span(y, xa, xb, mix(c_top, c_bot, t))

    def ellipse(self, cx, cy, rx, ry, col):
        cx_s, cy_s = cx * SS, cy * SS
        rx_s, ry_s = rx * SS, ry * SS
        ya = max(0, int(math.floor(cy_s - ry_s)))
        yb = min(SW, int(math.ceil(cy_s + ry_s)))
        for y in range(ya, yb):
            dy = (y + 0.5 - cy_s) / ry_s
            if dy < -1.0 or dy > 1.0:
                continue
            dx = rx_s * math.sqrt(max(0.0, 1.0 - dy * dy))
            self._span(y, int(round(cx_s - dx)), int(round(cx_s + dx)), col)

    def circle(self, cx, cy, r, col):
        self.ellipse(cx, cy, r, r, col)

    def soft_ellipse(self, cx, cy, rx, ry, col_in, col_out, steps=14):
        """A soft-edged ellipse: concentric ellipses fading to the outer colour."""
        for i in range(steps, 0, -1):
            t = i / steps
            self.ellipse(cx, cy, rx * t, ry * t, mix(col_in, col_out, t))

    def poly(self, pts, col):
        """Scanline polygon fill. pts: list of (x, y) in output space."""
        pts = [(x * SS, y * SS) for (x, y) in pts]
        if len(pts) < 3:
            return
        ys = [p[1] for p in pts]
        ya = max(0, int(math.floor(min(ys))))
        yb = min(SW, int(math.ceil(max(ys))))
        n = len(pts)
        for y in range(ya, yb):
            yc = y + 0.5
            xs = []
            for i in range(n):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % n]
                if (y0 <= yc < y1) or (y1 <= yc < y0):
                    if y1 != y0:
                        xs.append(x0 + (yc - y0) * (x1 - x0) / (y1 - y0))
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                self._span(y, int(round(xs[k])), int(round(xs[k + 1])), col)

    def rrect(self, x0, y0, x1, y1, r, col):
        """Rounded rectangle."""
        self.rect(x0 + r, y0, x1 - r, y1, col)
        self.rect(x0, y0 + r, x1, y1 - r, col)
        self.ellipse(x0 + r, y0 + r, r, r, col)
        self.ellipse(x1 - r, y0 + r, r, r, col)
        self.ellipse(x0 + r, y1 - r, r, r, col)
        self.ellipse(x1 - r, y1 - r, r, r, col)

    def thick_line(self, x0, y0, x1, y1, w, col):
        """A thick line drawn as a rotated rectangle (w = full width)."""
        dx, dy = x1 - x0, y1 - y0
        ln = math.hypot(dx, dy)
        if ln == 0:
            self.circle(x0, y0, w / 2.0, col)
            return
        nx, ny = -dy / ln * w / 2.0, dx / ln * w / 2.0
        self.poly([(x0 + nx, y0 + ny), (x1 + nx, y1 + ny),
                   (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)], col)
        self.circle(x0, y0, w / 2.0, col)
        self.circle(x1, y1, w / 2.0, col)

    def bezier(self, p0, p1, p2, w, col, steps=20):
        """A thick quadratic bezier curve (smooth tail, steam, thread)."""
        prev = None
        for i in range(steps + 1):
            t = i / steps
            x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t ** 2 * p2[0]
            y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t ** 2 * p2[1]
            if prev is not None:
                self.thick_line(prev[0], prev[1], x, y, w, col)
            prev = (x, y)

    def arc_dots(self, cx, cy, r, a0, a1, dot_r, col, steps=24):
        """A dotted arc (used for smiles and steam)."""
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            self.circle(cx + r * math.cos(a), cy + r * math.sin(a), dot_r, col)

    # -- text (built-in 5x7 bitmap font) -------------------------------
    def text(self, x, y, s, scale, col):
        """Draw text; (x, y) is the top-left, scale is pixels per font pixel."""
        cx = x
        for ch in s.upper():
            g = FONT.get(ch)
            if g is None:
                cx += 6 * scale
                continue
            for row_i, row in enumerate(g):
                for col_i, bit in enumerate(row):
                    if bit == '1':
                        self.rect(cx + col_i * scale, y + row_i * scale,
                                  cx + (col_i + 1) * scale, y + (row_i + 1) * scale, col)
            cx += 6 * scale

    def text_w(self, s, scale):
        return len(s) * 6 * scale - scale

    # -- output ----------------------------------------------------------
    def png_bytes(self):
        """Downsample 2x2 and encode as a deterministic PNG."""
        raw = bytearray()
        stride = SW * 3
        buf = self.buf
        for oy in range(H):
            raw.append(0)  # filter: none
            y0 = (oy * 2) * stride
            y1 = y0 + stride
            row = bytearray(W * 3)
            for ox in range(W):
                i = oy * 2 * stride + ox * 6
                j = i + stride
                for c in range(3):
                    row[ox * 3 + c] = (buf[i + c] + buf[i + 3 + c] +
                                       buf[j + c] + buf[j + 3 + c] + 2) // 4
            raw += row
        data = zlib.compress(bytes(raw), 6)
        png = bytearray()
        png += b"\x89PNG\r\n\x1a\n"

        def chunk(kind, payload):
            png.extend(struct.pack(">I", len(payload)))
            png.extend(kind)
            png.extend(payload)
            png.extend(struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF))

        chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
        chunk(b"IDAT", data)
        chunk(b"IEND", b"")
        return bytes(png)


# 5x7 bitmap font: '#' = on. Only the glyphs the captions need, plus a heart.
FONT = {
    'A': ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    'B': ("11110", "10001", "10001", "11110", "10001", "10001", "11110"),
    'C': ("01110", "10001", "10000", "10000", "10000", "10001", "01110"),
    'D': ("11110", "10001", "10001", "10001", "10001", "10001", "11110"),
    'E': ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    'F': ("11111", "10000", "10000", "11110", "10000", "10000", "10000"),
    'G': ("01110", "10001", "10000", "10111", "10001", "10001", "01111"),
    'H': ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
    'I': ("01110", "00100", "00100", "00100", "00100", "00100", "01110"),
    'J': ("00111", "00010", "00010", "00010", "00010", "10010", "01100"),
    'K': ("10001", "10010", "10100", "11000", "10100", "10010", "10001"),
    'L': ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
    'M': ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
    'N': ("10001", "11001", "10101", "10011", "10001", "10001", "10001"),
    'O': ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    'P': ("11110", "10001", "10001", "11110", "10000", "10000", "10000"),
    'Q': ("01110", "10001", "10001", "10001", "10101", "10010", "01101"),
    'R': ("11110", "10001", "10001", "11110", "10100", "10010", "10001"),
    'S': ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    'T': ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    'U': ("10001", "10001", "10001", "10001", "10001", "10001", "01110"),
    'V': ("10001", "10001", "10001", "10001", "10001", "01010", "00100"),
    'W': ("10001", "10001", "10001", "10101", "10101", "11011", "10001"),
    'X': ("10001", "10001", "01010", "00100", "01010", "10001", "10001"),
    'Y': ("10001", "10001", "01010", "00100", "00100", "00100", "00100"),
    'Z': ("11111", "00001", "00010", "00100", "01000", "10000", "11111"),
    '0': ("01110", "10001", "10011", "10101", "11001", "10001", "01110"),
    '1': ("00100", "01100", "00100", "00100", "00100", "00100", "01110"),
    '2': ("01110", "10001", "00001", "00110", "01000", "10000", "11111"),
    '3': ("11111", "00010", "00100", "00010", "00001", "10001", "01110"),
    '4': ("00010", "00110", "01010", "10010", "11111", "00010", "00010"),
    '5': ("11111", "10000", "11110", "00001", "00001", "10001", "01110"),
    '6': ("01110", "10000", "10000", "11110", "10001", "10001", "01110"),
    '7': ("11111", "00001", "00010", "00100", "01000", "01000", "01000"),
    '8': ("01110", "10001", "10001", "01110", "10001", "10001", "01110"),
    '9': ("01110", "10001", "10001", "01111", "00001", "00001", "01110"),
    ' ': ("00000", "00000", "00000", "00000", "00000", "00000", "00000"),
    '-': ("00000", "00000", "00000", "01110", "00000", "00000", "00000"),
    '!': ("00100", "00100", "00100", "00100", "00100", "00000", "00100"),
    '.': ("00000", "00000", "00000", "00000", "00000", "01100", "01100"),
    "'": ("00100", "00100", "01000", "00000", "00000", "00000", "00000"),
    ':': ("00000", "01100", "01100", "00000", "01100", "01100", "00000"),
    '♥': ("01010", "11111", "11111", "11111", "01110", "00100", "00000"),
}




# ---------------------------------------------------------------- palette

WALL_T = (253, 240, 218)     # warm wall cream
WALL_B = (250, 212, 172)
WOOD = (222, 178, 128)       # table
WOOD_D = (205, 158, 104)
WOOD_L = (236, 196, 148)
BODY = (246, 239, 226)       # warm white robot metal
BODY_D = (228, 216, 198)
FACE = (250, 244, 232)
ORANGE = (240, 140, 70)      # accent: ears, antenna ball, arms
ORANGE_D = (214, 110, 52)
ORANGE_L = (250, 186, 130)
TERRA = (206, 102, 66)       # mug
TERRA_D = (178, 82, 50)
COFFEE = (120, 72, 40)
DARK = (74, 50, 38)          # eyes / outline brown
PINK = (244, 150, 158)
PINK_D = (232, 120, 130)
WHITE = (255, 252, 246)
GREEN = (120, 168, 110)      # plant
GREEN_D = (96, 140, 88)


# ---------------------------------------------------------------- robot parts

def draw_heart(cv, cx, cy, s, col):
    """A small heart centred at (cx, cy), s = half-width."""
    cv.circle(cx - s * 0.42, cy - s * 0.18, s * 0.52, col)
    cv.circle(cx + s * 0.42, cy - s * 0.18, s * 0.52, col)
    cv.poly([(cx - s * 0.94, cy - s * 0.05), (cx + s * 0.94, cy - s * 0.05),
             (cx, cy + s * 0.95)], col)


def robot_head(cv, cx, cy, w, h):
    """Round robot head: antenna, ear caps, face panel, big eyes, smile."""
    # antenna
    cv.thick_line(cx, cy - h // 2 + 6, cx, cy - h // 2 - 62, 12, DARK)
    cv.circle(cx, cy - h // 2 - 76, 20, ORANGE)
    cv.circle(cx - 6, cy - h // 2 - 82, 7, (255, 220, 170))
    # ear caps
    cv.circle(cx - w // 2 - 6, cy, 36, ORANGE)
    cv.circle(cx - w // 2 - 6, cy, 20, ORANGE_D)
    cv.circle(cx + w // 2 + 6, cy, 36, ORANGE)
    cv.circle(cx + w // 2 + 6, cy, 20, ORANGE_D)
    # head + face panel
    cv.rrect(cx - w // 2, cy - h // 2, cx + w // 2, cy + h // 2, 48, BODY)
    cv.rrect(cx - w // 2 + 24, cy - h // 2 + 26, cx + w // 2 - 24,
             cy + h // 2 - 22, 34, FACE)
    # rivets on the head corners
    for rx, ry in ((cx - w // 2 + 34, cy - h // 2 + 36),
                   (cx + w // 2 - 34, cy - h // 2 + 36)):
        cv.circle(rx, ry, 7, BODY_D)
    # big eyes with highlights
    for s in (-1, 1):
        ecx = cx + s * 62
        cv.ellipse(ecx, cy - 8, 33, 38, WHITE)
        cv.ellipse(ecx + 3, cy - 6, 20, 24, DARK)
        cv.circle(ecx - 6, cy - 17, 7, WHITE)
        cv.circle(ecx + 8, cy + 1, 3.5, WHITE)
    # blush
    cv.soft_ellipse(cx - 108, cy + 62, 28, 16, PINK, FACE, steps=8)
    cv.soft_ellipse(cx + 108, cy + 62, 28, 16, PINK, FACE, steps=8)
    # smile
    cv.arc_dots(cx, cy + 42, 32, 0.15 * math.pi, 0.85 * math.pi, 4.2, DARK, steps=12)


def robot_body(cv, cx, y0, y1, w):
    """Torso with a warm belly panel."""
    cv.rrect(cx - w // 2, y0, cx + w // 2, y1, 42, BODY)
    cv.rrect(cx - w // 2 + 26, y0 + 26, cx + w // 2 - 26, y1 - 24, 26,
             (250, 186, 130))


def mug(cv, cx, y_top, y_bot, w):
    """A terracotta mug with coffee and two curls of steam."""
    hw = w // 2
    cv.poly([(cx - hw, y_top), (cx + hw, y_top),
             (cx + hw - 12, y_bot), (cx - hw + 12, y_bot)], TERRA)
    # lighter terracotta highlight stripe down the mug's left side
    cv.poly([(cx - hw + 8, y_top + 10), (cx - hw + 30, y_top + 10),
             (cx - hw + 24, y_bot - 12), (cx - hw + 12, y_bot - 12)],
            (226, 128, 88))
    cv.ellipse(cx, y_top, hw, 15, (226, 128, 88))
    cv.ellipse(cx, y_top + 2, hw - 12, 11, COFFEE)
    # handle: hollow C on the right
    cv.bezier((cx + hw - 4, y_top + 26), (cx + hw + 52, (y_top + y_bot) // 2),
              (cx + hw - 4, y_bot - 26), 16, TERRA)
    cv.bezier((cx + hw - 2, y_top + 34), (cx + hw + 34, (y_top + y_bot) // 2),
              (cx + hw - 2, y_bot - 34), 8, BODY)
    # steam
    for bx, ph in ((cx - 30, 0.0), (cx + 28, 1.3)):
        cv.bezier((bx, y_top - 12), (bx + 18, y_top - 60),
                  (bx - 8, y_top - 108), 9, WHITE, steps=14)
        cv.bezier((bx - 8, y_top - 108), (bx + 14, y_top - 150),
                  (bx, y_top - 168), 7, WHITE, steps=12)


# ---------------------------------------------------------------- scene

def draw_scene(cv):
    # warm wall + soft morning glow, wooden table
    cv.vgrad(0, 0, W, 780, WALL_T, WALL_B)
    cv.soft_ellipse(210, 150, 330, 260, (255, 246, 214), WALL_B, steps=16)
    cv.rect(0, 780, W, H, WOOD)
    cv.rect(0, 780, W, 794, WOOD_L)
    for x in (300, 640, 900):
        cv.rect(x, 794, x + 5, H, WOOD_D)
    # soft shadow under the robot on the table
    cv.soft_ellipse(512, 806, 270, 26, (196, 148, 96), WOOD, steps=12)

    robot_head(cv, 512, 360, 300, 260)
    robot_body(cv, 512, 520, 800, 232)
    # arms in accent orange, reaching from the body sides to grip the mug
    cv.thick_line(400, 590, 446, 692, 34, ORANGE)
    cv.thick_line(624, 590, 578, 692, 34, ORANGE)
    cv.circle(446, 694, 26, ORANGE)
    cv.circle(578, 694, 26, ORANGE)
    # soft shadow on the belly behind/under the mug, grounding it
    cv.soft_ellipse(512, 772, 104, 16, (210, 190, 164), BODY, steps=10)
    mug(cv, 512, 640, 768, 152)

    # potted plant on the right
    cv.ellipse(852, 700, 26, 52, GREEN)
    cv.ellipse(826, 716, 20, 40, GREEN_D)
    cv.ellipse(880, 716, 20, 40, GREEN_D)
    cv.poly([(812, 724), (892, 724), (882, 786), (822, 786)], ORANGE)
    cv.rect(812, 724, 892, 736, ORANGE_L)
    # cookie on a plate, on the left
    cv.ellipse(206, 806, 74, 18, WHITE)
    cv.circle(206, 786, 36, (200, 150, 90))
    for dx, dy in ((-14, -8), (10, -14), (16, 8), (-6, 12)):
        cv.circle(206 + dx, 786 + dy, 5, (120, 82, 48))
    # floating hearts, top right
    draw_heart(cv, 872, 250, 15, PINK)
    draw_heart(cv, 916, 190, 10, PINK_D)
    draw_heart(cv, 828, 176, 9, (244, 170, 176))


def main():
    cv = Canvas()
    draw_scene(cv)
    data = cv.png_bytes()
    out_dir = os.path.dirname(OUT_PATH)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    # Write only the entry file; never remove the output directory itself.
    with open(OUT_PATH, "wb") as f:
        f.write(data)


if __name__ == "__main__":
    main()
