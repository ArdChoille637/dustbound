#!/usr/bin/env python3
"""Evaluate a Dustbound save file: does the game accept it, is it consistent, what happened in it.

    python3 tools/evaluate_save.py                    # the card mounted as PICOCALC
    python3 tools/evaluate_save.py path/to/save.json
    python3 tools/evaluate_save.py save.json --sim    # + difficulty numbers from tools/balance_sim.py

It runs the game's own loader (apps/dbound) on the host, so "loads" means the real code accepted it,
and then checks every number against the game's rules: experience against level, moves against
what the species can know, HP and AP against their maxima, flags against the maps and trainers,
and the saved position against the map. v1.1.0+ saves (format v2) also hold the game version, the
play time and counters (battles, wins, catches, items used, ...), which the report shows. A
save.bak beside save.json (the save before it, kept by the game) is checked too, and the black-box
log.txt beside it is summarised: sessions, crashes, and the lowest heap numbers the device logged.
Run it after every playtest and keep interesting saves in tests/fixtures/.

Exit code: 0 = no errors (warnings are fine), 1 = the save is inconsistent, 2 = could not read it.
"""
import argparse
import json
import os
import re
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "apps"))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from dbound import data, talk, world                      # noqa: E402
from dbound.book import FileCard                          # noqa: E402
from dbound.mon import Mon, exp_for                       # noqa: E402
from dbound.world import World, PARTY_MAX, BOX_MAX, SAVE_V, alias  # noqa: E402

world.mount(FileCard())         # the maps the save is checked against: apps/dbound/maps.txt
MAPS = world.all_maps()
CARD_SAVE = "/Volumes/PICOCALC/picoware/dustbound/save.json"
REQUIRED = ("v", "map", "x", "y", "f", "party", "box", "bag", "caps", "flags", "steps", "seed")
V2_KEYS = ("gv", "t", "n")                 # v2 (v1.1.0+): game version, play seconds, counters
V3_KEYS = ("k", "rep", "ng", "pa")         # v3 (v1.3.0+): karma, reputation, New Game+ cycle and legacy
OPTIONAL = ("heal", "crew", "com", "slot")        # v1.2+: the clinic a blackout wakes you in (default Peebles);
                                           # v1.8+: the last run's party, in a New Game+
                                           # v2.3+: which save slot (1 or 2; slot 1 has no mark)
COUNTERS = ("wild", "trainer", "win", "lose", "run", "caught", "doc", "saves", "released",
            "wildcaps", "sold", "notes", "gifts",  # v1.1.1: wild-fight caps, items sold, notes, Doc's gifts
            "aim",                                  # Drop A: aimed shots
            "talks", "blackouts",                  # v1.3.0: conversations, blackouts (and lost:<trainer>)
            "parts", "relays",                     # v1.4: Bo's scrap parts, relay boxes brought back
            "flood:back", "flood:swept",           # v1.4: turned back at a running wash, or went in
            "grey:at", "grey:met", "grey:seen",     # v1.9: the Grey Coat: at which fight, how often, watched
            "drift:seed", "drift:left", "drift:next",   # v2.4: the drifter on your trail, when the next one comes,
            "drift:won", "drift:lost",             # fights with them,
            "mark:seed", "mark:pay", "mark:done", "mark:free", "mark:won",  # v3.1: the contract on the board, what it pays, closed, let go
            "bank", "corners", "shied",            # v2.5: caps in the box, corners of the survey, weak ones that kept away
            "bet:n", "bet:won", "bet:lost",        # bets at the tables, caps won and lost there
            "cheats",                              # v1.8.1: times the CHEATS page changed something
            "evolved",                             # v1.5: critters that changed form
            "water", "thirst", "gas:in",           # v1.5: steps since the last drink, times it ran out, bad air
            "rest")                                 # v1.3.0: rests at a rest spot
