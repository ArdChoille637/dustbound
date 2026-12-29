"""New ground (v1.3, ROADMAP G6): rest spots, one-way ledges, locks, dark floors and low ground
that floods. Each kind of tile is tried here on a small map of its own, first in the rules
(world.py), then through the real controller; the simulator plays them in tools/sim_smoke.py
(rest, ledge, lock, dark, flood)."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "stubs"))
from harness import FakeVM, boot, press, read_on, settle
from dbound import art, data, world
from dbound.book import FileCard
from dbound.world import World

NAME = "Proving Ground"
MAPS = "picoware/apps/games/dbound/maps.txt"
REPO = FileCard(os.path.normpath(os.path.join(HERE, "..", "apps")))


def block(lines):
    return "\n@%s\n%s\n" % (NAME, "\n".join(lines))


class Plus:
    """The game's own card with one more map at the end of maps.txt."""
    def __init__(self, lines):
        self.maps = REPO.read(MAPS) + block(lines)

    def read(self, path, mode="r", index=0, count=0):
        if path != MAPS:
            return REPO.read(path, mode, index, count)
        return self.maps[index:index + count] if count else self.maps[index:]


def on(lines, x, y, face="up", flags=(), w=None):
    """A world standing at (x, y) of a map made of these lines. w: walk this world in again."""
    world.mount(Plus(lines))
    if w is None:
        w = World(seed=5)
        w.give_starter("Gilla")
    w.flags.update(flags)
    w.load_map(NAME, x, y, face)
    return w


def app_on(lines, x, y, face="up", flags=()):
    """The same through the controller: -> (app walking on that map, vm)."""
    vm = FakeVM()
    vm.storage.files[MAPS] += block(lines)
    app, vm = boot(vm)
    app.fast = True
    app.w = World(seed=5)
    app.w.give_starter("Gilla")
    app.w.flags.update(flags)
    app.w.load_map(NAME, x, y, face)
    app.enter_world()
    app.redraw()
    return app, vm


def again(w):
    """The world as a save made now loads it."""
    return World.from_dict(json.loads(json.dumps(w.to_dict())))


def pages_of(app):
    pages = []
    while app.page is not None or app.q:
        pages += read_on(app)
        settle(app)
    return pages


def shades(ch):
    return {v for row in art._gen_tile(ch) for v in row}


# ---------------------------------------------------------------- rest spots ("z")
REST = ["|...", "|.z.", "|..."]


def test_a_rest_spot_is_solid_and_heals_the_party_but_not_the_box():
    w = on(REST, 1, 2)
    m = w.party[0]
    m.hp, m.status, m.pp[0] = 1, "poison", 0
    w.storage.append(w.make_wild("Glowrat", 5))
    w.storage[0].hp = 2
    clinic = w.heal
    assert w.press("up") == [("bump",)] and (w.px, w.py) == (1, 2)      # nobody walks onto it
    assert w.interact() == [("rest",)]
    w.camp()
    assert m.hp == m.maxhp and m.status is None and m.pp[0] == data.MOVES[m.moves[0]][3]
    assert w.storage[0].hp == 2                 # the box is the clinic's business
    assert w.heal == clinic                     # and a blackout still wakes you at the clinic
    assert w.stats["rest"] == 1


def test_resting_plays_the_heal_jingle_and_says_so():
    app, vm = app_on(REST, 1, 2)
    m = app.w.party[0]
    m.hp = 1
    press(app, "a")
    assert pages_of(app) == ["You rest in the shade / for a while.", "Your critters are / rested and ready."]
    assert "heal" in vm.audio.played and m.hp == m.maxhp and app.mode == "world"
    assert app.w.stats["rest"] == 1


def test_a_rest_spot_with_no_critter_is_just_a_place_in_the_shade():
    app, vm = app_on(REST, 1, 2)
    app.w.party = []
    press(app, "a")
    assert pages_of(app) == ["A good spot to rest."]
    assert "heal" not in vm.audio.played and "rest" not in app.w.stats


def test_route_2_has_a_rest_spot_beside_the_road_between_wren_and_bo():
    world.mount(REPO)                           # the game's own maps
    w = World(seed=5)
    w.give_starter("Gilla")
    w.load_map("Route 2", 5, 11, "left")        # on the road, Wren four rows south, Bo a row north
    assert w.interact() == [("rest",)]
    m = world.get_map("Route 2")
    assert [n["y"] for n in m["npcs"] if n["id"] in ("wren", "bo")] == [17, 12]


