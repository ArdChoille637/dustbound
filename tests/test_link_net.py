"""The pocket server over real sockets (server/dustlink.py: Server).

tools/check.sh runs this file under CPython and, when Picoware's desktop MicroPython is built,
under MicroPython as well: a phone runs the one, a microcontroller the other. So it keeps to what
both have. Client and server share one thread: the client speaks, step() lets the server answer."""
import sys
HERE = __file__.rsplit("/", 1)[0] if "/" in __file__ else "."
sys.path[0:0] = [HERE + "/../apps", HERE + "/../server"]
import errno
import json
import socket
import time
import dustlink
from dustlink import Hub, Server

PAGE = HERE + "/../server/page.html"


class Lcg:
    def __init__(self, s=1): self.s = s
    def __call__(self, n):
        self.s = (self.s * 1103515245 + 12345) & 0x7FFFFFFF
        return (self.s >> 8) % n


class Clock:
    def __init__(self): self.t = 1000
    def __call__(self): return self.t


PORT = [47481]


def serve():
    """A fresh server on a free port."""
    while True:
        PORT[0] += 1
        try:
            return Server(Hub(20, Lcg(7), Clock()), (PORT[0],), PAGE)
        except OSError:
            if PORT[0] > 47700:
                raise


def dial():
    c = socket.socket()
    c.connect(socket.getaddrinfo("127.0.0.1", PORT[0])[0][-1])
    return c


def bits(srv, c):
    """What the server says on c until it hangs up, bit by bit: it sends a long answer that way."""
    c.setblocking(False)
    for _ in range(2000):               # (two seconds, if it never does)
        srv.step(1)
        try:
            b = c.recv(4096)
        except OSError as e:
            if e.errno == errno.EAGAIN:
                continue
            break                       # (a dropped connection may read as a reset)
        if not b:
            break
        yield b
    c.close()


def hear(srv, c):
    return b"".join(bits(srv, c))


def say(srv, *parts):
    c = dial()
    for p in parts:
        c.send(p)
        srv.step(20)
    return hear(srv, c)


def line(srv, q):
    out = say(srv, json.dumps(q).encode() + b"\n")
    assert out[-1:] == b"\n" and out.count(b"\n") == 1, out
    return json.loads(out)


def web(srv, q):
    """The same request as a browser sends it."""
    b = json.dumps(q).encode()
    out = say(srv, b"POST / HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\ncontent-length: %d\r\n\r\n" % len(b), b)
    head, body = out.split(b"\r\n\r\n", 1)
    assert head.startswith(b"HTTP/1.0 200 OK\r\n") and b"application/json" in head, out
    return json.loads(body)


def test_a_line_gets_a_line_back_and_the_server_hangs_up():
    srv = serve()
    assert line(srv, {"op": "hi"})["game"] == "dustbound"
    assert line(srv, {"op": "poll", "id": "nobody"}) == {"err": "gone"}
    assert srv.open == []
    srv.close()


def test_a_request_may_arrive_in_pieces():
    srv = serve()
    out = say(srv, b'{"op"', b': "h', b'i"}', b"\n")
    assert json.loads(out)["link"] == 1
    srv.close()


def test_a_connection_that_says_nothing_holds_nobody_up():
    srv = serve()
    quiet = dial()                      # browsers open such connections ahead of time
    srv.step(20)
    assert line(srv, {"op": "hi"})["link"] == 1 and len(srv.open) == 1
    srv.hub.now.t += dustlink.IDLE + 1
    srv.step(20)
    assert srv.open == [] and hear(srv, quiet) == b""
    many = []
    for _ in range(dustlink.CONNS + 3):
        many.append(dial())
        srv.step(20)
    assert len(srv.open) == dustlink.CONNS and line(srv, {"op": "hi"})["link"] == 1
    for c in many:
        c.close()
    srv.close()


def test_a_browser_gets_the_page_and_nothing_else():
    srv = serve()
    c = dial()
    c.send(b"GET / HTTP/1.1\r\nHost: 192.168.4.1\r\nUser-Agent: " + b"x" * 700 + b"\r\n\r\n")
    head, got = b"", bits(srv, c)
    while b"\r\n\r\n" not in head:
        head += next(got)
    head, b = head.split(b"\r\n\r\n", 1)
    with open(PAGE, "rb") as f:         # (compared bit by bit: a board has no room for all of it)
        while b is not None:
            assert b == f.read(len(b))
            b = next(got, None)
        n = f.tell()
        assert f.read(1) == b"" and n > 1000
    assert head.startswith(b"HTTP/1.0 200 OK\r\n") and b"text/html" in head
    assert b"Content-Length: %d" % n in head
    out = say(srv, b"GET /favicon.ico HTTP/1.1\r\n\r\n")
    assert out.startswith(b"HTTP/1.0 404 ")
    assert say(srv, b"GET /../dustlink.py HTTP/1.1\r\n\r\n").startswith(b"HTTP/1.0 404 ")
    srv.close()


