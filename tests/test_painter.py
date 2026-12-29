"""The map painter (tools/map_painter.html, ROADMAP G3): a page for a browser that paints a map
with the game's own tiles and writes its block for maps.txt.

What needs no browser is checked first: the page knows every tile as the game draws it,
"map_check.py --painter" keeps that copy current, and the page is one offline file. Then the page
is driven in a real browser by tests/painter_browser.js, where node and Playwright are installed
(the cloud containers have them): every map of the game goes in and comes out the same, and what
is painted comes out as a block the game reads. Without them those tests are skipped, and the
last line says how many."""
import json, os, shutil, subprocess, sys, tempfile
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "apps"))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import map_check as mc                                  # noqa: E402
from dbound import art, data                            # noqa: E402

PAGE = os.path.join(ROOT, "tools", "map_painter.html")
DRIVER = os.path.join(ROOT, "tests", "painter_browser.js")
SRC = open(mc.MAPS_TXT).read()
B = "#block"                    # the text box that always holds the block of the map on the screen


def page():
    return open(PAGE).read()


def game_of(html):
    """The page's copy of the game's tiles: one line of JSON between two marks."""
    return html[html.index(mc.PAINTER_OPEN) + len(mc.PAINTER_OPEN):html.index(mc.PAINTER_CLOSE)]


def shade(ch, dx, dy):
    """The colour the game gives pixel (dx, dy) of a tile."""
    return "#%02x%02x%02x" % art.SHADES[art._gen_tile(ch)[dy][dx]]


def tile(ch):
    return '#palette [data-tile="%s"]' % ch


# ---------------------------------------------------------------- without a browser
def test_the_painter_knows_every_tile_as_the_game_draws_it():
    got = json.loads(game_of(page()))
    assert list(got["tiles"]) == list(data.TILES)               # in the legend's order
    for ch, (name, walk) in data.TILES.items():
        assert got["tiles"][ch][:2] == [name, int(walk)], ch
        assert got["tiles"][ch][2] == "".join(str(v) for row in art._gen_tile(ch) for v in row), ch
    assert got["shades"] == ["#%02x%02x%02x" % s for s in art.SHADES]
    assert (got["kinds"], got["block"], got["name"]) == (mc.TILE_KINDS, mc.BLOCK_MAX, mc.NAME_MAX)
    assert game_of(page()) == mc.painter_data(), "the painter is behind the game: python3 tools/map_check.py --painter"


def test_the_painter_flag_brings_a_stale_page_up_to_date_and_touches_nothing_else():
    d = tempfile.mkdtemp()
    try:
        p = os.path.join(d, "map_painter.html")
        html = page()
        stale = html.replace(game_of(html), '{"tiles":{}}')
        assert stale != html
        with open(p, "w") as f:
            f.write(stale)
        assert mc.write_painter(p) is True
        assert open(p).read() == html                           # only the line between the marks
        assert mc.write_painter(p) is False                     # nothing to do: the file is left alone
    finally:
        shutil.rmtree(d)


def test_the_painter_flag_is_a_command_of_the_map_check():
    before = os.stat(PAGE).st_mtime_ns
    r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "map_check.py"), "--painter"],
                       capture_output=True, text=True)
    assert r.returncode == 0 and "up to date" in r.stdout, r.stdout + r.stderr
    assert os.stat(PAGE).st_mtime_ns == before                  # (the committed page is current)
    assert "--painter" in mc.__doc__
    r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "map_check.py"), "--paint"],
                       capture_output=True, text=True)
    assert r.returncode == 2 and "--painter" in r.stdout, r.stdout


def test_the_painter_is_one_offline_page_in_plain_ascii():
    html = page()
    assert all(ord(c) < 127 for c in html), sorted({c for c in html if ord(c) >= 127})
    low = html.lower()
    for word in ("http:", "https:", "//cdn", " src=", "<link", "@import", "url(", "fetch(", "xmlhttprequest",
                 "websocket", "sendbeacon", "<iframe", "import("):
        assert word not in low, word                            # nothing is loaded and nothing is sent
    assert low.count("<script") == 2                            # the game's tiles, and the page's own code