def test_the_rest_spot_has_a_picture_of_its_own():
    assert len(shades("z")) >= 3                # (a tile nobody drew comes out blank)
    assert art._gen_tile("z") not in [art._gen_tile(ch) for ch in data.TILES if ch != "z"]


# ---------------------------------------------------------------- one-way ledges ("v", "<", ">")
LEDGE = ["|.....",
         "|.vvv.",
         "|.....",
         "|.>.<.",
         "|....."]


def test_a_ledge_is_hopped_in_its_direction_and_is_a_wall_from_every_other_side():
    w = on(LEDGE, 2, 0, "down")
    assert w.press("down") == [("hop", "down")] and (w.px, w.py) == (2, 2)   # over it: two cells in one go
    assert w.steps == 1
    assert w.press("up") == [("turn",)] and w.press("up") == [("bump",)]    # and no way back up
    assert (w.px, w.py) == (2, 2)
    w = on(LEDGE, 0, 1, "right")
    assert w.press("right") == [("bump",)] and (w.px, w.py) == (0, 1)       # from its end
    w = on(LEDGE, 0, 3, "right")
    assert w.press("right") == [("hop", "right")] and (w.px, w.py) == (2, 3)    # ">" hops east
    assert w.press("right") == [("bump",)]                                  # "<" doesn't
    w = on(LEDGE, 4, 3, "left")
    assert w.press("left") == [("hop", "left")] and (w.px, w.py) == (2, 3)      # "<" hops west
    assert w.press("left") == [("bump",)]
    w = on(LEDGE, 1, 2, "down")
    assert w.press("down") == [("bump",)] and (w.px, w.py) == (1, 2)        # ">" from above


def test_no_hop_onto_a_cell_that_is_taken():
    assert on(["|.", "|v", "|o"], 0, 0, "down").press("down") == [("bump",)]       # a rock
    assert on(["|.", "|v"], 0, 0, "down").press("down") == [("bump",)]             # the map's edge
    assert on(["|.", "|v", "|v", "|."], 0, 0, "down").press("down") == [("bump",)]  # another ledge
    w = on(["|.", "|v", "|.", "npc bo 0 2 down kid Bo"], 0, 0, "down")
    assert w.press("down") == [("bump",)] and (w.px, w.py) == (0, 0)               # someone


def test_a_hop_counts_as_a_step_on_the_cell_it_lands_on():
    w = on(["rate 255", "wild 100 Glowrat 3", "|.", "|v", "|,"], 0, 0, "down")
    ev = w.press("down")
    assert ev[0] == ("hop", "down") and ev[-1][:2] == ("wild", "Glowrat"), ev   # scrub under the ledge
    w = on(["|.", "|v", "|=", "warp 0 2 Dry_Wells 7 1 down"], 0, 0, "down")
    assert w.press("down") == [("hop", "down"), ("warp", "Dry Wells")] and w.map == "Dry Wells"
    w = on(["|..", "|v.", "|..", "npc sal 1 2 left drifter Sal", "team Glowrat 3"], 0, 0, "down")
    ev = w.press("down")
    assert ev[0] == ("hop", "down") and ev[-1][0] == "trainer", ev          # into a trainer's sight
    assert w.face == "right"                    # (you turn to them: the hop keeps the way it went)


def test_a_hop_is_drawn_a_cell_back_and_then_half_a_cell_back():
    app, vm = app_on(LEDGE, 2, 0, "down")
    frames = []
    real = app.ow.draw
    app.ow.draw = lambda w, ox=0, oy=0, *a, **k: frames.append((ox, oy)) or real(w, ox, oy, *a, **k)
    press(app, "down")
    assert (app.w.px, app.w.py) == (2, 2) and app.mode == "world" and app.anim is None
    assert frames == [(0, 32), (0, 16), (0, 0)], frames
    assert vm.audio.played[-1] == "throw"
    del frames[:]
    press(app, "left")                          # an ordinary step is still one frame
    assert frames == [(-16, 0), (0, 0)], frames


