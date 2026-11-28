#!/usr/bin/env python3
"""Evaluate a Dustbound save file: does the game accept it, is it consistent, what happened in it.

    python3 tools/evaluate_save.py                    # the card mounted as PICOCALC
    python3 tools/evaluate_save.py path/to/save.json
    python3 tools/evaluate_save.py save.json --sim    # + difficulty numbers from tools/balance_sim.py

It runs the game's own loader (apps/dbound) on the host, so "loads" means the real code accepted it,
and then checks every number against the game's rules: experience against level, moves against
what the species can know, HP and AP against their maxima, flags against the maps and trainers,
and the saved position against the map. Run it after every playtest and keep interesting saves in
tests/fixtures/.

Exit code: 0 = no errors (warnings are fine), 1 = the save is inconsistent, 2 = could not read it.
"""
import argparse
import json
import os
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "apps"))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from dbound import data                                   # noqa: E402
from dbound.mon import Mon, exp_for                       # noqa: E402
from dbound.world import World, PARTY_MAX                 # noqa: E402

CARD_SAVE = "/Volumes/PICOCALC/picoware/dustbound/save.json"
REQUIRED = ("v", "map", "x", "y", "f", "party", "box", "bag", "caps", "flags", "steps", "seed")
STATUSES = (None, "poison", "stun", "sleep")
FACES = ("up", "down", "left", "right")
OK, WARN, ERR = "ok", "warn", "error"


def hp_dv(dvs):
    """Gen-1: the HP DV is built from the low bits of the other four."""
    a, d, s, c = dvs[1:5]
    return ((a & 1) << 3) | ((d & 1) << 2) | ((s & 1) << 1) | (c & 1)


def check_mon(where, d, out):
    """Checks one saved critter; returns the Mon (or None if it can't even be built)."""
    sp = d.get("s")
    if sp not in data.SPECIES:
        out.append((ERR, "%s: unknown species %r" % (where, sp)))
        return None
    try:
        m = Mon.from_dict(d)
    except Exception as e:                                 # a bad move name, short DV list, ...
        out.append((ERR, "%s %s: the game can't build it (%s: %s)" % (where, sp, type(e).__name__, e)))
        return None
    tag = "%s %s Lv%d" % (where, sp, m.level)
    if not 1 <= m.level <= 100:
        out.append((ERR, "%s: level out of range" % tag))
    elif m.level < 100 and not exp_for(m.level) <= m.exp < exp_for(m.level + 1):
        out.append((ERR, "%s: EXP %d is outside the Lv%d window %d..%d" % (
            tag, m.exp, m.level, exp_for(m.level), exp_for(m.level + 1) - 1)))
    if len(m.dvs) != 5 or not all(isinstance(v, int) and 0 <= v <= 15 for v in m.dvs):
        out.append((ERR, "%s: DVs %r must be five values 0-15" % (tag, list(m.dvs))))
    elif m.dvs[0] != hp_dv(m.dvs):
        out.append((WARN, "%s: HP DV %d doesn't match the Gen-1 rule (%d) - edited or from a different version" % (
            tag, m.dvs[0], hp_dv(m.dvs))))
    if not 1 <= len(m.moves) <= 4 or len(set(m.moves)) != len(m.moves):
        out.append((ERR, "%s: bad move list %r" % (tag, m.moves)))
    known = {mv: lv for lv, mv in data.SPECIES[sp][4]}
    for mv in m.moves:
        if mv not in known:
            out.append((WARN, "%s knows %s, which %s never learns" % (tag, mv, sp)))
        elif known[mv] > m.level:
            out.append((WARN, "%s knows %s before its level (Lv%d)" % (tag, mv, known[mv])))
    for mv, lv in known.items():
        if lv <= m.level and mv not in m.moves and len(m.moves) < 4:
            out.append((WARN, "%s is missing %s (learned at Lv%d)" % (tag, mv, lv)))
    if len(m.pp) != len(m.moves):
        out.append((ERR, "%s: %d AP values for %d moves" % (tag, len(m.pp), len(m.moves))))
    else:
        for mv, pp in zip(m.moves, m.pp):
            if not 0 <= pp <= data.MOVES[mv][3]:
                out.append((ERR, "%s: %s has %d AP (max %d)" % (tag, mv, pp, data.MOVES[mv][3])))
    if not 0 <= m.hp <= m.maxhp:
        out.append((ERR, "%s: HP %d outside 0..%d" % (tag, m.hp, m.maxhp)))
    if m.status not in STATUSES:
        out.append((ERR, "%s: unknown status %r" % (tag, m.status)))
    if m.sleep < 0:
        out.append((ERR, "%s: negative sleep counter" % tag))
    return m


