"""The pocket server for link battles (server/dustlink.py): two people on the game's own battle
engine, and the matches it keeps. Like test_link_net.py it also runs under MicroPython."""
import sys
HERE = __file__.rsplit("/", 1)[0] if "/" in __file__ else "."
sys.path[0:0] = [HERE + "/../apps", HERE + "/../server"]
from dbound import data
from dbound.mon import Mon
import dustlink
from dustlink import Duel, view


class Lcg:
    def __init__(self, s=1): self.s = s
    def __call__(self, n):
        self.s = (self.s * 1103515245 + 12345) & 0x7FFFFFFF
        return (self.s >> 8) % n


def mon(sp, lv, moves=None):
    return Mon(sp, lv, moves=moves, dvs=(0, 8, 8, 8, 8))     # (the HP one follows from the others)


def duel(a, b, seed=1):
    return Duel(a, b, ("COYOTE", "FLINT"), Lcg(seed))


def texts(ev):
    return [e[1] for e in ev if e[0] == "text"]


def used(ev):
    """Who used what, in order: [(side, move)]."""
    return [(ord(s[0]) - 1, s.split(" used ")[1][:-1]) for s in texts(ev) if " used " in s]


# ---------------------------------------------------------------- a round
def test_both_choose_and_the_faster_critter_moves_first_on_either_side():
    fast, slow = ("Burrowl", ["Claw"]), ("Plodshell", ["Tailsweep"])
    for a, b, first in ((fast, slow, 0), (slow, fast, 1)):
        d = duel([mon(a[0], 20, a[1])], [mon(b[0], 20, b[1])])
        ev = d.round([["m", 0, 0], ["m", 0, 0]])
        assert [s for s, m in used(ev)] == [first, 1 - first], ev
        assert d.over is None and d.need == [False, False]


def test_of_two_equally_fast_critters_either_may_go_first():
    first = []
    for seed in range(40):
        d = duel([mon("Yipper", 20, ["Lunge"])], [mon("Yipper", 20, ["Lunge"])], seed)
        first.append(used(d.round([["m", 0, 0], ["m", 0, 0]]))[0][0])
    assert 10 <= sum(first) <= 30, first


def test_a_switch_comes_before_any_move_and_the_new_critter_takes_the_hit():
    for swapper in (0, 1):
        mine = [mon("Tinker", 20, ["Zap"]), mon("Hornback", 20, ["Sandkick"])]
        foe = [mon("Burrowl", 20, ["Claw"])]
        teams = [mine, foe] if swapper == 0 else [foe, mine]
        d = duel(teams[0], teams[1])
        acts = [None, None]
        acts[swapper], acts[1 - swapper] = ["s", 1], ["m", 0, 0]
        ev = d.round(acts)
        assert d.side(swapper).active == 1
        assert mine[0].hp == mine[0].maxhp and mine[1].hp < mine[1].maxhp
        kinds = [e[0] for e in ev]
        assert kinds.index("send") < kinds.index("hp")


def test_a_critter_that_goes_down_first_never_acts_and_its_owner_must_replace_it():
    weak, strong = mon("Glowrat", 5, ["Claw"]), mon("Burrowl", 40, ["Claw"])
    d = duel([weak, mon("Tinker", 20)], [strong])
    ev = d.round([["m", 0, 0], ["m", 0, 0]])
    assert used(ev) == [(1, "Claw")] and strong.hp == strong.maxhp
    assert d.need == [True, False] and d.over is None
    assert not d.legal(0, ["m", 0, 0])              # a fainted critter has no move to pick
    assert d.legal(0, ["s", 1]) and not d.legal(0, ["s", 0])
    ev = []
    d.swap(0, 1, ev)
    assert d.need == [False, False] and d.p.active == 1 and ev[0][:2] == ("send", 0)


