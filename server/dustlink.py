# server/dustlink.py - Dustbound's pocket server: battles between two people.
#
# It runs under CPython (a phone, a computer) and under MicroPython (a Pico W, an ESP32 board),
# beside a copy of the game's own dbound/__init__.py, data.py, mon.py and battle.py. The server
# plays the battle; a player's device only sends a choice and shows what happened.
import errno
import io
import json
import random
import socket
import sys
import time
from dbound import data
from dbound.mon import Mon
from dbound.battle import Battle, STRUGGLE

LINK = 1                # the version of what goes over the line: raise it when an old game can't follow
MATCHES = 8             # matches at once
LOG = 60                # the newest events of a match, kept for a player who was away
GHOST = 8               # seconds without a word before a waiting player is forgotten,
AWAY = 10               # ... before the other player of a match is told,
LOST = 90               # ... and before the match is theirs
# Players go by one of these: nobody types a word that a stranger could read.
NAMES = ("COYOTE", "FLINT", "SAGE", "DUSTY", "COPPER", "JUNIPER", "MESA", "AGAVE", "COBALT",
         "YUCCA", "RAVEN", "TUMBLE", "BRIAR", "SLATE", "MOSS", "CINDER")
DRILL = "SPAR-9"        # the server's own trainer, for a practice match
BOSSES = 25             # who is this hard to snare stays out when everyone fights at one level

PORT = 4748
CONNS = 4               # connections open at once: a Pico W has room for five
IDLE = 3                # seconds a connection may keep quiet
LINE = 2048             # the longest request
NAP = 5                 # seconds without a step: the server itself was asleep
LATER = (errno.EAGAIN, 35, 10035)       # "nothing there yet", also as Apple's systems and Windows say it
HTTP = "HTTP/1.0 %s\r\nContent-Type: %s\r\nContent-Length: %d\r\nCache-Control: no-store\r\nConnection: close\r\n\r\n"


# ---------------------------------------------------------------- two people on the battle engine
class Duel(Battle):
    """The game's Battle with a person on each side. Both choose, then round() plays the turn as
    the solo game does: switches first, then the moves by speed. Nobody gains experience or caps.
    In its texts a critter's name follows a mark, chr(1) or chr(2) for its side: view() turns
    them into each player's own words."""

    def __init__(self, a, b, names, rnd):
        Battle.__init__(self, a, b, rnd, trainer={"name": names[1], "id": "link"}, bag={})
        self.names = names
        self.need = [False, False]      # this side's critter is down: its owner must send another
        self.over = None                # None | 0 | 1: the side that won | 2: a draw

    def name(self, s):
        return chr(1 + s) + self.side(s).mon.species

    def sent(self, s):
        me = self.side(s)
        m = me.mon
        return ("send", s, m.hp, m.maxhp, m.species, m.level, me.active)

    def send_out(self, s, ev):
        ev.append(self.sent(s))
        ev.append(("text", "%s sends out %s!" % (self.names[s], self.side(s).mon.species)))

    def opening(self):
        ev = []
        self.send_out(0, ev)
        self.send_out(1, ev)
        return ev

    def legal(self, s, a):
        """May side s choose a now? ["m", move, aim] (aim as in Battle.fight) or ["s", critter]."""
        if type(a) not in (list, tuple) or not a or any(type(x) is not int for x in a[1:]):
            return False
        me = self.side(s)
        if a[0] == "s" and len(a) == 2:
            i = a[1]
            return 0 <= i < len(me.party) and i != me.active and not me.party[i].fainted
        if a[0] != "m" or len(a) != 3 or self.need[s]:
            return False
        m, i, aim = me.mon, a[1], a[2]
        if not (0 <= i < len(m.moves) and 0 <= aim <= 3):
            return False
        if all(n <= 0 for n in m.pp):
            return True                 # nothing left: whatever is picked becomes Struggle
        mv = data.MOVES[m.moves[i]]
        if aim and (not mv[1] or (aim == 1 and mv[4] == "high_crit")):
            return False
        return m.pp[i] >= (2 if aim else 1)

    def swap(self, s, i, ev):
        me = self.side(s)
        if not self.need[s]:
            ev.append(("text", "%s, fall back!" % self.name(s)))
        me.active = i
        me.reset()
        self.need[s] = False
        self.send_out(s, ev)

    def round(self, acts):
        """One turn from both players' legal choices, as events."""
        ev = []
        for s in (0, 1):
            if acts[s][0] == "s":
                self.swap(s, acts[s][1], ev)
        order = [s for s in (0, 1) if acts[s][0] == "m"]
        if len(order) == 2:
            a, b = self.eff_speed(self.p), self.eff_speed(self.e)
            if b > a or (a == b and self.rnd(2)):
                order.reverse()
        for s in order:
            m = self.side(s).mon
            if all(n <= 0 for n in m.pp):
                self.use_move(s, STRUGGLE, ev)
            else:
                self.use_move(s, m.moves[acts[s][1]], ev, acts[s][2])
            if self.downed(ev):
                break
            self.residual(s, ev)
            if self.downed(ev):
                break
        for s in (0, 1):                # whoever switched feels the poison last
            if acts[s][0] == "s" and self.over is None and not self.need[s]:
                self.residual(s, ev)
                self.downed(ev)
        return ev

    def downed(self, ev):
        """Critters that just went down, and the end of the match. True if the turn must stop."""
        stop = False
        for s in (1, 0):
            if self.side(s).mon.fainted and not self.need[s]:
                stop = self.need[s] = True
                ev.append(("sfx", "faint"))
                ev.append(("faint", s))
                ev.append(("text", "%s went down!" % self.name(s)))
        out = [self.side(s).next_alive() < 0 for s in (0, 1)]
        if stop and (out[0] or out[1]):
            self.need = [False, False]
            self.over = 2 if out[0] and out[1] else 1 if out[0] else 0
            ev.append(("text", "Nobody is left standing." if self.over == 2 else
                       "%s wins!" % self.names[self.over]))
        return stop