def test_nonsense_costs_the_sender_only():
    srv = serve()
    assert json.loads(say(srv, b"hello there\n")) == {"err": "bad"}
    assert json.loads(say(srv, b"\xff\xfe\x00\n")) == {"err": "bad"}
    assert json.loads(say(srv, b"[" * 2000 + b"\n")) == {"err": "bad"}
    c = dial()
    c.send(b"x" * (dustlink.LINE + 500))                        # never ends its line: dropped
    for _ in range(8):
        srv.step(20)
    assert srv.open == [] and hear(srv, c) == b""
    assert say(srv, b"POST / HTTP/1.1\r\nContent-Length: lots\r\n\r\n{}") == b""
    assert say(srv, b"POST / HTTP/1.1\r\nContent-Length: 99999\r\n\r\n{}" + b" " * dustlink.LINE) == b""
    c = dial()
    c.send(b'{"op"')
    c.close()                                                   # hangs up halfway
    for _ in range(3):
        srv.step(20)
    assert srv.open == [] and line(srv, {"op": "hi"})["link"] == 1
    srv.close()


def test_a_server_without_its_page_says_so_in_the_browser():
    srv = serve()
    srv.page = HERE + "/no-such-page.html"
    out = say(srv, b"GET / HTTP/1.1\r\n\r\n")
    assert out.startswith(b"HTTP/1.0 404 ") and out.endswith(b"\r\n\r\npage.html is missing beside the server."), out
    srv.page = b"<p>the page itself, as the one-file server carries it"
    out = say(srv, b"GET / HTTP/1.1\r\n\r\n")
    assert out.startswith(b"HTTP/1.0 200 ") and b"Content-Length: 53\r\n" in out and out.endswith(b"\r\n\r\n" + srv.page), out
    srv.close()


def test_a_request_the_server_trips_over_costs_that_request_only():
    srv = serve()
    good = srv.hub.answer

    def boom(q):
        raise MemoryError("a board that is full")
    srv.hub.answer = boom
    print("(the next line is part of the test)")
    assert say(srv, b'{"op": "hi"}\n') == b"" and srv.open == []
    srv.hub.answer = good
    assert line(srv, {"op": "hi"})["link"] == 1
    srv.close()


def test_a_slow_reader_holds_nobody_up():
    srv = serve()
    srv.page = HERE + "/../apps/dbound/talk.txt"        # (a long one: it can't all be sent at once)
    with open(srv.page, "rb") as f:
        size = f.seek(0, 2)
    slow = dial()
    slow.send(b"GET / HTTP/1.1\r\n\r\n")
    for _ in range(3):
        srv.step(20)
    assert len(srv.open) == 1 and line(srv, {"op": "hi"})["link"] == 1
    got = -1                            # (what comes after the head)
    slow.settimeout(2)
    while True:                         # (the server goes on while the client reads)
        for _ in range(4):
            srv.step(1)
        b = slow.recv(4096)
        if not b:
            break
        got += len(b) if got >= 0 else len(b) - b.index(b"\r\n\r\n") - 3
    slow.close()
    assert got == size > 10000, (got, size)
    srv.close()


def test_a_picocalc_and_a_browser_play_a_whole_match():
    srv = serve()
    team = [{"s": "Burrowl", "l": 9, "m": ["Claw", "Rake"], "d": [0, 8, 8, 8, 8]}, {"s": "Gilla", "l": 9}]
    a = line(srv, {"op": "join", "name": "COYOTE", "team": team})
    b = web(srv, {"op": "join", "name": "FLINT", "team": team})
    seats = [[line, a["id"], 0, None], [web, b["id"], 0, None]]
    for _ in range(400):
        for x in seats:
            ask, i, n, _ = x
            r = x[3] = ask(srv, {"op": "poll", "id": i, "n": n})
            if r["ask"] in ("act", "swap"):
                if r["ask"] == "act":
                    pp = r["me"][2]
                    c = ["m", pp.index(max(pp)), 0]
                else:
                    c = ["s", [h > 0 for h in r["me"][1]].index(True)]
                r = ask(srv, {"op": "act", "id": i, "n": r["n"], "t": r["t"], "a": c})
            x[2] = r["n"]
        if seats[0][3]["ask"] == seats[1][3]["ask"] == "over":
            break
    assert sorted((seats[0][3]["win"], seats[1][3]["win"])) in ([0, 1], [2, 2])
    srv.close()


