#!/usr/bin/env python3
"""Check, list and draw Dustbound's maps (apps/dbound/maps.txt), before they reach the card.

    python3 tools/map_check.py                   check every map (tools/check.sh runs this)
    python3 tools/map_check.py --list            every map on one line: size, people, ways out
    python3 tools/map_check.py --show "Route 73"  draw one map with its people, ways out and things
    python3 tools/map_check.py other.txt         check another maps file (add --list or --show)
    python3 tools/map_check.py --painter         bring tools/map_painter.html up to date with the tiles

The check reads each block the way the game does and then looks at what the game can't notice
until someone walks there: rows of different lengths, tiles that don't exist, more than 10 kinds
of tile, ways out that land in a wall or lead nowhere, people, critters, moves, items, looks and
notes that don't exist, wild tables that don't add up, conditions that can never hold, places
nobody can reach, locks without a line, ledges that drop you where there is no way back, and
ground a flood cuts off. Every finding names its line. The format is in docs/AUTHORING.md ("Maps").

tools/map_painter.html paints maps in a browser. It carries its own copy of the game's tiles, and
--painter writes that copy again after a tile is added or redrawn (tests/test_painter.py says when).
"""
import json, os, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
APPS = os.path.join(ROOT, "apps")
sys.path.insert(0, APPS)
sys.path.insert(0, os.path.join(ROOT, "tools"))
from dbound import battle, data, art, talk, world           # noqa: E402
from dbound.book import Book                        # noqa: E402
from dbound.ui import LINE                          # noqa: E402
from dbound.sndinfo import LOOPING                  # noqa: E402

MAPS_TXT = os.path.join(APPS, "dbound", "maps.txt")
PAINTER = os.path.join(ROOT, "tools", "map_painter.html")
PAINTER_OPEN = '<script id="game" type="application/json">\n'      # the painter's copy of the game's
PAINTER_CLOSE = "\n</script>"                                       # tiles is the one line between these
TILE_KINDS = 10                 # the tile cache holds one map's tiles: at most this many kinds
BLOCK_MAX = 4096                # the game reads a block in one piece
NAME_MAX = LINE - 1             # "You're in <map>." is one line of the text box
FACES = ("up", "down", "left", "right")
ROLES = ("doc", "shop")
DIRV = ((0, -1), (0, 1), (-1, 0), (1, 0))
LEDGES = {"v": (0, 1), "<": (-1, 0), ">": (1, 0)}       # a ledge tile and the one way it is hopped
# What follows each word that can open a line, and where its whole numbers are.
USAGE = {
    "music": ("track", 1, 1, ()), "border": ("tile", 1, 1, ()), "indoor": ("", 0, 0, ()),
    "terminal": ("the list's name in talk.txt", 1, 1, ()), "flood": ("condition", 1, 99, ()),
    "gas": ("condition", 1, 99, ()), "dry": ("", 0, 0, ()),
    "lock": ("x y", 2, 2, (0, 1)), "gate": ("x y condition", 3, 99, (0, 1)), "lever": ("x y flag ...", 3, 99, (0, 1)), "open": ("tile", 1, 1, ()),
    "rate": ("0 to 255", 1, 1, (0,)), "wild": ("weight Species level", 3, 3, (0, 2)),
    "wildif": ("condition", 1, 99, ()), "warp": ("x y Map x y facing", 6, 6, (0, 1, 3, 4)),
    "sign": ("x y line|line", 3, 99, (0, 1)), "item": ("x y Item_Name", 3, 3, (0, 1)),
    "npc": ("id x y facing look Name", 6, 99, (1, 2)),
    "needs": ("condition", 1, 99, ()), "says": ("line|line", 1, 99, ()), "note": ("note id", 1, 1, ()),
    "role": ("doc or shop", 1, 1, ()), "if": ("condition", 1, 99, ()), "talk": ("@tree or line|line", 1, 99, ()),
    "before": ("@tree or line|line", 1, 99, ()), "after": ("@tree or line|line", 1, 99, ()),
    "bark": ("line|line", 1, 99, ()), "mark": ("condition", 1, 99, ()),
    "sight": ("tiles", 1, 1, (0,)), "reward": ("caps per level", 1, 1, (0,)), "level": ("what it takes", 1, 1, (0,)), "patrol": ("cells", 1, 1, (0,)),
    "at": ("hour x y facing", 4, 4, (0, 1, 2)), "roam": ("cells", 1, 1, (0,)),
    "team": ("Species level [Move ...]", 2, 99, (1,)), "heals": ("Item count", 2, 2, (1,)),
    "stock": ("Item ...", 1, 99, ()), "boss": ("", 0, 0, ()), "crew": ("", 0, 0, ()), "flag": ("flag", 1, 1, ()),
    "won": ("effects", 1, 99, ()), "lost": ("effects", 1, 99, ()),
    "critter": ("Species level [Move ...]", 2, 99, (1,)), "caught": ("effects", 1, 99, ()),
    "back": ("condition", 1, 99, ()),
    "den": ("tiles [words]", 1, 99, ()), "rule": ("name [condition]", 1, 99, ()),
}
TOP = ("music", "border", "indoor", "terminal", "flood", "gas", "dry", "den", "rate", "wild", "wildif", "warp", "lock", "gate", "lever", "sign",
       "item", "npc")
UNDER = {"needs": "warp or a lock", "says": "warp or a lock", "note": "sign or an npc", "open": "lock"}
# (the rest: under an npc)
TRAINER_ONLY = ("sight", "level", "patrol", "team", "heals", "reward", "boss", "crew", "flag", "won", "lost", "before", "after", "back", "rule")


def nm(s):
    return s.replace("_", " ")


class OneFile:
    """A card that holds just this maps file, for the game's own reader (book.py)."""
    def __init__(self, path):
        self.path = path

    def read(self, path, mode="r", index=0, count=0):
        with open(self.path, encoding="latin-1") as f:
            f.seek(index)
            return f.read() if count == 0 else f.read(count)


def blocks(path):
    """[(map name, line number of its "@", [(line number, line)])], straight from the file so a
    finding can say where."""
    out, cur = [], None
    for i, raw in enumerate(open(path, encoding="latin-1"), 1):
        ln = raw.rstrip("\n").strip()
        if ln[:1] == "@":
            cur = (ln[1:].strip(), i, [])
            out.append(cur)
        elif cur is not None and ln and ln[0] != "#":
            cur[2].append((i, ln))
    return out


