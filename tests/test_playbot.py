"""tools/playbot.py, the bots that hunt for bugs: a short run of each way to play finds nothing wrong,
and a bug report played again ends in the same place. And the bugs they found so far."""
import collections, json, os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
if os.environ.get("PYTHONHASHSEED") != "0":     # (as the tool itself does: the same order in sets)
    os.environ["PYTHONHASHSEED"] = "0"
    os.execv(sys.executable, [sys.executable] + sys.argv)
sys.path[:0] = [os.path.join(HERE, "stubs"), os.path.join(HERE, "..", "tools")]
from harness import new_game, read_on, settle, FakeVM
import playbot


def run(way, keys, seed=1, **more):
    bugs, saw = [], collections.Counter()
    g = playbot.play(dict({"seed": seed, "way": way}, **more), collections.Counter(), lambda k: saw.update((k,)),
                     bugs.append, lambda *a: None, limit=keys)
    return g, bugs, saw


def test_every_way_to_play_gets_somewhere_and_finds_nothing_wrong():
    for way, more in (("story", {"easy": True}), ("fighter", {}), ("masher", {}), ("chapter", {"chapter": 7, "easy": True})):
        g, bugs, saw = run(way, 700, **more)
        assert not bugs, (way, [(b["kind"], b["what"], b["detail"][-600:]) for b in bugs])
        assert way == "masher" or sum(1 for s in saw if s.startswith("been:")) > 2, (way, saw)


def test_the_diary_adds_up():
    """The stats page's numbers: every moment of the run is on one screen, and on one tile while there
    is a game; every fight and find counts once (a bot may quit to the title and go on with a save)."""
    d, t = playbot.Diary(), playbot.Tally()
    games, idle = [], [0, 0]                # [the World, its numbers when it came, ... now], frames without one

    def count(w):
        return [w.stats.get("win", 0), w.stats.get("lose", 0)] + [
            sum(f[:5] == k for f in w.flags) for k in ("beat:", "note:")]

    def show(g, i, n):
        w = g.app.w
        if w is None:
            idle[0] += len(g.keys) - idle[1]
        elif not games or games[-1][0] is not w:
            games.append([w, count(w), None])
        if w is not None:
            games[-1][2] = count(w)
        idle[1] = len(g.keys)
        d.see(g, i, n)
        if i % 90 == 0:
            t.add(d.take())
    g = playbot.play({"seed": 3, "way": "fighter"}, collections.Counter(), lambda k: None, lambda b: None, show, limit=1500)
    t.add(d.take())
    r = t.row()
    assert r["ms"] == 50 * len(g.keys) == sum(t.modes.values()), r
    assert sum(m[0] for m in t.maps.values()) == r["ms"] - 50 * idle[0]
    assert r["presses"] == sum(1 for k in g.keys if k in playbot.KEYS)
    want = [sum(now[j] - was[j] for _, was, now in games) for j in range(4)]
    assert [r[k] for k in ("win", "lose", "beat", "note")] == want and all(want), (r, want)
    assert sum(m[3] for m in t.maps.values()) == r["lose"] and sum(m[2] for m in t.maps.values()) >= r["win"] + r["lose"]
    for k, v in t.maps.items():
        assert [v[0], v[2], v[3]] == [sum(c[j] for c in t.cells[k].values()) for j in range(3)], k


def test_a_report_plays_again_to_the_same_place():
    g, _, _ = run("masher", 400, seed=5, chapter=3)
    was = (g.app.w.to_dict() if g.app.w else None, g.app.mode)
    again = playbot.Game(g.setup, lambda *a: None)
    again.begin()
    for c in g.keys[len(again.keys):]:
        again.tick(c)
    assert (again.app.w.to_dict() if again.app.w else None, again.app.mode) == was


def test_a_crash_becomes_a_report_that_crashes_again():
    from dbound.world import World
    real = World.interact

    def broken(self):
        raise KeyError("boom")
    World.interact = broken
    try:
        _, bugs, _ = run("story", 700, easy=True)
        assert bugs and bugs[-1]["kind"] == "a crash" and "boom" in bugs[-1]["detail"], bugs
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "bug.json")
            with open(p, "w") as f:
                json.dump(bugs[-1], f)
            assert playbot.replay(p)
            World.interact = real
            assert not playbot.replay(p)
    finally:
        World.interact = real


# ---- found by the bots
def test_a_fight_without_a_critter_is_called_off():
    """CHEATS, GO TO A PLACE, and a word with a boss before you own a critter: it crashed."""
    app, vm = new_game()
    app.w.party = []
    n = dict(id="x", name="Somebody", look="man", team=[("Yipper", 5)], x=0, y=0)
    app.q.append(("do", app.start_battle, app.w.trainer_team(n), n))
    app.run_q()
    settle(app)
    assert read_on(app) == ["You need a critter for / that."] and app.mode == "world" and app.bt is None


def test_the_longest_names_fit_their_page():
    from dbound import world
    from dbound.ui import ADV
    names = {n["name"] for m in world.all_maps().values() for n in m["npcs"]}
    app, vm = new_game()
    ends = []
    real = vm.draw._text
    app.g.tx = lambda x, y, s, c, f: (ends.append(x + ADV[f] * len(s)) if s in names else None, real(x, y, s, c, f))
    for name in names:
        app.d_sheet(("DEX LINK", name, "Here", "man"), ["Hm."])
    assert len(ends) >= len(names) and max(ends) <= 320, max(ends)


if __name__ == "__main__":
    n = 0
    for k, f in sorted(globals().items()):
        if k.startswith("test_") and callable(f):
            f(); n += 1
    print(n, "bot tests passed")
