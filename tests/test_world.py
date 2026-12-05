import os, sys, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "apps"))
from dbound import data
from dbound.battle import Battle
from dbound.world import World, HEAL_SPOT, PARTY_MAX, BOX_MAX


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
    assert w.interact() == [("heal", w.npc_at(4, 1))]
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
    warps = data.MAPS["Dry Wells"]["warps"]
    old = dict(warps)
    warps[(7, 0)] = ("Route 1", 6, 22, "up", "beat:vex", ["The road is shut."])
    try:
        w.px, w.py, w.face = 7, 1, "up"
        assert w.press("up") == [("text", ["The road is shut."])]
        assert (w.map, w.px, w.py) == ("Dry Wells", 7, 1)
        w.flags.add("beat:vex")
        assert w.press("up")[-1] == ("warp", "Route 1") and (w.map, w.px, w.py) == ("Route 1", 6, 22)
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
    w.load_map("Route 1", 6, 20, "up")
    w.party[0].hp = 0
    w.blackout()
    assert (w.map, w.px, w.py, w.face) == w.heal and w.party[0].hp == w.party[0].maxhp
    d = json.loads(json.dumps(w.to_dict()))
    assert d["heal"] == ["Trading Post", 4, 3, "up"] and World.from_dict(d).heal == w.heal
    for bad in (["Nowhere", 1, 1, "up"], ["Clinic", 0, 0, "up"], ["Clinic", 4, 3, "sideways"], "junk"):
        d["heal"] = bad                         # a clinic that changed under the save: Dry Wells'
        assert World.from_dict(d).heal == HEAL_SPOT, bad
    del d["heal"]                               # saves from before v1.2
    assert World.from_dict(d).heal == HEAL_SPOT


def test_beating_a_trainer_sets_its_own_flag():
    w = World()
    vex = next(n for n in data.MAPS["Cactus Flats"]["npcs"] if n["id"] == "vex")
    sal = next(n for n in data.MAPS["Route 1"]["npcs"] if n["id"] == "sal")
    w.beat_trainer(sal, 0)
    assert "boss" not in w.flags and w.wild_table is not None
    w.beat_trainer(vex, 0)
    assert {"beat:vex", "boss"} <= w.flags      # "boss" still means Vex is beaten (old saves)
    w.load_map("Cactus Flats", 5, 6, "up")
    assert w.wild_table() == data.MAPS["Cactus Flats"]["wild_post"]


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
    w.load_map("Route 1", 3, 3, "left")
    d = json.loads(json.dumps(w.to_dict()))
    v = World.from_dict(d)
    assert (v.map, v.px, v.py, v.face, v.caps) == ("Route 1", 3, 3, "left", 777)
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
    w.load_map("Cactus Flats", 5, 8, "up")
    assert "Clawmaw" not in {w.pick_wild()[0] for _ in range(400)}
    w.flags.add("boss")
    seen = {w.pick_wild()[0] for _ in range(400)}
    assert "Clawmaw" in seen
    assert sum(x for x, _, _ in data.MAPS["Cactus Flats"]["wild_post"]) == 100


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
    wild = {sp for m in data.MAPS.values() for t in (m["wild"], m.get("wild_post", ())) for _, sp, _ in t}
    assert set(data.DEX) <= wild | set(data.STARTERS)


# ---- Drop A content rules (Route 2, Tinroof, Mayor Volta)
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
    for name in ("MOVES", "SPECIES", "ITEMS", "MAPS", "DEX", "BAG", "TILES"):
        assert all(s.isascii() for s in strings(getattr(data, name))), name
    for mname, m in data.MAPS.items():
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
    used = {mv for s in data.SPECIES.values() for _, mv in s[4]}
    used |= {mv for m in data.MAPS.values() for n in m["npcs"] for e in n.get("team", ()) for mv in e[2:3] and e[2]}
    assert set(data.MOVES) <= used, set(data.MOVES) - used
    assert any(mv == "Gamma Burst" for s in data.SPECIES.values() for _, mv in s[4])
    for sp, s in data.SPECIES.items():
        for lv in range(3, 41):                   # (Glowrat learns its first RAD move at Lv3)
            assert any(data.MOVES[mv][1] and data.MOVES[mv][0] in s[0] for mv in Mon(sp, lv).moves), (sp, lv)
        # engine:R3: base AGI 64+ makes a high-crit move a sure crit; only Burrowl may have one
        if s[1][3] >= 64 and sp != "Burrowl":
            assert not any(data.MOVES[mv][4] == "high_crit" for _, mv in s[4]), sp
    looks = {n["look"] for m in data.MAPS.values() for n in m["npcs"]}
    assert looks <= set(art.LOOKS), looks - set(art.LOOKS)


DIRV = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}


def walkable(m, x, y):
    r = m["rows"]
    return 0 <= y < len(r) and 0 <= x < len(r[0]) and data.TILES[r[y][x]][1]