# ---------------------------------------------------------------- in a browser
class Scene:
    """The steps of one visit to the page (tests/painter_browser.js does them), and names for what
    some of them read."""
    def __init__(self):
        self.steps, self.at = [], {}

    def do(self, *step):
        self.steps.append(list(step))
        return self

    def read(self, name, *step):
        self.at[name] = len(self.steps)
        return self.do(*step)

    def new(self, name, w, h):                  # the size, "New map", then its name
        return self.do("fill", "#w", str(w)).do("fill", "#h", str(h)).do("click", "#new").do("fill", "#name", name)

    def load(self, text):
        return self.do("fill", "#paste", text).do("click", "#load")


def game_blocks():
    """[(map name, its block as the file has it)]"""
    out = []
    for ln in SRC.split("\n"):
        if ln.strip()[:1] == "@":
            out.append((ln.strip()[1:].strip(), []))
        if out and ln.strip():
            out[-1][1].append(ln.rstrip())
    return [(name, "\n".join(ls) + "\n") for name, ls in out]


GAME = game_blocks()
THINGS = ("warp 5 0 Map_Name 1 1 down\n  needs party>=1\n  says Not yet.\nnpc pat 1 2 left kid Pat\n  talk Hi.\n"
          "item 3 3 Stim\nsign 0 0 HELLO\n")
LEDGES = "@Ledge <&> Test\nborder ^\n|.<.>.\n|.vvv.\n|z:wL.\nlock 3 2\n  says It's \"shut\" & <barred>.\n"
TWO = "# two maps\n\n@One\n|..\n|..\n\n@Two\nmusic town\n|...\nitem 0 0 Stim\n"
SCENES = {}


def scene(name):
    SCENES[name] = Scene()
    return SCENES[name]


s = scene("game").do("file", "#file", mc.MAPS_TXT).read("names", "options", "#which")
for i, (name, _) in enumerate(GAME):
    s.do("choose", "#which", name).read("block%d" % i, "value", B).read("count%d" % i, "text", "#kinds")
    s.read("things%d" % i, "attr", "#map", "data-things").read("w%d" % i, "attr", "#map", "data-w")
    s.read("h%d" % i, "attr", "#map", "data-h").read("name%d" % i, "value", "#name")
s.read("names again", "options", "#which").read("file", "download", "#saveAll")

s = scene("paint").new("Test Yard", 6, 4).read("new", "value", B)
s.do("click", tile("W")).do("cell", 1, 1).read("dot", "value", B)
s.do("drag", 0, 3, 5, 3).read("line", "value", B)
s.do("click", tile(",")).do("click", "#tFill").do("cell", 0, 0).read("fill", "value", B)
s.do("click", tile("=")).do("click", "#tBox").do("drag", 2, 0, 3, 1).read("box", "value", B)
s.do("click", "#tPick").do("cell", 1, 1).read("picked", "attr", "#palette .on", "data-tile")
s.read("pen", "attr", "#tPen", "class")
s.do("click", "#undo").read("undone", "value", B).do("click", "#redo").read("redone", "value", B)
s.do("keys", "Control+z").read("key undo", "value", B).do("keys", "Control+y").read("key redo", "value", B)
s.read("wall pixel", "pixel", 1, 1, 5, 9).read("scrub pixel", "pixel", 0, 0, 3, 3)
s.read("path pixel", "pixel", 3, 1, 8, 1)
s.do("hover", 1, 1).read("status", "text", "#status").do("hover", 0, 0).read("status2", "text", "#status")
s.do("click", "#copy").read("copied", "clipboard").read("said", "text", "#msg")
s.read("saved", "download", "#save")

s = scene("resize").new("R", 3, 2).do("click", tile("W")).do("cell", 2, 1).do("click", tile("~"))
s.do("fill", "#w", "5").do("fill", "#h", "3").do("click", "#resize").read("grown", "value", B)
s.do("fill", "#w", "2").do("fill", "#h", "1").do("click", "#resize").read("cut", "value", B)
s.do("click", "#undo").read("back", "value", B).read("w", "value", "#w").read("h", "value", "#h")
s.do("fill", "#w", "0").do("fill", "#h", "999").do("click", "#resize").read("clamped w", "attr", "#map", "data-w")
s.read("clamped h", "attr", "#map", "data-h")

