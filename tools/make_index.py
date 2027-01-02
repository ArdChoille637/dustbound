#!/usr/bin/env python3
"""Write apps/dbound/index.txt: where each block of the big books (maps, dialogue, portraits) starts.

The game reads it when it starts. Without it, or when a book was edited since, it has to read those
books from end to end first, which takes the PicoCalc over half a minute. Run this after every edit:

    python3 tools/make_index.py            write it
    python3 tools/make_index.py --check    only say whether it is up to date (exit code 1: it isn't)
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "apps"))
from dbound import book                                                             # noqa: E402

BOOKS = ("maps.txt", "talk.txt", "portraits.txt")       # the ones App.__init__ opens
FILE = os.path.join(ROOT, "apps", "dbound", "index.txt")


def index():
    st = book.FileCard()
    return "".join("%s %s\n" % (b, bytes(book.Book(b)._scan(st)).hex()) for b in BOOKS)


def main(args):
    new = index()
    try:
        with open(FILE) as f:
            old = f.read()
    except OSError:
        old = None
    if "--check" in args:
        print("index.txt is up to date" if old == new else "index.txt is old: run python3 tools/make_index.py")
        return int(old != new)
    if old != new:
        with open(FILE, "w", newline="\n") as f:
            f.write(new)
    print("index.txt: %d bytes%s" % (len(new), "" if old != new else ", as it was"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
