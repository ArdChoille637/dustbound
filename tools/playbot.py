#!/usr/bin/env python3
"""Bots that play Dustbound to find bugs: many games at once, live in your browser.

    python3 tools/playbot.py                        # as many games as the computer has cores (12 at most)
    python3 tools/playbot.py --games 16
    python3 tools/playbot.py --headless --minutes 2 # no page, a summary at the end
    python3 tools/playbot.py --replay <report.json> # press the keys of a bug report again

Every game is a process of its own that runs the real code in apps/dbound on the stand-ins the host
tests use (tests/stubs), with a card in memory: no PicoCalc, no simulator and no save of yours is
touched. The bots take turns at four ways to play: "story" goes where no bot has been yet, with easy
wins; "fighter" does the same without them; "chapter" starts at one of the CHEATS page's chapters;
"masher" presses anything at any moment. What no game has seen yet draws them (the idea comes from
github.com/PWhiddy/PokemonRedExperiments, whose own code can only read a Game Boy cartridge).

They watch for: errors, screens nobody gets out of, places without a way out, fights that never end,
text off the screen, saves that don't come back as they were. Each new one is written to
playbot-reports/ with every key pressed since the start, so --replay plays it again.

This proves the rules and the screens, never memory or speed: it is Python on a computer, and LINK is
left out (its own tests cover it). Standard library only."""
import argparse
import collections
import json
import multiprocessing as mp
import os
import queue
import random
import signal
import sys
import threading
import time
import traceback
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PORT = 4750
WAYS = ("story", "chapter", "masher", "fighter")
RUN_KEYS = {"story": 9000, "chapter": 5000, "masher": 4000, "fighter": 7000}    # key presses a run lasts
CHAPTERS = 12
KEYS = {"u": "up", "d": "down", "l": "left", "r": "right", "a": "a", "b": "b", "s": "start"}
CODE = {v: k for k, v in KEYS.items()}
STUCK = 500             # keys on one screen, or on one spot, before that counts as stuck
LONG_FIGHT = 1500       # keys in one fight
HANG_S = 30             # seconds one key press may take


class Hang(Exception):
    pass


# ================================================================ one game
class Screen:
    """Picoware's Draw for a bot: remembers what a frame is made of, for the page, and says when text
    runs off the screen."""
    def __init__(self, tell):
        self.tell = tell
        self.ops, self.shown = [], []
        self.bits = {}                      # tile pictures the page has not been sent yet
        self.sent = {}

    def _fill_rectangle(self, x, y, w, h, c):
        if (x, y) == (0, 0) and w >= 320 and h >= 320:
            self.ops = []
        self.ops.append((0, x, y, w, h, c))

    def _text(self, x, y, s, c, f):
        from dbound.ui import ADV
        if x < 0 or y < 0 or x + ADV[f] * len(s) > 320 + ADV[f] // 2 or y + (8, 12, 16, 20, 24)[f] > 320:
            self.tell("text off the screen", '"%s" at %d,%d' % (s, x, y))
        elif not s.isascii():
            self.tell("text that is not ASCII", repr(s))
        self.ops.append((1, x, y, s, c, f))

    def _bytearray(self, x, y, w, h, buf, *a):
        if not (0 <= x < 320 and 0 <= y < 320):         # (Picoware cuts off what runs over the far edges)
            self.tell("a picture off the screen", "%dx%d at %d,%d" % (w, h, x, y))
        k = self.sent.get(id(buf))
        if k is None or k[1] is not buf:
            k = self.sent[id(buf)] = ("%x" % zlib.crc32(bytes(buf)), buf)
            self.bits[k[0]] = bytes(buf).hex()
        self.ops.append((2, x, y, w, h, k[0]))

    def swap(self):
        if len(self.ops) < 40 and not (self.ops and self.ops[0][:5] == (0, 0, 0, 320, 320)):
            self.shown = self.shown + self.ops      # (a box drawn over what stands there)
            if len(self.shown) > 4000:
                self.shown = self.shown[-2000:]
        else:
            self.shown = self.ops
        self.ops = []

    def set_brightness(self, v):
        pass


