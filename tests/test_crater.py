"""The crater's content (v1.8) played on the real maps and dialogue: the glow; the old party that
comes back in New Game+; the road, the Queen by fight and by picture; the hunts, Volta's second fight,
the last courier; both jobs; the ending in two parts."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from test_rpg_app import tick
from test_season import drive, game, listed, meet, read, roads, text
from test_fort import DONE, crew, said
from dbound import data, talk
from dbound.battle import ENEMY, PLAYER, RULES
from dbound.mon import Mon
from dbound.world import NG_LEVELS, World

LETTERS = (("term_clinic", "mail_a"), ("term_tinroof", "mail_b"), ("term_mesa", "mail_c"), ("term_barter", "mail_d"))


def again(*flags, past=(), karma=0, party=()):
    """Somewhere late in a second run, whose first one ended with these echoes, karma and party."""
    a, w = game(*DONE + flags)
    w.ng, w.past = 1, {"karma": karma}
    w.flags.update("past:" + p for p in past)
    w.crew = list(party)
    return a, w


# ---------------------------------------------------------------- the glow
def test_the_glow_wears_down_what_does_not_glow_and_knocks_nobody_out():
    b = crew("glow", ("Shardwyrm",), me=("Clawmaw",))
    assert ("text", RULES["glow"]) in b.start()
    m, full, ev = b.p.mon, b.p.mon.hp, []
    b.arena(ev)
    assert m.hp == full - m.maxhp // 16 and b.e.mon.hp == b.e.mon.maxhp and "wears" in said(ev)
    m.hp = 2
    b.arena([])
    assert m.hp == 1
    ev = []
    b.arena(ev)
    assert m.hp == 1 and not ev
    b = crew("glow", ("Plodshell",), me=("Halorat",))
    b.arena([])
    assert b.p.mon.hp == b.p.mon.maxhp and b.e.mon.hp < b.e.mon.maxhp


# ---------------------------------------------------------------- the last run's party
def test_new_game_plus_keeps_the_last_party_and_so_does_the_save():
    a, w = game()
    w.party = [Mon("Gilla", 41, w.rnd), Mon("Halorat", 38, w.rnd)]
    w.crew = [("Tinker", 9, ["Zap"])]                       # (the run before that is forgotten)
    want = [(m.species, m.level, list(m.moves)) for m in w.party]
    n = w.new_game_plus()
    assert n.crew == want
    back = World.from_dict(json.loads(json.dumps(n.to_dict())))
    assert back.crew == want
    who = {"id": "x", "crew": True, "team": [("Yipper", 5)]}
    t = back.trainer_team(who)
    assert [(m.species, m.level) for m in t] == [(s, lv + NG_LEVELS) for s, lv, _ in want]
    assert [list(m.moves) for m in t] == [mv for _, _, mv in want]


def test_a_second_run_from_before_1_8_meets_a_stand_in_crew():
    a, w = again()
    d = w.to_dict()
    del d["crew"]
    back = World.from_dict(json.loads(json.dumps(d)))
    assert back.crew == []
    back.load_map("Peebles", 1, 1, "down")
    n = next(n for n in back.npcs if n["id"] == "shade")
    assert [m.species for m in back.trainer_team(n)] == [t[0] for t in n["team"]]


def test_a_crew_with_unknown_names_still_loads():
    a, w = again()
    d = json.loads(json.dumps(w.to_dict()))
    d["crew"] = [["Nobody", 5, "Zap"], ["Tinker", 100, "Old Move", "Zap"], ["Gilla", 7, "Old Move"]]
    back = World.from_dict(d)
    assert [c[0] for c in back.crew] == ["Tinker", "Gilla"]
    t = back.trainer_team({"id": "x", "crew": True, "team": []})
    assert t[0].level == 100 and list(t[0].moves) == ["Zap"] and len(t[1].moves) >= 1


# ---------------------------------------------------------------- the road and the Queen
def test_the_south_gate_opens_when_the_marshal_is_beaten():
    a, w = game(*[f for f in DONE if f != "beat:cinder"])
    south = {"South Trail"}
    assert not south & roads(w, "Peebles")
    w.flags.add("beat:cinder")
    assert south <= roads(w, "Peebles") and roads(w, "South Trail") >= {"Peebles"}
    assert {"South Trail", "Back Fence"} & roads(w, "South Trail") and "South Trail" in roads(w, "Back Fence")
    assert "Hot Fields" in roads(w, "Bone Lick")
    seen, todo = set(), ["Hot Fields"]
    while todo:
        m = todo.pop()
        if m not in seen:
            seen.add(m)
            todo += [x for x in roads(w, m) if x not in ("Peebles", "Bone Lick", "Back Fence")]
    assert {"Hot Fields", "Fernald Camp", "Blockhouse", "Crater Rim", "Glass Crater", "Queen's Hollow"} <= seen


def test_the_queen_can_be_left_alone_after_a_picture_from_far_off():
    a, w = game(*DONE)
    assert "crater_call" in listed(a, "inbox")
    read(a, "inbox", "crater_call")
    meet(a, "Fernald Camp", "fay", "How close", "be back")
    assert {"job:photo", "met_fay"} <= set(w.flags) and w.has_note("distance") and "crater_call" not in listed(a, "inbox")
    hp = w.party[0].hp
    meet(a, "Queen's Hollow", "lens_near", "anyway")
    assert w.party[0].hp < hp and "pic_far" not in w.flags
    assert "proper look" in meet(a, "Queen's Hollow", "queen", "[Picture]", "Back away")
    assert w.map == "Glass Crater" and "beat:queen" not in w.flags
    meet(a, "Crater Rim", "lens_far", "Go down", "long lens")
    assert "pic_far" in w.flags
    k = w.karma
    meet(a, "Queen's Hollow", "queen", "[Picture]")
    assert {"beat:queen", "passed:queen"} <= set(w.flags) and w.karma == k + 1 and "queen_beat" not in w.flags
    w.load_map("Queen's Hollow", 5, 8, "up")
    assert not any(n["id"] == "queen" for n in w.npcs)
    c = w.caps
    meet(a, "Fernald Camp", "fay", "[Picture]", "Peebles")
    assert {"done:photo", "echo:kept_picture"} <= set(w.flags) and w.caps == c + 300
    assert "Eleven" in meet(a, "Fernald Camp", "fay") and w.caps == c + 300


def test_the_queen_can_be_beaten_and_comes_back_when_the_board_says_so():
    a, w = game(*DONE)
    w.party[0] = Mon("Clawmaw", 98, w.rnd)
    meet(a, "Queen's Hollow", "queen", "Wake")
    assert {"beat:queen", "queen_beat"} <= set(w.flags) and "passed:queen" not in w.flags
    w.load_map("Queen's Hollow", 5, 8, "up")
    assert not any(n["id"] == "queen" for n in w.npcs)
    read(a, "term_crater", "crater_board", "Is the Queen", "Step away")
    assert "comes" not in w.flags and "hunt_q" in w.flags
    assert "She came up again" in meet(a, "Queen's Hollow", "queen")


def test_the_rim_and_fay_know_when_the_queen_is_gone_and_the_job_can_still_be_done():
    for more in (("queen_beat",), ("queen_beat", "queen_home"), ("passed:queen",)):
        a, w = game(*DONE + ("beat:queen",) + more)
        t = meet(a, "Crater Rim", "lens_far")
        assert "empty" in t and "breathing" not in t and "pic_far" not in w.flags
        assert "You've met her?" in meet(a, "Fernald Camp", "fay", "be back")
        t = meet(a, "Crater Rim", "lens_far")
        assert "pic_far" in w.flags and "asleep" not in t
        assert "having a morning" not in meet(a, "Crater Rim", "lens_far")
        meet(a, "Fernald Camp", "fay", "[Picture]", "Peebles")
        assert "done:photo" in w.flags


def test_a_picture_can_be_sold_only_by_someone_who_would():
    for karma, ok in ((1, False), (0, True)):
        a, w = game(*DONE + ("job:photo", "met_fay", "pic_far"))
        w.karma = karma
        try:
            meet(a, "Fernald Camp", "fay", "[Picture]", "Hunters pay")
        except (AssertionError, StopIteration, ValueError):
            assert not ok
            continue
        assert ok and "echo:sold_picture" in w.flags and w.caps >= 900 and w.karma == -2


def test_the_drill_teaches_the_alarm_and_pays_once():
    a, w = game(*DONE)
    t = meet(a, "Blockhouse", "bess", "In the car", "big rock", "solid building", "By the window", "The middle",
             "looks clear")
    assert "tin with windows" in t and w.has_note("fallout")
    a, w = game(*DONE + ("note:fallout",))                  # (New Game+ keeps the notes: the drill still runs)
    assert "The middle" not in meet(a, "Blockhouse", "bess", "solid building", "The middle", "A day")
    bag = dict(w.bag)
    assert "quicker" in meet(a, "Blockhouse", "bess") and w.bag == bag


# ---------------------------------------------------------------- the hunts, Volta, the last courier
def test_two_old_posters_pay_once_each():
    a, w = game(*DONE)
    for where, who, flag, word in (("South Trail", "shadow", "hunt_s", "Long Shadow"),
                                   ("Crater Rim", "magpie", "hunt_m", "Magpie")):
        w.load_map(where, 1, 1, "down")
        assert not any(n["id"] == who for n in w.npcs)
        read(a, "term_crater", "crater_board", word, "Step away")
        w.party[0], c = Mon("Clawmaw", 98, w.rnd), w.caps
        meet(a, where, who)
        assert flag not in w.flags and w.caps == c + 300
        w.load_map(where, 1, 1, "down")
        assert not any(n["id"] == who for n in w.npcs)
    read(a, "term_crater", "crater_board", "Long Shadow", "Step away")
    w.load_map("South Trail", 1, 1, "down")
    assert any(n["id"] == "shadow" for n in w.npcs)         # (the poster can be nailed up again)


def test_volta_asks_for_a_second_fight_only_if_she_kept_her_chair():
    a, w = game(*DONE)
    assert "volta_call" not in listed(a, "inbox")
    w.flags.add("volta_kept")
    read(a, "inbox", "volta_call", "doing fine")
    assert "volta_again" not in w.flags and "volta_call" in listed(a, "inbox")
    read(a, "inbox", "volta_call", "fight me")
    assert "volta_call" not in listed(a, "inbox")
    a, w = game(*DONE + ("volta_kept",))                    # standing in Hillsboro when the message comes
    n = next(n for n in w.npcs if n["id"] == "volta")
    read(a, "inbox", "volta_call", "fight me")
    w.px, w.py, w.face = n["x"], n["y"] + 1, "up"
    a.seen.clear()
    tick(a, "a")
    drive(a)
    assert "house shoes" in text(a) and "volta_vote" not in w.flags and w.stats.get("trainer", 0) == 0
    w.load_map("Hillsboro", 1, 1, "down")
    n = next(n for n in w.npcs if n["id"] == "volta")
    assert min(m.level for m in w.trainer_team(n)) >= 34
    w.party[0] = Mon("Clawmaw", 98, w.rnd)
    t = meet(a, "Hillsboro", "volta")
    assert "On the steps" in t and "election" in t and "volta_vote" in w.flags and "volta_again" not in w.flags
    assert "Won by nine" in meet(a, "Hillsboro", "volta") and "volta_call" not in listed(a, "inbox")


def test_the_last_courier_waits_only_on_a_second_run():
    a, w = game(*DONE)
    w.load_map("Peebles", 1, 1, "down")
    assert not any(n["id"] == "shade" for n in w.npcs)
    a, w = again(karma=5, party=[("Yipper", 20, ["Claw", "Lunge"])])
    w.party[0] = Mon("Clawmaw", 98, w.rnd)
    t = meet(a, "Peebles", "shade", "Who are those", "Show me")
    assert "lit a lamp" in t and "locked" not in t and "beat:shade" in w.flags
    assert "carrying my mail" in t and "sit here" in meet(a, "Peebles", "shade")


def test_the_last_courier_steps_aside_for_someone_who_walked_the_same_way():
    for past, now, same in ((6, 4, True), (-9, -4, True), (3, -3, True), (6, 3, False), (0, 4, False), (-4, 4, False)):
        a, w = again(karma=past)
        w.karma = now
        if same:
            meet(a, "Peebles", "shade", "same way")
            assert {"beat:shade", "passed:shade", "echo:same_road"} <= set(w.flags), (past, now)
            assert "carrying my mail" in meet(a, "Peebles", "shade")
            assert "sit here" in meet(a, "Peebles", "shade")
        else:
            meet(a, "Peebles", "shade", "same way", "See you around")
            assert "beat:shade" not in w.flags, (past, now)


# ---------------------------------------------------------------- old mail
def test_four_letters_are_posted_sealed_or_read():
    for peek, echo in ((False, "echo:mail_sealed"), (True, "echo:mail_read")):
        a, w = again(past=("helped_pip", "freed_quill"))
        assert "mail_a" not in listed(a, "term_clinic")
        talk_to_stranger(a)
        assert "job:mail" in w.flags
        t, c = "", w.caps
        for i, (term, k) in enumerate(LETTERS):
            assert "done:mail" not in w.flags
            t += read(a, term, k, *(("Read it",) if peek and i == 0 else ("Post it",)))
            assert k not in listed(a, term)
        assert {"done:mail", echo} <= set(w.flags) and w.caps == c + (400 if peek else 0)
        assert ("Is the pup well" in t) == peek and "I walked past you" not in t


def test_no_letter_says_two_things_however_many_runs_there_were():
    every = ("helped_pip", "refused_pip", "kept_volta", "stepped_volta", "shook_volta", "freed_quill", "rook_trade",
             "rook_out", "rook_deal")
    for past in (every, (), ("refused_pip", "shook_volta", "rook_deal")):
        for term, k in LETTERS:
            a, w = again("job:mail", past=past)
            assert read(a, term, k, "Read it").count(" C.\"") == 1, (past, k)


def test_the_last_courier_knows_whether_his_mail_is_posted():
    for done in (True, False):
        a, w = again(*(("beat:shade", "done:mail") if done else ("beat:shade",)))
        t = meet(a, "Peebles", "shade")
        assert ("thank you for the post" in t) == done and ("carrying my mail" in t) != done


def talk_to_stranger(a):
    for m in a.w.maps() if hasattr(a.w, "maps") else ("Peebles",):
        a.w.load_map(m, 1, 1, "down")
        if any(n["id"] == "stranger" for n in a.w.npcs):
            return meet(a, m, "stranger", "in the bag", "Leave me alone")
    raise AssertionError("no stranger")


# ---------------------------------------------------------------- after the ending
def test_the_ending_plays_in_two_parts_and_again_from_the_terminal():
    a, w = game(*DONE + ("met_fay", "passed:queen", "beat:queen", "echo:kept_picture", "done:mail", "echo:mail_sealed"))
    assert "truth" not in listed(a, "term_clinic")
    a.seen.clear()
    a.q.append(("do", a.play_ending))
    a.run_q()
    assert drive(a, (), 20000) == []
    first = text(a)
    for s in ("sunrise", "very far away", "posted at last, unread", "It has been open ever since"):
        assert s in first, s
    assert "end" in w.flags
    assert {"truth", "again"} <= set(listed(a, "term_clinic"))
    t = read(a, "term_clinic", "truth")
    assert "Every one of them is real" in t and "more out there" in t
    a.mode, a.sel["ix"] = "term", 0
    a.ix_load("term_clinic")
    a.sel["ix"] = [e[0] for e in a.ix].index("again")
    a.seen.clear()
    a.ix_open("TERMINAL")
    assert drive(a, ["Tell it again"], 20000) == [] and a.mode in ("world", "title"), a.mode
    t = text(a)
    assert "sunrise" in t and "It has been open ever since" in t


def test_every_new_note_is_given_somewhere():
    ids = [n[0] for n in data.NOTES]
    assert len(ids) == 34 and ids[-2:] == ["fallout", "distance"]


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_") and getattr(f, "__module__", "") == __name__:
            f(); n += 1
    print(n, "crater tests passed")