s = scene("things").new("Yard", 6, 5).do("click", tile("S")).do("cell", 0, 0)
s.do("fill", "#things", THINGS + "# item 2 2 Stim\nitem 9 9 Stim\n")
s.read("marked", "attr", "#map", "data-things").do("fill", "#things", THINGS)
s.do("hover", 1, 2).read("status", "text", "#status")
s.do("click", "#tFind").do("cell", 1, 2).read("found", "selected", "#things")
s.do("choose", "#addKind", "npc").do("click", "#tAdd").do("cell", 2, 1).read("person", "value", "#things")
s.read("marked2", "attr", "#map", "data-things")
s.do("cell", 2, 3).read("person2", "value", "#things")
s.do("choose", "#addKind", "lock").do("cell", 3, 1).read("lock", "value", "#things").read("lock block", "value", B)
s.do("click", "#undo").read("lock undone", "value", B).do("click", "#redo")
s.do("choose", "#addKind", "warp").do("cell", 0, 4).do("choose", "#addKind", "critter").do("cell", 5, 4)
s.do("choose", "#addKind", "item").do("cell", 5, 2).do("choose", "#addKind", "sign").do("cell", 0, 2)
s.read("all", "value", "#things").read("marked3", "attr", "#map", "data-things").read("block", "value", B)

s = scene("kinds").load("@K\n|.,=ToW~RDFS\n").read("eleven", "text", "#kinds").read("class", "attr", "#kinds", "class")
s.load("@K\nborder T\n|.,=\n").read("border", "text", "#kinds").read("class2", "attr", "#kinds", "class")
s.load("@K\n|L.\nlock 0 0\n  open =\n").read("open", "text", "#kinds")
s.load("@K\n|L.\nlock 0 0\n").read("door", "text", "#kinds")
s.do("fill", "#head", "border ~").read("typed", "text", "#kinds")

s = scene("refuse").new("Keep", 2, 1).read("before", "value", B)
s.load("@Bad\n|..\n|...\n").read("uneven", "text", "#msg").read("class", "attr", "#msg", "class").read("kept", "value", B)
s.load("@Bad\n|.x\n").read("tile", "text", "#msg")
s.load("|..\n").read("no name", "text", "#msg")
s.load("@Bad\nmusic town\n").read("no rows", "text", "#msg")
s.load("").read("nothing", "text", "#msg").read("still", "value", B)
s.load("@Fine\n|..\n").read("fine", "text", "#msg").read("class2", "attr", "#msg", "class").read("loaded", "value", B)
s.do("click", "#back").read("brought back", "value", B)

s = scene("ledges").load(LEDGES).read("block", "value", B).read("tiles", "count", "#palette [data-tile]")
s.read("name", "value", "#name").do("hover", 1, 0).read("status", "text", "#status")
s.do("hover", 3, 2).read("lock status", "text", "#status")

s = scene("restore").new("Kept", 2, 2).do("click", tile("o")).do("cell", 1, 0)
s.do("fill", "#things", "item 0 1 Stim\n").do("fill", "#head", "music town\n").read("before", "value", B)
s.do("reload").read("after", "value", B).read("name", "value", "#name").read("w", "value", "#w")

s = scene("switch").load(TWO).read("names", "options", "#which").do("click", tile("W")).do("cell", 0, 0)
s.do("choose", "#which", "Two").read("two", "value", B).read("names2", "options", "#which")
s.read("file", "download", "#saveAll").do("choose", "#which", "One *").read("one", "value", B)
s.do("click", tile(".")).do("cell", 0, 0).do("choose", "#which", "Two").read("names3", "options", "#which")

s = scene("append").load(TWO).do("fill", "#w", "2").do("fill", "#h", "1").do("click", "#new")
s.read("fresh", "options", "#which").read("to type over", "selected", "#name").do("click", "#new")
s.read("fresh2", "options", "#which").do("click", "#back").read("one back", "options", "#which")
s.do("fill", "#name", "Three").read("names", "options", "#which").read("block", "value", B)
s.read("file", "download", "#saveAll").do("choose", "#which", "Two").do("choose", "#which", "Three *")
s.read("again", "value", B)

