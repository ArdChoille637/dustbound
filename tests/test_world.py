import os, sys, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "apps"))
from dbound import data, talk, world
from dbound.battle import Battle
from dbound.book import FileCard
from dbound.world import World, HEAL_SPOT, PARTY_MAX, BOX_MAX

CARD = FileCard(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "apps"))
world.mount(CARD)               # the maps come from apps/dbound/maps.txt, as on the device's card
MAPS = world.all_maps()         # every map at once: only tests and tools do that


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
    assert w.map == "Peebles" and any(e[0] == "text" and "Doc" in e[1][0] for e in ev)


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
    assert w.interact() == [("heal", w.npc_at(4, 1))]
    w.heal_all()
    assert w.party[0].hp == w.party[0].maxhp
    walk(w, "down", 3)
    assert w.map == "Peebles" and (w.px, w.py) == (4, 5)


def test_route_connection_and_back():
    w = World()
    w.give_starter("Tinker")
    w.px, w.py = 7, 1
    walk(w, "up")
    assert w.map == "Route 41" and (w.px, w.py) == (6, 22)
    w.face = "down"
    w.walk()
    assert w.map == "Peebles" and (w.px, w.py) == (7, 1)


def test_encounters_happen_in_scrub_only():
    w = World(seed=11)
    w.give_starter("Burrowl")
    w.load_map("Route 41", 2, 1, "down")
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
    w.load_map("Route 41", 3, 12, "down")
    ev = walk(w, "down")                      # (3,13) is in Sal's line (8,13) facing left, sight 3? no: 8-3=5
    assert not any(e[0] == "trainer" for e in ev)
    w.load_map("Route 41", 5, 12, "down")
    ev = walk(w, "down")                      # (5,13): 3 tiles left of Sal
    t = [e for e in ev if e[0] == "trainer"]
    assert t and t[0][1]["id"] == "sal" and (t[0][1]["x"], t[0][1]["y"]) == (6, 13) and w.face == "right"
    w.beat_trainer(t[0][1], 100)
    w.load_map("Route 41", 5, 12, "down")
    assert not any(e[0] == "trainer" for e in walk(w, "down"))


def test_item_pickup_once_and_sign():
    w = World()
    w.load_map("Route 41", 1, 9, "down")
    assert w.blocked(1, 10)
    ev = w.interact()
    assert ("sfx", "item") in ev and w.bag["Snare"] == 1
    assert w.interact() == [] and not w.blocked(1, 10)
    w.load_map("Route 41", 8, 20, "down")
    assert w.interact()[0][1][0] == "ROUTE 41"


def test_clinic_heals_the_box_too():
    w = World()
    w.give_starter("Gilla")
    for sp in ("Glowrat", "Yipper", "Rattler"):
        w.storage.append(w.make_wild(sp, 5))
    hurt, sick, tired = w.storage
    hurt.hp = 0
    sick.status, sick.sleep = "sleep", 3
    tired.pp[0] = 0
    w.party[0].hp = 1
    assert w.heal_all() == 3
    for m in w.party + w.storage:
        assert m.hp == m.maxhp and m.status is None and m.sleep == 0
        assert m.pp == [data.MOVES[x][3] for x in m.moves]
    assert w.heal_all() == 0                    # nothing left to do in the box
    w.storage[0].hp = 1
    w.party[0].hp = 0
    w.blackout()                                # waking up in the clinic heals the box too
    assert w.storage[0].hp == w.storage[0].maxhp and w.party[0].hp == w.party[0].maxhp


def test_a_gated_warp_needs_its_flag():
    w = World()
    w.give_starter("Gilla")
    warps = w.m["warps"]                # (the map the game holds: put back below)
    old = dict(warps)
    warps[(7, 0)] = ["Route 41", 6, 22, "up", "beat:vex", ["The road is shut."]]
    try:
        w.px, w.py, w.face = 7, 1, "up"
        assert w.press("up") == [("text", ["The road is shut."])]
        assert (w.map, w.px, w.py) == ("Peebles", 7, 1)
        w.flags.add("beat:vex")
        assert w.press("up")[-1] == ("warp", "Route 41") and (w.map, w.px, w.py) == ("Route 41", 6, 22)
    finally:
        warps.clear()
        warps.update(old)


def test_a_blackout_wakes_you_at_the_last_clinic():
    w = World()
    w.give_starter("Gilla")
    assert w.heal == HEAL_SPOT
    w.load_map("Trading Post", 4, 3, "up")       # (standing in for a second town's clinic)
    w.rest_here()
    assert w.heal == ("Trading Post", 4, 3, "up")
    w.load_map("Route 41", 6, 20, "up")
    w.party[0].hp = 0
    w.blackout()
    assert (w.map, w.px, w.py, w.face) == w.heal and w.party[0].hp == w.party[0].maxhp
    d = json.loads(json.dumps(w.to_dict()))
    assert d["heal"] == ["Trading Post", 4, 3, "up"] and World.from_dict(d).heal == w.heal
    for bad in (["Nowhere", 1, 1, "up"], ["Clinic", 0, 0, "up"], ["Clinic", 4, 3, "sideways"], "junk"):
        d["heal"] = bad                         # a clinic that changed under the save: Peebles'
        assert World.from_dict(d).heal == HEAL_SPOT, bad
    del d["heal"]                               # saves from before v1.2
    assert World.from_dict(d).heal == HEAL_SPOT


