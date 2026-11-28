import os, sys, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "apps"))
from dbound import data
from dbound.world import World, HEAL_SPOT


def walk(w, d, n=1):
    ev = []
    for _ in range(n):
        e = w.press(d)
        if e == [("turn",)]:
            e = w.press(d)
        ev += e
    return ev


def test_press_turns_and_steps():
    w = World()
    assert w.face == "up"
    w.press("left")                              # one press turns AND steps
    assert (w.px, w.py, w.face) == (6, 9, "left")
    w.px, w.py, w.face = 1, 9, "up"              # (0,9) is a cactus
    assert w.press("left") == [("turn",)]        # turning toward a wall: just face it, no bump
    assert (w.px, w.py, w.face) == (1, 9, "left")
    assert w.press("left") == [("bump",)]


def test_dex_seen_and_caught():
    w = World()
    assert w.dex_state("Glowrat") == 0
    w.see("Glowrat")
    assert w.dex_state("Glowrat") == 1
    w.give_starter("Gilla")
    w.add_caught(w.make_wild("Glowrat", 3))
    assert w.dex_state("Glowrat") == 2 and w.dex_state("Gilla") == 2


def test_gate_blocks_without_starter():
    w = World()
    ev = walk(w, "up", 9)
    assert w.map == "Dry Wells" and any(e[0] == "text" and "Doc" in e[1][0] for e in ev)


def test_clinic_starter_heal_and_exit():
    w = World()
    w.px, w.py = 4, 5
    ev = walk(w, "up")
    assert w.map == "Clinic" and (w.px, w.py) == (4, 5)
    walk(w, "up", 2)                    # to (4,3) facing the counter
    assert (w.px, w.py) == (4, 3)
    assert w.interact() == [("starter",)]
    w.give_starter("Gilla")
    assert w.party[0].species == "Gilla" and w.bag["Snare"] == 5
    w.party[0].hp = 1
    assert w.interact() == [("heal",)]
    w.heal_all()
    assert w.party[0].hp == w.party[0].maxhp
    walk(w, "down", 3)
    assert w.map == "Dry Wells" and (w.px, w.py) == (4, 5)


def test_route_connection_and_back():
    w = World()
    w.give_starter("Tinker")
    w.px, w.py = 7, 1
    walk(w, "up")
    assert w.map == "Route 1" and (w.px, w.py) == (6, 22)
    w.face = "down"
    w.walk()
    assert w.map == "Dry Wells" and (w.px, w.py) == (7, 1)


def test_encounters_happen_in_scrub_only():
    w = World(seed=11)
    w.give_starter("Burrowl")
    w.load_map("Route 1", 2, 1, "down")
    wild = 0
    for i in range(200):
        w.px, w.py, w.face = 2, 1, "down"     # (2,2) is scrub
        ev = w.walk()
        wild += any(e[0] == "wild" for e in ev)
    assert 5 < wild < 60                     # ~26/256 per step
    w.px, w.py, w.face = 4, 3, "right"       # sand
    for _ in range(50):
        w.px, w.py = 4, 3
        assert not any(e[0] == "wild" for e in w.walk())


def test_trainer_spots_and_approaches():
    w = World()
    w.give_starter("Gilla")
    w.load_map("Route 1", 3, 12, "down")
    ev = walk(w, "down")                      # (3,13) is in Sal's line (8,13) facing left, sight 3? no: 8-3=5
    assert not any(e[0] == "trainer" for e in ev)
    w.load_map("Route 1", 5, 12, "down")
    ev = walk(w, "down")                      # (5,13): 3 tiles left of Sal
    t = [e for e in ev if e[0] == "trainer"]
    assert t and t[0][1]["id"] == "sal" and (t[0][1]["x"], t[0][1]["y"]) == (6, 13) and w.face == "right"
    w.beat_trainer(t[0][1], 100)
    w.load_map("Route 1", 5, 12, "down")
    assert not any(e[0] == "trainer" for e in walk(w, "down"))


def test_item_pickup_once_and_sign():
    w = World()
    w.load_map("Route 1", 1, 9, "down")
    assert w.blocked(1, 10)
    ev = w.interact()
    assert ("sfx", "item") in ev and w.bag["Snare"] == 1
    assert w.interact() == [] and not w.blocked(1, 10)
    w.load_map("Route 1", 8, 20, "down")
    assert w.interact()[0][1][0] == "ROUTE 1"


def test_shop_and_blackout():
    w = World()
    assert w.buy("Snare", 2) and w.caps == data.START_CAPS - 200 and w.bag["Snare"] == 2
    assert not w.buy("Super Stim", 99)
    w.give_starter("Gilla")
    w.party[0].hp = 0
    w.blackout()
    assert w.caps == (data.START_CAPS - 200) // 2 and w.map == HEAL_SPOT[0] and w.party[0].hp > 0


def test_counter_talk_reaches_clerk():
    w = World()
    w.load_map("Trading Post", 4, 3, "up")
    assert w.interact() == [("shop",)]


def test_save_roundtrip_json():
    w = World(seed=5)
    w.give_starter("Burrowl")
    w.caps = 777
    w.flags.add("beat:sal")
    w.load_map("Route 1", 3, 3, "left")
    d = json.loads(json.dumps(w.to_dict()))
    v = World.from_dict(d)
    assert (v.map, v.px, v.py, v.face, v.caps) == ("Route 1", 3, 3, "left", 777)
    assert v.party[0].species == "Burrowl" and "beat:sal" in v.flags


def test_poison_walk_damage_stops_at_1():
    w = World()
    w.give_starter("Gilla")
    m = w.party[0]
    m.status, m.hp = "poison", 3
    for _ in range(40):
        w.steps += 1
        w.poison_steps()
    assert m.hp == 1 and m.status is None


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); n += 1
    print(n, "world tests passed")
