import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "apps"))
from dbound import art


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
    for sp in art.CREATURES:
        grid = list(art.creature_grid(sp))
        assert paint(art.creature(sp), 40) == grid
        assert paint(art.creature(sp, True), 40) == mirrored(grid, 40)


def test_portraits_are_small():
    # the whole point: no 14 KB blit buffers (that ran out of memory on the PicoCalc)
    for sp in art.CREATURES:
        assert len(art.creature(sp)) < 1200


def test_sprites_paint_their_rows():
    for look, (hat, body) in art.LOOKS.items():
        for face in ("down", "up", "left", "right"):
            for step in (0, 1, 2):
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