def scan(name, lines, E):
    """Check each line's shape and note where everything is. -> {what: line number}, or None when
    a line is one the game would not read. E(line number, message) records an error."""
    at, ok = {}, True
    under = None                # what indented lines belong to: ("warp" | "lock" | "sign", cell), ("npc", i)
    inpc, nrow, nteam, post, nwild, who = -1, 0, 0, False, 0, ""
    for n, ln in lines:
        if ln[:1] == "|":
            at["row", nrow] = n
            nrow += 1
            under = None
            continue
        k, _, v = ln.partition(" ")
        a = v.split()
        if k not in USAGE:
            E(n, "not a map line: %r" % ln)
            ok = False
            continue
        use, lo, hi, ints = USAGE[k]
        if not lo <= len(a) <= hi:
            E(n, "%s needs: %s" % (k, use) if use else "%s stands alone on its line" % k)
            ok = False
            continue
        bad = [a[i] for i in ints if not a[i].lstrip("-").isdigit()]
        if bad:
            E(n, "%r is not a whole number (%s %s)" % (bad[0], k, use))
            ok = False
            continue
        if k in TOP:
            under = None
        if k == "npc":
            inpc += 1
            nteam = 0
            under = ("npc", inpc)
            at[under] = n
            who = " ".join(a[5:])
        elif k in ("warp", "sign", "item", "lock", "gate", "lever"):
            p = (int(a[0]), int(a[1]))
            if (k, p) in at:
                E(n, "two %ss at %s (the other: line %d)" % (k, p, at[k, p]))
            at[k, p] = n
            under = (k, p) if k in ("warp", "sign", "lock") else None
        elif k == "wild":
            at["post" if post else "wild", nwild] = n
            nwild += 1
        elif k == "wildif":
            at["wildif"] = n
            post, nwild = True, 0
        elif k in TOP:
            if k == "terminal" and k in at:
                E(n, "two terminal lines (the other: line %d); a map has one list for its terminals" % at[k])
            if k == "flood" and k in at:
                E(n, "two flood lines (the other: line %d); a map floods on one condition" % at[k])
            at[k] = n
        elif under and under[0] == "warp" and k in ("needs", "says"):
            at[k, under[1]] = n
        elif under and under[0] == "lock" and k in ("needs", "says", "open"):
            at["lock", under[1], k] = n
        elif under and under[0] == "sign" and k == "note":
            at["signnote", under[1]] = n
        elif under and under[0] == "npc" and k not in ("needs", "says", "open"):
            if k in ("team", "critter"):        # (in the order the game reads them: first the
                at["team", inpc, nteam] = n     # team, then who comes back after a "back" line)
                nteam += 1
            elif k == "at":                     # (one line for each hour)
                if ("npc", inpc, k, a[0]) in at:
                    E(n, "two at lines for %s at hour %s (the other: line %d)" % (who, a[0], at["npc", inpc, k, a[0]]))
                at["npc", inpc, k, a[0]] = n
            else:
                if ("npc", inpc, k) in at:      # (the game would keep only the second)
                    E(n, "two %s lines for %s (the other: line %d)" % (k, who, at["npc", inpc, k]))
                at["npc", inpc, k] = n
        else:
            E(n, "%s belongs under %s" % (k, "a " + UNDER[k] if k in UNDER else "an npc"))
            ok = False
    return at if ok else None


def walkable(m, x, y):
    """Can someone stand there, sooner or later? A lock with a line counts: it can be opened, and so does a
    gate with one (solve() looks at the puzzle itself)."""
    r = m["rows"]
    return 0 <= y < len(r) and 0 <= x < len(r[0]) and (
        data.TILES.get(r[y][x], ("", False))[1] or (x, y) in m.get("locks", ()) or (x, y) in m.get("gates", ()))


def on_map(m, x, y):
    return 0 <= y < len(m["rows"]) and 0 <= x < len(m["rows"][0])


def steps(m, x, y):
    """The cells a step from (x, y) can end on: the four beside it, or the one beyond a ledge
    that drops that way."""
    for dx, dy in DIRV:
        p = (x + dx, y + dy)
        if on_map(m, *p) and LEDGES.get(m["rows"][p[1]][p[0]]) == (dx, dy):
            p = (p[0] + dx, p[1] + dy)
        yield p


def reach(m, starts):
    """Every cell you can walk to from the cells in starts. People are in the way; a thing on the
    ground is too, until you have reached it and picked it up, and so is a wild critter, until
    you have reached it and beaten it."""
    solid = {(n["x"], n["y"]) for n in m["npcs"] if not n.get("wild")}
    items = set(m["items"]) | {(n["x"], n["y"]) for n in m["npcs"] if n.get("wild")}
    seen = set(starts)
    while True:
        todo = list(seen)
        while todo:
            x, y = todo.pop()
            for p in steps(m, x, y):
                if p not in seen and walkable(m, *p) and p not in solid and p not in items:
                    seen.add(p)
                    todo.append(p)
        got = {p for p in items if near(seen, p)}
        if not got:
            return seen
        items -= got
        seen |= {p for p in got if walkable(m, *p)}


def shut_in(m, seen):
    """A trainer who sees the courier walks up and stays there, beaten: [(npc, cell, what that cuts off)]
    for each cell of a sight line where they would shut a road that is open while they keep their post."""
    out = []
    for n in m["npcs"]:
        if "team" not in n or n.get("wild") or n["face"] not in FACES:
            continue
        dx, dy = DIRV[FACES.index(n["face"])]
        for k in range(1, n.get("sight", 3)):
            c = (n["x"] + dx * k, n["y"] + dy * k)
            if not walkable(m, *c) or any((p["x"], p["y"]) == c for p in m["npcs"]):
                break
            you = (c[0] + dx, c[1] + dy)
            if you not in seen:
                continue
            there = dict(m, npcs=[dict(p, x=c[0], y=c[1]) if p is n else p for p in m["npcs"]])
            gone = reach(m, {you}) - reach(there, {you}) - {c}
            if gone:
                out.append((n, c, sorted(gone)[0]))
    return out


def stuck(m, seen):
    """The cells of seen from which no way out can be walked to: where a one-way ledge drops you
    with no road back. (A map with no way out at all is found elsewhere: nothing leads there.)"""
    out = {p for p in seen if p in m["warps"]}
    grew = bool(out)
    while grew:
        grew = False
        for p in seen - out:
            if any(q in out for q in steps(m, *p)):
                out.add(p)
                grew = True
    return seen - out if out else set()


