#!/usr/bin/env python3
"""Make and check Dustbound's character art: critter portraits (40x40) and overworld looks (16x16,
three facings). Hand-drawn art lives in apps/dbound/portraits.txt and replaces the built-in shapes
for whatever it holds. Draw in tools/sprite_editor.html (open it in a browser) or in any paint
program, then bring it in here. Needs only Python 3 (PNGs are read and written without Pillow).

    python3 tools/art_tool.py list                         what exists, and what's hand-drawn
    python3 tools/art_tool.py export critter Gilla         print the current art as a text block
    python3 tools/art_tool.py export critter Gilla --png gilla.png [--scale 8]
    python3 tools/art_tool.py import critter Gilla gilla.png       (or a .txt block)
        A PNG portrait is shown exactly as drawn; add --outline to have the game draw the dark
        outline round it, as it does for the built-in shapes.
    python3 tools/art_tool.py export look doc --png doc.png        three frames side by side
    python3 tools/art_tool.py import look kid kid.png
    python3 tools/art_tool.py remove critter Gilla         back to the built-in shapes
    python3 tools/art_tool.py check                        every block well formed (run by check.sh)
    python3 tools/art_tool.py sheet [out.png]              every portrait and look on one sheet

PNG colors are matched to the nearest of the four shades; transparent pixels (alpha < 128) and
pure magenta (255, 0, 255) are see-through. A PNG may be any whole multiple of the size (a
320x320 portrait is read at 8x). A new look name also needs an entry in art.LOOKS for its hat
and body shades (only used by "h" and "b" cells), and a person in data.MAPS to wear it.
"""
import os, struct, sys, zlib

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
APPS = os.path.join(ROOT, "apps")
sys.path.insert(0, APPS)
from dbound import art, data                        # noqa: E402

FILE = os.path.join(APPS, "dbound", "portraits.txt")
SIZE = {"critter": (40, 40), "look": (16, 48)}
MAGENTA = (255, 0, 255)


# ---------------------------------------------------------------- portraits.txt
def read_blocks():
    """[(key or None for the header, [raw lines])] in file order."""
    out = [(None, [])]
    for ln in open(FILE).read().split("\n"):
        if ln[:1] == "@":
            out.append((ln[1:].strip(), []))
        else:
            out[-1][1].append(ln)
    return out


def write_blocks(bl):
    parts = []
    for key, lines in bl:
        while lines and not lines[-1].strip():
            lines = lines[:-1]
        parts.append(("@%s\n" % key if key else "") + "\n".join(lines))
    with open(FILE, "w") as f:
        f.write("\n\n".join(p.strip("\n") for p in parts if p.strip()) + "\n")


def rows_of(key):
    for k, lines in read_blocks():
        if k == key:
            return [ln.strip() for ln in lines if ln.strip() and ln.strip()[0] != "#"]
    return None


def put(key, rows):
    bl = [b for b in read_blocks() if b[0] != key]
    bl.append((key, rows))
    write_blocks(bl)


def check_rows(kind, rows):
    w, h = SIZE[kind]
    errs = []
    body = rows[1:] if kind == "critter" and rows and rows[0] == "outline off" else rows
    ok = ".0123hb" if kind == "look" else ".0123"
    if len(body) != h:
        errs.append("%d rows, needs %d" % (len(body), h))
    for i, r in enumerate(body, 1):
        if len(r) != w:
            errs.append("row %d is %d wide, needs %d" % (i, len(r), w))
        bad = sorted(set(r) - set(ok))
        if bad:
            errs.append("row %d uses %s (allowed: %s)" % (i, "".join(bad), ok))
    return errs


# ---------------------------------------------------------------- current art as rows
def builtin_critter(sp):
    """The shape-built portrait as rows, outline included, so the block starts "outline off"
    (the game shows it exactly as drawn)."""
    keep, art.PIXELS = art.PIXELS, None
    try:
        g = art.creature_grid(sp)
    finally:
        art.PIXELS = keep
    return ["outline off"] + ["".join("." if g[y * 40 + x] == art.T else str(g[y * 40 + x])
                                      for x in range(40)) for y in range(40)]


def builtin_look(look):
    out = []
    for face in ("down", "up", "left"):
        out += list(art.SPR[face])
    return out


def current(kind, name):
    rows = rows_of("%s:%s" % (kind, name))
    if rows:
        return rows, True
    return (builtin_critter(name) if kind == "critter" else builtin_look(name)), False


