"""People with their own hours (v2.1): where they are, how they stroll, and how they take you."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "apps"))
from dbound import data, talk, world
from dbound.book import FileCard
from dbound.world import World, HOUR_STEPS

world.mount(FileCard())
MAPS = world.all_maps()


def at(name, x, y, hour=0, flags=(), karma=0):
    w = World(1)
    w.steps, w.karma = hour * HOUR_STEPS, karma
    w.flags.update(flags)
    w.load_map(name, x, y, "up")
    return w


def who(w, nid):
    return next((n for n in w.npcs if n["id"] == nid), None)


def test_the_day_goes_round_and_conditions_can_read_it():
    w = World(1)
    seen = []
    for k in range(5):
        w.steps = k * HOUR_STEPS
        seen.append(w.hour())
    assert seen == [0, 1, 2, 3, 0]
    w.steps = 2 * HOUR_STEPS
    assert talk.test(w, "hour=2") and talk.test(w, "hour=1|hour=2") and not talk.test(w, "hour=3")


def test_people_stand_somewhere_else_at_another_hour_and_mornings_are_as_ever():
    pip = who(at("Peebles", 7, 9), "pip")
    assert (pip["x"], pip["y"]) == (13, 6)
    pip = who(at("Peebles", 7, 9, 1), "pip")
    assert (pip["x"], pip["y"]) == (9, 9)
    pip = who(at("Peebles", 9, 9, 1), "pip")        # you are standing on her noon spot
    assert (pip["x"], pip["y"]) == (13, 6)


def test_a_hauler_is_in_one_place_at_a_time():
    for h in range(4):
        town = who(at("Peebles", 7, 9, h, ("boss",)), "hale2")
        road = who(at("Route 41", 6, 21, h, ("boss",)), "hale3")
        assert (town is None) != (road is None), h


def test_every_hour_of_every_map_loads_with_nobody_on_top_of_anybody():
    flags = [(), ("boss", "beat:vex", "beat:volta", "beat:quill", "beat:sura", "beat:dell", "beat:ash", "beat:rook",
                  "beat:cinder", "done:raise", "pip_helped")]
    for name, m in MAPS.items():
        if not any("at" in n or "roam" in n for n in m["npcs"]):
            continue
        for f in flags:
            for h in range(4):
                w = at(name, *next(iter(m["warps"])), hour=h, flags=f)
                spots = [(n["x"], n["y"]) for n in w.npcs]
                assert len(spots) == len(set(spots)), (name, h)


def test_strollers_move_but_stay_near_home_and_off_the_doors():
    w = at("Lastgreen", 1, 12)
    n, seen = who(w, "juniper"), set()
    for _ in range(600):
        w.steps += 1
        w.stroll()
        seen.add((n["x"], n["y"]))
        assert abs(n["x"] - 8) + abs(n["y"] - 4) <= n["roam"] and (n["x"], n["y"]) not in w.m["warps"]
    assert len(seen) >= 4, seen


def test_come_close_and_they_turn_to_you_or_away():
    for karma, face in ((0, "left"), (-6, "right")):
        w = at("Lastgreen", 7, 4, karma=karma)
        n = who(w, "juniper")
        n["face"] = "up"
        w.steps += 1
        w.stroll()
        assert n["face"] == face and (n["x"], n["y"]) == (8, 4)


def test_a_stroller_never_blocks_the_way():
    w = at("Lastgreen", 7, 4)
    assert w.press("right") == [("turn",)] and w.press("right") == [("bump",)]     # face to face: A talks
    assert w.interact()[0][0] == "text"
    w.press("right")
    assert (w.px, w.py) == (8, 4) and (who(w, "juniper")["x"], who(w, "juniper")["y"]) == (7, 4)


def test_a_save_made_where_somebody_strolls_loads():
    w = at("Lastgreen", 8, 5)
    w.give_starter("Burrowl")
    w.px, w.py = 8, 4
    again = World.from_dict(w.to_dict())
    assert (again.px, again.py) == (8, 4) and again.npc_at(8, 4) is None


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); n += 1
    print(n, "life tests passed")
