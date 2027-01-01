"""The puzzle maps behind the rarely seen places (v2.5): hidden doors, levers and gates, ice, their jobs; the box
at the Courier Office; word of what a boss takes; and weak wild ones that keep away."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "stubs"), os.path.join(HERE, "..", "tools")]
from harness import new_game, press, read_on, settle
import map_check as mc
from dbound import data, talk, world
from dbound.mon import Mon

MAPS = mc.read_maps(mc.MAPS_TXT)
DOORS = {"Lock Fourteen": "Towpath", "Switch Loft": "Pell's Place", "Lamp Cellar": "Orla's House", "Ice House": "Mess Hall",
         "Dug Way": "Stockade", "Deep Shelter": "Blockhouse", "Lost Platform": "The Cellar"}


def strong(level=60):
    app, vm = new_game()
    app.w.party = [Mon("Burrowl", level, app.w.rnd)]
    return app, app.w


def behind(w, place):
    """Stand in front of the hidden door of a place, facing it. -> its cell"""
    (x, y), = [p for p in MAPS[place]["locks"] if MAPS[place]["rows"][p[1]][p[0]] != "L"]
    to = MAPS[place]["warps"][x, y]
    bx, by, _ = MAPS[to[0]]["warps"][to[1], to[2] + 1][1:4]
    f = next(f for f, (dx, dy) in world.DIRS.items() if (bx + dx, by + dy) == (x, y))
    w.load_map(place, bx, by, f)
    return x, y


def test_each_hidden_door_is_a_wall_that_opens_at_a_push_and_stays_open():
    for room, place in DOORS.items():
        app, w = strong()
        x, y = behind(w, place)
        assert w.blocked(x, y) and w.tile(x, y) != "L", place
        ev = w.walk()
        assert ev and ev[0][0] == "text" and w.map == place and not w.blocked(x, y), (place, ev)
        w.walk()
        assert w.map == room, (place, w.map)
        w.walk()
        behind(w, place)
        w.walk()
        assert w.map == room, place


def test_a_hidden_door_with_a_condition_is_only_a_wall_until_it_holds():
    app, w = strong()
    x, y = behind(w, "Towpath")
    w.m = dict(w.m, locks={(x, y): [0, 0, 0, 0, "told", ["It moves."], "="]})
    assert w.walk() == [("bump",)] and w.blocked(x, y)
    w.flags.add("told")
    assert w.walk() == [("text", ["It moves."])] and not w.blocked(x, y)


def test_every_puzzle_can_be_solved_in_the_game_and_ends_at_the_door_out():
    for room, place in DOORS.items():
        app, w = strong()
        behind(w, place)
        w.walk()
        w.walk()
        m, start = MAPS[room], (w.px, w.py)
        door = next(p for p in m["warps"] if p != (start[0], start[1] + 1))
        was = mc.solve(m, start)
        keys = mc.solution(was, next(c for c in was if c[:2] == door))
        assert len(keys) >= 14, (room, len(keys))
        for k in keys:
            assert w.map == room, room
            if k == "a":
                assert w.interact() == [("sfx", "door")], room
            else:
                w.press(k)
                if w.item_at(*w.facing_xy()):
                    w.interact()
                    w.press(k)
        assert w.map == place, (room, w.map, w.px, w.py)


def test_levers_turn_gates_and_survive_a_save():
    app, w = strong()
    w.load_map("Lock Fourteen", 1, 6, "up")
    assert w.tile(5, 7) == "G" and w.tile(10, 3) == "h"
    w.interact()
    assert w.tile(5, 7) == "h" and w.tile(10, 3) == "G" and "sw:lock_b" in w.flags
    again = world.World.from_dict(w.to_dict())
    assert again.tile(5, 7) == "h" and again.tile(10, 3) == "G"
    w.interact()
    assert w.tile(5, 7) == "G" and "sw:lock_b" not in w.flags


def test_a_save_made_in_an_open_gate_loads_there():
    seen = 0
    for name, m in MAPS.items():
        for x, y in m.get("gates", {}):
            app, w = strong()
            w.load_map(name, x, y, "up")        # (the flags of its levers go into the save, so it is open then, too)
            again = world.World.from_dict(w.to_dict())
            assert (again.map, again.px, again.py, again.face) == (name, x, y, "up"), (name, x, y, again.map)
            seen += 1
    assert seen > 10, seen


def test_ice_carries_you_until_something_stops_you():
    app, w = strong()
    w.load_map("Ice House", 7, 9, "up")
    ev = w.press("up")
    assert ev[0][0] == "hop" and w.py == 1 and w.tile(7, 0) == "#", (w.px, w.py)


def test_the_six_corners_make_the_map():
    app, w = strong()
    for tid in ("box_lock", "board", "lamps", "chest", "wallnames", "logbook"):
        nodes, first = talk.parse(app_block(app, tid))
        tk = talk.Talk(nodes, first, w)
        while tk.step()[0] != "choose":
            pass
    assert w.stats["corners"] == 6 and "job:survey" in w.flags
    nodes, first = talk.parse(app_block(app, "bigmap"))
    tk = talk.Talk(nodes, first, w)
    while tk.step()[0] != "choose":
        pass
    tk.pick(0)
    assert tk.node == "fit"
    while tk.step()[0] != "choose":
        pass
    tk.pick(0)
    while tk.step()[0] != "end":
        pass
    assert "done:survey" in w.flags and "saw_north" in w.flags


def app_block(app, tid):
    from dbound.converse import TALK
    return TALK.block(app.vm.storage, tid)


def test_the_box_keeps_caps_through_a_blackout_and_a_save():
    app, w = strong()
    w.caps = 1234
    app.open_gamble("bank")
    p = app.k_gamble.__self__
    p.stake = 4
    press(app, "a")
    assert (w.caps, w.stats["bank"]) == (234, 1000)
    w.blackout()
    w = app.w = world.World.from_dict(w.to_dict())
    assert (w.caps, w.stats["bank"]) == (117, 1000)
    p.sel, p.stake = 1, 7
    press(app, "a")
    assert (w.caps, w.stats["bank"]) == (1117, 0)
    press(app, "a")
    assert w.caps == 1117 and p.msg == "There's nothing to move."
    press(app, "b")
    assert app.mode == "world" and "dbound.gamble" not in sys.modules


def test_every_terminal_has_the_box_and_it_opens():
    lists = {m["terminal"] for m in MAPS.values() if "terminal" in m}
    app, w = strong()
    for t in lists:
        assert any(e[0] == "bank" for e in talk.index(app_block(app, t), w)), t
    app.open_talk("bank")
    app.run_q()
    assert app.mode == "gamble"


def test_word_of_a_boss_comes_once_and_only_to_somebody_too_weak():
    app, w = strong(6)
    w.load_map("Route 41", 6, 1, "up")
    way = next(p for p, v in MAPS["Route 41"]["warps"].items() if v[0] == "Brush Creek")
    to = MAPS["Route 41"]["warps"][way]

    def come():
        w.load_map(*to[:4])
        return w.warned()
    (k, lines, who), = come()
    assert k == "text" and who[1] == "Boss Vex" and "level 13" in lines[1] and "Level 9" in lines[0]
    assert come() == []
    w.party[0].level = 7
    assert come() == []
    w.party[0].level = 8
    assert len(come()) == 1
    w.told = {}
    w.party[0].level = 13
    assert come() == []
    w.party[0].level = 6
    w.flags.add("beat:vex")
    assert come() == []


def test_every_boss_says_what_it_takes():
    for k, m in MAPS.items():
        for n in m["npcs"]:
            assert ("level" in n) == bool(n.get("boss")), (k, n["id"])


def test_weak_wild_ones_you_know_keep_away_from_a_strong_lead():
    app, w = strong(30)
    assert not w.timid("Glowrat", 5)            # (never caught: it may still come)
    w.own("Glowrat")
    assert w.timid("Glowrat", 20) and not w.timid("Glowrat", 21)
    w.party.insert(0, Mon("Yipper", 8, w.rnd))
    assert not w.timid("Glowrat", 5)
    w.party[0].hp = 0
    assert w.timid("Glowrat", 5)
    w.flags.add("job:boparts")
    assert not w.timid("Glowrat", 5)


def test_nothing_small_jumps_out_and_you_are_told_once():
    app, w = strong(60)
    w.stats["drift:next"] = 10 ** 6
    for sp in data.SPECIES:
        w.own(sp)
    w.load_map("Route 41", 6, 12, "up")
    w.m = dict(w.m, rate=255, npcs=[])
    w.npcs = []
    grass = [(x, y) for y, r in enumerate(w.rows) for x, c in enumerate(r) if c == "," and w.tile(x + 1, y) == ","]
    said = 0
    for _ in range(40):
        x, y = grass[0]
        w.px, w.py = x, y
        for e in w.press("right"):
            assert e[0] != "wild"
            said += e == ("text", world.TIMID)
    assert said == 1


if __name__ == "__main__":
    n = 0
    for k, f in sorted(globals().items()):
        if k.startswith("test_"):
            f(); n += 1
    print(n, "puzzle tests passed")