def test_beating_a_trainer_sets_its_own_flag():
    w = World()
    vex = next(n for n in MAPS["Brush Creek"]["npcs"] if n["id"] == "vex")
    sal = next(n for n in MAPS["Route 41"]["npcs"] if n["id"] == "sal")
    w.beat_trainer(sal, 0)
    assert "boss" not in w.flags and w.wild_table is not None
    w.beat_trainer(vex, 0)
    assert {"beat:vex", "boss"} <= set(w.flags)      # "boss" still means Vex is beaten (old saves)
    w.load_map("Brush Creek", 5, 6, "up")
    assert w.wild_table() == MAPS["Brush Creek"]["wild_post"]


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
    assert w.interact() == [("shop", w.npc_at(4, 1))]


def test_save_roundtrip_json():
    w = World(seed=5)
    w.give_starter("Burrowl")
    w.caps = 777
    w.flags.add("beat:sal")
    w.load_map("Route 41", 3, 3, "left")
    d = json.loads(json.dumps(w.to_dict()))
    v = World.from_dict(d)
    assert (v.map, v.px, v.py, v.face, v.caps) == ("Route 41", 3, 3, "left", 777)
    assert v.party[0].species == "Burrowl" and "beat:sal" in v.flags


def full_party(w):
    while len(w.party) < PARTY_MAX:
        w.add_caught(w.make_wild("Glowrat", 3))


def test_seventh_catch_goes_to_the_box():
    w = World(seed=3)
    w.give_starter("Gilla")
    for _ in range(5):
        assert w.add_caught(w.make_wild("Glowrat", 3)) == "party"
    assert w.add_caught(w.make_wild("Yipper", 4)) == "storage"
    assert len(w.party) == PARTY_MAX and [m.species for m in w.storage] == ["Yipper"]
    assert w.dex_state("Yipper") == 2


def test_box_deposit_withdraw_release():
    w = World(seed=3)
    w.give_starter("Gilla")
    assert w.deposit(0) == "last"                   # the only critter stays
    w.add_caught(w.make_wild("Glowrat", 3))
    w.party[1].hp = 0
    assert w.deposit(0) == "last"                   # the one left couldn't fight
    w.party[1].hp = 1
    assert w.deposit(0) is None
    assert [m.species for m in w.party] == ["Glowrat"] and [m.species for m in w.storage] == ["Gilla"]
    assert w.withdraw(0) is None
    assert [m.species for m in w.party] == ["Glowrat", "Gilla"] and not w.storage
    full_party(w)
    w.add_caught(w.make_wild("Rattler", 5))
    assert w.withdraw(0) == "party"                 # full party: store one first
    assert w.release(0).species == "Rattler" and not w.storage and w.stats["released"] == 1


def test_box_capacity():
    w = World(seed=3)
    w.give_starter("Gilla")
    full_party(w)
    assert w.room()
    for _ in range(BOX_MAX):
        w.add_caught(w.make_wild("Yipper", 3))
    assert not w.room() and w.deposit(1) == "full"


def test_box_and_counters_survive_a_save():
    w = World(seed=8)
    w.give_starter("Tinker")
    full_party(w)
    w.add_caught(w.make_wild("Yipper", 6))
    w.storage[0].hp = 4
    w.count("wild", 3)
    w.count("use:Snare")
    w.play_ms = 61500
    v = World.from_dict(json.loads(json.dumps(w.to_dict())))
    assert [(m.species, m.level, m.hp) for m in v.storage] == [("Yipper", 6, 4)]
    assert v.stats == {"wild": 3, "use:Snare": 1} and v.play_ms == 61000


def test_terminal_in_the_clinic():
    w = World()
    w.load_map("Clinic", 8, 2, "up")
    assert w.blocked(8, 1) and w.interact() == [("box",)]
    w.face = "left"
    assert w.interact() == []


def test_battle_counts_items_used():
    w = World(seed=5)
    w.give_starter("Gilla")
    w.party[0].hp = 3
    w.bag["Antidote"] = 1
    bt = Battle(w.party, [w.make_wild("Glowrat", 3)], w.rnd, bag=w.bag)
    bt.start()
    bt.use_item("Stim")
    bt.use_item("Antidote")                         # not poisoned: no effect, not used up
    bt.use_item("Snare")
    assert bt.used == {"Stim": 1, "Snare": 1}
    assert (w.bag["Stim"], w.bag["Snare"], w.bag["Antidote"]) == (1, 4, 1)