def test_a_taken_port_is_no_trouble_while_another_is_free():
    srv = serve()
    second = Server(Hub(20, Lcg(), Clock()), (PORT[0], PORT[0] + 300), PAGE)
    assert second.ports == [PORT[0] + 300]
    second.close()
    try:
        Server(Hub(20, Lcg(), Clock()), (PORT[0],), PAGE)
        assert False, "two servers on one port"
    except OSError:
        pass
    srv.close()


def joined(srv):
    """Steps until a connection is there: a Mac with a firewall takes some 10 ms to hand it over."""
    for _ in range(200):
        srv.step(1)
        if srv.open:
            return
        time.sleep(.002)


class Errs:
    """A socket whose calls fail as they do on another system."""
    def __init__(self, sock, now, only=()):
        self.sock, self.now, self.only = sock, now, only

    def call(self, name, *a):
        if name in self.only:
            raise OSError(self.now, "as somewhere else")
        try:
            r = getattr(self.sock, name)(*a)
        except OSError as e:
            raise OSError(self.now if e.errno == errno.EAGAIN else e.errno, "as somewhere else")
        return (Errs(r[0], self.now), r[1]) if name == "accept" else r

    def accept(self): return self.call("accept")
    def recv(self, n): return self.call("recv", n)
    def send(self, b): return self.call("send", b)
    def setblocking(self, on): self.sock.setblocking(on)
    def close(self):
        self.sock.close()
        if "close" in self.only:
            raise OSError(self.now, "as somewhere else")


def test_nothing_there_yet_has_a_number_of_its_own_on_windows_and_apple():
    for n in (10035, 35):
        srv = serve()
        ear = srv.ears[0] = Errs(srv.ears[0], n)
        c = dial()
        joined(srv)                     # the connection is there before the first word on it
        assert len(srv.open) == 1, n
        c.send(b'{"op": "hi"}\n')
        assert json.loads(hear(srv, c))["link"] == 1 and srv.ears == [ear], n
        srv.close()


def test_on_windows_no_second_server_slips_onto_the_port():
    if sys.implementation.name == "micropython":
        return                          # (sys.platform can't be changed there)
    was = sys.platform
    try:
        for name, on in ((was, True), ("win32", False)):
            sys.platform = name         # (Windows takes SO_REUSEADDR for leave to share a port in use)
            srv = serve()
            assert bool(srv.ears[0].getsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR)) == on, name
            srv.close()
    finally:
        sys.platform = was
    was = dustlink.__file__
    try:
        for f, page in (("C:\\Users\\Mo Fox\\dustlink.py", "C:\\Users\\Mo Fox\\page.html"),
                        ("/a b/dustlink.py", "/a b/page.html"), ("dustlink.py", "page.html")):
            dustlink.__file__ = f
            assert dustlink.beside("page.html") == page
    finally:
        dustlink.__file__ = was


def test_a_server_that_went_deaf_listens_again():
    # iOS takes the listening socket away from an app that it stopped (Apple's TN2277)
    srv = serve()
    c = dial()
    joined(srv)
    srv.ears[0] = Errs(srv.ears[0], errno.EBADF, ("accept", "close"))       # (whatever is done with it)
    srv.open[0].sock = Errs(srv.open[0].sock, errno.EBADF, ("recv", "close"))
    for _ in range(3):
        srv.step(1)
    assert srv.open == [] and line(srv, {"op": "hi"})["link"] == 1 and len(srv.ears) == 1
    c.close()
    # ... or it takes it without a word: a gap in the server's own time tells
    was, asked = srv.ears[0], []
    srv.hub.woke = lambda: asked.append(1)
    srv.step(1)
    assert srv.ears[0] is was and asked == []
    srv.t -= 60
    srv.step(1)
    assert srv.ears[0] is not was and asked == [1]
    assert line(srv, {"op": "hi"})["link"] == 1 and asked == [1]
    srv.close()


