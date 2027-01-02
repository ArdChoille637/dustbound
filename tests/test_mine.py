"""The underground's content (v1.5) played on the real maps and dialogue: the roads each tier opens,
the three chapters by fight and by talk, and all eight jobs with their endings."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from test_season import game, listed, meet, read, roads
from test_rpg_app import drive, text, tick
from dbound import data, world

PANS = ("beat:vex", "beat:volta", "beat:brine", "storms", "beat:quill", "quill_open")
GLASS = PANS + ("beat:sura", "sura_talked", "sura_both")
MINE = GLASS + ("met_marrow", "beat:dell", "dell_talked", "dell_up")


# ---------------------------------------------------------------- the roads
def test_every_road_east_forks_by_how_many_tries_the_last_boss_took():
    for flags, prev, hub, back, long, main, soft, who, bye, nxt in (
            (PANS, "quill", "River's Edge", "Hilltop Camp", "Mudflat", "Trade Road", "Towpath", "nim", "I'm ready", "sura"),
            (GLASS, "sura", "Plant Gate", "Caravan Ring", "Shard Ridge", "Ore Road", "Slag Walk", "una", "Thanks", "dell"),
            (MINE, "dell", "Mine Level 1", "Felicity", "Old Drift", "Rail Cut", "Air Shaft", None, None, "brack")):
        a, w = game(*flags)
        for tier, want in ((1, {long}), (2, {long, main}), (3, {long, main, soft})):
            w.stats["tier:" + prev] = tier
            assert roads(w, hub) - {back} == want, (hub, tier)
            if who:
                said = meet(a, hub, who, "Which road", bye)
                assert ("South" in said) == (tier == 3), (hub, tier, said)
        w.stats["tier:" + prev] = 1
        w.flags.add("beat:" + nxt)
        assert roads(w, hub) == {back, long, main, soft}, hub


def test_nothing_east_of_the_mesa_opens_early():
    a, w = game(*PANS[:4])
    assert "River's Edge" not in roads(w, "Hilltop Camp")
    w.flags.add("beat:quill")
    assert "River's Edge" in roads(w, "Hilltop Camp") and "Plant Gate" not in roads(w, "Caravan Ring")
    w.flags.add("beat:sura")
    assert "Plant Gate" in roads(w, "Caravan Ring") and "Mine Level 1" not in roads(w, "Felicity")
    w.flags.add("met_marrow")
    assert "Mine Level 1" in roads(w, "Felicity")
    assert roads(w, "Mine Level 1") == {"Felicity"}
    assert "Moe's Claim" not in roads(w, "Deep Vein") and "Deep Vein" not in roads(w, "Moe's Claim")
    w.flags.add("beat:brack")
    assert "Moe's Claim" in roads(w, "Deep Vein") and "Deep Vein" in roads(w, "Moe's Claim")


def test_every_dry_road_can_be_crossed_on_the_water_in_a_courier():
    """From any way in to any way out, or to shade, in fewer steps than the warning comes at."""
    from dbound.world import DIRS, World, all_maps
    for name, m in all_maps().items():
        if "dry" not in m:
            continue
        w = World(seed=1)
        w.load_map(name, 0, 0, "up")
        w.npcs = []
        land = [(to[1], to[2]) for o in all_maps().values() for to in o["warps"].values() if to[0] == name]
        for at in land:
            far, todo, seen = {}, [(at, 0)], {at}
            for (x, y), n in todo:
                far[x, y] = n
                for dx, dy in DIRS.values():
                    c = (x + dx, y + dy)
                    if c not in seen and data.TILES[w.tile(*c)][1]:
                        seen.add(c)
                        todo.append((c, n + 1))
            ways = [far[e] for e in m["warps"]]
            assert max(ways) <= world.WATER - 15, (name, at, ways)


# ---------------------------------------------------------------- chapter 5: the pan
def test_quills_letter_and_a_runner_brought_home_talk_sura_round():
    a, w = game(*PANS)
    assert "letter_ask" in listed(a, "inbox")
    read(a, "inbox", "letter_ask", "I'll carry it")
    assert "job:letter" in w.flags and "letter_ask" not in listed(a, "inbox")
    assert "Bring Dace home" in meet(a, "Sura's Tent", "sura", "[Letter]", "We settle it now", "Listen")
    assert "passed:sura" not in w.flags                         # no Dace, no talk: it came to a fight
    a, w = game(*PANS + ("job:letter", "done:pan", "dace_safe"))
    meet(a, "Sura's Tent", "sura", "[Letter]")
    assert {"beat:sura", "passed:sura", "done:letter"} <= set(w.flags) and w.tier("sura") == 1
    assert "sura_after" in listed(a, "inbox")
    read(a, "inbox", "sura_after", "Trust your own")
    assert "sura_eyes" in w.flags and "sura_after" not in listed(a, "inbox")


def test_a_letter_that_comes_after_the_fight_is_still_read():
    a, w = game(*PANS + ("job:letter",))
    meet(a, "Sura's Tent", "sura", "Then let's settle", "Listen")
    assert {"done:letter", "sura_both"} <= set(w.flags) and "echo:sura_letter" not in w.flags


def test_a_courier_who_passed_dace_gets_no_hearing():
    a, w = game(*PANS + ("job:letter",))
    meet(a, "Bone Lick", "dace", "Keep walking", "He'll be fine")
    assert {"fail:pan", "dace_safe"} <= set(w.flags) and w.karma == -2
    assert "tracks" in meet(a, "Sura's Tent", "sura", "[Letter]", "Listen")
    assert "passed:sura" not in w.flags and "beat:sura" in w.flags


def test_heatstroke_wants_shade_and_cooling_and_never_a_long_drink():
    a, w = game(*PANS)
    hp = w.party[0].hp
    meet(a, "Bone Lick", "dace", "whole canteen", "Shade first")
    assert w.party[0].hp < hp and "done:pan" in w.flags and w.has_note("heat")
    w.load_map("Bone Lick", 3, 5, "right")
    assert not [n for n in w.npcs if n["id"] == "dace"]
    w.load_map("Caravan Ring", 1, 3, "right")
    assert [n for n in w.npcs if n["id"] == "dace2"]
    a, w = game(*PANS)
    said = meet(a, "Bone Lick", "dace", "[Whistle]", "Shade first")
    assert "nothing to blow" in said
    a, w = game(*PANS)
    w.bag["Whistle"] = 1
    meet(a, "Bone Lick", "dace", "[Whistle]")
    assert "done:pan" in w.flags and w.karma == 2


# ---------------------------------------------------------------- chapter 6: Felicity
def test_the_ground_shakes_under_the_first_word_with_the_chief():
    a, w = game(*GLASS)
    hp = w.party[0].hp
    meet(a, "Command Post", "marrow", "Run for the door", "I'm on my way")
    assert w.party[0].hp < hp and w.has_note("quake") and "met_marrow" in w.flags
    a, w = game(*GLASS)
    meet(a, "Command Post", "marrow", "Get down", "I'm on my way")
    assert w.party[0].hp == w.party[0].maxhp and w.karma == 1
    assert "shelf" not in meet(a, "Command Post", "marrow", "I'm on my way")      # once


def test_four_cracked_props_shut_the_shift_down_without_a_fight():
    a, w = game(*GLASS + ("met_marrow",))
    assert "chalk" not in meet(a, "Mine Level 1", "prop_a")
    meet(a, "Command Post", "marrow", "props sound", "I'm on my way")
    assert "Which props" in meet(a, "Mine Level 1", "dell", "[Props]", "Out of the way", "Get everyone")
    a, w = game(*GLASS + ("met_marrow", "job:cracks"))
    for p in "abcd":
        said = meet(a, "Mine Level 1", "prop_" + p)
    assert "all four" in said and w.stats["props"] == 4
    meet(a, "Mine Level 1", "dell", "[Props]")
    assert {"beat:dell", "passed:dell"} <= set(w.flags)
    assert "dell_after" in listed(a, "inbox") and "below_call" in listed(a, "inbox")
    meet(a, "Command Post", "marrow", "I'm on my way")
    assert "done:cracks" in w.flags and w.rep["glass"] == 2


def test_three_doors_and_three_ways_to_knock():
    a, w = game(*GLASS + ("met_marrow", "note:after"))
    assert "door_wen" not in w.flags and meet(a, "Felicity", "wen")
    meet(a, "Command Post", "marrow", "What else", "I'm on my way")
    assert "job:doors" in w.flags and w.has_note("neighbors")
    meet(a, "Felicity", "marit", "crack")
    meet(a, "Felicity", "wen", "SHOUT")
    assert "door_wen" not in w.flags
    meet(a, "Felicity", "wen", "Face Wen")
    meet(a, "Felicity", "ode", "wrist", "offer an arm")
    assert {"door_marit", "door_wen", "door_ode"} <= set(w.flags)
    meet(a, "Command Post", "marrow", "I'm on my way")
    assert "done:doors" in w.flags
    a, w = game(*GLASS + ("met_marrow", "job:doors"))
    assert "pottery" in meet(a, "Felicity", "marit", "crack")         # (not a word about more shaking yet)
    meet(a, "Felicity", "marit", "carry some out")
    assert {"door_marit", "marit_pots"} <= set(w.flags)


def test_a_gas_leak_is_left_and_never_lit():
    a, w = game(*GLASS)
    assert "Orla's House" not in roads(w, "Felicity")
    hp = w.party[0].hp
    meet(a, "Felicity", "orla", "Light the lamp", "find the switch", "No match")
    assert w.party[0].hp < hp and "done:gasleak" in w.flags and w.has_note("gasleak")
    assert "Orla's House" in roads(w, "Felicity")
    w.load_map("Felicity", 1, 3, "right")
    assert not [n for n in w.npcs if n["id"] == "orla"]


def test_the_bat_comes_home_or_goes_free():
    for pick, flag in (("Pick her up", "echo:found_peep"), ("Untie", "echo:freed_peep")):
        a, w = game(*GLASS + ("met_marrow",))
        w.load_map("Mine Level 1", 1, 7, "right")
        assert not [n for n in w.npcs if n["id"] == "peep"]
        meet(a, "Felicity", "linnet")
        assert "job:canary" in w.flags and w.has_note("badair")
        hp = w.party[0].hp
        meet(a, "Mine Level 1", "peep", "Step past")
        assert w.party[0].hp < hp
        meet(a, "Mine Level 1", "peep", pick)
        w.load_map("Mine Level 1", 1, 7, "right")
        assert not [n for n in w.npcs if n["id"] == "peep"], pick
        meet(a, "Felicity", "linnet")
        assert {"done:canary", flag} <= set(w.flags) and "bird" not in w.flags, pick


# ---------------------------------------------------------------- chapter 7: the mine
def rescue(a):
    a.w.flags.add("fan")
    meet(a, "Flooded Level", "ansel", "Knock back")
    meet(a, "Mine Level 2", "bettany", "Press a clean")
    return meet(a, "Mine Level 2", "cobb", "Up you get")


def test_three_drillers_come_home_in_any_order_and_the_roof_holds():
    from itertools import permutations
    how = {"ansel": ("Flooded Level", "Knock back"), "bettany": ("Mine Level 2", "Press a clean"),
           "cobb": ("Mine Level 2", "Up you get")}
    for order in permutations(how):
        a, w = game(*MINE + ("fan",))
        for i, who in enumerate(order):
            assert "done:below" not in w.flags
            meet(a, how[who][0], who, how[who][1])
            w.load_map(how[who][0], *data_spot(how[who][0]))
            assert not [n for n in w.npcs if n["id"] == who]
        assert "done:below" in w.flags and w.rep["glass"] == 6, order
        n = npc(w, "Deep Vein", "brack")
        a.start_battle(w.trainer_team(n), n)
        assert a.bt.rule is None
    a, w = game(*MINE)
    n = npc(w, "Deep Vein", "brack")
    a.start_battle(w.trainer_team(n), n)
    assert a.bt.rule == "cavein"


def npc(w, where, who):
    w.load_map(where, *data_spot(where))
    return next(n for n in w.npcs if n["id"] == who)


def data_spot(where):
    return {"Flooded Level": (1, 3, "right"), "Mine Level 2": (1, 7, "right"), "Deep Vein": (8, 1, "down")}[where]


def test_the_wrong_help_hurts_and_can_be_mended():
    for who, where, wrong, right, note in (
            ("ansel", "Flooded Level", ("Shout", "big beam"), "Knock back", "trapped"),
            ("bettany", "Mine Level 2", ("quick look", "Get her walking"), "Press a clean", "bleeding"),
            ("cobb", "Mine Level 2", ("haul him out", "air moving"), "Up you get", None)):
        a, w = game(*MINE)
        hp = w.party[0].hp
        if who == "cobb":               # (his cure is in another place: the fan)
            meet(a, where, who, *wrong)
            meet(a, where, "fan")
            wrong = ()
        meet(a, where, who, *(wrong + (right,)))
        assert w.party[0].hp < hp and "job:below" in w.flags, who
        assert not note or w.has_note(note), who


def test_brack_can_be_talked_down_by_three_names_and_each_answer_settles_the_mine():
    a, w = game(*MINE)
    assert "They'd have said" in meet(a, "Deep Vein", "brack", "[Three]", "Put the pick", "Close it")
    assert "passed:brack" not in w.flags and "brack_shut" in w.flags and "end" not in w.flags
    a, w = game(*MINE)
    rescue(a)
    meet(a, "Deep Vein", "brack", "[Three]")
    assert {"beat:brack", "passed:brack"} <= set(w.flags) and "end" not in w.flags
    assert "brack_after" in listed(a, "inbox")
    a.seen.clear()
    read(a, "inbox", "brack_after", "Give it")
    assert "brack_shared" in w.flags and "end" not in w.flags and "brack_after" not in listed(a, "inbox")
    a, w = game(*MINE)
    w.karma = -3
    caps = w.caps
    meet(a, "Deep Vein", "brack", "Put the pick", "mine now")
    assert "brack_sold" in w.flags and w.caps >= caps + 800


def test_the_fan_clears_the_short_way_and_the_long_way_needs_none():
    a, w = game(*MINE)
    w.load_map("Mine Level 2", 11, 7, "down")
    assert w.bad_air(11, 8) and w.smells()
    w.load_map("Mine Level 2", 1, 10, "up")
    meet(a, "Mine Level 2", "fan")
    w.load_map("Mine Level 2", 11, 7, "down")
    assert "fan" in w.flags and not w.bad_air(11, 8) and not w.smells()


def test_the_third_census_counts_changed_forms():
    a, w = game(*PANS + ("done:census", "done:census2"))
    read(a, "term_clinic", "census_desk", "fill it")
    assert "job:census3" in w.flags and "census_24" not in listed(a, "inbox")
    w.flags.update("own:" + sp for sp in data.DEX[:24])
    assert "census_24" in listed(a, "inbox")
    read(a, "term_clinic", "census_desk")
    assert "done:census3" in w.flags and w.bag["Field Kit"] == 2


def test_the_courier_post_reaches_the_towns_you_have_reached():
    a, w = game(*PANS + ("done:relayline",))
    read(a, "term_mesa", "post", "Further out", "Hilltop Camp")
    assert w.map == "Hilltop Camp"
    w.flags.update(("beat:sura", "beat:dell"))
    for pick, term in (("Caravan Ring", "term_glass"), ("Felicity", "term_ring")):
        read(a, term, "post", "Further out", "East, over", pick)
        assert w.map == pick and not w.blocked(w.px, w.py)


def test_the_kind_ones_on_the_sheltered_roads_give_their_things_once():
    for who, where, thing in (("reth", "Towpath", "Canteen"), ("bram", "Slag Walk", "Field Kit"), ("isk", "Air Shaft", "Field Kit")):
        a, w = game(*MINE)
        meet(a, where, who)
        n = w.bag.get(thing, 0)
        assert n == 1, who
        meet(a, where, who)
        assert w.bag[thing] == 1, who


# ---------------------------------------------------------------- the same person twice in one visit
def test_nobody_pays_twice_for_one_rescue():
    for where, who, flags, pick in (
            ("Bone Lick", "dace", PANS, "Shade first"),
            ("Felicity", "orla", GLASS + ("met_marrow",), "No match"),
            ("Flooded Level", "ansel", MINE + ("job:below", "out_b", "out_c"), "Knock back"),
            ("Mine Level 2", "bettany", MINE + ("job:below", "out_a", "out_c"), "Press a clean"),
            ("Mine Level 2", "cobb", MINE + ("job:below", "fan", "out_a", "out_b"), "Up you get")):
        a, w = game(*flags)
        meet(a, where, who, pick)
        was = (w.karma, dict(w.bag), dict(w.rep), set(w.flags))
        a.seen.clear()
        tick(a, "a")
        assert drive(a) == [] and a.mode == "world" and a.seen, who
        assert was == (w.karma, w.bag, w.rep, set(w.flags)), who


def test_the_air_comes_before_the_rescuer():
    a, w = game(*MINE + ("job:below",))
    said = meet(a, "Mine Level 2", "cobb", "haul him out", "Call him", "air moving first")
    assert "Now there'd be two of you" in said and "out_c" not in w.flags
    meet(a, "Mine Level 2", "fan")
    meet(a, "Mine Level 2", "cobb", "Up you get")
    assert "out_c" in w.flags


def test_a_boss_who_sends_you_off_lets_you_go():
    for where, who, flags, picks, to in (
            ("Sura's Tent", "sura", PANS + ("job:letter",), ("[Letter]", "bring him home"), "Caravan Ring"),
            ("Mine Level 1", "dell", GLASS + ("met_marrow",), ("[Props]", "count them"), "Mine Level 1"),
            ("Deep Vein", "brack", MINE, ("[Three]", "ask them"), "Mine Level 2"),
            ("Relay Room", "quill", PANS[:4], ("[Go-bag]", "pack one"), "Radio Hill")):
        a, w = game(*flags)
        meet(a, where, who, *picks)
        assert w.map == to and a.bt is None and "beat:" + who not in w.flags, (who, w.map)
        assert not w.blocked(*[(w.px + dx, w.py + dy) for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0))
                               if not w.blocked(w.px + dx, w.py + dy)][0])


def test_nobody_is_buried_when_the_mine_is_shut():
    for flags, word in (((), "until the three are up"), (("done:below",), "They fill the shaft mouth")):
        a, w = game(*MINE + ("beat:brack",) + flags)
        assert word in read(a, "inbox", "brack_after", "Close it")


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_") and getattr(f, "__module__", "") == __name__:
            f(); n += 1
    print(n, "mine tests passed")
