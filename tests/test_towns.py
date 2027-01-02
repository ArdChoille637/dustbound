"""The two towns of 1.3: the rooms you walk into, the people who live there, and what they and
the trainers on the road to Hillsboro say. Everything here plays the game's own maps.txt and
talk.txt, headless on tests/stubs/harness.py: a change to a line somebody says belongs in those
two files, and a test here only when it changes what a choice does."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "stubs"))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
from harness import leaves, boot, press, settle, tick
from dbound import converse, data, world
from dbound.mon import Mon
from dbound.world import World, DIRS
import evaluate_save as ev

MAPS = world.all_maps()
ROOMS = {"Hillsboro Clinic": ("Hillsboro", (2, 4)), "Hillsboro Store": ("Hillsboro", (10, 4))}     # room: town, its door


def npc(mapname, nid):
    return next(n for n in MAPS[mapname]["npcs"] if n["id"] == nid)


def before(n):
    """The cell to stand on to talk to n, and the way to face: in front of them, or across the
    counter they stand behind."""
    dx, dy = DIRS[n["face"]]
    x, y = n["x"] + dx, n["y"] + dy
    for mname, m in MAPS.items():
        if n in m["npcs"] and m["rows"][y][x] == "C":
            x, y = x + dx, y + dy
    return x, y, {"up": "down", "down": "up", "left": "right", "right": "left"}[n["face"]]


def game(mapname, x, y, face, lead=("Burrowl", 8), flags=()):
    converse.TALK.forget()
    app, vm = boot()
    app.fast = True
    w = app.w = World(seed=11)
    w.give_starter("Burrowl")
    w.party[0] = Mon(lead[0], lead[1], w.rnd)
    w.flags.update(flags)
    w.load_map(mapname, x, y, face)
    app.enter_world()
    app.redraw()
    return app, vm


def play(app, picks=(), limit=3000):
    """Play on from where the game stands: A through every page, the given choices (a part of
    each label, in order), the first move in a battle, YES at a question. Stops when the game
    waits on the map, or at a choice with no pick left. -> the pages shown, as one text."""
    picks, seen = list(picks), []
    while limit:
        limit -= 1
        settle(app)
        if app.page is not None:
            seen.append(" ".join(leaves(app)).replace(" / ", " "))
            press(app, "a")
        elif app.q:
            tick(app)
        elif app.mode == "talk" and app.tk is not None and app.tk.shown:
            labels = [c[2] for c in app.tk.shown]
            if not picks:
                break
            want = picks.pop(0)
            assert any(want in lab for lab in labels), "no choice %r among %r" % (want, labels)
            press(app, *(["down"] * next(i for i, lab in enumerate(labels) if want in lab) + ["a"]))
        elif app.mode == "battle" and app.bstate in ("menu", "moves") or app.mode == "yesno":
            press(app, "a")
        else:
            break
    assert limit, "still going (mode %s)" % app.mode
    assert not picks, "choices never offered: %r" % picks
    return " ".join(seen)


def choices(app):
    return [c[2] for c in app.tk.shown] if app.mode == "talk" and app.tk is not None else []


# ---- Hillsboro's rooms
def test_tinroof_has_a_clinic_and_a_store_behind_doors():
    for room, (town, door) in ROOMS.items():
        assert MAPS[town]["rows"][door[1]][door[0]] == "D", room
        assert MAPS[town]["warps"][door][0] == room and MAPS[room].get("indoor"), room
        out = {wp[:3] for wp in MAPS[room]["warps"].values()}
        assert out == {(town, door[0], door[1] + 1)}, (room, out)      # back out under the door
    assert MAPS["Hillsboro"]["rows"][4][3] == "P"                         # the box stays in the street


def test_the_medic_and_the_trader_work_indoors():
    medic, trader = npc("Hillsboro Clinic", "medic"), npc("Hillsboro Store", "trader")
    assert medic["role"] == "doc" and trader["role"] == "shop"
    assert trader["stock"] == ("Snare", "Stim", "Super Stim", "Antidote", "Pick-Me-Up", "Trail Mix")
    assert not [n["id"] for n in MAPS["Hillsboro"]["npcs"] if "role" in n]       # nobody works the street


def test_walking_in_healing_and_blacking_out_wakes_you_in_tinroofs_clinic():
    app, vm = game("Hillsboro", 2, 6, "up", flags=("boss", "beat:vex"))
    app.w.party[0].hp = 1
    press(app, "up", "up")                                              # through the door
    assert app.w.map == "Hillsboro Clinic"
    x, y, face = before(npc("Hillsboro Clinic", "medic"))
    app.w.px, app.w.py, app.w.face = x, y, face
    press(app, "a")
    said = play(app)
    assert "Medic: Let me patch up your critters." in said and app.w.party[0].hp == app.w.party[0].maxhp
    assert app.w.heal == ("Hillsboro Clinic", x, y, face)
    app.w.load_map("Route 73", 6, 20, "up")
    app.w.party[0].hp = 0
    app.q = []
    app.leave_battle("lose", None)
    app.run_q()
    said = play(app)
    assert (app.w.map, app.w.px, app.w.py) == ("Hillsboro Clinic", x, y)
    assert "Medic: Out cold, eh? Your critters are fine." in said, said


def test_buying_in_tinroofs_store():
    x, y, face = before(npc("Hillsboro Store", "trader"))
    app, vm = game("Hillsboro Store", x, y, face, flags=("boss", "beat:vex"))
    press(app, "a")
    assert "Trader: Welcome! Take a look around." in play(app) and app.mode in ("shopmenu", "shop")


# ---- saves from before the rooms
def old_save(v=2, **over):
    """A save as v1.1.2 wrote it in Hillsboro: format v2, healed by the medic in the street."""
    w = World(seed=4)
    w.give_starter("Tinker")
    w.flags.update(("boss", "beat:vex", "beat:wren", "aim"))
    w.load_map("Hillsboro", 6, 9, "up")
    d = json.loads(json.dumps(w.to_dict()))
    d.update(v=v, heal=["Hillsboro", 2, 6, "up"])
    if v < 3:
        for k in ("k", "rep", "ng", "pa"):
            d.pop(k, None)
    d.update(over)
    return d


def test_a_save_healed_by_the_medic_in_the_street_wakes_in_the_clinic():
    x, y, face = before(npc("Hillsboro Clinic", "medic"))
    for spot in (["Hillsboro", 2, 6, "up"], ["Hillsboro", 1, 5, "right"], ["Hillsboro", 3, 5, "left"]):
        w = World.from_dict(old_save(heal=spot))
        assert w.heal == ("Hillsboro Clinic", x, y, face), spot
        assert (w.map, w.px, w.py) == ("Hillsboro", 6, 9) and not w.moved
    assert World.from_dict(old_save(heal=["Clinic", 4, 3, "up"])).heal == ("Clinic", 4, 3, "up")
    # a save this game wrote names its own spot: the street is still a place to stand
    assert World.from_dict(old_save(v=3, k=0, rep={}, ng=0, pa={})).heal == ("Hillsboro", 2, 6, "up")


def test_the_evaluator_knows_the_medic_moved_indoors():
    findings, w = ev.check_save(old_save())
    assert w is not None and not [t for lv, t in findings if lv in (ev.ERR, ev.WARN)], findings
    assert any("Hillsboro" in t and "clinic" in t for lv, t in findings if lv == ev.OK), findings


def saved_on(mname, n):
    """A save made on the cell where n stands (as if the map had no such person back then)."""
    w = World(seed=4)
    w.give_starter("Tinker")
    w.flags.update(("boss", "beat:vex"))
    w.load_map(mname, 1, 1, "down")
    w.px, w.py = n["x"], n["y"]
    return json.loads(json.dumps(w.to_dict()))


def test_nobody_new_stands_on_you_when_an_older_save_loads():
    """A resident placed where a save was made is left out that visit, and is there the next."""
    seen = 0
    for mname, m in MAPS.items():
        for n in m["npcs"]:
            if "team" in n or "role" in n or "if" in n:
                continue
            seen += 1
            v = World.from_dict(saved_on(mname, n))
            assert (v.map, v.px, v.py) == (mname, n["x"], n["y"]) and not v.moved, (mname, n["id"])
            assert v.npc_at(v.px, v.py) is None, (mname, n["id"])
            v.load_map(mname, v.px, v.py, "up")
            assert any(p["id"] == n["id"] for p in v.npcs), (mname, n["id"])
    assert seen >= 2


def test_the_evaluator_tells_a_newcomer_from_a_damaged_position():
    old = npc("Peebles", "oldtimer")
    findings = ev.check_save(saved_on("Peebles", old))[0]
    assert not [t for lv, t in findings if lv == ev.ERR], findings
    assert any("Old-timer" in t and "left out" in t for lv, t in findings if lv == ev.WARN), findings
    for mname, nid in (("Clinic", "doc"), ("Hillsboro Store", "trader")):    # nobody saves behind a counter
        n = npc(mname, nid)
        v = World.from_dict(saved_on(mname, n))
        assert v.npc_at(v.px, v.py)["id"] == nid
        assert any("on top of" in t for lv, t in ev.check_save(saved_on(mname, n))[0] if lv == ev.ERR), nid


# ---- who lives where
TOWNS = {"Peebles": ("Peebles", "Clinic", "Trading Post", "Pip's House", "Cistern"),
         "Hillsboro": ("Hillsboro", "Hillsboro Clinic", "Hillsboro Store", "Town Hall"),
         "Hilltop Camp": ("Hilltop Camp", "Hilltop Clinic", "Hilltop Store", "Pell's Place"),
         "Caravan Ring": ("Caravan Ring", "Supply Wagon", "Sura's Tent"),
         "Felicity": ("Felicity", "Clinic Tent", "Command Post", "Felicity Store", "Orla's House")}


def at(mapname, flags=(), x=1, y=1):
    """Who is on the map for a courier with these flags: {id: npc}."""
    w = World(seed=4)
    w.give_starter("Tinker")
    w.flags.update(flags)
    w.load_map(mapname, x, y, "down")
    return {n["id"]: n for n in w.npcs}


def test_each_town_has_people_in_its_street_and_in_every_room():
    for town, maps in TOWNS.items():
        people = {n["name"] for m in maps for n in MAPS[m]["npcs"] if n["look"] != "critter"}
        assert len(people) >= 7, (town, sorted(people))
        for m in maps:
            assert [n for n in MAPS[m]["npcs"] if n["look"] != "critter"], m
        for m in maps[1:]:                              # a room is a door of its town, and leads back
            door = [p for p, wp in MAPS[maps[0]]["warps"].items() if wp[0] == m]
            assert len(door) == 1 and MAPS[maps[0]]["rows"][door[0][1]][door[0][0]] == "D", m
            hidden = MAPS[m].get("locks", ())              # (and maybe a hidden door, v2.5)
            assert {wp[:3] for p, wp in MAPS[m]["warps"].items() if p not in hidden} == {(maps[0], door[0][0], door[0][1] + 1)}, m
    assert len(MAPS) == 279


def test_pips_father_points_to_her_and_thanks_a_courier_who_helped_once():
    x, y, face = before(npc("Pip's House", "cole"))
    app, vm = game("Pip's House", x, y, face)
    stims = app.w.bag.get("Stim", 0)
    press(app, "a")
    said = play(app, ["look in on her"])
    assert "Pip" in said and app.mode == "world" and app.w.bag.get("Stim", 0) == stims
    app, vm = game("Pip's House", x, y, face, flags=("pip_helped",))
    press(app, "a")
    play(app)
    assert app.w.bag["Stim"] == stims + 1 and {"cole_thanked", "echo:cole_thanks"} <= set(app.w.flags)
    press(app, "a")
    play(app)
    assert app.w.bag["Stim"] == stims + 1 and app.mode == "world"       # thanked once
    app, vm = game("Pip's House", x, y, face, flags=("pip_refused",))
    press(app, "a")
    play(app)
    assert app.mode == "world" and app.w.bag.get("Stim", 0) == stims     # nothing to choose, nothing given


def test_the_pup_is_laid_up_at_home_and_out_with_pip_once_she_was_helped():
    sick = [n for n in at("Pip's House").values() if n["look"] == "critter"]
    assert len(sick) == 1 and not [n for n in at("Peebles").values() if n["look"] == "critter"]
    well = [n for n in at("Peebles", ("pip_helped",)).values() if n["look"] == "critter"]
    assert len(well) == 1 and not [n for n in at("Pip's House", ("pip_helped",)).values() if n["look"] == "critter"]
    pip = npc("Peebles", "pip")
    assert abs(well[0]["x"] - pip["x"]) + abs(well[0]["y"] - pip["y"]) <= 2      # at her heels
    assert sick[0]["talk"] != well[0]["talk"]


def test_docs_patient_is_back_on_his_feet_once_vex_is_beaten():
    hale = [n for n in at("Clinic").values() if n["name"] == "Hauler Hale"]
    assert len(hale) == 1 and not [n for n in at("Peebles").values() if n["name"] == "Hauler Hale"]
    up = [n for n in at("Peebles", ("boss", "beat:vex")).values() if n["name"] == "Hauler Hale"]
    assert len(up) == 1 and not [n for n in at("Clinic", ("boss", "beat:vex")).values() if n["name"] == "Hauler Hale"]
    assert hale[0]["talk"] != up[0]["talk"]


def test_the_kid_in_tinroof_counts_cups_by_what_became_of_the_mayor():
    def says(*flags):
        dot = [n for n in at("Hillsboro", ("boss", "beat:vex") + flags).values() if n["name"] == "Dot"]
        assert len(dot) == 1, flags
        return dot[0]["talk"]
    priced, free, billed = says(), says("beat:volta"), says("beat:volta", "volta_shaken")
    assert priced != free and free != billed and priced != billed
    assert says("beat:volta", "volta_kept") == free == says("beat:volta", "volta_stepped")


def test_the_pumphand_gives_both_sides_and_knows_how_it_ended():
    x, y, face = before(npc("Hillsboro", "rusk"))
    town = ("boss", "beat:vex")
    app, vm = game("Hillsboro", x, y, face, flags=town)
    press(app, "a")
    play(app, ["fair", "Keep pumping"])
    assert {"met_rusk", "pump_talk"} <= set(app.w.flags) and app.mode == "world"
    ends = []
    for fate in ("volta_kept", "volta_stepped", "volta_shaken"):
        app, vm = game("Hillsboro", x, y, face, flags=town + ("beat:volta", fate))
        press(app, "a")
        ends.append(play(app))
        assert app.mode == "world", fate                                # (no questions left to ask)
    assert len(set(ends)) == 3


# ---- the road to Hillsboro: Wren, Bo and Ines
NORTH = ("boss", "beat:vex")


def meet(mapname, nid, lead=("Clawmaw", 40), flags=(), lost=0, bag=()):
    """A game one step outside trainer nid's line of sight, and the step into it."""
    n = npc(mapname, nid)
    dx, dy = DIRS[n["face"]]
    if dx:                                      # watches across the road: up the road into the line
        x, y = n["x"] + dx, n["y"] + 1
    else:                                       # watches down the road: into the far end of the line
        x, y = n["x"], n["y"] + dy * (n.get("sight", 3) + 1)
    app, vm = game(mapname, x, y, "up", lead, NORTH + tuple(flags))
    if lost:
        app.w.stats["lost:" + nid] = lost
    for it in bag:
        app.w.bag[it] = app.w.bag.get(it, 0) + 1
    press(app, "up")
    return app, vm


