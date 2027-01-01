"""The Courier Office's contracts (v3.1, dbound/drifter.py, contract.txt): the board, the three kinds, the pay."""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "stubs"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
from harness import new_game, press, settle
from dbound import data, drifter
from dbound.book import FileCard
from dbound.mon import Mon
from dbound.world import World, all_maps, mount

CARD = FileCard()


def seed(kind, n=0):
    """The nth seed whose contract is of this kind."""
    w = World(1)
    for s in range(1, 999):
        w.stats["mark:seed"] = s
        if drifter.offer(CARD, w)[0] == kind:
            if not n:
                return s
            n -= 1


def game(s, at="Route 73", party=(("Barrowl", 30), ("Halorat", 28))):
    """A game on Route 73 with an open contract there, and its mark standing."""
    app = new_game()[0]
    w = app.w
    w.party = [Mon(k, lv, w.rnd) for k, lv in party]
    w.flags.update(("starter", "beat:wren", "mark:" + at))
    w.stats.update({"mark:seed": s, "mark:pay": 1000})
    w.load_map("Route 73", 6, 12, "up")
    w.m = dict(w.m, rate=1)
    w.npcs = [n for n in w.npcs if "team" not in n]
    w.shadow()
    return app, w


def meet(app, w):
    """Stand before the mark and speak to it."""
    n = w.tail.n
    for f, (dx, dy) in (("up", (0, -1)), ("down", (0, 1)), ("left", (-1, 0)), ("right", (1, 0))):
        if w.free(n["x"] - dx, n["y"] - dy):
            w.px, w.py, w.face = n["x"] - dx, n["y"] - dy, f
            break
    press(app, "a")
    settle(app)


def on(app, until, key="a", limit=400):
    """Press A until until() holds."""
    for _ in range(limit):
        if until():
            return
        press(app, key)
        settle(app)
    raise AssertionError((app.mode, app.vm.draw.shown[-12:]))


def test_the_file_is_sound():
    maps = all_maps()
    trainers = {n["id"]: k for k, m in maps.items() for n in m["npcs"] if "team" in n}
    places = drifter.BOOK.block(CARD, "places")
    for ln in places:
        cond, rest = ln[1:].split("]")
        name, near = [x.strip() for x in rest.split("|")]
        assert "indoor" not in maps[name] and maps[name]["rate"] and near in maps, ln
        assert all(t[:5] == "beat:" and trainers[t[5:]] == name for t in cond.split("|")), ln    # they have been there
    assert len(places) == len(set(places)) > 40
    for k in set(drifter.KINDS):
        for ln in drifter.BOOK.block(CARD, k):
            a = [x.strip() for x in ln.split("|")]
            assert len(a) == 2 and all(a) and ("WHO" in a[0]) == (k != "beast") and ln.isascii(), ln
            assert k != "beast" or len(a[1]) <= 16, ln


def test_the_board_offers_and_remembers():
    app = new_game()[0]
    w = app.w
    w.party = [Mon("Gilla", 20, w.rnd)]
    app.open_contract()
    app.run_q()
    on(app, lambda: app.mode == "world" and not app.q and app.page is None)
    assert not [f for f in w.flags if f[:5] == "mark:"]         # nobody beaten yet: nowhere to go
    w.flags.update(("beat:sal", "beat:wren"))
    first = None
    for take in (False, True):
        app.open_talk("contract")                               # (as a terminal's list opens it)
        app.run_q()
        on(app, lambda: app.mode == "yesno")
        s = w.stats["mark:seed"]
        assert s != first and w.stats["mark:pay"] in (20 * 90, 20 * 70, 20 * 35)
        first = s
        press(app, "a" if take else "b")
        settle(app)
        on(app, lambda: app.mode == "world" and not app.q and app.page is None)
        assert "dbound.drifter" not in sys.modules
    at = [f for f in w.flags if f[:5] == "mark:"]
    assert at in (["mark:Route 41"], ["mark:Route 73"]) and w.stats["mark:seed"] == first
    app.dex_go("jobs")
    assert app.ix[0][0] == "contract" and app.ix[0][2] == "Contract: " + at[0][5:]
    app.redraw()
    assert "OPEN" in " ".join(str(x) for x in app.vm.draw.shown)
    app.mode = "world"
    d = json.loads(json.dumps(w.to_dict()))
    v = World.from_dict(d)
    assert v.stats["mark:seed"] == first and at[0] in v.flags
    app.open_contract()                                         # the same one is read out, and can be given up
    app.run_q()
    on(app, lambda: app.mode == "yesno")
    press(app, "a")
    settle(app)
    assert not [f for f in w.flags if f[:5] == "mark:"] and "mark:pay" not in w.stats