def check_save(d):
    """-> (findings, world). findings = [(OK|WARN|ERR, text)]; world is None if it didn't load."""
    out = []
    missing = [k for k in REQUIRED if k not in d]
    if missing:
        return [(ERR, "missing keys: " + ", ".join(missing))], None
    if d["v"] != 1:
        out.append((WARN, "save format v%r; this game writes v1" % d["v"]))
    extra = sorted(set(d) - set(REQUIRED))
    if extra:
        out.append((WARN, "keys this game doesn't know (ignored on load, dropped on the next save): " + ", ".join(extra)))
    try:
        w = World.from_dict(d)
    except Exception as e:
        out.append((ERR, "the game's loader rejects it: %s: %s" % (type(e).__name__, e)))
        return out, None
    out.append((OK, "the game's own loader accepts it"))

    again = w.to_dict()
    drift = [k for k in sorted(set(d) | set(again)) if again.get(k) != d.get(k)]
    out.append((OK, "saving it again gives the same file") if not drift else
               (WARN, "loading then saving changes: " + ", ".join(drift) + " (the loader repairs or drops these)"))

    if len(d["party"]) > PARTY_MAX:
        out.append((ERR, "party holds %d critters (max %d)" % (len(d["party"]), PARTY_MAX)))
    if "starter" in w.flags and not d["party"] and not d["box"]:
        out.append((ERR, "starter was chosen but no critters are held"))
    held, before = [], len(out)
    for i, md in enumerate(d["party"]):
        held.append(check_mon("party #%d" % (i + 1), md, out))
    for i, md in enumerate(d["box"]):
        held.append(check_mon("box #%d" % (i + 1), md, out))
    if len(out) == before:
        out.append((OK, "all %d critters are valid (EXP vs level, DVs, moves, AP, HP, status)" % len(held)))

    for item, n in d["bag"].items():
        if item not in data.ITEMS:
            out.append((ERR, "bag holds unknown item %r" % item))
        elif not isinstance(n, int) or n < 0:
            out.append((ERR, "bag: %s count %r" % (item, n)))
    if not isinstance(d["caps"], int) or d["caps"] < 0:
        out.append((ERR, "caps %r" % d["caps"]))
    if not isinstance(d["steps"], int) or d["steps"] < 0:
        out.append((ERR, "steps %r" % d["steps"]))

    trainer_ids = {n["id"] for m in data.MAPS.values() for n in m["npcs"] if "team" in n}
    boss_ids = {n["id"] for m in data.MAPS.values() for n in m["npcs"] if n.get("boss")}
    for f in sorted(w.flags):
        kind, _, rest = f.partition(":")
        if kind in ("seen", "own"):
            if rest not in data.SPECIES:
                out.append((ERR, "flag %s: unknown species" % f))
        elif kind == "beat":
            if rest not in trainer_ids:
                out.append((ERR, "flag %s: no such trainer" % f))
        elif kind == "item":
            try:
                mapname, x, y = rest.rsplit(":", 2)
                if (int(x), int(y)) not in data.MAPS[mapname]["items"]:
                    out.append((ERR, "flag %s: nothing lies there" % f))
            except (ValueError, KeyError):
                out.append((ERR, "flag %s: malformed" % f))
        elif f not in ("starter", "boss"):
            out.append((WARN, "flag %s: unknown" % f))
    if ("boss" in w.flags) != any(("beat:" + b) in w.flags for b in boss_ids):
        out.append((ERR, "the 'boss' flag and the boss's 'beat:' flag disagree"))
    for f in w.flags:
        if f.startswith("own:") and f[4:] not in {m.species for m in held if m}:
            out.append((WARN, "%s is flagged caught but no %s is held (traded away or lost?)" % (f[4:], f[4:])))
    if "starter" in w.flags and not any(m and m.species in data.STARTERS for m in held):
        out.append((WARN, "no starter critter is held any more"))

    if d["f"] not in FACES:
        out.append((ERR, "facing %r" % d["f"]))
    rows = data.MAPS[w.map]["rows"]
    if not (0 <= w.py < len(rows) and 0 <= w.px < len(rows[0])):
        out.append((ERR, "position (%d,%d) is outside %s" % (w.px, w.py, w.map)))
    else:
        if not data.TILES[rows[w.py][w.px]][1]:
            out.append((ERR, "standing inside a solid %s tile at (%d,%d) of %s" % (
                data.TILES[rows[w.py][w.px]][0], w.px, w.py, w.map)))
        if w.npc_at(w.px, w.py):
            out.append((ERR, "standing on top of %s" % w.npc_at(w.px, w.py)["name"]))
    if not any(lv == ERR for lv, _ in out):
        out.append((OK, "position, bag, caps and flags are all consistent with the maps and trainers"))
    return out, w


def wild_species():
    return {sp for m in data.MAPS.values() for _, sp, _ in m["wild"]}