def test_poison_walk_damage_stops_at_1():
    w = World()
    w.give_starter("Gilla")
    m = w.party[0]
    m.status, m.hp = "poison", 3
    for _ in range(40):
        w.steps += 1
        w.poison_steps()
    assert m.hp == 1 and m.status is None


def test_selling_pays_half_price():
    w = World()
    w.bag = {"Super Stim": 3, "Snare": 1}
    c = w.caps
    assert w.sell("Super Stim", 2) and w.caps == c + 2 * data.ITEMS["Super Stim"][0] // 2
    assert w.bag["Super Stim"] == 1 and w.stats["sold"] == 2
    assert not w.sell("Snare", 2) and not w.sell("Stim") and not w.sell("Snare", 0)
    assert w.bag["Snare"] == 1


def test_wild_win_pays_caps():
    from dbound.mon import Mon
    p = Mon("Hornback", 20, dvs=(8,) * 5)
    b = Battle([p], [Mon("Glowrat", 4, dvs=(8,) * 5)], World().rnd)
    for _ in range(20):
        ev = b.fight(0)
        if b.result:
            break
    assert b.result == "win" and b.caps_won == data.WILD_CAPS * 4
    assert any(e[0] == "text" and "caps" in e[1] for e in ev)


def test_after_the_boss_clawmaw_roams_the_flats():
    w = World(seed=5)
    w.load_map("Brush Creek", 5, 8, "up")
    assert "Clawmaw" not in {w.pick_wild()[0] for _ in range(400)}
    w.flags.add("boss")
    seen = {w.pick_wild()[0] for _ in range(400)}
    assert "Clawmaw" in seen
    assert sum(x for x, _, _ in MAPS["Brush Creek"]["wild_post"]) == 100


def test_doc_gives_the_other_starters_after_the_boss():
    w = World(seed=5)
    w.give_starter("Burrowl")
    assert w.doc_gift() is None                  # not before the boss
    w.flags.add("boss")
    got = []
    while w.doc_gift():
        sp = w.doc_gift()
        got.append(sp)
        w.own(sp)
    assert got == ["Gilla", "Tinker"]


def test_every_dex_entry_can_be_obtained():
    """1.5: wild (before or after the boss), the starter you pick, or Doc's gifts."""
    wild = {sp for m in MAPS.values() for t in (m["wild"], m.get("wild_post", ())) for _, sp, _ in t}
    wild |= {e[0] for m in MAPS.values() for n in m["npcs"] if "wild" in n for e in n.get("team2", n["team"])}
    have = wild | set(data.STARTERS)                        # (Old Brine can be snared once it is back)
    have |= {data.SPECIES[sp][6][1] for sp in have if len(data.SPECIES[sp]) > 6}            # (1.5: next forms)
    assert set(data.DEX) <= have, set(data.DEX) - have


# ---- Drop A content rules (Route 73, Hillsboro, Mayor Volta)
def strings(o):
    if isinstance(o, str):
        yield o
    elif isinstance(o, dict):
        for k, v in o.items():
            yield from strings(k)
            yield from strings(v)
    elif isinstance(o, (list, tuple)):
        for v in o:
            yield from strings(v)


def test_drop_a_text_and_names_follow_the_rules():
    for name in ("MOVES", "SPECIES", "ITEMS", "DEX", "BAG", "TILES"):
        assert all(s.isascii() for s in strings(getattr(data, name))), name
    assert all(s.isascii() for s in strings(MAPS))
    for mname, m in MAPS.items():
        lines = [s for n in m["npcs"] for k in ("before", "after", "talk") for s in n.get(k, ())]
        lines += [s for t in m["signs"].values() for s in t]
        lines += [s for wp in m["warps"].values() if len(wp) > 4 for s in wp[5]]
        lines += [s for n in m["npcs"] for page in n.get("ending", ()) for s in page]
        assert all(len(s) <= 24 for s in lines), (mname, [s for s in lines if len(s) > 24])
        assert all(len(wp) < 6 or isinstance(wp[5], list) and len(wp[5]) <= 3 for wp in m["warps"].values())
    assert all(len(s) <= 9 and s[0] not in "AEIOU" for s in data.SPECIES)   # "A %s bursts out"
    assert all(len(s) <= 11 for s in data.MOVES) and all(len(s) <= 10 for s in data.ITEMS)