ENDS = ("win", "lose", "run", "caught")    # every battle ends in exactly one of these
OLD_PRIZES = {"sal": 100, "moe": 125, "vex": 660}   # caps each trainer paid before v1.1.1
STATUSES = (None, "poison", "stun", "sleep", "burn")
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
    known = {mv: lv for lv, mv in data.learnset(sp)}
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
    hp = d.get("h", m.hp)           # the saved value: the loader itself clamps it to 0..max
    if not 0 <= hp <= m.maxhp:
        out.append((ERR, "%s: HP %d outside 0..%d" % (tag, hp, m.maxhp)))
    gone = [mv for mv in d.get("m", ()) if mv not in data.MOVES]
    if gone:                        # the loader drops these and keeps the rest
        out.append((ERR, "%s: unknown move(s) %s" % (tag, ", ".join(map(str, gone)))))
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
    try:
        d = alias(d)                       # names renamed since the save was written
    except Exception:
        pass
    v = d["v"]
    v2_gone = [k for k in V2_KEYS if k not in d]
    if v == 1:
        out.append((OK, "format v1 (written by v1.0.x): no play time or counters yet; "
                        "the next save upgrades it to v%d" % SAVE_V))
    elif v == 2 and not v2_gone:
        out.append((OK, "format v2 (written by v1.1.x): no karma, reputation or New Game+ legacy yet; "
                        "the next save upgrades it to v%d" % SAVE_V))
    elif v == SAVE_V:
        gone = v2_gone + [k for k in V3_KEYS if k not in d]
        if gone:
            out.append((ERR, "a v%d save without %s" % (v, ", ".join(gone))))
    else:
        out.append((WARN, "save format v%r; this game writes v%d" % (v, SAVE_V)))
    extra = sorted(set(d) - set(REQUIRED) - set(V2_KEYS) - set(V3_KEYS) - set(OPTIONAL))
    if extra:
        out.append((WARN, "keys this game doesn't know (ignored on load, dropped on the next save): " + ", ".join(extra)))
    heal = d.get("heal")                    # (as the save has it: the loader may move it)
    had = set(d["n"]) if type(d.get("n")) is dict else set()        # (...and pin the tries of old wins)
    try:
        w = World.from_dict(d)
    except Exception as e:
        out.append((ERR, "the game's loader rejects it: %s: %s" % (type(e).__name__, e)))
        return out, None
    out.append((OK, "the game's own loader accepts it"))
    if w.moved:
        out.append((ERR, "saved position %s is not a place to stand: the game loads it at the clinic" % w.moved))
    street = v < 3 and type(heal) is list and heal[:1] == ["Hillsboro"] and w.heal[0] == "Hillsboro Clinic"
    if street:                              # world.migrate: the medic of v1.1.2 stood outdoors
        out.append((OK, "this save last healed at Hillsboro's medic in the street (before v1.3): "
                        "it wakes in Hillsboro's clinic now"))
    elif "heal" in d and list(w.heal) != d["heal"]:
        out.append((WARN, "the clinic to wake up in, %r, is not a place to stand: the game uses Peebles'" % (d["heal"],)))

    if v < 3:                               # world.migrate: v1.1.2 kept no count of tries per boss
        who = {n["id"]: n["name"] for m in MAPS.values() for n in m["npcs"]}
        for k in sorted(w.stats):
            if k[:5] == "tier:" and k not in had and w.stats[k] > 1:
                out.append((OK, "%s was beaten before v1.3, which kept no count of tries per boss: treated as "
                                "try %d%s, one more than the fights lost to trainers (any of them may have been "
                                "this one)" % (who.get(k[5:], k[5:]), w.stats[k], "+" if w.stats[k] == 3 else "")))

    again = w.to_dict()                    # v and gv change on purpose: they name the new writer
    drift = [k for k in sorted(d) if k not in ("v", "gv") and again.get(k) != (sorted(d[k]) if k == "flags" else d.get(k))]
    if "slot" in drift:
        drift.remove("slot")                # (the game adds it when it writes the file)
    if street and "heal" in drift:
        drift.remove("heal")
    if v < 3 and "n" in drift and {k: c for k, c in again["n"].items() if k in had or k[:5] != "tier:"} == d["n"]:
        drift.remove("n")                   # (the tries of old wins, told above)
    if v < 3 and "flags" in drift and sorted(set(d["flags"]) | {"end"}) == again["flags"]:
        drift.remove("flags")               # a v2 save that beat the last boss gains "end" (world.migrate)
        out.append((OK, "this save beat the last boss before v1.3: it counts as finished (NEW GAME+ is offered)"))
    out.append((OK, "saving it again keeps every value") if not drift else
               (WARN, "loading then saving changes: " + ", ".join(drift) + " (the loader repairs or drops these)"))

    if v >= 2 and not v2_gone:
        check_counters(d, out)
    if v == SAVE_V:
        check_rpg(d, out)
    if len(d["party"]) > PARTY_MAX:
        out.append((ERR, "party holds %d critters (max %d)" % (len(d["party"]), PARTY_MAX)))
    if len(d["box"]) > BOX_MAX:
        out.append((ERR, "the box holds %d critters (max %d)" % (len(d["box"]), BOX_MAX)))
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

    trainer_ids = {n["id"]: name for name, m in MAPS.items() for n in m["npcs"] if "team" in n}
    ways = reachable_maps(w)                            # a gate is passed with what it needs, or not at all
    for what, name in (("saved position", w.map), ("clinic to wake up in", w.heal[0])):
        if name not in ways:
            out.append((ERR, "the %s is on %s, which these flags cannot reach" % (what, name)))
    win_flags = {n["flag"]: n["id"] for m in MAPS.values() for n in m["npcs"] if n.get("flag")}
    fight_flags = {t[1:] for m in MAPS.values() for n in m["npcs"] for k in ("won", "lost", "caught")
                   for t in n.get(k, "").split() if t[:1] == "+"}      # set by a fight's own line
    boss_ids = {n["id"] for m in MAPS.values() for n in m["npcs"] if n.get("boss")}
    story = story_flags()
    for f in sorted(w.flags):
        kind, _, rest = f.partition(":")
        if f in story or kind in ("echo", "past"):     # set by dialogue, or New Game+ legacy
            continue
        if kind in ("seen", "own"):
            if rest not in data.SPECIES:
                out.append((ERR, "flag %s: unknown species" % f))
        elif kind == "beat":
            if rest not in trainer_ids:
                out.append((ERR, "flag %s: no such trainer" % f))
            elif trainer_ids[rest] not in ways:
                out.append((ERR, "flag %s: %s cannot be reached with these flags" % (f, trainer_ids[rest])))
        elif kind == "passed":                      # a boss settled by talking (the effect pass.<id>)
            if "beat:" + rest not in w.flags or rest not in trainer_ids:
                out.append((ERR, "flag %s without beat:%s" % (f, rest)))
        elif kind == "note":
            if rest not in {n[0] for n in data.NOTES}:
                out.append((ERR, "flag %s: no such field note" % f))
        elif kind == "item":
            try:
                mapname, x, y = rest.rsplit(":", 2)
                if (int(x), int(y)) not in MAPS[mapname]["items"]:
                    out.append((ERR, "flag %s: nothing lies there" % f))
                elif mapname not in ways:
                    out.append((ERR, "flag %s: %s cannot be reached with these flags" % (f, mapname)))
            except (ValueError, KeyError):
                out.append((ERR, "flag %s: malformed" % f))
        elif kind == "open":                        # a lock that was opened: open:<map>:<x>:<y>
            try:
                mapname, x, y = rest.rsplit(":", 2)
                if (int(x), int(y)) not in MAPS[mapname].get("locks", {}):
                    out.append((ERR, "flag %s: nothing is locked there" % f))
                elif mapname not in ways:
                    out.append((ERR, "flag %s: %s cannot be reached with these flags" % (f, mapname)))
            except (ValueError, KeyError):
                out.append((ERR, "flag %s: malformed" % f))
        elif kind == "mark":                        # the map an open contract leads to
            if rest not in ways or "mark:seed" not in w.stats:
                out.append((ERR, "flag %s: no contract can lead there" % f))
        elif kind == "r":                           # a message or terminal entry that was read
            if rest not in listed_trees():
                out.append((WARN, "flag %s: no list opens the tree %s" % (f, rest)))
        elif kind in ("job", "done", "fail"):       # a job no tree can give out or end this way
            out.append((WARN, "flag %s: no such job" % f if rest not in job_names() else
                        "flag %s: no tree sets it" % f))
        elif f not in ("starter", "end", "lamp") and f not in win_flags and f not in fight_flags:
            # (lamp: for dark floors)
            out.append((WARN, "flag %s: unknown" % f))
    for f in sorted(w.flags):                   # a job that ended was taken first
        kind, _, rest = f.partition(":")
        if kind in ("done", "fail") and "job:" + rest not in w.flags:
            out.append((WARN, "flag %s without job:%s" % (f, rest)))
    for f, nid in sorted(win_flags.items()):    # a trainer's own flag goes with its "beat:" flag
        if (f in w.flags) != ("beat:" + nid in w.flags):
            out.append((ERR, "the '%s' flag and the 'beat:%s' flag disagree" % (f, nid)))
    released = w.stats.get("released", 0)
    gone = sorted(f[4:] for f in w.flags if f.startswith("own:") and f[4:] not in {m.species for m in held if m})
    if "starter" in w.flags and not any(m and m.species in data.STARTERS for m in held):
        gone.append("the starter")
    if gone and released:
        out.append((OK, "not held any more: %s (%d critter(s) were released at the terminal)" % (
            ", ".join(gone), released)))
    else:
        for sp in gone:
            out.append((WARN, "%s was caught but isn't held, and nothing was released" % sp))

    if d["f"] not in FACES:
        out.append((ERR, "facing %r" % d["f"]))
    rows = MAPS[w.map]["rows"]
    if not (0 <= w.py < len(rows) and 0 <= w.px < len(rows[0])):
        out.append((ERR, "position (%d,%d) is outside %s" % (w.px, w.py, w.map)))
    else:
        here = w.tile(w.px, w.py)               # (as the game loads it: a lock that was opened is open)
        if not data.TILES[here][1]:
            out.append((ERR, "standing inside a solid %s tile at (%d,%d) of %s" % (
                data.TILES[here][0], w.px, w.py, w.map)))
        if w.npc_at(w.px, w.py):
            out.append((ERR, "standing on top of %s" % w.npc_at(w.px, w.py)["name"]))
        for n in MAPS[w.map]["npcs"]:           # someone the loader left out (World.from_dict)
            if (n["x"], n["y"]) == (w.px, w.py) and "team" not in n and "role" not in n \
                    and talk.test(w, n.get("if", "")):
                out.append((WARN, "saved where %s stands now (they moved in later, or the position is "
                                  "damaged): they are left out until you next walk in" % n["name"]))
    if not any(lv == ERR for lv, _ in out):
        out.append((OK, "position, bag, caps and flags are all consistent with the maps and trainers"))
    return out, w


