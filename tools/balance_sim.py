#!/usr/bin/env python3
"""Headless difficulty checks for Dustbound, using the game's real battle engine (apps/dbound).

A simple, honest player is simulated: every turn it uses the damaging move with the best expected
damage (type chart, STAB and accuracy included), and when a critter faints it brings in the
strongest one left. It never uses items, never runs and ignores status moves, so the numbers are a
conservative floor for what a careful human does. Enemies choose exactly as in the game: wild
critters at random, trainers with the trainer AI in battle.py.

    python3 tools/balance_sim.py                       # saved party vs every trainer
    python3 tools/balance_sim.py --save path/save.json -n 4000
    python3 tools/balance_sim.py --curve 6 16          # solo starters at each level vs the boss
    python3 tools/balance_sim.py --starters            # the saved party, with each starter in turn
    python3 tools/balance_sim.py --pacing              # EXP per wild fight and grind length
    python3 tools/balance_sim.py --targets             # the 1.3 (Vex) and Drop A (Volta) targets, pass or miss
    python3 tools/balance_sim.py --economy             # the 1.4 caps ledger of an intended run, and the road north
    python3 tools/balance_sim.py --aim                 # party win rates by aiming policy (roadmap 3.2)

Battles use `Battle` straight from apps/dbound/battle.py, so changing the rules or the data there
changes these numbers. Use it before and after every balance change.

Exit code: 1 when --targets or --economy ends with MISSED (so a loop over seeds can be checked
with $?), else 0.
"""
import argparse
import json
import os
import random
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "apps"))
from dbound import data, world                # noqa: E402
from dbound.battle import Battle, PLAYER      # noqa: E402
from dbound.book import FileCard              # noqa: E402
from dbound.mon import Mon, team as make_team  # noqa: E402

FIXTURE = os.path.join(ROOT, "tests", "fixtures", "save-playtest1.json")
MAX_TURNS = 400
world.mount(FileCard())         # the maps, trainers and wild tables come from apps/dbound/maps.txt
MAPS = world.all_maps()


def trainers():
    """[(map, npc)] for every trainer in the game, in the order you meet them."""
    out = []
    first = ("Route 41", "Brush Creek", "Route 73", "Hillsboro")
    for name in first + tuple(k for k in MAPS if k not in first):
        for n in MAPS[name]["npcs"]:
            if "team" in n and (not n.get("wild") or n.get("boss")):      # (a wild critter on a tile is no trainer)
                out.append((name, n))
    return out


def trainer(npc_id):
    if npc_id == "volta2":                              # Volta, once more: her second team
        n = dict(trainer("volta"))
        n["team"] = n["team2"]
        return n
    for _, n in trainers():
        if n["id"] == npc_id:
            return n
    raise KeyError(npc_id)