s = scene("ids").load("@One\n|...\n\n@Two\n|...\nnpc someone 0 0 down kid Kid\nnpc beast 1 0 down kid Kid\n")
s.do("choose", "#addKind", "npc").do("cell", 1, 0).do("choose", "#addKind", "critter").do("cell", 2, 0)
s.read("lines", "value", "#things")

s = scene("zoom").new("Z", 4, 3).read("at 2", "attr", "#map", "width").do("choose", "#zoom", "3")
s.read("at 3", "attr", "#map", "width").do("click", tile("W")).do("cell", 3, 2).read("block", "value", B)
s.read("pixel", "pixel", 3, 2, 5, 9).do("choose", "#zoom", "1").do("cell", 0, 0).read("block1", "value", B)
s.read("on a grid line", "pixel", 1, 1, 0, 5).do("click", "#grid").read("grid off", "pixel", 1, 1, 0, 5)

s = scene("keys").new("K", 2, 1).do("click", tile("W")).do("cell", 0, 0).do("click", tile(","))
s.do("cell", 0, 0, "right").read("right click", "attr", "#palette .on", "data-tile").read("still pen", "attr", "#tPen", "class")
s.do("click", tile("o")).do("cell", 1, 0, "middle").read("middle click", "value", B)
s.do("click", "#undo").do("click", "#undo").read("all undone", "value", B)
for key, button in (("f", "#tFill"), ("b", "#tBox"), ("k", "#tPick"), ("p", "#tPen")):
    s.do("keys", key).read(key, "attr", button, "class")
s.do("click", "#things").do("type", "fbk").read("typed", "value", "#things").read("pen kept", "attr", "#tPen", "class")

s = scene("corner").new("F", 3, 3).do("click", tile("W")).do("cell", 1, 0).do("cell", 0, 1)
s.do("click", tile(",")).do("click", "#tFill").do("cell", 0, 0).read("block", "value", B)

BROKEN = "@Good\n|..\n\n@Bad\n|..\n|...\n\n@Also\n|.\n"
s = scene("broken").load(BROKEN).read("names", "options", "#which").do("choose", "#which", "Bad (can't be opened)")
s.read("why", "text", "#msg").read("block", "value", B).read("which", "value", "#which")
s.read("file", "download", "#saveAll")
s.load("@Bad\n|.x\n\n@Good\n|..\n").read("names2", "options", "#which").read("block2", "value", B)
s.load("@Bad\n|.x\n\n@Worse\n").read("none", "text", "#msg").read("block3", "value", B)

s = scene("restore file").load(TWO).do("click", tile("W")).do("cell", 1, 1).do("choose", "#zoom", "3").do("reload")
s.read("names", "options", "#which").read("block", "value", B).read("zoom", "value", "#zoom")
s.read("tile", "attr", "#palette .on", "data-tile").read("file", "download", "#saveAll")

_ran = None
SKIPPED = []


def browser():
    """What every scene saw, from one run of the page in a headless browser; None where there is
    no node with Playwright to drive one."""
    global _ran
    if _ran is None:
        node = shutil.which("node")
        r = node and subprocess.run([node, DRIVER, "file://" + PAGE], capture_output=True, text=True, timeout=600,
                                    input=json.dumps({k: v.steps for k, v in SCENES.items()}))
        if not node or r.returncode == 3:
            _ran = False
        else:
            assert r.returncode == 0, r.stderr[-3000:]
            _ran = json.loads(r.stdout)
    return _ran or None


def in_browser(name):
    """The test gets what the scene read, by name; it is skipped where no browser can be driven."""
    def wrap(f):
        def test():
            ran = browser()
            if ran is None:
                SKIPPED.append(f.__name__)
                return
            got = ran[name]
            assert got["errors"] == [], (name, got["errors"])
            f({k: got["saw"][i] for k, i in SCENES[name].at.items()})
        test.__name__ = f.__name__
        return test
    return wrap