def trainer_ids():
    return {n["id"] for m in MAPS.values() for n in m["npcs"] if "team" in n}


def story_flags():
    """Every flag the dialogue and the ending can set (talk.txt, ending.txt)."""
    from talk_check import effects_set
    return effects_set()[0]


def listed_trees():
    """The trees the dex's inbox and the terminals' lists can open (talk.txt)."""
    from talk_check import trees_listed
    return trees_listed()


def job_names():
    """Job id -> its name, from the @jobs list (talk.txt)."""
    from talk_check import jobs
    return {j: v[2] for j, v in jobs().items()}


def story_counters():
    from talk_check import effects_set
    return effects_set()[1]


def check_rpg(d, out):
    """v3: karma, reputation and the New Game+ legacy."""
    if not isinstance(d["k"], int):
        out.append((ERR, "karma %r" % d["k"]))
    factions = {k for k, _ in data.FACTIONS}
    for k, v in d["rep"].items() if isinstance(d["rep"], dict) else ():
        if k not in factions:
            out.append((WARN, "reputation with an unknown faction %r" % k))
        if not isinstance(v, int):
            out.append((ERR, "reputation %s = %r" % (k, v)))
    if not isinstance(d["ng"], int) or d["ng"] < 0:
        out.append((ERR, "New Game+ cycle %r" % d["ng"]))
    elif d["ng"] == 0 and (d["pa"] or any(f.startswith("past:") for f in d["flags"])):
        out.append((ERR, "a first run (ng 0) carrying a past run's legacy"))
    elif d["ng"] > 0 and not d["pa"]:
        out.append((WARN, "New Game+ %d without the last run's numbers" % d["ng"]))