def test_nobody_gains_levels_or_caps_and_a_win_names_the_winner():
    a, b = mon("Burrowl", 40, ["Claw"]), mon("Glowrat", 5, ["Claw"])
    d = duel([a], [b])
    ev = d.round([["m", 0, 0], ["m", 0, 0]])
    assert d.over == 0 and texts(ev)[-1] == "COYOTE wins!"
    assert (a.level, a.exp, d.caps_won) == (40, 40 ** 3, 0)
    assert not [t for t in texts(ev) if "EXP" in t or "caps" in t]


def test_the_last_two_going_down_together_is_a_draw():
    a, b = mon("Tinker", 20), mon("Yipper", 20)
    a.hp = b.hp = 1
    a.pp = [0] * len(a.pp)                          # Struggle: the recoil takes its own last HP
    b.pp = [0] * len(b.pp)
    for seed in range(20):
        a.hp = b.hp = 1
        d = duel([a], [b], seed)
        ev = d.round([["m", 0, 0], ["m", 0, 0]])
        if d.over is not None:
            break
    assert d.over == 2 and texts(ev)[-1] == "Nobody is left standing."


def test_poison_ticks_once_a_round_on_both_sides_also_after_a_switch():
    a = [mon("Hornback", 20, ["Dust Cloud"]), mon("Ramshack", 20, ["Hackles"])]
    b = [mon("Gilla", 20, ["Hide Up"])]
    for m in a + b:
        m.status = "poison"
    d = duel(a, b)
    ev = d.round([["m", 0, 0], ["m", 0, 0]])
    assert sum("Venom eats" in t for t in texts(ev)) == 2
    ev = d.round([["s", 1], ["m", 0, 0]])
    assert sum("Venom eats" in t for t in texts(ev)) == 2
    assert a[0].hp == a[0].maxhp - a[0].maxhp // 16 and a[1].hp == a[1].maxhp - a[1].maxhp // 16
    assert b[0].hp == b[0].maxhp - 2 * (b[0].maxhp // 16)


# ---------------------------------------------------------------- what a player may ask for
def test_only_choices_the_screen_offers_are_legal():
    a = [mon("Burrowl", 20, ["Claw", "Snarl", "Rend"]), mon("Tinker", 20), mon("Gilla", 20)]
    a[2].hp = 0
    d = duel(a, [mon("Yipper", 20)])
    for good in (["m", 0, 0], ["m", 0, 1], ["m", 1, 0], ["m", 2, 2], ["s", 1]):
        assert d.legal(0, good), good
    for bad in (["m", 3, 0], ["m", -1, 0], ["m", 0, 4], ["m", 0, -1], ["m", 1, 1], ["m", 2, 1],
                ["s", 0], ["s", 2], ["s", 3], ["s", -1], ["m"], ["m", 0], ["s"], [], None, 5, "m",
                ["x", 0], ["m", "0", 0], ["m", 0, None], ["m", 0.0, 0], ["s", True], {"m": 0}):
        assert not d.legal(0, bad), bad
    a[0].pp[0] = 1
    assert d.legal(0, ["m", 0, 0]) and not d.legal(0, ["m", 0, 2])      # an aimed shot costs 2 AP
    a[0].pp[0] = 0
    assert not d.legal(0, ["m", 0, 0])
    a[0].pp = [0, 0, 0]                                                 # nothing left: Struggle
    assert d.legal(0, ["m", 0, 0])
    assert used(d.round([["m", 0, 0], ["s", 0]]))[0] == (0, "Struggle")


# ---------------------------------------------------------------- each player's own view
def test_each_player_reads_the_same_turn_from_their_own_side():
    d = duel([mon("Burrowl", 20, ["Claw"])], [mon("Plodshell", 20, ["Tailsweep"])])
    ev = d.opening() + d.round([["m", 0, 0], ["m", 0, 0]])
    mine, theirs = [view(e, 0) for e in ev], [view(e, 1) for e in ev]
    assert "Burrowl used Claw!" in texts(mine) and "Foe Plodshell used Tailsweep!" in texts(mine)
    assert "Foe Burrowl used Claw!" in texts(theirs) and "Plodshell used Tailsweep!" in texts(theirs)
    assert not [t for t in texts(mine) + texts(theirs) if min(t) < " "]     # no marks left over
    assert [e[1] for e in mine if e[0] in ("hp", "send")] == \
           [1 - e[1] for e in theirs if e[0] in ("hp", "send")]
    assert "COYOTE sends out Burrowl!" in texts(mine) and "COYOTE sends out Foe Burrowl!" not in texts(theirs)


# ---------------------------------------------------------------- the matches a server keeps
class Clock:
    def __init__(self): self.t = 1000
    def __call__(self): return self.t


def hub(level=20, seed=1):
    h = dustlink.Hub(level, Lcg(seed), Clock())
    return h


def pack(*mons):
    """Critters as a player's device sends them: a save's own words for them."""
    return [{"s": m.species, "l": m.level, "m": m.moves, "d": list(m.dvs)} for m in mons]


def join(h, name, *mons, **more):
    q = {"op": "join", "name": name, "team": pack(*mons)}
    q.update(more)
    return h.answer(q)


def pair(h=None, a=None, b=None):
    """Two joined players: -> (hub, first id, second id)."""
    h = h or hub()
    a = join(h, "COYOTE", *(a or [mon("Burrowl", 9), mon("Tinker", 9)]))
    b = join(h, "FLINT", *(b or [mon("Plodshell", 30), mon("Yipper", 30)]))
    return h, a["id"], b["id"]


def poll(h, i, n=0):
    return h.answer({"op": "poll", "id": i, "n": n})


def act(h, i, a, t=0, n=0):
    return h.answer({"op": "act", "id": i, "n": n, "t": t, "a": a})


def test_the_greeting_says_what_a_player_needs_before_joining():
    h = hub()
    r = h.answer({"op": "hi"})
    assert (r["game"], r["link"], r["v"], r["lv"], r["wait"]) == ("dustbound", 1, data.VERSION, 20, 0)
    assert r["rate"] == dustlink.BOSSES and hub(0).answer({"op": "hi"})["rate"] == 0
    assert len(r["names"]) >= 12 and all(n == n.upper() and len(n) <= 8 for n in r["names"])
    join(h, "COYOTE", mon("Gilla", 9))
    assert h.answer({"op": "hi"})["wait"] == 1


def test_a_first_player_waits_and_the_second_starts_the_match():
    h = hub()
    a = join(h, "COYOTE", mon("Burrowl", 9))
    assert a["ask"] == "join" and a["ev"] == [] and len(a["id"]) == 8
    b = join(h, "FLINT", mon("Plodshell", 30))
    assert b["ask"] == "act" and b["foe"] == "COYOTE" and b["id"] != a["id"]
    r = poll(h, a["id"])
    assert r["ask"] == "act" and r["foe"] == "FLINT" and r["n"] == len(r["ev"]) == 4
    assert texts(r["ev"]) == ["COYOTE sends out Burrowl!", "FLINT sends out Plodshell!"]
    sends = [e for e in r["ev"] if e[0] == "send"]
    assert [(e[1], e[4], e[5], e[6]) for e in sends] == [(0, "Burrowl", 20, 0), (1, "Plodshell", 20, 0)]


def test_everyone_fights_at_the_servers_level_or_brings_them_as_they_are():
    h = hub(20)
    r = join(h, "COYOTE", mon("Burrowl", 9), mon("Yipper", 60))
    assert [(c[0], c[1]) for c in r["team"]] == [("Burrowl", 20), ("Yipper", 20)]
    assert r["team"][0][2] == mon("Burrowl", 20).maxhp
    r = join(hub(0), "COYOTE", mon("Burrowl", 9), mon("Yipper", 60))
    assert [c[1] for c in r["team"]] == [9, 60]


def test_the_server_builds_the_critters_itself_so_an_edited_save_gains_nothing():
    h = hub(20)
    r = h.answer({"op": "join", "name": "FLINT", "team": [
        {"s": "Yipper", "l": 9999, "m": ["Gamma Burst", "Claw", "Claw", "Lunge", "Nope"], "d": [15, 99, -4, 3, 2]},
        {"s": "Dragon", "l": 20, "m": ["Claw"], "d": [8] * 5},
        {"s": "Sparkjaw", "l": 20, "m": ["Gamma Burst"], "d": [15] * 5},
        {"s": "Tinker", "l": 3, "m": ["Laser"], "d": "x"},
        {"s": "Gilla", "l": 20}, {"s": "Rattler", "l": 20}]})
    assert [c[0] for c in r["team"]] == ["Yipper", "Tinker", "Gilla"]       # three at the most, no boss's own
    m = h.matches[0].teams[0]
    assert m[0].level == 20 and "Gamma Burst" not in m[0].moves and "Nope" not in m[0].moves
    assert m[0].dvs == m[1].dvs == m[2].dvs == (0, 8, 8, 8, 8)              # nobody is born stronger
    assert m[2].moves == Mon("Gilla", 20).moves
    assert join(h, "FLINT")["err"] == "team"
    assert h.answer({"op": "join", "team": [{"s": "Clawmaw", "l": 20}]}) == {"err": "team"}


class learning:
    """While it lasts these critters learn just this, whatever a release of the game gives them."""
    def __init__(self, **moves):
        self.now, self.was = moves, {sp: data.SPECIES[sp] for sp in moves}

    def __enter__(self):
        for sp, m in self.now.items():
            data.SPECIES[sp] = self.was[sp][:4] + (m,) + self.was[sp][5:]

    def __exit__(self, *_):
        data.SPECIES.update(self.was)


def test_a_young_critter_knows_what_it_would_have_learned_by_the_servers_level():
    h = hub(20)
    with learning(Gilla=[(1, "Tailsweep"), (1, "Hide Up"), (7, "Barb"), (15, "Rockfall"), (20, "Spit"), (21, "Rend")],
                  Yipper=[(1, "Claw"), (4, "Snarl"), (10, "Lunge")],
                  Hornback=[(1, "Sandkick"), (5, "Barb"), (12, "Dust Cloud"), (15, "Rockfall"), (18, "Landslide")]):
        r = join(h, "COYOTE", mon("Gilla", 5), mon("Yipper", 12, ["Lunge", "Claw"]), mon("Hornback", 30, ["Landslide"]))
    assert r["team"][0][3] == ["Tailsweep", "Hide Up", "Rockfall", "Spit"]
    assert r["team"][1][3] == ["Lunge", "Claw", "Snarl"]                    # its own first, as it knows them
    assert r["team"][2][3] == ["Landslide"] + ["Barb", "Dust Cloud", "Rockfall"]


def test_with_level_0_they_fight_as_they_are():
    h = hub(0)
    with learning(Clawmaw=[(1, "Rend"), (1, "Snarl")], Gilla=[(1, "Tailsweep"), (1, "Hide Up"), (18, "Venom Fang")],
                  Yipper=[(1, "Claw"), (4, "Snarl"), (10, "Lunge")]):
        r = h.answer({"op": "join", "team": [{"s": "Clawmaw", "l": 12, "m": ["Rend"], "d": [15, 99, -4, 3, 2]},
                                             {"s": "Gilla", "l": 5, "m": ["Hide Up", "Venom Fang"]}, {"s": "Yipper", "l": 9999}]})
    m = h.matches[0].teams[0]
    assert [(c.species, c.level, c.moves) for c in m] == [
        ("Clawmaw", 12, ["Rend"]), ("Gilla", 5, ["Hide Up"]), ("Yipper", 100, ["Claw", "Snarl", "Lunge"])], r
    assert m[0].dvs == (10, 15, 0, 3, 2)            # clamped, the HP one built from the others


def test_a_name_comes_from_the_list_and_two_of_the_same_are_told_apart():
    h = hub()
    a, b = join(h, "Bad Words", mon("Gilla", 9)), join(h, "Bad Words", mon("Gilla", 9))
    names = h.answer({"op": "hi"})["names"]
    assert b["foe"] == names[0] and poll(h, a["id"])["foe"] == names[0] + " 2"


def test_a_turn_waits_for_both_and_then_reaches_both():
    h, a, b = pair()
    r = act(h, a, ["m", 0, 0], n=4)
    assert r["ask"] == "wait" and r["ev"] == [] and r["t"] == 0
    assert poll(h, b, 4)["ask"] == "act"            # nothing gives the other's choice away
    r = act(h, b, ["m", 0, 0], n=4)
    assert r["t"] == 1 and r["ask"] == "act" and len([t for t in texts(r["ev"]) if " used " in t]) == 2
    mine = poll(h, a, 4)
    assert mine["n"] == r["n"] and mine["t"] == 1 and len(mine["ev"]) == len(r["ev"])
    assert poll(h, a, mine["n"])["ev"] == []


def test_a_choice_counts_once_and_only_for_its_own_turn():
    h, a, b = pair()
    act(h, a, ["m", 0, 0])
    act(h, a, ["s", 1])                             # too late to change your mind
    act(h, b, ["m", 0, 0])
    assert h.matches[0].duel.p.active == 0 and h.matches[0].turn == 1
    assert act(h, a, ["m", 0, 0], t=0)["ask"] == "act"      # an answer that got lost, sent again
    assert h.matches[0].acts == [None, None]
    assert act(h, a, ["m", 9, 0], t=1)["ask"] == "act"      # not a choice the screen offers


def test_after_a_knockout_only_its_owner_is_asked():
    h, a, b = pair(a=[mon("Glowrat", 9, ["Claw"]), mon("Tinker", 9)], b=[mon("Yipper", 20, ["Claw"])])
    h.matches[0].teams[0][0].hp = 1
    act(h, a, ["m", 0, 0])
    act(h, b, ["m", 0, 0])
    assert h.matches[0].duel.need == [True, False]
    ra, rb = poll(h, a), poll(h, b)
    assert ra["ask"] == "swap" and rb["ask"] == "wait"
    act(h, b, ["m", 0, 0], t=1)
    assert h.matches[0].acts == [None, None]
    r = act(h, a, ["s", 1], t=1)
    assert r["ask"] == "act" and r["t"] == 2 and r["me"][0] == 1
    assert poll(h, b)["ask"] == "act"


def play_out(h, ids, limit=400):
    """Both players pick the first thing the server allows until the match is over."""
    n, last = [0, 0], [None, None]
    for _ in range(limit):
        for k, i in enumerate(ids):
            r = last[k] = poll(h, i, n[k])
            n[k] = r["n"]
            if r["ask"] == "act":
                pp = r["me"][2]
                act(h, i, ["m", max(range(len(pp)), key=lambda j: pp[j]), 0], r["t"], n[k])
            elif r["ask"] == "swap":
                act(h, i, ["s", next(j for j, x in enumerate(r["me"][1]) if x > 0)], r["t"], n[k])
        if last[0]["ask"] == last[1]["ask"] == "over":
            return last
    raise AssertionError("the match never ended")


def test_a_match_runs_to_its_end_and_both_learn_who_won():
    for seed in range(1, 9):
        h, a, b = pair(hub(20, seed))
        ra, rb = play_out(h, (a, b))
        assert (ra["win"], rb["win"]) in ((1, 0), (0, 1), (2, 2))
        assert poll(h, a)["win"] == ra["win"]       # (an answer can get lost: ask again)
        h.answer({"op": "leave", "id": a})
        assert poll(h, b)["win"] == rb["win"] and "err" in poll(h, a)
        h.answer({"op": "leave", "id": b})
        assert not h.matches                        # both are done: the server forgets it


def test_when_both_go_down_each_picks_a_replacement_in_any_order():
    for first in (0, 1):
        h, a, b = pair(a=[mon("Glowrat", 9), mon("Tinker", 9)], b=[mon("Yipper", 20), mon("Gilla", 9)])
        m, ids = h.matches[0], (a, b)
        m.duel.p.mon.hp = m.duel.e.mon.hp = 0
        m.duel.need, m.turn = [True, True], 5
        r = act(h, ids[first], ["s", 1], t=5)
        assert r["ask"] == "wait" and r["t"] == 5
        assert act(h, ids[first], ["s", 1], t=5)["ask"] == "wait"       # sent twice: no harm
        r = act(h, ids[1 - first], ["s", 1], t=5)
        assert r["ask"] == "act" and r["t"] == 6 and m.duel.p.active == m.duel.e.active == 1


def test_leaving_gives_the_other_player_the_match():
    h, a, b = pair()
    assert h.answer({"op": "leave", "id": a}) == {}
    r = poll(h, b)
    assert r["ask"] == "over" and r["win"] == 1 and texts(r["ev"])[-1] == "COYOTE left the match."
    assert "err" in poll(h, a)
    c = join(h, "SAGE", mon("Gilla", 9))            # a player who stops waiting frees the seat
    h.answer({"op": "leave", "id": c["id"]})
    assert join(h, "MOSS", mon("Gilla", 9))["ask"] == "join"


def test_a_lost_player_can_come_back_but_not_forever():
    h, a, b = pair()
    h.now.t += 30
    r = poll(h, b)
    assert r["ask"] == "act" and r["gone"] == 30    # shown as a weak signal
    assert "gone" not in poll(h, a) and "gone" not in poll(h, b)
    h.now.t += 89
    poll(h, b)
    h.now.t += 2
    r = poll(h, b)
    assert r["ask"] == "over" and r["win"] == 1


def test_someone_who_lost_the_thread_still_sees_who_is_out_there():
    h, a, b = pair()                                # a reloaded page has no events to go by
    for _ in range(3):
        r = poll(h, a)
        act(h, a, ["m", 0, 0], r["t"])
        act(h, b, ["m", 0, 0], r["t"])
    d = h.matches[0].duel
    r = poll(h, b, 10 ** 6)
    assert r["ev"] == [] and r["vs"] == [d.p.mon.species, d.p.mon.level, d.p.mon.hp, d.p.mon.maxhp]
    assert r["me"][1][r["me"][0]] == d.e.mon.hp


def test_a_ghost_in_the_queue_is_never_paired():
    h = hub()
    a = join(h, "COYOTE", mon("Gilla", 9))
    h.now.t += 60
    b = join(h, "FLINT", mon("Gilla", 9))
    assert b["ask"] == "join" and "err" in poll(h, a["id"])


def test_a_join_that_is_sent_twice_takes_one_seat():
    # the answer got lost, so the device asks again: it must not end up fighting itself
    h = hub()
    a = join(h, "COYOTE", mon("Gilla", 9), mark=71)
    again = join(h, "COYOTE", mon("Gilla", 9), mark=71)
    assert again["id"] == a["id"] and again["ask"] == "join" and again["team"] == a["team"]
    assert h.answer({"op": "hi"})["wait"] == 1 and len(h.matches) == 1
    b = join(h, "FLINT", mon("Yipper", 9), mark=72)
    assert b["foe"] == "COYOTE" and b["id"] != a["id"]
    late = join(h, "COYOTE", mon("Gilla", 9), mark=71)          # ... also when the match is on by now
    assert late["id"] == a["id"] and late["foe"] == "FLINT" and len(h.matches) == 1
    h.answer({"op": "leave", "id": a["id"]})                    # a seat given up is not found again
    assert join(h, "COYOTE", mon("Gilla", 9), mark=71)["id"] != a["id"]
    old = [join(h, "SAGE", mon("Gilla", 9))["id"] for _ in range(2)]    # and without a mark
    assert old[0] != old[1]


def test_only_a_number_is_kept_of_a_mark():
    # whatever a client calls its mark stays in memory with its seat, and a board has little
    h = hub()
    for mark in ("x" * 1900, [1] * 500, 10 ** 400, -3, 1.5, True, None):
        a, b = join(h, "COYOTE", mon("Gilla", 9), mark=mark), join(h, "FLINT", mon("Gilla", 9), mark=mark)
        assert a["id"] != b["id"] and h.matches[-1].marks == [None, None], mark
        h.matches.clear()
    join(h, "COYOTE", mon("Gilla", 9), mark=1 << 30)
    assert h.matches[0].marks == [1 << 30]


def test_nobody_sits_in_the_trainers_seat():
    h = hub()
    a = join(h, "COYOTE", mon("Gilla", 9), solo=1)
    for i in ("", None, 0):
        assert h.answer({"op": "leave", "id": i}) == {"err": "gone"}, i
    assert poll(h, a["id"])["ask"] == "act" and len(h.matches) == 1


def test_a_server_that_was_away_blames_nobody():
    # a phone call, the hotspot's settings: iOS stops the app with the server in it for a while
    h, a, b = pair()
    c = join(h, "SAGE", mon("Gilla", 9))
    h.now.t += 600
    h.woke()
    assert poll(h, a)["ask"] == "act" and "gone" not in poll(h, a)
    assert poll(h, b)["ask"] == "act" and poll(h, c["id"])["ask"] == "join"


def test_a_full_server_says_so():
    h = hub()
    for _ in range(dustlink.MATCHES):
        pair(h)
    assert join(h, "SAGE", mon("Gilla", 9)) == {"err": "full"}


def test_practice_starts_at_once_against_the_servers_own_trainer():
    for seed in range(1, 7):
        h = hub(20, seed)
        r = join(h, "COYOTE", mon("Burrowl", 9), mon("Tinker", 9), mon("Gilla", 9), solo=1)
        assert r["ask"] == "act" and len(h.matches[0].teams[1]) == 3 and r["foe"]
        assert all(m.level == 20 and data.SPECIES[m.species][2] > 25 for m in h.matches[0].teams[1])
        i, n = r["id"], 0
        for _ in range(300):
            r = poll(h, i, n)
            n = r["n"]
            if r["ask"] == "over":
                break
            pp = r["me"][2]
            a = ["m", max(range(len(pp)), key=lambda j: pp[j]), 0] if r["ask"] == "act" else \
                ["s", next(j for j, x in enumerate(r["me"][1]) if x > 0)]
            act(h, i, a, r["t"], n)
        assert r["ask"] == "over" and r["win"] in (0, 1, 2)
        h.answer({"op": "leave", "id": i})
        assert not h.matches


def test_a_long_match_never_keeps_more_than_its_newest_events():
    h, a, b = pair()
    m = h.matches[0]
    for k in range(40):
        m.tell([("sfx", "hit")] * 9)
    assert len(m.log) == dustlink.LOG
    r = poll(h, a, 0)
    assert r["n"] == 4 + 360 and len(r["ev"]) == dustlink.LOG
    assert poll(h, a, 10 ** 9)["ev"] == [] and poll(h, a, -5)["n"] == 364


def test_nonsense_gets_an_error_and_changes_nothing():
    h, a, b = pair()
    for q in (None, 5, [], "hi", {}, {"op": "x"}, {"op": "poll"}, {"op": "poll", "id": 7}, {"op": "join"},
              {"op": "join", "team": 5}, {"op": "join", "team": [5, None, {}]},
              {"op": "join", "name": {}, "team": [{"s": [], "l": {}}]}, {"op": "act", "id": a},
              {"op": "act", "id": a, "t": "x", "a": ["m", 0, 0], "n": []}, {"op": ["join"]},
              {"op": "join", "team": [{"s": "Gilla", "l": float("inf")}]}, {"op": "poll", "id": a, "n": 0.5}):
        r = h.answer(q)
        assert isinstance(r, dict) and ("err" in r or r.get("ask") == "act"), (q, r)
    assert len(h.matches) == 1 and h.matches[0].turn == 0 and h.matches[0].acts == [None, None]


if __name__ == "__main__":
    tests = [k for k in sorted(globals()) if k.startswith("test_")]
    for k in tests:
        globals()[k]()
    print(len(tests), "link server tests passed under", sys.implementation.name)
