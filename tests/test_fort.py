"""The fort's content (v1.7) played on the real maps and dialogue: captains who trade places, a floor
that burns; the roads each tier opens; both bosses by fight and by talk; the three main endings; all
five jobs."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from test_season import game, listed, meet, read, roads
from test_raiders import YARD
from test_rpg_app import tick
from test_storm import D8, high
from dbound import converse, data
from dbound.battle import ENEMY, PLAYER, Battle, RULES
from dbound.mon import Mon

NORTH = YARD + ("beat:rook", "rook_out")
INSIDE = NORTH + ("beat:harrow", "beat:sabine", "beat:crowe", "beat:maddox", "beat:vane", "vane_talked", "vane_gate")
DONE = INSIDE + ("beat:cinder",)


def crew(rule, foes, me=("Clawmaw",)):
    return Battle([Mon(s, 40, dvs=D8) for s in me], [Mon(s, 40, dvs=D8) for s in foes], high,
                  trainer={"id": "big", "name": "Big One", "boss": True}, bag={}, rule=rule)


def said(ev):
    return " ".join(str(e[1]) for e in ev if e[0] == "text")


# ---------------------------------------------------------------- the two rules
def test_the_captains_trade_places_every_third_turn():
    b = crew("pair", ("Plodshell", "Hornback", "Yipper"))
    assert ("text", RULES["pair"]) in b.start()
    seen = []
    for t in range(1, 10):
        b.e.st["atk"] = 2
        ev = []
        b.arena(ev)
        seen.append(b.e.mon.species)
        assert ("They trade places!" in said(ev)) == (t % 3 == 0)
        assert b.e.st["atk"] == (0 if t % 3 == 0 else 2)            # whoever steps in starts fresh
        assert any(e[0] == "send" and e[1] == ENEMY for e in ev) == (t % 3 == 0)
    assert seen == ["Plodshell"] * 2 + ["Hornback"] * 3 + ["Yipper"] * 3 + ["Plodshell"]


def test_only_a_critter_still_standing_steps_in_and_the_last_one_stays():
    b = crew("pair", ("Plodshell", "Hornback", "Yipper"))
    b.e.party[1].hp = 0
    for _ in range(3):
        b.arena([])
    assert b.e.mon.species == "Yipper"
    b.e.party[0].hp = 0
    for _ in range(3):
        ev = []
        b.arena(ev)
    assert b.e.mon.species == "Yipper" and not ev


def test_nobody_trades_places_over_a_critter_that_just_went_down():
    b = crew("pair", ("Plodshell", "Hornback"), me=("Clawmaw", "Yipper"))
    b.turns, b.need_switch, ev = 2, True, []
    b.arena(ev)
    assert b.turns == 3 and not ev and b.e.mon.species == "Plodshell"


def test_the_floor_burns_whoever_stands_on_it_for_three_turns():
    b = crew("fire", ("Plodshell",), me=("Clawmaw", "Yipper"))
    assert ("text", RULES["fire"]) in b.start()
    for t in (1, 2):
        ev = []
        b.arena(ev)
        assert not ev and not b.p.mon.status
    b.switch(1)                                             # out of the fire: the count starts again
    assert b.p.stay == 1 and b.e.mon.status == "burn" and not b.p.mon.status
    b.arena([])
    assert not b.p.mon.status
    ev = []
    b.arena(ev)
    assert b.p.mon.status == "burn" and ("status", PLAYER) in ev


def test_the_floor_spares_what_glows_and_leaves_other_troubles_alone():
    b = crew("fire", ("Kilnbeak",))
    b.p.mon.status = "poison"
    for _ in range(5):
        ev = []
        b.arena(ev)
        assert not ev
    assert b.p.mon.status == "poison" and not b.e.mon.status


def test_a_wrap_cools_the_feet_for_a_while():
    b = crew("fire", ("Kilnbeak",))
    b.p.stay, b.p.mon.status, b.bag["Cool Wrap"] = 5, "burn", 1
    b.enemy_act = lambda m, ev: None
    b.use_item("Cool Wrap", 0)
    assert b.p.mon.status is None and b.p.stay == 0
    for want in (None, None, "burn"):
        b.arena([])
        assert b.p.mon.status == want


def test_one_sent_in_for_a_fallen_one_is_not_traded_and_has_not_stood_yet():
    b = crew("pair", ("Plodshell", "Hornback", "Yipper"))
    b.turns, b.e.mon.hp, ev = 2, 0, []
    b.check_faints(ev)
    b.arena(ev)
    assert b.turns == 3 and b.e.mon.species == "Hornback" and "trade" not in said(ev)
    b.turns = 5
    b.arena([])
    assert b.e.mon.species == "Yipper"
    b = crew("fire", ("Plodshell", "Hornback"))
    b.e.mon.hp = 0
    b.check_faints([])
    b.arena([])
    assert b.e.stay == 0


# ---------------------------------------------------------------- the dex's words live on the card
def test_every_critter_has_its_words_on_the_card_and_none_in_memory():
    a, w = game()
    for sp in data.DEX:
        t = a.dex_text(sp)
        assert 10 < len(t) <= 96 and data.SPECIES[sp][5] == "", (sp, t)
    assert a.dex_text("Gilla") == a.dex_text("Gilla") != a.dex_text("Tinker")


def test_a_card_that_fails_once_is_asked_again():
    a, w = game()
    st, good = a.vm.storage, a.dex_text("Gilla")
    from dbound import menus
    a._dextext = None
    real, menus.DEXBOOK.block = menus.DEXBOOK.block, lambda s, k: None
    try:
        assert a.dex_text("Gilla") == "..."
    finally:
        menus.DEXBOOK.block = real
    assert a.dex_text("Gilla") == good


# ---------------------------------------------------------------- the roads
def test_both_roads_to_the_marshal_fork_by_how_many_tries_the_last_boss_took():
    for flags, prev, hub, back, long, main, soft, who, bye, nxt in (
            (NORTH, "rook", "Rust Road", "The Crusher", "Slag Hills", "Toll Road", "Subway Tube", "wynn", "Which road", "vane"),
            (INSIDE, "vane", "Parade Ground", "Gatehouse", "Barracks Row", "Main Stair", "Kitchen Passage", "merle",
             "Which way", "cinder")):
        a, w = game(*flags)
        for tier, want in ((1, {long}), (2, {long, main}), (3, {long, main, soft})):
            w.stats["tier:" + prev] = tier
            assert roads(w, hub) - {back} == want, (hub, tier)
            assert ("East" in meet(a, hub, who, bye, "Thanks")) == (tier == 3), (hub, tier)
        w.stats["tier:" + prev] = 1
        w.flags.add("beat:" + nxt)
        assert roads(w, hub) == {back, long, main, soft}, hub


def test_nothing_north_of_the_yards_opens_early():
    a, w = game(*YARD)
    assert "Rust Road" not in roads(w, "The Crusher") and "fort_call" not in listed(a, "inbox")
    w.flags.update(("beat:rook", "rook_out"))
    assert "Rust Road" in roads(w, "The Crusher") and "fort_call" in listed(a, "inbox")
    four = ("harrow", "sabine", "crowe", "maddox")
    for who in four:
        assert "Gatehouse" not in roads(w, "Fort Yard"), who
        w.flags.add("beat:" + who)
    assert "Gatehouse" in roads(w, "Fort Yard") and "Parade Ground" not in roads(w, "Gatehouse")
    w.flags.add("beat:vane")
    assert "Parade Ground" in roads(w, "Gatehouse")


def test_the_courier_post_goes_to_gate_camp_once_you_have_been_there():
    a, w = game(*NORTH + ("done:relayline",))
    read(a, "term_gate", "gate_board")
    read(a, "term_barter", "post", "Further out", "West", "Queensgate")
    assert w.map == "Queensgate" and not w.blocked(w.px, w.py)


def test_the_teachers_know_when_their_lesson_is_over_and_give_their_things_once():
    for where, who, boss, before, after in (("Subway Tube", "ansa", "vane", "Two captains, one line", "met the captains"),
                                            ("Kitchen Passage", "osric", "cinder", "over my ovens", "stood in the Marshal's")):
        for over in (False, True):
            a, w = game(*NORTH + (("beat:" + boss,) if over else ()))
            t = meet(a, where, who)
            assert (before in t) != over and (after in t) == over, who
        assert who + "_gift" in w.flags, who
        n = sum(w.bag.values())
        meet(a, where, who)
        assert sum(w.bag.values()) == n, who


# ---------------------------------------------------------------- the lieutenants and the captains
def test_two_lieutenants_can_be_talked_home_by_what_you_did_before():
    a, w = game(*[f for f in NORTH if f != "rook_out"])
    assert "Says who?" in meet(a, "Fort Yard", "harrow", "[Rook]", "come back")
    w.flags.add("rook_trade")
    meet(a, "Fort Yard", "harrow", "[Rook]")
    assert {"beat:harrow", "passed:harrow"} <= set(w.flags)
    assert "I'd have heard" in meet(a, "Fort Yard", "sabine", "[Lastgreen]", "come back")
    w.flags.add("done:early")
    meet(a, "Fort Yard", "sabine", "[Lastgreen]")
    assert "passed:sabine" in w.flags
    assert "one bag" in meet(a, "Fort Yard", "harrow") and "my shoes" in meet(a, "Fort Yard", "sabine")


def test_the_captains_step_aside_for_a_yard_that_walked_home():
    four = ("beat:harrow", "beat:sabine", "beat:crowe", "beat:maddox")
    a, w = game(*NORTH + four)
    meet(a, "Gatehouse", "vane", "[Yard]", "Not today")
    assert w.map == "Fort Yard" and not w.blocked(w.px, w.py) and "beat:vane" not in w.flags
    a, w = game(*NORTH + four + ("passed:harrow", "passed:sabine"))
    meet(a, "Gatehouse", "vane", "[Yard]")
    assert {"beat:vane", "passed:vane"} <= set(w.flags) and "vane_after" in listed(a, "inbox")


def test_the_captains_can_be_fought_and_get_one_of_three_answers():
    for pick, flag, k in (("Keep it open", "vane_gate", 1), ("Go home", "vane_home", 1), ("work for me", "vane_mine", -2)):
        a, w = game(*NORTH + ("beat:harrow", "beat:sabine", "beat:crowe", "beat:maddox"))
        w.party[0] = Mon("Clawmaw", 95, w.rnd)
        w.karma = -3
        meet(a, "Gatehouse", "vane", "Out of the way", pick)
        assert "passed:vane" not in w.flags and {"beat:vane", flag, "vane_talked"} <= set(w.flags) and w.karma == k - 3
        assert "vane_after" not in listed(a, "inbox")
        assert meet(a, "Gatehouse", "vane") and meet(a, "Gatehouse", "holt") and w.karma == k - 3


# ---------------------------------------------------------------- Marshal Cinder
def test_the_marshal_hears_his_own_people_or_reads_three_papers():
    a, w = game(*INSIDE)
    t = meet(a, "War Room", "cinder", "[Raiders]", "[Papers]", "no use if", "About you", "need to think")
    assert "don't know you" in t and "bring paper" in t and "beat:cinder" not in w.flags
    assert w.map == "Union Terminal" and not w.blocked(w.px, w.py)
    w.rep["raiders"] = 5
    meet(a, "War Room", "cinder", "[Raiders]")
    assert {"beat:cinder", "passed:cinder"} <= set(w.flags) and "end" not in w.flags and "cinder_after" in listed(a, "inbox")
    for more, line in ((("job:proof",), "reads the count first"), (("job:proof", "done:proof", "echo:hung_papers"), "Hung on a nail"),
                       ((), "reads the count first")):
        a, w = game(*INSIDE + ("p_count", "p_wall", "p_cellar") + more)
        assert line in meet(a, "War Room", "cinder", "[Papers]")
        assert {"passed:cinder", "done:proof"} <= set(w.flags)


def test_the_marshal_can_be_fought_and_there_are_three_ways_to_end_it():
    for pick, flag, k, slide in (("Send them home", "cinder_broken", 1, "a blanket each"),
                                 ("[Raiders] Share", "cinder_peace", 2, "forty kinds of soup"),
                                 ("follow me now", "cinder_led", -3, "took the chair")):
        a, w = game(*INSIDE)
        w.party[0] = Mon("Clawmaw", 95, w.rnd)
        w.karma, w.rep["raiders"] = -3, 2
        t = meet(a, "War Room", "cinder", "About you", "open it myself", pick)
        assert "passed:cinder" not in w.flags and {"beat:cinder", flag, "end"} <= set(w.flags) and w.karma == k - 3, pick
        assert slide in t and sum(s in t for s in ("a blanket each", "forty kinds of soup", "took the chair")) == 1, pick
        assert "cinder_after" not in listed(a, "inbox") and meet(a, "War Room", "cinder")


def test_a_shared_table_needs_the_raiders_trust_and_the_question_keeps():
    a, w = game(*DONE)
    t = read(a, "inbox", "cinder_after", "[Raiders]", "Peebles first")
    assert "count their knives" in t and "Read your messages" in t and "end" not in w.flags
    assert "cinder_after" in listed(a, "inbox") and "raise_call" in listed(a, "inbox")
    w.flags.update(("job:raise", "done:raise", "raise_open"))
    assert "raised it again" in read(a, "inbox", "cinder_after", "Peebles first")
    t = read(a, "inbox", "cinder_after", "Send them home")
    assert "key outside" in t and "end" in w.flags


def test_a_courier_who_fought_every_raider_can_still_earn_the_shared_table():
    a, w = game(*DONE)
    w.rep["raiders"] = -20
    assert "The cook" in read(a, "inbox", "cinder_after", "[Raiders]", "Peebles first")
    meet(a, "Mess Hall", "barnaby", "Leave it shut", "Out. Don't")
    read(a, "inbox", "cinder_after", "[Raiders]")
    assert {"cinder_peace", "end"} <= set(w.flags)
    a, w = game(*DONE + ("done:cold", "echo:bad_soup"))
    w.rep["raiders"] = -20
    assert "a nail on a board" in read(a, "inbox", "cinder_after", "[Raiders]", "Peebles first")


def test_people_know_when_the_marshal_is_beaten():
    a, w = game(*DONE)
    t = read(a, "term_gate", "gate_board") + meet(a, "Rust Road", "wynn", "Who runs", "Thanks") + \
        meet(a, "Parade Ground", "merle", "What's he like", "Thanks") + meet(a, "Stockade", "adair", "Give me")
    for s in ("Forty-one", "Two captains under him", "Polite", "They lock up"):
        assert s not in t, s
    for s in ("Three waiting", "Nobody runs it", "dropped the bucket", "doors are open"):
        assert s in t, s


def test_the_critters_slide_always_says_something():
    from dbound.talk import test as holds
    a, w = game()
    lines = [ln for ln in converse.ENDING.block(a.vm.storage, "ending2") if "dex" in ln.split("]")[0]]
    for n in (1, 7, 8, 37, 38, 39, 44):
        w.flags = type(w.flags)("own:" + sp for sp in data.DEX[:n])
        assert sum(holds(w, ln[1:].split("]")[0]) for ln in lines) == 1, n


def test_the_ending_knows_who_was_never_fought_in_raider_country():
    for four in (True, False):
        a, w = game(*DONE + (("passed:ash", "passed:rook", "passed:vane", "passed:cinder") if four else ()))
        t = read(a, "inbox", "cinder_after", "Send them home")
        assert ("four people were in" in t) == four and "getting to it" in t


# ---------------------------------------------------------------- the jobs
def test_three_papers_go_on_a_nail_or_to_his_face():
    a, w = game(*INSIDE)
    assert "proof_board" not in listed(a, "term_gate")
    meet(a, "Queensgate", "reed", "drawing", "the rest be", "See you")
    assert {"job:proof", "p_wall"} <= set(w.flags)
    assert "don't have all three" in read(a, "term_gate", "proof_board", "[Three papers]")
    assert "takes a copy" in read(a, "term_barter", "rook_log")
    assert "takes a copy" not in read(a, "term_barter", "rook_log")
    meet(a, "The Cellar", "tins", "Open one", "Write down")
    assert w.stats["papers"] == 3
    r = w.rep.get("raiders", 0)
    read(a, "term_gate", "proof_board", "[Three papers]")
    assert {"done:proof", "echo:hung_papers"} <= set(w.flags) and w.rep["raiders"] == r + 2
    assert "on a nail" in read(a, "term_gate", "proof_board") and w.rep["raiders"] == r + 2


def test_the_papers_can_still_be_hung_after_the_marshal_was_fought():
    a, w = game(*DONE + ("job:proof", "p_wall", "p_count"))
    meet(a, "The Cellar", "tins", "Write down")
    read(a, "term_gate", "proof_board", "[Three papers]")
    assert "done:proof" in w.flags


def test_a_shut_cold_box_and_no_round_tins():
    a, w = game(*NORTH)
    meet(a, "Mess Hall", "barnaby", "Taste", "Keep looking", "Leave it shut", "Boil it", "Give me a minute")
    assert w.party[0].status == "poison" and "cold_box" in w.flags and "done:cold" not in w.flags
    k = w.karma
    meet(a, "Mess Hall", "barnaby", "Out. Don't")
    assert "done:cold" in w.flags and w.has_note("food") and w.karma == k + 1
    assert "Sixty breakfasts" in meet(a, "Mess Hall", "barnaby") and w.karma == k + 1
    a, w = game(*NORTH)
    meet(a, "Mess Hall", "barnaby", "Leave it shut", "only raiders")
    assert "echo:bad_soup" in w.flags and w.karma == -2 and "potatoes" in meet(a, "Mess Hall", "barnaby")


def test_clear_water_is_not_clean_water():
    a, w = game(*NORTH)
    meet(a, "Stockade", "adair", "It'll settle", "clean cloth", "lemon", "Plain bleach", "Drink up")
    assert w.party[0].status == "poison" and {"done:drops", "echo:eight_drops"} <= set(w.flags) and w.has_note("bleach")
    a, w = game(*NORTH)
    w.caps = 200
    meet(a, "Stockade", "adair", "clean cloth", "firewood")
    assert {"done:drops", "echo:boiled_barrel"} <= set(w.flags) and w.caps == 50
    n = dict(w.bag)
    meet(a, "Stockade", "adair")
    assert w.bag == n


def test_listening_is_a_skill_and_posy_sleeps():
    a, w = game(*NORTH)
    meet(a, "Aid Tent", "noor", "bad bits", "help somebody", "Does it stop", "Thank you")
    assert w.has_note("stress")
    k = w.karma
    meet(a, "Queensgate", "posy", "Go to bed")
    assert w.karma == k and "posy_heard" not in w.flags
    meet(a, "Queensgate", "posy", "keep watch")
    assert w.karma == k + 1 and "I slept" in meet(a, "Queensgate", "posy") and w.karma == k + 1


def test_thirty_kinds_and_something_that_marches():
    a, w = game(*NORTH + ("done:census", "done:census2", "done:census3"))
    read(a, "term_clinic", "census_desk", "Thirty")
    assert "Not thirty" in read(a, "term_clinic", "census_desk") and "census_30" not in listed(a, "inbox")
    for sp in data.DEX[:30]:
        w.flags.add("own:" + sp)
    assert "census_30" in listed(a, "inbox")
    w.load_map("Slag Hills", 1, 1, "down")
    assert not any(n["id"] == "crown" for n in w.npcs)
    read(a, "term_clinic", "census_desk")
    assert {"done:census4", "hunt_crown"} <= set(w.flags) and "census_30" not in listed(a, "inbox")
    r = w.rep["town"]
    read(a, "term_clinic", "census_desk")
    assert w.rep["town"] == r
    w.party[0] = Mon("Clawmaw", 95, w.rnd)
    c = w.caps
    meet(a, "Slag Hills", "crown")
    assert "hunt_crown" not in w.flags and w.caps == c + 300


def ruin(*more):
    a, w = game(*DONE + more)
    w.load_map("Peebles", 1, 1, "down")
    assert any(n["id"] == "ruin" for n in w.npcs)
    read(a, "inbox", "raise_call")
    assert "job:raise" in w.flags and "raise_call" not in listed(a, "inbox")
    hp = w.party[0].hp
    meet(a, "Peebles", "ruin", "Dive in", "Dry it", "Gear on")
    assert w.party[0].hp < hp and "raise_clear" in w.flags and w.has_note("cleanup")
    return a, w


def test_friends_raise_a_house_again():
    a, w = ruin("door_wen", "done:early", "done:proof", "job:proof", "job:early", "met_marrow")
    c = w.caps
    meet(a, "Queensgate", "reed", "[Proof]")
    meet(a, "Felicity", "wen", "[Friend]")
    meet(a, "Schoolhouse", "amity", "[Nine minutes]")
    assert w.caps == c and w.stats["hands"] == 3
    assert "It's out" in meet(a, "Queensgate", "reed", "the rest be", "See you")
    assert "SEE IT RING" in meet(a, "Felicity", "wen")
    meet(a, "Peebles", "ruin", "whoever needs it")
    assert {"done:raise", "raise_open"} <= set(w.flags)
    w.load_map("Peebles", 1, 1, "down")
    ids = {n["id"] for n in w.npcs}
    assert "ruin" not in ids and "newroof" in ids


def test_strangers_can_be_paid_to_help():
    a, w = ruin("met_marrow")
    w.caps = 750
    assert "really for" in meet(a, "Queensgate", "reed", "[Proof]", "I can pay") and "job:proof" in w.flags
    meet(a, "Felicity", "wen", "[Friend]", "Timber")
    meet(a, "Schoolhouse", "amity", "[Nine", "for the cart")
    assert w.caps == 0
    meet(a, "Peebles", "ruin", "same house")
    assert {"done:raise", "raise_same"} <= set(w.flags) and w.caps == 300


def test_the_same_people_can_still_be_asked_about_their_own_troubles():
    a, w = ruin("met_marrow", "job:doors")
    meet(a, "Felicity", "wen", "Never mind", "Face Wen")
    assert "door_wen" in w.flags
    meet(a, "Schoolhouse", "amity", "Something else", "I'll be back")
    assert "job:early" in w.flags
    w.bag["Trail Mix"] = 2
    meet(a, "Schoolhouse", "amity", "Trail Mix")
    assert "raise_hands" in w.flags and not w.bag.get("Trail Mix")
    meet(a, "Queensgate", "reed", "drawing", "See you")
    assert "p_wall" in w.flags


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_") and getattr(f, "__module__", "") == __name__:
            f(); n += 1
    print(n, "fort tests passed")