def check_counters(d, out):
    """v2: play seconds and the counters dict ("n")."""
    t, n = d["t"], d["n"]
    if not isinstance(t, int) or t < 0:
        out.append((ERR, "play time %r" % t))
    if not isinstance(d["gv"], str) or not d["gv"].startswith("v"):
        out.append((ERR, "game version %r" % d["gv"]))
    if not isinstance(n, dict):
        out.append((ERR, "counters %r are not a table" % n))
        return
    for k, c in n.items():
        if not isinstance(c, int) or c < 0:
            out.append((ERR, "counter %s = %r" % (k, c)))
        elif k.startswith("tier:") and k[5:] in trainer_ids():      # the tries a boss took (1-3)
            if not 1 <= c <= 3:
                out.append((ERR, "counter %s = %r (a tier is 1 to 3)" % (k, c)))
            elif "beat:" + k[5:] not in d["flags"]:
                out.append((WARN, "counter %s without the flag beat:%s" % (k, k[5:])))
        elif k not in COUNTERS and not (k.startswith("use:") and k[4:] in data.ITEMS) \
                and not (k.startswith("lost:") and k[5:] in trainer_ids()) and k not in story_counters():
            out.append((WARN, "counter %s: unknown" % k))
    if n.get("aim") and "aim" not in d["flags"]:        # aiming starts with Wren's lesson
        out.append((WARN, "counter aim = %r without the 'aim' flag" % n["aim"]))
    started = n.get("wild", 0) + n.get("trainer", 0)
    ended = sum(n.get(k, 0) for k in ENDS)
    if started != ended:
        out.append((WARN, "%d battles started but %d ended" % (started, ended)))


