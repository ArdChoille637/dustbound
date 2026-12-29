#!/usr/bin/env python3
"""Check, play and export Dustbound's dialogue (apps/dbound/talk.txt) and ending (ending.txt).

    python3 tools/talk_check.py                   lint every tree; exit 1 on an error
    python3 tools/talk_check.py --play pip       play a tree in the terminal (type a choice's number)
    python3 tools/talk_check.py --play vex_after --karma 5 --rep town=3 --choose 3
    python3 tools/talk_check.py --ending --flags vex_redeemed,wren_helped --karma 8
    python3 tools/talk_check.py --outline wren    a tree's map: nodes, conditions and where each goes
    python3 tools/talk_check.py --script > SCRIPT.md   all the game's writing in one Markdown file

State for --play and --ending: --flags a,b  --karma N  --caps N  --ng N  --lead LV
--rep faction=N,...  --items Stim=2,...  --counters lose=3,...  --past karma=5,...
--choose 1,3,... answers the choices in order instead of asking (1 = the first shown choice).
The format is in docs/WRITING.md.
"""
import argparse, os, re, sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
APPS = os.path.join(ROOT, "apps")
sys.path.insert(0, APPS)
from dbound import data, talk, world                # noqa: E402
from dbound.book import Book, FileCard              # noqa: E402
from dbound.ui import pages, LINE                   # noqa: E402
from dbound.world import World                      # noqa: E402
from dbound.mon import Mon                          # noqa: E402

CARD = FileCard(APPS)
world.mount(CARD)               # who says what: the people in apps/dbound/maps.txt
MAPS = world.all_maps()
BOOKS = {"talk.txt": Book("talk.txt"), "ending.txt": Book("ending.txt")}
LABEL_MAX = 36                  # a choice label: the menu is 320 px wide at 8 px per character
CHOICES_MAX = 4
NUMBERS = ("karma", "caps", "ng", "lead", "party", "dex", "notes")
PAST = ("karma", "dex", "notes", "t", "win", "lose", "caught", "trainer", "wild")
BUILTIN_FLAGS = ("starter", "boss", "end")          # the game sets these itself
BUILTIN_PRE = ("beat:", "own:", "seen:", "note:", "item:", "echo:starter:", "echo:released:",
               "past:starter:", "past:released:")
WAV = os.path.join(APPS, "dbound", "wav")


def path_of(book):
    return os.path.join(APPS, "dbound", book)


def blocks(book):
    """[(id, line number of the "@", [(line number, line)])] read straight from the file, so
    findings can say where (the game's reader drops comments and line numbers)."""
    out, cur = [], None
    for i, raw in enumerate(open(path_of(book), encoding="latin-1"), 1):
        ln = raw.rstrip("\n").strip()
        if ln[:1] == "@":
            cur = (ln[1:].strip(), i, [])
            out.append(cur)
        elif cur is not None and ln and ln[0] != "#":
            cur[2].append((i, ln))
    return out


def trees_used():
    """Tree id -> [(who, how)] for every tree maps.txt names."""
    used = {}
    for mname, m in MAPS.items():
        for n in m["npcs"]:
            for key in ("talk", "before", "after"):
                if isinstance(n.get(key), str):
                    used.setdefault(n[key], []).append((n, key))
    return used


def effects_set():
    """(flags any tree or the ending can set, counters they can count)."""
    flags, counters = set(), set()
    for book in BOOKS:
        for _, _, lines in blocks(book):
            for _, ln in lines:
                body = ln[ln.find("]") + 1:].strip() if ln[:1] == "[" else ln
                if body[:1] != "!":
                    continue
                for t in body[1:].split():
                    if t[:1] == "+":
                        flags.add(t[1:])
                    elif t[:5] == "echo.":
                        flags.add("echo:" + t[5:])
                    elif t[:6] == "count.":
                        counters.add(t[6:])
    return flags, counters


def split_line(ln):
    cond = ""
    if ln[:1] == "[":
        j = ln.find("]")
        cond, ln = ln[1:j].strip(), ln[j + 1:].strip()
    return cond, ln