def test_ghosts_are_forgotten_also_when_nobody_asks():
    # their seats take a board's memory, and a board that is full can't answer the request that would sweep them
    srv = serve()
    line(srv, {"op": "join", "team": [{"s": "Gilla", "l": 9}]})
    assert len(srv.hub.matches) == 1
    srv.hub.now.t += dustlink.GHOST + 1
    srv.step(1)
    assert srv.hub.matches == []
    srv.close()


class Board:
    """The WiFi of a Pico W or an ESP32, as far as the server uses it."""
    class WLAN:
        IF_STA, IF_AP, SEC_WPA_WPA2 = 0, 1, 4
        made = {}

        def __new__(cls, itf):
            if itf not in cls.made:
                cls.made[itf] = object.__new__(cls)
                cls.made[itf].on, cls.made[itf].kw = itf == cls.IF_STA, {}
            return cls.made[itf]

        def active(self, on=None):
            if on is None:
                return self.on
            self.on = on

        def config(self, **kw):
            if not self.on:             # as the ESP32's WiFi library has it
                raise OSError("Wifi Invalid Mode")
            self.kw.update(kw)

        def ifconfig(self):
            return ("192.168.4.1", "255.255.255.0", "192.168.4.1", "192.168.4.1")


def test_a_board_opens_a_network_of_its_own_with_a_password():
    if sys.implementation.name == "micropython":
        return                          # (the stand-in above needs CPython's __new__)
    assert dustlink.own_network(Board, "DUSTBOUND", "cactus-20") == "192.168.4.1"
    ap = Board.WLAN(Board.WLAN.IF_AP)
    assert ap.on and ap.kw == {"ssid": "DUSTBOUND", "key": "cactus-20", "security": 4}
    assert not Board.WLAN(Board.WLAN.IF_STA).on


def test_a_phone_or_computer_knows_its_addresses():
    if sys.implementation.name == "micropython":
        return                          # (only asked for where there is no access point to open)
    a = dustlink.addresses()            # (none on a machine without any network)
    assert len(set(a)) == len(a) and all(len(x.split(".")) == 4 for x in a), a


def test_a_phones_own_hotspot_is_among_its_addresses():
    if sys.implementation.name == "micropython":
        return
    import fcntl
    import os
    import types
    net = {"lo": "127.0.0.1", "rmnet0": "10.77.1.2", "wlan1": "192.168.43.1", "docker0": "172.17.0.1", "p2p0": None}

    class Nowhere:                      # mobile data is off: no way to anywhere
        AF_INET = SOCK_DGRAM = 0
        way = None

        def __init__(self, *a): pass
        def fileno(self): return 0
        def close(self): pass
        def getsockname(self): return (self.way, 9)

        def connect(self, a):
            if not self.way:
                raise OSError(errno.ENETUNREACH, "no way there")

    def ioctl(fd, what, buf):
        assert what in (0x8915, 0xC0206921) and len(buf) >= 32
        a = net[bytes(buf).rstrip(b"\0").decode()]
        if a is None:
            raise OSError(errno.EADDRNOTAVAIL, "it has none")
        return bytes(buf[:20]) + bytes(int(x) for x in a.split(".")) + bytes(buf[24:])
    Nowhere.socket, Nowhere.if_nameindex = Nowhere, staticmethod(lambda: list(enumerate(net)))
    real = dustlink.socket, fcntl.ioctl, os.uname
    try:
        dustlink.socket, fcntl.ioctl = Nowhere, ioctl
        assert dustlink.addresses() == ["192.168.43.1"]
        Nowhere.way = "10.77.1.2"       # mobile data is on: that is the way out, but nobody's way in
        assert dustlink.addresses() == ["192.168.43.1", "10.77.1.2"]
        net["wlan1"] = None             # an iPhone has its hotspot's address only while a guest is there
        os.uname = lambda: types.SimpleNamespace(machine="iPhone15,2")
        assert dustlink.addresses() == ["172.20.10.1", "10.77.1.2"]
        net["bridge100"] = "172.20.10.1"
        assert dustlink.addresses() == ["172.20.10.1", "10.77.1.2"]
        os.uname = real[2]
        assert dustlink.addresses() == ["172.20.10.1", "10.77.1.2"]
        Nowhere.if_nameindex = None     # a system without it
        assert dustlink.addresses() == ["10.77.1.2"]
    finally:
        dustlink.socket, fcntl.ioctl, os.uname = real


if __name__ == "__main__":
    tests = [k for k in sorted(globals()) if k.startswith("test_")]
    for k in tests:
        if "-v" in sys.argv:
            print(k)
        globals()[k]()
    print(len(tests), "link network tests passed under", sys.implementation.name)