def test_scout_wren_sizes_you_up_fights_and_teaches_the_aimed_shot():
    app, vm = meet("Route 73", "wren")
    assert choices(app) or app.page                                     # her tree is on the dex
    said = play(app, ["Hillsboro like"])
    w = app.w
    assert {"beat:wren", "aim"} <= set(w.flags) and w.rep.get("tinroof") == 1 and w.stats["trainer"] == 1
    assert "LEFT" in said and "2 AP" in said and "HEAD" in said and "LEGS" in said and "ARMS" in said
    assert any("rest" in lab for lab in choices(app)), choices(app)     # the lesson, then her advice
    said = play(app, ["rest", "Thanks"])
    assert "shade" in said and app.mode == "world"


def test_a_courier_who_lost_to_a_road_trainer_gets_no_speech_the_second_time():
    for nid in ("wren", "bo", "ines"):
        app, vm = meet("Route 73", nid, lost=1)
        play(app)                                                       # no choice before the fight
        assert ("beat:" + nid) in app.w.flags and app.w.stats["trainer"] == 1, nid


def test_bo_can_be_out_read_with_four_field_notes():
    notes = tuple("note:" + n[0] for n in data.NOTES[:4])
    app, vm = meet("Route 73", "bo", flags=notes)
    play(app, ["[Notes]"])
    w = app.w
    assert "beat:bo" in w.flags and w.rep.get("tinroof") == 1 and "echo:outread_bo" in w.flags
    assert app.bt is None and not w.stats.get("trainer") and app.mode == "world"
    app, vm = meet("Route 73", "bo", flags=notes[:3])                    # one note short: he laughs
    play(app, ["[Notes]"])
    w = app.w
    assert "beat:bo" in w.flags and w.stats["trainer"] == 1 and w.rep.get("tinroof") == 1
    assert "echo:outread_bo" not in w.flags