def view(e, s):
    """Event e as player s sees it: their own side is 0, the other critter is "Foe X"."""
    if e[0] == "text":
        return ("text", e[1].replace(chr(1 + s), "").replace(chr(2 - s), "Foe "))
    if e[0] in ("hp", "faint", "send", "status"):
        return (e[0], e[1] ^ s) + tuple(e[2:])
    return e


# ---------------------------------------------------------------- the matches
class Match:
    """Two seats, 0 and 1. It starts when the second one is taken."""

    def __init__(self):
        self.names, self.teams, self.keys, self.marks, self.seen = [], [], [], [], []
        self.left = [False, False]
        self.solo = False               # seat 1 is the server's own trainer
        self.duel = None
        self.acts = [None, None]        # what each player chose for this turn
        self.turn = 0
        self.log, self.base = [], 0     # the newest events, and how many came before them

    def sit(self, name, team, key, now, mark=None):
        self.names.append(name if name not in self.names else name + " 2")
        self.teams.append(team)
        self.keys.append(key)
        self.marks.append(mark)
        self.seen.append(now)

    def tell(self, ev):
        self.log.extend(ev)
        k = len(self.log) - LOG
        if k > 0:
            self.log = self.log[k:]
            self.base += k


class Hub:
    """Every match on this server. answer() takes one request, a dict, and gives one back:
      {"op": "hi"}                                            what this server is
      {"op": "join", "name": n, "team": [critter, ...]}       sit down (+ "solo": 1 to practice,
                         "mark": any number, the same one when the answer was lost and it asks again)
      {"op": "poll", "id": i, "n": k}                         what happened after event k
      {"op": "act", "id": i, "n": k, "t": turn, "a": choice}  choose, then as poll
      {"op": "leave", "id": i}
    A critter is what a save holds: {"s": species, "l": level, "m": moves, "d": DVs}. The server
    builds it again from its own tables. With a level of its own it also gives everyone the same DVs
    and the moves of that level, and leaves the bosses' own critters out: nothing that a device
    claims helps it then. With level 0 they come as they are said to be."""

    def __init__(self, level, rnd, now):
        self.level = level              # everyone fights at this level; 0: as they are
        self.rnd = rnd
        self.now = now                  # -> seconds
        self.matches = []

    def answer(self, q):
        try:
            op = q["op"]
            self.sweep()
            if op == "hi":
                return {"game": "dustbound", "link": LINK, "v": data.VERSION, "lv": self.level,
                        "rate": BOSSES if self.level else 0,        # critters this hard to snare stay out
                        "names": NAMES, "wait": sum(1 for m in self.matches if m.duel is None)}
            if op == "join":
                return self.join(q)
            for m in self.matches:
                if q["id"] and q["id"] in m.keys:       # (the trainer's seat has no key)
                    s = m.keys.index(q["id"])
                    break
            else:
                return {"err": "gone"}
            if m.left[s]:
                return {"err": "gone"}
            m.seen[s] = self.now()
            if op == "leave":
                self.leave(m, s)
                return {}
            if op == "act":
                self.act(m, s, q["t"], q["a"])
            elif op != "poll":
                return {"err": "op"}
            return self.state(m, s, q.get("n", 0))
        except (KeyError, IndexError, TypeError, ValueError, AttributeError, OverflowError):
            return {"err": "bad"}

    # ---- sitting down
    def critter(self, d):
        sp, own = d["s"], max(1, min(100, int(d["l"])))
        if sp not in data.SPECIES or (self.level and data.SPECIES[sp][2] <= BOSSES):
            return None
        lv = self.level or own
        known = [k for at, k in data.SPECIES[sp][4] if at <= lv]
        moves = []
        for mv in d.get("m") or ():
            if mv in known and mv not in moves and len(moves) < 4:
                moves.append(mv)
        n = len(moves)
        for mv in reversed(known if self.level else ()):    # what it would have learned on the way there
            if mv not in moves and len(moves) < 4:
                moves.insert(n, mv)
        dv = d.get("d")
        if not self.level and type(dv) is list and len(dv) == 5:
            a, b, c, e = [max(0, min(15, int(x))) for x in dv[1:]]
        else:
            a = b = c = e = 8
        dv = ((a & 1) << 3 | (b & 1) << 2 | (c & 1) << 1 | (e & 1), a, b, c, e)
        return Mon(sp, lv, moves=moves or None, dvs=dv)

    def key(self):
        return "%04x%04x" % (self.rnd(65536), self.rnd(65536))

    def join(self, q):
        mark = q.get("mark")
        if type(mark) is not int or not 0 < mark < 1 << 31:
            mark = None                 # (it is kept, so it must be small)
        for m in self.matches:
            for s, k in enumerate(m.marks):
                if mark and k == mark and not m.left[s]:
                    return self.seat(m, s)
        team = [c for c in [self.critter(d) for d in q["team"][:6]] if c][:3]
        if not team:
            return {"err": "team"}
        name = q.get("name")
        if name not in NAMES:
            name = NAMES[0]
        solo = bool(q.get("solo"))
        m = None if solo else next((m for m in self.matches if m.duel is None), None)
        if m is None:
            if len(self.matches) >= MATCHES:
                return {"err": "full"}
            m = Match()
            self.matches.append(m)
        key = self.key()
        m.sit(name, team, key, self.now(), mark)
        if solo:
            m.solo = True
            m.sit(DRILL, self.drill_team(team), "", self.now())
        if len(m.keys) == 2:
            m.duel = Duel(m.teams[0], m.teams[1], m.names, self.rnd)
            m.tell(m.duel.opening())
        return self.seat(m, m.keys.index(key))

    def seat(self, m, s):
        """The answer to a join: the state, with what the device needs to know of its seat."""
        m.seen[s] = self.now()
        r = self.state(m, s, 0)
        r["id"] = m.keys[s]
        r["team"] = [[c.species, c.level, c.maxhp, c.moves] for c in m.teams[s]]
        return r

    def drill_team(self, team):
        """As many critters as the player brought, any but the bosses' own."""
        lv = self.level or sum(c.level for c in team) // len(team)
        pick = [sp for sp in data.DEX if data.SPECIES[sp][2] > BOSSES]
        return [Mon(pick[self.rnd(len(pick))], lv, self.rnd) for _ in team]

    # ---- a turn
    def act(self, m, s, t, a):
        """Player s chooses a for turn t. A second choice, one for another turn or one that the
        screen doesn't offer changes nothing: the state that goes back says what is wanted."""
        d = m.duel
        if d is None or d.over is not None or t != m.turn or m.acts[s] or not d.legal(s, a):
            return
        ev = []
        if d.need[0] or d.need[1]:
            if not d.need[s]:
                return
            d.swap(s, a[1], ev)
            if not (d.need[0] or d.need[1]):
                m.turn += 1
        else:
            m.acts[s] = a
            if m.solo:
                mv = d.enemy_move()     # the same mind the game's trainers have
                m.acts[1] = ("m", 0 if mv == STRUGGLE else d.e.mon.moves.index(mv), 0)
            if not (m.acts[0] and m.acts[1]):
                return
            ev = d.round(m.acts)
            m.acts = [None, None]
            m.turn += 1
        if m.solo and d.need[1]:
            d.swap(1, d.e.next_alive(), ev)
        m.tell(ev)

    def state(self, m, s, n):
        d = m.duel
        if d is None:
            return {"n": 0, "t": 0, "ask": "join", "ev": []}
        end = m.base + len(m.log)
        n = max(m.base, min(n, end))
        me, it = d.side(s), d.side(1 - s).mon
        r = {"n": end, "t": m.turn, "foe": m.names[1 - s],
             "ask": "over" if d.over is not None else "swap" if d.need[s] else
                    "wait" if d.need[1 - s] or m.acts[s] else "act",
             "ev": [view(e, s) for e in m.log[n - m.base:]],
             "me": [me.active, [c.hp for c in me.party], list(me.mon.pp)],
             "vs": [it.species, it.level, it.hp, it.maxhp],
             "st": [me.mon.status, it.status]}
        if d.over is not None:
            r["win"] = 2 if d.over == 2 else int(d.over == s)
        elif not m.solo and self.now() - m.seen[1 - s] > AWAY:
            r["gone"] = self.now() - m.seen[1 - s]
        return r

    # ---- getting up
    def forfeit(self, m, s):
        m.duel.over = 1 - s
        m.duel.need = [False, False]
        m.tell([("text", "%s left the match." % m.names[s])])

    def leave(self, m, s):
        m.left[s] = True
        if m.duel is not None and m.duel.over is None:
            self.forfeit(m, s)
        if m.duel is None or m.solo or all(m.left):
            self.matches.remove(m)

    def sweep(self):
        """Forget who stopped asking: a waiting player soon, one in a match after a while."""
        t = self.now()
        for m in list(self.matches):
            quiet = [t - x for x in m.seen]
            if m.duel is None:
                if quiet[0] > GHOST:
                    self.matches.remove(m)
            elif min(quiet[:1] if m.solo else quiet) > LOST:
                self.matches.remove(m)
            elif m.duel.over is None and not m.solo:
                for s in (0, 1):
                    if quiet[s] > LOST:
                        self.forfeit(m, s)


    def woke(self):
        """The server itself was away. Nobody could be heard then, so nobody was silent."""
        for m in self.matches:
            m.seen = [self.now() for _ in m.seen]


