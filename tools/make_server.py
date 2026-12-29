#!/usr/bin/env python3
"""Pack the pocket server for link battles (docs/LINK.md) so that it runs without this checkout.

    python3 tools/make_server.py [FOLDER]       # default: dist/

FOLDER then holds the same server twice:
  dustbound-server/     for a microcontroller board: copy what is inside to the board
  dustbound-server.py   for a phone or a computer, all in one file: python3 dustbound-server.py
Both carry the game's own rules (dbound/data.py, mon.py, battle.py), and their page for phone
browsers its critters and moves. Run this again after a change to those or to server/: a server and
a game from different versions may not agree about a critter.
"""
import base64
import io
import json
import os
import re
import shutil
import sys
import zipfile

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path[0:0] = [os.path.join(ROOT, "apps"), os.path.join(ROOT, "tools")]
import art_tool                                         # noqa: E402
from dbound import art, data                            # noqa: E402

FILES = [("server", "main.py"), ("server", "dustlink.py"), ("server", "page.html"),
         ("apps", "dbound/__init__.py"), ("apps", "dbound/data.py"), ("apps", "dbound/mon.py"),
         ("apps", "dbound/battle.py")]
ONE = '''# Dustbound's pocket server in one file, for a phone or a computer: python3 dustbound-server.py
# Made by tools/make_server.py. ZIP is server/ and the game's rules; they are unpacked into a
# temporary folder while the server runs.
import base64, io, sys, tempfile, zipfile

LEVEL = 20                  # everyone fights at this level; 0: critters as they are
ZIP = """
%s
"""

with tempfile.TemporaryDirectory() as d:
    zipfile.ZipFile(io.BytesIO(base64.b64decode(ZIP))).extractall(d)
    sys.path.insert(0, d)
    sys.dont_write_bytecode = True
    import dustlink
    dustlink.main("", "", LEVEL)
'''


def picture(sp):
    """A critter's portrait as the page wants it: 40 rows of 40 shades, four to a byte."""
    g = [v if v < 4 else 0 for v in art.creature_grid(sp)]
    return base64.b64encode(bytes(g[i] << 6 | g[i + 1] << 4 | g[i + 2] << 2 | g[i + 3]
                                  for i in range(0, 1600, 4))).decode()


def page_data():
    """The page's G: every critter and every move, straight from the game's tables."""
    art.PIXELS = art_tool.rows_of                       # hand-drawn portraits count, as in the game
    sp = {}
    for k in data.DEX:
        types, _, rate, _, learns, text = data.SPECIES[k]
        sp[k] = {"t": types, "l": learns, "x": text, "w": int(rate > 25), "p": picture(k)}
    mv = {k: [m[0], m[1], m[3], int(m[4] == "high_crit")] for k, m in data.MOVES.items()}
    return json.dumps({"sp": sp, "mv": mv}, separators=(",", ":"))


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "dist")
    folder = os.path.join(out, "dustbound-server")
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(os.path.join(folder, "dbound"))
    pack = io.BytesIO()
    with zipfile.ZipFile(pack, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for where, name in FILES:
            with open(os.path.join(ROOT, where, name), "rb") as f:
                text = f.read()
            if name == "page.html":
                text = re.sub(rb"(/\*DATA\*/).*(/\*END\*/)", lambda m: m.group(1) + page_data().encode() + m.group(2), text)
            with open(os.path.join(folder, name), "wb") as f:
                f.write(text)
            if name != "main.py":
                z.writestr(zipfile.ZipInfo(name), text, zipfile.ZIP_DEFLATED)   # (always the same date)
    b = base64.b64encode(pack.getvalue()).decode()
    one = os.path.join(out, "dustbound-server.py")
    with open(one, "w") as f:
        f.write(ONE % "\n".join(b[i:i + 96] for i in range(0, len(b), 96)))
    print("%s/: %d files for a board" % (folder, len(FILES)))
    print("%s: %d KB, for a phone or a computer" % (one, os.path.getsize(one) // 1024))


if __name__ == "__main__":
    main()
