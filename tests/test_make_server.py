"""tools/make_server.py: the pocket server as a folder for a board and as one file for a phone,
each started on its own, away from this checkout."""
import json, os, re, shutil, socket, subprocess, sys, tempfile, time
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
OUT = tempfile.mkdtemp(prefix="dbserver")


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
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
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
            assert c.makefile("rb").read().endswith(read(os.path.join(ROOT, "server", "page.html")))
    finally:
        p.send_signal(2)                # Ctrl-C
        out = p.communicate(timeout=10)[0]
    assert p.returncode == 0 and "Traceback" not in out, out
    assert re.search(r"http://[0-9.]+:%d\b" % port, out), out
    return out


def test_the_folder_for_a_board_holds_the_server_and_the_games_own_rules():
    make()
    d = os.path.join(OUT, "dustbound-server")
    got = sorted(os.path.relpath(os.path.join(a, f), d) for a, _, fs in os.walk(d) for f in fs)
    assert got == ["dbound/__init__.py", "dbound/battle.py", "dbound/data.py", "dbound/mon.py",
                   "dustlink.py", "main.py", "page.html"], got
    for f in got:
        src = os.path.join(ROOT, *(("apps", f) if f.startswith("dbound") else ("server", f)))
        assert read(os.path.join(d, f)) == read(src), f


def test_the_folder_runs_on_its_own():
    make()
    runs([sys.executable, "main.py"], os.path.join(OUT, "dustbound-server"))


def test_the_single_file_runs_from_an_empty_folder_and_cleans_up():
    make()
    empty = os.path.join(OUT, "phone")
    os.makedirs(empty, exist_ok=True)
    shutil.copy(os.path.join(OUT, "dustbound-server.py"), empty)
    tmp = os.path.join(OUT, "tmp")
    os.makedirs(tmp, exist_ok=True)
    os.environ["TMPDIR"] = tmp
    runs([sys.executable, "dustbound-server.py"], empty)
    assert os.listdir(empty) == ["dustbound-server.py"] and os.listdir(tmp) == []
    text = read(os.path.join(empty, "dustbound-server.py")).decode("ascii")
    assert max(len(x) for x in text.splitlines()) <= 100


def test_the_same_sources_give_the_same_file():
    make()
    a = read(os.path.join(OUT, "dustbound-server.py"))
    time.sleep(2.1)                     # (zip times count in steps of two seconds)
    make()
    assert read(os.path.join(OUT, "dustbound-server.py")) == a


if __name__ == "__main__":
    n = 0
    try:
        for k, f in list(globals().items()):
            if k.startswith("test_"):
                f(); n += 1
    finally:
        shutil.rmtree(OUT)
    print(n, "server package tests passed")