@in_browser("game")
def test_every_map_of_the_game_goes_in_and_comes_out_the_same(saw):
    maps = mc.read_maps(mc.MAPS_TXT)
    assert saw["names"] == [name for name, _ in GAME] == list(maps)
    for i, (name, block) in enumerate(GAME):
        m = maps[name]
        assert saw["block%d" % i] == block, name
        assert (saw["name%d" % i], saw["w%d" % i], saw["h%d" % i]) == (name, str(len(m["rows"][0])), str(len(m["rows"])))
        kinds = set("".join(m["rows"])) | ({m["border"]} if "border" in m else set())   # (map_check's count)
        kinds |= {lk[6] for lk in m.get("locks", {}).values()}
        size = sum(len(ln) + 1 for _, ln in next(b for b in mc.blocks(mc.MAPS_TXT) if b[0] == name)[2])
        assert saw["count%d" % i] == "%d of %d kinds of tile, %d of %d bytes" % (
            len(kinds), mc.TILE_KINDS, size, mc.BLOCK_MAX), (name, saw["count%d" % i])
        things = len(m["warps"]) + len(m["npcs"]) + len(m["items"]) + len(m["signs"]) + len(m.get("locks", {}))
        assert saw["things%d" % i] == str(things), (name, saw["things%d" % i], things)
    assert saw["names again"] == saw["names"]                   # looking at a map doesn't change it
    assert saw["file"] == ["maps.txt", SRC]                     # and the file is saved as it was read


@in_browser("paint")
def test_painting_changes_the_rows_of_the_block(saw):
    def block(*rows):
        return "@Test Yard\n" + "".join("|%s\n" % r for r in rows)
    assert saw["new"] == block("......", "......", "......", "......")
    assert saw["dot"] == block("......", ".W....", "......", "......")              # the pencil, one cell
    assert saw["line"] == block("......", ".W....", "......", "WWWWWW")             # ...and dragged
    assert saw["fill"] == block(",,,,,,", ",W,,,,", ",,,,,,", "WWWWWW")             # fill stops at other tiles
    assert saw["box"] == block(",,==,,", ",W==,,", ",,,,,,", "WWWWWW")
    assert saw["picked"] == "W" and "on" in saw["pen"].split()                      # pick, then paint with it
    assert saw["undone"] == saw["key undo"] == saw["fill"]
    assert saw["redone"] == saw["key redo"] == saw["box"]
    assert saw["wall pixel"] == shade("W", 5, 9) and saw["scrub pixel"] == shade(",", 3, 3)   # the game's tiles
    assert saw["path pixel"] == shade("=", 8, 1) != saw["wall pixel"]
    assert saw["status"].startswith("(1, 1) wall") and "in the way" in saw["status"], saw["status"]
    assert saw["status2"].startswith("(0, 0) scrub") and "walk" in saw["status2"], saw["status2"]
    assert saw["copied"] == saw["box"] and "Copied" in saw["said"], saw["said"]
    assert saw["saved"] == ["Test_Yard.txt", saw["box"]]


@in_browser("resize")
def test_resizing_keeps_what_is_painted_and_new_cells_take_the_chosen_tile(saw):
    assert saw["grown"] == "@R\n|...~~\n|..W~~\n|~~~~~\n"
    assert saw["cut"] == "@R\n|..\n"
    assert saw["back"] == saw["grown"] and (saw["w"], saw["h"]) == ("5", "3")       # undo, and the size fields follow
    assert (saw["clamped w"], saw["clamped h"]) == ("1", "99")              # a size the fields can't mean


@in_browser("things")
def test_the_lines_under_the_rows_are_marked_on_the_map_and_a_click_writes_a_new_one(saw):
    assert saw["marked"] == "4"                 # a way out, a person, an item, a sign: not the comment, not (9, 9)
    assert "npc pat 1 2 left kid Pat" in saw["status"], saw["status"]
    assert saw["found"] == "npc pat 1 2 left kid Pat"
    assert saw["person"] == THINGS + "npc someone 2 1 down drifter Someone\n  talk Hello.\n", saw["person"]
    assert saw["marked2"] == "5"
    assert saw["person2"].endswith("npc someone2 2 3 down drifter Someone\n  talk Hello.\n")    # ids differ
    assert saw["lock"].endswith("lock 3 1\n")
    assert saw["lock block"].split("\n")[2] == "|...L.." and saw["lock undone"].split("\n")[2] == "|......"
    assert saw["all"].endswith("lock 3 1\nwarp 0 4 Map_Name 1 1 down\nnpc beast 5 4 down critter Loose Critter\n"
                               "  critter Yipper 5\nitem 5 2 Stim\nsign 0 2 SIGN TEXT\n"), saw["all"]
    assert saw["marked3"] == "11"
    assert saw["block"] == "@Yard\n|S.....\n|...L..\n|S.....\n|......\n|......\n" + saw["all"]    # a lock and
                                                                            # a sign come with their tiles