def shade_of(ch, kind, name):
    """A cell -> shade index or None (transparent)."""
    if ch == ".":
        return None
    if ch in "hb":
        hat, body = art.LOOKS.get(name, art.LOOKS["player"])
        return hat if ch == "h" else body
    return int(ch)


# ---------------------------------------------------------------- PNG (no Pillow)
def png_write(path, w, h, px):
    """px: list of rows of (r, g, b, a)."""
    raw = b"".join(b"\x00" + bytes(c for p in row for c in p) for row in px)

    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def png_read(path):
    """-> (w, h, rows of (r, g, b, a)). 8-bit grey, grey+alpha, RGB, RGBA or palette, not interlaced."""
    b = open(path, "rb").read()
    if b[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    i, idat, pal, trns = 8, b"", None, None
    while i < len(b):
        n, t = struct.unpack(">I4s", b[i:i + 8])
        d = b[i + 8:i + 8 + n]
        i += 12 + n
        if t == b"IHDR":
            w, h, depth, ctype, _, _, inter = struct.unpack(">IIBBBBB", d)
        elif t == b"PLTE":
            pal = [tuple(d[j:j + 3]) for j in range(0, len(d), 3)]
        elif t == b"tRNS":
            trns = d
        elif t == b"IDAT":
            idat += d
        elif t == b"IEND":
            break
    if inter or depth != 8 or ctype not in (0, 2, 3, 4, 6):
        raise ValueError("use an 8-bit, non-interlaced PNG (got depth %d, color type %d)" % (depth, ctype))
    bpp = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[ctype]
    data_ = zlib.decompress(idat)
    stride = w * bpp
    prev = bytearray(stride)
    rows, p = [], 0
    for _ in range(h):
        f = data_[p]
        line = bytearray(data_[p + 1:p + 1 + stride])
        p += 1 + stride
        for x in range(stride):
            a = line[x - bpp] if x >= bpp else 0
            up = prev[x]
            c = prev[x - bpp] if x >= bpp else 0
            if f == 1:
                line[x] = (line[x] + a) & 255
            elif f == 2:
                line[x] = (line[x] + up) & 255
            elif f == 3:
                line[x] = (line[x] + (a + up) // 2) & 255
            elif f == 4:
                pa, pb, pc = abs(up - c), abs(a - c), abs(a + up - 2 * c)
                pr = a if pa <= pb and pa <= pc else up if pb <= pc else c
                line[x] = (line[x] + pr) & 255
        prev = line
        row = []
        for x in range(w):
            q = line[x * bpp:(x + 1) * bpp]
            if ctype == 0:
                row.append((q[0], q[0], q[0], 255))
            elif ctype == 4:
                row.append((q[0], q[0], q[0], q[1]))
            elif ctype == 2:
                row.append((q[0], q[1], q[2], 255))
            elif ctype == 6:
                row.append(tuple(q))
            else:
                k = q[0]
                row.append(pal[k] + ((trns[k] if trns and k < len(trns) else 255),))
        rows.append(row)
    return w, h, rows


def to_png(kind, name, rows, path, scale=8):
    w, h = SIZE[kind]
    if kind == "look":                  # three frames side by side reads better than a column
        frames = [rows[i * 16:(i + 1) * 16] for i in range(3)]
        rows = [frames[0][y] + frames[1][y] + frames[2][y] for y in range(16)]
        w, h = 48, 16
    px = []
    for r in rows:
        line = []
        for ch in r:
            s = shade_of(ch, kind, name) if ch != " " else None
            line += [(art.SHADES[s] + (255,)) if s is not None else (0, 0, 0, 0)] * scale
        for _ in range(scale):
            px.append(line)
    png_write(path, w * scale, h * scale, px)


def from_png(kind, path):
    W, H = SIZE[kind]
    if kind == "look":
        W, H = 48, 16
    w, h, px = png_read(path)
    if w % W or h % H or w // W != h // H:
        raise ValueError("%s is %dx%d; it must be %dx%d or a whole multiple of it" % (path, w, h, W, H))
    k = w // W
    rows = []
    for y in range(H):
        r = ""
        for x in range(W):
            c = px[y * k + k // 2][x * k + k // 2]
            if c[3] < 128 or c[:3] == MAGENTA:
                r += "."
            else:
                r += str(min(range(4), key=lambda s: sum((a - b) ** 2 for a, b in zip(c[:3], art.SHADES[s]))))
        rows.append(r)
    if kind == "look":
        rows = [rows[y][f * 16:(f + 1) * 16] for f in range(3) for y in range(16)]
    return rows


# ---------------------------------------------------------------- commands
def names(kind):
    return list(data.DEX) if kind == "critter" else list(art.LOOKS)


def cmd_list():
    for kind in ("critter", "look"):
        print("%ss:" % kind)
        for n in names(kind):
            print("  %-12s %s" % (n, "hand-drawn (portraits.txt)" if rows_of("%s:%s" % (kind, n)) else "built-in"))
    extra = [k for k, _ in read_blocks() if k and k.split(":", 1)[1] not in names(k.split(":", 1)[0])]
    if extra:
        print("blocks nothing uses yet: " + ", ".join(extra))
    return 0


def cmd_check():
    errs = 0
    for key, lines in read_blocks():
        if key is None:
            continue
        kind, _, name = key.partition(":")
        if kind not in SIZE:
            print("error @%s: kind must be critter or look" % key)
            errs += 1
            continue
        rows = [ln.strip() for ln in lines if ln.strip() and ln.strip()[0] != "#"]
        for e in check_rows(kind, rows):
            print("error @%s: %s" % (key, e))
            errs += 1
        if name not in names(kind):
            print("warn  @%s: no %s by that name is in the game (%s)" % (
                key, kind, "data.DEX" if kind == "critter" else "art.LOOKS"))
    if open(FILE, "rb").read().decode("ascii", "replace").count("\ufffd"):
        print("error: portraits.txt is not plain ASCII")
        errs += 1
    print("art: %d hand-drawn blocks, %d errors" % (sum(1 for k, _ in read_blocks() if k), errs))
    return 1 if errs else 0


def cmd_sheet(out):
    cells = [("critter", n) for n in names("critter")] + [("look", n) for n in names("look")]
    S, pad = 3, 8
    cw = 48 * S + pad
    cols = 4
    rows_n = (len(cells) + cols - 1) // cols
    W, H = cols * cw + pad, rows_n * (40 * S + pad) + pad
    img = [[art.SHADES[0] + (255,)] * W for _ in range(H)]
    for i, (kind, n) in enumerate(cells):
        rows, _ = current(kind, n)
        rows = [r for r in rows if r != "outline off"]
        if kind == "look":
            fr = [rows[j * 16:(j + 1) * 16] for j in range(3)]
            rows = [fr[0][y] + fr[1][y] + fr[2][y] for y in range(16)]
        x0, y0 = pad + (i % cols) * cw, pad + (i // cols) * (40 * S + pad)
        for y, r in enumerate(rows):
            for x, ch in enumerate(r):
                s = shade_of(ch, kind, n)
                if s is None:
                    continue
                for dy in range(S):
                    line = img[y0 + y * S + dy]
                    for dx in range(S):
                        line[x0 + x * S + dx] = art.SHADES[s] + (255,)
    png_write(out, W, H, img)
    print(out)
    return 0


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    cmd = argv[0]
    if cmd == "list":
        return cmd_list()
    if cmd == "check":
        return cmd_check()
    if cmd == "sheet":
        return cmd_sheet(argv[1] if len(argv) > 1 else "art_sheet.png")
    if len(argv) < 3 or argv[1] not in SIZE:
        print("usage: see --help")
        return 2
    kind, name = argv[1], argv[2]
    key = "%s:%s" % (kind, name)
    if cmd == "export":
        rows, _ = current(kind, name)
        if "--png" in argv:
            out = argv[argv.index("--png") + 1]
            scale = int(argv[argv.index("--scale") + 1]) if "--scale" in argv else 8
            to_png(kind, name, [r for r in rows if r != "outline off"], out, scale)
            print(out)
        else:
            print("@" + key)
            print("\n".join(rows))
        return 0
    if cmd == "import":
        src = argv[3]
        if src.lower().endswith(".png"):
            rows = from_png(kind, src)
            if kind == "critter" and "--outline" not in argv:
                rows = ["outline off"] + rows   # shown exactly as drawn
        else:
            rows = [ln.strip() for ln in open(src) if ln.strip() and ln.strip()[0] not in "#@"]
        errs = check_rows(kind, rows)
        if errs:
            print("not imported:\n  " + "\n  ".join(errs))
            return 1
        put(key, rows)
        print("@%s saved in apps/dbound/portraits.txt%s" % (key, "" if name in names(kind) else
              " (nothing in the game uses that name yet)"))
        return 0
    if cmd == "remove":
        if rows_of(key) is None:
            print("@%s isn't hand-drawn" % key)
            return 1
        write_blocks([b for b in read_blocks() if b[0] != key])
        print("@%s removed: the built-in art is back" % key)
        return 0
    print("unknown command %r" % cmd)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