def test_every_move_has_a_user_and_every_species_keeps_a_stab_attack():
    from dbound import art
    from dbound.mon import Mon
    used = {mv for s in data.SPECIES for _, mv in data.learnset(s)}
    used |= {mv for m in MAPS.values() for n in m["npcs"] for e in n.get("team", ()) for mv in e[2:3] and e[2]}
    assert set(data.MOVES) <= used, set(data.MOVES) - used
    assert any(mv == "Gamma Burst" for s in data.SPECIES for _, mv in data.learnset(s))
    for sp, s in data.SPECIES.items():
        for lv in range(3, 41):                   # (Glowrat learns its first RAD move at Lv3)
            assert any(data.MOVES[mv][1] and data.MOVES[mv][0] in s[0] for mv in Mon(sp, lv).moves), (sp, lv)
        # engine:R3: base AGI 64+ makes a high-crit move a sure crit; only Burrowl and its next form may
        if s[1][3] >= 64 and sp not in ("Burrowl", "Barrowl"):
            assert not any(data.MOVES[mv][4] == "high_crit" for _, mv in data.learnset(sp)), sp
    looks = {n["look"] for m in MAPS.values() for n in m["npcs"]}
    assert looks <= set(art.LOOKS), looks - set(art.LOOKS)


DIRV = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}


def walkable(m, x, y):
    r = m["rows"]
    return 0 <= y < len(r) and 0 <= x < len(r[0]) and data.TILES[r[y][x]][1]


def reach(mname, start, avoid=()):
    """Every cell you can walk to from `start` (npcs, items and the `avoid` cells are in the way)."""
    m = MAPS[mname]
    solid = {(n["x"], n["y"]) for n in m["npcs"]} | set(m["items"]) | set(avoid)
    seen, todo = {start}, [start]
    while todo:
        x, y = todo.pop()
        for dx, dy in DIRV.values():
            p = (x + dx, y + dy)
            if p not in seen and walkable(m, *p) and p not in solid:
                seen.add(p)
                todo.append(p)
    return seen


def sight(mname, nid):
    n = next(n for n in MAPS[mname]["npcs"] if n["id"] == nid)
    dx, dy = DIRV[n["face"]]
    return {(n["x"] + dx * k, n["y"] + dy * k) for k in range(1, n.get("sight", 3) + 1)}


def near(seen, p, m=None):
    """Can you stand in `seen` and face p (or, across one counter tile, the cell behind it)?"""
    for dx, dy in DIRV.values():
        if (p[0] + dx, p[1] + dy) in seen:
            return True
        if m is not None and m["rows"][p[1] + dy][p[0] + dx] == "C" and (p[0] + 2 * dx, p[1] + 2 * dy) in seen:
            return True
    return False


def entries(mname):
    """Where you can arrive on a map: every warp that leads there, and the start."""
    out = {wp[1:3] for m in MAPS.values() for wp in m["warps"].values() if wp[0] == mname}
    if mname == "The Pen":
        out.add((3, 7))                         # (New Game+ 2 begins inside the fence: test_again.py)
    return out | ({data.START[1:3]} if data.START[0] == mname else set())


def test_maps_connect_and_the_lesson_trainers_block_the_road():
    for mname, m in MAPS.items():
        assert len(set("".join(m["rows"])) | {m.get("border", "T")}) <= 10, mname   # tile cache cap
        for wp in m["warps"].values():
            assert any(back[0] == mname for back in MAPS[wp[0]]["warps"].values()), (mname, wp)
    south, north = (6, 20), (6, 0)                # Route 73: in from the Flats, out to Hillsboro
    assert north in reach("Route 73", south)
    for nid in ("wren", "ines"):                  # the lessons can't be walked around...
        assert north not in reach("Route 73", south, sight("Route 73", nid)), nid
    assert north in reach("Route 73", south, sight("Route 73", "bo"))      # ...Bo can be
    town = reach("Hillsboro", (6, 10), sight("Hillsboro", "volta"))
    for door, room, nid in (((2, 4), "Hillsboro Clinic", "medic"), ((10, 4), "Hillsboro Store", "trader")):
        wp = MAPS["Hillsboro"]["warps"][door]       # the clinic and the store without meeting Volta
        assert door in town and wp[0] == room, room
        n = next(n for n in MAPS[room]["npcs"] if n["id"] == nid)
        assert near(reach(room, wp[1:3]), (n["x"], n["y"]), MAPS[room]), nid
    assert near(town, (3, 4)) and MAPS["Hillsboro"]["rows"][4][3] == "P"   # the box terminal


def test_every_warp_npc_sign_terminal_and_item_can_be_reached():
    for mname, m in MAPS.items():
        if "gates" in m or "i" in "".join(m["rows"]) or mname == "Dug Way":
            continue                            # (a puzzle: test_puzzles.py and map_check.py walk it lever by lever)
        seen = set()
        for e in entries(mname):
            seen |= reach(mname, e)
        assert seen, mname
        out = [p for p in m["warps"] if p not in seen and not (p in m.get("locks", ()) and near(seen, p))]   # (hidden doors)
        assert not out, (mname, out)
        things = [(n["id"], (n["x"], n["y"])) for n in m["npcs"]]
        things += [("sign", p) for p in m["signs"]] + [("item", p) for p in m["items"]]
        things += [("terminal", (x, y)) for y, r in enumerate(m["rows"]) for x, ch in enumerate(r) if ch == "P"]
        for what, p in things:
            assert near(seen, p, m), (mname, what, p)


