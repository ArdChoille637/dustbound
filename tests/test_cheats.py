"""The testers' CHEATS page (dbound/menus.py, cheats.txt) run headless on the real maps."""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "stubs"))
from harness import FakeVM, boot, new_game, press, read_on, settle, log_of
from dbound import data, savefile, world
from dbound.app import OPTS
from dbound.mon import Mon
from dbound.world import DIRS

BOSSES = ["vex", "volta", "brine", "quill", "sura", "dell", "brack", "ash", "rook", "vane", "cinder"]


def cheats():
    app, vm = new_game()
    app.opts["cheats"] = True
    press(app, "b", "up", "a")                  # START, one up from the top: the last row
    assert app.mode == "cheats"
    return app, vm


def page(app):
    """The open page, or a fresh one (it closes when you leave it)."""
    if shut(app):
        app.open_cheats()
    return app.k_cheats.__self__


def shut(app):
    gone = "d_cheats" not in vars(app)
    assert gone == ("dbound.cheats" not in sys.modules) == (not hasattr(sys.modules["dbound"], "cheats"))
    return gone


def row(app, name):
    app.sel["cheat"] = [r[0] for r in page(app).rows()].index(name)
    app.mode = "cheats"


def use(app, name, key="a"):
    row(app, name)
    press(app, key)


def pick(app, name, what):
    use(app, name)
    assert app.mode == "pick"
    app.sel["pick"] = [p[0] for p in page(app).pick].index(what)
    press(app, "a")


def chapter(app, i, tries=1):
    row(app, "BOSS TRIES")
    while app.sel.get("tries", 1) != tries:
        press(app, "right")
    use(app, "GO TO CHAPTER")
    app.sel["pick"] = i
    press(app, "a")
    assert app.mode == "world", i


def test_options_turns_the_page_on_and_remembers_it():
    app, vm = new_game()
    assert "CHEATS" not in app.start_items()
    app.mode, app.sel["opt"] = "options", 3
    press(app, "down", "a", "b")
    assert app.start_items()[-1] == "CHEATS" and json.loads(vm.storage.files[OPTS])["cheats"] is True
    vm2 = FakeVM()
    vm2.storage.files[OPTS] = vm.storage.files[OPTS]
    again, _ = boot(vm2)
    assert "CHEATS" in again.start_items()


def test_every_chapter_starts_with_the_bosses_before_it_beaten_and_the_next_one_waiting():
    app, vm = cheats()
    use(app, "GO TO CHAPTER")
    rows = page(app).pick
    assert len(rows) == 12
    for i, r in list(enumerate(rows)) + [(3, rows[3]), (0, rows[0])]:       # (and back again)
        chapter(app, i, 2)
        w = app.w
        assert w.map == r[1] and not w.blocked(w.px, w.py), r
        assert [b for b in BOSSES if "beat:" + b in w.flags] == BOSSES[:i], r
        assert [w.tier(b) for b in BOSSES] == [2] * i + [0] * (len(BOSSES) - i)
        assert len(w.party) >= (4 if i else 1) and w.party[0].level >= int(r[2]) and "starter" in w.flags


def test_the_page_is_loaded_only_while_it_is_open():
    app, vm = cheats()
    assert not shut(app)
    press(app, "b")
    assert shut(app) and app.mode == "start"
    press(app, "a")
    assert app.mode == "cheats"
    app.sel["cheat"] = 0
    press(app, "a", "b")
    assert app.mode == "cheats" and not shut(app)
    press(app, "b")
    assert shut(app)
    apps = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "apps")
    for d, _, fs in os.walk(apps):
        for f in fs:
            if f.endswith(".py") and f != "menus.py":
                assert "dbound.cheats import" not in open(os.path.join(d, f)).read(), f


def test_link_does_not_save_a_cheated_game_on_a_low_battery_either():
    from dbound.link import Link
    app, vm = new_game()
    assert app.save()
    mine = vm.storage.files[savefile.SAVE]
    use(app, "CAPS")
    press(app, "b")
    lk = Link.__new__(Link)
    lk.a, lk.w, app.low_due = app, app.w, True
    lk.low()
    assert vm.storage.files[savefile.SAVE] == mine and not app.low_due


def test_the_roads_follow_the_tries_you_pick():
    app, vm = cheats()
    for i in range(2, 11):
        got = []
        for tries in (1, 2, 3):
            chapter(app, i, tries)
            w = app.w
            got.append(len({t[0] for t in w.m["warps"].values() if len(t) < 5 or w.allows(t[4])}))
        assert got[0] < got[1] < got[2], (i, app.w.map, got)


def test_every_place_can_be_walked_out_of():
    app, vm = cheats()
    use(app, "GO TO A PLACE")
    names = [p[0] for p in page(app).pick]
    assert names == list(world.MAPBOOK.ids(vm.storage)) and len(names) == 111
    chapter(app, 11)
    w = app.w
    for name in names:
        page(app).land(name)
        assert w.map == name and not w.blocked(w.px, w.py), name
        assert any((w.px + dx, w.py + dy) in w.m["warps"] for dx, dy in DIRS.values()), name
    pick(app, "GO TO A PLACE", "Queen's Hollow")
    assert w.map == "Queen's Hollow" and app.mode == "world" and shut(app)