class Game:
    """One run: the game, the keys pressed so far, and everything that looked wrong."""
    def __init__(self, setup, found):
        self.setup = setup                  # {"seed", "way", "chapter", "easy"}: with the keys, all of the run
        self.found = found                  # found(kind, what, detail)
        self.keys = []
        self.boot_ticks = 0
        import harness
        import utime
        from dbound import app as dapp, blackbox, menus, savefile, world
        self.h, self.utime, self.blackbox, self.world, self.savefile = harness, utime, blackbox, world, savefile
        utime.NOW[0] = 1000
        blackbox.collect = lambda: None     # (heap numbers mean nothing here, and cost time)
        blackbox.largest = lambda: 0
        blackbox.error = self.logged
        menus.Menus.open_link = lambda a: (a.say(["(no LINK for bots)"]), a.run_q())
        self.vm = harness.FakeVM()
        self.vm.draw = Screen(self.see)
        self.vm.storage.files["picoware/dustbound/options.json"] = json.dumps({"cheats": bool(setup.get("chapter"))})
        self.app = None
        self.dapp = dapp
        self.launch()
        self.told = set()

    def see(self, kind, what):
        """Something wrong on the screen: where it was drawn makes it one bug, not one per number in it."""
        f = sys._getframe(2)
        while f and "dbound" not in f.f_code.co_filename or f and f.f_code.co_filename.endswith("ui.py"):
            f = f.f_back
        at = "%s:%d" % (os.path.basename(f.f_code.co_filename), f.f_lineno) if f else "?"
        if (kind, at) not in self.told:
            self.told.add((kind, at))
            self.found(kind, at, what)

    def logged(self, where, e):
        tb = "".join(traceback.format_exception(type(e), e, e.__traceback__))
        self.found("error the game caught", "%s: %s" % (where, type(e).__name__), tb)

    def launch(self):
        self.told = set()
        if self.app is not None:
            self.app.stop()
        self.vm.backs = 0
        self.blackbox.begin(self.vm.storage)
        self.app = self.dapp.App(self.vm)
        self.app.fast = self.setup["way"] != "masher"
        self.app.redraw()

    def tick(self, c):
        """One frame. c: a key's letter, "." for none, "!" for the battery running low."""
        self.keys.append(c)
        if c == "!":
            self.vm.battery.percentage = 4
            c = "."
        self.h.tick(self.app, KEYS.get(c), 50)
        if self.vm.backs:                   # Back on the title: the game closed. Open it again.
            self.launch()

    def busy(self):
        a = self.app
        return a.anim is not None or a.hold_ms

    def press(self, key):
        self.tick(CODE[key])
        n = 0
        while self.busy():
            self.tick(".")
            n += 1
            if n > 3000:
                self.found("an animation that never ends", self.app.mode, "")
                raise Hang("animation")

    def begin(self):
        """To the setup's starting point: by the menus, as a player would."""
        a = self.app
        self.press("a")                     # NEW GAME
        self.read()
        ch = self.setup.get("chapter")
        if ch:
            a.open_cheats()
            a.sel["cheat"] = 0
            self.press("a")
            a.sel["pick"] = ch - 1
            self.press("a")
            self.read()
            if self.setup["seed"] % 2:      # half of them find a full bag
                from dbound import data
                for it in data.BAG:
                    a.w.bag[it] = 5
        a.w.easy = bool(self.setup.get("easy"))

    def read(self):
        for _ in range(400):
            if self.app.page is None and not self.busy():
                return
            self.press("a")

    def check_save(self):
        """Would this very moment come back from the card as it is?"""
        w = self.app.w
        if w is None or self.app.bt is not None:
            return
        import evaluate_save as ev
        d = json.loads(json.dumps(w.to_dict()))
        bad, _ = ev.check_save(json.loads(json.dumps(d)))
        for lv, text in bad:
            if "reach" in text and w.stats.get("cheats"):
                continue                    # (GO TO A PLACE goes where no road does)
            if lv == ev.ERR or text.startswith("loading then saving"):
                self.found("a save that doesn't hold up", "".join(c for c in text if not c.isdigit())[:90],
                           text + "\n" + json.dumps(d))
        if not all(0 <= m.hp <= m.maxhp for m in w.party + w.storage) or w.caps < 0 or len(w.party) > 6 \
                or any(n < 0 for n in w.bag.values()):
            self.found("numbers out of range", "party, bag or caps", json.dumps(d))