def puzzle(m):
    return "levers" in m or "gates" in m or "i" in "".join(m["rows"])


def solve(m, start, on=(), fixed=None, again=(), edges=None):
    """Walk a puzzle map (levers, gates, ice, ledges) the way world.walk does, lever by lever. start: the cell, on:
    the flags of levers that are over already. fixed: cells that are in the way (everybody here, without it).
    again: where somebody who went out comes in again, with the levers as they were left. edges: a dict that gets
    {state: [the states one key before it]}.
    -> {state: (the state before, the key)} for every state (x, y, frozenset of flags) there is; the key at a
    lever is its direction and "a"."""
    rows, gates, levers, locks = m["rows"], m.get("gates", {}), m.get("levers", {}), m.get("locks", {})
    solid = {(n["x"], n["y"]) for n in m["npcs"]} if fixed is None else set(fixed)
    shut = {}

    def tile(x, y, s):
        if (x, y) in gates:
            if (x, y, s) not in shut:
                shut[x, y, s] = not all(any((a.lstrip("!") in s) != (a[:1] == "!") for a in t.split("|")) for t in gates[x, y].split())
            return "G" if shut[x, y, s] else "h"
        return "D" if (x, y) in locks else rows[y][x] if on_map(m, x, y) else "#"

    def free(x, y, s):
        return data.TILES[tile(x, y, s)][1] and (x, y) not in solid
    first = (start[0], start[1], frozenset(on))
    was, todo = {first: None}, [first]
    for x, y, s in todo:                        # (the list grows while it is walked: nearest first)
        if (x, y) in m["warps"]:
            for q in again:
                n = (q[0], q[1], s)
                if edges is not None:
                    edges.setdefault(n, []).append((x, y, s))
                if n not in was:
                    was[n] = ((x, y, s), "")
                    todo.append(n)
            continue
        for (dx, dy), d in zip(DIRV, FACES):
            a, b = x + dx, y + dy
            if (a, b) in levers:
                n, d = (x, y, s ^ frozenset(levers[a, b].split())), d + " a"
            else:
                if LEDGES.get(tile(a, b, s)) == (dx, dy):
                    a, b = a + dx, b + dy
                if not free(a, b, s):
                    continue
                while tile(a, b, s) == "i" and free(a + dx, b + dy, s) and (a + dx, b + dy) not in m["warps"]:
                    a, b = a + dx, b + dy
                n = (a, b, s)
            if edges is not None:
                edges.setdefault(n, []).append((x, y, s))
            if n not in was:
                was[n] = ((x, y, s), d)
                todo.append(n)
    return was


def solution(was, state):
    """The keys that lead to a state of solve()."""
    out = []
    while was[state]:
        state, d = was[state]
        out[:0] = d.split()
    return out


def near(seen, p, m=None):
    """Can you stand in seen and face p, or face it across one counter tile?"""
    for dx, dy in DIRV:
        if (p[0] + dx, p[1] + dy) in seen:
            return True
        if m is not None and on_map(m, p[0] + dx, p[1] + dy) and m["rows"][p[1] + dy][p[0] + dx] == "C" \
                and (p[0] + 2 * dx, p[1] + 2 * dy) in seen:
            return True
    return False


def atoms(cond):
    """The single tests of a condition: its words without "!" and split at "|"."""
    for t in cond.split():
        for a in t.lstrip("!").split("|"):
            if a:
                yield a


