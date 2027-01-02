#!/usr/bin/env python3
"""Check, play and export Dustbound's dialogue (apps/dbound/talk.txt) and ending (ending.txt).

    python3 tools/talk_check.py                   lint every tree; exit 1 on an error
    python3 tools/talk_check.py --play pip       play a tree in the terminal (type a choice's number)
    python3 tools/talk_check.py --play inbox --flags beat:vex    what a list holds for that state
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
from dbound import art, data, talk, world           # noqa: E402
from dbound.book import Book, FileCard              # noqa: E402
from dbound.ui import pages, LINE                   # noqa: E402
from dbound.world import World                      # noqa: E402
from dbound.mon import Mon                          # noqa: E402

BOOKS = {"talk.txt": Book("talk.txt"), "ending.txt": Book("ending.txt")}
LABEL_MAX = 36                  # a choice label: the page is 320 px wide at 8 px per character
CHOICES_MAX = 4
WHO_MAX, ABOUT_MAX, ROW_MAX = 18, 27, 32    # a list entry: on the conversation page, and in its row
JOB_MAX = 24                    # a job's name: one line of the text box ("New job:" / its name)
JOB_FX = ("job", "done", "fail")            # job.<id> done.<id> fail.<id>, and the flags they set
NUMBERS = ("karma", "caps", "ng", "lead", "party", "dex", "notes", "sky", "hour", "kit")
PAST = ("karma", "dex", "notes", "t", "win", "lose", "caught", "trainer", "wild")
BUILTIN_FLAGS = ("starter", "boss", "end")          # the game sets these itself
BUILTIN_PRE = ("beat:", "passed:", "own:", "seen:", "note:", "item:", "echo:starter:", "echo:released:",
               "past:starter:", "past:released:", "r:", "com:")
NEEDS_SOMEONE = ("fight", "heal", "shop", "starter")    # effects only a person in front of you has
WAV = os.path.join(APPS, "dbound", "wav")
DIR = CARD = MAPS = None


def use(apps=APPS):
    """Check the text under this apps folder: the game's own, or a changed copy (the tests)."""
    global DIR, CARD, MAPS
    DIR = os.path.join(apps, "dbound")
    CARD = FileCard(apps)
    world.mount(CARD)           # who says what: the people in maps.txt
    MAPS = world.all_maps()
    for b in BOOKS.values():
        b.forget()


use()


def path_of(book):
    return os.path.join(DIR, book)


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


def lists():
    """The blocks of talk.txt that are lists, not trees: the dex's inbox and jobs, and every
    terminal's."""
    return {"inbox", "jobs"} | {m["terminal"] for m in MAPS.values() if "terminal" in m}


_jobs = {}              # (file, its time, its size) -> what jobs() read there


def jobs():
    """Job id -> (line number, who gave it, its name), from the @jobs list. (Every job:, done: and job. word
    asks for it, so it is kept until the file changes.)"""
    st = os.stat(path_of("talk.txt"))
    key = (path_of("talk.txt"), st.st_mtime_ns, st.st_size)
    if key in _jobs:
        return _jobs[key]
    _jobs.clear()
    out = _jobs[key] = {}
    for tid, _, lines in blocks("talk.txt"):
        if tid == "jobs":
            for n, ln in lines:
                f = list_entry(ln)[1]
                out[f[0]] = (n, f[1] if len(f) > 1 else "", f[2] if len(f) > 2 else "")
    return out


def list_entry(ln):
    """A list line -> (condition, [fields])."""
    cond, body = split_line(ln)
    return cond, [f.strip() for f in body.split("|")]


def trees_listed():
    """Tree id -> [the lists that open it]."""
    ls, out = lists(), {}
    for tid, _, lines in blocks("talk.txt"):
        if tid in ls:
            for _, ln in lines:
                out.setdefault(list_entry(ln)[1][0], []).append(tid)
    return out


def effect_words():
    """Every effect word any tree or the ending has, or a fight's own line in maps.txt (won,
    lost, caught)."""
    out = set()
    for book in BOOKS:
        for _, _, lines in blocks(book):
            for _, ln in lines:
                body = ln[ln.find("]") + 1:].strip() if ln[:1] == "[" else ln
                if body[:1] == "!":
                    out.update(body[1:].split())
    for m in MAPS.values():
        for n in m["npcs"]:
            for k in ("won", "lost", "caught"):
                out.update(n.get(k, "").split())
    return out


def talked_past():
    """Trainer id -> how a tree can settle them without a fight: one entry for every effect line
    that sets +beat:<id> itself (Sal's toll, Bo's wiring), holding the flags only that line sets
    ("echo:paid_sal"). Any of those in a save says the trainer was talked past, not beaten. An
    empty entry is a line that leaves no mark of its own."""
    lines = []
    for book in BOOKS:
        for _, _, body in blocks(book):
            for _, ln in body:
                ln = ln[ln.find("]") + 1:].strip() if ln[:1] == "[" else ln
                if ln[:1] == "!":
                    lines.append({t[1:] if t[:1] == "+" else "echo:" + t[5:] for t in ln[1:].split()
                                  if t[:1] == "+" or t[:5] == "echo."}
                                 | {k + t[5:] for t in ln[1:].split() if t[:5] == "pass." for k in ("beat:", "passed:")})
    out = {}
    for sets in lines:
        for f in sets:
            if f[:5] == "beat:":
                out.setdefault(f[5:], []).append(sorted(
                    g for g in sets if g[:5] != "beat:" and sum(g in other for other in lines) == 1))
    return out