def test_a_hop_into_a_trainers_sight_is_still_drawn_the_way_it_went():
    app, vm = app_on(["|..", "|v.", "|..", "npc sal 1 2 left drifter Sal", "team Glowrat 3"], 0, 0, "down")
    frames = []
    real = app.ow.draw
    app.ow.draw = lambda w, ox=0, oy=0, *a, **k: frames.append((ox, oy)) or real(w, ox, oy, *a, **k)
    press(app, "down")
    assert app.w.face == "right" and frames[:2] == [(0, 32), (0, 16)], frames


def test_ledges_have_pictures_and_the_two_sideways_ones_mirror_each_other():
    down, left, right = (art._gen_tile(ch) for ch in "v<>")
    assert left == [row[::-1] for row in right] and left != right
    assert down != left and len(shades("v")) >= 3 and len(shades("<")) >= 3


# ---------------------------------------------------------------- locks ("L")
LOCK = ["|.....",
        "|FFLFF",
        "|.....",
        "lock 2 1",
        "  needs key",
        "  says The gate is chained.|Moe has the key.",
        "  open ="]
SHUT = ["The gate is chained.", "Moe has the key."]
OPENED = "open:%s:2:1" % NAME


def test_a_lock_stays_shut_until_what_it_needs_holds():
    w = on(LOCK, 2, 2)
    assert w.press("up") == [("text", SHUT)] and (w.px, w.py) == (2, 2)
    assert w.interact() == [("text", SHUT)]                 # A says the same
    assert w.tile(2, 1) == "L" and OPENED not in w.flags
    w.flags.add("key")
    assert w.press("up") == [("sfx", "door"), ("moved",)] and (w.px, w.py) == (2, 1)
    assert w.tile(2, 1) == "=" and OPENED in w.flags        # open, and drawn as what its line says
    assert world.get_map(NAME)["rows"][1] == "FFLFF"        # (on this visit's rows, not the map's)


def test_a_at_a_lock_opens_it_without_stepping_in():
    w = on(LOCK, 2, 2, flags=("key",))
    assert w.interact() == [("sfx", "door")] and (w.px, w.py) == (2, 2) and w.tile(2, 1) == "="
    assert w.interact() == [] and w.press("up") == [("moved",)]


def test_an_opened_lock_stays_open_without_its_key_and_through_a_save():
    w = on(LOCK, 2, 2, flags=("key",))
    w.press("up")
    w.flags.discard("key")                      # whatever opened it can go
    v = again(w)                                # saved standing in the gateway
    assert (v.map, v.px, v.py, v.moved) == (NAME, 2, 1, "") and v.tile(2, 1) == "="
    v.press("up")
    v = on(LOCK, 2, 0, "down", w=v)             # walked in again later
    assert v.tile(2, 1) == "=" and v.press("down") == [("moved",)]
    fresh = on(LOCK, 2, 0, "down")              # (someone who never opened it)
    assert fresh.tile(2, 1) == "L" and fresh.press("down") == [("text", SHUT)]


def test_a_lock_line_can_be_short_and_a_lock_tile_without_one_is_a_wall():
    w = on(["|.L.L.", "lock 1 0"], 0, 0, "right")
    m = world.get_map(NAME)
    assert m["locks"] == {(1, 0): [0, 0, 0, 0, "", ["It's locked."], "D"]}
    assert w.press("right") == [("sfx", "door"), ("moved",)] and w.tile(1, 0) == "D"   # needs nothing
    w.press("right")
    assert w.press("right") == [("bump",)] and w.interact() == []       # no lock line: it never opens
    w = on(["|.L.", "lock 1 0", "needs key"], 0, 0, "right")
    assert w.press("right") == [("text", ["It's locked."])]


def test_the_controller_shows_a_shut_lock_and_plays_the_door_when_it_opens():
    app, vm = app_on(LOCK, 2, 2)
    press(app, "up")
    assert pages_of(app) == ["The gate is chained. / Moe has the key."] and app.w.py == 2
    app.w.flags.add("key")
    press(app, "up")
    assert app.w.py == 1 and vm.audio.played[-1] == "door" and app.mode == "world" and app.page is None
    assert "=" in art._tile_cache               # the open gateway was drawn


def test_the_lock_has_a_picture_of_its_own():
    assert len(shades("L")) >= 3
    assert art._gen_tile("L") not in [art._gen_tile(ch) for ch in data.TILES if ch != "L"]


