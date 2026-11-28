#!/usr/bin/env python3
"""Headless difficulty checks for Dustbound, using the game's real battle engine (apps/dbound).

A simple, honest player is simulated: every turn it uses the damaging move with the best expected
damage (type chart, STAB and accuracy included), and when a critter faints it brings in the
strongest one left. It never uses items, never runs and ignores status moves, so the numbers are a
conservative floor for what a careful human does. Enemy moves are random, exactly as in the game.

    python3 tools/balance_sim.py                       # saved party vs every trainer
    python3 tools/balance_sim.py --save path/save.json -n 4000
    python3 tools/balance_sim.py --curve 6 16          # solo starters at each level vs the boss
    python3 tools/balance_sim.py --starters            # the saved party, with each starter in turn
    python3 tools/balance_sim.py --pacing              # EXP per wild fight and grind length

Battles use `Battle` straight from apps/dbound/battle.py, so changing the rules or the data there
changes these numbers. Use it before and after every balance change.
"""
import argparse
import json
import os
import random
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "apps"))
from dbound import data                       # noqa: E402
from dbound.battle import Battle              # noqa: E402
from dbound.mon import Mon                    # noqa: E402

FIXTURE = os.path.join(ROOT, "tests", "fixtures", "save-playtest1.json")
MAX_TURNS = 400


def trainers():
    """[(map, npc)] for every trainer in the game, in the order you meet them."""
    out = []
    for name in ("Route 1", "Cactus Flats"):
        for n in data.MAPS[name]["npcs"]:
            if "team" in n:
                out.append((name, n))
    return out


def trainer(npc_id):
    for _, n in trainers():
        if n["id"] == npc_id:
            return n
    raise KeyError(npc_id)