def lint(path=MAPS_TXT):
    """-> [("error" | "warn", "maps.txt:<line> (@<map>)", message)] in file order."""
    out = []
    book = os.path.basename(path)
    bl = blocks(path)
    raw = open(path, encoding="latin-1").read()
    ascii_ok = True
    for i, ln in enumerate(raw.split("\n"), 1):
        if any(ord(c) > 126 or (ord(c) < 32 and c != "\r") for c in ln):
            out.append(("error", "%s:%d" % (book, i), "not plain ASCII (the game reads the file byte by byte)"))
            ascii_ok = False
    if not bl:
        out.append(("error", book, "no maps in this file (a map opens with @ and its name)"))
        return out
    seen_names, maps = {}, {}
    names = [b[0] for b in bl]
    reader = Book("maps.txt")
    card = OneFile(path)
    for name, at0, lines in bl:
        def W(n, name=name):
            return "%s:%d (@%s)" % (book, n, name)

        def E(n, msg, W=W):
            out.append(("error", W(n), msg))
        if name in seen_names:
            E(at0, "@%s is there twice (the other: line %d)" % (name, seen_names[name]))
            continue
        seen_names[name] = at0
        if not name or "_" in name:
            E(at0, "a map's name can't hold _ (a line writes a space that way) or be empty")
        elif len(name) > NAME_MAX:
            E(at0, "a map's name over %d characters (%d)" % (NAME_MAX, len(name)))
        size = sum(len(ln) + 1 for _, ln in lines)
        if size > BLOCK_MAX:
            out.append(("warn", W(at0), "this map is %d bytes; the game reads a map in one piece, so keep it under %d"
                        % (size, BLOCK_MAX)))
        at = scan(name, lines, E)
        if at is None:
            continue
        try:
            m = world.parse_map([ln for _, ln in lines])
        except Exception as e:
            E(at0, str(e))
            continue
        if ascii_ok and names.count(name) == 1 and reader.block(card, name) != [ln for _, ln in lines]:
            reader.forget()
            if reader.block(card, name) != [ln for _, ln in lines]:
                E(at0, "the game reads this map differently from this check")
        maps[name] = (m, at, at0, W)
    try:
        import talk_check as tc                 # the condition and effect rules live there
    except Exception:                           # (it reads the game's own maps: broken ones stop it)
        tc = None
    trainers = {n["id"] for m, _, _, _ in maps.values() for n in m["npcs"] if "team" in n}
    set_flags = {n["flag"] for m, _, _, _ in maps.values() for n in m["npcs"] if n.get("flag")}
    set_flags |= {t[1:] for m, _, _, _ in maps.values() for n in m["npcs"]
                  for k in ("won", "lost", "caught") for t in n.get(k, "").split() if t[:1] == "+"}
    if tc:
        set_flags |= tc.effects_set()[0]
    lists = {b[0] for b in tc.blocks("talk.txt")} if tc else set()

    def cond(c, where):
        for a in atoms(c):
            name = min((a[:a.find(op)] for op in talk.OPS if a.find(op) > 0), key=len, default=a)
            if name[:5] in ("beat:", "tier."):          # this file's trainers, not the game's
                if name[5:] not in trainers:
                    out.append(("error", where, "%r: nobody with a team has the id %r" % (a, name[5:])))
                elif name != a and not a[len(name):].lstrip("<>=!").lstrip("-").isdigit():
                    out.append(("error", where, "%r: not a whole number after %s" % (a, name)))
            elif name != a or "." in a:
                if tc:
                    tc.check_word(a, where, out, (set_flags, ()))
            elif a in set_flags or (tc and (a in tc.BUILTIN_FLAGS or a.startswith(tc.BUILTIN_PRE))):
                pass
            elif a.startswith("past:"):
                if "echo:" + a[5:] not in set_flags:
                    out.append(("warn", where, "%r: nothing ever sets echo.%s, so New Game+ never has it" % (a, a[5:])))
            else:
                out.append(("warn", where, "flag %r is read but nothing ever sets it" % a))

    notes = {n[0] for n in data.NOTES}
    looks = set(art.LOOKS)
    ids = {}
    for name, (m, at, at0, W) in maps.items():
        def E(n, msg, W=W):
            out.append(("error", W(n), msg))

        def Wn(n, msg, W=W):
            out.append(("warn", W(n), msg))
        rows = m["rows"]
        w, h = len(rows[0]), len(rows)
        flat = True
        for y, r in enumerate(rows):
            if len(r) != w:
                E(at["row", y], "this row is %d tiles wide, the first row is %d" % (len(r), w))
                flat = False
            for ch in sorted(set(r)):
                if ch not in data.TILES:
                    E(at["row", y], "tile %r isn't in data.TILES" % ch)
                    flat = False
        if "border" in m and m["border"] not in data.TILES:
            E(at["border"], "tile %r isn't in data.TILES" % m["border"])
        kinds = set("".join(rows)) | ({m["border"]} if "border" in m else set())
        locks = m.get("locks", {})
        opened = {lk[6] for lk in locks.values()} - kinds
        if len(kinds | opened) > TILE_KINDS:
            E(at0, "%d kinds of tile%s; the game draws at most %d on one map"
              % (len(kinds | opened), " with what its locks open to" if opened else
                 " with the border" if "border" in m else "", TILE_KINDS))
        if "music" in m and m["music"] not in LOOPING:
            E(at["music"], "no music %r (%s)" % (m["music"], ", ".join(LOOPING)))
        if "terminal" in m:
            if "P" not in kinds:
                Wn(at["terminal"], "a list for a terminal, but no terminal tile (P) on this map")
            if tc and m["terminal"] not in lists:
                E(at["terminal"], "talk.txt has no list @%s" % m["terminal"])
        if "flood" in m:
            cond(m["flood"], W(at["flood"]))
            if "w" not in kinds:
                Wn(at["flood"], "a flood line but no low ground (w) on this map")
        if "gas" in m:
            cond(m["gas"], W(at["gas"]))
        if ("gas" in m) != ("g" in kinds):
            Wn(at.get("gas", at0), "bad air needs both: tiles (g) and a gas line saying while it holds")
        if "dry" in m and "indoor" in m:
            Wn(at["dry"], "water runs down in open desert (dry), not indoors")
        if "den" in m:
            for ch in m["den"][0]:
                if not data.TILES.get(ch, ("", False))[1]:
                    E(at["den"], "nobody can walk on the den tile %r" % ch)
            if len(m["den"][1]) > 12:
                Wn(at["den"], "words over 12 characters: %r" % m["den"][1])
        if not flat:
            continue                            # positions can't be trusted on a ragged map
        # ---- the ground itself: ledges, locks, dark floors
        for y, r in enumerate(rows):
            for x, ch in enumerate(r):
                if ch in LEDGES:
                    dx, dy = LEDGES[ch]
                    if not walkable(m, x - dx, y - dy):
                        Wn(at["row", y], "the ledge at %s is never hopped: nobody can stand at %s"
                           % ((x, y), (x - dx, y - dy)))
                    elif not walkable(m, x + dx, y + dy):
                        Wn(at["row", y], "the ledge at %s is never hopped: nobody can land at %s"
                           % ((x, y), (x + dx, y + dy)))
                elif ch == "L" and (x, y) not in locks:
                    Wn(at["row", y], "a lock tile (L) at %s with no lock line: it never opens" % ((x, y),))
            if ":" in r and ":" not in "".join(rows[:y]) and "lamp" not in set_flags:
                Wn(at["row", y], "dark floor (:) but nothing in the game gives the lamp (+lamp): nobody can walk here")
        # ---- wild critters
        for key, table in (("wild", m["wild"]), ("post", m.get("wild_post", []))):
            for i, (wt, sp, lv) in enumerate(table):
                n = at[key, i]
                if sp not in data.SPECIES:
                    E(n, "no critter %r (data.SPECIES)" % sp)
                if not 1 <= lv <= 100:
                    E(n, "level %d (1 to 100)" % lv)
            if table and sum(t[0] for t in table) != 100:
                E(at[key, 0], "wild weights add up to %d, not 100" % sum(t[0] for t in table))
        if "wild_if" in m:
            cond(m["wild_if"], W(at["wildif"]))
            if not m["wild_post"]:
                E(at["wildif"], "wildif with no wild lines after it")
        if not 0 <= m["rate"] <= 255:
            E(at["rate"], "rate %d (0 to 255: the chance per step, out of 256)" % m["rate"])
        elif m["rate"] and not m["wild"]:
            E(at["rate"], "rate %d but no wild lines" % m["rate"])
        elif m["rate"] and not set(m.get("den", ",")[0]) & kinds:
            Wn(at["rate"], "wild critters but no scrub (,) to meet them in" if "den" not in m else
               "wild critters but none of the tiles its den line names")
        elif m["wild"] and not m["rate"]:
            Wn(at["wild", 0], "wild lines but no rate, so nothing is ever met")
        # ---- what stands where
        taken = {}

        def place(p, what, n):
            if not on_map(m, *p):
                E(n, "%s at %s is off the map (%d x %d)" % (what, p, w, h))
                return False
            if p in taken:
                E(n, "two things at %s (the other: line %d)" % (p, taken[p]))
            taken[p] = n
            return True
        for p, wp in m["warps"].items():
            n = at["warp", p]
            if not on_map(m, *p):
                E(n, "the warp at %s is off the map (%d x %d)" % (p, w, h))
            elif not walkable(m, *p):
                E(n, "the warp at %s is on a tile nobody can step on (%s)" % (p, rows[p[1]][p[0]]))
            taken[p] = n
            if wp[3] not in FACES:
                E(n, "%r is not a facing (%s)" % (wp[3], ", ".join(FACES)))
            if len(wp) > 4:
                if ("needs", p) in at:
                    cond(wp[4], W(at["needs", p]))
                if ("says", p) not in at:
                    Wn(n, "a gate without says: a closed road shows only '...'")
                for ln in wp[5]:
                    if len(ln) > LINE:
                        Wn(at.get(("says", p), n), "line over %d characters (%d): %r" % (LINE, len(ln), ln))
                if ("needs", p) not in at:
                    Wn(n, "says without needs: this road is never closed")
            if wp[0] not in maps:
                if wp[0] not in seen_names:
                    E(n, "no map %r" % wp[0])
                continue
            d = maps[wp[0]][0]
            q = (wp[1], wp[2])
            if not on_map(d, *q):
                E(n, "%s is off %s (%d x %d)" % (q, wp[0], len(d["rows"][0]), len(d["rows"])))
            elif not walkable(d, *q):
                E(n, "the warp lands on a tile nobody can stand on: %s %s (%s)" % (wp[0], q, d["rows"][q[1]][q[0]]))
            elif d["rows"][q[1]][q[0]] == "L":
                E(n, "the warp lands on a lock: %s %s" % (wp[0], q))
            elif q in d["warps"]:
                E(n, "the warp lands on another warp: %s %s" % (wp[0], q))
            elif any((x["x"], x["y"]) == q and "if" not in x for x in d["npcs"]) or q in d["items"]:
                E(n, "the warp lands on someone or something: %s %s" % (wp[0], q))
            if not any(back[0] == name for back in d["warps"].values()):
                Wn(n, "nothing in %s leads back to %s" % (wp[0], name))
        for i, npc in enumerate(m["npcs"]):
            n = at["npc", i]
            p = (npc["x"], npc["y"])
            who = npc["name"]
            if npc["id"] in ids:
                E(n, "the id %r is used twice (the other: %s)" % (npc["id"], ids[npc["id"]]))
            ids[npc["id"]] = W(n).split(" ")[0]
            if npc["face"] not in FACES:
                E(n, "%r is not a facing (%s)" % (npc["face"], ", ".join(FACES)))
            if npc["look"] not in looks:
                E(n, "no look %r (art.LOOKS: %s)" % (npc["look"], ", ".join(sorted(looks))))
            if len(who) > LINE - 2:
                Wn(n, "a name over %d characters leaves no room for what they say" % (LINE - 2))
            if on_map(m, *p) and not walkable(m, *p):
                E(n, "%s stands on a tile nobody can stand on (%s)" % (who, rows[p[1]][p[0]]))
            elif "if" in npc:                   # someone who is only sometimes there shares a cell
                if not on_map(m, *p):
                    E(n, "%s at %s is off the map (%d x %d)" % (who, p, w, h))
            else:
                place(p, who, n)
            if "role" in npc and npc["role"] not in ROLES:
                E(at["npc", i, "role"], "no role %r (%s)" % (npc["role"], ", ".join(ROLES)))
            if "if" in npc:
                cond(npc["if"], W(at["npc", i, "if"]))
            if "mark" in npc:
                cond(npc["mark"], W(at["npc", i, "mark"]))
            if "bark" in npc:
                bn = at["npc", i, "bark"]
                for ln in npc["bark"]:
                    if len(ln) > LINE:
                        Wn(bn, "line over %d characters (%d): %r" % (LINE, len(ln), ln))
                if len(npc["bark"]) > 2:
                    Wn(bn, "a bark is one page (two lines); this one has %d" % len(npc["bark"]))
                if not any(isinstance(npc.get(k), str) for k in ("talk", "before")):
                    Wn(bn, "a bark without a tree: it is never said (it comes before talk @tree or before @tree)")
            if "note" in npc and npc["note"] not in notes:
                E(at["npc", i, "note"], "no field note %r (data.NOTES)" % npc["note"])
            for it in npc.get("stock", ()):
                if it not in data.ITEMS:
                    E(at["npc", i, "stock"], "no item %r (data.ITEMS)" % it)
            wild = npc.get("wild")              # a wild critter on its tile, not a person
            if "caught" in npc and not wild:
                Wn(at["npc", i, "caught"], "caught without a critter line: only a wild critter can be snared")
            for e in npc.get("at", ()):         # where they stand at one hour
                if e[0] not in (0, 1, 2, 3) or e[3] not in FACES:
                    E(at["npc", i], "%s: at %d ... %s: an hour is 0 to 3, then x, y and a facing" % (who, e[0], e[3]))
                elif not walkable(m, e[1], e[2]) or (e[1], e[2]) in m["warps"]:
                    E(at["npc", i], "%s can't stand at %d,%d at hour %d" % (who, e[1], e[2], e[0]))
            if ("roam" in npc or "at" in npc) and ("team" in npc or "role" in npc):
                E(at["npc", i], "%s has a post to keep: at and roam are for people who only talk" % who)
            if "team" not in npc:
                if "team2" in npc:
                    E(at["npc", i, "back"], "the lines after back say who comes back: %s needs a critter or "
                      "team line before it" % who)
                for k in TRAINER_ONLY:
                    if k in npc and not (k == "sight" and wild):
                        Wn(at["npc", i, k], "%s without a team: only a trainer uses it" % k)
                continue
            first = len(npc["team"])            # then the team they come back with ("back")
            for j, t in enumerate(npc["team"] + npc.get("team2", [])):
                tn = at["team", i, j]
                team = npc["team"] if j < first else npc["team2"]
                if t[0] not in data.SPECIES:
                    E(tn, "no critter %r (data.SPECIES)" % t[0])
                if not 1 <= t[1] <= 100:
                    E(tn, "level %d (1 to 100)" % t[1])
                for mv in (t[2] if len(t) > 2 else ()):
                    if mv not in data.MOVES:
                        E(tn, "no move %r (data.MOVES)" % mv)
                if len(t) > 2 and len(t[2]) > 4:
                    E(tn, "%d moves (a critter knows at most 4)" % len(t[2]))
                if (j if j < first else j - first) == 6:
                    E(tn, "a team of %d (at most 6)" % len(team))
                if wild and (j if j < first else j - first) == 1:
                    E(tn, "%s is a wild critter and fights alone: %d critter and team lines" % (who, len(team)))
            if "heals" in npc:
                it, cnt = npc["heals"]
                if it not in data.ITEMS:
                    E(at["npc", i, "heals"], "no item %r (data.ITEMS)" % it)
                elif data.ITEMS[it][1] != "heal":
                    E(at["npc", i, "heals"], "%r doesn't heal (a trainer can only use a healing item)" % it)
                elif wild:
                    Wn(at["npc", i, "heals"], "a wild critter uses no items")
            if npc.get("sight", 3) < 0 or npc.get("reward", 20) < 0:
                E(n, "sight and reward can't be less than 0")
            if wild and "reward" in npc:
                Wn(at["npc", i, "reward"], "a wild critter pays no prize: put caps+N in its won line")
            if "patrol" in npc and npc["face"] in FACES:
                dx, dy = DIRV[FACES.index(npc["face"])]
                for j in range(1, npc["patrol"] + 1):
                    p = (npc["x"] + dx * j, npc["y"] + dy * j)
                    if not walkable(m, *p) or p in m["warps"]:
                        E(at["npc", i, "patrol"], "%s can't walk %d cells %s from their post: %s is in the way"
                          % (who, npc["patrol"], npc["face"], p))
                        break
            for k in ("won", "lost", "caught"):
                for t in npc.get(k, "").split():
                    if t in talk.UI_FX or t.startswith(talk.UI_PRE):
                        E(at["npc", i, k], "%r can't follow a battle: only a conversation can do that" % t)
                    elif tc:
                        tc.check_fx(t, W(at["npc", i, k]), out, None)
            if "rule" in npc:
                if npc["rule"][0] not in battle.RULES:
                    E(at["npc", i, "rule"], "no rule %r (battle.RULES: %s)" % (npc["rule"][0], ", ".join(sorted(battle.RULES))))
                cond(npc["rule"][1], W(at["npc", i, "rule"]))
            if "back" in npc:                   # beaten, and back when you walk in while this holds
                cond(npc["back"], W(at["npc", i, "back"]))
        for p, lk in locks.items():
            n = at["lock", p]
            if not on_map(m, *p):
                E(n, "the lock at %s is off the map (%d x %d)" % (p, w, h))
                continue
            if rows[p[1]][p[0]] != "L":         # a hidden door: it looks like the wall it is in
                if data.TILES.get(rows[p[1]][p[0]], ("", True))[1]:
                    E(n, "the lock at %s is not on a lock tile (L) or a wall: %r is there" % (p, rows[p[1]][p[0]]))
                elif ("lock", p, "says") not in at:
                    Wn(n, "a hidden door without says: nobody is told that it opened")
            if p in taken and p not in m["warps"]:      # (a door can be both: locked, then a way out)
                E(n, "two things at %s (the other: line %d)" % (p, taken[p]))
            taken.setdefault(p, n)
            on = at.get(("lock", p, "open"), n)
            if lk[6] not in data.TILES:
                E(on, "tile %r isn't in data.TILES" % lk[6])
            elif not data.TILES[lk[6]][1]:
                E(on, "an open lock can't be %r (%s): nobody could walk through" % (lk[6], data.TILES[lk[6]][0]))
            if ("lock", p, "needs") in at:
                cond(lk[4], W(at["lock", p, "needs"]))
            for ln in lk[5]:
                if len(ln) > LINE:
                    Wn(at.get(("lock", p, "says"), n), "line over %d characters (%d): %r" % (LINE, len(ln), ln))
        turned = {f for v in m.get("levers", {}).values() for f in v.split()}
        for p, v in m.get("levers", {}).items():
            n = at["lever", p]
            if place(p, "the lever", n) and rows[p[1]][p[0]] != "I":
                E(n, "the lever at %s is not on a lever tile (I): %r is there" % (p, rows[p[1]][p[0]]))
            for f in v.split():
                if f[:3] != "sw:":
                    E(n, "a lever's flags begin with sw: (%r)" % f)
        for p, c in m.get("gates", {}).items():
            n = at["gate", p]
            if place(p, "the gate", n) and rows[p[1]][p[0]] not in "Gh":
                E(n, "the gate at %s is not on a gate tile (G or h): %r is there" % (p, rows[p[1]][p[0]]))
            for a in atoms(c):
                if a not in turned:
                    E(n, "the gate at %s asks for %r, and no lever on this map turns it over" % (p, a))
        for y, r in enumerate(rows):
            for x, ch in enumerate(r):
                if (ch == "I" and (x, y) not in m.get("levers", ())) or (ch == "G" and (x, y) not in m.get("gates", ())):
                    E(at["row", y], "a %s tile at %s without its line" % (data.TILES[ch][0], (x, y)))
        for p, lines_ in m["signs"].items():
            n = at["sign", p]
            if place(p, "the sign", n) and walkable(m, *p):
                Wn(n, "a sign on a tile you can walk on (%s): you would stand on it" % rows[p[1]][p[0]])
            for ln in lines_:
                if len(ln) > LINE:
                    Wn(n, "line over %d characters (%d): %r" % (LINE, len(ln), ln))
        for p, nid in m.get("notes", {}).items():
            if nid not in notes:
                E(at["signnote", p], "no field note %r (data.NOTES)" % nid)
        for p, it in m["items"].items():
            n = at["item", p]
            if it.startswith("note:"):
                if it[5:] not in notes:
                    E(n, "no field note %r (data.NOTES)" % it[5:])
            elif it not in data.ITEMS:
                E(n, "no item %r (data.ITEMS)" % it)
            if place(p, "the " + it, n) and not walkable(m, *p):
                E(n, "the %s lies on a tile nobody can stand on (%s)" % (it, rows[p[1]][p[0]]))
    # ---- the roads between the maps, and what can be reached on each
    start = data.START[0]
    if start not in maps:
        if start not in seen_names:
            out.append(("error", book, "the game starts in %r (data.START), which isn't a map here" % start))
        return out
    m = maps[start][0]
    if not walkable(m, data.START[1], data.START[2]):
        out.append(("error", maps[start][3](maps[start][2]), "the game starts at %s, where nobody can stand"
                    % (data.START[1:3],)))
    ways = {name: set() for name in maps}       # map -> the cells you can arrive on
    ways[start].add(tuple(data.START[1:3]))
    for name, (m, at, at0, W) in maps.items():
        for wp in m["warps"].values():
            if wp[0] in maps and on_map(maps[wp[0]][0], wp[1], wp[2]):
                ways[wp[0]].add((wp[1], wp[2]))
    linked, todo = {start}, [start]
    while todo:
        for wp in maps[todo.pop()][0]["warps"].values():
            if wp[0] in maps and wp[0] not in linked:
                linked.add(wp[0])
                todo.append(wp[0])
    for name, (m, at, at0, W) in maps.items():
        if any(len(r) != len(m["rows"][0]) or any(ch not in data.TILES for ch in r) for r in m["rows"]):
            continue
        if not ways[name]:
            out.append(("error", W(at0), "nothing leads to %s" % name))
            continue
        if name not in linked:
            out.append(("error", W(at0), "no road from %s reaches %s" % (start, name)))
        for p in sorted(ways[name], key=lambda q: (q[1], q[0])):
            if m["rows"][p[1]][p[0]] == ":":    # (the game lets someone in the dark walk on: no trap)
                out.append(("error", W(at["row", p[1]]), "a way in lands on dark floor at %s: whoever walks in "
                            "there is in the dark without the lamp" % (p,)))
        seen = reach(m, ways[name])
        for n, c, gone in shut_in(m, seen):
            out.append(("error", W(at["npc", m["npcs"].index(n)]), "%s, walking up to the courier, can end up at %s and "
                        "shut off %s" % (n["name"], c, gone)))
        things = [("the way out at", p, at["warp", p]) for p in m["warps"] if p not in seen]
        things += [(n["name"], (n["x"], n["y"]), at["npc", i]) for i, n in enumerate(m["npcs"])
                   if not near(seen, (n["x"], n["y"]), m)]
        things += [("the sign at", p, at["sign", p]) for p in m["signs"] if on_map(m, *p) and not near(seen, p, m)]
        things += [("the " + it, p, at["item", p]) for p, it in m["items"].items() if not near(seen, p, m)]
        things += [("the terminal at" if ch == "P" else "the rest spot at", (x, y), at["row", y])
                   for y, r in enumerate(m["rows"]) for x, ch in enumerate(r) if ch in "Pz" and not near(seen, (x, y), m)]
        for what, p, n in things:
            out.append(("error", W(n), "%s %s can't be reached from any way in" % (what, p)))
        pit = stuck(m, seen)
        if pit:                                 # (one finding a map: the first cell names the place)
            p = min(pit, key=lambda q: (q[1], q[0]))
            out.append(("error", W(at["row", p[1]]), "no way out from %s: a ledge drops you there and nothing "
                        "leads back to a way out" % (p,)))
        if "gas" in m:                          # bad air may be the short way, never the only way
            foul = dict(m, rows=[r.replace("g", "#") for r in m["rows"]])
            cut = {p for p in seen if walkable(foul, *p)} - reach(foul, {p for p in ways[name] if walkable(foul, *p)})
            if cut:
                p = min(cut, key=lambda q: (q[1], q[0]))
                out.append(("error", W(at["row", p[1]]), "%s is cut off by bad air: nobody gets through it" % (p,)))
        if puzzle(m):
            # ---- a puzzle: can everything be had, and can nobody get stuck, whatever the levers say?
            edges = {}
            was = {}
            for p in ways[name]:
                was.update(solve(m, p, again=ways[name], edges=edges))
            got = {c[:2] for c in was}
            for what, p in [("the way out at", p) for p in m["warps"]] + [("the " + it, p) for p, it in m["items"].items()] \
                    + [(n["name"], (n["x"], n["y"])) for n in m["npcs"]] + [("the lever at", p) for p in m.get("levers", ())]:
                if p not in got and not near(got, p, m):
                    out.append(("error", W(at0), "%s %s is out of reach: the puzzle can't be solved" % (what, p)))
            ok = {c for c in was if c[:2] in m["warps"]}
            todo = list(ok)
            while todo:                         # (backwards, from the ways out)
                for c in edges.get(todo.pop(), ()):
                    if c not in ok:
                        ok.add(c)
                        todo.append(c)
            pit = min((c for c in was if c not in ok), default=None, key=lambda c: (c[1], c[0], sorted(c[2])))
            if pit:
                out.append(("error", W(at0), "stuck at %s with the levers %s" % (pit[:2], sorted(pit[2]) or "as they were")))
        if "flood" not in m:
            continue
        # ---- the same map under water: low ground may be the short way, never the only way
        wet = dict(m, rows=[r.replace("w", "~") for r in m["rows"]])
        for p in sorted(ways[name], key=lambda q: (q[1], q[0])):
            if m["rows"][p[1]][p[0]] == "w":
                out.append(("error", W(at["row", p[1]]), "a way in lands on low ground at %s: the flood never "
                            "comes for whoever walks in there (the game won't put you in the water)" % (p,)))
        for i, n in enumerate(m["npcs"]):
            if on_map(m, n["x"], n["y"]) and m["rows"][n["y"]][n["x"]] == "w":
                out.append(("warn", W(at["npc", i]), "%s stands on low ground: in the water when it floods"
                            % n["name"]))
        dry = reach(wet, {p for p in ways[name] if walkable(wet, *p)})
        cut = {p for p in seen if walkable(wet, *p)} - dry
        if cut:
            p = min(cut, key=lambda q: (q[1], q[0]))
            out.append(("error", W(at["row", p[1]]), "in a flood %s is cut off: low ground is the only way there, "
                        "and a save made there would load onto an island" % (p,)))
        pit = stuck(wet, dry)
        if pit:
            p = min(pit, key=lambda q: (q[1], q[0]))
            out.append(("error", W(at["row", p[1]]), "in a flood there is no way out from %s" % (p,)))
    out.sort(key=lambda f: int(f[1].split(":")[1].split(" ")[0]) if ":" in f[1] else 0)
    return out