# ---------------------------------------------------------------- lint
def check_word(t, where, out, sets):
    if t[:1] == "!":
        t = t[1:]
    for a in t.split("|"):
        for op in talk.OPS:
            i = a.find(op)
            if i > 0:
                name, num = a[:i], a[i + len(op):]
                if not re.fullmatch(r"-?\d+", num):
                    out.append(("error", where, "%r: %r is not a whole number" % (a, num)))
                kind, _, key = name.partition(".")
                if name in NUMBERS:
                    pass
                elif kind == "rep" and key not in {k for k, _ in data.FACTIONS}:
                    out.append(("error", where, "%r: no faction %r (data.FACTIONS)" % (a, key)))
                elif kind == "has" and key.replace("_", " ") not in data.ITEMS:
                    out.append(("error", where, "%r: no item %r" % (a, key)))
                elif kind == "past" and key not in PAST:
                    out.append(("error", where, "%r: New Game+ keeps only %s" % (a, ", ".join(PAST))))
                elif kind == "n":
                    pass                    # any counter (0 until counted)
                elif kind == "tier" and key not in {n["id"] for m in MAPS.values() for n in m["npcs"] if "team" in n}:
                    out.append(("error", where, "%r: nobody with a team has the id %r" % (a, key)))
                elif kind not in ("rep", "has", "past", "tier"):
                    out.append(("error", where, "%r: unknown number %r" % (a, name)))
                break
        else:
            if "." in a:
                check_word(a + ">0", where, out, sets)
            else:
                flag_read(a, where, out, sets)


def flag_read(f, where, out, sets):
    flags = sets[0]
    if f in flags or f in BUILTIN_FLAGS or f.startswith(BUILTIN_PRE):
        return
    if f.startswith("past:") and ("echo:" + f[5:]) in flags:
        return
    if f.startswith("past:"):
        out.append(("warn", where, "%r: no tree ever sets echo.%s, so New Game+ never has it" % (f, f[5:])))
    else:
        out.append(("warn", where, "flag %r is read but no tree ever sets it" % f))


def check_fx(t, where, out, tid):
    ok_ui = t in talk.UI_FX
    if ok_ui:
        if t == "fight" and not any(k == "before" for _, k in trees_used().get(tid, ())):
            out.append(("warn", where, "fight in a tree no trainer starts with (\"before\")"))
        return
    if t[:1] in "+-" and len(t) > 1:
        return
    m = re.fullmatch(r"(karma|caps)([+-]\d+)", t) or re.fullmatch(r"rep\.(\w+)([+-]\d+)", t)
    if m:
        if t[:4] == "rep." and m.group(1) not in {k for k, _ in data.FACTIONS}:
            out.append(("error", where, "%r: no faction %r" % (t, m.group(1))))
        return
    kind, _, key = t.partition(".")
    if kind in ("give", "take"):
        if key.replace("_", " ") not in data.ITEMS:
            out.append(("error", where, "%r: no item %r" % (t, key)))
    elif kind == "note":
        if key not in {n[0] for n in data.NOTES}:
            out.append(("error", where, "%r: no field note %r" % (t, key)))
    elif kind in ("sfx", "jingle"):
        if not os.path.exists(os.path.join(WAV, key + ".wav")):
            out.append(("error", where, "%r: no sound %s.wav" % (t, key)))
    elif kind in ("count", "echo", "title") and (key or kind == "title"):
        pass
    else:
        out.append(("error", where, "unknown effect %r" % t))


def lint_block(book, tid, at, lines, out, sets):
    def W(n):
        return "%s:%d (@%s)" % (book, n, tid)
    try:
        nodes, first = talk.parse([ln for _, ln in lines])
    except ValueError as e:
        out.append(("error", W(at), str(e)))
        return
    # line by line: conditions, effects, text, choices
    node, seen_choice, nchoice = None, False, {}
    for n, ln in lines:
        cond, body = split_line(ln)
        for t in cond.split():
            check_word(t, W(n), out, sets)
        if ln[:1] == "[" and not body:
            out.append(("error", W(n), "a condition with nothing after it"))
        if body[:1] == "=":
            node, seen_choice = body[1:].strip(), False
            continue
        if any(ord(c) > 126 or (ord(c) < 32) for c in ln):
            out.append(("error", W(n), "not plain ASCII (the game reads the file byte by byte)"))
        if body[:1] == "!":
            for t in body[1:].split():
                check_fx(t, W(n), out, tid)
        elif body[:1] == ">":
            seen_choice = True
            nchoice[node] = nchoice.get(node, 0) + 1
            b = body[1:].strip()
            if b[:1] == "[":
                for t in b[1:b.find("]")].split():
                    check_word(t, W(n), out, sets)
                b = b[b.find("]") + 1:].strip()
            if b[:1] == "{":
                for t in b[1:b.find("}")].split():
                    check_word(t, W(n), out, sets)
                b = b[b.find("}") + 1:]
            label = b.rsplit("->", 1)[0].strip()
            if len(label) > LABEL_MAX:
                out.append(("error", W(n), "choice label over %d characters (%d): %r" % (LABEL_MAX, len(label), label)))
            if not label:
                out.append(("error", W(n), "a choice with no label"))
        elif seen_choice:
            out.append(("error", W(n), "a line after the choices: choices must end their node"))
        elif body[:2] != "->":
            for word in body.split():
                if len(word) > LINE:
                    out.append(("warn", W(n), "word over %d characters is cut mid-word: %r" % (LINE, word)))
    for name, c in nchoice.items():
        if c > CHOICES_MAX:
            out.append(("error", W(at), "node =%s has %d choices (at most %d fit)" % (name, c, CHOICES_MAX)))
    # links and reachability
    reach, todo = set(), [first]
    while todo:
        k = todo.pop()
        if k in reach:
            continue
        reach.add(k)
        for op in nodes[k]:
            for tgt in ((op[2],) if op[0] == "g" else (op[3], op[5]) if op[0] == "c" else ()):
                if not tgt:
                    continue
                if tgt not in nodes:
                    out.append(("error", W(at), "=%s goes to =%s, which doesn't exist" % (k, tgt)))
                else:
                    todo.append(tgt)
    for k in nodes:
        if k not in reach:
            out.append(("warn", W(at), "node =%s can never be reached" % k))


