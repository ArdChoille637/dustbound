#!/usr/bin/env python3
"""Rename anything in Dustbound everywhere at once: a critter, move, item, map, person, faction,
karma title or any other name. Every name in the game is a placeholder, so this is how the real
ones go in.

    python3 tools/rename.py --list                     every name, by kind
    python3 tools/rename.py Glowrat Dimmouse           show what would change (nothing is written)
    python3 tools/rename.py Glowrat Dimmouse --apply   change it
    python3 tools/rename.py "Dry Wells" "Saltpan" --apply --docs     also README.md and docs/

It replaces the whole word only (Claw never touches Clawmaw), case sensitive, in the game code and
text (apps/), the tests and the tools; with --docs, in README.md and docs/ too. Saved games are
never edited: a critter, move, item or map rename adds OLD -> NEW to data.ALIASES, and the game
maps old names when it loads a save, so every save (and tests/fixtures/) keeps loading. An item
written with underscores in dialogue effects (give.Super_Stim) is renamed too.

After --apply, run tools/check.sh: lines longer than 24 characters and dialogue problems show up
there. Lowercase ids (trainer "id", dialogue tree names) are code, not names, and stay as they are.
"""
import os, re, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "apps"))
from dbound import data, art, world                 # noqa: E402
from dbound.book import FileCard                    # noqa: E402

world.mount(FileCard())         # map and people names come from apps/dbound/maps.txt
MAPS = world.all_maps()

DATA = os.path.join(ROOT, "apps", "dbound", "data.py")
SKIP_DIRS = {"fixtures", "sim", "shots", "__pycache__", "wav"}
TEXT_EXT = (".py", ".txt", ".md", ".html", ".sh")


def inventory():
    npcs = [(n["name"], n["id"], m) for m, mp in MAPS.items() for n in mp["npcs"]]
    return [
        ("critters (saved)", list(data.DEX)),
        ("moves (saved)", sorted(data.MOVES)),
        ("items (saved)", list(data.ITEMS)),
        ("maps (saved)", list(MAPS)),
        ("people", ["%s  (id %s, %s)" % n for n in npcs]),
        ("factions", ["%s  (key %s)" % (name, k) for k, name in data.FACTIONS]),
        ("karma titles", [t for _, t in data.KARMA_TITLES]),
        ("reputation words", [t for _, t in data.REP_WORDS]),
        ("critter types", list(data.TYPES)),
        ("field notes", ["%s  (id %s)" % (t, i) for i, t, _, _ in data.NOTES]),
        ("character looks", list(art.LOOKS)),
    ]


SAVED = lambda old: old in data.SPECIES or old in data.MOVES or old in data.ITEMS or old in MAPS  # noqa: E731


def known_names():
    out = set(data.SPECIES) | set(data.MOVES) | set(data.ITEMS) | set(MAPS) | set(data.TYPES)
    out |= {n["name"] for mp in MAPS.values() for n in mp["npcs"]}
    out |= {name for _, name in data.FACTIONS} | {t for _, t in data.KARMA_TITLES}
    return out


def files(docs):
    roots = [os.path.join(ROOT, d) for d in ("apps", "tests", "tools")]
    out = []
    for r in roots:
        for dp, dn, fn in os.walk(r):
            dn[:] = [d for d in dn if d not in SKIP_DIRS]
            out += [os.path.join(dp, f) for f in fn if f.endswith(TEXT_EXT) and f != "rename.py"]
    if docs:
        out.append(os.path.join(ROOT, "README.md"))
        for dp, dn, fn in os.walk(os.path.join(ROOT, "docs")):
            out += [os.path.join(dp, f) for f in fn if f.endswith(".md")]
    return sorted(out)


def aliases_span(s):
    """(start, end) of the ALIASES table in data.py, which must keep the old spellings."""
    i = s.find("ALIASES = {")
    return (i, s.find("}", i) + 1) if i >= 0 else (0, 0)


def rename_text(s, old, new, keep=(0, 0)):
    pats = [(re.compile(r"(?<![\w])%s(?![\w])" % re.escape(old)), new)]
    if " " in old:
        pats.append((re.compile(r"(?<![\w])%s(?![\w])" % re.escape(old.replace(" ", "_"))), new.replace(" ", "_")))
    n = 0
    head, mid, tail = s[:keep[0]], s[keep[0]:keep[1]], s[keep[1]:]
    for p, r in pats:
        head, a = p.subn(r, head)
        tail, b = p.subn(r, tail)
        n += a + b
    return head + mid + tail, n


def add_alias(s, old, new):
    """Record old -> new in data.ALIASES, and point older aliases of old at new."""
    i, j = aliases_span(s)
    body = s[i:j]
    body = re.sub(r'(:\s*)"%s"' % re.escape(old), r'\1"%s"' % new, body)
    line = '    "%s": "%s",\n' % (old, new)
    if line not in body:
        body = body[:-1] + line + "}"
    return s[:i] + body + s[j:]


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    if argv[0] == "--list":
        for kind, names in inventory():
            print("%s:" % kind)
            for n in names:
                print("   " + n)
        return 0
    args = [a for a in argv if not a.startswith("--")]
    if len(args) != 2:
        print("usage: rename.py OLD NEW [--apply] [--docs]")
        return 2
    old, new = args
    apply, docs = "--apply" in argv, "--docs" in argv
    if not new.strip() or new != new.strip() or any(c in new for c in '"\\|[]{}#@_\n') or not new.isascii():
        print("refused: %r isn't a usable name (plain ASCII, no quotes or | [ ] { } # @ _)" % new)
        return 2
    if new in known_names():
        print("refused: %r is already a name in the game" % new)
        return 2
    saved = SAVED(old)
    total, changes = 0, []
    for p in files(docs):
        s = open(p, encoding="utf-8").read()
        keep = aliases_span(s) if p == DATA else (0, 0)
        t, n = rename_text(s, old, new, keep)
        if n:
            total += n
            changes.append((p, n, t))
    if not total:
        print("%r isn't used anywhere%s" % (old, "" if docs else " (outside README and docs; try --docs)"))
        return 1
    for p, n, _ in changes:
        print("  %3d  %s" % (n, os.path.relpath(p, ROOT)))
    print("%d replacements in %d files%s" % (total, len(changes),
          "; saves keep loading through data.ALIASES" if saved else ""))
    if len(new) > len(old):
        print("note: %r is %d characters longer; tools/check.sh flags any text line that no longer fits" % (
            new, len(new) - len(old)))
    if not apply:
        print("(nothing written: add --apply)")
        return 0
    for p, _, t in changes:
        if p == DATA and saved:
            t = add_alias(t, old, new)
        with open(p, "w", encoding="utf-8") as f:
            f.write(t)
    if saved and DATA not in [c[0] for c in changes]:
        s = open(DATA).read()
        with open(DATA, "w") as f:
            f.write(add_alias(s, old, new))
    print("done. Now run tools/check.sh")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
