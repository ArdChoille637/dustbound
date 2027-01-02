"""tools/make_server.py: the pocket server as a folder for a board and as one file for a phone,
each started on its own, away from this checkout; and the critters it puts into the page."""
import base64, json, os, re, shutil, signal, socket, subprocess, sys, tempfile, time
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path[0:0] = [os.path.join(ROOT, "apps"), os.path.join(ROOT, "tools")]
import art_tool                                         # noqa: E402
from dbound import art, data                            # noqa: E402
from dbound.book import Book, FileCard                  # noqa: E402
from dbound.scene import STATUS                         # noqa: E402
art.PIXELS = art_tool.rows_of                           # hand-drawn portraits count, as in the game
OUT = tempfile.mkdtemp(prefix="dbserver")
DEX = {sp: " ".join(Book("dex.txt").block(FileCard(), sp)) for sp in data.SPECIES}
PAGE = os.path.join(OUT, "dustbound-server", "page.html")


def make():
    r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "make_server.py"), OUT],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    return r.stdout


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def read(p):
    with open(p, "rb") as f:
        return f.read()


def ask(port, q):
    with socket.create_connection(("127.0.0.1", port), 5) as c:
        c.sendall(json.dumps(q).encode() + b"\n")
        return json.loads(c.makefile("rb").readline())


def runs(cmd, cwd):
    """Start the server as somebody would, talk to it, stop it with Ctrl-C. -> what it printed"""
    port = free_port()
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    p = subprocess.Popen(cmd + [str(port)], cwd=cwd, env=env, text=True,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))   # (tests in the background ignore it)
    try:
        for _ in range(100):
            time.sleep(0.05)
            try:
                hi = ask(port, {"op": "hi"})
                break
            except OSError:
                assert p.poll() is None, p.stdout.read()
        assert hi["game"] == "dustbound" and hi["lv"] == 20
        r = ask(port, {"op": "join", "solo": 1, "team": [{"s": "Gilla", "l": 9}]})
        assert r["ask"] == "act" and r["foe"] == "SPAR-9"
        with socket.create_connection(("127.0.0.1", port), 5) as c:
            c.sendall(b"GET / HTTP/1.1\r\n\r\n")
            assert c.makefile("rb").read().endswith(read(PAGE))
    finally:
        p.send_signal(signal.SIGINT)    # Ctrl-C
        out = p.communicate(timeout=10)[0]
    assert p.returncode == 0 and "Traceback" not in out, out
    assert re.search(r"http://([0-9.]+|ADDRESS):%d\b" % port, out), out        # (ADDRESS: no network here)
    return out


def test_the_folder_for_a_board_holds_the_server_and_the_games_own_rules():
    make()
    d = os.path.join(OUT, "dustbound-server")
    got = sorted(os.path.relpath(os.path.join(a, f), d) for a, _, fs in os.walk(d) for f in fs)
    assert got == ["dbound/__init__.py", "dbound/battle.py", "dbound/data.py", "dbound/mon.py",
                   "dustlink.py", "main.py", "page.html"], got
    for f in got:
        if f != "page.html":
            src = os.path.join(ROOT, *(("apps", f) if f.startswith("dbound") else ("server", f)))
            own = re.sub(rb"(?m)^LEARN = bytearray\(.+?'\) ", b"LEARN = bytearray() ", read(os.path.join(d, f)))
            assert own == read(src), f                  # (what critters learn is written into its data.py)