# ---------------------------------------------------------------- the network
class Caller:
    def __init__(self, sock, now):
        self.sock, self.heard = sock, now
        self.got = b""                  # what it said so far
        self.out = None                 # what it is still to be told, once its request is complete
        self.file = None                # ... and the file that goes after it


def shut(sock):
    try:
        sock.close()
    except OSError:                     # iOS took it from the app already
        pass


class Server:
    """One request and one answer per connection: a line of JSON, or what a browser sends. GET /
    brings the page, POST / carries the same JSON in its body. Nothing here ever waits for a
    client, so none can hold up the others: browsers open connections and then say nothing."""

    def __init__(self, hub, ports, page):
        self.hub, self.page = hub, page         # page: the name of its file, or the page itself
        self.ears, self.ports, self.open = [], [], []
        self.t, self.swept = time.time(), None
        for p in ports:
            try:
                self.ears.append(self.listen(p))
                self.ports.append(p)
            except OSError as e:        # taken, or not allowed
                why = e
        if not self.ears:
            raise why

    def listen(self, port):
        s = socket.socket()
        try:
            if sys.platform != "win32":         # (there it would let two servers share a port)
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(socket.getaddrinfo("0.0.0.0", port)[0][-1])
            s.listen(CONNS)
            s.setblocking(False)
        except OSError:
            s.close()
            raise
        return s

    def reopen(self, i):
        """An ear that went deaf. If it can't be had now, the closed one fails again at the next step."""
        shut(self.ears[i])
        try:
            self.ears[i] = self.listen(self.ports[i])
        except OSError:
            pass

    def awake(self):
        """Was the server asleep? iOS stops the app it runs in while another is in front, and a
        computer sleeps. Then its ears may be deaf without a word of it."""
        t, was = time.time(), self.t
        self.t = t
        if not 0 <= t - was < NAP:
            for i in range(len(self.ears)):
                self.reopen(i)
            self.hub.woke()
            print("The server was asleep. Now it listens again.")
        t = self.hub.now()
        if t != self.swept:             # once a second
            self.swept = t
            self.hub.sweep()

    def step(self, ms=20):
        """See who knocks, hear and answer whoever is there. Sleeps ms if nobody did anything."""
        self.awake()
        busy = False
        for i in range(len(self.ears)):
            try:
                s = self.ears[i].accept()[0]
            except OSError as e:
                if e.errno not in LATER:
                    self.reopen(i)
                continue
            busy = True
            s.setblocking(False)
            if len(self.open) >= CONNS: # make room: the longest here that has said nothing, or just the longest here
                self.drop(next((c for c in self.open if not c.got), self.open[0]))
            self.open.append(Caller(s, self.hub.now()))
        for c in list(self.open):
            try:
                busy = self.serve(c) or busy
            except Exception as e:
                if isinstance(e, OSError):
                    if e.errno in LATER and self.hub.now() - c.heard <= IDLE:
                        continue
                elif not isinstance(e, ValueError):     # (ValueError: a request that makes no sense)
                    print("Dropped a request:", repr(e))
                self.drop(c)
        if not busy:
            time.sleep(ms / 1000)

    def drop(self, c):
        self.open.remove(c)
        shut(c.sock)
        if c.file:
            c.file.close()

    def serve(self, c):
        """The next bit of c's request or of its answer. OSError EAGAIN: not now."""
        if c.out is None:
            b = c.sock.recv(512)
            c.got += b
            c.out = self.reply(c)
            if c.out is None and (not b or len(c.got) >= LINE):
                self.drop(c)            # hung up halfway, or goes on and on
        else:
            c.out = c.out[c.sock.send(c.out):]
            if not c.out and c.file:
                c.out = c.file.read(1024)
            if not c.out:
                self.drop(c)
        c.heard = self.hub.now()
        return True

    def reply(self, c):
        """The answer to what c said, or None while some of the request is still to come."""
        g = c.got
        if g[:4] != b"GET " and g[:5] != b"POST ":
            i = g.find(b"\n")
            return None if i < 0 else self.json(g[:i])
        i = g.find(b"\r\n\r\n")
        if i < 0:
            return None
        if g.split(b" ", 2)[1].split(b"?")[0] != b"/":
            return self.http("404 Not Found", "text/plain", b"")
        if g[:4] == b"GET ":
            try:
                c.file = open(self.page, "rb") if isinstance(self.page, str) else io.BytesIO(self.page)
            except OSError:
                return self.http("404 Not Found", "text/plain", b"page.html is missing beside the server.")
            n = c.file.seek(0, 2)
            c.file.seek(0)
            return (HTTP % ("200 OK", "text/html; charset=utf-8", n)).encode()
        n = 0
        for h in g[:i].lower().split(b"\r\n"):
            if h.startswith(b"content-length:"):
                n = int(h[15:])
        if len(g) < i + 4 + n:
            return None
        return self.http("200 OK", "application/json", self.json(g[i + 4:i + 4 + n]))

    def http(self, status, kind, body):
        return (HTTP % (status, kind, len(body))).encode() + body

    def json(self, b):
        try:
            q = json.loads(b)
        except (ValueError, RuntimeError):      # (RuntimeError: nested too deep)
            q = None
        return json.dumps(self.hub.answer(q)).encode() + b"\n"

    def close(self):
        for c in list(self.open):
            self.drop(c)
        for s in self.ears:
            shut(s)