def test_the_rows_do_what_they_say():
    app, vm = cheats()
    w = app.w
    w.party[0].hp = 1
    use(app, "HEAL EVERYONE")
    assert w.party[0].hp == w.party[0].maxhp
    dvs = w.party[0].dvs
    use(app, "LEVELS"), use(app, "LEVELS", "right"), use(app, "LEVELS", "left")
    assert w.party[0].level == 10 and w.party[0].dvs == dvs and w.party[0].hp == w.party[0].maxhp
    for _ in range(25):
        use(app, "LEVELS")
    assert w.party[0].level == 100
    for _ in range(25):
        use(app, "LEVELS", "left")
    assert w.party[0].level == 2
    c = w.caps
    use(app, "CAPS")
    assert w.caps == c + 1000
    use(app, "CAPS", "left"), use(app, "CAPS", "left")
    assert w.caps == 0
    use(app, "FILL THE BAG")
    assert all(w.bag[it] == (1 if data.ITEMS[it][1] == "kit" else 20) for it in data.BAG)
    use(app, "ALL FIELD NOTES")
    assert all(w.has_note(n[0]) for n in data.NOTES)
    use(app, "KARMA", "left"), use(app, "RAIDERS", "right")
    assert w.karma == -1 and w.rep["raiders"] == 1
    pick(app, "ADD A CRITTER", "Shardwyrm")
    assert w.party[1].species == "Shardwyrm" and app.mode == "cheats"


def test_a_level_brings_its_form():
    app, vm = cheats()
    m = page(app).relevel(Mon("Glowrat", 5), 40)
    assert m.species == "Halorat" and m.level == 40 and "own:Halorat" in app.w.flags


def test_no_room_for_another_critter():
    app, vm = cheats()
    w = app.w
    while w.room():
        w.add_caught(Mon("Yipper", 3, w.rnd))
    n = len(w.storage)
    pick(app, "ADD A CRITTER", "Gilla")
    assert any("full" in p for p in read_on(app)) and len(w.storage) == n and len(w.party) == 6


def test_nobody_stops_you_when_fights_on_roads_are_off():
    from dbound.world import World
    for peace in (False, True):
        hit = 0
        w = World(7)
        w.give_starter("Gilla")
        w.peace = peace
        w.load_map("Route 41", 1, 1, "down")
        for n in w.npcs:
            dx, dy = DIRS[n["face"]]
            if "team" in n and not w.blocked(n["x"] + 2 * dx, n["y"] + 2 * dy):
                w.px, w.py = n["x"] + dx, n["y"] + dy
                hit += any(e[0] == "trainer" for d in DIRS for e in w.press(d))
        w.m = dict(w.m, rate=256)
        for _ in range(40):
            for d in ("left", "right", "up", "down"):
                hit += any(e[0] in ("wild", "trainer") for e in w.press(d))
        assert (hit == 0) == peace, (peace, hit)


def test_easy_wins_end_a_boss_fight_in_a_few_blows():
    app, vm = cheats()
    chapter(app, 10)
    use(app, "EASY WINS")
    w = app.w
    w.load_map("War Room", 5, 6, "up")
    app.enter_world()
    n = next(n for n in w.npcs if n["id"] == "cinder")
    app.start_battle(w.trainer_team(n), n)
    assert all(m.hp == 1 for m in app.bt.e.party) and all(m.hp > 1 for m in app.bt.p.party)


def test_new_game_plus_starts_with_this_party_behind_you():
    app, vm = cheats()
    chapter(app, 11)
    want = [(m.species, m.level) for m in app.w.party]
    use(app, "START NEW GAME+")
    assert app.mode == "yesno"
    press(app, "a")
    w = app.w
    assert app.mode == "world" and w.ng == 1 and [c[:2] for c in w.crew] == want and not w.party and w.cheated
    chapter(app, 11)
    assert app.w is w and any(n["id"] == "shade" for n in w.npcs)


def test_a_cheated_game_never_replaces_your_own_save_unasked():
    app, vm = new_game()
    assert app.save()
    mine = vm.storage.files[savefile.SAVE]
    app.opts["cheats"] = True
    use(app, "CAPS")
    app.mode, app.low_due = "world", True       # the battery runs low: no save on its own
    press(app, "b")
    assert vm.storage.files[savefile.SAVE] == mine
    app.mode = "start"
    app.do_save()
    assert app.mode == "yesno" and "cheats" in " ".join(app.yn[1])
    press(app, "b")
    assert vm.storage.files[savefile.SAVE] == mine and app.mode == "start"
    app.do_save()
    press(app, "a")
    read_on(app)
    d = json.loads(vm.storage.files[savefile.SAVE])
    assert d["n"]["cheats"] == 1 and d["caps"] == json.loads(mine)["caps"] + 1000
    use(app, "CAPS")                            # the save on the card is a tester's now
    app.do_save()
    assert app.mode == "world"


def test_the_report_says_a_save_was_cheated():
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
    import evaluate_save as ev
    app, vm = cheats()
    chapter(app, 4)
    d = json.loads(json.dumps(app.w.to_dict()))
    problems, w = ev.check_save(d)
    assert not [p for p in problems if p[0] == ev.ERR], problems
    assert "CHEATS: used" in "\n".join(ev.describe(d, w))


def test_unreadable_lists_and_maps_leave_you_where_you_are():
    app, vm = cheats()
    here = (app.w.map, app.w.px, app.w.py)
    f = "picoware/apps/games/dbound/cheats.txt"
    text = vm.storage.files.pop(f)
    use(app, "GO TO CHAPTER")
    press(app, "a")
    assert not page(app).pick and app.mode == "cheats"
    vm.storage.files[f] = text
    use(app, "GO TO CHAPTER")
    app.sel["pick"] = 5
    real, world.get_map = world.get_map, lambda name: None
    try:
        press(app, "a")
        assert read_on(app) and app.mode == "pick" and (app.w.map, app.w.px, app.w.py) == here
        assert "beat:vex" not in app.w.flags and not app.w.cheated
    finally:
        world.get_map = real


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); n += 1
    print(n, "cheat tests passed")