def expected_damage(me, foe, move, head=False):
    """Expected damage per use of `move` (no randomness, no stat stages): the engine's formula,
    crits included (Battle.crit_chance in 256; a crit doubles the level)."""
    mtype, power, acc, _, eff, _ = data.MOVES[move]
    if not power:
        return 0.0
    if mtype in data.PHYSICAL:
        a, d = me.str, foe.end
    else:
        a, d = me.int, foe.int
    if a > 255 or d > 255:
        a, d = a // 4, d // 4
    p = Battle.crit_chance(me, eff == "high_crit", head) / 256.0
    out = 0.0
    for lv, w in ((me.level, 1.0 - p), (2 * me.level, p)):
        dmg = min(997, (2 * lv // 5 + 2) * power * max(1, a) // max(1, d) // 50) + 2
        if mtype in me.types:
            dmg += dmg // 2
        for t in foe.types:
            dmg = dmg * data.CHART[mtype].get(t, 10) // 10
        out += dmg * w
    return out * acc / 100.0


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


def play(party, npc, rnd, aim=None, rule=None):
    """One full trainer battle. Returns (won, turns, critters_standing, hp_left_fraction).
    aim: None (never aims, the floor every target uses) or a policy from AIMS."""
    team = make_team(npc["team"], rnd)
    bt = Battle(party, team, rnd, trainer=npc, bag={}, rule=rule)
    bt.start()
    turns = 0
    while bt.result is None and turns < MAX_TURNS:
        turns += 1
        if bt.need_switch:
            bt.switch(replacement(bt))
        else:
            i = best_move(bt)
            bt.fight(i, aim(bt, i) if aim else 0)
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


def run(make_party, npc, n, seed, aim=None):
    """Win rate and averages over n trials (new random DVs for the enemy every trial)."""
    r = random.Random(seed)
    rnd = lambda k: r.randrange(k)           # noqa: E731
    wins = turns = standing = 0
    left = 0.0
    for _ in range(n):
        ok, t, s, h = play(make_party(rnd), npc, rnd, aim)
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
        team = ", ".join("%s Lv%d" % t[:2] for t in npc["team"])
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


def route2_pacing():
    """Drop A: (mean EXP of a Route 73 wild fight, the EXP Wren, Bo and Ines give, the wild fights
    until a Lv11 lead is Lv15, the wild fights until three Lv9 on the bench are Lv13 on half shares)."""
    e = avg_exp(MAPS["Route 73"]["wild"])
    tx = sum(data.SPECIES[t[0]][3] * t[1] // 7 * data.TRAINER_BASE_EXP_BONUS // 10
             for nid in ("wren", "bo", "ines") for t in trainer(nid)["team"])
    return e, tx, max(0, 15 ** 3 - 11 ** 3 - tx) / e, max(0, 13 ** 3 - 9 ** 3 - tx / 2) / (e / 2)


def route2_plan():
    """Drop A: the levels (lead, bench) after the plan's ROUTE2_FIGHTS wild fights and the three
    trainers, for a Lv11 lead that fights them all and three Lv9 on half shares."""
    e, tx = route2_pacing()[:2]
    lv = lambda x: max(n for n in range(1, 101) if n ** 3 <= x)       # noqa: E731
    return lv(11 ** 3 + tx + ROUTE2_FIGHTS * e), lv(9 ** 3 + tx / 2 + ROUTE2_FIGHTS * e / 2)


def report_pacing():
    gap = 10 ** 3 - 5 ** 3                       # Lv5 starter -> Lv10, medium-fast curve (level^3)
    print("Wild-fight pacing (EXP per fight when you fight alone; a Lv5 starter needs %d EXP to reach Lv10):" % gap)
    for name in ("Route 41", "Brush Creek"):
        m = MAPS[name]
        e = avg_exp(m["wild"])
        per = 256.0 / m["rate"]
        scrub = sum(r.count(",") for r in m["rows"])
        print("  %-13s %2d scrub tiles, 1 fight per ~%.1f scrub steps, avg %.1f EXP: Lv10 takes ~%.0f fights (~%.0f scrub steps)" %
              (name, scrub, per, e, gap / e, gap / e * per))
    print("  Trainer prizes (reward x last critter's level): " + ", ".join(
        "%s %d caps" % (n["name"], n["reward"] * n["team"][-1][1]) for _, n in trainers() if "reward" in n) +
        "; start purse %d, shop: " % data.START_CAPS + ", ".join("%s %d" % (k, v[0]) for k, v in data.ITEMS.items()))
    e, tx, lead, bench = route2_pacing()          # Drop A: the bench share (half) for the ones that sit out
    print("  Route 73: avg %.1f EXP a fight, and Wren, Bo and Ines give %d. A Lv11 lead reaches Lv15 in ~%.0f fights;"
          " three Lv9 on the bench reach Lv13 in ~%.0f (~%.0f if each had to fight alone)" % (
              e, tx, lead, bench, 3 * (13 ** 3 - 9 ** 3) / e))
    print("  The plan's %d Route 73 fights (--economy) leave that lead at Lv%d and the bench at Lv%d;"
          " Volta's targets play Lv%d + three Lv%d" % ((ROUTE2_FIGHTS,) + route2_plan() + VOLTA_PARTY))


# ---------------------------------------------------------------- the 1.3 balance targets
# A "Lv9-10 party" is a starter at Lv10 leading three Lv9 critters caught on the way. Every
# 3-critter mix of the six wild species is played and averaged, so no one mix decides the result.
COMPANIONS = ("Yipper", "Glowrat", "Scorpling", "Flyblow", "Hornback", "Rattler")
SOLO_LEVELS = (11, 12, 13, 14)
PARTY_BAND = (0.60, 0.75)       # each starter's Lv9-10 party vs the boss, no items
SOLO_SPREAD = 0.15              # max - min solo win rate of the starters at one level
SOLO10_MAX = 0.25               # a lone Lv10 starter must not beat the boss more often than this
MIX_MIN = 0.30                  # and no single companion mix may win less often than this: the
                                # two guards keep a tuning from meeting the band by a trivial boss
                                # or by leaning on one lucky catch
ROUTE_MIN = 0.70                # guardrail: a starter at Lv6 alone vs Sal, and at Lv7 with two
                                # Lv5 companions (every mix) vs Moe, wins at least this


def companion_mixes():
    from itertools import combinations
    return list(combinations(COMPANIONS, 3))


def mix_rates(starter, n, seed, boss="vex"):
    """Win rate vs the boss of [starter Lv10] + each mix of three Lv9 companions, one per mix."""
    npc = trainer(boss)
    mixes = companion_mixes()
    per = max(1, n // len(mixes))
    out = []
    for k, mix in enumerate(mixes):
        make = lambda rnd, mix=mix: [Mon(starter, 10, rnd)] + [Mon(c, 9, rnd) for c in mix]   # noqa: E731
        out.append(run(make, npc, per, seed + k)["win"])
    return out


def party_rate(starter, n, seed, boss="vex"):
    """Mean win rate vs the boss of [starter Lv10] + every mix of three Lv9 companions."""
    r = mix_rates(starter, n, seed, boss)
    return sum(r) / len(r)


def route_party_rate(starter, n, seed):
    """[starter Lv7] + every mix of two Lv5 companions vs Prospector Moe."""
    from itertools import combinations
    mixes = list(combinations(COMPANIONS, 2))
    per = max(1, n // len(mixes))
    tot = 0.0
    for k, mix in enumerate(mixes):
        make = lambda rnd, mix=mix: [Mon(starter, 7, rnd)] + [Mon(c, 5, rnd) for c in mix]   # noqa: E731
        tot += run(make, trainer("moe"), per, seed + k)["win"]
    return tot / len(mixes)


def targets(n=1200, seed=1):
    """Every number the 1.3 targets are judged on (tests/test_balance.py checks them)."""
    out = {"party": {}, "mixmin": {}, "solo10": {}, "solo": {}, "route": {}, "fixture": {}}
    for sp in data.STARTERS:
        r = mix_rates(sp, n, seed)
        out["party"][sp] = sum(r) / len(r)
        out["mixmin"][sp] = min(r)
        out["solo10"][sp] = run(lambda rnd, sp=sp: [Mon(sp, 10, rnd)], trainer("vex"), n // 4, seed)["win"]
        out["solo"][sp] = {lv: run(lambda rnd, sp=sp, lv=lv: [Mon(sp, lv, rnd)], trainer("vex"), n, seed)["win"]
                           for lv in SOLO_LEVELS}       # n trials a cell: the spread is judged on them
        out["route"][sp] = {"sal": run(lambda rnd, sp=sp: [Mon(sp, 6, rnd)], trainer("sal"), n // 4, seed)["win"],
                            "moe": route_party_rate(sp, n // 2, seed)}
    d = json.load(open(FIXTURE))
    own = next(x for x in d["party"] if x["s"] in data.STARTERS)
    others = [x for x in d["party"] if x is not own]
    for sp in data.STARTERS:
        def make(rnd, sp=sp):
            party = fresh(others, "saved") + [Mon(sp, own["l"], rnd)]
            party.sort(key=lambda m: (-m.level, -m.maxhp))
            return party
        out["fixture"][sp] = run(make, trainer("vex"), n // 4, seed)["win"]
    return out


def misses(t):
    """The targets a targets() result fails, as readable lines (empty = all met)."""
    bad = []
    lo, hi = PARTY_BAND
    for sp, r in t["party"].items():
        if not lo <= r <= hi:
            bad.append("%s Lv9-10 party wins %.0f%%, target %.0f-%.0f%%" % (sp, 100 * r, 100 * lo, 100 * hi))
    for sp in data.STARTERS:
        if t["mixmin"][sp] < MIX_MIN:
            bad.append("%s Lv9-10 party: its worst mix wins %.0f%%, target >= %.0f%%" % (
                sp, 100 * t["mixmin"][sp], 100 * MIX_MIN))
        if t["solo10"][sp] > SOLO10_MAX:
            bad.append("%s alone at Lv10 wins %.0f%%, target <= %.0f%%" % (sp, 100 * t["solo10"][sp], 100 * SOLO10_MAX))
    for lv in SOLO_LEVELS:
        rates = [t["solo"][sp][lv] for sp in data.STARTERS]
        if max(rates) - min(rates) > SOLO_SPREAD:
            bad.append("solo Lv%d spread %.0f points (%s), target <= %.0f" % (
                lv, 100 * (max(rates) - min(rates)),
                ", ".join("%s %.0f%%" % (sp, 100 * t["solo"][sp][lv]) for sp in data.STARTERS), 100 * SOLO_SPREAD))
    for sp, r in t["route"].items():
        for who, v in r.items():
            if v < ROUTE_MIN:
                bad.append("%s vs %s wins %.0f%%, target >= %.0f%%" % (sp, who, 100 * v, 100 * ROUTE_MIN))
    return bad


def report_targets(n, seed):
    t = targets(n, seed)
    print("1.3 balance targets (best-damage play, no items; trainers use their real AI)")
    print("  Lv9-10 party vs Boss Vex (mean of %d companion mixes), target %.0f-%.0f%%:" % (
        len(companion_mixes()), 100 * PARTY_BAND[0], 100 * PARTY_BAND[1]))
    for sp in data.STARTERS:
        print("    %-8s %5.1f%%   worst mix %3.0f%% (>= %.0f%%)   alone at Lv10 %3.0f%% (<= %.0f%%)" % (
            sp, 100 * t["party"][sp], 100 * t["mixmin"][sp], 100 * MIX_MIN,
            100 * t["solo10"][sp], 100 * SOLO10_MAX))
    print("  Starter alone vs Boss Vex, target spread <= %.0f points:" % (100 * SOLO_SPREAD))
    print("    %-8s" % "level" + "".join("%7d" % lv for lv in SOLO_LEVELS))
    for sp in data.STARTERS:
        print("    %-8s" % sp + "".join("%6.0f%%" % (100 * t["solo"][sp][lv]) for lv in SOLO_LEVELS))
    print("  Route guardrail (starter Lv6 alone vs Sal; Lv7 + two Lv5 vs Moe), target >= %.0f%%:" % (100 * ROUTE_MIN))
    for sp in data.STARTERS:
        print("    %-8s Sal %5.1f%%   Moe %5.1f%%" % (sp, 100 * t["route"][sp]["sal"], 100 * t["route"][sp]["moe"]))
    print("  Playtest-1 party with each starter at Lv10 (for reference, no target):")
    for sp in data.STARTERS:
        print("    %-8s %5.1f%%" % (sp, 100 * t["fixture"][sp]))
    bad = misses(t)
    print("  " + ("ALL TARGETS MET" if not bad else "MISSED:\n    " + "\n    ".join(bad)))
    return bad


# ---------------------------------------------------------------- Drop A: Route 73 and Mayor Volta
# The expected party at Volta is a Lv15 starter leading three Lv13 critters. Every mix of three of
# the 11 species you can catch before her (the six above and Route 73's five) is played and averaged.
# Volta is a soft type check on purpose: her Sparkjaw (FERAL/TECH) takes 4x from RAD and 2x from GRIT,
# and her team says so in-game (her "before" lines, Ines's "after" lines). A crew with no RAD critter
# wins far less at the planned level, so the guards below keep that a hint and never a wall: such a
# crew must still win now and then (NORAD_MIN), win often after two more levels (GRIND), and every
# Route 73 catch must help (CATCH_GAIN, SPECIES_MIN).
NEW_COMPANIONS = ("Plodshell", "Ramshack", "Tincrab", "Glazard", "Sootwing")
POOL = COMPANIONS + NEW_COMPANIONS
VOLTA_PARTY = (15, 13)          # starter, companions
VOLTA_SOLO_MAX = 0.25           # a lone Lv15 starter wins at most this often
CARRY = (17, 0.50)              # a lone starter two levels over the party wins at most this often
VOLTA_SPREAD = 0.10             # max - min of the three starters' party rates
CATCH_GAIN = 0.10               # mixes with a Route 73 catch win this much more often than old-only ones
OLD_MIN = 0.45                  # and an old-only crew still wins at least this often
NORAD_MIN = 0.15                # crews with no RAD critter (the check) still win this often at Lv15 + 13s,
GRIND = (17, 15, 0.40)          # and this often (starter Lv, companion Lv, rate) two levels higher
THIN = (11, 0.30)               # the thin path: a Lv15 starter + three Lv11 (companion Lv, rate) over all mixes
SPECIES_MIN = 0.0               # each Route 73 species: crews holding it minus old-only crews, over the starters
ROUTE2_GUARD = (("wren", 11, 9, COMPANIONS), ("bo", 12, 11, POOL), ("ines", 13, 12, POOL))
# (who, starter level, companion level, pool): each starter's mean over the 3-mixes wins >= ROUTE_MIN


def pool_rates(starter, npc_id, lv_s, lv_c, pool, n, seed, aim=None):
    """{mix: win rate} of [starter Lv lv_s] + each 3-mix of pool at Lv lv_c; n battles in all."""
    from itertools import combinations
    npc = trainer(npc_id)
    mixes = list(combinations(pool, 3))
    per = max(1, n // len(mixes))
    out = {}
    for k, mix in enumerate(mixes):
        make = lambda rnd, mix=mix: [Mon(starter, lv_s, rnd)] + [Mon(c, lv_c, rnd) for c in mix]   # noqa: E731
        out[mix] = run(make, npc, per, seed + k, aim)["win"]
    return out


def is_rad(c):
    return data.RAD in data.SPECIES[c][0]


def targets2(n=2400, seed=1):
    """Every number the Drop A targets are judged on (tests/test_balance.py checks them)."""
    out = {"party": {}, "bynew": {}, "norad": {}, "grind": {}, "thin": {}, "solo": {}, "carry": {},
           "guard": {}, "species": {}}
    lv_s, lv_c = VOLTA_PARTY
    volta = trainer("volta")
    plain = tuple(c for c in POOL if not is_rad(c))         # the crews that have no RAD critter
    rates = {}
    for sp in data.STARTERS:
        r = rates[sp] = pool_rates(sp, "volta", lv_s, lv_c, POOL, n, seed)
        out["party"][sp] = sum(r.values()) / len(r)
        by = {}
        for mix, v in r.items():
            by.setdefault(sum(c in NEW_COMPANIONS for c in mix), []).append(v)
        out["bynew"][sp] = {k: sum(v) / len(v) for k, v in by.items()}
        out["bynew"][sp]["new"] = sum(sum(v) for k, v in by.items() if k) / sum(len(v) for k, v in by.items() if k)
        no = [v for mix, v in r.items() if not any(is_rad(c) for c in mix)]
        out["norad"][sp] = sum(no) / len(no)
        g = pool_rates(sp, "volta", GRIND[0], GRIND[1], plain, n, seed)
        out["grind"][sp] = sum(g.values()) / len(g)
        t = pool_rates(sp, "volta", lv_s, THIN[0], POOL, n, seed)
        out["thin"][sp] = sum(t.values()) / len(t)
        out["solo"][sp] = run(lambda rnd, sp=sp: [Mon(sp, lv_s, rnd)], volta, n, seed)["win"]
        out["carry"][sp] = run(lambda rnd, sp=sp: [Mon(sp, CARRY[0], rnd)], volta, n, seed)["win"]
        out["guard"][sp] = {}
        for who, a, b, pool in ROUTE2_GUARD:
            g = pool_rates(sp, who, a, b, pool, n // 2, seed)
            out["guard"][sp][who] = sum(g.values()) / len(g)
    old = [v for sp in data.STARTERS for mix, v in rates[sp].items() if not set(mix) & set(NEW_COMPANIONS)]
    for c in NEW_COMPANIONS:
        have = [v for sp in data.STARTERS for mix, v in rates[sp].items() if c in mix]
        out["species"][c] = sum(have) / len(have) - sum(old) / len(old)
    return out


def misses2(t):
    """The Drop A targets a targets2() result fails, as readable lines (empty = all met)."""
    bad = []
    lo, hi = PARTY_BAND
    for sp in data.STARTERS:
        r, b = t["party"][sp], t["bynew"][sp]
        if not lo <= r <= hi:
            bad.append("%s Lv15+13s party vs Volta wins %.1f%%, target %.0f-%.0f%%" % (sp, 100 * r, 100 * lo, 100 * hi))
        if t["solo"][sp] > VOLTA_SOLO_MAX:
            bad.append("%s alone at Lv15 beats Volta %.0f%%, target <= %.0f%%" % (sp, 100 * t["solo"][sp], 100 * VOLTA_SOLO_MAX))
        if t["carry"][sp] > CARRY[1]:
            bad.append("%s alone at Lv%d beats Volta %.0f%%, target <= %.0f%%" % (sp, CARRY[0], 100 * t["carry"][sp], 100 * CARRY[1]))
        if b[0] < OLD_MIN:
            bad.append("%s old-only crews win %.0f%%, target >= %.0f%%" % (sp, 100 * b[0], 100 * OLD_MIN))
        if b["new"] - b[0] < CATCH_GAIN:
            bad.append("%s: a Route 73 catch adds %.0f points, target >= %.0f" % (sp, 100 * (b["new"] - b[0]), 100 * CATCH_GAIN))
        if t["norad"][sp] < NORAD_MIN:
            bad.append("%s crews with no RAD critter win %.0f%%, target >= %.0f%%" % (sp, 100 * t["norad"][sp], 100 * NORAD_MIN))
        if t["grind"][sp] < GRIND[2]:
            bad.append("%s crews with no RAD critter at Lv%d+%ds win %.0f%%, target >= %.0f%%" % (
                sp, GRIND[0], GRIND[1], 100 * t["grind"][sp], 100 * GRIND[2]))
        if t["thin"][sp] < THIN[1]:
            bad.append("%s Lv15 + three Lv%d wins %.0f%%, target >= %.0f%%" % (sp, THIN[0], 100 * t["thin"][sp], 100 * THIN[1]))
        for who, v in t["guard"][sp].items():
            if v < ROUTE_MIN:
                bad.append("%s vs %s wins %.0f%%, target >= %.0f%%" % (sp, who, 100 * v, 100 * ROUTE_MIN))
    for c, d in t["species"].items():
        if d < SPECIES_MIN:
            bad.append("catching %s makes Volta %.1f points harder than old-only crews" % (c, -100 * d))
    r = [t["party"][sp] for sp in data.STARTERS]
    if max(r) - min(r) > VOLTA_SPREAD:
        bad.append("Volta party spread %.1f points, target <= %.0f" % (100 * (max(r) - min(r)), 100 * VOLTA_SPREAD))
    return bad


def report_targets2(n, seed):
    """Prints the Drop A targets (the layout below is the reference output; only the verdict lines
    ALL DROP A TARGETS MET and MISSED: are relied on) and returns the misses."""
    t = targets2(n, seed)
    print("Drop A targets (best-damage play, no items, no aiming; trainers use their real AI)")
    print("  Lv15 starter + three Lv13 vs Mayor Volta (mean of %d mixes of %d species), target %.0f-%.0f%%," % (
        len(list(__import__("itertools").combinations(POOL, 3))), len(POOL), 100 * PARTY_BAND[0], 100 * PARTY_BAND[1]))
    print("  spread <= %.0f points; alone at Lv15 <= %.0f%%; alone at Lv%d <= %.0f%%:" % (
        100 * VOLTA_SPREAD, 100 * VOLTA_SOLO_MAX, CARRY[0], 100 * CARRY[1]))
    for sp in data.STARTERS:
        print("    %-8s %5.1f%%   alone Lv15 %3.0f%%   alone Lv%d %3.0f%%" % (
            sp, 100 * t["party"][sp], 100 * t["solo"][sp], CARRY[0], 100 * t["carry"][sp]))
    print("  The type check (Sparkjaw takes 4x from RAD): crews with no RAD critter at Lv15 + 13s >= %.0f%%,"
          % (100 * NORAD_MIN))
    print("  the same crews at Lv%d + %ds >= %.0f%%; the thin path (Lv15 + three Lv%d, every mix) >= %.0f%%:" % (
        GRIND[0], GRIND[1], 100 * GRIND[2], THIN[0], 100 * THIN[1]))
    for sp in data.STARTERS:
        print("    %-8s no RAD %3.0f%%   no RAD, Lv%d+%ds %3.0f%%   thin path %3.0f%%" % (
            sp, 100 * t["norad"][sp], GRIND[0], GRIND[1], 100 * t["grind"][sp], 100 * t["thin"][sp]))
    print("  Catching pays (mean win rate by Route 73 critters in the mix; old-only >= %.0f%%, gain >= %.0f):" % (
        100 * OLD_MIN, 100 * CATCH_GAIN))
    for sp in data.STARTERS:
        b = t["bynew"][sp]
        print("    %-8s 0 new %3.0f%%   1 new %3.0f%%   2 new %3.0f%%   3 new %3.0f%%   any new %3.0f%%" % (
            sp, 100 * b[0], 100 * b[1], 100 * b[2], 100 * b[3], 100 * b["new"]))
    print("  Each Route 73 species, crews holding it minus old-only crews (all starters), >= %+.0f points: " % (
        100 * SPECIES_MIN) + "   ".join("%s %+.1f" % (c, 100 * d) for c, d in t["species"].items()))
    print("  Route 73 guardrail (Wren: Lv11 + three Lv9 old; Bo: Lv12 + three Lv11; Ines: Lv13 + three Lv12), >= %.0f%%:" % (
        100 * ROUTE_MIN))
    for sp in data.STARTERS:
        print("    %-8s " % sp + "   ".join("%s %5.1f%%" % (w, 100 * v) for w, v in t["guard"][sp].items()))
    bad = misses2(t)
    print("  " + ("ALL DROP A TARGETS MET" if not bad else "MISSED:\n    " + "\n    ".join(bad)))
    return bad


# ---------------------------------------------------------------- 1.4 "Storm season"
# Two bosses with a rule of their own and the roads to them. Crews are a starter and three
# catches; every battle draws its three from the pool, so a figure is a mean over the mixes.
# No items and no aiming, as above. Brine is played both ways: with the tank drained (no rule)
# and with the water up (its shell hardens every turn), which must cost a crew dearly.
POOL3 = POOL + ("Mudhopper", "Voltick", "Murkbat")
POOL4 = POOL3 + ("Siltfang",)
STORM = {"brine": (17, 15, POOL3), "quill": (21, 18, POOL4)}
STORM_BAND = (0.55, 0.85)       # the mean of the three starters' crews
STORM_MIN = 0.35                # and no starter's crews win less often than this
STORM_SOLO = {"brine": 0.75, "quill": 0.25}     # a lone starter one level up, against the boss's rule
SHELL_COST = 0.20               # what leaving the tank full costs a crew
STORM_ROAD_MIN = 0.50           # every trainer on the roads, for each starter's crews
STORM_ROADS = (((16, 14, POOL), ("flo", "nash", "wick", "yara", "gus", "dree", "hob", "mott", "rix")),
               ((18, 16, POOL3), ("tess", "rho", "io", "cade", "vance", "pim", "fern", "voss", "lux")))


def crew_rate(starter, npc_id, lv_s, lv_c, pool, n, seed, rule=None):
    """Win rate of the starter and three catches drawn from pool each battle (lv_c 0: alone)."""
    r = random.Random(seed)
    rnd = lambda k: r.randrange(k)           # noqa: E731
    npc, wins = trainer(npc_id), 0
    for _ in range(n):
        party = [Mon(starter, lv_s, rnd)] + [Mon(c, lv_c, rnd) for c in (r.sample(pool, 3) if lv_c else ())]
        wins += play(party, npc, rnd, rule=rule)[0]
    return wins / n


def targets3(n=2400, seed=1):
    out = {"party": {}, "solo": {}, "full": {}, "road": {}}
    for sp in data.STARTERS:
        for who, (a, b, pool) in STORM.items():
            rule = (trainer(who).get("rule") or [None])[0]
            out["party"][who, sp] = crew_rate(sp, who, a, b, pool, n // 4, seed, None if who == "brine" else rule)
            out["solo"][who, sp] = crew_rate(sp, who, a + 1, 0, pool, n // 4, seed, rule)
            if who == "brine":
                out["full"][sp] = crew_rate(sp, who, a, b, pool, n // 4, seed, rule)
        for (a, b, pool), ids in STORM_ROADS:
            for who in ids:
                out["road"][who, sp] = crew_rate(sp, who, a, b, pool, n // 12, seed)
    return out


def misses3(t):
    bad = []
    for who, (a, b, _) in STORM.items():
        rates = [t["party"][who, sp] for sp in data.STARTERS]
        mean = sum(rates) / len(rates)
        if not STORM_BAND[0] <= mean <= STORM_BAND[1] or min(rates) < STORM_MIN:
            bad.append("Lv%d+%ds crews vs %s win %s, target a mean of %.0f-%.0f%% and none under %.0f%%" % (
                a, b, who, "/".join("%.0f%%" % (100 * r) for r in rates),
                100 * STORM_BAND[0], 100 * STORM_BAND[1], 100 * STORM_MIN))
        for sp in data.STARTERS:
            if t["solo"][who, sp] > STORM_SOLO[who]:
                bad.append("a lone Lv%d %s beats %s %.0f%% of the time" % (a + 1, sp, who, 100 * t["solo"][who, sp]))
    cost = sum(t["party"]["brine", sp] - t["full"][sp] for sp in data.STARTERS) / 3
    if cost < SHELL_COST:
        bad.append("a full tank costs a crew only %.0f points against Brine" % (100 * cost))
    for (who, sp), r in t["road"].items():
        if r < STORM_ROAD_MIN:
            bad.append("%s crews vs %s win %.0f%% < %.0f%%" % (sp, who, 100 * r, 100 * STORM_ROAD_MIN))
    return bad


def report_targets3(n, seed):
    t = targets3(n, seed)
    print("Storm season targets (crews of a starter and three catches, no items, no aiming)")
    for who, (a, b, _) in STORM.items():
        for sp in data.STARTERS:
            print("  %-6s %-8s Lv%d+%ds %3.0f%%   alone Lv%d %3.0f%%%s" % (
                who, sp, a, b, 100 * t["party"][who, sp], a + 1, 100 * t["solo"][who, sp],
                "   with the tank full %3.0f%%" % (100 * t["full"][sp]) if who == "brine" else ""))
    for (a, b, _), ids in STORM_ROADS:
        print("  roads at Lv%d+%ds: " % (a, b) + "   ".join(
            "%s %s" % (w, "/".join("%.0f" % (100 * t["road"][w, sp]) for sp in data.STARTERS)) for w in ids))
    bad = misses3(t)
    print("  " + ("ALL STORM SEASON TARGETS MET" if not bad else "MISSED:\n    " + "\n    ".join(bad)))
    return bad


# ---------------------------------------------------------------- 1.5 "The underground"
# Three bosses whose rules bend who should fight, and the roads to them. Whoever is old enough has
# changed form (mon.evolve), starters included. Brack is played both ways: with his three drillers
# home (no rule) and with the roof coming down, which must cost a crew something.
POOL5 = POOL4 + ("Dustjack", "Hornback")
POOL6 = POOL5 + ("Pickmole", "Borebot")
POOL7 = POOL6 + ("Slagworm", "Plodshell")
UNDER = {"sura": (23, 20, POOL5), "dell": (25, 22, POOL6), "brack": (27, 24, POOL7)}
UNDER_BAND = (0.50, 0.85)
UNDER_MIN = 0.35
UNDER_SOLO = 0.30               # a lone starter one level up
UNDER_ROADS = (((22, 19, POOL5), ("roan", "isla", "orrin", "beck", "hesper", "reth")),
               ((24, 21, POOL6), ("corin", "perrin", "junia", "hart", "pike", "gwen", "bram", "hollis")),
               ((26, 23, POOL7), ("pruett", "nan", "quarles", "mabry", "suki", "isk", "thorn")))


def grown(sp, lv):
    """The form a critter of this level has taken."""
    while len(data.SPECIES[sp]) > 6 and lv >= data.SPECIES[sp][6][0]:
        sp = data.SPECIES[sp][6][1]
    return sp


def under_rate(starter, npc_id, lv_s, lv_c, pool, n, seed, rule=None):
    """crew_rate, with every critter in the form its level gives it."""
    return crew_rate(grown(starter, lv_s), npc_id, lv_s, lv_c, tuple(sorted({grown(c, lv_c) for c in pool})),
                     n, seed, rule)


def targets4(n=2400, seed=1):
    out = {"party": {}, "solo": {}, "loose": {}, "road": {}}
    for sp in data.STARTERS:
        for who, (a, b, pool) in UNDER.items():
            rule = (trainer(who).get("rule") or [None])[0]
            out["party"][who, sp] = under_rate(sp, who, a, b, pool, n // 4, seed, None if who == "brack" else rule)
            out["solo"][who, sp] = under_rate(sp, who, a + 1, 0, pool, n // 4, seed, rule)
            if who == "brack":
                out["loose"][sp] = under_rate(sp, who, a, b, pool, n // 4, seed, rule)
        for (a, b, pool), ids in UNDER_ROADS:
            for who in ids:
                out["road"][who, sp] = under_rate(sp, who, a, b, pool, n // 12, seed)
    return out


def misses4(t):
    bad = []
    for who, (a, b, _) in UNDER.items():
        rates = [t["party"][who, sp] for sp in data.STARTERS]
        mean = sum(rates) / len(rates)
        if not UNDER_BAND[0] <= mean <= UNDER_BAND[1] or min(rates) < UNDER_MIN:
            bad.append("Lv%d+%ds crews vs %s win %s, target a mean of %.0f-%.0f%% and none under %.0f%%" % (
                a, b, who, "/".join("%.0f%%" % (100 * r) for r in rates),
                100 * UNDER_BAND[0], 100 * UNDER_BAND[1], 100 * UNDER_MIN))
        for sp in data.STARTERS:
            if t["solo"][who, sp] > UNDER_SOLO:
                bad.append("a lone Lv%d %s beats %s %.0f%% of the time" % (a + 1, sp, who, 100 * t["solo"][who, sp]))
    if sum(t["loose"].values()) > sum(t["party"]["brack", sp] for sp in data.STARTERS):
        bad.append("leaving the drillers in the mine makes Brack easier")
    for (who, sp), v in t["road"].items():
        if v < STORM_ROAD_MIN:
            bad.append("%s vs %s wins %.0f%%, target >= %.0f%%" % (sp, who, 100 * v, 100 * STORM_ROAD_MIN))
    return bad


def report_targets4(n, seed):
    t = targets4(n, seed)
    print("Underground targets (crews of a starter and three catches in their grown forms, no items, no aiming)")
    for who, (a, b, _) in UNDER.items():
        for sp in data.STARTERS:
            print("  %-6s %-8s Lv%d+%ds %3.0f%%   alone Lv%d %3.0f%%%s" % (
                who, sp, a, b, 100 * t["party"][who, sp], a + 1, 100 * t["solo"][who, sp],
                "   with the roof loose %3.0f%%" % (100 * t["loose"][sp]) if who == "brack" else ""))
    for (a, b, _), ids in UNDER_ROADS:
        print("  roads at Lv%d+%ds: " % (a, b) + "   ".join(
            "%s %s" % (w, "/".join("%.0f" % (100 * t["road"][w, sp]) for sp in data.STARTERS)) for w in ids))
    bad = misses4(t)
    print("  " + ("ALL UNDERGROUND TARGETS MET" if not bad else "MISSED:\n    " + "\n    ".join(bad)))
    return bad


# ---------------------------------------------------------------- 1.6 "Raider country"
# Embry (ash) fights in smoke (the less exact moves miss more), Rook takes a cut of every heal. The crews
# here use no items, so his cut isn't measured: it only ever makes him harder. Same bands as 1.5.
POOL8 = POOL7 + ("Sootmutt", "Wickmoth")
POOL9 = POOL8 + ("Magpicker", "Balebox")
RAIDER = {"ash": (29, 26, POOL8), "rook": (31, 28, POOL9)}
RAIDER_ROADS = (((28, 25, POOL8), ("selby", "orsa", "dray", "petra", "kolt", "ivers", "lorne", "boyd", "gail")),
                ((30, 27, POOL9), ("odo", "shay", "moll", "tolan", "bexley", "zeb", "lusk", "keene", "vik", "grice")))
# ---------------------------------------------------------------- 1.7 "The fort"
# The captains (vane) trade places every third turn, Cinder's floor burns whoever stands on it for three.
POOL10 = POOL9 + ("Drumtusk", "Flarehawk")
FORT = {"vane": (33, 30, POOL10), "cinder": (35, 32, POOL10)}
FORT_ROADS = (((32, 29, POOL10), ("harl", "tove", "corvin", "basha", "fisk", "umber", "percy", "ansa")),
              ((33, 30, POOL10), ("harrow", "sabine", "crowe", "maddox", "ebner", "lysa")),
              ((34, 31, POOL10), ("quint", "rowe", "idris", "colm", "brona", "jory", "osric", "stell", "varro")))
# ---------------------------------------------------------------- 1.8 "The crater"
# In the Queen's Hollow the glow wears down everything that isn't RAD itself (the "glow" rule). The two
# old hunts, Volta's second fight ("volta2": her team2) and the last courier's stand-in crew (used when
# a save from before 1.8 goes into a new game) are here too.
POOL11 = POOL10 + ("Glazard", "Halorat")
CRATER = {"queen": (37, 34, POOL11), "shadow": (37, 34, POOL11), "magpie": (37, 34, POOL11),
          "volta2": (36, 33, POOL10), "shade": (42, 39, POOL11)}
# The maps New Game+ begins on, one line a round (v3.0). tests/test_again.py plays them with the bots.
AGAIN = ("Drowned Works", "Pump Gallery", "Gault's Landing",
         "The Pen", "Cut Camp", "Creek Head",
         "Claim Nine", "Cross Drift", "The Grinder",
         "Wagon Camp", "Burning Cut", "Ember Ridge",
         "The Empty Town", "Empty Road", "Empty Creek")
HUNTS = ("shadow", "magpie")        # one wild critter, off the road: the right starter may do it alone
CRATER_ROADS = (((36, 33, POOL10), ("mercy", "tobin", "ravel", "quincy", "sefa", "dunstan", "oriel")),
                ((37, 34, POOL11), ("lior", "vesna")))

# ---------------------------------------------------------------- 3.x: the acts
# One entry an act: its name, its bosses and its roads, as above. Crews of an act are of the level its bosses
# tell a weak courier to have (maps.txt, "level") or a little over it, as the bots come to them.
ACTS = (
    ("Act 1, The Ferry",
     {"jute": (50, 48, POOL11), "calder": (52, 50, POOL11), "enoch": (55, 53, POOL11)},
     (((48, 46, POOL11), ("hester", "rufus", "selma", "thaddeus", "cora", "leland", "mavis")),
      ((50, 48, POOL11), ("roscoe", "ottilie", "fletcher", "agnes", "dorsey", "pearl", "cyrus", "delia")),
      ((52, 50, POOL11), ("ephraim", "greta", "ivy", "lucius", "maud", "ned", "opha", "lennox")),
      ((54, 52, POOL11), ("rhoda", "tobias", "ursel", "wallace", "zelda", "gideon", "cleon", "jasper")))),
    ("Act 2, Three Short, One Long",
     {"hush": (58, 56, POOL11), "bartram": (60, 58, POOL11), "ione": (63, 61, POOL11)},
     (((56, 54, POOL11), ("elmer", "dixie", "floyd", "hettie", "irving", "jewel", "velma", "woodrow", "yetta", "zachary")),
      ((58, 56, POOL11), ("lorna", "norris", "mabel", "kermit", "gladys", "harvey", "orville", "phoebe", "quimby",
                          "clarice", "delbert", "fergus", "imogen", "julius", "kay")),
      ((60, 58, POOL11), ("rosalind", "sherman", "ulric", "lester", "myrtle", "nate")),
      ((62, 60, POOL11), ("oona", "preston", "thelma", "vaughn", "wilbur", "sylvester", "agatha", "norman",
                          "augusta", "bernard", "celeste", "dominic")))),
    ("Act 3, Powder",
     {"maxine": (66, 64, POOL11), "ambrose": (69, 67, POOL11), "crane": (72, 70, POOL11)},
     (((64, 62, POOL11), ("abner", "bettina", "cuthbert", "della", "ezra", "flossie", "garland", "harlow", "imelda", "joachim", "kitty")),
      ((66, 64, POOL11), ("leopold", "minerva", "nestor", "octavia", "porter", "rosetta", "saul")),
      ((68, 66, POOL11), ("tabitha", "uriah", "vesta", "winslow", "zora", "alvin", "blanche", "chester", "jethro", "lilac", "monty")),
      ((70, 68, POOL11), ("daphne", "elwood", "florian", "georgia", "odette", "percival", "queenie")))),
    ("Act 4, The South Bank",
     {"cornelius": (75, 73, POOL11), "dabney": (77, 75, POOL11), "prewitt": (80, 78, POOL11)},
     (((71, 69, POOL11), ("rafaela", "sebastian", "theodora", "ulysses", "valentina", "wiley", "yolanda")),
      ((73, 71, POOL11), ("abigail", "barnabas", "constance", "dexter", "eudora", "felix", "gwendolyn", "hiram", "ignatius")),
      ((75, 73, POOL11), ("josephine", "kelvin", "loretta", "walt", "xavier", "yvette", "magnus", "nadine", "oswald",
                          "philippa", "reuben", "sadie", "tucker", "unity", "vernice")),
      ((78, 76, POOL11), ("zebediah", "adeline", "boniface", "cecily", "desmond", "elspeth", "fitzroy")))),
    ("Act 5, The Hollers",
     {"garrick": (84, 82, POOL11), "strake": (86, 84, POOL11), "lockwood": (89, 87, POOL11)},
     (((80, 78, POOL11), ("arlene", "cletus", "dovie", "enos", "gaither", "hobart", "ismay")),
      ((82, 80, POOL11), ("faron", "gilda", "homer", "jarvis", "lamar", "mattie", "noble", "orpha")),
      ((84, 82, POOL11), ("rollo", "sibyl", "truman", "ula", "virgie", "wade", "yancy", "zeke", "alton", "birch", "yale")),
      ((86, 84, POOL11), ("iva", "jubal", "knox", "lottie", "murdo", "nehemiah", "osgood", "purcell")),
      ((88, 86, POOL11), ("rance", "sutton", "tate", "ulla", "vaughan", "whitley", "winton")))),
    ("Act 6, Below",
     {"ozias": (91, 89, POOL11), "clementine": (93, 91, POOL11), "tobit": (95, 93, POOL11)},
     (((89, 87, POOL11), ("axel", "bonita", "cyril", "dagny", "emmett", "fidelia", "gunther")),
      ((91, 89, POOL11), ("henrietta", "ivan", "jocasta", "kip", "lorenzo", "melba", "opal", "pascal")),
      ((93, 91, POOL11), ("quilla", "rupert", "sybilla", "thurman", "ursula", "vito", "bianca")),
      ((95, 93, POOL11), ("yusuf", "zola", "archie", "casper", "delphine", "errol", "faye", "gerda", "horace", "inga")))),
    ("Act 7, The Last Circuit",
     {"cinder7": (98, 96, POOL11), "vex7": (98, 97, POOL11), "pip7": (99, 98, POOL11)},
     (((96, 94, POOL11), ("jute7", "calder7", "enoch7", "hush7", "bartram7", "ione7")),
      ((96, 95, POOL11), ("maxine7", "ambrose7", "crane7", "cornelius7", "dabney7", "prewitt7")),
      ((97, 95, POOL11), ("garrick7", "strake7", "lockwood7", "ozias7", "clementine7", "tobit7")),
      ((98, 96, POOL11), ("sura7", "brack7", "rook7", "quill7", "ash7", "volta7")),
      ((98, 97, POOL11), ("bruno", "drusilla", "egbert", "flavia", "gaspar")))),
)


def targets5(n=2400, seed=1, bosses=RAIDER, roads=RAIDER_ROADS):
    out = {"party": {}, "solo": {}, "road": {}}
    for sp in data.STARTERS:
        for who, (a, b, pool) in bosses.items():
            rule = (trainer(who).get("rule") or [None])[0]
            out["party"][who, sp] = under_rate(sp, who, a, b, pool, n // 4, seed, rule)
            out["solo"][who, sp] = under_rate(sp, who, a + 1, 0, pool, n // 4, seed, rule)
        for (a, b, pool), ids in roads:
            for who in ids:
                out["road"][who, sp] = under_rate(sp, who, a, b, pool, n // 12, seed)
    return out


def misses5(t, bosses=RAIDER):
    bad = []
    for who, (a, b, _) in bosses.items():
        rates = [t["party"][who, sp] for sp in data.STARTERS]
        mean = sum(rates) / len(rates)
        if not UNDER_BAND[0] <= mean <= UNDER_BAND[1] or min(rates) < UNDER_MIN:
            bad.append("Lv%d+%ds crews vs %s win %s, target a mean of %.0f-%.0f%% and none under %.0f%%" % (
                a, b, who, "/".join("%.0f%%" % (100 * r) for r in rates),
                100 * UNDER_BAND[0], 100 * UNDER_BAND[1], 100 * UNDER_MIN))
        for sp in data.STARTERS:
            if t["solo"][who, sp] > UNDER_SOLO and who not in HUNTS:
                bad.append("a lone Lv%d %s beats %s %.0f%% of the time" % (a + 1, sp, who, 100 * t["solo"][who, sp]))
    for (who, sp), v in t["road"].items():
        if v < STORM_ROAD_MIN:
            bad.append("%s vs %s wins %.0f%%, target >= %.0f%%" % (sp, who, 100 * v, 100 * STORM_ROAD_MIN))
    return bad


def report_targets5(n, seed, bosses=RAIDER, roads=RAIDER_ROADS, name="Raider country"):
    t = targets5(n, seed, bosses, roads)
    print(name + " targets (crews of a starter and three catches in their grown forms, no items, no aiming)")
    for who, (a, b, _) in bosses.items():
        for sp in data.STARTERS:
            print("  %-6s %-8s Lv%d+%ds %3.0f%%   alone Lv%d %3.0f%%" % (
                who, sp, a, b, 100 * t["party"][who, sp], a + 1, 100 * t["solo"][who, sp]))
    for (a, b, _), ids in roads:
        print("  roads at Lv%d+%ds: " % (a, b) + "   ".join(
            "%s %s" % (w, "/".join("%.0f" % (100 * t["road"][w, sp]) for sp in data.STARTERS)) for w in ids))
    bad = misses5(t, bosses)
    print("  " + ("ALL %s TARGETS MET" % name.upper() if not bad else "MISSED:\n    " + "\n    ".join(bad)))
    return bad


# ---------------------------------------------------------------- 3.2: what aiming is worth
def can_aim(bt, i, part):
    mv = data.MOVES[bt.p.mon.moves[i]]
    return bool(mv[1]) and bt.p.mon.pp[i] >= 2 and not (part == 1 and mv[4] == "high_crit")


def physical_foe(foe):
    """Do most of the foe's attacks hit with STR vs END (FERAL, SCALE, GRIT)? Only those feel an
    arm shot, and a player can read it off the foe's moves."""
    hits = [data.MOVES[mv][0] in data.PHYSICAL for mv in foe.moves if data.MOVES[mv][1]]
    return sum(hits) * 2 > len(hits)


def smart_aim(bt, i):
    """Aim only when it pays: never on a hit that finishes the foe; legs on a foe that moves first
    and arms on one that mostly uses physical moves (each until it is down 2 stages); else the head
    when a head shot's expected damage (7/8 accuracy, 4x crits) beats a body shot's."""
    me, foe = bt.p.mon, bt.e.mon
    mv = me.moves[i]
    if not can_aim(bt, i, 2) or bt.estimate(PLAYER, mv) >= foe.hp:
        return 0
    if bt.eff_speed(bt.e) >= bt.eff_speed(bt.p) and bt.e.st["spd"] > -2:
        return 2
    if physical_foe(foe) and bt.e.st["atk"] > -2:
        return 3
    if can_aim(bt, i, 1) and bt.estimate(PLAYER, mv, True) * 7 > bt.estimate(PLAYER, mv) * 8:
        return 1
    return 0


AIMS = {"never": None,
        "always head": lambda bt, i: 1 if can_aim(bt, i, 1) else 0,
        "always legs": lambda bt, i: 2 if can_aim(bt, i, 2) else 0,
        "always arms": lambda bt, i: 3 if can_aim(bt, i, 3) else 0,
        "when it pays": smart_aim}


def report_aim(n, seed):
    """Party win rates for each aiming policy in the fights after Wren's lesson: Bo and Ines at the
    levels of ROUTE2_GUARD, then Volta (Lv15 + three Lv13). A figure is one starter's mean over
    every 3-mix of the pool: n // mixes battles a mix, and at least one (pool_rates)."""
    from math import comb
    print("Aimed shots (3.2): party win rate by aiming policy (no items)")
    for boss, (a, b), pool in tuple((g[0], g[1:3], g[3]) for g in ROUTE2_GUARD[1:]) + (("volta", VOLTA_PARTY, POOL),):
        mixes = comb(len(pool), 3)
        print("  vs %s, Lv%d + three Lv%d (%d battles per figure):" % (
            trainer(boss)["name"], a, b, mixes * max(1, n // mixes)))
        for name, pol in AIMS.items():
            rates = []
            for sp in data.STARTERS:
                r = pool_rates(sp, boss, a, b, pool, n, seed, pol)
                rates.append(sum(r.values()) / len(r))
            print("    %-13s " % name + "   ".join("%s %5.1f%%" % (sp, 100 * v) for sp, v in zip(data.STARTERS, rates)))


# ---------------------------------------------------------------- 1.4: the economy of an intended run
# Expected caps along the intended path (no grinding beyond these fights). The shopping trip is the
# one a careful player makes after Route 41. Targets: the purse still buys a Stim before the boss,
# the run ends able to afford a Super Stim, a blackout on the Flats doesn't empty it, and the boss
# prize is no longer most of the money.
ROUTE_FIGHTS, FLATS_FIGHTS = 25, 10
SHOPPING = (("Snare", 2), ("Stim", 2))
ECON = {"before_boss_min": data.ITEMS["Stim"][0], "end_min": data.ITEMS["Super Stim"][0],
        "blackout_end_min": data.ITEMS["Stim"][0], "boss_share_max": 0.40}


def wild_caps(mapname):
    """Mean caps from one won wild fight on a map (before the boss)."""
    return sum(w * data.WILD_CAPS * lv for w, _, lv in MAPS[mapname]["wild"]) / 100.0


def prize(npc_id):
    n = trainer(npc_id)
    return n["reward"] * n["team"][-1][1]


def economy(blackout=False):
    """The ledger of an intended run: [(step, change, purse)] and the totals."""
    led, purse = [], float(data.START_CAPS)

    def add(step, d):
        nonlocal purse
        purse += d
        led.append((step, d, purse))

    add("start", 0)
    add("Route 41: %d wild fights" % ROUTE_FIGHTS, ROUTE_FIGHTS * wild_caps("Route 41"))
    add("beat Drifter Sal", prize("sal"))
    add("beat Prospector Moe", prize("moe"))
    add("shop: " + ", ".join("%s x%d" % s for s in SHOPPING), -sum(data.ITEMS[it][0] * q for it, q in SHOPPING))
    half = FLATS_FIGHTS // 2
    add("Brush Creek: %d wild fights" % half, half * wild_caps("Brush Creek"))
    if blackout:
        add("black out (lose half)", purse // 2 - purse)
    add("Brush Creek: %d wild fights" % (FLATS_FIGHTS - half), (FLATS_FIGHTS - half) * wild_caps("Brush Creek"))
    before = purse
    add("beat Boss Vex", prize("vex"))
    income = sum(d for _, d, _ in led if d > 0)
    return {"ledger": led, "before_boss": before, "end": purse, "boss_share": prize("vex") / income}


def econ_misses():
    a, b = economy(), economy(blackout=True)
    bad = []
    if a["before_boss"] < ECON["before_boss_min"]:
        bad.append("purse before the boss %d < %d" % (a["before_boss"], ECON["before_boss_min"]))
    if a["end"] < ECON["end_min"]:
        bad.append("end purse %d < %d" % (a["end"], ECON["end_min"]))
    if b["end"] < ECON["blackout_end_min"]:
        bad.append("end purse after a blackout %d < %d" % (b["end"], ECON["blackout_end_min"]))
    if a["boss_share"] > ECON["boss_share_max"]:
        bad.append("boss prize is %.0f%% of income > %.0f%%" % (100 * a["boss_share"], 100 * ECON["boss_share_max"]))
    return bad


# Drop A: the road north, from the purse the run above ends with. Route 73's fights are the ones
# that bring the bench to the expected Lv13 on half shares (route2_pacing: the count it gives must
# be no more than ROUTE2_FIGHTS and no less than two thirds of it). A lead that fights all of them
# is Lv16 by then (route2_plan), one level over the Lv15 that Volta's targets play: --pacing says
# so. The purse at the Hillsboro shop buys the basket below and at most three of it.
ROUTE2_FIGHTS = 15
SHOPPING2 = (("Pick-Me-Up", 1), ("Trail Mix", 1), ("Super Stim", 1))
ECON2 = {"shop_min": sum(data.ITEMS[it][0] * q for it, q in SHOPPING2),
         "blackout_shop_min": data.ITEMS["Pick-Me-Up"][0], "boss_share_max": 0.40}
ECON2["shop_max"] = 3 * ECON2["shop_min"]


def economy2(blackout=False):
    """The ledger of the road north: [(step, change, purse)] and the totals."""
    led, purse = [], economy()["end"]

    def add(step, d):
        nonlocal purse
        purse += d
        led.append((step, d, purse))

    add("after Boss Vex", 0)
    half = ROUTE2_FIGHTS // 2
    add("Route 73: %d wild fights" % half, half * wild_caps("Route 73"))
    if blackout:
        add("black out (lose half)", purse // 2 - purse)
    add("Route 73: %d wild fights" % (ROUTE2_FIGHTS - half), (ROUTE2_FIGHTS - half) * wild_caps("Route 73"))
    for nid in ("wren", "bo", "ines"):
        add("beat " + trainer(nid)["name"], prize(nid))
    shop = purse
    add("Hillsboro: " + ", ".join("%s x%d" % s for s in SHOPPING2), -ECON2["shop_min"])
    add("beat Mayor Volta", prize("volta"))
    income = sum(d for _, d, _ in led if d > 0)
    return {"ledger": led, "shop": shop, "end": purse, "boss_share": prize("volta") / income}


def econ2_misses():
    a, b = economy2(), economy2(blackout=True)
    bad = []
    if a["shop"] < ECON2["shop_min"]:
        bad.append("purse at the Hillsboro shop %d < %d" % (a["shop"], ECON2["shop_min"]))
    if b["shop"] < ECON2["blackout_shop_min"]:
        bad.append("purse at Hillsboro after a Route 73 blackout %d < %d" % (b["shop"], ECON2["blackout_shop_min"]))
    if a["boss_share"] > ECON2["boss_share_max"]:
        bad.append("Volta's prize is %.0f%% of the road's caps > %.0f%%" % (100 * a["boss_share"], 100 * ECON2["boss_share_max"]))
    if a["shop"] > ECON2["shop_max"]:
        bad.append("purse at the Hillsboro shop %d > %d" % (a["shop"], ECON2["shop_max"]))
    need = route2_pacing()[3]                   # the bench's count: on half shares always the larger
    if not ROUTE2_FIGHTS * 2 <= need * 3 <= ROUTE2_FIGHTS * 3:
        bad.append("Route 73 takes %.1f wild fights to reach Lv15 + three Lv13; the plan counts %d" % (need, ROUTE2_FIGHTS))
    return bad


def report_economy():
    for label, r in (("Intended run", economy()), ("Same run with one blackout on the Flats", economy(True))):
        print("%s (caps; expected values):" % label)
        for step, d, purse in r["ledger"]:
            print("  %-40s %+7.0f   purse %6.0f" % (step, d, purse))
        print("  boss prize = %.0f%% of all caps earned" % (100 * r["boss_share"]))
    for label, r in (("The road north", economy2()), ("Same road with one blackout on Route 73", economy2(True))):
        print("%s (caps; expected values):" % label)
        for step, d, purse in r["ledger"]:
            print("  %-40s %+7.0f   purse %6.0f" % (step, d, purse))
        print("  Volta's prize = %.0f%% of the road's caps" % (100 * r["boss_share"]))
    bad = econ_misses() + econ2_misses()
    print("ALL ECONOMY TARGETS MET" if not bad else "MISSED:\n  " + "\n  ".join(bad))
    return bad


def report_curve(lo, hi, n, seed):
    npc = trainer("vex")
    team = ", ".join("%s Lv%d" % t[:2] for t in npc["team"])
    print("Boss %s (%s): win rate of ONE critter on its own, by level (%d trials each)" % (npc["name"], team, n))
    print("  %-10s" % "level" + "".join("%7d" % lv for lv in range(lo, hi + 1)))
    for sp in data.STARTERS:
        row = []
        for lv in range(lo, hi + 1):
            r = run(lambda rnd, sp=sp, lv=lv: [Mon(sp, lv, rnd)], npc, n, seed)
            row.append("%6.0f%%" % (100 * r["win"]))
        print("  %-10s" % sp + "".join(row))


def main(argv=None):
    """Runs the report the flags ask for; returns the exit code (1 = a target was missed)."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--save", default=FIXTURE, help="save.json to take the party from (default: the playtest-1 fixture)")
    ap.add_argument("-n", type=int, default=1000, help="trials per line")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--curve", nargs=2, type=int, metavar=("LO", "HI"), help="solo-starter win rate by level")
    ap.add_argument("--starters", action="store_true", help="swap the saved starter for each choice")
    ap.add_argument("--pacing", action="store_true", help="EXP per wild fight and grind length")
    ap.add_argument("--targets", action="store_true", help="the 1.3 balance targets (Vex), the Drop A targets (Volta) and Storm season's")
    ap.add_argument("--economy", action="store_true", help="the 1.4 caps ledger of an intended run, and the road north")
    ap.add_argument("--aim", action="store_true", help="party win rates by aiming policy (3.2)")
    a = ap.parse_args(argv)
    bad = []
    if a.economy:
        bad = report_economy()
    elif a.aim:
        report_aim(a.n, a.seed)
    elif a.targets:
        bad = report_targets(a.n, a.seed) + report_targets2(a.n, a.seed) + report_targets3(a.n, a.seed) + \
            report_targets4(a.n, a.seed) + report_targets5(a.n, a.seed) + \
            report_targets5(a.n, a.seed, FORT, FORT_ROADS, "The fort") + \
            report_targets5(a.n, a.seed, CRATER, CRATER_ROADS, "The crater") + \
            [b for name, bosses, roads in ACTS for b in report_targets5(a.n, a.seed, bosses, roads, name)]
    elif a.pacing:
        report_pacing()
    elif a.starters:
        report_starters(a.save, a.n, a.seed)
    elif a.curve:
        report_curve(a.curve[0], a.curve[1], a.n, a.seed)
    else:
        report_save(a.save, a.n, a.seed)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