def lint():
    out = []
    sets = effects_set()
    have = {}
    for book in BOOKS:
        bl = blocks(book)
        ids = [b[0] for b in bl]
        for d in sorted({i for i in ids if ids.count(i) > 1}):
            out.append(("error", book, "@%s is defined twice" % d))
        for tid, at, lines in bl:
            have[tid] = book
            lint_block(book, tid, at, lines, out, sets)
            # the game's own reader must give back the same lines
            BOOKS[book].forget()
            got = BOOKS[book].block(CARD, tid)
            if got != [ln for _, ln in lines]:
                out.append(("error", "%s:%d" % (book, at), "@%s: the game reads this block differently" % tid))
    for tid, who in trees_used().items():
        if have.get(tid) != "talk.txt":
            for n, key in who:
                out.append(("error", "maps.txt", "%s's %r names tree @%s, which talk.txt doesn't have" % (n["name"], key, tid)))
    for tid, book in have.items():
        if book == "talk.txt" and tid not in trees_used():
            out.append(("warn", "talk.txt", "@%s isn't used by anyone in maps.txt" % tid))
    if have.get("ending") != "ending.txt":
        out.append(("error", "ending.txt", "there is no @ending"))
    else:
        txt = " ".join(ln for b in blocks("ending.txt") if b[0] == "ending" for _, ln in b[2])
        if "legacy" not in txt.split():
            out.append(("error", "ending.txt", "@ending never runs 'legacy', so NEW GAME+ never unlocks"))
    for n, key in ((n, k) for m in MAPS.values() for n in m["npcs"] for k in ("talk", "before", "after")):
        v = n.get(key)
        if isinstance(v, list):
            for ln in v:
                if len(ln) > LINE:
                    out.append(("warn", "maps.txt", "%s's %s line over %d characters: %r" % (n["name"], key, LINE, ln)))
    return out


# ---------------------------------------------------------------- play
def make_world(a):
    w = World(seed=5)
    lv = a.lead or 5
    w.give_starter(data.STARTERS[0])
    w.party[0] = Mon(data.STARTERS[0], lv, w.rnd)
    for f in filter(None, (a.flags or "").split(",")):
        w.flags.add(f.strip())
    w.karma = a.karma or 0
    if a.caps is not None:
        w.caps = a.caps
    w.ng = a.ng or 0

    def kv(s):
        return {k.strip().replace("_", " ") if s is a.items else k.strip(): int(v)
                for k, v in (p.split("=") for p in filter(None, (s or "").split(",")))}
    w.rep.update(kv(a.rep))
    w.bag.update(kv(a.items))
    w.stats.update(kv(a.counters))
    w.past.update(kv(a.past))
    return w


def play(book, tid, w, answers=None, out=print):
    BOOKS[book].forget()
    tk = talk.load(BOOKS[book], CARD, tid, w)
    if tk is None:
        out("no tree @%s in %s" % (tid, book))
        return 1
    answers = list(answers or [])
    while True:
        ev = tk.step()
        if ev[0] == "say":
            for pg in [p for ln in ev[1] for p in pages(ln)]:      # a page per line, as in the game
                out("  | " + "\n  | ".join(pg))
                out("  |")
        elif ev[0] == "fx":
            out("  * " + ev[1])
        elif ev[0] == "choose":
            for i, lab in enumerate(ev[1], 1):
                out("  %d) %s" % (i, lab))
            if answers:
                i = answers.pop(0)
                out("  > %d" % i)
            else:
                try:
                    i = int(input("  > "))
                except (ValueError, EOFError):
                    i = 1
            tk.pick(max(1, min(i, len(ev[1]))) - 1)
        else:
            out("  (end)")
            break
    out("karma %+d  rep %s  caps %d  flags set: %s" % (w.karma, w.rep, w.caps, ", ".join(sorted(
        f for f in w.flags if not f.startswith(("own:", "seen:", "echo:starter:"))
        and f != "starter")) or "none"))
    return 0