# ---------------------------------------------------------------- list and show
def read_maps(path):
    """{name: map dict} for the maps that parse (list and show work on a file with mistakes)."""
    out = {}
    for name, _, lines in blocks(path):
        try:
            out.setdefault(name, world.parse_map([ln for _, ln in lines]))
        except Exception:
            pass
    return out


def listing(path=MAPS_TXT):
    L = []
    for name, m in read_maps(path).items():
        kinds = set("".join(m["rows"])) | ({m["border"]} if "border" in m else set())
        tr = [n for n in m["npcs"] if "team" in n]
        lv = [t[2] for t in m["wild"] + m.get("wild_post", [])]
        out = sorted({wp[0] + (" (gated)" if len(wp) > 4 else "") for wp in m["warps"].values()})
        L.append("%-22s %2dx%-2d  tiles %2d  people %2d  trainers %d%s  wild %s  to: %s" % (
            name, len(m["rows"][0]), len(m["rows"]), len(kinds), len(m["npcs"]), len(tr),
            " (top Lv%d)" % max(t[1] for n in tr for t in n["team"]) if tr else "",
            "Lv%d-%d" % (min(lv), max(lv)) if lv else "none", ", ".join(out) or "nowhere"))
    return "\n".join(L)


def show(name, path=MAPS_TXT):
    """One map drawn in text: ways out as 1-9, people as a-z, things on the ground as *."""
    m = read_maps(path).get(name)
    if m is None:
        return None
    g = [list(r) for r in m["rows"]]
    L, key = [], []

    def put(p, ch):
        if 0 <= p[1] < len(g) and 0 <= p[0] < len(g[p[1]]):
            g[p[1]][p[0]] = ch
    for i, (p, wp) in enumerate(m["warps"].items()):
        ch = "123456789"[i] if i < 9 else "+"
        put(p, ch)
        key.append("%s  %s to %s %s, facing %s%s" % (ch, p, wp[0], (wp[1], wp[2]), wp[3],
                                                        ", needs " + wp[4] if len(wp) > 4 else ""))
    for i, n in enumerate(m["npcs"]):
        ch = "abcdefghijklmnopqrstuvwxyz"[i % 26]
        put((n["x"], n["y"]), ch)
        what = ("wild " if n.get("wild") else "team ") + ", ".join("%s %d" % t[:2] for t in n["team"]) \
            if "team" in n else n.get("role", "")
        if what and "back" in n:
            what += ", back when " + n["back"]
        key.append("%s  %s (%s) at %s%s%s" % (ch, n["name"], n["id"], (n["x"], n["y"]),
                                              ": " + what if what else "", ", if " + n["if"] if "if" in n else ""))
    for p, it in m["items"].items():
        put(p, "*")
        key.append("*  %s at %s" % (it, p))
    for p, lk in m.get("locks", {}).items():
        key.append("lock at %s%s: opens to %s" % (p, ", needs " + lk[4] if lk[4] else "", lk[6]))
    if "flood" in m:
        key.append("low ground (w) floods when: " + m["flood"])
    for p, lines in m["signs"].items():
        key.append("sign at %s: %s" % (p, " / ".join(lines)))
    w = len(g[0])
    L.append("%s  (%d x %d, music %s, border %s)" % (name, w, len(g), m.get("music", "town"), m.get("border", "none")))
    L.append("    " + "".join(str(x // 10) if x % 10 == 0 else " " for x in range(w)))
    L.append("    " + "".join(str(x % 10) for x in range(w)))
    for y, r in enumerate(g):
        L.append("%3d %s" % (y, "".join(r)))
    if m["wild"]:
        L.append("wild (rate %d/256): %s" % (m["rate"], ", ".join("%s Lv%d %d%%" % (sp, lv, wt) for wt, sp, lv in m["wild"])))
    if "wild_post" in m:
        L.append("once %s: %s" % (m["wild_if"], ", ".join("%s Lv%d %d%%" % (sp, lv, wt) for wt, sp, lv in m["wild_post"])))
    return "\n".join(L + key)


def painter_data():
    """What the painter holds of the game, as one line of JSON: every tile in the legend's order
    (name, walkable, its 16x16 picture as 256 shades), the four shades, and the limits this check
    holds a map to."""
    tiles = {ch: [name, int(walk), "".join(str(v) for row in art._gen_tile(ch) for v in row)]
             for ch, (name, walk) in data.TILES.items()}
    return json.dumps({"shades": ["#%02x%02x%02x" % s for s in art.SHADES], "kinds": TILE_KINDS,
                       "block": BLOCK_MAX, "name": NAME_MAX, "tiles": tiles},
                      separators=(",", ":")).replace("<", "\\u003c")     # (no "<" inside a script)


def write_painter(path=PAINTER):
    """Bring the painter's copy of the tiles up to date. -> whether the file had to change."""
    html = open(path).read()
    a = html.index(PAINTER_OPEN) + len(PAINTER_OPEN)
    b = html.index(PAINTER_CLOSE, a)
    if html[a:b] == painter_data():
        return False
    with open(path, "w") as f:
        f.write(html[:a] + painter_data() + html[b:])
    return True


def main(argv):
    if argv and argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    if argv == ["--painter"]:
        print("tools/map_painter.html: its tiles are %s" % (
            "brought up to date with the game" if write_painter() else "up to date"))
        return 0
    args, name = list(argv), None
    if "--show" in args:
        i = args.index("--show")
        name = args[i + 1] if i + 1 < len(args) else ""
        del args[i:i + 2]
    files = [a for a in args if not a.startswith("--")]
    if len(files) > 1 or any(a not in ("--list",) for a in args if a.startswith("--")):
        print("usage: map_check.py [maps file] [--list | --show \"Map Name\"], or map_check.py --painter")
        return 2
    path = files[0] if files else MAPS_TXT
    if not os.path.isfile(path):
        print("no file %r" % path)
        return 2
    if "--list" in args:
        print(listing(path))
        return 0
    if name is not None:
        s = show(name, path)
        if s is None:
            print("no map %r (try --list)" % name)
            return 2
        print(s)
        return 0
    found = lint(path)
    for lv, where, msg in found:
        print("%-5s %s: %s" % (lv, where, msg))
    ne = sum(1 for f in found if f[0] == "error")
    nw = len(found) - ne
    print("maps: %d maps, %d error%s, %d warning%s" % (len(blocks(path)), ne, "" if ne == 1 else "s",
                                                      nw, "" if nw == 1 else "s"))
    return 1 if ne else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
