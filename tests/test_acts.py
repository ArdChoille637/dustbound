"""The acts of 3.x: one of the best bots plays each from its first map to its last scene, with the game's own keys."""
import collections
import concurrent.futures
import os
import random
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "tools"), HERE, os.path.join(HERE, "stubs"), os.path.join(HERE, "..", "apps")]
import harness  # noqa: E402
import playbot  # noqa: E402
import balance_sim as bs  # noqa: E402
from dbound import data, savefile, world  # noqa: E402
from dbound.mon import Mon  # noqa: E402
from dbound.world import World  # noqa: E402

CARD = os.path.join(HERE, "..", "apps", "dbound")
# act -> its first map and cell, the clinic the courier comes from, the level of their best critter
START = {1: ("Ferry Stage", 12, 10, ("Aid Tent", 4, 5, "up"), 50),
         2: ("East Road", 16, 5, ("Roof Clinic", 4, 5, "up"), 57),
         3: ("Dairy Barn", 13, 6, ("Liberty Clinic", 4, 5, "up"), 64),
         4: ("South Trail", 9, 8, ("Clinic", 4, 5, "up"), 71),
         5: ("Ridge Gate", 14, 2, ("Log Clinic", 4, 5, "up"), 80),
         6: ("The Long Wall", 11, 4, ("Company Doctor", 4, 5, "up"), 89),
         7: ("Maysville Clinic", 4, 5, ("Maysville Clinic", 4, 5, "up"), 94)}
CREW = ("Cragback", "Yowler", "Balebox", "Siltfang", "Flarehawk")


def blocks(name):
    """act -> the ids of the blocks between its marker lines in maps.txt or talk.txt"""
    with open(os.path.join(CARD, name)) as f:
        s = f.read()
    return {int(k): re.findall(r"(?m)^@(.+)$", body)
            for k, body in re.findall(r"(?ms)^# -+ act (\d+),.*?$(.*?)^# -+ end of act", s)}


def jobs():
    with open(os.path.join(CARD, "talk.txt")) as f:
        b = f.read().split("\n@jobs\n")[1].split("\n\n")[0]
    return [ln.split("|")[0].strip() for ln in b.split("\n")]


MAPS, ACTS, TREES = bs.MAPS, blocks("maps.txt"), blocks("talk.txt")


def courier(act, seed):
    """A save at the start of an act: everything before it done, and the finisher's list of what it has."""
    mine = {m for k, v in ACTS.items() if k >= act for m in v}
    old = [k for k in MAPS if k not in mine]
    trees = {t for k, v in TREES.items() if k >= act for t in v}
    name, x, y, heal, lv = START[act]
    w = World(seed)
    w.give_starter(data.STARTERS[seed % 3])
    w.party = [Mon(data.SPECIES[w.party[0].species][-1][1], lv, w.rnd)] + [Mon(s, lv - 2 - 2 * (i > 2), w.rnd) for i, s in enumerate(CREW)]
    w.caps = 20000
    for it in ("Super Stim", "Field Kit", "Pick-Me-Up"):
        w.bag[it] = 8
    begin = set(bs.AGAIN) | {"Toll Shack", "Last Ward"}
    have = {k: [] for k in playbot.Finisher.KINDS}
    for k in old:
        m = MAPS[k]
        have["places"].append(k)
        for n in m["npcs"]:
            have["trainers" if "team" in n else "people"].append(n["id"] if "team" in n else n["name"])
            if "team" in n and k not in begin:
                w.flags.add("beat:" + n["id"])
                w.flags.update([n["flag"]] if n.get("flag") else [])
        have["signs"] += ["%s:%d:%d" % (k, x0, y0) for x0, y0 in m["signs"]]
        have["items"] += ["%s:%d:%d" % (k, x0, y0) for x0, y0 in m["items"]]
        if k not in begin:
            w.flags.update("item:%s:%d:%d" % (k, x0, y0) for x0, y0 in m["items"])
            w.flags.update("open:%s:%d:%d" % (k, x0, y0) for (x0, y0), v in m.get("locks", {}).items()
                           if m["warps"].get((x0, y0), (None,))[0] in old)
    have.update(notes=[n[0] for n in data.NOTES], critters=list(data.SPECIES), ending=["end"])
    have["jobs"] = [j for j in jobs() if j not in trees]
    with open(os.path.join(CARD, "commune.txt")) as f:
        sites = [ln.split("|")[0].strip() for ln in f if "|" in ln and ln[0] != "#"]
    have["communes"] = sites[:5 + act]
    for j in have["jobs"]:
        w.flags.update(("job:" + j, "done:" + j))
    w.flags.update(("vex_exiled", "volta_kept", "lamp", "met_marrow", "saw_north", "end"))
    w.flags.update("act%d_%s" % (k, e) for k in range(1, act) for e in ("open", "end"))
    w.load_map(name, x, y, "up")
    w.heal = heal
    return w, have