def outline(book, tid):
    bl = {b[0]: b for b in blocks(book)}
    if tid not in bl:
        print("no tree @%s" % tid)
        return 1
    nodes, first = talk.parse([ln for _, ln in bl[tid][2]])
    print("@%s  (starts at =%s)" % (tid, first))
    for k, ops in nodes.items():
        print("\n=%s" % k)
        for op in ops:
            c = "[%s] " % op[1] if op[1] else ""
            if op[0] == "t":
                print("   %s\"%s\"" % (c, op[2][:60] + ("..." if len(op[2]) > 60 else "")))
            elif op[0] == "x":
                print("   %s! %s" % (c, " ".join(op[2])))
            elif op[0] == "g":
                print("   %s-> =%s" % (c, op[2]))
            else:
                chk = " {%s}" % op[4] if op[4] else ""
                print("   %s>%s %s  -> =%s%s" % (c, chk, op[2], op[3], " | else =%s" % op[5] if op[5] else ""))
    return 0


# ---------------------------------------------------------------- the whole script
def script():
    """Every piece of the game's writing, for writers and reviewers (Markdown)."""
    L = ["# Dustbound: all the game's writing", "",
         "Generated by `tools/talk_check.py --script`. Edit the sources it names, not this file.", ""]
    L += ["## Dialogue trees (apps/dbound/talk.txt)", ""]
    used = trees_used()
    for tid, at, lines in blocks("talk.txt"):
        who = ", ".join("%s (%s)" % (n["name"], k) for n, k in used.get(tid, ())) or "nobody yet"
        L += ["### @%s  - %s" % (tid, who), "", "```"] + [ln for _, ln in lines] + ["```", ""]
    L += ["## The ending (apps/dbound/ending.txt)", "", "```"]
    L += [ln for b in blocks("ending.txt") for _, ln in b[2]] + ["```", ""]
    L += ["## People with fixed lines (apps/dbound/maps.txt)", ""]
    for mname, m in MAPS.items():
        for n in m["npcs"]:
            for key in ("talk", "before", "after"):
                if isinstance(n.get(key), list):
                    L.append("- **%s** (%s, %s): %s" % (n["name"], mname, key, " / ".join(n[key])))
    L += ["", "## Signs (maps.txt)", ""]
    for mname, m in MAPS.items():
        for xy, s in m["signs"].items():
            L.append("- %s %s: %s" % (mname, xy, " / ".join(s)))
    L += ["", "## Critter log entries (data.py, SPECIES)", ""]
    for sp in data.DEX:
        L.append("- **%s**: %s" % (sp, data.SPECIES[sp][5]))
    L += ["", "## Items (data.py, ITEMS)", ""]
    for it, v in data.ITEMS.items():
        L.append("- **%s**: %s" % (it, v[3]))
    L += ["", "## Field Notes (apps/dbound/notes.txt; sources in tools/note_sources.py)", ""]
    for ln in open(os.path.join(APPS, "dbound", "notes.txt")):
        nid, *rest = ln.strip().split("|")
        L.append("- **%s**: %s" % (nid, " / ".join(rest)))
    L += ["", "## Code strings", "",
          "Doc, the starter pick, the shop, the title intro and battle messages are in "
          "`apps/dbound/app.py`, `menus.py`, `fight.py` and `battle.py`. `tools/rename.py --list` "
          "shows every name."]
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--play", metavar="TREE")
    ap.add_argument("--ending", action="store_true")
    ap.add_argument("--outline", metavar="TREE")
    ap.add_argument("--script", action="store_true")
    ap.add_argument("--flags")
    ap.add_argument("--karma", type=int)
    ap.add_argument("--caps", type=int)
    ap.add_argument("--ng", type=int)
    ap.add_argument("--lead", type=int)
    ap.add_argument("--rep")
    ap.add_argument("--items")
    ap.add_argument("--counters")
    ap.add_argument("--past")
    ap.add_argument("--choose", help="answers, e.g. 1,3")
    a = ap.parse_args()
    answers = [int(x) for x in a.choose.split(",")] if a.choose else None
    if a.play:
        book = "ending.txt" if a.play == "ending" else "talk.txt"
        return play(book, a.play, make_world(a), answers)
    if a.ending:
        return play("ending.txt", "ending", make_world(a), answers)
    if a.outline:
        return outline("ending.txt" if a.outline == "ending" else "talk.txt", a.outline)
    if a.script:
        sys.stdout.write(script())
        return 0
    found = lint()
    for lv, where, msg in found:
        print("%-5s %s: %s" % (lv, where, msg))
    errs = sum(1 for f in found if f[0] == "error")
    n = sum(len(blocks(b)) for b in BOOKS)
    print("dialogue: %d trees, %d errors, %d warnings" % (n, errs, len(found) - errs))
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