def effects_set():
    """(flags any tree or the ending can set, counters they can count)."""
    flags, counters = set(), set()
    for t in effect_words():
        if t[:1] == "+":
            flags.add(t[1:])
        elif t[:5] == "echo.":
            flags.add("echo:" + t[5:])
        elif t[:6] == "count.":
            counters.add(t[6:])
        elif t.partition(".")[0] in JOB_FX:     # done.census: done:census, and job:census with it
            flags.update((t.replace(".", ":", 1), "job:" + t.partition(".")[2]))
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
    if f.partition(":")[0] in JOB_FX and f.partition(":")[2] not in jobs():
        out.append(("error", where, "%r: no job %r in the @jobs list" % (f, f.partition(":")[2])))
        return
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
        if t in NEEDS_SOMEONE and tid in trees_listed():
            out.append(("warn", where, "%s in a tree a list opens: nobody is there to do it" % t))
        elif t == "fight" and not any(k == "before" for _, k in trees_used().get(tid, ())):
            out.append(("warn", where, "fight in a tree no trainer starts with (\"before\")"))
        return
    if t[:1] in "+-" and len(t) > 1 or t in ("sick", "hurt"):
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
    elif kind == "pass":
        if key not in {n["id"] for m in MAPS.values() for n in m["npcs"] if "team" in n}:
            out.append(("error", where, "%r: nobody with a team has the id %r" % (t, key)))
    elif kind == "join":
        sp, _, lv = key.replace("_", " ").partition(":")
        if (sp != "kin" and sp not in data.SPECIES) or not lv.isdigit() or not 2 <= int(lv) <= 90:
            out.append(("error", where, "%r: join.<Species>:<level>" % t))
    elif kind in ("go", "wake"):
        a = key.replace("_", " ").split(":")
        m = MAPS.get(a[0])
        if m is None or len(a) != 4 or a[3] not in world.DIRS or not (a[1] + a[2]).isdigit() \
                or not world.standable(a[0], int(a[1]), int(a[2]), a[3]):
            out.append(("error", where, "%r: go.<Map>:<x>:<y>:<face> needs a cell to stand on" % t))
    elif kind == "commune":
        with open(os.path.join(APPS, "dbound", "commune.txt")) as f:
            if key not in [ln.split("|")[0].strip() for ln in f if "|" in ln and ln[:1] != "#"]:
                out.append(("error", where, "%r: no commune %r in commune.txt" % (t, key)))
    elif kind == "games":
        if not key.isdigit() or int(key) < 10:
            out.append(("error", where, "%r: games.<the most a bet may be, in caps>" % t))
    elif kind in JOB_FX:
        if key not in jobs():
            out.append(("error", where, "%r: no job %r in the @jobs list" % (t, key)))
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


def lint_list(tid, at, lines, out, sets, trees):
    """A list (the dex's inbox, a terminal's): every line names a tree, who it is from and what
    it is about, in the room the list's row and the conversation page have for them."""
    for n, ln in lines:
        where = "talk.txt:%d (@%s)" % (n, tid)
        if any(ord(c) > 126 or ord(c) < 32 for c in ln):
            out.append(("error", where, "not plain ASCII (the game reads the file byte by byte)"))
        cond, f = list_entry(ln)
        for t in cond.split():
            check_word(t, where, out, sets)
        if len(f) not in (3, 4) or not all(f[:3]):
            out.append(("error", where, "a list line is: [condition] tree | Who | About what | look"))
            continue
        tree, who, about = f[:3]
        if tree in lists():
            out.append(("error", where, "@%s lists @%s, which is a list itself" % (tid, tree)))
        elif tree not in trees:
            out.append(("error", where, "@%s lists @%s, which talk.txt doesn't have" % (tid, tree)))
        if len(who) > WHO_MAX:
            out.append(("error", where, "who is over %d characters (%d): %r" % (WHO_MAX, len(who), who)))
        if tid == "jobs":                   # (its row shows how the job stands, not who gave it)
            if len(about) > JOB_MAX:
                out.append(("error", where, "a job's name is over %d characters (%d): %r" % (JOB_MAX, len(about), about)))
        elif len(about) > ABOUT_MAX:
            out.append(("error", where, "about what is over %d characters (%d): %r" % (ABOUT_MAX, len(about), about)))
        elif len(who) <= WHO_MAX and len(who) + len(about) > ROW_MAX:
            out.append(("error", where, "%d characters of who and about what; a row of the list holds %d"
                        % (len(who) + len(about), ROW_MAX)))
        if len(f) == 4 and f[3] not in art.LOOKS:
            out.append(("error", where, "no look %r (art.LOOKS: %s)" % (f[3], ", ".join(sorted(art.LOOKS)))))
    if not lines:
        out.append(("warn", "talk.txt:%d (@%s)" % (at, tid), "an empty list"))