# ================================================================ the player
class Bot:
    """Decides the next key. seen: how often any bot saw each thing ("map:", "talk:", "npc:", ...)."""
    def __init__(self, game, seen, mark):
        self.g, self.seen, self.mark = game, seen, mark
        self.way = game.setup["way"]
        self.rnd = random.Random(game.setup["seed"])
        self.goal, self.tries, self.dull = None, 0, {}
        self.menu = self.here = self.fight = 0
        self.spot = self.mode = None
        self.pick = None

    def know(self, k):
        self.mark(k)
        self.seen[k] += 1

    def key(self):
        a = self.g.app
        w = a.w
        if a.page is not None:
            self.know_page(a)
            return "a"
        if a.mode != self.mode:
            self.mode, self.menu, self.pick = a.mode, 0, None
            self.know("screen:" + a.mode)
        self.menu += 1
        self.fight = self.fight + 1 if a.bt is not None else 0
        if self.way == "masher":
            return self.rnd.choice(("up", "down", "left", "right", "a", "a", "a", "b", "start"))
        if a.mode == "world" and w is not None:
            return self.walk(a, w)
        if a.mode == "talk" and a.tk is not None and a.tk.shown:
            return self.answer(a)
        if a.mode == "battle":
            return self.battle(a)
        if a.mode == "party" and a.pctx == "forced":
            return "down" if a.w.party[a.psel].fainted else "a"
        if a.mode == "yesno":
            if self.menu == 1:
                self.pick = self.rnd.random() < 0.7
            return "a" if (a.sel["yn"] == 0) == self.pick else "down"
        if a.mode == "title":
            return "down" if self.rnd.random() < 0.3 else "a"
        if self.menu > 60:                  # enough of this page
            return "b" if self.rnd.random() < 0.8 else self.rnd.choice(("a", "down", "start"))
        return self.rnd.choice(("a", "a", "a", "down", "down", "up", "left", "right", "b"))

    def know_page(self, a):
        if a.tk is not None and a.tk.node is not None:
            self.know("line:%s" % a.tk.node)

    def answer(self, a):
        """The answer fewest bots have given."""
        shown = a.tk.shown
        if self.pick is None or self.pick[0] is not shown:
            ks = ["talk:%s>%s" % (a.tk_head[1], c[2]) for c in shown]
            i = min(range(len(ks)), key=lambda i: (self.seen[ks[i]], self.rnd.random()))
            self.pick = (shown, i, ks[i])
        if a.tk_sel != self.pick[1]:
            return "down"
        self.know(self.pick[2])
        self.pick = None
        return "a"

    def battle(self, a):
        from dbound import data
        bt = a.bt
        if a.bstate == "menu":
            if self.menu <= 1 or self.pick is None or self.pick[0] != "do":
                r = self.rnd.random()
                want = 0
                if bt.trainer is None and r < 0.12:
                    want = 3
                elif r < 0.22:
                    want = 2
                elif r < 0.26:
                    want = 1
                self.pick = ("do", want)
            want = self.pick[1]
            if a.bsel == want:
                self.pick = None
                return "a"
            return "right" if (a.bsel ^ want) & 1 else "down"
        if a.bstate == "moves":
            m = bt.p.mon
            if self.pick is None or self.pick[0] != "move" or self.pick[1] >= len(m.moves):
                def worth(i):
                    return (m.pp[i] > 0, data.MOVES[m.moves[i]][1] * self.rnd.uniform(0.5, 1))
                i = max(range(len(m.moves)), key=worth) if self.rnd.random() < 0.8 else self.rnd.randrange(len(m.moves))
                self.pick = ("move", i)
            if not any(m.pp) and self.menu > 40:
                return self.rnd.choice(("a", "b"))
            if a.msel != self.pick[1]:
                return "down"
            if "aim" in a.w.flags and self.rnd.random() < 0.2:
                return "right"
            self.pick = None
            return "a"
        return "a"

    # ---- on the map
    def paths(self, w):
        """{cell: (the cell before it, the key)} for everywhere you can walk without leaving the map."""
        DIRS = self.g.world.DIRS
        was = {(w.px, w.py): None}
        todo = collections.deque(was)
        warps = w.m["warps"]
        while todo:
            x, y = todo.popleft()
            for d, (dx, dy) in DIRS.items():
                a, b = x + dx, y + dy
                if w.tile(a, b) == " v<>"["udlr".find(d[0])]:
                    a, b = a + dx, b + dy
                if (a, b) in was or w.blocked(a, b) or w.bad_air(a, b) or w.tile(a, b) in "v<>":
                    continue
                if w.tile(a, b) == ":" and "lamp" not in w.flags:
                    continue
                was[(a, b)] = ((x, y), d)
                if (a, b) not in warps:
                    todo.append((a, b))
        return was

    def goals(self, w, was):
        """Everything on this map worth a walk: [(how stale, steps don't matter, kind, cell to stand on, key)]"""
        DIRS = self.g.world.DIRS
        out = []

        def beside(x, y, name, far=True):
            for d, (dx, dy) in DIRS.items():
                for k in (1, 2):
                    if k == 2 and w.tile(x - dx, y - dy) != "C":
                        break
                    c = (x - dx * k, y - dy * k)
                    if c in was and c not in w.m["warps"]:
                        out.append((name, c, d))
                        return
        for (x, y), wp in w.m["warps"].items():
            open_ = len(wp) < 5 or w.allows(wp[4])
            if (x, y) in was:
                out.append(("%s:%s>%s" % ("map" if open_ else "gate", w.map, wp[0]), (x, y), None))
        for n in w.npcs:
            if "shy" not in n:
                beside(n["x"], n["y"], "npc:%s:%s" % (w.map, n["id"]))
        for (x, y) in w.m["items"]:
            if w.item_at(x, y):
                beside(x, y, "item:%s:%d:%d" % (w.map, x, y))
        for (x, y) in list(w.m["signs"]) + list(w.m.get("locks", ())):
            beside(x, y, "sign:%s:%d:%d" % (w.map, x, y))
        for y in range(w.h):
            for x in range(w.w):
                if w.tile(x, y) in "Pz":
                    beside(x, y, "use:%s:%s" % (w.map, w.tile(x, y)))
        return out

    def walk(self, a, w):
        if self.rnd.random() < 0.012:
            return "start"
        was = self.paths(w)
        here = (w.map, w.px, w.py)
        if self.goal is None or self.goal[0] != w.map or self.tries > 160:
            if self.goal is not None:
                self.dull[self.goal[1]] = self.dull.get(self.goal[1], 0) + 1
            gs = self.goals(w, was)
            hurt = w.party and sum(m.hp for m in w.party) * 2 < sum(m.maxhp for m in w.party)

            def stale(g):
                k = 3 * self.dull.get(g[0], 0) + min(self.seen[g[0]], 40) / 4 + self.rnd.random() * 2
                if hurt and (g[0].startswith("use:") and g[0].endswith("z") or "doc" in g[0]):
                    k -= 5
                return k
            if not gs or self.rnd.random() < 0.04:
                cells = [c for c in was if c != here[1:] and c not in w.m["warps"]]
                if not cells:
                    return self.rnd.choice(("up", "down", "left", "right", "a"))
                gs = [("stroll", self.rnd.choice(cells), None)]
            self.goal = (w.map,) + min(gs, key=stale)
            self.tries = 0
        self.tries += 1
        _, name, cell, face = self.goal
        if (w.px, w.py) == cell and face is None:       # (a stroll's end; a warp would have moved us)
            self.goal = None
            return self.rnd.choice(("a", "up", "down", "left", "right"))
        if (w.px, w.py) == cell:
            if w.face != face:
                return face                             # (it only turns us: something stands there)
            self.reached(name)
            return "a"
        if cell not in was:                             # somebody walked into the way, or it is a gate
            self.tries += 20
            return self.rnd.choice(("up", "down", "left", "right"))
        c = cell
        while was[c][0] != (w.px, w.py):
            c = was[c][0]
        if c == cell and face is None:
            self.reached(name)
        return was[c][1]

    def reached(self, name):
        self.dull[name] = self.dull.get(name, 0) + 1
        self.know(name)
        self.goal = None

    # ---- what is wrong
    def watch(self):
        """After each key: is this run still going anywhere?"""
        a = self.g.app
        w = a.w
        spot = (a.mode, w and (w.map, w.px, w.py), w and len(w.flags), a.bt is not None, a.page is None)
        self.here = self.here + 1 if spot == self.spot else 0
        self.spot = spot
        if self.menu == STUCK * 2 and a.mode not in ("world", "battle", "title") and self.way != "masher":
            self.g.found("a screen nobody gets out of", a.mode, "")
            return False
        if self.fight == LONG_FIGHT and self.way != "masher":
            self.g.found("a fight that never ends", "%s vs %s" % (a.bt.p.mon.species, a.bt.e.mon.species), "")
            return False
        if w is None or a.mode != "world" or a.page is not None or a.q:
            return True
        if self.here == STUCK and self.way != "masher":
            was = self.paths(w)
            if not any(c in was for c in w.m["warps"]):
                self.g.found("a place without a way out", w.map, "at %d,%d" % (w.px, w.py))
                return False
        return True