def own_network(wifi, name, password):
    """A board opens a WiFi network of its own. Gives the board's address there, which is also
    the gateway of everyone who joins: that is where the game looks first."""
    wifi.WLAN(wifi.WLAN.IF_STA).active(False)
    ap = wifi.WLAN(wifi.WLAN.IF_AP)
    ap.active(True)
    ap.config(ssid=name, key=password, security=wifi.WLAN.SEC_WPA_WPA2)
    return ap.ifconfig()[0]


def iphone():
    """Is this an iPhone or an iPad? uname says iPhone15,2 or iPad13,4 there."""
    try:
        import os
        return os.uname().machine[:2] == "iP"
    except Exception:                           # Windows, or a board
        return False


def addresses():
    """Where a phone or a computer can be reached, as far as it can tell, its own hotspot first. That
    one shows nowhere but in the list of interfaces. An iPhone has it only while a guest is there,
    but it is always the same. Last the way out: to ask for a way to another device sends nothing."""
    out = []
    try:
        import fcntl
        ask = 0xC0206921 if sys.platform in ("darwin", "ios") else 0x8915       # SIOCGIFADDR
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        for _, name in socket.if_nameindex():
            try:
                r = fcntl.ioctl(s.fileno(), ask, name.encode() + bytes(40 - len(name)))
                out.append(".".join(str(b) for b in r[20:24]))
            except OSError:                     # this one has none
                pass
        s.close()
    except Exception:                           # Windows, or a system that keeps it to itself
        pass
    out = [a for a in out if a.startswith(("192.168.", "172.20.10."))]
    if iphone() and "172.20.10.1" not in out:
        out.insert(0, "172.20.10.1")
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9))
        a = s.getsockname()[0]
        if a not in out:
            out.append(a)
    except OSError:
        pass
    s.close()
    return out


