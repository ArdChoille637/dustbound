"""Drifters (v2.4, dbound/drifter.py): who picks up your trail, the team they build, the fight and the purse."""
import json, os, random, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "stubs"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
from harness import new_game, press, settle as calm
import balance_sim as sim
from dbound import data, drifter
from dbound.battle import Battle
from dbound.mon import Mon
from dbound.world import World, DIRS


def road(**stats):
    """A courier on Route 73, past Vex, with a party of two and a drifter due."""
    w = World(5)
    w.party = [Mon("Barrowl", 24, w.rnd), Mon("Halorat", 22, w.rnd)]
    w.flags.update(("boss", "beat:vex", "starter"))
    w.stats.update(dict({"drift:next": 0}, **stats))
    w.load_map("Route 73", 6, 12, "up")
    w.m = dict(w.m, wild=[], rate=1)
    w.npcs = [n for n in w.npcs if "team" not in n]
    w.rnd = lambda n: n - 1                     # (no wild fights in between)
    w.rnd.s = 77
    return w


def pace(w, steps, stop=True):
    """Up and down the road. -> the events of every step"""
    out, d = [], "up"
    for _ in range(steps):
        ev = w.press(d)
        if w.py in (3, 19) or any(e[0] in ("bump", "turn") for e in ev):
            d = {"up": "down", "down": "up"}[d]
        out += ev
        if stop and any(e[0] == "trainer" for e in ev):
            break
    return out


def team(*ms):
    return lambda rnd: [Mon(s, lv, rnd) for s, lv in ms]


PARTIES = (team(("Gilla", 14), ("Glowrat", 11), ("Yipper", 12)),
           team(("Burrowl", 16)),
           team(("Barrowl", 25), ("Halorat", 24), ("Scaldtail", 22), ("Cragback", 23), ("Tincrab", 21)),
           team(("Halorat", 50), ("Yowler", 28), ("Flyblow", 12), ("Gilla", 14), ("Yipper", 13), ("Scorpling", 15)),
           team(("Halorat", 56), ("Yowler", 55), ("Tinsmith", 52), ("Beadback", 50), ("Cragback", 51), ("Blightfly", 54)))


def test_nobody_follows_before_vex_is_beaten_or_under_a_roof():
    w = road()
    w.flags.discard("boss")
    pace(w, 60)
    assert w.tail is None and "drift:seed" not in w.stats
    w = road()
    w.load_map("Hillsboro", 6, 9, "up")
    pace(w, 20)
    assert w.tail is None


def test_an_old_save_gets_a_while_of_peace_first():
    w = road()
    del w.stats["drift:next"]
    at = w.steps
    pace(w, 1)
    assert w.stats["drift:next"] >= at + 150 and w.tail is None


def test_they_follow_stop_and_step_out_in_the_end():
    w = road()
    ev = pace(w, 400)
    assert ("text", drifter.SEEN) in ev and ev[-1][0] == "trainer"
    n = ev[-1][1]
    assert abs(n["x"] - w.px) + abs(n["y"] - w.py) == 1
    assert DIRS[w.face] == (n["x"] - w.px, n["y"] - w.py)       # face to face
    assert 25 <= w.steps <= 200


def test_the_same_one_is_back_after_a_town_and_after_a_load():
    w = road()
    pace(w, 12)
    who, left = w.tail.n["name"], w.stats["drift:left"]
    w.load_map("Hillsboro", 6, 9, "up")
    assert w.tail is None and "dbound.drifter" not in sys.modules
    d = json.loads(json.dumps(dict(w.to_dict(), seed=1)))
    v = World.from_dict(d)
    v.load_map("Route 73", 6, 12, "up")
    pace(v, 3)
    assert v.tail.n["name"] == who and v.stats["drift:left"] <= left
    sys.modules["dbound.drifter"] = drifter