def play(setup, seen, mark, found, show, pause=lambda: None, limit=0):
    """One run from start to end. -> the Game."""
    g = None

    def tell(kind, what, detail):
        found({"kind": kind, "what": what, "detail": detail, "setup": setup,
               "keys": "".join(g.keys) if g else "", "where": where(g)})

    def late(*_):
        raise Hang("one key took more than %d seconds" % HANG_S)
    if hasattr(signal, "SIGALRM"):
        signal.signal(signal.SIGALRM, late)
        signal.alarm(HANG_S)
    try:
        g = Game(setup, tell)
        g.begin()
        bot = Bot(g, seen, mark)
        n = limit or RUN_KEYS[setup["way"]]
        last, had = None, set()
        for i in range(n):
            if hasattr(signal, "SIGALRM"):
                signal.alarm(HANG_S)
            if setup["way"] == "masher" and bot.rnd.random() < 0.6:
                g.tick(CODE[bot.key()])             # (in the middle of whatever is moving)
            else:
                g.press(bot.key())
            if i == n // 2 and setup["seed"] % 5 == 0:
                g.tick("!")
            w = g.app.w
            if w is not None and w.map != last:
                last = w.map
                mark("been:" + last)
            if w is not None:
                for f in w.flags - had:
                    if f[:5] in ("beat:", "note:") or f == "end":
                        mark(f)
                had |= w.flags
            if i % 1500 == 1499:
                g.check_save()
            show(g, i, n)
            pause()
            if not bot.watch():
                break
        g.check_save()
    except Exception as e:
        tb = traceback.extract_tb(e.__traceback__)
        at = [f for f in tb if "dbound" in f.filename] or tb
        tell("a crash" if not isinstance(e, Hang) else "a freeze",
             "%s in %s:%d" % (type(e).__name__, os.path.basename(at[-1].filename), at[-1].lineno),
             traceback.format_exc())
    finally:
        if hasattr(signal, "SIGALRM"):
            signal.alarm(0)
    return g


