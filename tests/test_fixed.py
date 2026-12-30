"""Fixed encounters and rematches (v1.3, ROADMAP G5): a wild critter that stands on a tile, is
fought or snared once and is then gone, and the "back" line that brings it, or a beaten trainer,
back for one more fight when you walk in while a condition holds. First the rules (world.py,
battle.py), then the real controller; the simulator plays them in tools/sim_smoke.py (beast,
back)."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "stubs"))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
from harness import leaves, FakeVM, log_of, press, read_on, settle
from dbound import art, data, world
from dbound.battle import Battle
from dbound.world import World
from test_ground import NAME, REPO, Plus, again, app_on, on, pages_of

# A Yipper stands at the top of a small yard; you come in at the bottom.
YARD = ["|.....", "|.....", "|.....",
        "npc chain 2 0 down critter Loose Yipper",
        "  critter Yipper 4 Claw"]


def parsed(lines):
    return world.parse_map([ln.strip() for ln in lines])       # (as book.py hands a block over)


def crit(w, nid="chain"):
    return next((n for n in w.npcs if n["id"] == nid), None)


# ---------------------------------------------------------------- the map line
def test_a_critter_line_turns_a_persons_place_into_a_wild_critter():
    m = parsed(YARD)
    n = m["npcs"][0]
    assert n["team"] == [("Yipper", 4, ["Claw"])] and n["wild"] is True
    assert n["sight"] == 0                      # it waits for you: no charge unless the map says so
    assert (n["name"], n["look"], n["x"], n["y"]) == ("Loose Yipper", "critter", 2, 0)
    m = parsed(YARD + ["  sight 2"])
    assert m["npcs"][0]["sight"] == 2
    m = parsed(YARD[:4] + ["  critter Clawmaw 16"])           # its own moves by level
    assert m["npcs"][0]["team"] == [("Clawmaw", 16)]


def test_a_critter_is_in_the_way_and_a_press_of_a_starts_its_fight():
    w = on(YARD, 2, 1)
    n = crit(w)
    assert w.press("up") == [("bump",)] and (w.px, w.py) == (2, 1)
    assert not w.beaten(n)
    assert w.interact() == [("trainer", n)]
    foe = w.trainer_team(n)
    assert [(m.species, m.level, m.moves) for m in foe] == [("Yipper", 4, ["Claw"])]


def test_a_critter_waits_unless_the_map_gives_it_a_sight_line():
    w = on(YARD, 1, 2, "right")
    assert w.press("right") == [("moved",)] and (w.px, w.py) == (2, 2)  # two cells down its line
    w = on(YARD + ["  sight 2"], 1, 2, "right")
    ev = w.press("right")
    n = crit(w)
    assert ("trainer", n) in ev and (n["x"], n["y"]) == (2, 1)        # it came at you


# ---------------------------------------------------------------- once
def test_a_beaten_critter_is_gone_now_on_the_next_visit_and_in_a_save():
    w = on(YARD + ["  won +yard_clear rep.town+1"], 2, 1)
    n = crit(w)
    w.beat_trainer(n, 0)
    assert "beat:chain" in w.flags and "yard_clear" in w.flags and w.rep["town"] == 1
    assert crit(w) is None                      # gone at once: the way is free
    assert w.press("up") == [("moved",)] and (w.px, w.py) == (2, 0)
    w.load_map(NAME, 2, 2, "up")
    assert crit(w) is None
    v = again(w)
    assert crit(v) is None and "beat:chain" in v.flags


def test_a_snared_critter_runs_its_caught_line_and_without_one_its_won_line():
    lines = YARD + ["  won +driven_off", "  caught +kept caps+40"]
    w = on(lines, 2, 1)
    caps = w.caps
    w.beat_trainer(crit(w), 0, "caught")
    assert "kept" in w.flags and "driven_off" not in w.flags and w.caps == caps + 40
    assert "beat:chain" in w.flags and crit(w) is None
    w = on(YARD + ["  won +driven_off"], 2, 1)
    w.beat_trainer(crit(w), 0, "caught")
    assert "driven_off" in w.flags and crit(w) is None


def test_a_critter_you_lost_to_still_stands_and_the_loss_is_counted():
    w = on(YARD + ["  lost karma-1"], 2, 1)
    n = crit(w)
    w.lost_to(n)
    assert w.stats["lost:chain"] == 1 and w.karma == -1
    assert crit(w) is n and not w.beaten(n) and w.interact() == [("trainer", n)]
    w.load_map(NAME, 2, 1, "up")
    assert crit(w) is not None


# ---------------------------------------------------------------- and back again
HUNT = YARD + ["  back hunt", "  won -hunt caps+50"]


def test_back_brings_a_beaten_critter_back_when_you_walk_in_while_its_condition_holds():
    w = on(HUNT, 2, 1)
    w.beat_trainer(crit(w), 0)
    w.load_map(NAME, 2, 1, "up")
    assert crit(w) is None                      # nothing posted: it stays away
    w.flags.add("hunt")                         # the hunt is posted again...
    assert crit(w) is None
    w.load_map(NAME, 2, 1, "up")                # ...and it is there when you next walk in
    n = crit(w)
    assert n is not None and not w.beaten(n) and w.interact() == [("trainer", n)]
    assert "beat:chain" in w.flags              # what was won once stays won (gates, tiers)
    caps = w.caps
    w.beat_trainer(n, 0)                        # its own "won" line takes the hunt down
    assert "hunt" not in w.flags and w.caps == caps + 50 and crit(w) is None
    w.load_map(NAME, 2, 1, "up")
    assert crit(w) is None
    v = again(w)
    assert crit(v) is None


def test_a_critter_does_not_come_back_onto_the_cell_you_stand_on():
    w = on(HUNT, 2, 1)
    w.beat_trainer(crit(w), 0)
    w.press("up")
    assert (w.px, w.py) == (2, 0)               # standing where it stood
    w.flags.add("hunt")
    v = again(w)                                # a save made there
    assert (v.px, v.py) == (2, 0) and crit(v) is None and v.npc_at(2, 0) is None
    v.load_map(NAME, 2, 2, "up")                # it is there when you next walk in
    assert crit(v) is not None


def test_back_is_one_fight_a_visit_even_when_nothing_ends_its_condition():
    w = on(YARD + ["  back end"], 2, 1, flags=("end",))               # nothing ends "end"
    n = crit(w)
    w.beat_trainer(n, 0)                        # the first fight
    assert crit(w) is None
    for visit in range(2):                      # a wanderer: there again every time you come in
        w.load_map(NAME, 2, 1, "up")
        n = crit(w)
        assert n is not None and not w.beaten(n) and w.interact() == [("trainer", n)]
        w.beat_trainer(n, 0)
        assert w.beaten(n) and crit(w) is None  # and never twice without leaving
    v = again(w)                                # (a save made on its map is a way in like any other)
    assert crit(v) is not None


# ---------------------------------------------------------------- trainers
DUEL = ["|.....", "|.....", "|.....",
        "npc ash 2 0 down drifter Drifter Ash",
        "  sight 0",
        "  team Yipper 5",
        "  after Good fight.",
        "  won -rematch rep.town+1",
        "  back rematch",
        "  team Yipper 9 Claw Snarl",
        "  team Glowrat 9"]


def test_back_makes_a_beaten_trainer_fight_again_with_the_team_after_it():
    m = parsed(DUEL)
    n = m["npcs"][0]
    assert n["team"] == [("Yipper", 5)] and n["team2"] == [("Yipper", 9, ["Claw", "Snarl"]), ("Glowrat", 9)]
    w = on(DUEL, 2, 1)
    ash = crit(w, "ash")
    assert [(x.species, x.level) for x in w.trainer_team(ash)] == [("Yipper", 5)]
    w.beat_trainer(ash, 0)
    assert w.beaten(ash) and w.interact()[0][:2] == ("text", ["Good fight."])
    w.flags.add("rematch")
    assert w.beaten(ash)                        # not before you walk in again
    w.load_map(NAME, 2, 1, "up")
    ash = crit(w, "ash")
    assert not w.beaten(ash) and w.interact() == [("trainer", ash)]
    assert [(x.species, x.level) for x in w.trainer_team(ash)] == [("Yipper", 9), ("Glowrat", 9)]
    w.beat_trainer(ash, 0)
    assert w.beaten(ash) and "rematch" not in w.flags and w.rep["town"] == 2
    assert crit(w, "ash") is ash and w.interact()[0][:2] == ("text", ["Good fight."])    # a person stays


def test_a_trainer_with_no_second_team_comes_back_with_the_first():
    lines = [ln for ln in DUEL if "9" not in ln]
    w = on(lines, 2, 1, flags=("beat:ash", "rematch"))
    ash = crit(w, "ash")
    assert not w.beaten(ash)
    assert [(x.species, x.level) for x in w.trainer_team(ash)] == [("Yipper", 5)]


def test_someone_who_is_back_fights_once_however_long_you_stay():
    """A trainer with a sight line and a condition nothing ends: one fight a visit, so they can
    always be walked past afterwards."""
    lines = [ln.replace("sight 0", "sight 2") for ln in DUEL if "won" not in ln]
    w = on(lines, 1, 2, "right", flags=("beat:ash", "rematch"))
    ev = w.press("right")                       # into their line
    ash = crit(w, "ash")
    assert ("trainer", ash) in ev and not w.beaten(ash)
    w.beat_trainer(ash, 0)
    assert "rematch" in w.flags and w.beaten(ash)       # still posted, and still done for today
    w.load_map(NAME, 1, 2, "right")
    assert not w.beaten(crit(w, "ash"))


def test_a_save_made_where_a_trainer_who_is_back_stood_loads_with_them_a_step_ahead():
    w = on(DUEL, 2, 1, flags=("beat:ash",))
    w.npcs[0]["y"] = 1                          # (they had walked up to someone, a visit ago)
    w.px, w.py = 2, 0
    w.flags.add("rematch")
    v = again(w)
    ash = crit(v, "ash")
    assert (v.px, v.py) == (2, 0) and (ash["x"], ash["y"]) == (2, 1) and not v.beaten(ash)


def test_a_bosss_tier_is_the_tries_its_first_win_took_whatever_a_rematch_brings():
    w = on(DUEL + ["  boss"], 2, 1)
    ash = crit(w, "ash")
    w.lost_to(ash)
    w.beat_trainer(ash, 0)
    assert w.tier("ash") == 2
    w.flags.add("rematch")
    w.load_map(NAME, 2, 1, "up")
    ash = crit(w, "ash")
    assert not w.beaten(ash) and w.tier("ash") == 2     # back, and still the boss you beat
    w.lost_to(ash)
    w.lost_to(ash)
    w.beat_trainer(ash, 0)
    assert w.tier("ash") == 2 and again(w).tier("ash") == 2


def test_a_wild_boss_has_a_tier_like_any_boss():
    w = on(YARD + ["  boss"], 2, 1)
    n = crit(w)
    assert w.tier("chain") == 0
    w.lost_to(n)
    w.lost_to(n)
    w.beat_trainer(n, 0)
    assert w.tier("chain") == 3 and w.allows("tier.chain>=2")


# ---------------------------------------------------------------- the fight itself (battle.py)
def fight(w, n):
    return Battle(w.party, w.trainer_team(n), w.rnd, trainer=n, bag=w.bag)


def test_a_critter_on_its_tile_is_fought_by_wild_rules_with_an_opening_line_of_its_own():
    from dbound.battle import ENEMY
    w = on(YARD, 2, 1)
    n = crit(w)
    bt = fight(w, n)
    assert bt.trainer is None and bt.fixed is n
    said = [e[1] for e in bt.start() if e[0] == "text"]
    assert said[0] == "The Yipper stands its ground!" and not any("scrub" in t for t in said)
    assert bt.name(ENEMY) == "Wild Yipper"
    assert ("text", "You threw a Snare!") in bt.throw("Snare")         # it can be snared
    bt = fight(w, n)
    w.party[0].agi = 999                                                # (faster: the run is sure)
    assert bt.run() == [("sfx", "run"), ("text", "You slipped away!")] and bt.result == "run"


def test_a_critter_on_its_tile_pays_through_its_won_line_not_from_the_scrub():
    w = on(YARD, 2, 1)
    bt = fight(w, crit(w))
    bt.start()
    bt.e.mon.hp = 0
    ev = []
    bt.check_faints(ev)
    assert bt.result == "win" and bt.caps_won == 0
    assert not any(e[0] == "text" and "caps" in e[1] for e in ev)
    wild = Battle(w.party, [w.make_wild("Yipper", 4)], w.rnd, bag=w.bag)   # the scrub still pays
    wild.start()
    wild.e.mon.hp = 0
    ev = []
    wild.check_faints(ev)
    assert wild.fixed is None and wild.caps_won == data.WILD_CAPS * 4
    assert ("text", "You found %d caps in the scrub." % wild.caps_won) in ev


def test_a_person_with_a_team_is_still_a_trainer_to_the_battle():
    w = on(DUEL, 2, 1)
    ash = crit(w, "ash")
    bt = fight(w, ash)
    assert bt.trainer is ash and bt.fixed is None
    assert bt.start()[0] == ("text", "Drifter Ash squares up!")


# ---------------------------------------------------------------- through the controller
# (a Lv2 Yipper that only snarls: the Lv5 starter wins by pressing A)
PEN = YARD[:4] + ["  critter Yipper 2 Snarl",
                  "  before The Yipper bares|its teeth.",
                  "  after It limps off into|the scrub.",
                  "  won +yard_clear caps+25",
                  "  caught +kept",
                  "  lost karma-1"]


def to_menu(app):
    """Face the critter, press A and read on to the battle menu: -> the pages on the way."""
    seen = []
    press(app, "a")
    for _ in range(60):
        settle(app)
        seen += read_on(app)
        if app.mode == "battle" and app.bstate == "menu":
            return seen
    raise AssertionError("the battle menu never came up")


def mash(app, limit=300):
    """A, again and again (FIGHT, the first move, every page) until you are back on the map:
    -> every page on the way."""
    seen = []
    for _ in range(limit):
        settle(app)
        if app.page is not None:
            seen += leaves(app)
        elif app.mode == "world" and not app.q:
            return seen
        press(app, "a")
    raise AssertionError("still not back on the map")


def test_facing_a_critter_and_pressing_a_says_its_line_and_starts_a_wild_fight():
    app, vm = app_on(PEN, 2, 1)
    seen = to_menu(app)
    assert seen[:2] == ["The Yipper bares / its teeth.", "The Yipper stands its / ground!"], seen
    assert app.bt.fixed["id"] == "chain" and app.bt.trainer is None
    assert app.w.stats.get("wild") == 1 and "trainer" not in app.w.stats
    assert "battle chain Yipper Lv2" in log_of(vm)


def test_a_critter_with_nothing_to_say_just_fights():
    app, vm = app_on(YARD, 2, 1)
    assert to_menu(app)[0] == "The Yipper stands its / ground!"


def test_winning_sends_it_off_for_good_with_its_after_and_won_lines():
    app, vm = app_on(PEN, 2, 1)
    w = app.w
    caps = w.caps
    to_menu(app)
    seen = mash(app)
    assert "Wild Yipper went down!" in seen and "It limps off into / the scrub." in seen, seen
    assert not any("scrub." in p and "caps" in p for p in seen)        # no caps out of the scrub
    assert app.mode == "world" and crit(w) is None and "beat:chain" in w.flags
    assert "yard_clear" in w.flags and w.caps == caps + 25
    assert w.stats["win"] == 1 and "wildcaps" not in w.stats
    press(app, "up")
    assert (w.px, w.py) == (2, 0)               # the way it stood in is free


def test_snaring_it_runs_its_caught_line_and_it_joins_you():
    app, vm = app_on(PEN, 2, 1)
    w = app.w
    to_menu(app)
    app.bt.catch_roll = lambda m, factor: (True, 3)                     # (the snare holds)
    press(app, "down", "a", "a")                # BAG, the Snare
    seen = mash(app)
    assert "Snared! Yipper is yours!" in seen and "Yipper joined your / party!" in seen, seen
    assert [m.species for m in w.party] == ["Gilla", "Yipper"]
    assert "kept" in w.flags and "yard_clear" not in w.flags and "beat:chain" in w.flags
    assert app.mode == "world" and crit(w) is None and w.stats["caught"] == 1


def test_running_from_it_leaves_it_on_its_tile():
    app, vm = app_on(PEN, 2, 1)
    w = app.w
    to_menu(app)
    w.party[0].agi = 999
    press(app, "down", "right", "a")            # RUN
    seen = mash(app)
    assert "You slipped away!" in seen, seen
    assert app.mode == "world" and crit(w) is not None and "beat:chain" not in w.flags
    assert w.stats["run"] == 1 and not w.beaten(crit(w))


def test_losing_to_it_is_counted_and_it_still_stands_when_you_come_back():
    app, vm = app_on(YARD[:4] + ["  critter Clawmaw 30", "  lost karma-1"], 2, 1)
    w = app.w
    w.party[0].hp = 1
    to_menu(app)
    seen = mash(app)
    assert "...You wake up on a cot / back in town." in seen, seen
    assert w.map != NAME and w.stats["lost:chain"] == 1 and w.karma == -1 and "beat:chain" not in w.flags
    w.load_map(NAME, 2, 1, "up")
    assert crit(w) is not None


def test_a_fight_can_finish_a_job_and_the_screen_says_so():
    lines = YARD[:4] + ["  critter Yipper 2 Snarl", "  won done.census"]
    app, vm = app_on(lines, 2, 1, flags=("job:census",))
    to_menu(app)
    seen = mash(app)
    assert "Job done: / Doc's Census" in seen and "..." not in seen, seen    # (and no word from it)
    assert "done:census" in app.w.flags and "levelup" in vm.audio.played


def test_a_trainer_who_is_back_fights_with_the_second_team_and_then_talks_again():
    lines = [ln.replace("Yipper 9 Claw Snarl", "Yipper 2 Snarl") for ln in DUEL if "Glowrat" not in ln]
    app, vm = app_on(lines, 2, 1, flags=("beat:ash", "rematch"))
    w = app.w
    seen = to_menu(app)
    assert seen[:2] == ["Drifter Ash: Let's / battle!", "Drifter Ash squares up!"], seen
    assert app.bt.trainer["id"] == "ash" and app.bt.e.mon.level == 2
    seen = mash(app)
    assert "You beat Drifter Ash!" in seen and "Drifter Ash: Good fight." in seen, seen
    assert "rematch" not in w.flags and w.beaten(crit(w, "ash")) and w.stats["trainer"] == 1
    press(app, "a")
    assert pages_of(app) == ["Drifter Ash: Good fight."]


# ---------------------------------------------------------------- its picture on the map
def test_a_critter_on_its_tile_is_drawn_as_an_animal_not_as_a_person():
    """The look "critter" is drawn by hand in portraits.txt, three ways round like every look."""
    from dbound.book import Book
    book = Book("portraits.txt")
    assert "critter" in art.LOOKS
    rows = book.block(REPO, "look:critter")
    assert rows and len(rows) == 48 and all(len(r) == 16 and set(r) <= set(".0123hb") for r in rows), rows
    art.PIXELS = lambda key: book.block(REPO, key)
    try:
        art._spr_cache.clear()
        runs = {f: art.sprite_runs("critter", f) for f in ("down", "up", "left", "right")}
        assert len(set(runs.values())) == 4     # each way round is its own picture
        assert runs["down"] != art.sprite_runs("drifter", "down")
    finally:
        art.PIXELS = None
        art._spr_cache.clear()


def test_the_map_screen_draws_the_critter_with_that_look():
    app, vm = app_on(YARD, 2, 1)
    assert ("critter", "down", 0) in art._spr_cache
    art._spr_cache.clear()
    app.w.beat_trainer(crit(app.w), 0)
    app.redraw()
    assert ("critter", "down", 0) not in art._spr_cache     # gone from the screen with it


# ---------------------------------------------------------------- the save checker
def test_the_save_checker_tells_a_critter_on_a_tile_from_a_trainer():
    sys.path.insert(0, os.path.join(HERE, "..", "tools"))
    import evaluate_save as ev
    import talk_check                           # (it mounts the game's own card when first loaded)
    card = Plus(YARD + ["  won +yard_clear", "  caught +kept", "  lost +bitten", "  boss"])
    door = "warp 4 4 Clinic 4 5 up\n"           # (with a road to it from Peebles: saves say where they are)
    assert card.maps.count(door) == 1
    card.maps = card.maps.replace(door, door + "warp 1 1 Proving_Ground 2 2 up\n")
    world.mount(card)
    try:
        ev.MAPS = world.all_maps()
        w = World(seed=5)
        w.give_starter("Gilla")
        w.load_map(NAME, 2, 1, "up")
        d = json.loads(json.dumps(w.to_dict()))
        found, v = ev.check_save(d)
        assert not [t for lv, t in found if lv != ev.OK], found
        told = "\n".join(ev.describe(d, v))
        assert "still on its tile: Loose Yipper" in told and "Loose Yipper" not in told.split("STORY:")[1].split("\n")[0], told
        w.lost_to(crit(w))
        w.beat_trainer(crit(w), 0)
        d = json.loads(json.dumps(w.to_dict()))
        assert {"beat:chain", "yard_clear", "bitten"} <= set(d["flags"]) and d["n"]["lost:chain"] == 1
        found, v = ev.check_save(d)
        assert not [t for lv, t in found if lv != ev.OK], found       # (its flags and counters are known)
        told = "\n".join(ev.describe(d, v))
        assert "critters met on a tile: Loose Yipper" in told and "still on its tile" not in told, told
        assert "Loose Yipper on try 2" in told, told                  # a wild boss has a tier, too
        assert "0 earned from trainer prizes" in told, told           # and pays no prize
        d["flags"] = sorted(d["flags"] + ["kept"])                    # (what its other line would set)
        assert not [t for lv, t in ev.check_save(d)[0] if lv != ev.OK]
    finally:
        world.mount(REPO)
        ev.MAPS = world.all_maps()


def test_the_save_checker_says_who_is_back_for_another_fight():
    sys.path.insert(0, os.path.join(HERE, "..", "tools"))
    import evaluate_save as ev
    import talk_check                           # (it mounts the game's own card when first loaded)
    card = Plus(DUEL + ["npc chain 4 0 down critter Loose Yipper", "  critter Yipper 4 Claw",
                        "  back hunt", "  won -hunt caps+50"])
    door = "warp 4 4 Clinic 4 5 up\n"
    card.maps = card.maps.replace(door, door + "warp 1 1 Proving_Ground 2 2 up\n")
    world.mount(card)
    try:
        ev.MAPS = world.all_maps()
        w = World(seed=5)
        w.give_starter("Gilla")
        w.load_map(NAME, 2, 2, "up")
        w.beat_trainer(crit(w, "ash"), 0)
        w.beat_trainer(crit(w), 0)
        d = json.loads(json.dumps(w.to_dict()))
        told = "\n".join(ev.describe(d, ev.check_save(d)[1]))
        assert "Drifter Ash" in told.split("trainers beaten:")[1].split("\n")[0], told
        assert "critters met on a tile: Loose Yipper" in told and "back for" not in told, told
        d["flags"] = sorted(d["flags"] + ["hunt"])                    # the hunt is posted again
        told = "\n".join(ev.describe(d, ev.check_save(d)[1]))
        assert "back for another fight when you next walk in: Loose Yipper\n" in told + "\n", told
        d["flags"] = sorted(d["flags"] + ["rematch"])
        told = "\n".join(ev.describe(d, ev.check_save(d)[1]))
        assert "back for another fight when you next walk in: Drifter Ash, Loose Yipper\n" in told + "\n", told
        d["flags"] = sorted(f for f in d["flags"] if f != "beat:ash")   # never beaten: not "back"
        told = "\n".join(ev.describe(d, ev.check_save(d)[1]))
        assert "back for another fight when you next walk in: Loose Yipper\n" in told + "\n", told
        assert "still to fight: " in told and "Drifter Ash" in told.split("still to fight: ")[1].split("\n")[0], told
    finally:
        world.mount(REPO)
        ev.MAPS = world.all_maps()


def test_the_balance_tool_does_not_take_a_wild_critter_for_a_trainer():
    import balance_sim as bs
    real = bs.MAPS
    try:
        m = dict(real["Route 41"])
        m["npcs"] = real["Route 41"]["npcs"] + parsed(YARD)["npcs"]
        bs.MAPS = dict(real, **{"Route 41": m})
        assert [n["id"] for _, n in bs.trainers()][:9] == ["sal", "moe", "vex", "wren", "bo", "ines", "volta", "shade", "flo"]
    finally:
        bs.MAPS = real


# ---------------------------------------------------------------- the simulator's scenes
def test_the_simulators_proving_ground_has_a_critter_and_both_scenes_start_in_front_of_it():
    import contextlib, importlib.util, io
    spec = importlib.util.spec_from_file_location("DbScene", os.path.join(HERE, "sim", "DbScene.py"))
    sc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sc)
    m = world.parse_map(list(sc.GROUND))
    n = next(n for n in m["npcs"] if n.get("wild"))
    assert n["back"] and "-" + n["back"] in n["won"].split()       # its own win takes the hunt down
    kinds = set("".join(m["rows"])) | {m["border"]} | {lk[6] for lk in m["locks"].values()}
    assert len(kinds) <= 10, sorted(kinds)
    for name in ("beast", "back"):
        vm = FakeVM()
        vm.storage.files["picoware/dustbound/scenario.txt"] = name
        with contextlib.redirect_stdout(io.StringIO()):
            assert sc.start(vm) is True, name
        w = sc._app.w
        assert w.map == NAME and w.npc_at(*w.facing_xy())["id"] == n["id"], name
        assert (("beat:" + n["id"]) in w.flags) == (name == "back"), name   # beaten once, and back
        assert not w.beaten(w.npc_at(*w.facing_xy())), name
        sc.stop(vm)
    import sim_smoke
    assert {"beast", "back"} <= set(sim_smoke.SCENARIOS)


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); n += 1
    print(n, "fixed encounter tests passed")
