"""Raider country's content (v1.6) played on the real maps and dialogue: burns, smoke, Rook's cut and
patrols; the roads each tier opens; both chapters by fight and by talk; all five jobs."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from test_season import game, listed, meet, read, roads
from test_mine import MINE
from test_rpg_app import drive, text
from test_under import fight
from dbound import data
from dbound.battle import ENEMY, PLAYER, Battle
from dbound.mon import Mon
from dbound.world import DIRS, World, all_maps

WEST = MINE + ("beat:brack", "brack_shared")
YARD = WEST + ("beat:ash", "ash_talked", "ash_watch")


# ---------------------------------------------------------------- burns, smoke, the cut
def test_a_burn_stings_every_turn_and_halves_physical_blows():
    b = fight(None, me=("Clawmaw", 30), foe=("Hornback", 30))
    m = b.p.mon
    b.rnd = lambda n: n - 1

    def blow(crit):
        return b.damage(m, b.p, b.e.mon, b.e, data.FERAL, 70, crit)[0]
    whole, crit = blow(False), blow(True)
    m.status = "burn"
    assert whole * 2 // 5 <= blow(False) <= whole * 3 // 5 and blow(True) == crit
    hp, ev = m.hp, []
    b.residual(PLAYER, ev)
    assert m.hp == hp - m.maxhp // 16 and "burn stings" in ev[-1][1]
    m.hp, ev = 1, []
    b.residual(PLAYER, ev)
    assert m.hp == 0


def test_what_glows_does_not_burn_and_a_wrap_cools_a_burn():
    assert Battle.immune(Mon("Glowrat", 20), "burn") and not Battle.immune(Mon("Yipper", 20), "burn")
    b = fight(None, me=("Yipper", 30), foe=("Hornback", 30))
    b.p.mon.status = "burn"
    assert data.ITEMS["Cool Wrap"][1:3] == ("cure", "burn")
    b.bag["Cool Wrap"] = 1
    b.enemy_only = lambda ev: ev
    b.use_item("Cool Wrap", 0)
    assert not b.bag.get("Cool Wrap") and b.p.mon.status is None


def test_smoke_spoils_only_the_moves_that_need_aim():
    b = fight("smoke")
    clear = fight(None)
    for acc in (100, 95):
        assert b.aim(acc) == acc
    for acc in (94, 90, 70):
        assert b.aim(acc) == acc * 3 // 4 and clear.aim(acc) == acc
    for move, acc in (("Gamma Burst", data.MOVES["Gamma Burst"][2]), ("Claw", 100)):
        land = []
        for rule in ("smoke", None):
            b = fight(rule, me=("Clawmaw", 40), foe=("Plodshell", 40))
            rolls = [190]                               # the accuracy roll, then the best of every other
            b.rnd = lambda n: rolls.pop() if rolls else n - 1
            b.p.mon.moves[0], hp = move, b.e.mon.hp
            b.use_move(PLAYER, move, [])
            land.append(b.e.mon.hp < hp)
        assert land == [acc >= 95, True], move
    scores = {}
    for rule in ("smoke", None):
        b = fight(rule, me=("Clawmaw", 40), foe=("Kilnbeak", 25))
        b.e.mon.moves = ["Kindle", "Gamma Burst"]
        scores[rule] = [b.ai_score(m) for m in b.e.mon.moves]
    assert scores["smoke"][0] < scores[None][0] and scores["smoke"][1] < scores[None][1]


def test_rook_takes_as_much_as_you_heal_and_no_more():
    for rule, hurt, want in (("cut", 40, 25), ("cut", 10, 10), ("cut", 0, 0), (None, 40, 0)):
        b = fight(rule, me=("Clawmaw", 40), foe=("Plodshell", 40))
        me, foe = b.p.mon, b.e.mon
        me.hp, foe.hp = me.maxhp - 25, foe.maxhp - hurt     # only 25 of the Kit's points are needed
        was = foe.hp
        b.enemy_only = lambda ev: ev                        # (her answer isn't what's tested)
        b.bag["Field Kit"] = 1
        ev = b.use_item("Field Kit", 0)
        assert me.hp == me.maxhp and foe.hp == was + want, (rule, hurt)
        assert any("takes a cut" in str(e) for e in ev) == bool(want), (rule, hurt)


# ---------------------------------------------------------------- patrols
def walker(where, who):
    w = World(seed=3)
    w.party.append(Mon("Yipper", 5, w.rnd))
    w.load_map(where, 0, 0, "up")
    w.px = w.py = -9
    return w, next(n for n in w.npcs if n["id"] == who)


def beats(where, n):
    """Every (cell, facing) of a full round of a patrol."""
    w, m = walker(where, n["id"])
    out = []
    for _ in range(2 * n["patrol"] + 2):
        w.march()
        out.append((m["x"], m["y"], m["face"]))
    return out


def test_a_patrol_walks_its_line_turns_and_comes_back():
    w, n = walker("Char Hollow", "dray")
    at = (n["x"], n["y"], n["face"])
    line = beats("Char Hollow", n)
    assert line[-1] == at and len({c[:2] for c in line}) == n["patrol"] + 1
    assert {c[2] for c in line} == {"left", "right"}
    dx, dy = DIRS[n["face"]]
    w.px, w.py = n["x"] + dx, n["y"] + dy               # in the way: they wait, they don't walk through
    w.march()
    assert (n["x"], n["y"], n["face"]) == at
    w.px = -9
    w.march()
    assert (n["x"], n["y"]) == (at[0] + dx, at[1] + dy)
    w.flags.add("beat:dray")
    w.march()
    assert (n["x"], n["y"]) == (at[0] + dx, at[1] + dy)


def test_every_patrol_can_walk_its_whole_line():
    seen = 0
    for name, m in all_maps().items():
        for n in m["npcs"]:
            if "patrol" in n:
                seen += 1
                assert len({c[:2] for c in beats(name, n)}) == n["patrol"] + 1, (name, n["id"])
    assert seen == 20


def test_a_patrol_beaten_anywhere_on_its_line_leaves_every_exit_open():
    for name, m in all_maps().items():
        for n in [n for n in m["npcs"] if "patrol" in n]:
            w, me = walker(name, n["id"])

            def reach(x, y):
                seen, todo = {(x, y)}, [(x, y)]
                while todo:
                    cx, cy = todo.pop()
                    for dx, dy in DIRS.values():
                        c = (cx + dx, cy + dy)
                        if c not in seen and data.TILES[w.tile(*c)][1] and not w.npc_at(*c):
                            seen.add(c)
                            todo.append(c)
                return seen
            for x, y, face in beats(name, n):
                dx, dy = DIRS[face]
                for k in range(1, n["sight"] + 1):
                    p = (x + dx * k, y + dy * k)
                    if not data.TILES[w.tile(*p)][1] or p in m["warps"]:
                        break
                    me["x"], me["y"] = -9, -9
                    before = reach(*p)
                    me["x"], me["y"] = p[0] - dx, p[1] - dy
                    cut = {e for e in m["warps"] if e in before} - reach(*p)
                    assert not cut, (name, n["id"], p, face, cut)


def test_a_patrol_can_be_passed_without_a_fight():
    """Someone who watches and waits gets from any way in to any way out: a search over (cell, moment),
    where every step moves the patrols, and turning on the spot (which moves nobody) is not needed."""
    for name, m in all_maps().items():
        pats = [n for n in m["npcs"] if "patrol" in n]
        if not pats:
            continue
        still = [n for n in m["npcs"] if "patrol" not in n and n.get("sight", 3) and "team" in n]
        w = World(seed=3)
        w.load_map(name, 0, 0, "up")
        fixed = {(n["x"], n["y"]) for n in w.npcs if "patrol" not in n}
        lines = [[(n["x"], n["y"], n["face"])] + beats(name, n)[:-1] for n in pats]
        rounds = 1
        for ln in lines:
            a, b = rounds, len(ln)
            while b:
                a, b = b, a % b
            rounds = rounds * len(ln) // a

        def seen_by(x, y, face, sight, c):
            dx, dy = DIRS[face]
            for k in range(1, sight + 1):
                p = (x + dx * k, y + dy * k)
                if not data.TILES[w.tile(*p)][1]:
                    return False
                if p == c:
                    return True
            return False
        for (land, _) in [((to[1], to[2]), 0) for o in all_maps().values() for to in o["warps"].values() if to[0] == name]:
            todo, seen, out = [(land, 0)], {(land, 0)}, set()
            for c, t in todo:
                if c in m["warps"]:
                    out.add(c)
                    continue
                u = (t + 1) % rounds
                for dx, dy in DIRS.values():
                    p = (c[0] + dx, c[1] + dy)
                    if (p, u) in seen or not data.TILES[w.tile(*p)][1] or p in fixed:
                        continue
                    if any(ln[t % len(ln)][:2] == p or ln[u % len(ln)][:2] == p for ln in lines):
                        continue
                    if any(seen_by(*ln[u % len(ln)], n["sight"], p) for n, ln in zip(pats, lines)):
                        continue
                    if any(seen_by(n["x"], n["y"], n["face"], n.get("sight", 3), p) for n in still):
                        continue
                    seen.add((p, u))
                    todo.append((p, u))
            assert out == set(m["warps"]), (name, land, set(m["warps"]) - out)


def test_a_save_on_a_patrols_post_does_not_load_with_the_raider_on_top():
    for name, m in all_maps().items():
        for n in [n for n in m["npcs"] if "patrol" in n]:
            w = World(seed=3)
            w.party.append(Mon("Yipper", 5, w.rnd))
            w.load_map(name, n["x"], n["y"], "up")
            v = World.from_dict(w.to_dict())
            assert (v.map, v.px, v.py) == (name, n["x"], n["y"]) and not v.npc_at(v.px, v.py), n["id"]


# ---------------------------------------------------------------- the roads
def test_both_roads_west_fork_by_how_many_tries_the_last_boss_took():
    for flags, prev, hub, back, long, main, soft, who, nxt in (
            (WEST, "brack", "Ash Gate", "Brush Creek", "Black Ridge", "Fire Road", "Creek Bed", "alda", "ash"),
            (YARD, "ash", "Mill Fork", "Lookout", "Wreck Row", "Haul Road", "Long Pipe", "rill", "rook")):
        a, w = game(*flags)
        for tier, want in ((1, {long}), (2, {long, main}), (3, {long, main, soft})):
            w.stats["tier:" + prev] = tier
            assert roads(w, hub) - {back} == want, (hub, tier)
            assert ("South" in meet(a, hub, who, "Which road", "Thanks")) == (tier == 3), (hub, tier)
        w.stats["tier:" + prev] = 1
        w.flags.add("beat:" + nxt)
        assert roads(w, hub) == {back, long, main, soft}, hub


def test_nothing_west_of_the_flats_opens_early():
    a, w = game(*MINE)
    assert "Ash Gate" not in roads(w, "Brush Creek") and "green_call" not in listed(a, "inbox")
    w.flags.add("beat:brack")
    assert "Ash Gate" in roads(w, "Brush Creek") and "green_call" in listed(a, "inbox")
    assert "Mill Fork" not in roads(w, "Lookout")
    w.flags.add("beat:ash")
    assert "Mill Fork" in roads(w, "Lookout") and "green_call" not in listed(a, "inbox")
    assert "Back Fence" not in roads(w, "Middletown") and "Back Fence" not in roads(w, "The Crusher")
    w.flags.add("sal_key")
    assert "Back Fence" in roads(w, "Middletown") and "Back Fence" in roads(w, "The Crusher")


def test_the_courier_post_goes_west_once_ash_is_beaten():
    a, w = game(*WEST + ("done:relayline",))
    try:
        read(a, "term_mesa", "post", "Further out", "West")
        raise AssertionError("the post goes west before Ash is beaten")
    except StopIteration:
        pass
    a, w = game(*YARD + ("done:relayline",))
    read(a, "term_mesa", "post", "Further out", "West", "Lastgreen")
    assert w.map == "Lastgreen" and not w.blocked(w.px, w.py)
    read(a, "term_barter", "barter_board")
    read(a, "term_green", "post", "Further out", "West", "Middletown")
    assert w.map == "Middletown" and not w.blocked(w.px, w.py)


# ---------------------------------------------------------------- chapter 8: the Burn Line
def ready(a):
    meet(a, "Lastgreen", "abel", "sparks", "Clear five")
    meet(a, "Lastgreen", "hattie", "Find her now")
    meet(a, "Lastgreen", "bas", "When did the bell", "second one")


def test_three_houses_ready_to_go_talk_the_warden_down():
    a, w = game(*WEST)
    meet(a, "Schoolhouse", "amity", "They're ready", "I'll be back")
    assert "job:early" in w.flags and "done:early" not in w.flags
    assert "Will it?" in meet(a, "Lookout", "ash", "[Ready]", "Give me a day")
    assert w.map == "Lookout Trail" and "beat:ash" not in w.flags and not w.blocked(w.px, w.py)
    ready(a)
    assert {"ready_abel", "ready_hattie", "ready_bas"} <= set(w.flags) and w.has_note("embers") and w.has_note("goearly")
    meet(a, "Lookout", "ash", "[Ready]")
    assert {"beat:ash", "passed:ash"} <= set(w.flags) and w.tier("ash") == 1
    meet(a, "Schoolhouse", "amity", "They're ready", "I'll be back")
    assert "done:early" in w.flags
    kits = w.bag["Field Kit"]
    assert "They're ready" not in meet(a, "Schoolhouse", "amity", "I'll be back") and w.bag["Field Kit"] == kits


def test_the_warden_can_be_fought_and_gets_one_of_three_answers():
    for pick, flag, k in (("Ring early", "ash_watch", 1), ("burn a line right", "ash_teach", 1), ("Go away", "ash_away", -1)):
        a, w = game(*WEST)
        said = meet(a, "Lookout", "ash", "Put the torch down", pick)
        assert {"beat:ash", "ash_talked", flag} <= set(w.flags) and "passed:ash" not in w.flags, pick
        assert w.karma == k and "I know fire" in said and "ash_after" not in listed(a, "inbox")
    a, w = game(*WEST + ("beat:ash", "passed:ash"))
    assert "ash_after" in listed(a, "inbox")
    read(a, "inbox", "ash_after", "Ring early")
    assert "ash_watch" in w.flags and "ash_after" not in listed(a, "inbox")


def test_the_wrong_advice_is_mended_and_nobody_repeats_a_gift():
    a, w = game(*WEST + ("job:early",))
    meet(a, "Lastgreen", "abel", "second bucket", "against the wall")
    meet(a, "Lastgreen", "hattie", "only a goat")
    meet(a, "Lastgreen", "bas", "You're right", "One's plenty")
    assert {"ready_abel", "ready_hattie", "ready_bas"} <= set(w.flags) and w.karma == 2
    for who in ("abel", "hattie", "bas"):
        meet(a, "Lastgreen", who)
    assert w.karma == 2


def test_one_room_is_kept_clean_of_smoke():
    a, w = game(*WEST + ("job:early",))
    hp = w.party[0].hp
    meet(a, "Schoolhouse", "amity", "so smoky", "let it blow", "Burn some sage", "One room", "I'll be back")
    assert w.party[0].hp < hp and {"job:smoke", "done:smoke"} <= set(w.flags) and w.has_note("smoke")
    assert "so smoky" not in meet(a, "Schoolhouse", "amity", "I'll be back")


def test_a_wire_is_live_and_a_burn_gets_cool_water():
    a, w = game(*WEST)
    hp = w.party[0].hp
    meet(a, "Fire Road", "kit", "go and look")
    assert w.party[0].hp < hp and w.has_note("wires")
    assert "Still live" in meet(a, "Fire Road", "kit")
    meet(a, "Packing Shed", "rowan", "Ice")
    assert w.has_note("burns") and w.bag["Cool Wrap"] == 1
    meet(a, "Packing Shed", "rowan")
    assert w.bag["Cool Wrap"] == 1


def test_the_teachers_on_the_sheltered_roads_give_their_things_once():
    for who, where, thing in (("lorne", "Creek Bed", "Cool Wrap"), ("zeb", "Long Pipe", "Trail Mix")):
        a, w = game(*YARD)
        meet(a, where, who)
        assert "beat:" + who in w.flags
        had = w.bag.get(thing, 0)
        if not had:
            meet(a, where, who)
            had = w.bag[thing]
        meet(a, where, who)
        assert had and w.bag[thing] == had, who


# ---------------------------------------------------------------- chapter 9: the Scrapyard
def test_rook_closes_the_line_of_a_friend_or_a_payer():
    a, w = game(*YARD)
    w.party[0] = Mon("Clawmaw", 95, w.rnd)
    assert "They said, who?" in meet(a, "The Crusher", "rook", "[Raiders]", "[2000", "Close the book", "But it all stays")
    assert "passed:rook" not in w.flags and {"beat:rook", "rook_trade"} <= set(w.flags) and "end" not in w.flags
    a, w = game(*YARD)
    w.rep["raiders"] = 3
    meet(a, "The Crusher", "rook", "[Raiders]")
    assert {"beat:rook", "passed:rook"} <= set(w.flags) and "end" not in w.flags and "rook_after" in listed(a, "inbox")
    a, w = game(*YARD)
    w.caps = 2100
    meet(a, "The Crusher", "rook", "[2000")
    assert "passed:rook" in w.flags and w.caps == 100


def test_each_answer_about_the_book_closes_it():
    for pick, flag, k in (("But it all stays", "rook_trade", 1), ("Out loud", "rook_out", 1), ("Two thirds, to me", "rook_deal", -3)):
        a, w = game(*YARD + ("beat:rook", "passed:rook"))
        w.karma = -3
        read(a, "inbox", "rook_after", pick)
        assert flag in w.flags and "end" not in w.flags and w.karma == k - 3 and "rook_after" not in listed(a, "inbox"), pick


def sal(*more):
    a, w = game(*YARD + more)
    w.load_map("Route 41", 1, 1, "down")
    assert any(n["id"] == "sal" for n in w.npcs)
    read(a, "inbox", "sal_call", "find you")
    w.load_map("Route 41", 1, 1, "down")
    assert "job:salsdebt" in w.flags and not any(n["id"] == "sal" for n in w.npcs)
    return a, w


def back(w):
    w.load_map("Route 41", 1, 1, "down")
    return any(n["id"] == "sal" for n in w.npcs)


def test_sals_debt_is_paid_fought_or_sold():
    a, w = sal()
    w.caps = 599
    assert "not six hundred" in meet(a, "Middletown", "sal2", "[600", "Sit tight")
    w.caps = 700
    meet(a, "Middletown", "sal2", "[600")
    assert w.caps == 100 and {"done:salsdebt", "sal_key", "echo:paid_debt"} <= set(w.flags) and back(w)
    a, w = sal()
    assert "three hundred" in meet(a, "Middletown", "grice", "Never heard")
    assert "done:salsdebt" not in w.flags and "beat:grice" not in w.flags
    meet(a, "Middletown", "grice", "done owing")
    assert {"done:salsdebt", "sal_key", "echo:fought_sal", "beat:grice"} <= set(w.flags) and back(w)
    a, w = sal()
    caps = w.caps
    meet(a, "Middletown", "sal2", "over here")
    assert w.caps == caps + 300 and "sal_key" not in w.flags and w.karma == -3 and not back(w)
    for g in (a,):
        w.load_map("Middletown", 1, 1, "down")
        assert not [n for n in w.npcs if n["id"] in ("sal2", "grice")]


def test_sal_knows_who_paid_his_debt_and_asks_no_toll():
    for who, picks in (("sal2", ("[600",)), ("grice", ("done owing",))):
        a, w = sal()
        w.caps = 700
        meet(a, "Middletown", who, *picks)
        assert "beat:sal" in w.flags
        assert "sleep at night" in meet(a, "Route 41", "sal"), who


def test_the_teachers_know_when_their_lesson_is_over():
    for who, where, new, old in (("lorne", "Creek Bed", "met the Warden", "The Warden fights"),
                                 ("zeb", "Long Pipe", "No more house rules", "Rook's house rules")):
        for after in (False, True):
            a, w = game(*WEST + (("beat:ash", "beat:rook") if after else ()))
            said = meet(a, where, who)
            assert (new in said) == after and (old in said) == (not after), who


def test_the_courier_screen_has_room_for_every_faction():
    a, w = game()
    rows = []
    g = a.g
    real = g.text
    g.text = lambda x, y, *r: (rows.append((y, r[0])), real(x, y, *r))[1]
    a.d_courier()
    g.text = real
    ys = sorted(y for y, _ in rows)
    assert dict((t, y) for y, t in rows)["Talks"] <= 284 and all(b - c >= 14 or b == c for c, b in zip(ys[3:], ys[4:])), rows


def test_the_ending_knows_lastgreen_was_ready():
    for flags, good in ((("passed:ash",), True), (("done:early",), True), ((), False)):
        a, w = game(*YARD + ("beat:rook", "rook_out") + flags)
        a.mode = "world"
        a.seen.clear()
        a.q.append(("do", a.play_ending))
        a.run_q()
        drive(a)
        assert ("gone in nine minutes" in text(a)) == good and ("half of Lastgreen" in text(a)) != good, flags


def test_four_tags_in_any_order_are_read_or_sold():
    where = {"tag_a": "Mill Fork", "tag_b": "Wreck Row", "tag_c": "Tire Maze", "tag_d": "Crane Yard"}
    a, w = game(*YARD)
    assert "leave it where it is" in meet(a, "Mill Fork", "tag_a") and "tag_a" not in w.flags
    for order, pick, flag in (("abcd", "Read them", "echo:read_tags"), ("dcba", "by weight", "echo:sold_tags")):
        a, w = game(*YARD)
        meet(a, "Middletown", "ilse", "[Four]", "keep looking")
        for i, k in enumerate(order):
            said = meet(a, where["tag_" + k], "tag_" + k)
            assert ("That's four" in said) == (i == 3), (order, k)
        meet(a, where["tag_a"], "tag_a")
        assert w.stats["tags"] == 4
        meet(a, "Middletown", "ilse", "[Four]", pick)
        assert {"done:tags", flag} <= set(w.flags)
        k = w.karma
        meet(a, "Middletown", "ilse")
        assert w.karma == k


def test_a_generator_runs_outside_and_nowhere_else():
    a, w = game(*YARD)
    hp = w.party[0].hp
    meet(a, "Bunkhouse", "dov", "warmer", "doorway", "Outside")
    assert w.party[0].hp < hp and "done:lights" in w.flags and w.has_note("generator")
    k = w.karma
    meet(a, "Bunkhouse", "dov")
    assert w.karma == k


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_") and getattr(f, "__module__", "") == __name__:
            f(); n += 1
    print(n, "raider country tests passed")