def expected_damage(me, foe, move):
    """Expected damage per use of `move` (no randomness, no stat stages): the engine's formula."""
    mtype, power, acc, _, _, _ = data.MOVES[move]
    if not power:
        return 0.0
    if mtype in data.PHYSICAL:
        a, d = me.str, foe.end
    else:
        a, d = me.int, foe.int
    if a > 255 or d > 255:
        a, d = a // 4, d // 4
    dmg = min(997, (2 * me.level // 5 + 2) * power * max(1, a) // max(1, d) // 50) + 2
    if mtype in me.types:
        dmg += dmg // 2
    for t in foe.types:
        dmg = dmg * data.CHART[mtype].get(t, 10) // 10
    return dmg * acc / 100.0


def best_move(bt):
    me, foe = bt.p.mon, bt.e.mon
    best, pick = -1.0, -1
    for i, mv in enumerate(me.moves):
        if me.pp[i] <= 0:
            continue
        e = expected_damage(me, foe, mv)
        if e > best:
            best, pick = e, i
    if pick < 0:                                 # only status moves left: use whatever has AP
        pick = next((i for i in range(len(me.moves)) if me.pp[i] > 0), 0)
    return pick


def replacement(bt):
    alive = [i for i, m in enumerate(bt.p.party) if not m.fainted and i != bt.p.active]
    return max(alive, key=lambda i: (bt.p.party[i].level, bt.p.party[i].hp)) if alive else -1


def play(party, npc, rnd):
    """One full trainer battle. Returns (won, turns, critters_standing, hp_left_fraction)."""
    team = [Mon(sp, lv, rnd) for sp, lv in npc["team"]]
    bt = Battle(party, team, rnd, trainer=npc, bag={})
    bt.start()
    turns = 0
    while bt.result is None and turns < MAX_TURNS:
        turns += 1
        if bt.need_switch:
            bt.switch(replacement(bt))
        else:
            bt.fight(best_move(bt))
    standing = sum(1 for m in party if not m.fainted)
    left = sum(max(0, m.hp) for m in party) / max(1, sum(m.maxhp for m in party))
    return bt.result == "win", turns, standing, left


def fresh(dicts, order):
    """Healed copies of saved critters. order: 'strongest' (lead = highest level) or 'saved'."""
    party = []
    for d in dicts:
        m = Mon.from_dict(d)
        m.heal_full()
        party.append(m)
    if order == "strongest":
        party.sort(key=lambda m: (-m.level, -m.maxhp))
    return party


def run(make_party, npc, n, seed):
    """Win rate and averages over n trials (new random DVs for the enemy every trial)."""
    r = random.Random(seed)
    rnd = lambda k: r.randrange(k)           # noqa: E731
    wins = turns = standing = 0
    left = 0.0
    for _ in range(n):
        ok, t, s, h = play(make_party(rnd), npc, rnd)
        wins += ok
        turns += t
        standing += s
        left += h
    return {"win": wins / n, "turns": turns / n, "standing": standing / n, "hp_left": left / n}


def fmt(label, r):
    return "  %-42s win %5.1f%%   %4.1f turns   %.1f critters left, %3.0f%% HP" % (
        label, 100 * r["win"], r["turns"], r["standing"], 100 * r["hp_left"])


def report_save(path, n, seed):
    d = json.load(open(path))
    party = d["party"]
    print("Saved party vs each trainer (%d trials each, best-damage play, no items):" % n)
    for mapname, npc in trainers():
        team = ", ".join("%s Lv%d" % t for t in npc["team"])
        print("%s - %s: %s" % (mapname, npc["name"], team))
        print(fmt("whole party, strongest first", run(lambda rnd: fresh(party, "strongest"), npc, n, seed)))
        print(fmt("whole party, saved order (lead %s)" % party[0]["s"],
                  run(lambda rnd: fresh(party, "saved"), npc, n, seed)))
        starters = [x for x in party if x["s"] in data.STARTERS]
        for x in starters:
            print(fmt("%s alone (Lv%d)" % (x["s"], x["l"]), run(lambda rnd: fresh([x], "saved"), npc, n, seed)))


def report_starters(path, n, seed):
    """The saved party vs the boss, replacing its starter with each starter at the same level."""
    d = json.load(open(path))
    npc = trainer("vex")
    own = next((x for x in d["party"] if x["s"] in data.STARTERS), None)
    if own is None:
        print("The saved party has no starter critter.")
        return
    print("Saved party vs %s (%d trials, strongest first, no items): starter swapped for each choice at Lv%d" %
          (npc["name"], n, own["l"]))
    others = [x for x in d["party"] if x is not own]
    for sp in data.STARTERS:
        def make(rnd, sp=sp):
            party = fresh(others, "saved") + [Mon(sp, own["l"], rnd)]
            party.sort(key=lambda m: (-m.level, -m.maxhp))
            return party
        print(fmt("%s%s" % (sp, "  (the one picked)" if sp == own["s"] else ""), run(make, npc, n, seed)))


def avg_exp(table, species_exp=None):
    """Mean EXP from one wild fight, fought alone. table = [(weight %, species, level)]."""
    return sum(w * (data.SPECIES[sp][3] * lv // 7) for w, sp, lv in table) / 100.0


def report_pacing():
    gap = 10 ** 3 - 5 ** 3                       # Lv5 starter -> Lv10, medium-fast curve (level^3)
    print("Wild-fight pacing (EXP per fight when you fight alone; a Lv5 starter needs %d EXP to reach Lv10):" % gap)
    for name in ("Route 1", "Cactus Flats"):
        m = data.MAPS[name]
        e = avg_exp(m["wild"])
        per = 256.0 / m["rate"]
        scrub = sum(r.count(",") for r in m["rows"])
        print("  %-13s %2d scrub tiles, 1 fight per ~%.1f scrub steps, avg %.1f EXP: Lv10 takes ~%.0f fights (~%.0f scrub steps)" %
              (name, scrub, per, e, gap / e, gap / e * per))
    print("  Trainer prizes (reward x last critter's level): " + ", ".join(
        "%s %d caps" % (n["name"], n["reward"] * n["team"][-1][1]) for _, n in trainers()) +
        "; start purse %d, shop: " % data.START_CAPS + ", ".join("%s %d" % (k, v[0]) for k, v in data.ITEMS.items()))


def report_curve(lo, hi, n, seed):
    npc = trainer("vex")
    team = ", ".join("%s Lv%d" % t for t in npc["team"])
    print("Boss %s (%s): win rate of ONE critter on its own, by level (%d trials each)" % (npc["name"], team, n))
    print("  %-10s" % "level" + "".join("%7d" % lv for lv in range(lo, hi + 1)))
    for sp in data.STARTERS:
        row = []
        for lv in range(lo, hi + 1):
            r = run(lambda rnd, sp=sp, lv=lv: [Mon(sp, lv, rnd)], npc, n, seed)
            row.append("%6.0f%%" % (100 * r["win"]))
        print("  %-10s" % sp + "".join(row))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--save", default=FIXTURE, help="save.json to take the party from (default: the playtest-1 fixture)")
    ap.add_argument("-n", type=int, default=1000, help="trials per line")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--curve", nargs=2, type=int, metavar=("LO", "HI"), help="solo-starter win rate by level")
    ap.add_argument("--starters", action="store_true", help="swap the saved starter for each choice")
    ap.add_argument("--pacing", action="store_true", help="EXP per wild fight and grind length")
    a = ap.parse_args()
    if a.pacing:
        report_pacing()
    elif a.starters:
        report_starters(a.save, a.n, a.seed)
    elif a.curve:
        report_curve(a.curve[0], a.curve[1], a.n, a.seed)
    else:
        report_save(a.save, a.n, a.seed)


if __name__ == "__main__":
    main()