def fmt_time(s):
    return "%d:%02d h" % (s // 3600, s // 60 % 60)


def log_kind(event):
    if event.endswith(" title"):
        return "title"
    if event.startswith("battle end"):
        return "battle end"
    return event.split()[0].replace("battle", "battle start").replace("ERROR", "at an error")


def summarize_log(text):
    """The black-box log (log.txt beside the save) -> report lines: sessions, clean exits, errors,
    and the lowest heap numbers seen at each kind of event (the device's real memory headroom)."""
    sessions = cut = 0
    errors, low = [], {}
    runs = []       # one list per power-on: [seconds after power-on, {event: free}, last stamp, exit logged]

    def heap_of(nums):          # "free 1 used 2 big 3" -> {"free": 1, ...}; a line cut short raises
        p = nums.split()
        heap = dict(zip(p[0::2], (int(x) for x in p[1::2])))
        return heap["free"], heap["big"]

    for ln in text.splitlines():
        at = ln.find("== start")
        if at > 0:                                          # a line cut short (a flat battery, a pulled
            cut += 1                                        # card) with the next session's first line
            ln = ln[at:]                                    # written on behind it
        if at >= 0:
            sessions += 1
            head, _, nums = ln.partition(" | ")
            t = int("".join(c for c in head.split(",")[-1].split("s after")[0] if c.isdigit()) or 0)
            # One power-on has one clock. A launch that started before the one ahead of it can have
            # ended (its own start plus its last stamp) comes after a switch off and on. So does a
            # launch after one that logged no exit: every ordinary way out of the game logs one, so
            # that one was cut off by the power switch or a reset (or it hung).
            if not runs or t < runs[-1][-1][0] + runs[-1][-1][2] or not runs[-1][-1][3]:
                runs.append([])
            seen = {}
            if nums.strip():
                try:
                    seen["start"] = heap_of(nums)[0]
                except (ValueError, KeyError):
                    cut += 1
            runs[-1].append([t, seen, 0, False])
            continue
        if ln.startswith("      "):                          # traceback of the error above
            continue
        stamp, _, rest = ln.strip().partition(" ")
        if not stamp.isdigit():
            continue
        if runs:
            runs[-1][-1][2] = max(runs[-1][-1][2], int(stamp))
        if rest == "exit" and runs:                         # (one above the first start line ended an
            runs[-1][-1][3] = True                          # older session, trimmed away since)
        if rest.startswith("ERROR in "):
            errors.append(rest.split(" | ")[0][9:])
        event, _, nums = rest.partition(" | ")
        if not nums.startswith("free"):
            continue
        try:
            free, big = heap_of(nums)
        except (ValueError, KeyError):
            cut += 1
            continue
        k = log_kind(event)
        if runs and k in ("title", "unloaded"):
            runs[-1][-1][1].setdefault(k, free)
        cur = low.setdefault(k, [free, big, 0])
        cur[0], cur[1], cur[2] = min(cur[0], free), min(cur[1], big), cur[2] + 1
    ends = [(t, left) for run in runs for t, _, _, left in run]
    L = ["LOG: %d session(s), %d ended with a clean exit, %d error(s)"
         % (sessions, len([1 for _, left in ends if left]), len(errors))]
    if not all(left for _, left in ends):
        L.append("  no exit logged by the session(s) started %s after power-on: switched off or reset while the game "
                 "ran (or it hung), so the launch after one counts as a new power-on"
                 % ", ".join("%ds" % t for t, left in ends if not left))
    if cut:
        L.append("  %d line(s) could not be read (cut short, by a power loss perhaps) and are left out" % cut)
    if low:
        L.append("  lowest heap seen (bytes)    free       big   (times logged)")
        for k in ("title", "map", "battle start", "battle end", "at an error"):
            if k in low:
                L.append("    %-22s %8d  %8d   (%d)" % ((k,) + tuple(low[k])))
    for e in errors:
        L.append("  error: " + e)
    for run in runs:            # what stays behind from one launch to the next (ROADMAP G7)
        if len(run) < 2:
            continue
        L.append("  launches in one power-on (free bytes)   before loading   at the title   once unloaded   started")
        for i, (t, m, _, _) in enumerate(run, 1):
            L.append("    launch %-2d %38s %14s %15s %8ds" % ((i,) + tuple(m.get(k, "-") for k in ("start", "title", "unloaded")) + (t,)))
        L.append("    (one power-on as far as the clock tells: each launch started, in seconds after power-on, once "
                 "the one before it had ended. Switched off and on in between, with a longer wait, looks the same)")
        for key, what in (("start", "before the game loads"), ("title", "at the title")):
            got = [m[key] for _, m, _, _ in run if key in m]
            if len(got) > 1:
                top, fall = got[0], 0           # the furthest a later launch fell below an earlier one
                for g in got[1:]:
                    top, fall = max(top, g), max(fall, top - g)
                L.append("    %.1f KB lost between launches %s: %s the 5 KB target (ROADMAP G7)"
                         % (fall / 1000.0, what, "within" if fall <= 5000 else "over"))
                break
        left = ["%.1f KB in launch %d" % ((m["start"] - m["unloaded"]) / 1000.0, i)
                for i, (_, m, _, _) in enumerate(run, 1) if "start" in m and "unloaded" in m]
        if left:
            L.append("    the game left %s" % ", ".join(left).replace(" KB in", " KB behind in", 1))
    return L


def ending_reached(w):
    """Has this save seen the ending? (The "end" flag: set by the ending's last slide, and by
    world.migrate for a save from before v1.3 that had beaten the last boss.)"""
    return "end" in w.flags


def reachable_maps(w):
    """The maps this world can walk to: through every warp whose gate it passes (world.allows:
    "party>=1" needs a critter, "beat:vex" that flag, and so on)."""
    seen, todo = {data.START[0]}, [data.START[0]]
    while todo:
        for wp in MAPS[todo.pop()]["warps"].values():
            if wp[0] not in seen and (len(wp) < 6 or w.allows(wp[4])):
                seen.add(wp[0])
                todo.append(wp[0])
    return seen


def wild_species(post=False, maps=None):
    """Species in the wild (on `maps`, default every map); post=True adds the ones that only
    appear after the boss."""
    ms = [m for k, m in MAPS.items() if maps is None or k in maps]
    out = {sp for m in ms for _, sp, _ in m["wild"]}
    if post:
        out |= {sp for m in ms for _, sp, _ in m.get("wild_post", ())}
    return out


def describe(d, w):
    """Human summary of what the save says about the playthrough."""
    L = []
    held = w.party + w.storage
    if d.get("v") == 1:
        L.append("WRITTEN BY: v1.0.x (format v1, before play time and counters)")
    else:
        L.append("WRITTEN BY: %s (format v%s)  |  play time %s" % (d.get("gv"), d.get("v"), fmt_time(w.play_ms // 1000)))
        n = w.stats
        L.append("BATTLES: %d wild, %d trainer -> %d won, %d lost, %d ran away, %d caught" % tuple(
            n.get(k, 0) for k in ("wild", "trainer", "win", "lose", "run", "caught")))
        used = sorted((k[4:], c) for k, c in n.items() if k.startswith("use:"))
        L.append("USED: %s  |  Doc visits %d, rests %d, saves %d, released %d" % (
            ", ".join("%s x%d" % u for u in used) or "no items", n.get("doc", 0), n.get("rest", 0), n.get("saves", 0),
            n.get("released", 0)))
        if n.get("cheats"):
            L.append("CHEATS: used %d times, so levels, tries and play time say little about the balance" % n["cheats"])
    L.append("WHERE: %s (%d,%d) facing %s  |  %d steps  |  %d caps" % (w.map, w.px, w.py, w.face, w.steps, w.caps))
    fights = [n for m in MAPS.values() for n in m["npcs"] if "team" in n]
    from talk_check import talked_past
    settled = talked_past()                     # a tree can settle a trainer without a fight: beat:<id>
                                                # is set, nothing is won and no prize is paid
    def how(n):                                 # -> "fight", "talk", or "?" where no flag tells them apart
        marks = settled.get(n["id"], ())
        if any(f in w.flags for m in marks for f in m):
            return "talk"
        return "fight" if all(marks) else "?"
    done = [n for n in fights if not n.get("wild") and w.beaten(n)]
    beaten = [n["name"] for n in done if how(n) == "fight"]
    left = [n["name"] for n in fights if not n.get("wild") and not w.beaten(n)]
    L.append("STORY: trainers beaten: %s%s%s%s" % (", ".join(beaten) or "none", "".join(
        "; %s: %s" % (what, ", ".join(n["name"] for n in done if how(n) == k))
        for k, what in (("talk", "talked past"), ("?", "beaten or talked past")) if any(how(n) == k for n in done)),
        "; still to fight: " + ", ".join(left) if left else "", "  -> ENDING REACHED" if ending_reached(w) else ""))
    met = [n["name"] for n in fights if n.get("wild") and w.beaten(n)]      # beaten or snared
    there = [n["name"] for k in MAPS if k in reachable_maps(w) for n in MAPS[k]["npcs"]
             if n.get("wild") and not w.beaten(n) and w.allows(n.get("if", ""))]
    if met or there:
        L.append("       " + "; ".join(x for x in ("critters met on a tile: " + ", ".join(met) if met else "",
                                                   "still on its tile: " + ", ".join(there) if there else "") if x))
    back = [n["name"] for n in fights if "back" in n and w.beaten(n) and talk.test(w, n["back"])]
    if back:                                    # (the "back" line of maps.txt: one fight a visit)
        L.append("       back for another fight when you next walk in: " + ", ".join(back))
    def tries(n):                               # a win from before v1.3 has no count of its own
        t, old = w.tier(n["id"]), d.get("v", 1) < 3 and "lost:" + n["id"] not in w.stats
        if old and "tier:" + n["id"] not in w.stats:
            return "%s treated as try 1 (won before v1.3, tries unknown)" % n["name"]
        return "%s %s try %d%s%s" % (n["name"], "treated as" if old and t > 1 else "on", t, "+" if t == 3 else "",
                                    " (won before v1.3)" if old and t > 1 else "")
    tiers = [tries(n) for n in fights if n.get("boss") and w.tier(n["id"])]
    if tiers:
        L.append("       bosses beaten: %s (the roads after a boss open by this)" % ", ".join(tiers))
    owned = [sp for sp in data.DEX if "own:" + sp in w.flags]
    seen = [sp for sp in data.DEX if "seen:" + sp in w.flags]
    L.append("DEX: %d/%d caught, %d/%d seen" % (len(owned), len(data.DEX), len(seen), len(data.DEX)))
    boss = "boss" in w.flags
    wild = wild_species(post=boss, maps=reachable_maps(w))
    todo = [sp for sp in data.DEX if sp in wild and sp not in owned]
    later = [sp for sp in data.DEX if sp not in owned and sp not in wild]   # post-boss wild, Doc's gifts
    on_tiles = {t[0] for n in fights if n.get("wild") for t in n["team"]}
    never = [sp for sp in later if sp not in wild_species(post=True) | on_tiles and sp not in data.STARTERS]
    L.append("      still catchable in the wild: %s" % (", ".join(todo) or "nothing - every wild species is caught"))
    if later:
        L.append("      %s: %s" % ("not yet (Doc gives starters, one per visit)" if boss else
                                   "after Boss Vex (Doc's gifts, a loose Clawmaw, the road north)", ", ".join(later)))
    if never:
        L.append("      impossible to get: %s" % ", ".join(never))
    if d.get("v", 0) >= 3:
        L.append("COURIER: karma %+d (%s), %s%s" % (w.karma, w.karma_title(), ", ".join(
            "%s %+d (%s)" % (name, w.rep.get(k, 0), w.rep_word(w.rep.get(k, 0))) for k, name in data.FACTIONS),
            "  |  NEW GAME+ %d" % w.ng if w.ng else ""))
        echo = sorted(f[5:] for f in w.flags if f.startswith("echo:"))
        past = sorted(f[5:] for f in w.flags if f.startswith("past:"))
        story = sorted(f for f in w.flags if f in story_flags()
                       and f.split(":")[0] not in ("echo", "beat", "job", "done", "fail"))
        L.append("CHOICES: %s" % (", ".join(story) or "none yet"))
        jobs = ["%s (%s)" % (name, "done" if "done:" + j in w.flags else "failed" if "fail:" + j in w.flags else "open")
                for j, name in job_names().items() if "job:" + j in w.flags]
        L.append("JOBS: %s" % (", ".join(jobs) or "none taken"))
        L.append("LEGACY: remembered for New Game+: %s%s" % (", ".join(echo) or "nothing yet",
                 "  |  this run remembers: " + ", ".join(past) if past else ""))
        if "end" in w.flags:
            L.append("        the ending was reached: NEW GAME+ can start from this save")
    found = [n[1] for n in data.NOTES if ("note:" + n[0]) in w.flags]
    L.append("NOTES: %d/%d field notes found%s" % (len(found), len(data.NOTES), (": " + ", ".join(found)) if found else ""))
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
    old = d.get("v") == 1 or d.get("gv") == "v1.1.0"       # written before 1.4 retuned the prizes
    def prizes(*ways):                          # (a wild critter pays none, nor does anyone talked past)
        return sum(OLD_PRIZES.get(n["id"], 0) if old else n.get("reward", 20) * n["team"][-1][1]
                   for n in fights if not n.get("wild") and "beat:" + n["id"] in w.flags and how(n) in ways)
    wildcaps = w.stats.get("wildcaps") if not old and isinstance(w.stats.get("wildcaps"), int) else None
    L.append("MONEY: %d caps now; %s earned from trainer prizes%s, %d in the starting purse%s" % (
        w.caps, "%d to %d" % (prizes("fight"), prizes("fight", "?")) if prizes("?") else "%d" % prizes("fight"),
        ", %d from wild fights" % wildcaps if wildcaps is not None else "", data.START_CAPS,
        ", %d items sold" % w.stats["sold"] if w.stats.get("sold") else ""))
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
    bak = os.path.join(os.path.dirname(a.save), "save.bak")
    ours = re.match(r"save[23]?\.json$", os.path.basename(a.save))
    if ours and os.path.exists(bak):
        print()
        try:
            bd = json.loads(open(bak, "rb").read())
            if bd.get("slot", 0) != d.get("slot", 0):
                print("(save.bak belongs to slot %d)" % (bd.get("slot", 0) + 1))
            bf, bw = check_save(bd)
            be = sum(1 for lv, _ in bf if lv == ERR)
            print("BACKUP save.bak (the save before this one): %s%s" % (
                "VALID" if not be else "INCONSISTENT (%d errors)" % be,
                ", %d steps, %s" % (bw.steps, bw.map) if bw else ""))
        except ValueError as e:
            print("BACKUP save.bak is not valid JSON: %s" % e)
    log = os.path.join(os.path.dirname(a.save), "log.txt")
    if ours and os.path.exists(log):
        print()
        for line in summarize_log(open(log, errors="replace").read()):
            print(line)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