def test_the_road_north_opens_after_vex():
    w = World(seed=3)
    w.give_starter("Gilla")
    w.load_map("Brush Creek", 6, 1, "up")
    assert walk(w, "up") == [("text", ["Vex: Nobody goes north!"])] and w.map == "Brush Creek"
    w.flags.add("beat:vex")
    walk(w, "up")
    assert (w.map, w.px, w.py) == ("Route 73", 6, 20)
    w.load_map("Route 73", 6, 1, "up")
    walk(w, "up")
    assert (w.map, w.px, w.py) == ("Hillsboro", 6, 10)


def test_a_save_made_where_a_trainer_stood_loads_with_the_trainer_a_step_ahead():
    """A beaten trainer stays where it walked to, so the cell it came from is free to stand on.
    Loading a map puts every NPC back: a save made on that cell opened with the two on one cell."""
    from dbound.world import DIRS
    for mname, m in MAPS.items():
        for n0 in m["npcs"]:
            if "team" not in n0 or "wild" in n0 or n0.get("sight", 3) < 2:   # (one who only looks a step ahead stays put)
                continue
            (dx, dy), x, y = DIRS[n0["face"]], n0["x"], n0["y"]
            w = World()
            w.give_starter("Gilla")
            w.load_map(mname, x + 2 * dx, y + 2 * dy, "up")
            t = w.spotted()[1]                    # it walks one cell to meet you
            assert (t["x"], t["y"]) == (x + dx, y + dy)
            w.beat_trainer(t, 0)
            w.px, w.py = x, y                     # round it and onto the cell it left
            v = World.from_dict(json.loads(json.dumps(w.to_dict())))
            assert (v.map, v.px, v.py) == (mname, x, y)
            assert v.npc_at(x, y) is None, (mname, n0["id"])
            assert v.npc_at(x + dx, y + dy)["id"] == n0["id"]           # where you last saw it
            held = world.get_map(mname)["npcs"]     # (the map the game holds is as it was)
            assert held == m["npcs"]
            assert len(v.npcs) == len([p for p in held if talk.test(v, p.get("if", ""))])   # who is in today
            real, crate = world.get_map, {"id": "crate", "x": x + dx, "y": y + dy}
            world.get_map = lambda name: dict(real(name), npcs=real(name)["npcs"] + [crate]) \
                if name == mname else real(name)    # with something on the cell ahead it stands beside you
            try:
                v = World.from_dict(json.loads(json.dumps(w.to_dict())))
            finally:
                world.get_map = real
            t = [n for n in v.npcs if n["id"] == n0["id"]][0]
            side = any(not v.blocked(x + a, y + b) for a, b in DIRS.values())
            assert v.npc_at(x + dx, y + dy)["id"] == "crate"
            assert abs(t["x"] - x) + abs(t["y"] - y) == 1 or (t["x"], t["y"]) == (x, y) and not side, (mname, n0["id"])


def test_a_save_made_where_pim_stood_loads_while_the_creek_is_up():
    """Found by the bots: the creek ahead of Mudlark Pim was in flood, so Pim stood on top of you."""
    w = World()
    w.give_starter("Gilla")
    w.load_map("Bottom Road", 11, 10, "up")
    w.flags.update({"beat:pim", "storms"})
    while w.sky() != 2:
        w.steps += 1
    v = World.from_dict(json.loads(json.dumps(w.to_dict())))
    assert v.tile(11, 9) == "~" and (v.px, v.py) == (11, 10) and v.npc_at(11, 10) is None
    assert any(n["id"] == "pim" and abs(n["x"] - 11) + abs(n["y"] - 10) == 1 for n in v.npcs)


def test_what_critters_learn_comes_from_the_card():
    with open(os.path.join(CARD.apps, "dbound", "learn.txt")) as f:
        rows = [ln.strip() for ln in f if ":" in ln and ln[0] != "#"]
    assert [ln.split(":")[0] for ln in rows] == list(data.DEX)          # one line each, in the dex's order
    assert data.learnset("Burrowl")[:3] == [(1, "Claw"), (1, "Snarl"), (7, "Rake")]
    for ln in rows:
        sp, v = ln.split(": ")
        got = data.learnset(sp)
        assert ", ".join("%d %s" % e for e in got) == v and got == sorted(got, key=lambda e: e[0]), sp
    was = bytes(data.LEARN)
    data.LEARN[:] = b""
    world.mount(type("Card", (), {"read": lambda *a: ""})())
    assert not data.LEARN                                                # a misread leaves none, and the next try...
    world.mount(FileCard())
    assert bytes(data.LEARN) == was