def test_the_page_carries_every_critter_and_move_as_the_game_has_them():
    make()
    page, src = read(PAGE).decode("ascii"), read(os.path.join(ROOT, "server", "page.html")).decode("ascii")
    cut = re.compile(r"/\*DATA\*/(.*)/\*END\*/")
    assert cut.sub("", page) == cut.sub("", src)         # (nothing else in it changes)
    g = json.loads(cut.search(page).group(1))
    assert list(g["sp"]) == list(data.DEX) and sorted(g["mv"]) == sorted(data.MOVES)
    assert g["st"] == STATUS
    assert b"LEARN = bytearray(b" in read(os.path.join(OUT, "dustbound-server", "dbound", "data.py"))    # (it has no learn.txt)
    for sp, (types, _, rate, *_) in data.SPECIES.items():
        x = g["sp"][sp]
        assert (x["t"], x["l"], x["x"]) == (list(types), [list(m) for m in data.learnset(sp)], DEX[sp]), sp
        assert x["w"] == (rate > 25), sp                # the bosses' own can't be picked
        b, grid = base64.b64decode(x["p"]), art.creature_grid(sp)
        assert len(b) == 400
        assert [b[i // 4] >> (6 - 2 * (i % 4)) & 3 for i in range(1600)] == [v if v < 4 else 0 for v in grid], sp
    for mv, (t, power, _, ap, eff, _) in data.MOVES.items():
        assert g["mv"][mv] == [t, power, ap, int(eff == "high_crit")], mv
    assert len(src) < 24000                             # (its data grows with the game)
    assert not re.search(r"https?://|src=|url\(", page)  # one file, no network but the server


def test_a_critter_may_have_more_to_it_than_the_page_shows():
    import make_server
    was, keep = data.SPECIES["Gilla"], art.PIXELS
    data.SPECIES["Gilla"] = was[:6] + ((22, "Burrowl"),)        # (as from release 1.5 on: what it grows into)
    try:
        x = json.loads(make_server.page_data())["sp"]["Gilla"]
        assert (x["t"], x["x"], x["w"]) == (list(was[0]), DEX["Gilla"], 1) and x["l"] == [list(m) for m in data.learnset("Gilla")]
    finally:
        data.SPECIES["Gilla"], art.PIXELS = was, keep


def test_every_letter_of_the_page_has_its_eight_rows():
    font = re.search(r'const FONT = "(\w+)"', read(os.path.join(ROOT, "server", "page.html")).decode()).group(1)
    g = {chr(32 + i // 8): font[i:i + 8] for i in range(0, len(font), 8)}
    assert len(font) == 8 * 91 and list(g)[-1] == "z" and set(font) <= set("0123456789abcdefghijklmnopqrstuv")
    # (a capital stands on the line; only these reach below it, and so must end in a drawn row)
    assert all(g[c][7] == "0" for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789abcdefhiklmnorstuvwxz")
    assert all(g[c][7] != "0" for c in "gjpqy,;")
    said = set("".join(DEX.values()) + "".join(data.SPECIES) + "".join(data.MOVES))
    assert not [c for c in said if c != " " and g.get(c, "00000000") == "00000000"]


def test_the_folder_runs_on_its_own():
    make()
    runs([sys.executable, "main.py"], os.path.join(OUT, "dustbound-server"))


def test_the_single_file_runs_from_an_empty_folder_and_leaves_nothing_anywhere():
    make()
    empty = os.path.join(OUT, "phone")
    os.makedirs(empty, exist_ok=True)
    shutil.copy(os.path.join(OUT, "dustbound-server.py"), empty)
    tmp = os.path.join(OUT, "tmp")
    os.makedirs(tmp, exist_ok=True)
    os.environ["TMPDIR"] = tmp
    runs([sys.executable, "dustbound-server.py"], empty)
    assert os.listdir(empty) == ["dustbound-server.py"] and os.listdir(tmp) == []
    port = free_port()                                  # closing the app or the window just kills it
    p = subprocess.Popen([sys.executable, "-u", "dustbound-server.py", str(port)], cwd=empty, stdout=subprocess.PIPE, text=True)
    assert "is running" in p.stdout.readline()
    p.kill()
    p.communicate()
    assert os.listdir(empty) == ["dustbound-server.py"] and os.listdir(tmp) == [], os.listdir(tmp)
    text = read(os.path.join(empty, "dustbound-server.py")).decode("ascii")
    assert max(len(x) for x in text.splitlines()) <= 100


def test_a_port_that_cannot_be_had_is_said_in_a_sentence():
    make()

    def start(*port):
        r = subprocess.run([sys.executable, "dustbound-server.py", *port], cwd=OUT, capture_output=True, text=True, timeout=20)
        assert r.returncode == 1 and "Traceback" not in r.stderr, r.stderr
        return r.stderr
    with socket.socket() as s:
        s.bind(("0.0.0.0", 0))
        s.listen(1)
        port = str(s.getsockname()[1])
        out = start(port)
        assert "Port %s can't be had" % port in out and "Ctrl-C" in out, out
    for odd in ("five", "70000", "0"):                  # (70000 would quietly become 4464)
        assert start(odd) == "The port has to be a number up to 65535, for example 5000.\n"


def test_packing_again_keeps_the_boards_own_settings():
    # the docs ask for a new pack with every version: the password must not fall back to the published one
    make()
    main = os.path.join(OUT, "dustbound-server", "main.py")
    new = read(main)
    with open(main, "w") as f:
        f.write(new.decode().replace('"DUSTBOUND" ', '"MOSNET"').replace('"cactus-20"', '"tumble weed \\\\ 7"')
                .replace("LEVEL = 20", "LEVEL = 0").replace("dustlink.main(", "an_old_version("))
    make()
    text = read(main).decode()
    assert 'NETWORK = "MOSNET"' in text and 'PASSWORD = "tumble weed \\\\ 7"' in text and "LEVEL = 0" in text, text
    assert "an_old_version" not in text and "dustlink.main(NETWORK, PASSWORD, LEVEL)" in text   # (the rest is new)
    os.remove(main)
    make()
    assert read(main) == new


def test_on_an_iphone_the_page_opens_inside_the_app_that_runs_the_server():
    # (iOS stops an app that is not on the screen, so a page in Safari would find no server)
    make()
    phone = """import os, runpy, sys, types
os.uname = lambda: types.SimpleNamespace(machine="iPhone15,2")
sys.argv[0] = "dustbound-server.py"
runpy.run_path(sys.argv[0], run_name="__main__")"""
    tool, note = os.path.join(OUT, "bin", "internalbrowser"), os.path.join(OUT, "opened")
    os.makedirs(os.path.dirname(tool), exist_ok=True)
    with open(tool, "w") as f:                          # a-Shell's command, as far as the server sees it
        f.write('#!/bin/sh\necho "$@" > "%s"\n' % note)
    os.chmod(tool, 0o755)
    was = os.environ["PATH"]
    out = runs([sys.executable, "-c", phone], OUT)      # an a-Shell too old for the command: no harm done
    assert not os.path.exists(note) and "Swipe" in out, out
    os.environ["PATH"] = os.path.dirname(tool) + ":" + was
    try:
        out = runs([sys.executable, "-c", phone], OUT)
    finally:
        os.environ["PATH"] = was
    port = re.search(r"http://[0-9.]+:(\d+)", out).group(1)
    assert read(note).decode() == "http://127.0.0.1:%s/\n" % port
    os.remove(note)


def test_the_same_sources_give_the_same_file():
    make()
    a = read(os.path.join(OUT, "dustbound-server.py"))
    time.sleep(2.1)                     # (zip times count in steps of two seconds)
    make()
    assert read(os.path.join(OUT, "dustbound-server.py")) == a


def test_a_question_makes_no_folder():
    r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "make_server.py"), "--help"], cwd=OUT,
                       capture_output=True, text=True)
    assert "python3 tools/make_server.py [FOLDER]" in r.stdout and not os.path.exists(os.path.join(OUT, "--help")), r


if __name__ == "__main__":
    n = 0
    try:
        for k, f in list(globals().items()):
            if k.startswith("test_"):
                f(); n += 1
    finally:
        shutil.rmtree(OUT)
    print(n, "server package tests passed")
