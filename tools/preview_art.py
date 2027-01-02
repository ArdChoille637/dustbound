#!/usr/bin/env python3
"""Render every tile, overworld sprite and creature portrait to a PNG on the Mac (art review).

    python3 tools/preview_art.py [out_basename]

The sheet grows with the game: rows of tiles, then every look in four facings (three walking
steps each), the item on the ground, then the portraits, five to a row.
"""
import os, subprocess, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "apps"))
from dbound import art, data                        # noqa: E402
import art_tool                                     # noqa: E402
art.PIXELS = art_tool.rows_of

W = 440
SPR_ROW, MON = 104, 86                  # a row of sprites (3 steps of 34 px), a portrait cell


def rows(n, per):
    return (n + per - 1) // per


def render():
    """The sheet as (width, height, RGB332 bytearray)."""
    looks = [(l, f) for l in art.LOOKS for f in ("down", "up", "left", "right")]
    y_spr = 4 + rows(len(data.TILES), 12) * 36 + 4
    y_item = y_spr + rows(len(looks), 12) * SPR_ROW
    y_mon = y_item + 40
    H = y_mon + rows(len(data.SPECIES), 5) * MON
    img = bytearray(W * H)
    for i in range(W * H):
        img[i] = art.P332[0]

    def blit(x0, y0, w, h, buf):
        for y in range(h):
            img[(y0 + y) * W + x0:(y0 + y) * W + x0 + w] = buf[y * w:(y + 1) * w]

    def rects(x0, y0, b, k=2):
        """Packed rectangles (art._rects: x, y, w, h, shade per 5 bytes) at k-times size."""
        for i in range(0, len(b), 5):
            x, y, w, h, c = b[i:i + 5]
            for yy in range(y * k, (y + h) * k):
                at = (y0 + yy) * W + x0 + x * k
                img[at:at + w * k] = bytes((art.P332[c],)) * (w * k)

    for i, ch in enumerate(data.TILES):
        blit(4 + (i % 12) * 36, 4 + (i // 12) * 36, 32, 32, art.tile(ch))
    for i, (look, face) in enumerate(looks):
        for step in (0, 1, 2):
            x, y = 4 + (i % 12) * 36, y_spr + (i // 12) * SPR_ROW + step * 34
            blit(x, y, 32, 32, art.tile("."))
            rects(x, y, art.sprite_runs(look, face, step))
    blit(4, y_item, 32, 32, art.tile(","))
    rects(4, y_item, art.item_runs())
    for i, sp in enumerate(data.SPECIES):
        rects(4 + (i % 5) * MON, y_mon + (i // 5) * MON, art.creature(sp))
    return W, H, img


def main():
    w, h, img = render()
    out = sys.argv[1] if len(sys.argv) > 1 else "art_preview"
    with open(out + ".ppm", "wb") as f:
        f.write(b"P6 %d %d 255\n" % (w, h))
        for c in img:
            f.write(bytes(((c & 0xE0) * 255 // 0xE0, ((c >> 2) & 7) * 255 // 7, (c & 3) * 255 // 3)))
    subprocess.run(["sips", "-s", "format", "png", out + ".ppm", "--out", out + ".png"], capture_output=True)
    os.remove(out + ".ppm")
    print(out + ".png")


if __name__ == "__main__":
    main()
