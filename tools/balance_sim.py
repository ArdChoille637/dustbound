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
    python3 tools/balance_sim.py --targets             # the 1.3 balance targets, pass or miss
    python3 tools/balance_sim.py --economy             # the 1.4 caps ledger of an intended run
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
from dbound import data                       # noqa: E402
from dbound.battle import Battle, PLAYER      # noqa: E402
from dbound.mon import Mon, team as make_team  # noqa: E402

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


def play(party, npc, rnd, aim=None):
    """One full trainer battle. Returns (won, turns, critters_standing, hp_left_fraction).
    aim: None (never aims, the floor every target uses) or a policy from AIMS."""
    team = make_team(npc["team"], rnd)
    bt = Battle(party, team, rnd, trainer=npc, bag={})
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


# ---------------------------------------------------------------- 3.2: what aiming is worth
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
    """Party win rates for each aiming policy, vs Vex (Lv10 + three Lv9) and Volta (Lv15 + three Lv13)."""
    print("Aimed shots (3.2): party win rate by aiming policy (%d battles per line; no items)" % n)
    for boss, (a, b), pool in (("vex", (10, 9), COMPANIONS),):
        print("  vs %s, Lv%d + three Lv%d:" % (trainer(boss)["name"], a, b))
        for name, pol in AIMS.items():
            rates = []
            for sp in data.STARTERS:
                r = pool_rates(sp, boss, a, b, pool, n, seed, pol)
                rates.append(sum(r.values()) / len(r))
            print("    %-13s " % name + "   ".join("%s %5.1f%%" % (sp, 100 * v) for sp, v in zip(data.STARTERS, rates)))


# ---------------------------------------------------------------- 1.4: the economy of an intended run
# Expected caps along the intended path (no grinding beyond these fights). The shopping trip is the
# one a careful player makes after Route 1. Targets: the purse still buys a Stim before the boss,
# the run ends able to afford a Super Stim, a blackout on the Flats doesn't empty it, and the boss
# prize is no longer most of the money.
ROUTE_FIGHTS, FLATS_FIGHTS = 25, 10
SHOPPING = (("Snare", 2), ("Stim", 2))
ECON = {"before_boss_min": data.ITEMS["Stim"][0], "end_min": data.ITEMS["Super Stim"][0],
        "blackout_end_min": data.ITEMS["Stim"][0], "boss_share_max": 0.40}


def wild_caps(mapname):
    """Mean caps from one won wild fight on a map (before the boss)."""
    return sum(w * data.WILD_CAPS * lv for w, _, lv in data.MAPS[mapname]["wild"]) / 100.0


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
    add("Route 1: %d wild fights" % ROUTE_FIGHTS, ROUTE_FIGHTS * wild_caps("Route 1"))
    add("beat Drifter Sal", prize("sal"))
    add("beat Prospector Moe", prize("moe"))
    add("shop: " + ", ".join("%s x%d" % s for s in SHOPPING), -sum(data.ITEMS[it][0] * q for it, q in SHOPPING))
    half = FLATS_FIGHTS // 2
    add("Cactus Flats: %d wild fights" % half, half * wild_caps("Cactus Flats"))
    if blackout:
        add("black out (lose half)", -(purse // 2))
    add("Cactus Flats: %d wild fights" % (FLATS_FIGHTS - half), (FLATS_FIGHTS - half) * wild_caps("Cactus Flats"))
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


def report_economy():
    for label, r in (("Intended run", economy()), ("Same run with one blackout on the Flats", economy(True))):
        print("%s (caps; expected values):" % label)
        for step, d, purse in r["ledger"]:
            print("  %-40s %+7.0f   purse %6.0f" % (step, d, purse))
        print("  boss prize = %.0f%% of all caps earned" % (100 * r["boss_share"]))
    bad = econ_misses()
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
    ap.add_argument("--targets", action="store_true", help="the 1.3 balance targets (party, solo, route)")
    ap.add_argument("--economy", action="store_true", help="the 1.4 caps ledger of an intended run")
    ap.add_argument("--aim", action="store_true", help="party win rates by aiming policy (3.2)")
    a = ap.parse_args(argv)
    bad = []
    if a.economy:
        bad = report_economy()
    elif a.aim:
        report_aim(a.n, a.seed)
    elif a.targets:
        bad = report_targets(a.n, a.seed)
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