# ---------------------------------------------------------------- dark floors (":")
DARK = ["|_::",
        "|_::"]


def test_a_dark_floor_needs_the_lamp():
    w = on(DARK, 0, 0, "right")
    assert w.press("right") == [("text", world.DARK)] and (w.px, w.py) == (0, 0)
    assert w.press("down") == [("moved",)]                  # the lit floor beside it is just floor
    w.flags.add("lamp")
    assert w.press("right") == [("moved",)] and w.press("right") == [("moved",)] and (w.px, w.py) == (2, 1)


def test_without_the_lamp_you_can_still_walk_out_of_the_dark():
    w = on(DARK, 2, 1, "left")                  # deep in the dark, the lamp gone since: every cell
    assert w.press("up") == [("moved",)] and (w.px, w.py) == (2, 0)     # around is dark, and none
    assert w.press("down") == [("moved",)]                              # of them holds you
    assert w.press("left") == [("moved",)] and w.press("left") == [("moved",)] and (w.px, w.py) == (0, 1)
    assert w.press("right") == [("text", world.DARK)] and (w.px, w.py) == (0, 1)    # out is out
    v = again(on(DARK, 2, 1, "left"))           # a save made in the dark loads where it was made,
    assert (v.map, v.px, v.py, v.moved) == (NAME, 2, 1, "")
    assert v.press("left") == [("moved",)] and v.press("left") == [("moved",)]      # and walks out


def test_the_controller_says_it_is_too_dark():
    app, vm = app_on(DARK, 0, 0, "right")
    press(app, "right")
    assert pages_of(app) == ["It's too dark to go on / without a lamp."] and app.w.px == 0
    assert all(len(ln) <= 24 for ln in world.DARK)


def test_a_dark_floor_is_drawn_dark():
    assert shades(":") == {2, 3} and shades("_") == {0, 1}     # the lit floor's pattern, two shades down


# ---------------------------------------------------------------- low ground that floods ("w")
WASH = ["flood storm !drained",
        "|.....",
        "|.www.",
        "|....."]


def test_low_ground_is_walked_dry_and_is_water_while_the_flood_holds():
    w = on(WASH, 2, 0, "down")
    assert w.tile(2, 1) == "w" and w.press("down") == [("moved",)]      # dry: the short way across
    w = on(WASH, 2, 0, "down", flags=("storm",))
    assert w.rows[1] == ".~~~." and w.press("down") == [("flood",)]     # the storm came: the screen asks
    assert (w.px, w.py) == (2, 0)
    assert world.get_map(NAME)["rows"][1] == ".www."                    # (on this visit's rows only)
    w.flags.add("drained")
    assert w.press("left") == [("moved",)] and w.rows[1] == ".www."     # and it falls dry again