def test_the_mark_stands_where_you_can_walk_on_every_place():
    mount(CARD)
    maps = all_maps()
    for ln in drifter.BOOK.block(CARD, "places"):
        name = ln.split("]")[1].split("|")[0].strip()
        ways = [v for m in maps.values() for v in m["warps"].values() if v[0] == name][:3]
        for v in ways:
            for s in (1, 50, 777):
                w = World(3)
                w.party = [Mon("Gilla", 30, w.rnd)]
                w.flags.update(("mark:" + name, "open:"))
                w.stats["mark:seed"] = s
                w.load_map(name, v[1], v[2], v[3])
                w.shadow()
                n = w.tail.n
                assert n in w.npcs and abs(n["x"] - w.px) + abs(n["y"] - w.py) > 5, (name, v, s)
                w.tail.drop()


def test_a_wanted_fight_pays_and_the_board_is_free_again():
    app, w = game(seed("wanted"))
    w.easy = True
    caps = w.caps
    meet(app, w)
    on(app, lambda: app.mode == "yesno")
    press(app, "a")
    on(app, lambda: w.stats.get("mark:done") == 1)
    on(app, lambda: app.mode == "world" and not app.q and app.page is None)
    assert w.caps > caps + 1000 and w.tail is None and "mark:Route 73" not in w.flags and "mark:seed" not in w.stats
    assert w.stats.get("drift:won", 0) == 0


def test_they_can_be_let_go_or_left_standing():
    app, w = game(seed("wanted", 1))
    k, caps = w.karma, w.caps
    meet(app, w)
    on(app, lambda: app.mode == "yesno")
    press(app, "b")
    settle(app)
    assert app.mode == "yesno"
    press(app, "b")                                     # neither
    settle(app)
    assert w.karma == k and "mark:Route 73" in w.flags and w.tail
    meet(app, w)
    on(app, lambda: app.mode == "yesno")
    press(app, "b")
    settle(app)
    press(app, "a")
    settle(app)
    assert w.karma == k + 1 and w.stats["mark:free"] == 1 and w.caps == caps and w.tail is None
    assert "mark:done" not in w.stats


def test_a_lost_fight_keeps_the_contract():
    app, w = game(seed("wanted", 2))
    n = w.tail.n
    w.tail.drop()                                       # (as when the fight starts)
    app.leave_battle("run", n)
    app.run_q()
    settle(app)
    assert w.tail and w.tail.n["name"] == n["name"] and "mark:Route 73" in w.flags
    w.tail.drop()
    w.drifted(0, False)
    assert "mark:won" not in w.stats and "mark:Route 73" in w.flags and not w.stats.get("drift:lost")


def test_a_beast_is_beaten_or_caught_and_a_parcel_is_handed_over():
    for how in ("won", "caught"):
        app, w = game(seed("beast"))
        n, caps = w.tail.n, w.caps
        foe = w.trainer_team(n)
        assert len(foe) == 1 and foe[0].level == 34 and n["wild"]
        meet(app, w)
        on(app, lambda: app.mode == "battle")
        assert w.tail is None and "dbound.drifter" not in sys.modules       # (its memory is free in the fight)
        w.beat_trainer(n, 0, how)
        app.q.clear()
        app.leave_battle("win" if how == "won" else how, n)
        app.run_q()
        on(app, lambda: app.mode == "world" and not app.q and app.page is None)
        assert w.caps == caps + 1000 and w.stats["mark:done"] == 1 and "mark:won" not in w.stats
    app, w = game(seed("parcel"))
    w.stats["mark:done"] = 4
    caps, bag = w.caps, dict(w.bag)
    meet(app, w)
    on(app, lambda: w.stats["mark:done"] == 5)
    on(app, lambda: app.mode == "world" and not app.q and app.page is None)
    assert w.caps == caps + 1000 and sum(w.bag.values()) == sum(bag.values()) + 1       # every fifth: something extra
    assert drifter.rank(w) == 1


def test_a_drifter_makes_room_for_the_mark_and_it_stays_on_its_map():
    app, w = game(seed("wanted"))
    w.flags.add("boss")
    w.stats["drift:next"] = 0
    assert w.tail.mark
    w.load_map("Route 41", 6, 12, "up")
    w.shadow()
    assert w.tail is None or not w.tail.mark
    w.shadow()
    assert w.tail and not w.tail.mark                   # the drifter who was due
    w.load_map("Route 73", 6, 12, "up")
    w.shadow()
    assert w.tail.mark and sum("drift" in n for n in w.npcs) == 1


def test_the_teams_are_close_fights_and_get_harder():
    w = World(9)
    w.party = [Mon("Barrowl", 40, w.rnd), Mon("Halorat", 40, w.rnd), Mon("Yowler", 39, w.rnd)]
    lv = []
    for done in (0, 25):
        w.stats["mark:done"] = done
        t = 0
        for _ in range(30):
            t += sum(m.level for m in drifter.build(w.party, w.rnd, drifter.EDGE - 2 - 2 * drifter.rank(w))) 
        lv.append(t)
    assert lv[1] > lv[0]


if __name__ == "__main__":
    n = 0
    for name, f in sorted(globals().items()):
        if name.startswith("test_"):
            f(); n += 1
    print("%d contract tests passed" % n)