@in_browser("things")
def test_a_painted_map_is_a_block_the_game_reads(saw):
    d = tempfile.mkdtemp()
    try:
        p = os.path.join(d, "draft.txt")
        road = "warp 4 4 Clinic 4 5 up\n"         # the game's maps, the map the painted one's ways out
        assert SRC.count(road) == 1                 # name, and a road to that one from Dry Wells
        with open(p, "w") as f:
            f.write(SRC.replace(road, road + "warp 1 1 Map_Name 1 1 down\n") + "\n" + saw["block"] +
                    "\n@Map Name\n|...\n|...\n|...\nwarp 0 0 Yard 1 4 down\nwarp 2 2 Dry_Wells 1 2 down\n")
        m = mc.read_maps(p)["Yard"]
        assert m["rows"] == ["S.....", "...L..", "S.....", "......", "......"] and (3, 1) in m["locks"]
        assert sorted(n["id"] for n in m["npcs"]) == ["beast", "pat", "someone", "someone2"]
        assert m["warps"][(0, 4)][:4] == ("Map Name", 1, 1, "down") and m["items"][(5, 2)] == "Stim"
        assert m["signs"][(0, 2)] == ["SIGN TEXT"]
        assert mc.lint(p) == [], mc.lint(p)         # what the painter writes for a click is right as it stands
    finally:
        shutil.rmtree(d)


@in_browser("kinds")
def test_the_count_of_tile_kinds_follows_the_map_checks_rule(saw):
    assert saw["eleven"].startswith("11 of 10 kinds of tile") and "err" in saw["class"].split()
    assert saw["border"].startswith("4 of 10 kinds of tile") and "err" not in (saw["class2"] or "").split()
    assert saw["open"].startswith("3 of 10 kinds of tile")      # what its lock opens to counts: L . =
    assert saw["door"].startswith("3 of 10 kinds of tile")      # ...a door without an "open" line
    assert saw["typed"].startswith("4 of 10 kinds of tile")     # and the lines above the rows as they are typed


@in_browser("refuse")
def test_a_block_with_a_mistake_is_refused_with_the_reason(saw):
    assert "Row 2" in saw["uneven"] and "3" in saw["uneven"] and "err" in saw["class"].split(), saw["uneven"]
    assert saw["kept"] == saw["before"] == saw["still"] == "@Keep\n|..\n"
    assert "Row 1" in saw["tile"] and "x" in saw["tile"], saw["tile"]
    assert "@" in saw["no name"] and "rows" in saw["no rows"] and saw["nothing"], saw
    assert "Fine" in saw["fine"] and "err" not in (saw["class2"] or "").split()
    assert saw["loaded"] == "@Fine\n|..\n"
    assert saw["brought back"] == saw["before"]                 # one step back from a load or a new map


@in_browser("ledges")
def test_every_tile_is_on_the_palette_and_odd_characters_come_through(saw):
    assert saw["block"] == LEDGES and saw["name"] == "Ledge <&> Test"
    assert saw["tiles"] == len(data.TILES)
    assert saw["status"].startswith("(1, 0) ledge"), saw["status"]
    assert "lock 3 2" in saw["lock status"], saw["lock status"]


@in_browser("restore")
def test_the_map_is_still_there_when_the_page_is_opened_again(saw):
    assert saw["after"] == saw["before"] == "@Kept\nmusic town\n|.o\n|..\nitem 0 1 Stim\n"
    assert (saw["name"], saw["w"]) == ("Kept", "2")


@in_browser("switch")
def test_a_file_of_maps_keeps_the_changes_to_each_and_saves_whole(saw):
    assert saw["names"] == ["One", "Two"]
    assert saw["two"] == "@Two\nmusic town\n|...\nitem 0 0 Stim\n"
    assert saw["names2"] == ["One *", "Two"]                    # a changed map is starred
    assert saw["file"] == ["maps.txt", TWO.replace("@One\n|..\n", "@One\n|W.\n")]
    assert saw["one"] == "@One\n|W.\n|..\n"
    assert saw["names3"] == ["One", "Two"]                      # changed back: no star


