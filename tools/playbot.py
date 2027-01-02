#!/usr/bin/env python3
"""Bots that play Dustbound to find bugs: many games at once, live in your browser.

    python3 tools/playbot.py                        # as many games as the computer has cores (12 at most)
    python3 tools/playbot.py --games 16
    python3 tools/playbot.py --headless --minutes 2 # no page, a summary at the end
    python3 tools/playbot.py --replay <report.json> # press the keys of a bug report again

Every game is a process of its own that runs the real code in apps/dbound on the stand-ins the host
tests use (tests/stubs), with a card in memory: no PicoCalc, no simulator and no save of yours is
touched. Click a game for that bot's own page: heat maps of where it spent its time and fought and
lost, its level, its critters and what it did. File, Save and Close: a saved run (playbot-saves/)
can be opened later, and the bots go on counting from there. There are four ways to play: "learner",
half of the runs, plays fair and gets better with every run (see Brain; what they learned stays in
playbot-saves/brain.json, delete it to start from nothing); "story" goes where no bot has been yet,
with easy wins; "chapter" starts at one of the CHEATS page's chapters; "masher" presses anything at
any moment. What no game has seen yet draws them (the idea comes from
github.com/PWhiddy/PokemonRedExperiments, whose own code can only read a Game Boy cartridge).

With --best (or the page's button) only the learners' best players play, and each wants 100% of one
playthrough: every place, trainer, critter, note, person, sign, item, job, commune and the ending, run
after run, with a NEW GAME+ for what exists only there. Every run that ends is a line of JSON in
playbot-saves/runs/ (record() says what stands in it).

They watch for: errors, screens nobody gets out of, places without a way out, fights that never end,
text off the screen, saves that don't come back as they were. Each new one is written to
playbot-reports/ with every key pressed since the start, so --replay plays it again.

This proves the rules and the screens, never memory or speed: it is Python on a computer, and LINK is
left out (its own tests cover it). Standard library only."""
import argparse
import collections
import gzip
import json
import multiprocessing as mp
import os
import queue
import random
import shutil
import signal
import sys
import threading
import time
import traceback
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PORT = 4750
WAYS = ("learner", "chapter", "full", "story", "learner", "masher", "learner", "full")
RUN_KEYS = {"story": 9000, "chapter": 5000, "masher": 4000, "fighter": 7000, "learner": 7000,     # key presses a run lasts
            "full": 12000, "complete": 12000}              # (the next "full" run goes on from there, through NEW GAME+ after NEW GAME+)