def test_a_flood_drags_you_back_to_the_last_dry_cell():
    w = on(WASH, 3, 0, "down")
    w.press("down")
    assert w.press("left") == [("moved",)]
    w.flags.add("storm")                        # it comes while you are down in the wash
    hp = [m.hp for m in w.party]
    assert w.press("right") == [("moved",), ("swept",)] and (w.px, w.py) == (3, 0)
    assert w.rows[1] == ".~~~." and w.stats["flood:swept"] == 1
    assert [m.hp for m in w.party] == [h - max(1, m.maxhp // 4) for h, m in zip(hp, w.party)]


def test_a_save_made_on_low_ground_loads_dry_and_can_walk_out():
    w = on(WASH, 2, 1, "left")
    w.flags.add("storm")
    v = again(w)                                # nobody loads into water
    assert (v.px, v.py, v.moved) == (2, 1, "") and v.rows[1] == ".www."
    assert v.press("left") == [("moved",)] and v.press("up") == [("moved",)]    # not under your feet...
    assert v.rows[1] == ".~~~." and v.press("down") == [("flood",)]             # ...until you are out


def test_the_screen_asks_before_the_water_and_b_is_no_yes():
    for keys, back, swept in ((("a",), 1, None), (("b",), 1, None), (("down", "a"), None, 1)):
        app, vm = app_on(WASH, 2, 0, "down", flags=("storm",))
        full = app.w.party[0].hp
        press(app, "down")
        assert app.mode == "yesno"
        press(app, *keys)
        said = pages_of(app)
        n = app.w.stats
        assert (n.get("flood:back"), n.get("flood:swept")) == (back, swept), keys
        assert (app.w.px, app.w.py, app.mode) == (2, 0, "world")
        assert (app.w.party[0].hp < full) == bool(swept) == any("knocks you" in p for p in said)


def test_a_flooded_wash_is_drawn_as_water():
    app, vm = app_on(WASH, 2, 0, "down", flags=("storm",))
    assert "~" in art._tile_cache and "w" not in art._tile_cache
    app, vm = app_on(WASH, 2, 0, "down")
    app.free_memory()
    app.redraw()
    assert "w" in art._tile_cache and "~" not in art._tile_cache


def test_low_ground_has_a_picture_that_is_not_the_path():
    assert shades("w") == {1, 2} and art._gen_tile("w") != art._gen_tile("=")


# ---------------------------------------------------------------- the save checker
def test_the_save_checker_knows_opened_locks_rests_and_the_lamp():
    sys.path.insert(0, os.path.join(HERE, "..", "tools"))
    import evaluate_save as ev
    import talk_check                           # (it mounts the game's own card when first loaded)
    lines = [ln.replace("needs key", "needs starter") for ln in LOCK]
    card = Plus(lines)                          # (with a road to it from Dry Wells: saves say where they are)
    door = "warp 4 4 Clinic 4 5 up\n"
    assert card.maps.count(door) == 1
    card.maps = card.maps.replace(door, door + "warp 1 1 Proving_Ground 2 2 up\n")
    world.mount(card)
    try:
        ev.MAPS = world.all_maps()
        w = World(seed=5)
        w.give_starter("Gilla")
        w.load_map(NAME, 2, 2, "up")
        w.press("up")                           # through the gate, and saved standing in it
        w.camp()
        w.flags.add("lamp")
        d = json.loads(json.dumps(w.to_dict()))
        assert OPENED in d["flags"] and d["n"]["rest"] == 1 and (d["x"], d["y"]) == (2, 1)
        found, v = ev.check_save(d)
        assert not [t for lv, t in found if lv != ev.OK], found
        assert "Doc visits 0, rests 1, saves 0" in "\n".join(ev.describe(d, v))
        d["flags"].remove(OPENED)               # standing in a gate nobody opened
        assert any("standing inside a solid lock tile" in t for lv, t in ev.check_save(d)[0] if lv == ev.ERR)
        d["flags"].append("open:%s:0:0" % NAME)
        assert any("flag open:%s:0:0: nothing is locked there" % NAME in t for lv, t in ev.check_save(d)[0] if lv == ev.ERR)
        d["flags"][-1] = "open:Atlantis:1:1"
        assert any("flag open:Atlantis:1:1: malformed" in t for lv, t in ev.check_save(d)[0] if lv == ev.ERR)
    finally:
        world.mount(REPO)
        ev.MAPS = world.all_maps()


# ---------------------------------------------------------------- the simulator's scenes
def test_the_simulators_proving_ground_holds_every_new_tile_and_its_scenes_start_on_it():
    import contextlib, importlib.util, io
    spec = importlib.util.spec_from_file_location("DbScene", os.path.join(HERE, "sim", "DbScene.py"))
    sc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sc)
    m = world.parse_map(list(sc.GROUND))
    kinds = set("".join(m["rows"])) | {m["border"]} | {lk[6] for lk in m["locks"].values()}
    assert set("zv<>L:w") <= kinds and len(kinds) <= 10, sorted(kinds)
    assert all(m["rows"][y][x] == "L" for x, y in m["locks"])
    for name in ("rest", "ledge", "lock", "dark", "flood"):
        vm = FakeVM()
        vm.storage.files["picoware/dustbound/scenario.txt"] = name
        with contextlib.redirect_stdout(io.StringIO()):
            assert sc.start(vm) is True, name
        w = sc._app.w
        assert w.map == NAME and data.TILES[w.tile(w.px, w.py)][1], name
        assert ("~" in "".join(w.rows)) == (name == "flood") and ("lamp" in w.flags) == (name == "lock"), name
        sc.stop(vm)


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); n += 1
    print(n, "ground tests passed")