def test_trainers_see_down_a_clear_line_and_no_new_species_reaches_agi_64():
    dirs = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}
    for mname, m in MAPS.items():
        r, npcs = m["rows"], {(n["x"], n["y"]) for n in m["npcs"]}
        for n in m["npcs"]:
            if "team" in n:                       # every cell a trainer watches can be stood on
                dx, dy = dirs[n["face"]]
                for k in range(1, n.get("sight", 3) + 1):
                    x, y = n["x"] + dx * k, n["y"] + dy * k
                    assert 0 <= y < len(r) and 0 <= x < len(r[0]) and data.TILES[r[y][x]][1] \
                        and (x, y) not in npcs, (mname, n["id"], x, y)
    # engine:R3: at base AGI 64 a high-crit move is a sure crit; only the two shipped species are there
    assert {sp for sp, s in data.SPECIES.items() if s[1][3] >= 64} == {
        "Burrowl", "Yipper", "Barrowl", "Yowler"}                # (and what the two become, v1.5)


# ---- 1.3: maps live on the card (maps.txt), and the game holds one at a time
BLOCK = """music route
border o
|o=o,
|o.o,
|oooo
rate 26
wild 60 Glowrat 3
wild 40 Yipper 4
wildif beat:vex
wild 100 Clawmaw 12
warp 1 0 Peebles 7 1 down
warp 3 0 Route_73 6 20 up
  needs beat:vex tier.vex>=2
  says The gate is chained.|Come back later.
npc sal 1 1 left drifter Drifter Sal
  sight 2
  team Yipper 5
  team Rattler 8 Venom_Fang Spit
  heals Super_Stim 1
  reward 30
  boss
  flag aim
  won rep.town+1
  lost rep.raiders+1
  before Caps or critters!|Your pick.
  after @sal_after
npc clerk 2 2 down clerk Trail Clerk
  role shop
  stock Snare Super_Stim
  if ng>=1
  talk @clerk
  note heat
sign 0 1 ROUTE 9|Read before you go:
  note water
item 3 1 Super_Stim
item 3 2 note:boil"""
BLOCK = [ln.strip() for ln in BLOCK.split("\n")]      # (book.block hands the lines over stripped)


def test_a_map_block_parses_into_the_map_the_game_walks_on():
    m = world.parse_map(BLOCK)
    assert m["rows"] == ["o=o,", "o.o,", "oooo"] and m["music"] == "route" and m["border"] == "o"
    assert m["rate"] == 26 and "indoor" not in m
    assert m["wild"] == [(60, "Glowrat", 3), (40, "Yipper", 4)]
    assert m["wild_post"] == [(100, "Clawmaw", 12)] and m["wild_if"] == "beat:vex"
    assert list(m["warps"][(1, 0)]) == ["Peebles", 7, 1, "down"]
    assert list(m["warps"][(3, 0)]) == ["Route 73", 6, 20, "up", "beat:vex tier.vex>=2",
                                         ["The gate is chained.", "Come back later."]]
    sal, clerk = m["npcs"]
    assert sal == {"id": "sal", "name": "Drifter Sal", "x": 1, "y": 1, "face": "left", "look": "drifter",
                   "sight": 2, "team": [("Yipper", 5), ("Rattler", 8, ["Venom Fang", "Spit"])],
                   "heals": ("Super Stim", 1), "reward": 30, "boss": True, "flag": "aim",
                   "won": "rep.town+1", "lost": "rep.raiders+1",
                   "before": ["Caps or critters!", "Your pick."], "after": "sal_after"}
    assert clerk == {"id": "clerk", "name": "Trail Clerk", "x": 2, "y": 2, "face": "down", "look": "clerk",
                     "role": "shop", "stock": ("Snare", "Super Stim"), "if": "ng>=1", "talk": "clerk",
                     "note": "heat"}
    assert m["signs"] == {(0, 1): ["ROUTE 9", "Read before you go:"]} and m["notes"] == {(0, 1): "water"}
    assert m["items"] == {(3, 1): "Super Stim", (3, 2): "note:boil"}
    indoor = world.parse_map(["indoor", "|__", "|__"])
    assert indoor["indoor"] is True and indoor["rate"] == 0 and indoor["wild"] == [] and indoor["npcs"] == []
    assert indoor["warps"] == {} and indoor["signs"] == {} and indoor["items"] == {}


def test_a_line_the_map_format_does_not_know_is_an_error():
    for bad in (["|..", "colour blue"], ["|..", "sight 3"], ["|..", "npc sal 1"], ["|..", "warp 1 1 Clinic"],
                ["music town"]):                    # (no rows at all)
        try:
            world.parse_map(bad)
        except (ValueError, IndexError, TypeError, KeyError):
            continue
        assert False, bad


class Flaky:
    """A card that can stop answering, the way Picoware's Storage does: a failed read is ""."""
    def __init__(self):
        self.dead = False
        self.reads = 0

    def read(self, path, mode="r", index=0, count=0):
        self.reads += 1
        return "" if self.dead else CARD.read(path, mode, index, count)


