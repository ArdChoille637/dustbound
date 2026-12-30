import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "apps"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import art_tool
from dbound import art, data
art.PIXELS = art_tool.rows_of            # as in the game: portraits.txt first, then the shapes in art.py


def paint(rects, n):
    """Rasterize packed rectangles (x, y, w, h, shade) into an n*n grid; T where nothing is drawn.
    Fails on any overlap, so every cell is painted at most once."""
    g = [art.T] * (n * n)
    assert len(rects) % 5 == 0
    for i in range(0, len(rects), 5):
        x, y, w, h, v = rects[i:i + 5]
        assert w > 0 and h > 0 and x + w <= n and y + h <= n
        for yy in range(y, y + h):
            for xx in range(x, x + w):
                assert g[yy * n + xx] == art.T, "rectangles overlap"
                g[yy * n + xx] = v
    return g


def mirrored(grid, n):
    return [grid[y * n + (n - 1 - x)] for y in range(n) for x in range(n)]


def test_portraits_paint_their_grid_exactly():
    for sp in data.DEX:
        grid = list(art.creature_grid(sp))
        assert paint(art.creature(sp), 40) == grid
        assert paint(art.creature(sp, True), 40) == mirrored(grid, 40)


def test_portraits_are_small():
    # the whole point: no 14 KB blit buffers (that ran out of memory on the PicoCalc)
    for sp in data.DEX:
        assert len(art.creature(sp)) < 1200


SHIPPED = {"Gilla": 3008281486, "Burrowl": 3665116523, "Tinker": 1947787118, "Scorpling": 1577019062,
           "Glowrat": 2306087845, "Flyblow": 3571902300, "Hornback": 3239144852, "Yipper": 3992602088,
           "Rattler": 3723195602, "Clawmaw": 631641086}


def test_the_first_ten_portraits_kept_their_pixels_when_the_ops_became_text():
    """crc32 of each 40x40 grid as v1.1.2 drew it from op tuples. A portrait that is redrawn on
    purpose gets its new number here; any other change means the decoder draws differently.
    Six of the ten have triangles, so this also pins the triangle test (rewritten without tuples)."""
    import zlib
    for sp, crc in SHIPPED.items():
        assert zlib.crc32(bytes(art.creature_grid(sp))) == crc, sp


def test_every_species_has_a_portrait_of_its_own():
    on_card = {sp for sp in data.SPECIES if art_tool.rows_of("critter:" + sp)}
    assert set(art.CREATURES) == set(data.DEX[:16])         # (the rest would cost heap: portraits.txt)
    assert set(art.CREATURES) | on_card == set(data.SPECIES)
    grids = [bytes(art.creature_grid(sp)) for sp in data.DEX]
    assert len(set(grids)) == len(grids)
    assert art.creature_grid("Nobody") == art.creature_grid("Glowrat")      # (the stand-in, if ever)


def test_portrait_ops_are_well_formed():
    """The decoder skips a letter it does not know without a word, and a wrong count of numbers
    would only fail on the device, the first time that critter is drawn."""
    count = {"e": 5, "r": 5, "t": 7, "p": 3}
    for sp, ops in art.CREATURES.items():
        assert isinstance(ops, bytes), sp               # (a str would be read as 1-letter strings)
        ops = ops.decode("ascii")
        assert ops == " ".join(ops.split()), sp         # single spaces, none at the ends
        for op in ops.split():
            a = [int(n) for n in op[1:].split(",")]
            assert op[0] in count and len(a) == count[op[0]], (sp, op)
            assert all(0 <= n < 40 for n in a) and a[-1] < 4, (sp, op)
            assert op[0] not in "er" or (a[2] and a[3]), (sp, op)       # a radius or side of 0


def test_the_four_portrait_ops_draw_what_they_say():
    art.CREATURES["Zz"] = b"r2,3,4,2,1 p3,3,0 p10,10,2 e20,20,2,1,0 t30,30,34,30,30,34,1"
    try:
        g = art.creature_grid("Zz")
    finally:
        del art.CREATURES["Zz"]

    def at(x, y):
        return g[y * 40 + x]
    # a rect 4 wide and 2 tall from (2, 3); the pixel drawn after it lands on top
    assert [at(x, y) for y in (3, 4) for x in (2, 3, 4, 5)] == [1, 0, 1, 1, 1, 1, 1, 1]
    assert at(1, 3) == at(6, 4) == at(2, 2) == at(5, 5) == 3            # the outline, on four sides
    assert at(1, 2) == at(6, 5) == at(0, 3) == art.T                    # (not on the corners)
    assert at(10, 10) == 2 and at(9, 10) == at(11, 10) == at(10, 9) == at(10, 11) == 3
    # an ellipse 2 across and 1 up: a row of five with one cell over and one under the middle
    assert [at(x, 20) for x in range(17, 24)] == [3, 0, 0, 0, 0, 0, 3]
    assert [at(x, 19) for x in range(18, 23)] == [3, 3, 0, 3, 3] and at(20, 21) == 0
    # a triangle with its right angle at (30, 30): the long side runs through (32, 32)
    assert at(30, 30) == at(34, 30) == at(30, 34) == at(32, 32) == 1
    assert at(33, 32) == 3 and at(33, 33) == art.T


def test_sprites_paint_their_rows():
    for look, (hat, body) in art.LOOKS.items():
        for face in ("down", "up", "left", "right"):
            for step in (0, 1, 2):
                if art.pixels("look:" + look):
                    continue                    # (hand-drawn: tests/test_rpg_tools.py)
                rows = art.SPR["left" if face in ("left", "right") else face]
                want = []
                for y in range(16):
                    row = rows[y]
                    if step and y == 14:
                        row = art.FEET[("h" if face in ("left", "right") else "v", step)]
                    want += [art.T if c == "." else hat if c == "h" else body if c == "b" else int(c)
                             for c in row]
                if face == "right":
                    want = mirrored(want, 16)
                assert paint(art.sprite_runs(look, face, step), 16) == want, (look, face, step)


def test_item_sprite():
    g = paint(art.item_runs(), 16)
    assert g[8 * 16 + 7] == 0 and g[0] == art.T


def test_caches_can_be_dropped():
    art.creature("Gilla")
    art.sprite_runs("player", "down")
    art.drop_caches()
    assert not art._mon_cache and not art._spr_cache and not art._tile_cache


def test_the_art_preview_sheet_holds_every_tile_look_and_species():
    """tools/preview_art.py (where the new portraits will be drawn) grows with the content; a
    drawing past its end would lengthen the buffer, so the size check catches an overflow."""
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
    import preview_art
    from dbound import data
    W, H, img = preview_art.render()
    assert len(img) == W * H and H > 86 * ((len(data.SPECIES) + 4) // 5)
    assert len(set(img)) == 4                     # the four shades, nothing else


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); n += 1
    print(n, "art tests passed")