def lint():
    out = []
    sets = effects_set()
    have = {}
    for book in BOOKS:
        BOOKS[book].forget()                # (read the file as it is now, once)
        bl = blocks(book)
        ids = [b[0] for b in bl]
        for d in sorted({i for i in ids if ids.count(i) > 1}):
            out.append(("error", book, "@%s is defined twice" % d))
        for tid, at, lines in bl:
            have[tid] = book
            if book == "talk.txt" and tid in lists():
                lint_list(tid, at, lines, out, sets, set(ids))
            else:
                lint_block(book, tid, at, lines, out, sets)
            # the game's own reader must give back the same lines
            got = BOOKS[book].block(CARD, tid)
            if got != [ln for _, ln in lines]:
                out.append(("error", "%s:%d" % (book, at), "@%s: the game reads this block differently" % tid))
    for tid, who in trees_used().items():
        if have.get(tid) != "talk.txt":
            for n, key in who:
                out.append(("error", "maps.txt", "%s's %r names tree @%s, which talk.txt doesn't have" % (n["name"], key, tid)))
    listed = trees_listed()
    for tid, book in have.items():
        if book == "talk.txt" and tid[:5] != "again" and tid not in trees_used() and tid not in listed and tid not in lists():
            out.append(("warn", "talk.txt", "@%s isn't opened by anyone in maps.txt or by a list" % tid))
    for name, m in MAPS.items():
        if "terminal" in m and have.get(m["terminal"]) != "talk.txt":
            out.append(("error", "maps.txt", "%s's terminal names the list @%s, which talk.txt doesn't have"
                        % (name, m["terminal"])))
    words = effect_words()
    for j, (n, _, _) in sorted(jobs().items()):         # a job somebody gives out and can finish
        where = "talk.txt:%d (@jobs)" % n
        if "job." + j not in words:
            out.append(("warn", where, "no tree gives out the job %r (job.%s)" % (j, j)))
        if "done." + j not in words:
            out.append(("warn", where, "the job %r can never be finished (no tree has done.%s)" % (j, j)))
    if have.get("ending") != "ending.txt":
        out.append(("error", "ending.txt", "there is no @ending"))
    else:
        txt = " ".join(ln for b in blocks("ending.txt") if b[0] in ("ending", "ending2", "ending3") for _, ln in b[2])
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


def show_list(tid, w, out=print):
    """What a list holds for this state: each entry, and whether its condition lets it show.
    For @jobs: how each job stands."""
    bl = {b[0]: b for b in blocks("talk.txt")}
    out("@%s for this state:" % tid)
    for _, ln in bl[tid][2]:
        cond, f = list_entry(ln)
        on = talk.test(w, cond)
        how = "shows" if on else "hidden"
        if on and tid == "jobs":
            how = ("not taken", "open", "done", "failed")[talk.job_state(w, f[0])]
        out("  %-9s %-16s %s: %s%s" % (how, f[0], f[1] if len(f) > 1 else "?",
                                      f[2] if len(f) > 2 else "?", "" if on else "   [%s]" % cond))
    return 0


def play(book, tid, w, answers=None, out=print):
    if book == "talk.txt" and tid in lists() and tid in {b[0] for b in blocks(book)}:
        return show_list(tid, w, out)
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
    used, listed = trees_used(), trees_listed()
    terminals = {m["terminal"]: name for name, m in MAPS.items() if "terminal" in m}
    for tid, at, lines in blocks("talk.txt"):
        if tid in lists():
            who = "a list: " + ("the terminal in %s" % terminals[tid] if tid in terminals
                                else "JOBS on the dex" if tid == "jobs" else "MESSAGES on the dex")
        else:
            who = ", ".join(["%s (%s)" % (n["name"], k) for n, k in used.get(tid, ())]
                            + ["the list @%s" % x for x in listed.get(tid, ())]) or "nobody yet"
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
    L += ["", "## Critter log entries (apps/dbound/dex.txt)", ""]
    for sp in data.DEX:
        L.append("- **%s**: %s" % (sp, " ".join(Book("dex.txt").block(CARD, sp))))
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
        w = make_world(a)                       # (three trees, one after the other)
        return play("ending.txt", "ending", w, answers) or play("ending.txt", "ending2", w, answers) \
            or play("ending.txt", "ending3", w, answers)
    if a.outline:
        return outline("ending.txt" if a.outline == "ending" else "talk.txt", a.outline)
    if a.script:
        sys.stdout.write(script())
        return 0
    found = lint()
    for lv, where, msg in found:
        print("%-5s %s: %s" % (lv, where, msg))
    errs = sum(1 for f in found if f[0] == "error")
    ids = [b[0] for book in BOOKS for b in blocks(book)]
    nl = sum(1 for i in ids if i in lists())
    print("dialogue: %d trees, %d lists, %d errors, %d warnings" % (len(ids) - nl, nl, errs, len(found) - errs))
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