def test_the_game_reads_a_map_from_the_card_when_you_walk_in_and_keeps_only_that_one():
    card = Flaky()
    world.mount(card)
    try:
        assert not hasattr(data, "MAPS")            # no map is compiled into the game any more
        w = World()
        assert w.map == "Peebles" and w.rows[0] == "TTTTTTT==TTTTTTT" and world._held[0] == "Peebles"
        n = card.reads
        World()                                     # the map you're on is not read again
        assert card.reads == n
        w.px, w.py = 4, 5
        assert walk(w, "up")[-1] == ("warp", "Clinic") and w.map == "Clinic"
        assert world._held[0] == "Clinic" and card.reads > n       # one map held: the newest
        assert world.get_map("Nowhere") is None and world._held[0] == "Clinic"
        assert sorted(world.all_maps()) == sorted(MAPS) and len(MAPS) == 225
    finally:
        world.mount(CARD)


def test_a_map_the_card_cannot_give_keeps_you_where_you_are():
    card = Flaky()
    world.mount(card)
    try:
        w = World()
        w.give_starter("Gilla")
        w.px, w.py = 4, 5
        card.dead = True                            # the card stops answering
        ev = walk(w, "up")                          # the clinic door
        assert ev == [("text", world.NO_MAP)] and (w.map, w.px, w.py) == ("Peebles", 4, 5)
        w.party[0].hp = 0
        w.heal = ("Clinic", 4, 3, "up")
        w.blackout()                                # no clinic map to wake up on: healed where you fell
        assert (w.map, w.px, w.py) == ("Peebles", 4, 5) and w.party[0].hp == w.party[0].maxhp
        card.dead = False
        assert walk(w, "up")[-1] == ("warp", "Clinic")      # the next try reads it again
        card.dead = True
        world.mount(card)                           # (a fresh start with a dead card)
        for make in (World, lambda: World.from_dict(json.loads(json.dumps(w.to_dict())))):
            try:
                make()
            except ValueError as e:
                assert "map" in str(e)
            else:
                assert False, "a world with no map"
    finally:
        world.mount(CARD)


def test_a_gate_can_need_any_condition_the_dialogue_knows():
    w = World()
    w.m = dict(w.m, warps={(7, 0): ["Route 41", 6, 22, "up", "party>=1 beat:sal|karma>=3", ["Shut."]]})
    w.px, w.py, w.face = 7, 1, "up"
    assert w.press("up") == [("text", ["Shut."])]           # no critter
    w.give_starter("Gilla")
    assert w.press("up") == [("text", ["Shut."])]           # a critter, but neither of the other two
    w.karma = 3
    assert w.press("up")[-1] == ("warp", "Route 41")


# ---- route tiers: how many tries a boss took
def test_a_boss_remembers_how_many_tries_it_took():
    """The tier of a boss is the number of tries its first defeat took: 1, 2, or 3 for three or
    more, and 0 while it stands. What happens in later fights doesn't change it."""
    def beaten_after(losses):
        w = World(seed=3)
        w.give_starter("Gilla")
        w.load_map("Brush Creek", 5, 5, "up")
        vex = next(n for n in w.npcs if n["id"] == "vex")
        assert w.tier("vex") == 0
        for _ in range(losses):
            w.lost_to(vex)
        assert w.tier("vex") == 0                       # still standing
        w.beat_trainer(vex, 0)
        return w, vex
    for losses, tier in ((0, 1), (1, 2), (2, 3), (7, 3)):
        w, vex = beaten_after(losses)
        assert w.tier("vex") == tier, (losses, w.tier("vex"))
    w, vex = beaten_after(0)
    w.lost_to(vex)                                      # a rematch lost later
    w.lost_to(vex)
    w.beat_trainer(vex, 0)
    assert w.tier("vex") == 1
    v = World.from_dict(json.loads(json.dumps(w.to_dict())))
    assert v.tier("vex") == 1 and v.tier("volta") == 0 and v.tier("nobody") == 0


def test_a_save_from_before_tiers_reads_them_from_the_losses_it_counted():
    w = World(seed=3)
    w.give_starter("Gilla")
    w.flags.update(("beat:vex", "beat:volta"))
    w.stats["lost:vex"] = 1
    assert "tier:vex" not in w.stats
    assert w.tier("vex") == 2 and w.tier("volta") == 1  # (no loss counted: it reads as a first try)