def test_bo_says_what_he_knows_about_the_pumps_once_he_is_beaten():
    x, y, face = before(npc("Route 73", "bo"))
    app, vm = game("Route 73", x, y, face, flags=NORTH + ("beat:bo",))
    assert converse.talk.test(app.w, npc("Route 73", "bo")["mark"])      # something new to say
    press(app, "a")
    play(app, ["pumps"])
    assert "pump_talk" in app.w.flags and app.mode == "world"
    assert not converse.talk.test(app.w, npc("Route 73", "bo")["mark"])


def test_hermit_ines_marks_your_manners_once_and_fights_either_way():
    app, vm = meet("Route 73", "ines")
    play(app, ["keep my voice down"])
    assert app.w.karma == 1 and "beat:ines" in app.w.flags and app.w.stats["trainer"] == 1
    app, vm = meet("Route 73", "ines")
    play(app, ["Out of my way"])
    assert app.w.karma == -1 and "beat:ines" in app.w.flags
    app, vm = meet("Route 73", "ines", lead=("Glowrat", 2))              # she wins: the manners stay counted
    play(app, ["keep my voice down"])
    assert app.w.karma == 1 and app.w.stats["lost:ines"] == 1 and "beat:ines" not in app.w.flags


def test_ines_talks_for_a_share_of_trail_mix():
    x, y, face = before(npc("Route 73", "ines"))
    app, vm = game("Route 73", x, y, face, flags=NORTH + ("beat:ines",))
    press(app, "a")
    play(app)
    assert not any("Trail Mix" in lab for lab in choices(app)), choices(app)     # nothing to share
    app, vm = game("Route 73", x, y, face, flags=NORTH + ("beat:ines",))
    app.w.bag["Trail Mix"] = 1
    press(app, "a")
    play(app, ["Why live", "Trail Mix", "Sleep well"])
    w = app.w
    assert not w.bag["Trail Mix"] and w.karma == 1 and {"pump_talk", "ines_fed", "echo:fed_ines"} <= set(w.flags)
    w.bag["Trail Mix"] = 1                                               # (the store sells more)
    press(app, "a")
    play(app)
    assert choices(app) and not any("Trail Mix" in lab for lab in choices(app))     # shared once