def reach(mname, start, avoid=()):
    """Every cell you can walk to from `start` (npcs, items and the `avoid` cells are in the way)."""
    m = data.MAPS[mname]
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
    n = next(n for n in data.MAPS[mname]["npcs"] if n["id"] == nid)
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
    out = {wp[1:3] for m in data.MAPS.values() for wp in m["warps"].values() if wp[0] == mname}
    return out | ({data.START[1:3]} if data.START[0] == mname else set())


def test_maps_connect_and_the_lesson_trainers_block_the_road():
    for mname, m in data.MAPS.items():
        assert len(set("".join(m["rows"])) | {m.get("border", "T")}) <= 10, mname   # tile cache cap
        for wp in m["warps"].values():
            assert any(back[0] == mname for back in data.MAPS[wp[0]]["warps"].values()), (mname, wp)
    south, north = (6, 20), (6, 0)                # Route 2: in from the Flats, out to Tinroof
    assert north in reach("Route 2", south)
    for nid in ("wren", "ines"):                  # the lessons can't be walked around...
        assert north not in reach("Route 2", south, sight("Route 2", nid)), nid
    assert north in reach("Route 2", south, sight("Route 2", "bo"))      # ...Bo can be
    town = reach("Tinroof", (6, 10), sight("Tinroof", "volta"))
    for nid in ("medic", "trader"):               # the clinic and the shop without meeting Volta
        n = next(n for n in data.MAPS["Tinroof"]["npcs"] if n["id"] == nid)
        assert near(town, (n["x"], n["y"])), nid
    assert near(town, (3, 4)) and data.MAPS["Tinroof"]["rows"][4][3] == "P"   # the box terminal


def test_every_warp_npc_sign_terminal_and_item_can_be_reached():
    for mname, m in data.MAPS.items():
        seen = set()
        for e in entries(mname):
            seen |= reach(mname, e)
        assert seen, mname
        assert all(p in seen for p in m["warps"]), (mname, [p for p in m["warps"] if p not in seen])
        things = [(n["id"], (n["x"], n["y"])) for n in m["npcs"]]
        things += [("sign", p) for p in m["signs"]] + [("item", p) for p in m["items"]]
        things += [("terminal", (x, y)) for y, r in enumerate(m["rows"]) for x, ch in enumerate(r) if ch == "P"]
        for what, p in things:
            assert near(seen, p, m), (mname, what, p)


def test_the_road_north_opens_after_vex():
    w = World(seed=3)
    w.give_starter("Gilla")
    w.load_map("Cactus Flats", 6, 1, "up")
    assert walk(w, "up") == [("text", data.VEX_GATE)] and w.map == "Cactus Flats"
    w.flags.add("beat:vex")
    walk(w, "up")
    assert (w.map, w.px, w.py) == ("Route 2", 6, 20)
    w.load_map("Route 2", 6, 1, "up")
    walk(w, "up")
    assert (w.map, w.px, w.py) == ("Tinroof", 6, 10)


def test_a_save_made_where_a_trainer_stood_loads_with_the_trainer_a_step_ahead():
    """A beaten trainer stays where it walked to, so the cell it came from is free to stand on.
    Loading a map puts every NPC back: a save made on that cell opened with the two on one cell."""
    from dbound.world import DIRS
    for mname, m in data.MAPS.items():
        for n0 in m["npcs"]:
            if "team" not in n0:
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
            assert (n0["x"], n0["y"]) == (x, y) and len(v.npcs) == len(m["npcs"])   # (the map data is as it was)
            m["npcs"].append({"id": "crate", "x": x + dx, "y": y + dy})     # with something on the
            try:                                                            # cell ahead it stays put
                v = World.from_dict(json.loads(json.dumps(w.to_dict())))
            finally:
                m["npcs"].pop()
            assert v.npc_at(x, y)["id"] == n0["id"] and v.npc_at(x + dx, y + dy)["id"] == "crate"


def test_trainers_see_down_a_clear_line_and_no_new_species_reaches_agi_64():
    dirs = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}
    for mname, m in data.MAPS.items():
        r, npcs = m["rows"], {(n["x"], n["y"]) for n in m["npcs"]}
        for n in m["npcs"]:
            if "team" in n:                       # every cell a trainer watches can be stood on
                dx, dy = dirs[n["face"]]
                for k in range(1, n.get("sight", 3) + 1):
                    x, y = n["x"] + dx * k, n["y"] + dy * k
                    assert 0 <= y < len(r) and 0 <= x < len(r[0]) and data.TILES[r[y][x]][1] \
                        and (x, y) not in npcs, (mname, n["id"], x, y)
    # engine:R3: at base AGI 64 a high-crit move is a sure crit; only the two shipped species are there
    assert {sp for sp, s in data.SPECIES.items() if s[1][3] >= 64} == {"Burrowl", "Yipper"}


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); n += 1
    print(n, "world tests passed")