def show_here(url):
    """iOS stops an app that is not on the screen, and this server with it. So the page opens in the
    app that the server runs in: a-Shell has a browser of its own."""
    if iphone():
        print("The page opens here as well. Swipe from the left edge to come back to this text.")
        try:
            import subprocess
            subprocess.Popen(["internalbrowser", url])
        except Exception:                       # an a-Shell without it
            pass


def beside(name):
    """A file in the folder that this one lies in, with Windows' slashes or the others."""
    return __file__[:max(__file__.rfind("/"), __file__.rfind("\\")) + 1] + name


def main(name, password, level, page=None):
    """Run the server until somebody stops it. On a board it has a WiFi network of its own; the
    port can be chosen on a phone's or a computer's command line. page: the page for browsers, if it
    doesn't lie beside this file."""
    try:
        ports = [int(a) for a in sys.argv[1:2]] or [PORT]
        if not 0 < ports[0] < 65536:
            raise ValueError
    except ValueError:
        sys.exit("The port has to be a number up to 65535, for example 5000.")
    try:
        import network
        where = [own_network(network, name, password)]
        ports.append(80)                # there a browser needs no more than the address
        print("WiFi network:", name, " password:", password)
    except ImportError:
        where = addresses()
    clock = getattr(time, "monotonic", time.time)
    try:
        srv = Server(Hub(level, lambda n: random.getrandbits(30) % n, lambda: int(clock())), ports,
                     page or beside("page.html"))
    except OSError as e:
        sys.exit("Port %d can't be had: %s. If a server is running already, stop it with Ctrl-C, or put "
                 "another port behind the command, for example 5000." % (ports[0], e))
    print("Dustbound link server", data.VERSION, "is running.",
          "Everyone fights at level %d." % level if level else "Critters fight at their own level.")
    print("On the PicoCalc: START, then LINK. In a phone's browser:")
    for a in where or ["ADDRESS"]:
        print("  http://" + a + ("" if 80 in srv.ports else ":%d" % srv.ports[0]))
    if not where:
        print("  (ADDRESS: what that phone's WiFi details call router or gateway)")
    show_here("http://127.0.0.1:%d/" % srv.ports[0])
    try:
        while True:
            try:
                srv.step()
            except MemoryError as e:    # a board that is full: it forgets who is silent, then there is room
                print("Skipped a step:", repr(e))
    except KeyboardInterrupt:
        srv.close()
        print("Stopped.")
