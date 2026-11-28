#!/usr/bin/env python3
"""Render every tile, overworld sprite and creature portrait to a PNG on the Mac (art review).

    python3 tools/preview_art.py [out_basename]
"""
import os, subprocess, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "apps"))
from dbound import art, data

W, H = 440, 620
img = bytearray(W * H)
for i in range(W * H):
    img[i] = art.P332[0]
TO332 = {art.P565[i]: art.P332[i] for i in range(4)}


def blit(x0, y0, w, h, buf):
    for y in range(h):
        for x in range(w):
            img[(y0 + y) * W + x0 + x] = buf[y * w + x]


def runs(x0, y0, rs):
    for dx, dy, w, c in rs:
        for yy in range(2):
            for xx in range(w):
                img[(y0 + dy + yy) * W + x0 + dx + xx] = TO332[c]


for i, ch in enumerate(data.TILES):
    blit(4 + (i % 12) * 36, 4 + (i // 12) * 36, 32, 32, art.tile(ch))
for i, (look, face) in enumerate([(l, f) for l in art.LOOKS for f in ("down", "up", "left", "right")]):
    for step in (0, 1, 2):
        x, y = 4 + (i % 12) * 36, 80 + (i // 12) * 104 + step * 34
        blit(x, y, 32, 32, art.tile("."))
        runs(x, y, art.sprite_runs(look, face, step))
blit(4, 396, 32, 32, art.tile(","))
runs(4, 396, art.item_runs())
for i, sp in enumerate(data.SPECIES):
    blit(4 + (i % 5) * 86, 436 + (i // 5) * 86, 80, 80, art.creature(sp))
out = sys.argv[1] if len(sys.argv) > 1 else "art_preview"
with open(out + ".ppm", "wb") as f:
    f.write(b"P6 %d %d 255\n" % (W, H))
    for c in img:
        f.write(bytes(((c & 0xE0) * 255 // 0xE0, ((c >> 2) & 7) * 255 // 7, (c & 3) * 255 // 3)))
subprocess.run(["sips", "-s", "format", "png", out + ".ppm", "--out", out + ".png"], capture_output=True)
os.remove(out + ".ppm")
print(out + ".png")
