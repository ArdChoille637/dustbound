"""The beginnings of New Game+ (v3.0): each round starts somewhere else, with somebody to walk with, and the way
from there to Peebles and Boss Vex can be walked."""
import collections, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "stubs"), os.path.join(HERE, "..", "tools")]
from harness import boot, new_game, press, read_on
import balance_sim as bs
import map_check as mc
import playbot
from dbound import data, savefile, talk, world
from dbound.converse import TALK
from dbound.mon import Mon
from dbound.world import World

MAPS = mc.read_maps(mc.MAPS_TXT)
STARTS = {1: "Drowned Works", 2: "The Pen", 3: "Claim Nine", 4: "Wagon Camp", 5: "The Empty Town"}
DOORS = {1: ("Cistern", 9, 5), 2: ("Brush Creek", 11, 3), 3: ("Route 41", 11, 13), 4: ("Brush Creek", 0, 5), 5: ("Clinic", 9, 5)}


def round_(ng, seed=3, crew=("Beadback", "Halorat")):
    """A run in its round ng, not begun yet, as NEW GAME+ makes it."""
    w = World(seed)
    w.party = [Mon(s, 45, w.rnd) for s in crew]
    w.seal_legacy()
    w.ng = ng - 1
    return w.new_game_plus(seed)


def begun(ng, *keys):
    """That run, saved, switched on again and read up to its first step."""
    st = new_game()[1].storage
    savefile.write(st, round_(ng).to_dict(), 0)
    app, vm = new_game()
    vm.storage.files.update(st.files)
    app, vm = boot(vm)
    app.fast = True
    press(app, "a")
    read_on(app)
    for k in keys:
        press(app, k)
        read_on(app)
    return app


def test_each_round_begins_somewhere_else():
    for ng, place in STARTS.items():
        app = begun(ng, *(("down", "a") if ng == 2 else ()))
        w = app.w
        assert app.mode == "world" and w.map == place and "again" not in w.flags, (ng, w.map, app.mode)
        assert w.heal[0] == place and world.standable(*w.heal), (ng, w.heal)      # a blackout wakes you there
        assert w.party and "starter" in w.flags and w.bag["Snare"] == 4, ng
        assert all(m.level >= 6 + w.ng_levels() for m in w.party), [m.level for m in w.party]
        w.blackout()
        assert w.map == place


def test_somebody_of_your_last_crews_kind_finds_you():
    app = begun(1)
    assert [(m.species, m.level) for m in app.w.party] == [("Gilla", 10)], "a Beadback led the last run: a young one"
    w = World(5)
    w.join("kin", 8)
    assert w.party[0].species in data.STARTERS      # (a save from before there was a crew)
    for sp in data.SPECIES:
        w = World(5)
        w.crew = [(sp, 50, [])]
        w.join("kin", 8)
        assert w.party[0].next_form() is None and w.dex_state(w.party[0].species) == 2


def test_from_the_sixth_round_on_you_choose():
    for keys, place in ((("a",), "Drowned Works"), (("down", "down", "a"), "Claim Nine"),
                        (("down", "down", "down", "a", "a"), "Wagon Camp"),
                        (("down", "down", "down", "a", "down", "down", "a"), "Peebles")):
        app = begun(9)
        assert app.mode == "talk"
        for k in keys:
            press(app, k)
            read_on(app)
        w = app.w
        assert w.map == place and "again" not in w.flags and bool(w.party) == (place != "Peebles"), (keys, w.map)


def test_a_first_game_and_an_older_round_begin_as_ever():
    app, vm = new_game()
    assert app.w.map == "Peebles" and "again" not in app.w.flags
    d = round_(2).to_dict()
    d["flags"].remove("again")                      # a New Game+ saved by 2.5
    st = vm.storage
    savefile.write(st, d, 0)
    app, vm = boot(vm)
    press(app, "a")
    read_on(app)
    assert app.mode == "world" and app.w.map == "Peebles" and not app.w.party