@in_browser("append")
def test_a_new_map_joins_the_file_that_is_open(saw):
    assert saw["fresh"] == ["One", "Two", "New Map *"] and saw["to type over"] == "New Map"
    assert saw["fresh2"] == ["One", "Two", "New Map *", "New Map 2 *"]       # (no two maps of one name)
    assert saw["one back"] == saw["fresh"]                                  # "Bring back" takes a new map away
    assert saw["names"] == ["One", "Two", "Three *"]
    assert saw["block"] == saw["again"] == "@Three\n|..\n"
    assert saw["file"] == ["maps.txt", TWO + "\n@Three\n|..\n"]      # at the end, a blank line before it


@in_browser("ids")
def test_a_new_person_gets_an_id_no_other_map_of_the_file_uses(saw):
    assert saw["lines"] == ("npc someone2 1 0 down drifter Someone\n  talk Hello.\n"
                            "npc beast2 2 0 down critter Loose Critter\n  critter Yipper 5\n"), saw["lines"]


@in_browser("zoom")
def test_the_zoom_changes_the_size_and_not_the_cell_under_the_pointer(saw):
    assert (saw["at 2"], saw["at 3"]) == ("128", "192")
    assert saw["block"] == "@Z\n|....\n|....\n|...W\n" and saw["pixel"] == shade("W", 5, 9)
    assert saw["block1"] == "@Z\n|W...\n|....\n|...W\n"


@in_browser("zoom")
def test_the_grid_is_drawn_over_the_tiles_only_while_it_is_ticked(saw):
    assert saw["grid off"] == shade(".", 0, 5) != saw["on a grid line"]


@in_browser("keys")
def test_keys_and_the_other_mouse_buttons(saw):
    assert saw["right click"] == "W" and "on" in saw["still pen"].split()      # a right-click picks a tile
    assert saw["middle click"] == "@K\n|W.\n"                                  # the middle button paints nothing
    assert saw["all undone"] == "@K\n|..\n"
    for key in "fbkp":
        assert "on" in saw[key].split(), key
    assert saw["typed"] == "fbk" and "on" in saw["pen kept"].split()            # letters typed into a text box
                                                                                # are text, not tools


@in_browser("corner")
def test_a_fill_does_not_slip_through_a_corner(saw):
    assert saw["block"] == "@F\n|,W.\n|W..\n|...\n"


@in_browser("broken")
def test_a_file_with_a_broken_map_opens_and_keeps_that_map_as_it_is_written(saw):
    assert saw["names"] == ["Good", "Bad (can't be opened)", "Also"]
    assert "Row 2" in saw["why"] and saw["block"] == "@Good\n|..\n" and saw["which"] == "0"
    assert saw["file"] == ["maps.txt", BROKEN]
    assert saw["names2"] == ["Bad (can't be opened)", "Good"] and saw["block2"] == "@Good\n|..\n"
    assert "Row 1" in saw["none"] and saw["block3"] == saw["block2"]             # no map to open: nothing changes


@in_browser("restore file")
def test_an_open_file_is_still_there_with_its_changes_when_the_page_is_opened_again(saw):
    assert saw["names"] == ["One *", "Two"] and saw["block"] == "@One\n|..\n|.W\n"
    assert (saw["zoom"], saw["tile"]) == ("3", "W")
    assert saw["file"] == ["maps.txt", TWO.replace("@One\n|..\n|..\n", "@One\n|..\n|.W\n")]


def test_the_guide_says_how_to_paint_a_map():
    guide = open(os.path.join(ROOT, "docs", "AUTHORING.md")).read()
    assert "tools/map_painter.html" in guide and "map_check.py --painter" in guide
    assert "tools/map_painter.html" in open(os.path.join(ROOT, "README.md")).read()


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); n += 1
    print("%d painter tests passed%s" % (n, " (%d of them need a browser and were skipped: no node with "
                                            "Playwright here)" % len(SKIPPED) if SKIPPED else ""))