def where(g):
    try:
        a = g.app
        return "%s, %s" % (a.w.map if a.w else "title", a.mode)
    except Exception:
        return ""


def paths():
    for p in (HERE, os.path.join(ROOT, "apps"), os.path.join(ROOT, "tests", "stubs")):
        if p not in sys.path:
            sys.path.insert(0, p)


def setup_for(run, seed):
    way = WAYS[run % len(WAYS)]
    s = {"seed": seed + run, "way": way, "easy": way == "story" or (way == "chapter" and run % 3 > 0)}
    if way == "chapter" or (way == "masher" and run % 8 > 3):
        s["chapter"] = (run // 4) % CHAPTERS + 1
    return s


def worker(slot, runs, news, out, delay, seed):
    """A process: one run after another, until the parent goes away."""
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    paths()
    seen = collections.Counter()
    last = [0.0, 0.0, 0]                # when the page got a frame and the totals, frames counted so far
    fresh = collections.Counter()

    def totals(g):
        """What this run saw since the last time, for the page and the other bots."""
        ks = g.keys[last[2]:]
        last[2] = len(g.keys)
        out.put(("news", slot, dict(fresh), sum(1 for k in ks if k in KEYS), len(ks) * 50))
        fresh.clear()

    def show(g, i, n):
        now = time.time()
        if now - last[1] > 3:
            last[1] = now
            totals(g)
        if now - last[0] < 0.12:
            return
        last[0] = now
        d = g.vm.draw
        w = g.app.w
        bits, d.bits = d.bits, {}
        try:
            out.put_nowait(("frame", slot, {"ops": d.shown, "way": g.setup["way"], "chapter": g.setup.get("chapter"),
                                            "map": w.map if w else "Title", "mode": g.app.mode, "i": i, "n": n,
                                            "run": g.setup["run"], "lv": max([m.level for m in w.party] or [0]) if w else 0},
                            bits))
        except queue.Full:
            d.bits.update(bits)

    def pause():
        while delay.value < 0:
            time.sleep(0.1)
        if delay.value:
            time.sleep(delay.value)
    while True:
        with runs.get_lock():
            run = runs.value
            runs.value += 1
        while True:
            try:
                seen.update(news.get_nowait())
            except queue.Empty:
                break
        last[2] = 0
        setup = setup_for(run, seed)
        setup["run"] = run
        g = play(setup, seen, lambda k: fresh.update((k,)), lambda b: out.put(("bug", slot, b)), show, pause)
        if g is not None:
            totals(g)
        out.put(("done", slot))


# ================================================================ all of them
class Farm:
    def __init__(self, games, seed, out, delay):
        self.reports = out
        self.ctx = mp.get_context("spawn")
        self.runs = self.ctx.Value("i", 0)
        self.delay = self.ctx.Value("d", delay)
        self.out = self.ctx.Queue(400)
        self.news = [self.ctx.Queue() for _ in range(games)]
        self.seed = seed
        self.seen = collections.Counter()
        self.bugs, self.frames, self.bits = {}, {}, []
        self.have = set()
        self.done = self.keys = self.ms = 0
        self.t0 = time.time()
        self.lock = threading.Lock()
        self.procs = [None] * games
        paths()
        import harness                      # noqa: F401 (it mounts the maps)
        from dbound import data, world
        maps = world.all_maps()
        self.total = {"been:": len(maps), "beat:": len({n["id"] for m in maps.values() for n in m["npcs"] if "team" in n}),
                      "note:": len(data.NOTES)}
        for i in range(games):
            self.start(i)

    def start(self, i):
        self.procs[i] = self.ctx.Process(target=worker, args=(i, self.runs, self.news[i], self.out, self.delay, self.seed),
                                         daemon=True)
        self.procs[i].start()

    def step(self):
        try:
            m = self.out.get(timeout=0.2)
        except queue.Empty:
            m = None
        with self.lock:
            if m is None:
                for i, p in enumerate(self.procs):
                    if not p.is_alive():            # (the interpreter itself went down)
                        self.bug(i, {"kind": "a crash", "what": "the process ended (%s)" % p.exitcode, "detail": "",
                                     "setup": {}, "keys": "", "where": ""})
                        self.start(i)
            elif m[0] == "frame":
                self.frames[m[1]] = m[2]
                for k, v in m[3].items():
                    if k not in self.have:
                        self.have.add(k)
                        self.bits.append((k, v))
            elif m[0] == "bug":
                self.bug(m[1], m[2])
            elif m[0] == "done":
                self.done += 1
            else:
                self.keys += m[3]
                self.ms += m[4]
                self.seen.update(m[2])
                for q in self.news:
                    q.put(m[2])

    def bug(self, slot, b):
        k = b["kind"] + " | " + b["what"]
        if k in self.bugs:
            self.bugs[k]["times"] += 1
            return
        b["times"], b["slot"], b["at"] = 1, slot, time.time()
        os.makedirs(self.reports, exist_ok=True)
        b["file"] = "bug-%s-%x.json" % (time.strftime("%Y%m%d-%H%M%S"), zlib.crc32(k.encode()))
        with open(os.path.join(self.reports, b["file"]), "w") as f:
            json.dump({x: b[x] for x in ("kind", "what", "where", "detail", "setup", "keys")}, f, indent=1)
        self.bugs[k] = b

    def cover(self):
        out = {k: [sum(1 for s in self.seen if s.startswith(k)), n] for k, n in self.total.items()}
        out["talk:"] = [sum(1 for s in self.seen if s.startswith("talk:")), 0]
        out["end"] = [self.seen["end"], 0]
        return out

    def state(self, since):
        with self.lock:
            return {"frames": self.frames, "bits": self.bits[since:], "nbits": len(self.bits), "games": len(self.procs),
                    "done": self.done, "keys": self.keys, "ms": self.ms, "cover": self.cover(),
                    "t": int(time.time() - self.t0), "delay": self.delay.value, "reports": self.reports,
                    "bugs": [{x: b[x] for x in ("kind", "what", "where", "detail", "times", "slot", "file", "at")}
                             for b in self.bugs.values()]}

    def stop(self):
        for p in self.procs:
            p.terminate()
        for q in self.news + [self.out]:
            q.cancel_join_thread()          # (nobody reads them any more: don't wait at the end)

    def summary(self):
        c = self.cover()
        print("%d runs done, %d keys, %.1f hours of play in %d s" % (self.done, self.keys, self.ms / 3.6e6, time.time() - self.t0))
        print("maps %d of %d, trainers and bosses %d of %d, field notes %d of %d, answers given %d, endings %d" % tuple(
            c["been:"] + c["beat:"] + c["note:"] + [c["talk:"][0], c["end"][0]]))
        for b in sorted(self.bugs.values(), key=lambda b: -b["times"]):
            print("%4dx %s: %s (%s)  %s" % (b["times"], b["kind"], b["what"], b["where"], b["file"]))
        if not self.bugs:
            print("no bugs found")


def serve(farm, port):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    page = open(os.path.join(HERE, "playbot.html"), "rb").read()

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            u, _, q = self.path.partition("?")
            if u == "/":
                return self.give(page, "text/html; charset=utf-8")
            if u == "/state":
                return self.give(json.dumps(farm.state(int(q or 0))).encode(), "application/json")
            self.send_error(404)

        def do_POST(self):
            # (only this page may steer the bots: another site can't send this header here)
            u, _, q = self.path.partition("?")
            if self.headers.get("X-Playbot") != "1" or u != "/speed":
                return self.send_error(403)
            farm.delay.value = max(-1.0, min(1.0, float(q or 0)))
            self.give(b"{}", "application/json")

        def give(self, b, kind):
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(b)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(b)

        def log_message(self, *a):
            pass
    for p in range(port, port + 20):
        try:
            s = ThreadingHTTPServer(("127.0.0.1", p), H)
            break
        except OSError:
            continue
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return "http://127.0.0.1:%d/" % p


def replay(path):
    """Press a report's keys again, and stop where it went wrong. -> True when it went wrong again."""
    paths()
    with open(path) as f:
        b = json.load(f)
    print("%s: %s (%s), %d frames" % (b["kind"], b["what"], b["where"], len(b["keys"])))
    again = []

    def found(kind, what, detail):
        if (kind, what) == (b["kind"], b["what"]):
            again.append(detail)
    g = Game(b["setup"], found)
    try:
        g.begin()
        for c in b["keys"][len(g.keys):]:
            g.tick(c)
            if again:
                break
        else:
            g.check_save()
    except Exception as e:
        again.append(traceback.format_exc())
        print(type(e).__name__)
    print(again[0] if again else "it did not go wrong this time")
    if g.app.w:
        print("at %s %d,%d, screen %s" % (g.app.w.map, g.app.w.px, g.app.w.py, g.app.mode))
    return bool(again)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--games", type=int, default=max(2, min(12, os.cpu_count() or 4)), help="how many at once")
    ap.add_argument("--seed", type=int, default=0, help="where the runs' dice start (default: the clock)")
    ap.add_argument("--minutes", type=float, default=0, help="stop after so long (default: go on)")
    ap.add_argument("--headless", action="store_true", help="no page: full speed, a summary at the end")
    ap.add_argument("--no-open", action="store_true", help="don't open the browser")
    ap.add_argument("--out", default=os.path.join(ROOT, "playbot-reports"), help="where the bug reports go")
    ap.add_argument("--port", type=int, default=PORT)
    ap.add_argument("--replay", metavar="REPORT", help="press the keys of a bug report again")
    a = ap.parse_args()
    if a.replay:
        return 0 if replay(a.replay) else 1
    farm = Farm(a.games, a.seed or int(time.time()) % 10 ** 6 * 1000, a.out, 0 if a.headless else 0.06)
    if not a.headless:
        url = serve(farm, a.port)
        print("%d games are on, watch them at %s\nStop them with Ctrl-C. Bug reports go to %s" % (a.games, url, a.out))
        if not a.no_open:
            import webbrowser
            webbrowser.open(url)
    try:
        while not a.minutes or time.time() - farm.t0 < a.minutes * 60:
            farm.step()
    except KeyboardInterrupt:
        pass
    farm.stop()
    farm.summary()
    return 0


if __name__ == "__main__":
    if os.environ.get("PYTHONHASHSEED") != "0":     # a replay needs the same order in sets
        os.environ["PYTHONHASHSEED"] = "0"
        os.execv(sys.executable, [sys.executable] + sys.argv)
    sys.exit(main())