# ---- Mayor Volta before the fight
def test_volta_has_her_say_and_always_fights():
    app, vm = meet("Hillsboro", "volta")
    play(app)
    first = choices(app)
    assert first and not any("paid for" in lab for lab in first), first  # nobody told you about the pumps
    said = play(app, [first[0]])                                        # (the answer under the cursor)
    assert "beat:volta" in app.w.flags and "glow and rock" in said
    assert "Keep your chair. Keep the taps open." in choices(app)       # and on to what a mayor does now


def test_volta_hears_what_the_town_told_you_about_the_pumps():
    app, vm = meet("Hillsboro", "volta", flags=("pump_talk",))
    said = play(app, ["paid for"])
    assert {"volta_pressed", "echo:pressed_volta", "beat:volta"} <= set(app.w.flags)
    assert "books" in said.split("what does a mayor do now?")[1]        # she comes back to it, beaten


def test_volta_is_short_with_a_courier_she_has_beaten():
    app, vm = meet("Hillsboro", "volta", lost=2)
    play(app)                                                           # no choice before the fight
    assert "beat:volta" in app.w.flags and "Keep your chair. Keep the taps open." in choices(app)


# ---- what the terminals keep
def test_tinroofs_clinic_keeps_a_log_that_changes_with_the_taps():
    def log(*flags):
        app, vm = game("Hillsboro Clinic", 1, 2, "up", flags=NORTH + flags)
        press(app, "a")
        play(app)
        assert app.mode == "term" and len(app.ix) >= 1
        press(app, "down", "a")
        return play(app)
    assert MAPS["Hillsboro Clinic"]["rows"][1][1] == "P"
    assert log() != log("beat:volta")


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); n += 1
    print(n, "town tests passed")