def test_a_boss_beaten_before_v13_took_at_most_one_try_more_than_the_fights_lost_to_trainers():
    """v1.1.2 counted the fights with trainers but not the tries a boss took. A fight with a
    trainer that wasn't won was lost, so a boss beaten back then took at most that many tries
    plus one. The plan's own example, the 12-28 save (ten fights, seven trainers beaten, Vex on
    try 2 and Volta on try 3), is offered every road out of Hillsboro."""
    def old(trainer, beaten, v=2, **n):
        w = World(seed=3)
        w.give_starter("Gilla")
        d = json.loads(json.dumps(w.to_dict()))
        d["v"] = v
        if v < 3:
            for k in ("k", "rep", "ng", "pa"):
                d.pop(k)
        d["flags"] = sorted(set(d["flags"]) | {"beat:" + b for b in beaten})
        d["n"] = dict(d["n"], **n)
        if trainer is not None:
            d["n"]["trainer"] = trainer
        return World.from_dict(d)
    seven = ("sal", "moe", "vex", "wren", "bo", "ines", "volta")
    w = old(10, seven)
    assert (w.tier("vex"), w.tier("volta")) == (3, 3) and w.allows("tier.volta>=3")
    assert (w.stats["tier:vex"], w.stats["tier:volta"]) == (3, 3)     # kept: what is lost later can't move it
    assert World.from_dict(json.loads(json.dumps(w.to_dict()))).stats["tier:vex"] == 3
    w = old(7, seven)                                       # never lost to a trainer: first tries
    assert (w.tier("vex"), w.tier("volta")) == (1, 1)
    w = old(8, seven)                                       # one fight lost, to one of them
    assert (w.tier("vex"), w.tier("volta")) == (2, 2)
    w = old(4, ("sal", "moe", "vex"))                       # Volta still stands
    assert (w.tier("vex"), w.tier("volta")) == (2, 0) and "tier:volta" not in w.stats
    w = old(2, ("sal", "moe", "vex"))                       # a counter that fell behind: never under 1
    assert w.tier("vex") == 1
    w = old(None, ("sal", "moe", "vex"))                    # no counter at all (a v1 save): nothing is
    assert "tier:vex" not in w.stats and w.tier("vex") == 1     # made up, and it reads as a first try
    w = old(10, seven, v=3)                                 # a v1.3 save keeps what it counted itself
    assert "tier:vex" not in w.stats and w.tier("vex") == 1
    w = old(10, seven, **{"tier:vex": 2})                   # (a count that is there is kept)
    assert (w.tier("vex"), w.tier("volta")) == (2, 3)


def test_a_road_can_open_by_tier():
    w = World(seed=3)
    w.give_starter("Gilla")
    assert not w.allows("tier.vex") and not w.allows("tier.vex>=2")
    w.flags.add("beat:vex")
    assert w.allows("tier.vex") and w.allows("tier.vex=1") and not w.allows("tier.vex>=2")
    w.stats["tier:vex"] = 3
    assert w.allows("tier.vex>=2") and w.allows("tier.vex>=3") and not w.allows("tier.vex=1")
    m = world.parse_map(["|...", "warp 0 0 Route_73 6 20 up", "needs tier.vex>=2", "says Office: Take the long|road, courier.",
                         "warp 1 0 Route_73 6 20 up", "needs tier.vex>=3", "warp 2 0 Route_73 6 20 up"])
    open_ = [p for p, wp in sorted(m["warps"].items()) if len(wp) < 5 or w.allows(wp[4])]
    assert open_ == [(0, 0), (1, 0), (2, 0)]
    w.stats["tier:vex"] = 2
    assert [p for p, wp in sorted(m["warps"].items()) if len(wp) < 5 or w.allows(wp[4])] == [(0, 0), (2, 0)]


def test_nobody_stands_in_the_only_way():
    """A beaten trainer stays where it stands. On Black Ridge one did so in the only gap to the north, and who was
    not welcome on the Fire Road could never go on (only strollers change places with you)."""
    from dbound.world import DIRS

    def reach(m, start, shut=None):
        rows, seen, todo = m["rows"], {start}, [start]
        while todo:
            x, y = todo.pop()
            for d, (dx, dy) in DIRS.items():
                c = (x + dx, y + dy)
                if 0 <= c[0] < len(rows[0]) and 0 <= c[1] < len(rows) and rows[c[1]][c[0]] == " v<>"["udlr".find(d[0])]:
                    c = (c[0] + dx, c[1] + dy)
                if c in seen or c == shut or not (0 <= c[0] < len(rows[0]) and 0 <= c[1] < len(rows)):
                    continue
                t = rows[c[1]][c[0]]
                if data.TILES[t][1] and t not in "v<>":
                    seen.add(c)
                    if c not in m["warps"]:
                        todo.append(c)
        return seen & set(m["warps"])
    come = {}
    for m in MAPS.values():
        for v in m["warps"].values():
            come.setdefault(v[0], set()).add((v[1], v[2]))
    for k, m in MAPS.items():
        for n in m["npcs"]:
            if "roam" in n or "wild" in n:
                continue
            for p in {(n["x"], n["y"])} | {(a[1], a[2]) for a in n.get("at", ())}:
                for c in come.get(k, ()):
                    assert reach(m, c) == reach(m, c, p), (k, n["id"], p)


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); n += 1
    print(n, "world tests passed")