def test_the_team_suits_the_party_at_that_moment():
    rnd = random.Random(4).randrange
    for make in PARTIES:
        p = make(rnd)
        foes = drifter.build(p, rnd)
        assert len(p) <= len(foes) <= 6 and len({m.species for m in foes}) == len(foes)
        assert foes[-1].level == max(m.level for m in foes)
        assert not any(m.species in drifter.RARE for m in foes)
        for m in foes:
            e = data.SPECIES[m.species]
            assert len(e) < 7 or m.level < e[6][0], m.species
    hale, hurt = [PARTIES[4](rnd) for _ in range(2)]
    for m in hurt[1:]:
        m.hp = 0
    assert len(drifter.build(hurt, rnd)) <= 2
    same = lambda p: sum(drifter.build(p, rnd)[-1].level for _ in range(30))
    for m in hale:
        m.hp //= 3
    assert same(hale) < same(PARTIES[4](rnd))


def test_a_drifter_is_tough_and_doable_for_every_kind_of_party():
    """The plain player of balance_sim (no items, no status moves) wins 4 to 7 of 10, whatever it travels with."""
    for i, make in enumerate(PARTIES):
        r = random.Random(i + 1)
        rnd, won, n = r.randrange, 0, 300
        for _ in range(n):
            p = make(rnd)
            foes = drifter.build(p, rnd)
            p.sort(key=lambda m: -m.level)
            bt = Battle(p, foes, rnd, trainer={"id": "drifter", "name": "X", "look": "drifter"}, bag={})
            bt.start()
            for _ in range(400):
                if bt.result:
                    break
                bt.switch(sim.replacement(bt)) if bt.need_switch else bt.fight(sim.best_move(bt), 0)
            won += bt.result == "win"
        assert .35 <= won / n <= .75, (i, won / n)


def met(caps=4000, easy=True):
    app, vm = new_game()
    w = app.w
    v = road()
    w.party, w.caps, w.easy = v.party, caps, easy
    w.flags.update(v.flags)
    w.stats["drift:next"] = 0
    w.load_map("Route 73", 6, 12, "up")
    w.npcs = []
    w.shadow()
    w.tail.place()
    app.world_events([("trainer", w.tail.n)], talk=True)
    calm(app)
    for _ in range(20):
        if app.mode == "yesno":
            return app, w
        press(app, "a")
        calm(app)
    raise AssertionError(app.mode)


def test_the_purse_matches_what_you_could_lose():
    for caps in (0, 4000, 10 ** 6):
        app, w = met(caps)
        n = w.tail.n
        assert drifter.PURSE[0] <= n["reward"] <= drifter.PURSE[1]
    app, w = met(5000)
    top = app.yn[2].__closure__ and max(m.level for c in app.yn[2].__closure__ if type(c.cell_contents) is list
                                        for m in c.cell_contents)
    assert 5000 // 2 - top < w.tail.n["reward"] * top <= 2500


def test_no_means_no_for_a_while():
    app, w = met()
    press(app, "down", "a")
    calm(app)
    for _ in range(6):
        press(app, "a")
        calm(app)
    assert app.mode == "world" and w.tail is None and w.caps == 4000
    assert w.stats["drift:next"] >= w.steps + drifter.LATER and "drift:seed" not in w.stats
    assert not [n for n in w.npcs if n["id"] == "drifter"]


def test_a_won_fight_pays_the_purse_once_and_leaves_no_trace_in_the_flags():
    app, w = met()
    flags = set(w.flags)
    press(app, "a")
    calm(app)
    assert app.bt is not None and app.bt.trainer["id"] == "drifter"
    for _ in range(400):
        if app.bt is None and app.mode == "world" and not app.q and app.page is None:
            break
        press(app, "a")
        calm(app)
    assert w.stats.get("drift:won") == 1 and w.caps > 4000 + 79 * 10 and w.tail is None
    assert not [f for f in set(w.flags) - flags if "drifter" in f]
    assert "dbound.drifter" not in sys.modules


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); n += 1
    print(n, "drifter tests passed")