CHAPTERS = 12
KEYS = {"u": "up", "d": "down", "l": "left", "r": "right", "a": "a", "b": "b", "s": "start"}
CODE = {v: k for k, v in KEYS.items()}
CODE["^"] = "^"         # no key: save, switch off, and on again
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
        from dbound import app as dapp, blackbox, data, menus, savefile, world
        self.data = data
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
        self.step, self.said = 0, []        # the bot's keys so far, and its answers: (key, who asked, what it said)
        self.dapp = dapp
        self.vm.storage.files.update(json.loads(json.dumps(setup.get("files", {}))))       # (the card of the run before)
        if setup.get("from"):               # (practice: from where another run got to)
            savefile.write(self.vm.storage, json.loads(json.dumps(setup["from"])))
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
        if self.setup.get("genes") or self.setup["way"] == "full":      # (they soon found out that the options can turn CHEATS on)
            a = self.app
            a.open_cheats = lambda: (a.say(["(no CHEATS for this bot)"]), a.run_q())
        draw, left = self.app.ow.draw, [0]

        def seldom(*a, **k):
            """The map is most of a run's pictures, and at full speed nobody can follow them."""
            left[0] = 0 if self.every == 1 or left[0] >= self.every - 1 else left[0] + 1
            if not left[0]:
                draw(*a, **k)
        self.app.ow.draw = seldom
        self.app.redraw()

    why = "its keys were used up"           # ... or what else ended the run
    end = None                              # how things stood then, for the log
    far = None                              # a "full" run's round, and how much was done in it
    card = None                             # a "full" run's files at its end, for the next one
    every = 1                               # of so many pictures of the map, one is drawn

    def tick(self, c):
        """One frame. c: a key's letter, "." for none, "!" for the battery running low, "^" for a save
        and a restart of the game."""
        self.keys.append(c)
        a = self.app
        if c == "^":
            if a.w is not None and a.mode == "world" and a.bt is None:
                a.do_save()
            return self.launch()
        if a.w is not None and self.setup["way"] == "full":     # (every NEW GAME+ and CONTINUE turns it off)
            a.w.easy = bool(self.setup.get("easy"))
        if c == "!":
            self.vm.battery.percentage = 4
            c = "."
        self.h.tick(self.app, KEYS.get(c), 50)
        if self.vm.backs:                   # Back on the title: the game closed. Open it again.
            self.launch()

    bot = None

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
        self.press("a")                     # NEW GAME, or CONTINUE for a practice run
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
    land = None                             # all maps, once somebody asks
    def __init__(self, game, seen, mark):
        self.g, self.seen, self.mark = game, seen, mark
        self.way = game.setup["way"]
        self.rnd = random.Random(game.setup["seed"])
        self.goal, self.tries, self.dull = None, 0, {}
        self.menu = self.here = self.fight = 0
        self.spot = self.mode = None
        self.sit = None                     # at the gambling tables (gamble)
        self.pick, self.route = None, {}    # route: {cell on the way to the goal: (the next one, the key)}
        self.genes, self.whim = None, False     # (a Learner's)
        self.been = {}                      # map -> how often it set out from there
        self.n = self.over = 0              # keys so far, and those since the ending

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
        if self.way == "full":
            k = self.round(a, w)
            if k:
                return k
        if a.mode == "world" and w is not None:
            return self.walk(a, w)
        if a.mode == "talk" and a.tk is not None and a.tk.shown:
            return self.answer(a)
        if a.mode == "battle":
            return self.battle(a)
        if self.genes and a.bt is not None:
            k = self.pages(a)
            if k:
                return k
        if a.mode == "party" and a.pctx == "forced":
            return "down" if a.w.party[a.psel].fainted else "a"
        if a.mode == "gamble":
            return self.gamble(a)
        if a.mode == "yesno":
            if self.menu == 1:
                self.pick = self.rnd.random() < 0.7
            return "a" if (a.sel["yn"] == 0) == self.pick else "down"
        if a.mode == "title":
            return "down" if self.rnd.random() < 0.3 else "a"
        if self.menu > 60:                  # enough of this page
            return "b" if self.rnd.random() < 0.8 else self.rnd.choice(("a", "down", "start"))
        return self.rnd.choice(("a", "a", "a", "down", "down", "up", "left", "right", "b"))

    def gamble(self, a):
        """A sitting at the tables: one game, a stake that suits the purse, and up again before it is all gone."""
        from dbound import gamble as gm
        p = a.k_gamble.__self__
        caps = a.w.caps
        if isinstance(p, gm.Bank):          # the box: what it needs on the road stays with it
            out = caps < 300 and a.w.stats.get("bank", 0) > 0
            if not out and caps < 1500:
                return "b"
            return "down" if p.sel != int(out) else "a" if p.AMOUNTS[p.stake] == 1000 else "right"
        if self.sit is None or self.sit[0] is not p:
            self.sit = (p, self.rnd.randrange(3), caps, self.rnd.randrange(5, 25), a.w.stats.get("bet:n", 0))
        _, game, had, rounds, n = self.sit
        up = a.w.stats.get("bet:n", 0) - n >= rounds or caps * 2 < had or p.most() < 0
        if p.state == "pick":
            return "b" if up else "a" if p.sel == game else "down"
        if p.state == "hand":
            i = int(gm.total(p.mine)[0] >= 17)
            return "a" if p.sel == i else "right"
        if p.state == "bet":
            if gm.STAKES[p.stake] * 20 < caps and p.stake < p.most():
                return "right"
            return "down" if p.g and self.rnd.random() < .5 else "a"
        return "b" if up else "a"

    def round(self, a, w):
        """The whole game, over and over: after the ending a while longer, then NEW GAME+. The game is also
        switched off and on again every now and then, and all three saves are used. -> a key, or None"""
        if a.mode == "title":
            items = a.title_items()
            want = next(i for i in ("NEW GAME+", "CONTINUE", "NEW GAME") if i in items)
            if "SAVES" in items and self.rnd.random() < .02:
                want = "SAVES"
            return "a" if items[a.sel.get("title", 0)] == want else "down"
        if a.mode == "slots":               # (SAVES, or which save a NEW GAME+ may replace)
            return self.rnd.choice(("down", "a", "b") if a.why == "title" else ("down", "a"))
        if a.mode == "slot":                # (never ERASE: that would be the end of this playthrough)
            return "a" if a.slot_items()[a.sel["slot"]] == "COPY" else self.rnd.choice(("down", "b"))
        if w is None or a.mode != "world" or a.q or not w.party:
            return None
        self.over += "end" in w.flags
        if self.over > 5000 or self.rnd.random() < .0005:
            self.over = 0
            return "^"

    def know_page(self, a):
        if a.tk is not None and a.tk.node is not None:
            self.know("line:%s" % a.tk.node)

    def answer(self, a):
        """The answer fewest bots have given."""
        shown = a.tk.shown
        if self.pick is None or self.pick[0] is not shown:
            ks = ["talk:%s>%s" % (a.tk_head[1], c[2]) for c in shown]
            i = min(range(len(ks)), key=lambda i: (self.dull.get(ks[i], 0) // 3, self.seen[ks[i]], self.rnd.random()))
            self.pick = (shown, i, ks[i])
        if a.tk_sel != self.pick[1]:
            return "down"
        self.know(self.pick[2])
        self.g.said.append((self.g.step,) + tuple(self.pick[2][5:].split(">", 1)))
        if not self.genes:                  # (a learner has counted it already)
            self.dull[self.pick[2]] = self.dull.get(self.pick[2], 0) + 1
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
                while w.tile(a, b) == "i" and not w.blocked(a + dx, b + dy) and (a + dx, b + dy) not in warps:
                    a, b = a + dx, b + dy       # (as world.slide does)
                if (a, b) in was:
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
                elif w.tile(x, y) == "I":
                    beside(x, y, "use:%s:I%d_%d" % (w.map, x, y))
        return out

    def walk(self, a, w):
        if self.rnd.random() < (self.genes["menu"] if self.genes else 0.012):
            return "start"
        here = (w.map, w.px, w.py)
        if self.goal is not None and self.goal[0] == w.map and self.tries <= 160 and here[1:] in self.route:
            c, key = self.route[here[1:]]   # still on the way that was found: is it free?
            if not (w.blocked(*c) or w.bad_air(*c)):
                self.tries += 1
                if c == self.goal[2] and self.goal[3] is None:
                    self.reached(self.goal[1])
                return key
        self.route = {}
        was = self.paths(w)
        if self.goal is None or self.goal[0] != w.map or self.tries > 160:
            if self.goal is not None:
                self.dull[self.goal[1]] = self.dull.get(self.goal[1], 0) + 1
            gs = self.goals(w, was)
            hurt = w.party and sum(m.hp for m in w.party) * 2 < sum(m.maxhp for m in w.party)

            def stale(g):
                if self.genes:
                    return -self.worth(g[0], hurt)
                k = 3 * self.dull.get(g[0], 0) + min(self.seen[g[0]], 40) / 4 + self.rnd.random() * 2
                if hurt and (g[0].startswith("use:") and g[0].endswith("z") or "doc" in g[0]):
                    k -= 5
                return k
            if not gs or self.rnd.random() < (self.genes["stroll"] if self.genes else 0.04):
                cells = [c for c in was if c != here[1:] and c not in w.m["warps"]]
                if not cells:
                    return self.rnd.choice(("up", "down", "left", "right", "a"))
                gs = [("stroll", self.rnd.choice(cells), None)]
            self.whim = bool(self.genes) and self.rnd.random() < self.genes["whim"]
            g = self.compass(w, gs) if self.way == "full" and self.rnd.random() < .5 else None
            self.goal = (w.map,) + (g or min(gs, key=stale))
            self.whim = False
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
            self.route[was[c][0]] = (c, was[c][1])
            c = was[c][0]
        if c == cell and face is None:
            self.reached(name)
        return was[c][1]

    def compass(self, w, gs):
        """Somebody who plays the whole game has the story's next step in mind: the nearest place where
        somebody is left to beat, or where this run has not been. -> the goal that leads there, or None"""
        if Bot.land is None:
            Bot.land = self.g.world.all_maps()
        self.been[w.map] = self.been.get(w.map, 0) + 1
        todo, first, best = collections.deque([(w.map, 0)]), {w.map: None}, None
        while todo:
            k, far = todo.popleft()
            left = any("team" in n and "beat:" + n["id"] not in w.flags for n in Bot.land[k]["npcs"])
            if k != w.map and (left or k not in self.been):
                c = far + 4 * self.been.get(k, 0)       # (not for ever to one who can't be met yet)
                if best is None or c < best[0]:
                    best = (c, first[k])
            for v in Bot.land[k]["warps"].values():
                if v[0] not in first and (len(v) < 5 or w.allows(v[4])):
                    first[v[0]] = first[k] or v[0]
                    todo.append((v[0], far + 1))
        if best:
            return next((g for g in gs if g[0] == "map:%s>%s" % (w.map, best[1])), None)

    def worth(self, name, hurt):
        return 0

    def reached(self, name):
        self.dull[name] = self.dull.get(name, 0) + 1
        self.know(name)
        self.goal, self.route = None, {}

    # ---- what is wrong
    def watch(self):
        """After each key: is this run still going anywhere?"""
        a = self.g.app
        w = a.w
        spot = (a.mode, w and (w.map, w.px, w.py), w and len(w.flags), a.bt is not None, a.page is None)
        self.here = self.here + 1 if spot == self.spot else 0
        self.spot = spot
        if self.menu == STUCK * 2 and a.mode == self.mode and a.mode not in ("world", "battle", "title") and self.way != "masher":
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


# ================================================================ learning
BOSSES = ("vex", "volta", "brine", "quill", "sura", "dell", "brack", "ash", "rook", "vane", "harrow", "sabine",
          "crowe", "maddox", "cinder")      # the story, one after the other: a run's score is mostly these
GENES = {                                   # a player's habits: (at the start, least, most)
    "value": (4.0, .1, 10),                 # going where it paid off before
    "curio": (2.0, .1, 60),                 # ... where few have tried
    "fresh": (4.0, .1, 60),                 # ... where this run has not been
    "dull": (2.0, .1, 30),                  # not doing the same again
    "care": (8.0, .1, 80),                  # to the clinic when hurt
    "hurt": (.5, .05, .95),                 # what counts as hurt (HP left)
    "grass": (1.0, .1, 30),                 # training in the tall grass
    "whim": (.12, .03, .5),                 # doing something on a whim, whatever came of it before
    "stroll": (.015, .001, .3),              # walking about for no reason
    "menu": (.003, .0005, .1),              # opening the menu on the road
    "fuss": (15.0, 3, 80),                  # keys spent on a page before leaving it
    "try": (.2, .01, .8),                   # trying another move than the best one
    "heal": (.35, .02, .9),                 # HP left when it takes a stim in a fight
    "snare": (.3, .01, .95),                # throwing a snare at something wild
    "flee": (.1, .005, .9),                 # running from something wild when hurt
}


class Brain:
    """What the learners know together, and who among them did well. Three things are learned, none of
    them told: `ways`, what came of going somewhere, talking to someone or giving an answer at that point
    of the story and with a team that strong (the points made soon after, against what is usual then);
    `hits`, how hard each move hits each critter; and `pool`, the habits (GENES) of the best players,
    whose children, a little changed, play the next runs.
    `doors` holds the furthest anyone got, one save for each part of the story. Half of the runs practise
    from there, so that the bots also learn what comes after a boss that few have beaten. Only runs from
    the very start count for the scores."""
    POOL, WAYS = 40, 120000

    def __init__(self):
        self.ways, self.hits = {}, {}       # key -> [times, mean]
        self.usual = {}                     # the same for a point of the story, whatever was done
        self.doors = {}                     # bosses beaten -> [how strong the team is and what it did, the save]
        self.pool = []                      # [[genes, times, mean score]]
        self.top = None                     # [its mean score, ways, usual, hits]: the memory that played best
        self.runs = 0
        self.best = 0
        self.lately = []                    # the scores since the memory was last compared with the best one
        self.curve, self.each, self.now = [], 20, [0, 0]    # [runs, mean score] of every so many runs

    def pack(self):
        return {k: getattr(self, k) for k in ("ways", "usual", "doors", "hits", "pool", "runs", "best", "curve", "each", "now", "top", "lately")}

    def unpack(self, d):
        for k in self.pack():
            if k in d:                      # (an older memory lacks the newest)
                setattr(self, k, d[k])
        for v in self.doors.values():       # (they were counted in another way once)
            v[0] = self.far(sum(sorted((m["l"] for m in v[1]["party"]), reverse=True)[:3]), v[1]["flags"])
        for p in self.pool:                 # (a habit added since)
            p[0] = {k: p[0].get(k, g[0]) for k, g in GENES.items()}
        return self

    def play(self):
        """All that a bot needs of it."""
        return dict(self.pack(), top=None, lately=[])

    @staticmethod
    def note(table, key, x, least):
        m = table.setdefault(key, [0, 0.0])
        m[0] += 1
        m[1] += (x - m[1]) * max(least, 1 / m[0])       # (never settled for good: the players change)

    LONG = 150                              # runs before the memory is judged

    def judge(self):
        """Learning can also go wrong for a while: then back to the memory that played best. -> did it?"""
        if len(self.lately) < self.LONG:
            return False
        mean = sum(self.lately) / len(self.lately)
        self.lately = []
        if self.top is None or mean >= self.top[0]:
            self.top = [mean] + [{k: list(v) for k, v in t.items()} for t in (self.ways, self.usual, self.hits)]
            return False
        if mean > self.top[0] - 30:         # (luck alone makes that much)
            return False
        self.top[0] -= 5                    # (it may have been lucky then)
        self.ways, self.usual, self.hits = ({k: list(v) for k, v in t.items()} for t in self.top[1:])
        return True

    def rank(self, p):
        return p[2] - 60 / p[1] ** .5       # (one lucky run is not yet a good player)

    def champion(self, rnd):
        """The habits of one of the best players, as they are: of those who proved it in five runs or more."""
        top = sorted([p for p in self.pool if p[1] >= 5] or self.pool, key=self.rank, reverse=True)[:8]
        return dict(rnd.choice(top)[0]) if top else {k: g[0] for k, g in GENES.items()}

    def breed(self, rnd):
        """The next run's habits: a good player once more, or a child of two."""
        if len(self.pool) < 8:
            return self.change({k: g[0] for k, g in GENES.items()}, rnd, .5) if self.pool else {k: g[0] for k, g in GENES.items()}
        top = sorted(self.pool, key=self.rank, reverse=True)
        if rnd.random() < .3:
            return dict(rnd.choice(top[:8])[0])
        a, b = (min(rnd.randrange(len(top)) for _ in range(3)) for _ in range(2))
        return self.change({k: (top[a] if rnd.random() < .5 else top[b])[0][k] for k in GENES}, rnd, .25)

    @staticmethod
    def change(genes, rnd, much):
        import math
        for k, (_, lo, hi) in GENES.items():
            if rnd.random() < .4:
                genes[k] = round(max(lo, min(hi, genes[k] * math.exp(rnd.gauss(0, much)))), 4)
        return genes

    @staticmethod
    def joy(flags):
        """New kinds of critters and finished jobs: no part of the score, but worth going back for."""
        return sum(6 for f in flags if f[:4] == "own:") + sum(20 if f[5:11] == "census" else 6 for f in flags if f[:5] == "done:")

    @classmethod
    def far(cls, lv, flags):
        """How good a place to practise from: more by what was done than by levels, or they only train."""
        return lv // 3 + cls.joy(flags)

    def door(self, rnd):
        """A save to practise from, more often a late one; None as long as there is none."""
        ks = sorted(self.doors, key=int)
        return self.doors[ks[max(rnd.randrange(len(ks)) for _ in range(2))]][1] if ks else None

    def learn(self, genes, score, ways, hits, doors, real=True):
        """One finished run. real: from the very start, not practice."""
        gains, usual = {}, {}               # (a run has one voice for each thing, however often it did it:
        for at, k, when, x in ways:         # else a few runs that go in circles drown out all others)
            part = at.split(".")[0]         # at: "bosses beaten.how strong"
            u = "%s.%d" % (part, when)
            usual.setdefault(u, []).append(x)
            for key in (part + "|" + k, at + "|" + k):
                gains.setdefault(key, []).append(x - self.usual.get(u, (0, x))[1])
        for table, new in ((self.usual, usual), (self.ways, gains)):
            for k, xs in new.items():
                self.note(table, k, sum(xs) / len(xs), .004)    # (.02 was the last 50 runs only: the
                                        # start of the story was forgotten faster than it was learned)
        least = 2
        if len(self.ways) > self.WAYS:      # (what hardly anyone ever did goes first)
            while len(self.ways) > self.WAYS * 3 // 4:      # (a good part at once, not a little after every run)
                self.ways = {k: v for k, v in self.ways.items() if v[0] >= least}
                least += 1
        for k, x in hits:
            self.note(self.hits, k, x, .05)
        for k, (team, save) in doors.items():
            if k not in self.doors or team > self.doors[k][0]:
                self.doors[k] = [team, save]
        if not real:
            return
        for p in self.pool:
            if p[0] == genes:
                p[1] += 1
                p[2] += (score - p[2]) * max(.1, 1 / p[1])
                break
        else:
            self.pool.append([genes, 1, float(score)])
            if len(self.pool) > self.POOL:
                self.pool.remove(min(self.pool, key=self.rank))
        self.runs += 1
        self.lately.append(score)
        self.best = max(self.best, score)
        self.now[0] += 1
        self.now[1] += score
        if self.now[0] >= self.each:
            self.curve.append([self.runs, round(self.now[1] / self.now[0], 1)])
            self.now = [0, 0]
            if len(self.curve) >= 240:      # (two points become one)
                c = self.curve
                self.curve = [[b[0], round((a[1] + b[1]) / 2, 1)] for a, b in zip(c[::2], c[1::2])]
                self.each *= 2


class Learner(Bot):
    """A player with habits (genes) and the brain all learners share."""
    LATE = 7                                # bosses: before that, kinds and jobs only kept them from the story
    SOON = 400                              # keys: how far ahead "what came of it" looks

    def __init__(self, game, seen, mark, brain):
        super().__init__(game, seen, mark)
        self.brain, self.genes = brain, game.setup["genes"]
        self.score, self.stage, self.n = None if game.setup.get("from") else 0, 0, 0
        self.maps, self.lv, self.doors = set(), 0, {}
        self.joy = None                     # what feels good but is no part of the score: new kinds, jobs
        self.was = None                     # what the score was last counted from
        self.did, self.points = [], []      # (key press, what), (key press, points)
        self.hits = []
        self.item = None                    # what it opened the bag for
        self.sure, self.asked, self.no = None, 0, set()     # items the game refuses in this fight
        self.blow = None                    # the move just used: (key, the other critter, its HP then)

    # ---- how good is this run?
    def count(self):
        w = self.g.app.w
        self.n += 1
        if w is None:
            return
        lv = sum(sorted((m.level for m in w.party), reverse=True)[:3])
        now = (len(w.flags), w.map, lv, len(w.party))
        if now == self.was:
            return
        self.was = now
        self.stage = sum("beat:" + b in w.flags for b in BOSSES)
        self.lv = lv
        joy = Brain.joy(w.flags)
        far = Brain.far(lv, w.flags)
        if self.stage and w.party and self.g.app.mode == "world" and self.g.app.bt is None and (
                str(self.stage) not in self.doors or far > self.doors[str(self.stage)][0]):
            self.doors[str(self.stage)] = (far, json.loads(json.dumps(w.to_dict())))
        if self.joy is not None and joy > self.joy and self.stage >= self.LATE:
            self.points.append((self.n, joy - self.joy))
        self.joy = joy if self.joy is None else max(joy, self.joy)
        self.maps.add(w.map)
        s = 100 * self.stage + 10 * (sum(f[:5] == "beat:" for f in w.flags) - self.stage) + 3 * len(self.maps) \
            + 2 * sum(f[:5] == "note:" for f in w.flags) + 3 * lv + 300 * ("end" in w.flags)
        if self.score is None:              # (what a practice run was given is not its own doing)
            self.score = s
        if s > self.score:                  # (starting over takes nothing away, and gives nothing)
            self.points.append((self.n, s - self.score))
            self.score = s

    def lessons(self):
        """What the run taught: ([(where in the story, way, when, points soon after)],
        [(move and critter, share of its HP)], the saves to practise from)"""
        import math
        out, soon, j, at = [], 0.0, len(self.points) - 1, self.n
        for n, team, k in reversed(self.did):
            soon *= math.exp((n - at) / self.SOON)
            while j >= 0 and self.points[j][0] >= n:
                soon += self.points[j][1] * math.exp((n - self.points[j][0]) / self.SOON)
                j -= 1
            at = n
            out.append((team, k, n // 700, round(soon, 2)))
        return out[::-1], self.hits, self.doors

    def key(self):
        self.count()
        a = self.g.app
        if a.page is None and a.mode == self.mode and self.menu > self.genes["fuss"] and a.bt is None and a.mode not in ("world", "talk", "battle", "title", "yesno", "party", "starter"):
            self.menu += 1
            return "b" if self.rnd.random() < .8 else "a"
        return super().key()

    # ---- where to go, what to say
    def at(self):
        return "%d.%d" % (self.stage, self.lv // 8)

    def known(self, name):
        """(times tried, points it brought): with a team this strong, helped out by all teams at this point."""
        n, x = self.brain.ways.get("%s|%s" % (self.at(), name), (0, 0.0))
        m, y = self.brain.ways.get("%d|%s" % (self.stage, name), (0, 0.0))
        return m, (n * x + 4 * y * m / (m + 2)) / (n + 4)

    def worth(self, name, hurt=False):
        n, soon = self.known(name)
        g, dull = self.genes, self.dull.get(name, 0)
        if name.startswith("talk:"):        # (it pays once)
            soon = soon / (1 + 3 * dull) if soon > 0 else soon - dull
        soon = 0 if self.whim else max(soon, -2)        # (a bad name must not stick to a thing for ever)
        v = g["value"] * soon + g["curio"] / (n + 1) ** .5 - g["dull"] * dull ** .5 + (g["fresh"] if not dull else 0) + self.rnd.random() * 2
        if hurt and (name.startswith("use:") and name.endswith("z") or "doc" in name):
            v += g["care"]
        if name.startswith("train:"):
            v += g["grass"]
        return v

    def goals(self, w, was):
        out = super().goals(w, was)
        grass = [c for c in was if w.tile(*c) == "," and c != (w.px, w.py)]
        if grass and w.party:
            out.append(("train:" + w.map, self.rnd.choice(grass), None))
        return out

    def walk(self, a, w):
        if self.goal is not None and self.goal[1].startswith("train:") and (w.px, w.py) == self.goal[2]:
            self.reached(self.goal[1])
        return super().walk(a, w)

    def reached(self, name):
        self.did.append((self.n, self.at(), name))
        super().reached(name)

    def answer(self, a):
        shown = a.tk.shown
        if self.pick is None or self.pick[0] is not shown:
            ks = ["talk:%s>%s" % (a.tk_head[1], c[2]) for c in shown]
            i = max(range(len(ks)), key=lambda i: (-(self.dull.get(ks[i], 0) // 4), self.worth(ks[i])))
            self.pick = (shown, i, ks[i])
        if a.tk_sel == self.pick[1]:
            self.dull[self.pick[2]] = self.dull.get(self.pick[2], 0) + 1
            self.did.append((self.n, self.at(), self.pick[2]))
        return super().answer(a)

    # ---- fighting
    def felt(self, bt):
        """How much did the last move take off?"""
        if self.blow:
            k, foe, hp = self.blow
            self.blow = None
            self.hits.append((k, round(max(0, hp - max(0, foe.hp)) / foe.maxhp, 3)))

    def battle(self, a):
        from dbound import data
        bt, g = a.bt, self.genes
        if a.bstate == "menu":
            self.felt(bt)
            if self.pick is None or self.pick[0] != "do":
                m, r, want, item = bt.p.mon, self.rnd.random(), 0, None
                low = m.hp < g["heal"] * m.maxhp
                bag = [it for it in a.bag_rows() if data.ITEMS[it][1] in ("heal", "catch") and (id(bt), it) not in self.no]
                heals = [it for it in bag if data.ITEMS[it][1] == "heal"]
                snares = [it for it in bag if data.ITEMS[it][1] == "catch"]
                if low and heals:
                    want, item = 2, heals[0]
                elif bt.trainer is None and snares and r < (    # (a new kind: before a strong critter's one blow)
                        .9 if "own:" + bt.e.mon.species not in a.w.flags
                        and (bt.e.mon.hp * 2 < bt.e.mon.maxhp or m.level > bt.e.mon.level + 6)
                        else g["snare"] if len(a.w.party) < 6 else 0):
                    want, item = 2, snares[-1]
                elif bt.trainer is None and m.hp < g["hurt"] * m.maxhp and self.rnd.random() < g["flee"]:
                    want = 3
                self.pick = ("do", want, item)
            want = self.pick[1]
            if a.bsel == want:
                self.item = self.pick[2]
                self.pick = None
                return "a"
            return "right" if (a.bsel ^ want) & 1 else "down"
        if a.bstate == "moves":
            m, foe = bt.p.mon, bt.e.mon
            if self.pick is None or self.pick[0] != "move" or self.pick[1] >= len(m.moves):
                can = [i for i in range(len(m.moves)) if m.pp[i] > 0] or [0]

                def hard(i):
                    t, power = data.MOVES[m.moves[i]][:2]       # (never tried on it: what its page says)
                    for ft in data.SPECIES[foe.species][0]:
                        power = power * data.CHART[t].get(ft, 10) // 10
                    n, x = self.brain.hits.get(m.moves[i] + "|" + foe.species, (0, min(.5, power / 200)))
                    return x + .3 / (n + 1) ** .5
                self.pick = ("move", self.rnd.choice(can) if self.rnd.random() < g["try"] / 4 else max(can, key=hard))
            if a.msel != self.pick[1]:
                return "down"
            if m.moves[a.msel] in data.MOVES and m.pp[a.msel]:
                self.blow = (m.moves[a.msel] + "|" + foe.species, foe, foe.hp)
            self.pick = None
            return "a"
        return "a"

    def pages(self, a):
        """The bag and the party in a fight: straight to what it came for."""
        if a.mode == "bag" and a.bctx == "battle" and self.item:
            rows = a.bag_rows()
            if self.sure != (a.bt, self.item, a.w.bag.get(self.item)):
                self.sure, self.asked = (a.bt, self.item, a.w.bag.get(self.item)), 0
            self.asked += 1
            if self.asked > 60:             # the game won't have it (nobody snares Mother Magpie)
                self.no.add((id(a.bt), self.item))
                self.item = None
                return "b"
            if self.item not in rows:
                return "b"
            return "a" if a.sel.get("bag", 0) == rows.index(self.item) else "down"
        if a.mode == "party" and a.pctx == "item" and a.bt is not None:
            return "a" if a.psel == a.bt.p.active else "down"
        return None


class Finisher(Learner):
    """One of the best players, out to finish everything there is in one playthrough, over as many runs as
    that takes. It knows the land, as somebody with a good guide book would: each time it looks for the
    nearest thing that is still missing and that can be had now. The fights are its own (genes and hits)."""
    KINDS = ("places", "trainers", "critters", "notes", "people", "signs", "items", "jobs", "communes", "ending")
    all = {}                                # kind -> every name of it (see everything)
    rare = {}                               # wild one that stands somewhere -> its kinds
    late = {}                               # job -> who is gone once it is done: (kind, name)
    trees = {}                              # the talk trees read so far
    acts = {}                               # kind -> {name: the New Game+ round it is first to be had in}
    AGAIN, GIVE_UP = 60000, 250000          # keys without anything new: then NEW GAME+, or a new playthrough

    def __init__(self, game, seen, mark, brain):
        super().__init__(game, seen, mark, brain)
        Finisher.everything(game)
        d = game.setup.get("whole") or {}
        self.have = {k: set(d.get("have", {}).get(k, ())) for k in self.KINDS}
        self.total, self.last = d.get("keys", 0), d.get("last", 0)      # keys so far, and when something new came
        self.again = d.get("again", False)  # NEW GAME+ is next
        self.best, self.ng = d.get("best", 0), d.get("ng", 0)
        self.got = []                       # (key, kind, name): new in this run
        self.old = None                     # flags and place when they were last looked through
        self.touch = None                   # what the last key was about to talk to or read
        self.tried = collections.Counter()  # goals gone for in this run
        self.plan = None                    # (what it holds for, [(cost, name, kind, the goal tuple)])
        self.errand = None                  # what it came to a terminal or a shop for
        self.known_cells = {}
        self.over = None                    # "complete" or "stuck"

    @classmethod
    def everything(cls, game):
        """All there is to finish, from the game's own files."""
        from dbound import data
        from dbound.book import Book
        if Bot.land is None:
            Bot.land = game.world.all_maps()
        if not cls.all:
            st, people = game.vm.storage, [(k, n) for k, m in Bot.land.items() for n in m["npcs"]]
            cls.all = {
                "places": set(Bot.land), "trainers": {n["id"] for _, n in people if "team" in n}, "critters": set(data.SPECIES),
                "notes": {n[0] for n in data.NOTES}, "people": {n["name"] for _, n in people if "team" not in n and n["look"] != "prop"},
                "signs": {"%s:%d:%d" % (k, x, y) for k, m in Bot.land.items() for x, y in m["signs"]},
                "items": {"%s:%d:%d" % (k, x, y) for k, m in Bot.land.items() for x, y in m["items"]},
                "jobs": {ln.split("|")[0].strip() for ln in Book("talk.txt").block(st, "jobs")},
                "communes": {ln.split("|")[0].strip() for ln in Book("commune.txt").block(st, "sites")}, "ending": {"end"}}

            cls.acts = cls.rounds(game)
            for _, n in people:
                if "wild" in n:
                    cls.rare[n["id"]] = {t[0] for t in n["team"]}
                for c in n.get("if", "").split():
                    if c[:6] == "!done:":
                        cls.late.setdefault(c[6:], set()).add(("trainers", n["id"]) if "team" in n else ("people", n["name"]))

    @classmethod
    def rounds(cls, game):
        """The beginnings of New Game+ (talk.txt, @again1 to @again5): whose maps, people and things are first met
        in which round. Each is a few maps of its own; the ways out of them lead to a hidden door that opens from that
        round on."""
        from dbound import talk
        from dbound.converse import TALK
        out, k = {kind: {} for kind in cls.KINDS}, 0
        for k in range(1, 6):
            ops = talk.parse(TALK.block(game.vm.storage, "again%d" % k) or ["=start"])[0].values()
            todo = [t[3:].split(":")[0].replace("_", " ") for o in ops for op in o if op[0] == "x" for t in op[2] if t[:3] == "go."]
            while todo:
                name = todo.pop()
                if name in out["places"]:
                    continue
                out["places"][name], m = k, Bot.land[name]
                for n in m["npcs"]:
                    if "team" in n:
                        out["trainers"][n["id"]] = k
                    else:
                        out["people"][n["name"]] = k
                for kind in ("signs", "items"):
                    out[kind].update({"%s:%d:%d" % (name, x, y): k for x, y in m[kind]})
                for wp in m["warps"].values():      # (not out of its door)
                    if not any(lk[4] == "ng>=%d" % k for lk in Bot.land[wp[0]].get("locks", {}).values()):
                        todo.append(wp[0])
        return out

    def later(self, w):
        """Is all that is still missing first to be had in a later round?"""
        left = [self.acts[k].get(n, 0) for k, v in self.missing().items() for n in v]
        return bool(left) and min(left) > w.ng

    # ---- what is done
    def pack(self):
        return {"id": (self.g.setup.get("whole") or {}).get("id"), "have": {k: sorted(v) for k, v in self.have.items()}, "keys": self.total,
                "last": self.last, "again": self.again, "best": self.best, "ng": self.ng, "over": self.over}

    def complete(self):
        return {k: [len(self.have[k] & self.all[k]), len(self.all[k])] for k in self.KINDS}

    def missing(self):
        return {k: sorted(self.all[k] - self.have[k]) for k in self.KINDS if self.all[k] - self.have[k]}

    def add(self, kind, name):
        if name in self.all[kind] and name not in self.have[kind]:
            self.have[kind].add(name)
            self.got.append((self.g.step, kind, name))
            self.last = self.total

    FLAGS = {"beat": "trainers", "own": "critters", "note": "notes", "item": "items", "done": "jobs", "com": "communes"}

    def notice(self, a, w):
        """After every key: is something new done?"""
        self.total += 1
        if w is None:
            return
        if w.ng > self.ng:
            self.ng, self.again, self.last, self.best = w.ng, False, self.total, 0
        if self.touch:
            if a.page is not None or a.mode != "world" or a.bt is not None:
                self.add(*self.touch)
            self.touch = None
        now = (w, w.map, len(w.flags))
        if now != self.old:
            new = w.flags if self.old is None or self.old[0] is not w else set(w.flags) - self.hadf
            self.old, self.hadf = now, set(w.flags)
            self.add("places", w.map)
            for f in new:
                k, _, name = f.partition(":")
                if f == "end":
                    self.add("ending", "end")
                elif k in self.FLAGS:
                    self.add(self.FLAGS[k], name)
                    if k == "beat":         # (the same again in a NEW GAME+ is a step forward, too)
                        self.last = self.total
        lv = max([m.level for m in w.party] or [0])
        if lv > self.best:
            self.best, self.last = lv, self.total if lv < 75 else self.last
        late = self.total - self.last
        if self.got and self.got[-1][0] == self.g.step and not self.missing():
            self.over = "complete"
        elif late > self.GIVE_UP:
            self.over = "stuck"
        elif "end" in w.flags and not self.again and (late > self.AGAIN or self.got and self.got[-1][0] == self.g.step and self.later(w)):
            self.again = True
            self.last = self.total          # (time enough for the way there)

    # ---- the next key
    def key(self):
        a = self.g.app
        w = a.w
        self.notice(a, w)
        if a.page is None and a.mode not in ("world", "talk", "battle") and not (a.bt is not None):
            self.count()
            if a.mode != self.mode:
                self.mode, self.menu, self.pick = a.mode, 0, None
                self.know("screen:" + a.mode)
            self.menu += 1
            if self.menu > 150:             # (whatever it was after: out of here)
                self.errand = None
                return self.rnd.choice(("b", "b", "a", "down", "right"))
            return self.pages_out(a, w)
        k = super().key()
        if k == "a" and a.mode == "world" and a.page is None and a.bt is None and w is not None and not a.q:
            x, y = w.facing_xy()
            if w.tile(x, y) == "C":
                x, y = 2 * x - w.px, 2 * y - w.py
            n = w.npc_at(x, y)
            if n and "team" not in n and "drift" not in n:
                self.touch = ("people", n["name"])
            elif (x, y) in w.m["signs"]:
                self.touch = ("signs", "%s:%d:%d" % (w.map, x, y))
        return k

    def round(self, a, w):
        return None

    def to(self, a, what, i, n):
        """One key closer to row i (of n) of a list whose cursor is a.sel[what]."""
        at = a.sel.get(what, 0)
        return "a" if at == i else "down" if (i - at) % n <= n // 2 else "up"

    def pages_out(self, a, w):
        """Every page that is not the map, a talk or a fight: straight to what it came for."""
        m, err = a.mode, self.errand
        if m == "gamble":
            return self.gamble(a)
        if m == "title":
            items = a.title_items()
            want = "NEW GAME+" if self.again and "NEW GAME+" in items else "CONTINUE" if "CONTINUE" in items else "NEW GAME"
            return self.to(a, "title", items.index(want), len(items))
        if m == "slots":
            return self.rnd.choice(("down", "a", "a"))
        if m == "yesno":
            yes = "Give it up?" not in a.yn[1]          # (an open contract)
            return "a" if (a.sel["yn"] == 0) == yes else "down"
        if m == "starter":
            return "a" if self.rnd.random() < .4 else "right"
        if m == "start" and err == "mail":
            from dbound import menus
            return self.to(a, "start", menus.START_ITEMS.index("DEX"), len(a.start_items()))
        if m == "dex" and err == "mail":
            return "right"
        if m in ("msgs", "term"):
            first = int(m == "term")
            if m == "msgs" and err != "mail":
                return "b"
            if first and err == "box":
                return self.to(a, "ix", 0, len(a.ix) + 1)
            good = [(self.entry(w, e), i) for i, e in enumerate(a.ix)]
            good = [g for g in good if g[0] > 0]
            if good:
                i = max(good)[1]
                k = self.to(a, "ix", i + first, len(a.ix) + first)
                if k == "a":
                    self.tried["entry:" + a.ix[i][0]] += 1
                return k
            self.errand = None
            return "b"
        if m in ("box", "boxsub"):
            return self.box(a, w)
        if m == "shopmenu":
            return self.to(a, "shopmenu", 0, 3) if self.buy(a, w) else "b"
        if m == "shop":
            b = self.buy(a, w)
            return self.to(a, "shop", a.stock().index(b[0]), len(a.stock()) + 1) if b else "b"
        if m == "qty":
            b = self.buy(a, w)
            return "up" if b and a.qty < min(b[1], w.caps // self.g.data.ITEMS[b[0]][0]) else "a"
        if m == "party" and a.pctx == "forced":
            return "down" if w.party[a.psel].fainted else "a"
        return "b"

    SNARES = ("Wire Snare", "Snare")

    def buy(self, a, w):
        """What it still wants here: (item, how many), or None."""
        stock, price = a.stock(), self.g.data.ITEMS
        if sum(w.bag.get(s, 0) for s in self.SNARES) < 8 and self.have["critters"] < self.all["critters"]:
            for s in self.SNARES:
                if s in stock and w.caps >= price[s][0] * 2:
                    return s, 10
        for it, n, rich in (("Field Kit", 4, 4000), ("Super Stim", 6, 1500)):
            if it in stock and w.bag.get(it, 0) < n and w.caps >= rich:
                return it, n

    def grows(self, species):
        """Would this one still grow into a kind that is missing?"""
        evo = self.g.data.SPECIES[species][-1]
        return bool(evo) and evo[1] not in self.have["critters"]

    def swap(self, w):
        """What to do at the storage: ("RELEASE" or "STORE" or "TAKE", which), or None."""
        from dbound import world
        if len(w.storage) >= world.BOX_MAX - 1:
            return "RELEASE", min(range(len(w.storage)), key=lambda i: (self.grows(w.storage[i].species), w.storage[i].level))
        in_party = {m.species for m in w.party}
        take = [i for i, m in enumerate(w.storage) if self.grows(m.species) and m.species not in in_party]
        if not take:
            return None
        if len(w.party) < world.PARTY_MAX:
            return "TAKE", max(take, key=lambda i: w.storage[i].level)
        strong = sorted(w.party, key=lambda m: -m.level)[:3]
        out = [i for i, m in enumerate(w.party) if not any(m is s for s in strong) and not self.grows(m.species)]
        return ("STORE", out[-1]) if out else None

    def box(self, a, w):
        do = self.swap(w) if self.errand == "box" else None
        if a.mode == "boxsub":
            acts = a.box_acts()
            return self.to(a, "boxsub", acts.index(do[0]), len(acts)) if do and do[0] in acts else "b"
        if not do:
            self.errand = None
            return "b"
        if a.btab != int(do[0] != "STORE"):
            return "right"
        return "a" if a.bcur[a.btab] == do[1] else "down" if a.bcur[a.btab] < do[1] else "up"

    # ---- talk: where does it lead?
    def tree(self, tid):
        if tid not in self.trees:
            from dbound import talk
            from dbound.converse import TALK
            self.trees[tid] = talk.parse(TALK.block(self.g.vm.storage, tid) or ["=start"])
        return self.trees[tid]

    def effect(self, w, t):
        """What one effect word of a talk is worth to somebody who wants everything."""
        k, _, v = t.partition(".")
        f = w.flags
        if k in ("job", "done", "fail"):
            if "done:" + v in f or "fail:" + v in f or (k == "job" and "job:" + v in f):
                return 0
            if k == "done" and v in self.late:      # (first whoever is only there until then)
                return -40 if any(n in self.all[k] - self.have[k] for k, n in self.late[v]) else 60
            return {"job": 30, "done": 60, "fail": -80}[k]
        if k == "note":
            return 40 * ("note:" + v not in f)
        if k == "join":
            return 20                           # (somebody to walk with)
        if k == "commune":
            return 60 * ("com:" + v not in f)
        if k == "pass":
            if v in self.rare and self.rare[v] - self.have["critters"]:
                return -50                          # (nobody snares one that was sent away)
            return 5 * ("beat:" + v not in f)       # (the fight gives more)
        if t[:6] in ("+beat:", "karma-"):
            return 5 if t[0] == "+" else -3
        if t[:1] == "+":
            return 15 * (t[1:] not in f)
        if t == "bank":
            return 25 * (w.caps >= 2500 or (w.caps < 300 and w.stats.get("bank", 0) > 0))
        if t == "contract":                 # (there is always another one: as many as a good player might do)
            return 12 * (w.stats.get("mark:done", 0) < 10 * w.ng + 10 and not any(x[:5] == "mark:" for x in f))
        return {"ending": -5 if "end" in f else 100, "go": -5, "fight": 15, "starter": 50 * (not w.party)}.get(k, 0)

    def ahead(self, nodes, node, w, seen=()):
        """The best that can come of a talk from this node on, as things stand."""
        from dbound import talk
        new, sum_ = [], 0
        try:
            while node in nodes and node not in seen:
                seen += (node,)
                ops, node = nodes[node], None
                for i, op in enumerate(ops):
                    if not talk.test(w, op[1]):
                        continue
                    if op[0] == "g":
                        node = op[2]
                        break
                    if op[0] == "x":
                        for t in op[2]:
                            sum_ += self.effect(w, t)
                            if t[:1] == "+" or t[:4] == "job.":
                                f = t[1:] if t[:1] == "+" else "job:" + t[4:]
                                if f not in w.flags:
                                    w.flags.add(f)
                                    new.append(f)
                        if "ending" in op[2] or "bank" in op[2] or any(t[:3] == "go." or t == "contract" or t[:8] == "commune." or t[:6] == "games." for t in op[2]):
                            return sum_
                    if op[0] == "c":
                        return sum_ + max([self.choice(nodes, c, w, seen) for c in ops[i:] if c[0] == "c" and talk.test(w, c[1])] or [0])
            return sum_
        finally:
            for f in new:
                w.flags.discard(f)

    def choice(self, nodes, c, w, seen=()):
        from dbound import talk
        return self.ahead(nodes, c[3] if not c[4] or talk.test(w, c[4]) else c[5], w, seen) if len(seen) < 24 else 0

    def gain(self, w, tid):
        nodes, first = self.tree(tid)
        return self.ahead(nodes, first, w)

    def entry(self, w, e):
        """A message or a terminal's page (reading it is no more than polite; what it leads to counts)."""
        tried = self.tried["entry:" + e[0]] - (w.stats.get("mark:done", 0) if e[0] == "contract" else 0)
        return self.gain(w, e[0]) + 2 * ("r:" + e[0] not in w.flags) - 20 * max(0, tried)

    def listed(self, w, bid):
        from dbound import talk
        from dbound.converse import TALK
        return talk.index(TALK.block(self.g.vm.storage, bid) or (), w)

    def answer(self, a):
        shown = a.tk.shown
        if self.pick is None or self.pick[0] is not shown:
            ks = ["talk:%s>%s" % (a.tk_head[1], c[2]) for c in shown]
            at = a.tk.node
            i = max(range(len(ks)), key=lambda i: self.choice(a.tk.nodes, shown[i], a.w, (at,)) - 12 * self.dull.get(ks[i], 0)
                    + 3 * (self.dull.get(ks[i], 0) == 0) + self.rnd.random())
            self.pick = (shown, i, ks[i])
        if a.tk_sel == self.pick[1]:
            self.dull[self.pick[2]] = self.dull.get(self.pick[2], 0) + 1
        return Bot.answer(self, a)

    # ---- fights
    def battle(self, a):
        bt, w = a.bt, a.w
        if a.bstate == "menu" and self.pick is None and bt.trainer is None and w.room():
            self.felt(bt)
            e, bag = bt.e.mon, [s for s in self.SNARES if w.bag.get(s, 0) and (id(bt), s) not in self.no]
            if bag and e.species not in self.have["critters"] and not (bt.big and "again" not in bt.fixed) and (
                    e.hp * 2 < e.maxhp or bt.p.mon.level > e.level + 4 or self.rnd.random() < .25):
                self.pick = ("do", 2, bag[0])
        return super().battle(a)

    # ---- where to
    def walk(self, a, w):
        if self.goal is None or self.goal[0] != w.map or self.tries > 160:
            if a.q or a.anim is not None:
                return "a"
            g = self.choose(a, w)
            if isinstance(g, str):
                return g
            self.goal, self.tries, self.route = (w.map,) + g, 0, {}
        if "levers" in w.m and self.goal[2] != (w.px, w.py):
            return self.levers(w)
        return super().walk(a, w)

    def states(self, s):
        """A puzzle map with levers, walked lever by lever from where s stands (map_check.solve)."""
        import map_check
        return map_check.solve(s.m, (s.px, s.py), [f for f in s.flags if f[:3] == "sw:"],
                               [(n["x"], n["y"]) for n in s.npcs] + [c for c in s.m["items"] if s.item_at(*c)])

    def levers(self, w):
        """The next key towards the goal, and if that takes a lever first, to the lever."""
        import map_check
        was = self.states(w)
        at = next((c for c in was if c[:2] == self.goal[2]), None)
        self.tries += 1
        if at is None:
            self.goal = None
            return self.rnd.choice(("up", "down", "left", "right"))
        keys = map_check.solution(was, at)
        if len(keys) == 1 and self.goal[3] is None:
            self.reached(self.goal[1])
        return "a" if keys[1:2] == ["a"] and w.face == keys[0] else keys[0]

    def paths(self, w):
        return {c[:2]: None for c in self.states(w)} if "levers" in w.m else super().paths(w)

    def reached(self, name):
        self.goal, self.route = None, {}
        self.know(name)

    def choose(self, a, w):
        """-> the next goal (name, cell, which way to face), or a key."""
        if self.again:                      # (the title has NEW GAME+)
            return "^"
        mail = [e for e in self.listed(w, "inbox") if self.entry(w, e) > 0]
        if mail and w.party:
            self.errand = "mail"
            return "start"
        was = self.paths(w)
        hurt = bool(w.party) and sum(m.hp for m in w.party) < .4 * sum(m.maxhp for m in w.party)
        snares = sum(w.bag.get(s, 0) for s in self.SNARES)
        top = max([m.level for m in w.party] or [0])
        k = (w.map, len(was), len(w.flags), w.hour(), w.sky(), top, hurt, snares > 0, w.caps // 200, len(w.party), len(w.storage), w.ng)
        if self.plan is None or self.plan[0] != k or self.rnd.random() < .02:
            self.plan = (k, self.look(a, w, was, hurt, snares, top))
        here = self.plan[1]
        if "end" in w.flags and not hurt and not any("drift" in n for n in w.npcs) and not any(c[2] != "train" and self.tried[c[1]] < (400 if c[2] == "critter" else 15) for c in here):
            self.again = True               # the rest is not to be had in this round
            return "^"
        if not here:
            return "stroll", self.rnd.choice([c for c in was if c not in w.m["warps"]] or [(w.px, w.py)]), None
        c = min(here, key=lambda c: c[0] + {"critter": .5, "train": 0, "heal": 5}.get(c[2], 60) * self.tried[c[1]] + self.rnd.random())
        name, cell, face = c[3]
        self.tried[c[1]] += 1 if c[1] == name else .05      # (there, or only a leg of the way)
        if c[1] != name:
            pass                            # (only the first leg of the way)
        elif c[2] in ("box", "terminal", "buy"):
            self.errand = c[2]
        if isinstance(cell, list):
            cell = self.rnd.choice(cell)
            if cell == (w.px, w.py):
                return self.rnd.choice(("up", "down", "left", "right"))
        return name, cell, face

    def look(self, a, w, was, hurt, snares, top):
        """Everything worth a walk from here, place by place, the nearest first: [(cost, name, kind, goal)]"""
        import copy
        out, done = [], {}                  # done: map -> [the cells of every part of it seen so far]
        todo = collections.deque([(w, was, 0, None)])
        done[w.map] = [was]
        while todo:
            s, was, far, first = todo.popleft()
            at = (s.px, s.py)
            for name, cell, face in Bot.goals(self, s, was):
                cost = 10 * far + (abs(cell[0] - at[0]) + abs(cell[1] - at[1])) / 4
                go = first or (name, cell, face)
                if face is None:            # a way out
                    if name[:4] != "map:":
                        continue
                    to, x, y, turn = s.m["warps"][cell][:4]
                    if to not in self.have["places"]:
                        out.append((cost, name, "place", go))
                    if any((x, y) in c for c in done.get(to, ())):
                        continue
                    t = copy.copy(s)
                    t.stats, t.party, t.tail = dict(w.stats), w.party, None
                    t.load_map(to, x, y, turn)
                    cells = self.cells(t)
                    done.setdefault(to, []).append(cells)
                    todo.append((t, cells, far + 1, go))
                    continue
                for kind, more in self.wants(s, name, hurt, snares, top):
                    out.append((cost + more, name, kind, go))
            grass = [c for c in was if s.tile(*c) == ","]
            if "mark:" + s.map in w.flags and not hurt and (s.map != w.map or s is w and not (w.tail and w.tail.mark)):
                out.append((10 * far, "mark:" + s.map, "trainer", first or ("stroll", [c for c in was if c not in s.m["warps"]], None)))
            if grass and w.party and not hurt:
                table = s.wild_table()
                name, go = "train:" + s.map, first or ("train:" + s.map, grass, None)
                new = sum(r for r, sp, _ in table if sp not in self.have["critters"])
                if new and snares and top + 6 > max(lv for _, _, lv in table):
                    out.append((10 * far + 60 / new ** .5, name, "critter", go))
                lv = sum(r * lv for r, _, lv in table) / max(1, sum(r for r, _, _ in table))
                if top < 80:
                    out.append((350 + 5 * far + 15 * abs(min(lv, 99) - (top - 3)), name + "+", "train", go))
        if hurt:
            heal = [c for c in out if c[2] == "heal"]
            return heal or out
        return out

    def cells(self, s):
        """paths(), remembered: it only changes with who stands where, locks, floods, gas and the lamp."""
        k = (s.map, s.px, s.py, "\n".join(s.rows), tuple(sorted((n["x"], n["y"]) for n in s.npcs)), "lamp" in s.flags,
             "gas" in s.m and s.allows(s.m["gas"]), tuple(s.item_at(*c) is None for c in s.m["items"]))
        k = hash(k)                         # (the rows themselves would fill the memory)
        if k not in self.known_cells:
            if len(self.known_cells) > 1500:
                self.known_cells.clear()
            self.known_cells[k] = self.paths(s)
        return self.known_cells[k]

    def wants(self, s, name, hurt, snares, top):
        """What for, and how much dearer than the way there: [(kind, more)]"""
        what, _, rest = name.partition(":")
        xy = tuple(map(int, rest.split(":")[1:])) if what in ("sign", "item") else None
        if what == "item":
            return [("item", 0)]
        if what == "sign":
            lk = s.m.get("locks", {}).get(xy)       # (a hidden door, too: a good guide book names them)
            if lk:
                return [("lock", 0)] if "open:%s:%d:%d" % ((s.map,) + xy) not in s.flags and s.allows(lk[4]) else []
            nid = s.m.get("notes", {}).get(xy)
            return [("sign", 0)] if rest not in self.have["signs"] or (nid and not s.has_note(nid)) else []
        if what == "use":
            if "_" in rest.rsplit(":", 1)[1]:       # (a lever: only on the way to something)
                return []
            if rest[-1] == "z":
                return [("heal", 0)] if hurt else []
            good = any(self.entry(s, e) > 0 for e in self.listed(s, s.m.get("terminal", "")))
            return [("terminal", 0)] * good + [("box", 10)] * bool(self.swap(s))
        n = next(n for n in s.npcs if n["id"] == rest.rsplit(":", 1)[1])
        if "drift" in n:                    # (they come by themselves; who a contract is about waits)
            return [("trainer", 0)] if n["id"] == "mark" and not hurt else []
        if "team" in n and not s.beaten(n):
            if "again" in n and not ("wild" in n and any(t[0] not in self.have["critters"] for t in n["team"])):
                return []
            foe = max(e[1] for e in n["team"]) + s.ng_levels()
            lost = s.stats.get("lost:" + n["id"], 0)
            return [("trainer", 5 * lost)] if s.party and top >= min(95, foe + 2 * min(lost, 4) - (len(n["team"]) < 2)) else []
        out = []
        if n.get("role") == "doc":
            if hurt or not s.party:
                out.append(("heal", 0))
            if n["id"] == "doc" and s.party and (s.doc_note() or (s.doc_gift() and s.room())):
                out.append(("gift", 0))
        if n.get("role") == "shop" and snares < 3 and s.caps >= 300 and self.have["critters"] < self.all["critters"]:
            out.append(("buy", 10))
        if "team" not in n and n["look"] != "prop" and n["name"] not in self.have["people"]:
            out.append(("person", 0))
        said = n.get("after") if "team" in n else n.get("talk")
        if isinstance(said, str) and self.gain(s, said) > 0:
            out.append(("talk", 0))
        return out


class Diary:
    """What a bot's run did, for its stats page: time, fights and losses on every tile, and the numbers.
    see() after every key; take() gives what is new since the last time."""
    COUNTS = ("win", "lose", "caught", "blackouts")

    def __init__(self):
        self.w = self.map = self.cell = None
        self.frames = self.flags = self.at = 0
        self.fighting = False
        self.bets = None                    # at the tables: the bets and the caps they sat down with
        self.now = None                     # the fight that is on: its line so far, and the keys, wins, losses and caps then
        self.ng = None                      # the New Game+ round it is in
        self.foe = None                     # the last trainer it stood against: (name, map, best level it had)
        self.was, self.had, self.maps = {}, set(), set()
        self.empty()

    def empty(self):
        self.cells = {}                     # (map, x, y) -> [ms, fights, losses]
        self.modes, self.keys, self.stats = collections.Counter(), collections.Counter(), collections.Counter()
        self.visits = collections.Counter()
        self.line, self.log = [], []
        self.foes = {}                      # (trainer, map) -> [won, lost, its best levels added up]
        self.moves, self.fights = [], []    # (key, place), and what fight() says

    def see(self, g, i, n):
        a = g.app
        w = a.w
        new = g.keys[self.frames:]
        self.frames = len(g.keys)
        for k in new:
            if k in KEYS:
                self.keys[KEYS[k]] += 1
        ms = 50 * len(new)
        self.modes["fight" if a.bt is not None else "talk" if a.page is not None else a.mode] += ms
        self.at = i
        if w is None:
            self.w = self.cell = None
            self.fighting = False
            return
        if w is not self.w:                 # a new game (a masher starts several), or CHEATS's chapter
            self.now = None
            self.w, self.map, self.flags = w, None, len(w.flags)
            if self.ng is not None and w.ng > self.ng:
                self.stats["round"] += 1
                self.log.append((i, "round", str(w.ng)))
            self.ng = w.ng
            self.was, self.had = {k: w.stats.get(k, 0) for k in self.COUNTS}, set(w.flags)
        if a.mode == "gamble" and self.bets is None:
            self.bets = (w.stats.get("bet:n", 0), w.caps)
        elif a.mode != "gamble" and self.bets is not None:
            n, caps = w.stats.get("bet:n", 0) - self.bets[0], w.caps - self.bets[1]
            if n:
                self.log.append((i, "bet", "%+d caps in %d bets, %s" % (caps, n, w.map)))
            self.bets = None
        if a.bt is not None and not self.fighting:
            self.tile(w)[1] += 1
            t = a.bt.trainer
            who = "Drifters" if t and "drift" in t else t and t["name"]     # (one name for all who follow you)
            self.foe = (who or "Wild critters", w.map, max([m.level for m in w.party] or [0]))
            e = a.bt.e.mon
            self.now = ([i, w.map, w.px, w.py, who or e.species, e.level, self.foe[2]],
                        len(g.keys), w.stats.get("win", 0), w.stats.get("lose", 0), w.caps)
        elif a.bt is None and self.now:
            line, keys, win, lose, caps = self.now      # (neither won nor lost: one of them ran, or it was caught)
            won = True if w.stats.get("win", 0) > win else False if w.stats.get("lose", 0) > lose else None
            self.fights.append(line + [won, sum(k in KEYS for k in g.keys[keys:]), w.caps - caps])
            self.now = None
        self.fighting = a.bt is not None
        for k in self.COUNTS:
            v = w.stats.get(k, 0)
            if v > self.was[k]:
                self.stats[k] += v - self.was[k]
                if k in ("win", "lose") and self.foe:
                    f = self.foes.setdefault(self.foe[:2], [0, 0, 0])
                    f[k == "lose"] += 1
                    f[2] += self.foe[2]
                if k == "lose" and self.cell:       # (it may have woken up in the clinic already)
                    self.cells.setdefault(self.cell, [0, 0, 0])[2] += v - self.was[k]
                    self.log.append((i, "lost", self.cell[0]))
                elif k == "caught" and (w.party or w.storage):
                    self.log.append((i, "caught", ""))
            self.was[k] = v
        self.tile(w)[0] += ms
        if w.map != self.map:
            self.moves.append((i, w.map))
            self.map = w.map
            self.visits[w.map] += 1
            if w.map not in self.maps:
                self.maps.add(w.map)
                self.log.append((i, "map", w.map))
        if len(w.flags) != self.flags:
            self.flags = len(w.flags)
            for f in sorted(set(w.flags) - self.had):
                if f[:5] in ("beat:", "note:") or f == "end":
                    self.stats[f[:4]] += 1
                    self.log.append((i, f[:4], f[5:]))
            self.had |= set(w.flags)
        if i % 50 == 0:
            self.line.append((i, max([m.level for m in w.party] or [0]), len(self.maps)))

    def tile(self, w):
        self.cell = (w.map, w.px, w.py)
        return self.cells.setdefault(self.cell, [0, 0, 0])

    def take(self):
        w = self.w
        d = {"cells": [k + tuple(v) for k, v in self.cells.items()], "modes": self.modes, "keys": self.keys,
             "stats": self.stats, "visits": self.visits, "foes": [k + tuple(v) for k, v in self.foes.items()], "line": self.line, "log": self.log, "i": self.at,
             "moves": self.moves, "fights": self.fights,
             "party": [(m.species, m.level, m.hp, m.maxhp, m.status or "") for m in w.party] if w else [],
             "caps": w.caps if w else 0}
        self.empty()
        return d


class Tally:
    """Diaries added up: one run's, all runs of one bot, or everybody's."""
    KEEP = ("maps", "modes", "keys", "stats", "best", "foes")

    def __init__(self):
        self.cells = {}                     # map -> {(x, y): [ms, fights, losses]}
        self.maps = {}                      # map -> [ms, visits, fights, losses]
        self.modes, self.keys, self.stats = collections.Counter(), collections.Counter(), collections.Counter()
        self.foes = {}                      # "trainer|map" -> [won, lost, levels]
        self.line, self.log, self.party = [], [], []
        self.caps = self.i = self.best = 0

    def add(self, d):
        for m, x, y, ms, f, lost in d["cells"]:
            c = self.cells.setdefault(m, {}).setdefault((x, y), [0, 0, 0])
            t = self.maps.setdefault(m, [0, 0, 0, 0])
            for a, k, v in ((c, 0, ms), (c, 1, f), (c, 2, lost), (t, 0, ms), (t, 2, f), (t, 3, lost)):
                a[k] += v
        for who, m, *v in d["foes"]:
            t = self.foes.setdefault(who + "|" + m, [0, 0, 0])
            for k in range(3):
                t[k] += v[k]
        for m, n in d["visits"].items():
            self.maps.setdefault(m, [0, 0, 0, 0])[1] += n
        for k in ("modes", "keys", "stats"):
            getattr(self, k).update(d[k])
        self.party, self.caps, self.i = d["party"], d["caps"], d["i"]
        self.best = max([self.best] + [p[1] for p in d["party"]] + [p[1] for p in d["line"]])

    def pack(self):
        d = {k: getattr(self, k) for k in self.KEEP}
        d["cells"] = {m: [n for k, v in c.items() for n in k + tuple(v)] for m, c in self.cells.items()}
        return d

    @classmethod
    def unpack(cls, d):
        t = cls()
        for k in cls.KEEP:
            v = d.get(k, {}) if k == "foes" else d[k]       # (older files have none)
            setattr(t, k, collections.Counter(v) if k in ("modes", "keys", "stats") else v)
        t.cells = {m: {(c[i], c[i + 1]): c[i + 2:i + 5] for i in range(0, len(c), 5)} for m, c in d["cells"].items()}
        return t

    def row(self):
        s = self.stats
        return {"ms": sum(self.modes.values()), "maps": len(self.maps), "lv": self.best, "win": s["win"],
                "lose": s["lose"], "beat": s["beat"], "note": s["note"], "caught": s["caught"], "end": s["end"], "round": s["round"],
                "presses": sum(self.keys.values())}


def play(setup, seen, mark, found, show, pause=lambda: None, limit=0, brain=None, every=lambda: 1):
    """One run from start to end. -> the Game (a learner's has its player as .bot)."""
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
        bot = g.bot = (Finisher if setup["way"] == "complete" else Learner)(g, seen, mark, brain or Brain()) if setup.get("genes") else Bot(g, seen, mark)
        n = limit or RUN_KEYS[setup["way"]]
        last, had, ng = None, set(), -1
        for i in range(n):
            g.step = i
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
                for f in set(w.flags) - had:
                    if f[:5] in ("beat:", "note:") or f == "end":
                        mark(f)
                had |= set(w.flags)
                if w.ng > ng >= 0 and setup["way"] in ("full", "complete"):       # (CHEATS can start one at once)
                    mark("round:%d" % w.ng)
                    had = set(w.flags)
                ng = w.ng
            if i % 1500 == 1499:
                g.check_save()
            show(g, i, n)
            g.every = every()
            pause()
            if not bot.watch():
                g.why = "stuck"
                break
            if setup["way"] == "complete" and bot.over:
                g.why = bot.over
                break
        g.check_save()
        g.end = ending(g)
        if setup["way"] in ("full", "complete"):
            g.far = (g.app.w.ng, len(g.app.w.flags)) if g.app.w else None
            g.tick("^")
            g.card = {k: v for k, v in g.vm.storage.files.items() if k.startswith("picoware/dustbound/save") or k.endswith("/options.json")}
    except Exception as e:
        tb = traceback.extract_tb(e.__traceback__)
        at = [f for f in tb if "dbound" in f.filename] or tb
        if g is not None:
            g.why = "a freeze" if isinstance(e, Hang) else "a crash"
            g.end = ending(g)
        tell("a crash" if not isinstance(e, Hang) else "a freeze",
             "%s in %s:%d" % (type(e).__name__, os.path.basename(at[-1].filename), at[-1].lineno),
             traceback.format_exc())
    finally:
        if hasattr(signal, "SIGALRM"):
            signal.alarm(0)
    return g


def ending(g):
    """How things stand, for the log of runs."""
    w = g.app.w
    if w is None:
        return {"map": None}
    return {"map": w.map, "xy": [w.px, w.py], "screen": g.app.mode, "round": w.ng, "finished": "end" in w.flags,
            "bosses": [b for b in BOSSES if "beat:" + b in w.flags], "caps": w.caps, "karma": w.karma,
            "bag": {k: n for k, n in w.bag.items() if n}, "played_ms": w.play_ms,
            "party": [{"name": m.species, "level": m.level, "hp": m.hp, "maxhp": m.maxhp, "moves": list(m.moves)} for m in w.party],
            "kinds": sum(f[:4] == "own:" for f in w.flags), "jobs": sum(f[:5] == "done:" for f in w.flags)}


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


def setup_for(run, seed, best=False):
    """best: only the learners' best players, each out to finish everything in one fair playthrough (Finisher)."""
    if best:
        return {"seed": seed + run, "way": "complete", "easy": False, "best": True}
    way, turn = WAYS[run % len(WAYS)], run // len(WAYS)
    s = {"seed": seed + run, "way": way, "easy": way == "story" or (way == "chapter" and turn % 3 > 0)}
    if way == "chapter" or (way == "masher" and turn % 2):
        s["chapter"] = turn % CHAPTERS + 1
    return s


def record(g, t, started, slot):
    """One run as a line of the log. maps: {place: [ms, visits, fights, lost]}; moves: [[key, place]]; fights:
    [[key, place, x, y, foe, its level, own best level, won (null: fled or caught), keys, caps won or lost]];
    talk: [[key, who, answer]]; events: [[key, kind, what]]; curve: [[key, best level, places]]."""
    s = g.setup
    save, r, now = s.get("from"), t.row(), g.end or {}
    last = {k: v for k, v in now.items() if k != "party"}
    b = g.bot if isinstance(g.bot, Finisher) else None      # (who wants everything: how much of it there is so far)
    return {"playthrough": s["whole"]["id"] if b else None, "complete": b and b.complete(), "missing": b and b.missing(), "over": b and b.over,
            "id": s.get("id"), "session": s.get("session"), "run": s["run"], "slot": slot, "mode": "best" if s.get("best") else "mixed",
            "started": round(started, 2), "secs": round(time.time() - started, 2), "way": s["way"], "chapter": s.get("chapter"),
            "practice": bool(save), "practice_bosses": sum("beat:" + b in save["flags"] for b in BOSSES) if save else None,
            "continues": s.get("files", {}).get("playbot/run"),     # ("full": the run whose card it took over)
            "easy": bool(s.get("easy")), "seed": s["seed"], "genes": s.get("genes"),
            "score": g.bot.score if s["way"] == "learner" and g.bot else None,
            "ms": r["ms"], "presses": r["presses"], "lv": r["lv"], "win": r["win"], "lose": r["lose"], "caught": r["caught"],
            "blackouts": t.stats["blackouts"], "beat": r["beat"], "note": r["note"], "end": r["end"], "round": now.get("round"),
            "rounds_started": r["round"], "why": g.why, "party": now.get("party"), "last": last,
            "maps": t.maps, "modes": t.modes, "keys": t.keys, "moves": t.moves, "fights": t.fights, "talk": g.said,
            "events": sorted(t.log + [(i, "got", "%s: %s" % (k, n)) for i, k, n in b.got]) if b else t.log, "curve": t.line}


def worker(slot, runs, news, out, delay, seed, best=None, session=None):
    """A process: one run after another, until the parent goes away. (An older parent, whose file was replaced
    while it ran, gives no best and no session, and knows nothing of the log of runs.)"""
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    paths()
    seen, brain = collections.Counter(), Brain()
    last = [0.0, 0.0, 0]                # when the page got a frame and the totals, frames counted so far
    fresh = collections.Counter()
    diary = [Diary(), 0.0]              # this run's, and when the page last got news of it
    whole = [None]                      # this run's, for the log
    still = [[None, 0], [None, 0]]      # how far they were, and for how many runs nothing came of it
    full, turn = [None] * 3, 0          # the playthroughs of the whole game: with easy wins, with real fights, and
                                        # one of the best players' ("complete")

    def tell(g):
        out.put(("diary", slot, {"run": g.setup["run"], "way": g.setup["way"], "chapter": g.setup.get("chapter"), "practice": bool(g.setup.get("from"))},
                 took(diary[0].take())))

    def took(d):
        whole[0].add(d)
        for k in ("line", "log", "moves", "fights"):
            getattr(whole[0], k).extend(d[k])
        return d

    def totals(g):
        """What this run saw since the last time, for the page and the other bots."""
        ks = g.keys[last[2]:]
        last[2] = len(g.keys)
        out.put(("news", slot, dict(fresh), sum(1 for k in ks if k in KEYS), len(ks) * 50))
        fresh.clear()

    def show(g, i, n):
        now = time.time()
        diary[0].see(g, i, n)
        if now - diary[1] > 1:
            diary[1] = now
            tell(g)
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
                                            "map": w.map if w else "Title",
                                            "xy": (w.px, w.py) if w else None, "mode": g.app.mode, "i": i, "n": n,
                                            "playthrough": (g.setup.get("whole") or {}).get("id"),
                                            "complete": g.bot.complete() if isinstance(g.bot, Finisher) else None,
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
                m = news.get_nowait()
                if isinstance(m, dict):
                    seen.update(m)
                elif m[0] == "brain":
                    brain.unpack(m[1])
                elif m[0] == "full":
                    full = m[1] + [None] * (3 - len(m[1]))
                else:
                    brain.learn(*m[1:])
            except queue.Empty:
                break
        last[2] = 0
        diary[0], whole[0], started = Diary(), Tally(), time.time()
        whole[0].moves, whole[0].fights = [], []
        top = bool(best is not None and best.value)
        setup = setup_for(run, seed, top)
        setup.update(run=run, session=session, id="%s-%06d" % (session, run))
        if setup["way"] == "learner":
            rnd = random.Random(setup["seed"] * 7 + 1)
            setup["genes"] = brain.breed(rnd)
            if run // len(WAYS) % 2:
                setup["from"] = brain.door(rnd)
        if setup["way"] == "full":
            turn = 1 - turn
            setup["easy"] = turn == 1
            if not setup["easy"]:
                setup["genes"] = brain.breed(random.Random(setup["seed"]))
            if full[turn]:
                setup["files"] = full[turn]
        if setup["way"] == "complete":
            setup["genes"] = brain.champion(random.Random(setup["seed"]))
            setup["whole"] = {"id": setup["id"]}
            if full[2]:
                setup["files"] = {k: v for k, v in full[2].items() if k != "playbot/whole"}
                setup["whole"] = full[2]["playbot/whole"]
        g = play(setup, seen, lambda k: fresh.update((k,)), lambda b: out.put(("bug", slot, b)), show, pause, brain=brain,
                 every=lambda: 1 if delay.value else 12)
        if setup["way"] == "full" and g is not None and g.card:
            full[turn] = dict(g.card, **{"playbot/run": setup["id"]})
            still[turn] = [g.far, still[turn][1] + 1 if g.far == still[turn][0] else 0]
            if still[turn][1] >= 10:        # (120,000 keys)
                if turn:
                    out.put(("bug", slot, {"kind": "a playthrough that gets no further", "what": "round %d" % g.far[0] if g.far else "title",
                                           "detail": "%s: nothing new in ten runs" % (g.far,), "setup": setup, "keys": "".join(g.keys), "where": where(g)}))
                full[turn], still[turn] = None, [None, 0]
            out.put(("full", slot, full))
        if setup["way"] == "complete" and g is not None and g.card:
            full[2] = None if g.bot.over else dict(g.card, **{"playbot/run": setup["id"], "playbot/whole": g.bot.pack()})
            out.put(("full", slot, full))
        if g is not None and g.bot is not None and setup["way"] == "learner":
            g.bot.count()
            out.put(("learned", slot, setup["genes"], g.bot.score) + g.bot.lessons() + (not setup.get("from"),))
        if g is not None:
            totals(g)
            tell(g)
            if session:
                out.put(("run", record(g, whole[0], started, slot)))
        out.put(("done", slot))


# ================================================================ all of them
def atlas(maps):
    """All maps laid out on one big sheet: ({name: (x, y)}, [the ways between them that don't touch]).

    A road that runs off one map's edge goes on at the next map's, so those two are put edge to edge.
    The world doesn't close up everywhere (and a house is bigger inside), so where a map's place is
    taken it gets the nearest free one, and a line shows which doors belong together."""
    size = {k: (len(m["rows"][0]), len(m["rows"])) for k, m in maps.items()}
    ways = {k: [] for k in maps}            # map -> [(other, my door, where the other one's corner goes, seen from mine)]
    for k, m in maps.items():
        for (x, y), w in m["warps"].items():
            dx, dy = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}[w[3]]
            ox, oy = x + 2 * dx - w[1], y + 2 * dy - w[2]
            ways[k].append((w[0], (x, y), (ox, oy)))
            ways[w[0]].append((k, (w[1] - dx, w[2] - dy), (-ox, -oy)))
    linked = {k: {w[0] for w in v} for k, v in ways.items()}
    pos = {}
    rings = sorted(((dx, dy) for dx in range(-140, 141) for dy in range(-140, 141)), key=lambda d: (abs(d[0]) + abs(d[1]), d))

    def taken(k):
        """Where map k's corner can't go as the others lie: (left, top, width, rows of 0 and 1)."""
        W, H = size[k]
        no = []
        for o, (a, b) in pos.items():
            g = 0 if o in linked[k] and "indoor" not in maps[k] and "indoor" not in maps[o] else 2
            no.append((a - W - g + 1, b - H - g + 1, a + size[o][0] + g, b + size[o][1] + g))
        x0, y0 = min(r[0] for r in no), min(r[1] for r in no)
        wide = max(r[2] for r in no) - x0
        rows = [bytearray(wide) for _ in range(max(r[3] for r in no) - y0)]
        for a, b, c, d in no:
            full = b"\1" * (c - a)
            for y in range(b - y0, d - y0):
                rows[y][a - x0:c - x0] = full
        return x0, y0, wide, rows

    def cost(k, x, y):
        c = 0
        for o, _, (ox, oy) in ways[k]:
            if o in pos:
                d = abs(pos[o][0] - ox - x) + abs(pos[o][1] - oy - y)
                c += d + 8 * (d > 0)
        return c

    def place(k):
        best = None
        x0, y0, wide, rows = taken(k)
        for sx, sy in sorted({(pos[o][0] - ox, pos[o][1] - oy) for o, _, (ox, oy) in ways[k] if o in pos}):
            n = 0
            for dx, dy in rings:
                x, y = sx + dx - x0, sy + dy - y0
                if not (0 <= x < wide and 0 <= y < len(rows) and rows[y][x]):
                    c = (cost(k, sx + dx, sy + dy), sx + dx, sy + dy)
                    best = c if best is None or c < best else best
                    n += 1
                    if n > 12:
                        break
        return best
    order = {k: i for i, k in enumerate(maps)}
    start = next(iter(maps))
    pos[start] = (0, 0)
    while len(pos) < len(maps):             # the land first, then the houses that lead on, then the rest
        near = [k for k in maps if k not in pos and linked[k] & set(pos)]
        if not near:                        # (nothing leads there: below everything else)
            k = next(k for k in maps if k not in pos)
            pos[k] = (0, 3 + max(y + size[o][1] for o, (x, y) in pos.items()))
            continue
        k = min(near, key=lambda k: ("indoor" in maps[k], linked[k] <= set(pos), order[k]))
        pos[k] = place(k)[1:]
    for k in maps:                          # now that all their neighbours are there: a better place?
        if k != start and linked[k]:
            was = pos.pop(k)
            pos[k] = min((cost(k, *was),) + was, place(k))[1:]
    x0, y0 = min(p[0] for p in pos.values()), min(p[1] for p in pos.values())
    pos = {k: (x - x0, y - y0) for k, (x, y) in pos.items()}
    lines, told = [], set()
    for k, v in ways.items():
        for o, (x, y), (ox, oy) in v:
            a, b = (pos[k][0] + x, pos[k][1] + y), (pos[o][0] + x - ox, pos[o][1] + y - oy)
            if (pos[k][0] + ox, pos[k][1] + oy) != pos[o] and (o, k) not in told and (k, o) not in told:
                told.add((k, o))
                lines.append(a + b)
    return pos, lines


def frontier(maps, pos, room=16):
    """{outdoor map: the sides ("N", "E", "S", "W") where a new road could start}: no road leaves there yet, and on
    the big sheet no other land lies within so many tiles."""
    land = {k: (pos[k][0], pos[k][1], len(m["rows"][0]), len(m["rows"])) for k, m in maps.items() if "indoor" not in m}
    out = {}
    for k, (x, y, w, h) in land.items():
        doors = {{"up": "N", "down": "S", "left": "W", "right": "E"}[v[3]] for v in maps[k]["warps"].values()
                 if "indoor" not in maps[v[0]]}
        out[k] = [d for d, (a, b, c, e) in (("N", (x, y - room, w, room)), ("E", (x + w, y, room, h)),
                                            ("S", (x, y + h, w, room)), ("W", (x - room, y, room, h)))
                  if d not in doors and not any(a < u + p and u < a + c and b < v + q and v < b + e
                                                for o, (u, v, p, q) in land.items() if o != k)]
    return out


class RunLog(threading.Thread):
    """Every run that ends, a line each, in <folder>/<session>.jsonl: its first line says what the session is.
    At 50 MB, and when the session ends, the file becomes a compressed part. The folder may be on another
    drive (playbot-saves/logs-folder.txt). While that is away the log goes on at home, in playbot-saves/runs,
    under a name of its own. It writes from its own thread: a slow drive never holds up the games."""
    PART, FREE = 50 << 20, 2 << 30          # bytes: when a log becomes a part, and what the disk keeps free

    def __init__(self, saves, session, folder=None):
        super().__init__(daemon=True)
        self.home, self.session, self.folder = os.path.join(saves, "runs"), session, folder
        self.head = ""                      # the first line of every file
        self.state = "on"                   # ... or where else it goes, or why there is none
        self.todo, self.doing = queue.Queue(), None

    @staticmethod
    def setting(saves, folder=None):
        """The folder for the logs: folder itself, which is then remembered, or the one from before, or None."""
        p = os.path.join(saves, "logs-folder.txt")
        if folder is not None:
            os.makedirs(saves, exist_ok=True)
            with open(p + ".tmp", "w") as f:
                f.write((os.path.abspath(os.path.expanduser(folder)) if folder else "") + "\n")
            os.replace(p + ".tmp", p)
        try:
            with open(p) as f:
                return f.readline().strip() or None
        except OSError:
            return None

    @staticmethod
    def there(folder):
        """Is the drive there? (Else its folder would quietly be made on the Mac's own disk.)"""
        at = os.path.normpath(folder).split(os.sep)
        return at[:2] != ["", "Volumes"] or len(at) > 2 and os.path.ismount(os.sep.join(at[:3]))

    def write(self, text):
        """One line, on the drive if it can be had."""
        away = None
        if self.folder:
            try:
                if self.there(self.folder):
                    return self.put(self.folder, self.session, text, "on")
                away = "on: Mac, the log drive is missing"
            except OSError as e:
                away = "on: Mac, the log drive can't be written (%s)" % (e.strerror or type(e).__name__)
        try:
            self.put(self.home, self.session + ("-mac" if away else ""), text, away or "on")
        except OSError as e:                # (the games go on)
            self.state = "off: %s" % (e.strerror or type(e).__name__)

    def put(self, folder, name, text, state):
        if not os.path.isdir(folder):
            (os.makedirs if folder == self.home else os.mkdir)(folder)
        if shutil.disk_usage(folder).free < self.FREE:
            self.state = "off: disk full"
            return
        p = os.path.join(folder, name + ".jsonl")
        with open(p, "ab+") as f:
            if not f.tell():
                text = self.head + text
            else:
                f.seek(-1, 2)
                if f.read(1) != b"\n":      # (the drive was pulled out in the middle of a line)
                    text = "\n" + text
            f.write(text.encode())
            f.flush()
            os.fsync(f.fileno())
            size = f.tell()
        self.state = state
        if size > self.PART:
            self.part(p)

    @staticmethod
    def part(p):
        """A log becomes its session's next compressed part. Broken off halfway, its runs are there twice, never lost."""
        n = 1
        while os.path.exists("%s-%03d.jsonl.gz" % (p[:-6], n)):
            n += 1
        name = "%s-%03d.jsonl.gz" % (p[:-6], n)
        with open(p, "rb") as f, open(name + ".tmp", "wb") as out:
            with gzip.GzipFile("", "wb", 6, out) as z:
                shutil.copyfileobj(f, z, 1 << 20)
            out.flush()
            os.fsync(out.fileno())
        os.replace(name + ".tmp", name)
        os.remove(p)

    def folders(self):
        return [self.home] + [self.folder] * bool(self.folder and self.there(self.folder))

    def leftovers(self, mine=False):
        """Logs of sessions that broke off, or this one's at its end. (One touched in the last hour may belong
        to bots that still run.)"""
        for d in self.folders():
            try:
                for n in os.listdir(d) if os.path.isdir(d) else ():
                    p = os.path.join(d, n)
                    if n.endswith(".jsonl") and not n.startswith("."):
                        if n in (self.session + ".jsonl", self.session + "-mac.jsonl") if mine else time.time() - os.path.getmtime(p) > 3600:
                            self.part(p)
            except OSError:
                pass                        # (the plain file stays, for the next start)

    def add(self, d):
        text = json.dumps(d, separators=(",", ":")) + "\n"
        if "dustbound-runs" in d:
            self.head, text = text, ""
        self.todo.put(text)

    def run(self):
        first = True
        while True:
            self.doing = self.todo.get()
            if self.doing is None:
                return self.leftovers(mine=True)
            self.write(self.doing)
            self.doing = ""
            if first:
                first = False
                self.leftovers()

    def close(self, wait=30):
        """The end of the session: everything still waiting is written."""
        self.todo.put(None)
        self.join(wait)
        if self.is_alive():                 # the drive hangs: what it didn't take goes home
            rest = [self.doing or ""]
            while not self.todo.empty():
                rest.append(self.todo.get() or "")
            try:
                self.put(self.home, self.session + "-mac", "".join(rest), self.state)
            except OSError:
                pass


class Farm:
    def __init__(self, games, seed, out, delay, saves=None, best=False, logs=None):
        self.saves = saves or os.path.join(ROOT, "playbot-saves")
        self.over = False                   # the page's Close button
        self.reports = out
        self.session = time.strftime("%Y%m%d-%H%M%S-") + "%04x" % random.SystemRandom().randrange(1 << 16)
        self.parent = None                  # the saved run this session's numbers go on from
        self.book = RunLog(self.saves, self.session, RunLog.setting(self.saves, logs))
        self.whole = []                     # the playthroughs that ended, complete or not
        self.brain, self.kept = self.recall(), time.time()
        self.cards = self.rounds(games)
        self.ctx = mp.get_context("spawn")
        self.runs = self.ctx.Value("i", 0)
        self.delay = self.ctx.Value("d", delay)
        if best and not self.brain.pool:
            print("The bots have learned nothing yet, so there are no best players: all kinds play.")
            best = False
        self.best = self.ctx.Value("i", int(best))      # only the best players?
        self.out = self.ctx.Queue(400)
        self.news = [self.ctx.Queue() for _ in range(games)]
        self.seed = seed
        self.seen = collections.Counter()
        self.bugs, self.frames, self.bits = {}, {}, []
        self.now = [None] * games           # each bot's run: (setup, Tally)
        self.bots = [Tally() for _ in range(games)]
        self.ran = [0] * games
        self.scores = {}
        self.past = [collections.deque(maxlen=60) for _ in range(games)]
        self.everyone = Tally()
        self.fair = Tally()                 # only learners' runs from the start: no easy wins, no save, no CHEATS
        self.full = Tally()                 # only the playthroughs of the whole game
        self.grown, self.every = [], 5      # (seconds, maps, trainers) every so many seconds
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
        self.world = self.pictures(maps)
        self.names = {"beat": {n["id"]: n["name"] for m in maps.values() for n in m["npcs"] if "team" in n},
                      "note": {n[0]: n[1] for n in data.NOTES}}
        from dbound.app import VERSION
        self.book.add({"dustbound-runs": 1, "session": self.session, "parent": None, "started": round(self.t0, 2), "version": VERSION,
                  "games": games, "mode": self.mode(), "seed": seed, "learned_runs": self.brain.runs})
        self.book.start()
        for i in range(games):
            self.start(i)

    def mode(self):
        return "best" if self.best.value else "mixed"

    def pictures(self, maps):
        """Every map as its tiles, for the heat maps."""
        from dbound import art
        pos, lines = atlas(maps)
        return json.dumps({"maps": {k: m["rows"] for k, m in maps.items()}, "at": pos, "lines": lines,
                           "open": frontier(maps, pos),
                           "tiles": {c: bytes(art.tile(c)).hex() for c in {c for m in maps.values() for c in "".join(m["rows"])}}}).encode()

    def diary(self, slot, setup, d):
        now = self.now[slot]
        if now is None or now[0]["run"] != setup["run"]:
            if now is not None:
                self.past[slot].append(dict(now[0], score=self.scores.pop(slot, None), **now[1].row()))
            now = self.now[slot] = (setup, Tally())
            self.ran[slot] += 1
        for t in (now[1], self.bots[slot], self.everyone):
            t.add(d)
        if setup["way"] == "learner" and not setup.get("practice"):
            self.fair.add(d)
        elif setup["way"] in ("full", "complete"):
            self.full.add(d)
        t = now[1]
        t.line += d["line"]
        t.log = (t.log + [(i, k, self.names.get(k, {}).get(v, v)) for i, k, v in d["log"]])[-200:]

    # ---- a run on disk: what every bot has done so far (not the games themselves: those start anew)
    def save(self):
        """-> the new file's name. Line 1 says what is in it, line 2 is all of it."""
        with self.lock:
            head = {"dustbound-bots": 1, "session": self.session, "parent": self.parent, "mode": self.mode(), "done": self.done, "ms": self.ms, "maps": self.cover()["been:"][0],
                    "bugs": len(self.bugs), "games": len(self.bots)}
            body = {"session": self.session, "parent": self.parent, "mode": self.mode(), "done": self.done, "keys": self.keys, "ms": self.ms, "seen": self.seen, "ran": self.ran,
                    "bots": [b.pack() for b in self.bots], "past": [list(p) for p in self.past],
                    "everyone": self.everyone.pack(), "fair": self.fair.pack(), "full": self.full.pack(), "grown": self.grown, "every": self.every,
                    "playthroughs": self.whole, "complete": self.now_whole(), "bugs": [dict(b, keys="") for b in self.bugs.values()], "t": time.time() - self.t0}
            text = json.dumps(head) + "\n" + json.dumps(body) + "\n"
            os.makedirs(self.saves, exist_ok=True)
            base = time.strftime("bots-%Y%m%d-%H%M%S")
            name, n = base + ".json", 1
            while os.path.exists(os.path.join(self.saves, name)):
                n += 1
                name = "%s-%d.json" % (base, n)
            part = os.path.join(self.saves, name + ".part")
            with open(part, "w") as f:
                f.write(text)
            os.replace(part, os.path.join(self.saves, name))
        return name

    def files(self):
        """The saved runs, newest first."""
        out = []
        for name in os.listdir(self.saves) if os.path.isdir(self.saves) else ():
            if name.startswith("bots-") and name.endswith(".json"):
                try:
                    with open(os.path.join(self.saves, name)) as f:
                        head = json.loads(f.readline())
                    if head["dustbound-bots"] == 1:
                        out.append(dict(head, name=name, at=os.path.getmtime(os.path.join(self.saves, name))))
                except (OSError, ValueError, KeyError, TypeError):
                    pass                    # (not one of ours)
        return sorted(out, key=lambda f: (f["at"], f["name"]), reverse=True)

    def open(self, name):
        """Go on counting from a saved run. What the bots did since the start is saved first. -> that file's name"""
        if name not in [f["name"] for f in self.files()]:
            raise ValueError("no such file")
        with open(os.path.join(self.saves, name)) as f:
            f.readline()
            d = json.loads(f.readline())
        n = len(self.bots)
        bots = [Tally.unpack(b) for b in d["bots"][:n]]
        bots += [Tally() for _ in range(n - len(bots))]
        past = [collections.deque(p, maxlen=60) for p in d["past"][:n]]
        past += [collections.deque(maxlen=60) for _ in range(n - len(past))]
        everyone, seen = Tally.unpack(d["everyone"]), collections.Counter(d["seen"])
        fair, full = (Tally.unpack(d[k]) if k in d else Tally() for k in ("fair", "full"))
        kept = self.save()
        with self.lock:
            self.bots, self.past, self.everyone, self.fair, self.full, self.seen = bots, past, everyone, fair, full, seen
            self.ran = (d["ran"] + [0] * n)[:n]
            self.done, self.keys, self.ms, self.every = d["done"], d["keys"], d["ms"], d["every"]
            self.grown = [tuple(g) for g in d["grown"]]
            self.bugs = {b["kind"] + " | " + b["what"]: b for b in d["bugs"]}
            self.t0 = time.time() - d["t"]
            self.now = [None] * n
            self.parent, self.whole = name, d.get("playthroughs", [])
            for q in self.news:
                q.put(dict(seen))
        return kept

    def now_whole(self):
        """Each bot's playthrough to finish everything: {"playthrough", "complete"}, or None."""
        fs = [self.frames.get(i) or {} for i in range(len(self.bots))]
        return [{k: f[k] for k in ("playthrough", "complete")} if f.get("playthrough") else None for f in fs]

    def grow(self):
        """Now and then: how far everybody has come, for the curves over time."""
        t = int(time.time() - self.t0)
        if not self.grown or t >= self.grown[-1][0] + self.every:
            r = self.everyone.row()
            self.grown.append((t, r["maps"], sum(1 for s in self.seen if s.startswith("beat:"))))
            if len(self.grown) > 400:
                self.grown = self.grown[::2]
                self.every *= 2

    def table(self):
        """Every bot's tiles as CSV, for a notebook."""
        with self.lock:
            out = ["bot,place,x,y,seconds,fights,lost"]
            for i, b in enumerate(self.bots):
                for m, c in b.cells.items():
                    out += ['%d,"%s",%d,%d,%.2f,%d,%d' % (i + 1, m, x, y, v[0] / 1000, v[1], v[2]) for (x, y), v in c.items()]
        return "\n".join(out) + "\n"

    def bot(self, slot, scope):
        """One bot's page: this run or all of its runs (scope), or everybody's (slot None; scope "run" for
        the fair runs only, "full" for the playthroughs of the whole game)."""
        with self.lock:
            now = self.now[slot] if slot is not None else None
            t = {"run": self.fair, "full": self.full}.get(scope, self.everyone) if slot is None else now[1] if now and scope == "run" else self.bots[slot]
            out = {"row": t.row(), "maps": t.maps, "modes": t.modes, "keys": t.keys, "foes": t.foes,
                   "cells": t.pack()["cells"]}
            if slot is None:
                out["grown"] = self.grown
                b = self.brain
                top = sorted(b.pool, key=b.rank, reverse=True)[:8]
                out["brain"] = {"runs": b.runs, "best": b.best, "curve": b.curve, "far": max([int(k) for k in b.doors] or [0]), "of": len(BOSSES),
                                "ways": len(b.ways), "hits": len(b.hits),
                                "genes": [[k, g[0], sum(p[0][k] for p in top) / len(top) if top else g[0], g[1], g[2]]
                                          for k, g in GENES.items()]}
                out["bots"] = [dict(b.row(), runs=n) for b, n in zip(self.bots, self.ran)]
            elif now:
                out.update(now[0], line=now[1].line, log=now[1].log[-40:], party=now[1].party, caps=now[1].caps,
                           past=list(self.past[slot]), runs=self.ran[slot])
            return json.dumps(out)

    def memory(self):
        return os.path.join(self.saves, "brain.json")

    def recall(self):
        """What the bots learned before, whatever run this is."""
        try:
            with open(self.memory()) as f:
                return Brain().unpack(json.load(f))
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
            os.replace(self.memory(), self.memory() + ".bad")
            print("The bots' memory can't be read (%s). It is put aside, and they start to learn anew." % type(e).__name__)
        return Brain()

    def rounds(self, games):
        """How far the playthroughs of the whole game have come, whatever run this is: three cards for each bot."""
        cards = []
        try:
            with open(os.path.join(self.saves, "rounds.json")) as f:
                cards = [c + [None] * (3 - len(c)) for c in json.load(f)]
        except FileNotFoundError:
            pass
        except (OSError, ValueError, TypeError) as e:
            print("The playthroughs can't be read (%s), so they start anew." % type(e).__name__)
        return cards + [[None] * 3 for _ in range(games - len(cards))]

    def keep_rounds(self):
        if any(any(c) for c in self.cards):
            os.makedirs(self.saves, exist_ok=True)
            p = os.path.join(self.saves, "rounds.json")
            with open(p + ".part", "w") as f:
                f.write(json.dumps(self.cards))
            os.replace(p + ".part", p)

    def keep(self):
        """What was learned, onto the disk."""
        self.kept = time.time()
        if self.brain.runs:
            os.makedirs(self.saves, exist_ok=True)
            with open(self.memory() + ".part", "w") as f:
                f.write(json.dumps(self.brain.pack()))  # (at once: many times faster than json.dump)
            os.replace(self.memory() + ".part", self.memory())

    def start(self, i):
        self.news[i].put(("brain", self.brain.play()))
        self.news[i].put(("full", self.cards[i]))
        self.procs[i] = self.ctx.Process(target=worker, args=(i, self.runs, self.news[i], self.out, self.delay, self.seed, self.best, self.session),
                                         daemon=True)
        self.procs[i].start()

    def step(self):
        try:
            m = self.out.get(timeout=0.2)
        except queue.Empty:
            m = None
        with self.lock:
            if time.time() - self.kept > 180:
                self.keep()
                self.keep_rounds()
            self.grow()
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
            elif m[0] == "learned":
                self.brain.learn(*m[2:])
                back = self.brain.judge()
                for q in self.news:
                    q.put(("brain", self.brain.play()) if back else ("learned",) + m[2:])
                if m[-1]:
                    self.scores[m[1]] = m[3]
            elif m[0] == "diary":
                self.diary(*m[1:])
            elif m[0] == "run":
                self.book.add(dict(m[1], parent=self.parent))
                if m[1]["over"]:
                    self.whole = self.whole[-499:] + [{k: m[1][k] for k in ("playthrough", "over", "complete", "missing", "round", "id")}]
            elif m[0] == "full":
                self.cards[m[1]] = m[2]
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
        ng = [int(s[6:]) for s in self.seen if s.startswith("round:")]
        out["round"] = [sum(self.seen["round:%d" % n] for n in ng), max(ng or [0])]
        return out

    def state(self, since):
        with self.lock:
            return {"frames": self.frames, "bits": self.bits[since:], "nbits": len(self.bits), "games": len(self.procs),
                    "done": self.done, "keys": self.keys, "ms": self.ms, "cover": self.cover(),
                    "t": int(time.time() - self.t0), "delay": self.delay.value, "session": self.session, "parent": self.parent,
                    "mode": self.mode(), "log": self.book.state, "logs": self.book.folder or self.book.home, "playthroughs": self.whole[-50:], "reports": self.reports,
                    "bugs": [{x: b[x] for x in ("kind", "what", "where", "detail", "times", "slot", "file", "at")}
                             for b in self.bugs.values()]}

    def only_best(self, on):
        """From their next run on, only the best players play (or all kinds again)."""
        with self.lock:
            self.best.value = int(on and bool(self.brain.pool))
            return bool(self.best.value)

    def stop(self):
        self.keep()
        self.keep_rounds()
        for p in self.procs:
            p.terminate()
        self.book.close()
        for q in self.news + [self.out]:
            q.cancel_join_thread()          # (nobody reads them any more: don't wait at the end)

    def summary(self):
        c = self.cover()
        print("%d runs done, %d keys, %.1f hours of play in %d s" % (self.done, self.keys, self.ms / 3.6e6, time.time() - self.t0))
        print("maps %d of %d, trainers and bosses %d of %d, field notes %d of %d, answers given %d, endings %d" % tuple(
            c["been:"] + c["beat:"] + c["note:"] + [c["talk:"][0], c["end"][0]]))
        if self.brain.curve:
            print("learning: %d runs so far, a run scored %d at first and %d lately, the best %d" % (
                self.brain.runs, self.brain.curve[0][1], self.brain.curve[-1][1], self.brain.best))
        for b in sorted(self.bugs.values(), key=lambda b: -b["times"]):
            print("%4dx %s: %s (%s)  %s" % (b["times"], b["kind"], b["what"], b["where"], b["file"]))
        n, top = c["round"]
        print("whole playthroughs: %d endings, NEW GAME+ started %d times, the highest round %d" % (self.full.row()["end"], n, top))
        if self.whole:
            print("bots that want everything: %d playthroughs finished it all, %d gave up" % (
                sum(w["over"] == "complete" for w in self.whole), sum(w["over"] != "complete" for w in self.whole)))
        land = json.loads(self.world)["open"]
        few = sorted((self.full.maps.get(k, [0, 0])[1], k) for k in land if land[k])[:10]
        print("least visited places with open land beside them: " + ", ".join("%s (%s, %d visits)" % (k, "".join(land[k]), v) for v, k in few))
        if not self.bugs:
            print("no bugs found")


def serve(farm, port):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from urllib.parse import parse_qs
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            u, _, q = self.path.partition("?")
            if u == "/":
                with open(os.path.join(HERE, "playbot.html"), "rb") as f:
                    return self.give(f.read(), "text/html; charset=utf-8")
            if u == "/state":
                return self.give(json.dumps(farm.state(int(q or 0))).encode(), "application/json")
            if u == "/maps":
                return self.give(farm.world, "application/json")
            if u == "/files":
                return self.give(json.dumps({"files": farm.files(), "folder": farm.saves}).encode(), "application/json")
            if u == "/dustbound-bots.csv":
                return self.give(farm.table().encode(), "text/csv")
            if u == "/bot":
                q = {k: v[0] for k, v in parse_qs(q).items()}
                slot = int(q["slot"]) if q.get("slot", "").isdigit() else None
                if slot is None or slot < len(farm.procs):
                    return self.give(farm.bot(slot, q.get("scope")).encode(), "application/json")
            self.send_error(404)

        def do_POST(self):
            # (only this page may steer the bots: another site can't send this header here)
            u, _, q = self.path.partition("?")
            if self.headers.get("X-Playbot") != "1" or u not in ("/speed", "/best", "/save", "/open", "/close"):
                return self.send_error(403)
            out = {}
            try:
                if u == "/speed":
                    farm.delay.value = max(-1.0, min(1.0, float(q or 0)))
                elif u == "/best":
                    out["best"] = farm.only_best(q == "1")
                elif u == "/open":
                    out["saved"] = farm.open(q)
                elif u == "/save" or q == "save":
                    out["saved"] = farm.save()
            except (OSError, ValueError, KeyError, TypeError) as e:
                out["error"] = str(e) or type(e).__name__
            self.give(json.dumps(out).encode(), "application/json")
            if u == "/close" and "error" not in out:
                farm.over = True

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
    ap.add_argument("--best", action="store_true", help="only the best players the bots have learned to be, each out to finish everything there is, in fair fights")
    ap.add_argument("--no-open", action="store_true", help="don't open the browser")
    ap.add_argument("--out", default=os.path.join(ROOT, "playbot-reports"), help="where the bug reports go")
    ap.add_argument("--saves", default=os.path.join(ROOT, "playbot-saves"), help="where the page's Save button writes")
    ap.add_argument("--logs", metavar="FOLDER", help="where the log of runs goes, from now on (default: runs/ beside the saves; \"\" goes back to it)")
    ap.add_argument("--port", type=int, default=PORT)
    ap.add_argument("--replay", metavar="REPORT", help="press the keys of a bug report again")
    a = ap.parse_args()
    if a.replay:
        return 0 if replay(a.replay) else 1
    farm = Farm(a.games, a.seed or int(time.time()) % 10 ** 6 * 1000, a.out, 0 if a.headless else 0.06, a.saves, a.best, a.logs)
    if not a.headless:
        url = serve(farm, a.port)
        print("%d games are on, watch them at %s\nClose them with the page's Close button or Ctrl-C. Bug reports go to %s" % (a.games, url, a.out))
        if not a.no_open:
            import webbrowser
            webbrowser.open(url)
    end = time.time() + a.minutes * 60

    def closed(*_):
        raise KeyboardInterrupt
    for sig in ("SIGHUP", "SIGTERM"):       # (the Terminal window was closed)
        if hasattr(signal, sig):
            signal.signal(getattr(signal, sig), closed)
    try:
        while not farm.over and (not a.minutes or time.time() < end):
            farm.step()
    except KeyboardInterrupt:
        pass
    for sig in ("SIGINT", "SIGHUP", "SIGTERM"):     # (a second Ctrl-C must not break the saving)
        if hasattr(signal, sig):
            signal.signal(getattr(signal, sig), signal.SIG_IGN)
    if not farm.over and farm.keys:      # (Close has asked already)
        print("Saved as " + os.path.join(farm.saves, farm.save()))
    farm.stop()
    farm.summary()
    return 0


if __name__ == "__main__":
    if os.environ.get("PYTHONHASHSEED") != "0":     # a replay needs the same order in sets
        os.environ["PYTHONHASHSEED"] = "0"
        os.execv(sys.executable, [sys.executable] + sys.argv)
    sys.exit(main())