def test_the_doors_from_outside_open_in_their_round_and_not_before():
    for ng, (name, x, y) in DOORS.items():
        bx, by = next((x - dx, y - dy) for dx, dy in world.DIRS.values()
                      if 0 <= x - dx < len(MAPS[name]["rows"][0]) and 0 <= y - dy < len(MAPS[name]["rows"])
                      and data.TILES[MAPS[name]["rows"][y - dy][x - dx]][1])
        face = next(f for f, d in world.DIRS.items() if (bx + d[0], by + d[1]) == (x, y))
        for now in (ng - 1, ng, ng + 3):
            w = World(4)
            w.give_starter("Gilla")
            w.ng = now
            w.flags.update({"beat:vex", "boss"})
            w.load_map(name, bx, by, face)
            w.walk()
            w.walk()
            assert (w.map != name) == (now >= ng), (name, ng, now, w.map)


def test_the_way_out_waits_for_the_boss():
    for place, boss in (("Gault's Landing", "gault"), ("Creek Head", "roe"), ("The Grinder", "grinder"), ("Ember Ridge", "lotte"),
                        ("The Empty Town", "hollow")):
        assert any(len(wp) > 4 and wp[4] == "beat:" + boss for wp in MAPS[place]["warps"].values()), place
        n = next(n for m in MAPS.values() for n in m["npcs"] if n["id"] == boss)
        assert n.get("boss") and n["level"] >= max(t[1] for t in n["team"]) - 1


def test_the_bots_walk_every_beginning_to_boss_vex():
    """Every beginning with one of the finishing players and easy wins: nothing is in the way for good."""
    for ng in STARTS:
        st = new_game()[1].storage
        savefile.write(st, round_(ng).to_dict(), 0)
        card = {k: v for k, v in st.files.items() if k.startswith("picoware/dustbound/save")}
        bugs, last = [], {}

        def show(g, i, n):
            if g.app.w is not None:
                last["w"] = g.app.w
                g.app.w.easy = True
                if "beat:vex" in g.app.w.flags:
                    g.bot.over = "there"
        genes = {k: v[0] for k, v in playbot.GENES.items()}
        g = playbot.play({"seed": 2, "way": "complete", "genes": genes, "files": card, "easy": True}, collections.Counter(),
                         lambda m: None, bugs.append, show, limit=9000)
        w = last["w"]
        assert not bugs and g.why == "there", (ng, g.why, w.map, [b["detail"][-300:] for b in bugs])
        assert sum("beat:" + n["id"] in w.flags for m in bs.AGAIN[3 * ng - 3:3 * ng] for n in MAPS[m]["npcs"] if "team" in n) >= 4


def test_the_finisher_knows_which_round_has_what():
    app, vm = new_game()
    g = playbot.Game({"seed": 1, "way": "complete", "genes": {k: v[0] for k, v in playbot.GENES.items()}}, lambda *a: None)
    playbot.Finisher.all, playbot.Bot.land = {}, None
    playbot.Finisher.everything(g)
    acts = playbot.Finisher.acts
    assert {k for k, v in acts["places"].items()} == set(bs.AGAIN) | {"Toll Shack", "Last Ward"}, sorted(acts["places"])
    assert all(acts["places"][p] == ng for ng, p in STARTS.items())
    assert acts["trainers"]["gault"] == 1 and acts["trainers"]["hollow"] == 5 and "vex" not in acts["trainers"]


def test_choices_at_the_end_of_a_beginning_are_heard_later():
    app, vm = new_game()
    st, w = vm.storage, app.w

    def said(tid):
        tk, out = talk.load(TALK, st, tid, w), ""
        while True:
            ev = tk.step()
            if ev[0] == "say":
                out += " ".join(ev[1])
            elif ev[0] != "fx":
                return out
    plain = said("sol")
    w.flags.add("gault_open")
    assert said("sol") != plain
    plain = said("vex")
    w.flags.add("beat:roe")
    assert "in my pen" in said("vex") and "in my pen" not in plain


if __name__ == "__main__":
    n = 0
    for k, f in sorted(globals().items()):
        if k.startswith("test_") and callable(f):
            f(); n += 1
    print("%d beginning tests passed" % n)