def bot(act, seed, limit=30000):
    """-> (the world at the end, what the bot still misses, bugs, fights and keys on the act's own maps)"""
    w, have = courier(act, seed)
    st = harness.FakeVM().storage
    savefile.write(st, w.to_dict(), 0)
    card = {k: v for k, v in st.files.items() if k.startswith("picoware/dustbound/save")}
    brain = playbot.Brain()
    bugs, at, n, last = [], [w, 0], collections.Counter(), "act%d_end" % act

    def show(g, i, _):
        v = g.app.w
        if v is None:
            return
        at[0] = v
        f = v.stats.get("win", 0) + v.stats.get("lose", 0)
        n["keys"] += v.map in ACTS[act]
        n["fights"] += (f - at[1]) * (v.map in ACTS[act])
        at[1] = f
        if last in v.flags:
            g.bot.over = "x"
    g = playbot.play({"seed": seed, "way": "complete", "genes": brain.champion(random.Random(seed)), "files": card,
                      "whole": {"id": 1, "have": have}}, collections.Counter(), lambda m: None, bugs.append, show, limit=limit, brain=brain)
    return at[0], g.bot.missing(), bugs, n


def one(act):
    w, left, bugs, n = bot(act, 1)
    return act, set(w.flags), w.map, left, bugs     # (Flags go by hash(), which differs from process to process)


def test_every_act_is_played_to_its_last_scene():
    assert sorted(ACTS) == sorted(START) == list(range(1, len(ACTS) + 1))
    with concurrent.futures.ProcessPoolExecutor(min(4, os.cpu_count() or 1)) as pool:      # one act, one process
        runs = list(pool.map(one, ACTS))
    for act, flags, at, left, bugs in runs:
        assert "act%d_end" % act in flags, (act, at, left)
        assert not bugs, (act, bugs[0])
        bosses = [x["id"] for m in ACTS[act] for x in MAPS[m]["npcs"] if x.get("boss")]
        assert all("beat:" + b in flags for b in bosses), (act, bosses)


def test_beaten_trainers_back_in_their_places_leave_the_way_open():
    import map_check as mc
    for m in [m for ids in ACTS.values() for m in ids if "levers" not in MAPS[m]]:
        d = MAPS[m]
        home = {(n["x"], n["y"]) for n in d["npcs"] if "if" not in n}
        doors = {k for k in d["warps"]}
        land = {tuple(w[1:3]) for v in MAPS.values() for w in v["warps"].values() if w[0] == m}
        rows = [list(r) for r in d["rows"]]
        for x, y in d.get("locks", {}):
            rows[y][x] = "="
        rows = ["".join("." if c == ":" else c for c in r) for r in rows]
        for p in land:
            seen, todo = {p}, [p]
            while todo:
                x, y = todo.pop()
                for q in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                    if q not in seen and q not in home and mc.on_map(d, *q) and mc.walkable(dict(d, rows=rows), *q):
                        seen.add(q)
                        todo.append(q)
            assert doors <= seen, (m, p, doors - seen)


def test_each_act_has_its_card_its_bosses_and_its_hints():
    for act, ids in ACTS.items():
        with open(os.path.join(CARD, "talk.txt")) as f:
            s = f.read()
        assert "title.ACT_%d:" % act in s and "title.END_OF_ACT_%d" % act in s and "+act%d_end" % act in s
        bosses = [n for m in ids for n in MAPS[m]["npcs"] if n.get("boss")]
        assert bosses and all(n.get("level") for n in bosses), act
        assert set(bs.ACTS[act - 1][1]) == {n["id"] for n in bosses}, act
        mine = {n["id"] for m in ids for n in MAPS[m]["npcs"] if "team" in n}
        assert mine == {i for _, r in bs.ACTS[act - 1][2] for i in r} | set(bs.ACTS[act - 1][1]), act


if __name__ == "__main__":
    n = 0
    for k in [k for k in globals() if k.startswith("test_")]:
        globals()[k]()
        n += 1
    print("%d act tests passed" % n)