def describe(d, w):
    """Human summary of what the save says about the playthrough."""
    L = []
    held = w.party + w.storage
    L.append("WHERE: %s (%d,%d) facing %s  |  %d steps  |  %d caps" % (w.map, w.px, w.py, w.face, w.steps, w.caps))
    beaten = [n["name"] for m in data.MAPS.values() for n in m["npcs"] if "team" in n and w.beaten(n)]
    left = [n["name"] for m in data.MAPS.values() for n in m["npcs"] if "team" in n and not w.beaten(n)]
    L.append("STORY: trainers beaten: %s%s%s" % (", ".join(beaten) or "none", "; still to fight: " + ", ".join(left) if left else "",
                                                    "  -> ENDING REACHED" if "boss" in w.flags else ""))
    owned = [sp for sp in data.DEX if "own:" + sp in w.flags]
    seen = [sp for sp in data.DEX if "seen:" + sp in w.flags]
    L.append("DEX: %d/%d caught, %d/%d seen" % (len(owned), len(data.DEX), len(seen), len(data.DEX)))
    wild = wild_species()
    chosen = {m.species for m in held if m.species in data.STARTERS}
    todo = [sp for sp in data.DEX if sp in wild and sp not in owned]
    never = [sp for sp in data.DEX if sp not in wild and sp not in chosen]
    L.append("      still catchable in the wild: %s" % (", ".join(todo) or "nothing - every wild species is caught"))
    L.append("      impossible to get this playthrough: %s" % (", ".join(never) or "none"))
    L.append("PARTY (saved order):")
    total = sum(m.exp for m in w.party) or 1
    for i, m in enumerate(w.party, 1):
        L.append("  %d. %-9s Lv%-2d HP %2d/%-2d  EXP %4d (%2d%% of party, %3d to next)  %s" % (
            i, m.species, m.level, m.hp, m.maxhp, m.exp, 100 * m.exp // total,
            (exp_for(m.level + 1) - m.exp) if m.level < 100 else 0,
            ", ".join("%s %d/%d" % (mv, pp, data.MOVES[mv][3]) for mv, pp in zip(m.moves, m.pp))))
    if w.storage:
        L.append("BOX: " + ", ".join("%s Lv%d" % (m.species, m.level) for m in w.storage))
    hurt = [m.species for m in w.party if m.hp < m.maxhp]
    L.append("HEALTH: %s" % ("everyone is at full HP and AP" if not hurt and all(
        pp == data.MOVES[mv][3] for m in w.party for mv, pp in zip(m.moves, m.pp)) else
        "hurt or low on AP: " + (", ".join(hurt) or "see party")))
    L.append("BAG: " + (", ".join("%s x%d" % (k, v) for k, v in sorted(w.bag.items())) or "empty"))
    prizes = sum(n["reward"] * n["team"][-1][1] for m in data.MAPS.values() for n in m["npcs"]
                 if "team" in n and w.beaten(n))
    L.append("MONEY: %d caps now; %d earned from trainer prizes, %d in the starting purse" % (
        w.caps, prizes, data.START_CAPS))
    top = max(w.party, key=lambda m: m.exp) if w.party else None
    if top and len(w.party) > 1:
        rest = sorted(m.level for m in w.party if m is not top)
        L.append("PLAY STYLE: %s (Lv%d) carried the run; the rest are Lv%d-%d" % (top.species, top.level, rest[0], rest[-1]))
    return L


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("save", nargs="?", default=CARD_SAVE, help="save.json (default: the card at /Volumes/PICOCALC)")
    ap.add_argument("--sim", action="store_true", help="also run the difficulty simulator on this party")
    ap.add_argument("-n", type=int, default=1000, help="simulator trials per line")
    a = ap.parse_args()
    try:
        raw = open(a.save, "rb").read()
        d = json.loads(raw)
    except OSError as e:
        print("Can't read %s: %s" % (a.save, e))
        return 2
    except ValueError as e:
        print("%s is not valid JSON: %s" % (a.save, e))
        return 2
    findings, w = check_save(d)
    errors = sum(1 for lv, _ in findings if lv == ERR)
    warns = sum(1 for lv, _ in findings if lv == WARN)
    print("DUSTBOUND SAVE REPORT  %s  (%d bytes, format v%s)" % (a.save, len(raw), d.get("v")))
    print("VERDICT: %s - %d error(s), %d warning(s)" % ("VALID" if not errors else "INCONSISTENT", errors, warns))
    print()
    for lv, text in findings:
        print("  %s %s" % ({OK: "ok  ", WARN: "WARN", ERR: "FAIL"}[lv], text))
    if w is not None:
        print()
        for line in describe(d, w):
            print(line)
        if a.sim:
            print()
            import balance_sim
            balance_sim.report_save(a.save, a.n, 1)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
