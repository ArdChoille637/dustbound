"""The underground's rules (v1.5): critters that change, water in open desert, bad air, and the
three new rules of the ground."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "stubs"))
sys.path.insert(0, HERE)
from test_ground import again, app_on, on, pages_of
from test_storm import D8, fight, high
from dbound import data, world
from dbound.battle import Battle, RULES, PLAYER, ENEMY
from dbound.mon import Mon, exp_for

PAN = ["dry", "|" + "." * 40, "|.z" + "." * 38]


# ---------------------------------------------------------------- critters that change
def test_every_next_form_is_a_critter_of_the_same_kind_and_a_better_one():
    forms = [(sp, e[6]) for sp, e in data.SPECIES.items() if len(e) > 6]
    assert len(forms) == 9 and {sp for sp, _ in forms} >= set(data.STARTERS)
    for sp, (lv, new) in forms:
        a, b = data.SPECIES[sp], data.SPECIES[new]
        assert 16 <= lv <= 24 and new in data.DEX and a[0][0] in b[0], sp
        assert all(y >= x for x, y in zip(a[1], b[1])) and sum(b[1]) >= sum(a[1]) + 40, sp
        assert len(b) == 6, new                                 # one change each


def test_changing_keeps_the_critter_and_its_scars():
    m = Mon("Gilla", 19, dvs=D8)
    lv = data.SPECIES["Gilla"][6][0]
    assert m.next_form() is None or lv <= 19
    m = Mon("Gilla", lv, dvs=D8)
    m.hp -= 7
    moves = list(m.moves)
    m.evolve()
    assert m.species != "Gilla" and m.moves == moves and m.maxhp - m.hp == 7 and m.next_form() is None
    assert Mon.from_dict(m.to_dict()).to_dict() == m.to_dict()


def test_a_critter_changes_after_the_battle_that_brought_it_there_and_not_before():
    for start, changed in ((0, True), (-3, False), (4, True)):    # (4: it was past the level already)
        app, vm = app_on(["|....", "|...."], 0, 0)
        lv = data.SPECIES["Gilla"][6][0]
        m = app.w.party[0] = Mon("Gilla", lv - 1 + start, dvs=D8)
        m.exp = exp_for(m.level + 1) - 1 if start < 4 else exp_for(m.level)
        app.start_battle([Mon("Glowrat", 2, dvs=D8)], None)
        app.bt.e.mon.hp = 1
        app.run_q()
        said = pages_of(app)
        app.act(app.bt.fight(0))
        said += pages_of(app)
        assert m.level == lv + start - (start == 4) and (m.species != "Gilla") == changed
        assert ("own:" + m.species) in app.w.flags and app.mode == "world"
        assert any("is changing" in p for p in said) == changed


# ---------------------------------------------------------------- water in open desert
def walk(w, n):
    out = []
    for i in range(n):
        out += w.press("right" if w.px < 38 and (w.face == "right" or w.px == 0) else "left" if w.px else "right")
    return [e[1] for e in out if e[0] == "text"]


def test_water_runs_down_in_open_desert_and_shade_fills_it_up():
    w = on(PAN, 0, 0, "right")
    assert w.water() == 100 and walk(w, world.WATER - 16) == []
    assert walk(w, 1) == [world.WATER_LOW] and 0 < w.water() <= 25
    hp = w.party[0].hp
    assert walk(w, 14) == [] and w.party[0].hp == hp
    assert walk(w, 1) == [world.WATER_OUT] and w.party[0].hp < hp and w.water() == 0
    walk(w, 400)
    assert w.party[0].hp == 1                               # it wears them down and never kills
    assert again(w).water() == 0                            # and a save doesn't fill it up
    w.camp()
    assert w.water() == 100 and w.party[0].hp == w.party[0].maxhp


def test_a_canteen_makes_it_last_three_times_as_long():
    w = on(PAN, 0, 0, "right")
    w.bag["Canteen"] = 1
    walk(w, world.WATER * 3 - 1)
    assert w.water() >= 0 and "thirst" not in w.stats
    walk(w, 1)
    assert w.stats["thirst"] == 1


def test_water_is_nobodys_business_on_other_maps():
    w = on(PAN, 0, 0, "right")
    walk(w, 30)
    w.load_map("Dry Wells", 7, 9, "up")
    assert w.water() is None and "water" not in w.stats


# ---------------------------------------------------------------- bad air
GAS = ["gas !fan", "|......", "|..g...", "|......"]


def test_your_critter_knows_bad_air_before_you_do():
    w = on(GAS, 0, 1, "right")
    ev = w.press("right")
    assert ev[0] == ("moved",) and ev[-1] == ("text", ["Gilla stops dead", "and won't go on."])
    hp = w.party[0].hp
    assert w.press("right") == [("gas",)] and (w.px, w.py) == (1, 1) and w.party[0].hp < hp
    assert w.stats["gas:in"] == 1
    assert not [e for e in w.press("up") if e[0] == "text"]
    w.flags.add("fan")
    w.press("down")
    assert w.press("right") == [("moved",)] and (w.px, w.py) == (2, 1)      # aired out: a floor


def test_a_fainted_critter_smells_nothing():
    w = on(GAS, 0, 1, "right")
    w.party.append(Mon("Yipper", 9, dvs=D8))
    w.party[0].hp = 0
    assert w.press("right")[-1] == ("text", ["Yipper stops dead", "and won't go on."])


def test_the_screen_says_bad_air():
    app, vm = app_on(GAS, 1, 1, "right")
    app.world_events(app.w.press("right"))
    assert "Bad air! Your head / swims. You back out." in pages_of(app)


# ---------------------------------------------------------------- the ground's rules
def test_in_blowing_sand_the_slower_one_strikes_first():
    for rule, first in ((None, "Yipper"), ("sand", "Foe Plodshell")):
        b = Battle([Mon("Yipper", 30, dvs=D8)], [Mon("Plodshell", 30, dvs=D8)], high,
                   trainer={"id": "t", "name": "T"}, bag={}, rule=rule)
        for m in (b.p.mon, b.e.mon):
            m.hp = m.maxhp = 900
        assert b.fight(0)[0][1].startswith(first), rule


def test_an_aftershock_comes_every_third_turn_and_bracing_beats_it():
    for brace in (False, True):
        b = fight("quake", me=("Gilla", 30), foe=("Plodshell", 30))
        for m in (b.p.mon, b.e.mon):
            m.hp = m.maxhp = 800
        b.e.mon.moves[0] = "Hackles"
        b.enemy_move = lambda: "Hackles"
        said = []
        for turn in range(3):
            b.p.mon.moves[0] = "Hide Up" if brace and turn == 2 else "Tailsweep"
            hp = b.p.mon.hp
            said.append([e[1] for e in b.fight(0) if e[0] == "text"])
        assert "The ground groans..." in said[1] and "Aftershock!" in said[2]
        assert ("Gilla braced for it." in said[2]) == brace
        assert (hp - b.p.mon.hp >= 100) != brace


def test_the_ground_groans_even_when_yours_just_went_down():
    b = fight("quake")
    b.turns, b.need_switch = 1, True
    ev = []
    b.arena(ev)
    assert ("text", "The ground groans...") in ev


def test_an_aftershock_knocks_nobody_out():
    b = fight("quake")
    b.turns = 2
    b.p.mon.hp = 1
    b.arena([])
    assert b.p.mon.hp == 1 and not b.p.mon.fainted


def test_under_a_loose_roof_grit_hits_half_as_hard_again_for_both():
    for s in (PLAYER, ENEMY):
        got = []
        for rule in (None, "cavein"):
            b = fight(rule, me=("Hornback", 30), foe=("Hornback", 30))
            me, foe = b.side(s), b.side(1 - s)
            got.append((b.damage(me.mon, me, foe.mon, foe, data.GRIT, 70, False)[0], b.estimate(s, "Rockfall")))
            other = b.damage(me.mon, me, foe.mon, foe, data.FERAL, 70, False)[0]
            assert other == fight(None, me=("Hornback", 30), foe=("Hornback", 30)).damage(
                me.mon, me, foe.mon, foe, data.FERAL, 70, False)[0]
        assert all(140 <= y * 100 // x <= 155 for x, y in zip(*got)), got


def test_the_new_rules_can_be_said():
    from dbound.ui import pages
    for r in ("sand", "quake", "cavein"):
        assert all(len(ln) <= 24 for p in pages(RULES[r]) for ln in p)


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_") and getattr(f, "__module__", "") == __name__:
            f(); n += 1
    print(n, "underground tests passed")
