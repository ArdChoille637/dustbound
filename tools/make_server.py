#!/usr/bin/env python3
"""Pack the pocket server for link battles (docs/LINK.md) so that it runs without this checkout.

    python3 tools/make_server.py [FOLDER]       # default: dist/

FOLDER then holds the same server twice:
  dustbound-server/     for a microcontroller board: copy what is inside to the board
  dustbound-server.py   for a phone or a computer, all in one file: python3 dustbound-server.py
Both carry the game's own rules (dbound/data.py, mon.py, battle.py), and their page for phone
browsers its critters and moves. Run this again after a change to those or to server/: a server and
a game from different versions may not agree about a critter. The network, password and level that
somebody wrote into dustbound-server/main.py stay as they are.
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
sys.path[0:0] = [os.path.join(ROOT, "apps"), os.path.join(ROOT, "tools"), os.path.join(ROOT, "server")]
import art_tool                                         # noqa: E402
from dbound import art, data                            # noqa: E402
from dbound.book import Book, FileCard                  # noqa: E402
from dbound.scene import STATUS                         # noqa: E402
from dustlink import BOSSES                             # noqa: E402

# (each after what it imports: the one-file server loads them in this order)
FILES = [("server", "main.py"), ("apps", "dbound/__init__.py"), ("apps", "dbound/data.py"),
         ("apps", "dbound/mon.py"), ("apps", "dbound/battle.py"), ("server", "dustlink.py"),
         ("server", "page.html")]
SETTING = re.compile(rb"^(NETWORK|PASSWORD|LEVEL) = .*$", re.M)     # in main.py
ONE = '''# Dustbound's pocket server in one file, for a phone or a computer: python3 dustbound-server.py
# Made by tools/make_server.py. ZIP is server/ and the game's rules. They run from here as they are:
# nothing is unpacked, so nothing is left behind.
import base64, io, sys, types, zipfile

LEVEL = 20                  # everyone fights at this level; 0: critters as they are
ZIP = """
%s
"""

z = zipfile.ZipFile(io.BytesIO(base64.b64decode(ZIP)))
for f in z.namelist():
    if f.endswith(".py"):
        name = f[:-3].replace("/__init__", "").replace("/", ".")
        m = sys.modules[name] = types.ModuleType(name)
        m.__file__ = f
        if "." in name:
            setattr(sys.modules["dbound"], name[7:], m)
        elif name == "dbound":
            m.__path__ = []
        exec(compile(z.read(f), f, "exec"), m.__dict__)
sys.modules["dustlink"].main("", "", LEVEL, z.read("page.html"))
'''


def picture(sp):
    """A critter's portrait as the page wants it: 40 rows of 40 shades, four to a byte."""
    g = [v if v < 4 else 0 for v in art.creature_grid(sp)]
    return base64.b64encode(bytes(g[i] << 6 | g[i + 1] << 4 | g[i + 2] << 2 | g[i + 3]
                                  for i in range(0, 1600, 4))).decode()


def page_data():
    """The page's G: every critter, move and status, straight from the game's tables."""
    art.PIXELS = art_tool.rows_of                       # hand-drawn portraits count, as in the game
    sp, dex, card = {}, Book("dex.txt"), FileCard()
    for k in data.DEX:
        types, _, rate = data.SPECIES[k][:3]
        sp[k] = {"t": types, "l": data.learnset(k), "x": " ".join(dex.block(card, k)), "w": int(rate > BOSSES), "p": picture(k)}
    mv = {k: [m[0], m[1], m[3], int(m[4] == "high_crit")] for k, m in data.MOVES.items()}
    return json.dumps({"sp": sp, "mv": mv, "st": STATUS}, separators=(",", ":"))


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "dist")
    if out.startswith("-"):                             # --help and the like
        return print(__doc__)
    folder = os.path.join(out, "dustbound-server")
    own = {}
    if os.path.exists(os.path.join(folder, "main.py")):
        with open(os.path.join(folder, "main.py"), "rb") as f:
            own = {m.group(1): m.group(0) for m in SETTING.finditer(f.read())}
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(os.path.join(folder, "dbound"))
    pack = io.BytesIO()
    with zipfile.ZipFile(pack, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for where, name in FILES:
            with open(os.path.join(ROOT, where, name), "rb") as f:
                text = f.read()
            if name == "page.html":
                text = re.sub(rb"(/\*DATA\*/).*(/\*END\*/)", lambda m: m.group(1) + page_data().encode() + m.group(2), text)
            if name == "dbound/data.py":                # (the server has no card: what critters learn goes in here)
                data.learnset("Gilla")
                assert text.count(b"LEARN = bytearray() ") == 1
                text = text.replace(b"LEARN = bytearray() ", b"LEARN = bytearray(%r) " % bytes(data.LEARN))
            if name == "main.py":
                text = SETTING.sub(lambda m: own.get(m.group(1), m.group(0)), text)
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
