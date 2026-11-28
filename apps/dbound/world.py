# dbound/world.py - overworld state and rules (pure Python, host-testable).
# Gen-1 feel: tap a new direction to turn, tap again to walk; scrub tiles roll a wild
# encounter each step (rate/256); trainers spot you along their line of sight.
from dbound import data
from dbound.mon import Mon

DIRS = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}
HEAL_SPOT = ("Clinic", 4, 3, "up")
PARTY_MAX = 6
BOX_MAX = 20                    # storage terminal capacity (one Gen-1 box)
SAVE_V = 2                      # save format: v1 = v1.0.x, v2 adds play time and counters


class Rng:
    def __init__(self, seed=0x2F6E2B1):
        self.s = seed & 0x7FFFFFFF

    def __call__(self, n):
        self.s = (self.s * 1103515245 + 12345) & 0x7FFFFFFF
        return (self.s >> 8) % n


class World:
    def __init__(self, seed=0x2F6E2B1):
        self.rnd = Rng(seed)
        self.party = []
        self.storage = []
        self.bag = {}
        self.caps = data.START_CAPS
        self.flags = set()
        self.steps = 0
        self.play_ms = 0
        self.stats = {}             # counters: battles, wins, catches, items used, ... (save "n")
        self.load_map(*data.START)

    def count(self, key, n=1):
        self.stats[key] = self.stats.get(key, 0) + n

    # ------------------------------------------------------------ maps
    def load_map(self, name, x, y, face):
        self.map = name
        self.m = data.MAPS[name]
        self.rows = self.m["rows"]
        self.w, self.h = len(self.rows[0]), len(self.rows)
        self.px, self.py, self.face = x, y, face
        self.npcs = []
        for n in self.m["npcs"]:
            d = dict(n)
            self.npcs.append(d)

    def tile(self, x, y):
        if x < 0 or y < 0 or x >= self.w or y >= self.h:
            return "#"
        return self.rows[y][x]

    def npc_at(self, x, y):
        for n in self.npcs:
            if n["x"] == x and n["y"] == y:
                return n
        return None

    def item_at(self, x, y):
        it = self.m["items"].get((x, y))
        if it and ("item:%s:%d:%d" % (self.map, x, y)) not in self.flags:
            return it
        return None

    def blocked(self, x, y):
        return (not data.TILES[self.tile(x, y)][1]) or self.npc_at(x, y) is not None \
            or self.item_at(x, y) is not None

    def facing_xy(self):
        dx, dy = DIRS[self.face]
        return self.px + dx, self.py + dy

    # ------------------------------------------------------------ movement
    def press(self, d):
        """A d-pad press: face that way and step. Keyboard keys arrive as single presses (no
        Game Boy hold-to-walk), so one press both turns and walks; pressing toward something
        solid just turns you to face it (to talk / read). Returns events."""
        turned = d != self.face
        self.face = d
        ev = self.walk()
        if turned and ev == [("bump",)]:
            return [("turn",)]
        return ev

    def walk(self):
        nx, ny = self.facing_xy()
        warp = self.m["warps"].get((nx, ny))
        if warp and warp[0] == "Route 1" and self.map == "Dry Wells" and not self.party:
            return [("text", ["Doc: Hold it! The road's", "no place without a critter.", "Come see me at the clinic!"])]
        if self.blocked(nx, ny):
            return [("bump",)]
        self.px, self.py = nx, ny
        self.steps += 1
        ev = [("moved",)]
        if warp:
            self.load_map(*warp)
            ev.append(("warp", warp[0]))
            return ev
        ev += self.poison_steps()
        spot = self.spotted()
        if spot:
            ev.append(spot)
            return ev
        if self.tile(nx, ny) == "," and self.party and self.m["rate"] and self.rnd(256) < self.m["rate"]:
            ev.append(("wild",) + self.pick_wild())
        return ev

    def poison_steps(self):
        """Gen-1: poisoned critters lose 1 HP every 4 steps outside battle (survive at 1)."""
        if self.steps % 4:
            return []
        hurt = False
        for m in self.party:
            if m.status == "poison" and m.hp > 1:
                m.hp -= 1
                hurt = True
                if m.hp == 1:
                    m.status = None
        return [("poison",)] if hurt else []

    def pick_wild(self):
        r = self.rnd(100)
        acc = 0
        for w, sp, lv in self.m["wild"]:
            acc += w
            if r < acc:
                return sp, lv
        w, sp, lv = self.m["wild"][-1]
        return sp, lv

    def make_wild(self, sp, lv):
        return Mon(sp, lv, self.rnd)

    # ------------------------------------------------------------ trainers
    def beaten(self, n):
        return ("beat:" + n["id"]) in self.flags

    def spotted(self):
        for n in self.npcs:
            if "team" not in n or self.beaten(n) or not self.party:
                continue
            dx, dy = DIRS[n["face"]]
            for k in range(1, n.get("sight", 3) + 1):
                x, y = n["x"] + dx * k, n["y"] + dy * k
                if (x, y) == (self.px, self.py):
                    # walk up to the player (fx/fy = where they started, for the walk-up animation)
                    n["fx"], n["fy"] = n["x"], n["y"]
                    n["x"], n["y"] = self.px - dx, self.py - dy
                    self.face = {"up": "down", "down": "up", "left": "right", "right": "left"}[n["face"]]
                    return ("trainer", n)
                if not data.TILES[self.tile(x, y)][1] or self.npc_at(x, y):
                    break
        return None

    def trainer_team(self, n):
        return [Mon(sp, lv, self.rnd) for sp, lv in n["team"]]

    def beat_trainer(self, n, caps):
        self.flags.add("beat:" + n["id"])
        self.caps += caps
        if n.get("boss"):
            self.flags.add("boss")

    # ------------------------------------------------------------ interaction (A button)
    def interact(self):
        x, y = self.facing_xy()
        if self.tile(x, y) == "C":                      # talk across a counter
            x, y = x + DIRS[self.face][0], y + DIRS[self.face][1]
        n = self.npc_at(x, y)
        if n:
            n["face"] = {"up": "down", "down": "up", "left": "right", "right": "left"}[self.face]
            role = n.get("role")
            if role == "doc":
                if not self.party:
                    return [("starter",)]
                return [("heal",)]
            if role == "shop":
                return [("shop",)]
            if "team" in n and not self.beaten(n):
                return [("trainer", n)]
            if "team" in n:
                return [("text", n["after"])]
            return [("text", n["talk"])]
        if self.tile(x, y) == "P":
            return [("box",)]
        sign = self.m["signs"].get((x, y))
        if sign:
            return [("text", sign)]
        it = self.item_at(x, y)
        if it:
            self.flags.add("item:%s:%d:%d" % (self.map, x, y))
            self.bag[it] = self.bag.get(it, 0) + 1
            return [("sfx", "item"), ("text", ["Found a %s!" % it])]
        return []

    # ------------------------------------------------------------ services
    def give_starter(self, species):
        m = Mon(species, 5, self.rnd)
        self.party = [m]
        self.bag["Snare"] = self.bag.get("Snare", 0) + 5
        self.bag["Stim"] = self.bag.get("Stim", 0) + 2
        self.flags.add("starter")
        self.own(species)
        return m

    # ---- critter log (the dex): seen in battle / caught
    def see(self, species):
        self.flags.add("seen:" + species)

    def own(self, species):
        self.flags.add("seen:" + species)
        self.flags.add("own:" + species)

    def dex_state(self, species):
        """0 = unknown, 1 = seen, 2 = caught."""
        if ("own:" + species) in self.flags:
            return 2
        return 1 if ("seen:" + species) in self.flags else 0

    def heal_all(self):
        for m in self.party:
            m.heal_full()

    def add_caught(self, m):
        self.own(m.species)
        if len(self.party) < PARTY_MAX:
            self.party.append(m)
            return "party"
        self.storage.append(m)
        return "storage"

    # ---- the storage box (the terminal in the clinic)
    def room(self):
        """Is there space for another catch, in the party or the box?"""
        return len(self.party) < PARTY_MAX or len(self.storage) < BOX_MAX

    def deposit(self, i):
        """Party -> box. Returns why not ("full", "last") or None when done. The party always
        keeps at least one critter that can still fight."""
        if len(self.storage) >= BOX_MAX:
            return "full"
        if not any(not m.fainted for j, m in enumerate(self.party) if j != i):
            return "last"
        self.storage.append(self.party.pop(i))
        return None

    def withdraw(self, i):
        """Box -> party. Returns "party" (it's full) or None when done."""
        if len(self.party) >= PARTY_MAX:
            return "party"
        self.party.append(self.storage.pop(i))
        return None

    def release(self, i):
        self.count("released")
        return self.storage.pop(i)

    def buy(self, item, qty=1):
        price = data.ITEMS[item][0] * qty
        if price > self.caps:
            return False
        self.caps -= price
        self.bag[item] = self.bag.get(item, 0) + qty
        return True

    def blackout(self):
        """All critters fainted: lose half your caps, wake up at the clinic healed (Gen-1)."""
        self.caps //= 2
        self.heal_all()
        self.load_map(*HEAL_SPOT)

    def lead_alive(self):
        return any(not m.fainted for m in self.party)

    # ------------------------------------------------------------ save / load
    def to_dict(self):
        return {"v": SAVE_V, "gv": data.VERSION, "map": self.map, "x": self.px, "y": self.py,
                "f": self.face, "party": [m.to_dict() for m in self.party],
                "box": [m.to_dict() for m in self.storage], "bag": self.bag, "caps": self.caps,
                "flags": sorted(self.flags), "steps": self.steps, "seed": self.rnd.s,
                "t": self.play_ms // 1000, "n": self.stats}

    @classmethod
    def from_dict(cls, d):
        """Loads every save format so far. Unknown keys are ignored. Older formats are upgraded
        here: a v1 save (v1.0.x) has no play time ("t") or counters ("n"), so both start at 0.
        gv is the game version that wrote the save; it is rewritten on every save."""
        w = cls(d.get("seed", 1))
        w.play_ms = int(d.get("t", 0)) * 1000         # int(): a damaged value fails the load here
        w.stats = {k: int(c) for k, c in d.get("n", {}).items()}   # (and save.bak is tried)
        w.party = [Mon.from_dict(x) for x in d["party"]]
        w.storage = [Mon.from_dict(x) for x in d.get("box", [])]
        w.bag = dict(d["bag"])
        w.caps = d["caps"]
        w.flags = set(d["flags"])
        w.steps = d.get("steps", 0)
        for m in w.party + w.storage:   # anything you hold counts as caught in the dex
            w.own(m.species)
        w.load_map(d["map"], d["x"], d["y"], d["f"])
        return w
