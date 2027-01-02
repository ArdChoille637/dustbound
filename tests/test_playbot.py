"""tools/playbot.py, the bots that hunt for bugs: a short run of each way to play finds nothing wrong,
and a bug report played again ends in the same place. And the bugs they found so far."""
import collections, json, os, sys, tempfile, types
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


GENES = {k: g[0] for k, g in playbot.GENES.items()}


def learner(brain, seed=1, keys=900, **more):
    bugs = []
    g = playbot.play(dict({"seed": seed, "way": "learner", "genes": dict(GENES)}, **more), collections.Counter(),
                     lambda k: None, bugs.append, lambda *a: None, limit=keys, brain=brain)
    assert not bugs, [(b["kind"], b["what"], b["detail"][-600:]) for b in bugs]
    g.bot.count()
    return g


def test_a_learner_scores_only_what_it_did_itself():
    brain = playbot.Brain()
    g = learner(brain)
    ways, hits, doors = g.bot.lessons()
    assert g.bot.score == sum(k for _, k in g.bot.points) > 20 and len(ways) > 20, (g.bot.score, len(ways))
    assert all(x >= 0 for *_, x in ways) and all(0 <= x <= 1 for _, x in hits), (ways, hits)
    save = json.loads(json.dumps(g.app.w.to_dict()))
    save["flags"] = sorted(set(save["flags"]) | {"beat:vex", "boss"})
    p = learner(brain, 2, 300, **{"from": save})
    assert "beat:vex" in p.app.w.flags and p.bot.stage == 1, "practice starts from the save"
    assert sum(k for _, k in p.bot.points) < 100 <= p.bot.score, "and the boss in it is no merit of this run"
    assert "1" in p.bot.lessons()[2], "it leaves a save to practise from"
    p.app.mode, p.app.tk = "talk", type("T", (), {"shown": [(0, 0, "Hm."), (0, 0, "Yes.")], "node": None})
    p.app.tk_head, p.app.tk_sel, p.app.page = ("", "Sura"), 0, None
    p.bot.mode, p.bot.menu, p.bot.pick = "talk", 500, None
    assert {p.bot.key() for _ in range(40)} <= {"a", "down"}, "a long talk still gets answers, not Back"
    p.app.mode = "world"
    n = len(p.bot.points)
    score = p.bot.score
    p.app.w.flags.update({"own:Yipper", "own:Glowrat", "done:census"})
    p.bot.count()
    assert len(p.bot.points) == n, "early on only the story counts"
    p.app.w.flags.update({"beat:" + x for x in playbot.BOSSES[:p.bot.LATE]})
    p.bot.count()
    n, score = len(p.bot.points), p.bot.score
    p.app.w.flags.update({"own:Clawmaw", "own:Rattler", "done:census2"})
    p.bot.count()
    assert p.bot.score == score and p.bot.points[n][1] >= 20, "new kinds and jobs feel good, and are no points"
    a = learner(brain)
    a.app.open_cheats()
    assert a.app.w.stats.get("cheats", 0) == 0 and "cheat" not in a.app.mode, "no CHEATS for learners"


def test_what_paid_off_is_done_again():
    """The brain finds the better one of two ways and of two sets of habits, and comes back from the disk."""
    import random
    rnd, b = random.Random(3), playbot.Brain()
    bold = dict(GENES, value=9.0)
    for i in range(60):
        good = i % 2
        b.learn(bold if good else GENES, 200 if good else 90,
                [("0.1", "map:A>B" if good else "map:A>C", 0, 50.0 if good else 0.0)],
                [("Claw|Yipper", .5 if good else .3)], {str(good): (i, {"map": i, "party": [{"l": i}], "flags": ["own:Yipper"]})} if good else {})
    b = playbot.Brain().unpack(json.loads(json.dumps(b.pack())))
    assert b.runs == 60 and b.best == 200 and [c[1] for c in b.curve] == [145.0] * 3, b.curve
    assert b.ways["0|map:A>B"][1] > 5 > -5 > b.ways["0|map:A>C"][1], b.ways
    assert max(b.pool, key=b.rank)[0] == bold and .3 < b.hits["Claw|Yipper"][1] < .5
    assert b.door(rnd)["map"] == 59 and b.doors["1"][0] == 59 // 3 + 6, "the save of the one who got furthest is kept"
    bot = learner(b, keys=1).bot
    bot.stage, bot.lv = 0, 8
    assert bot.worth("map:A>B") > bot.worth("map:A>C") + 5
    b.ways["0|npc:doc"] = b.ways["0.1|npc:doc"] = [9000, -16.0]
    b.usual["0.0"][1] = 0.0                 # (in one test they all shunned the doc, who has the first critter)
    bot.dull = {"npc:bea": 60}
    assert bot.worth("npc:doc") > bot.worth("npc:bea"), "a bad name does not stick for ever"
    class Talk:                             # Sura's question: the letter leads back to it for ever
        tk_sel, tk_head = 0, ("", "Sura")
        class tk:
            shown = [(0, 0, "[Letter]"), (0, 0, "Settle it")]
    b.ways["0|talk:Sura>[Letter]"] = b.ways["0.1|talk:Sura>[Letter]"] = [50, 70.0]
    b.ways["0|talk:Sura>Settle it"] = b.ways["0.1|talk:Sura>Settle it"] = [50, -9.0]
    said, bot.pick = [], None
    for _ in range(12):
        Talk.tk.shown = list(Talk.tk.shown)
        while bot.answer(Talk) != "a":
            Talk.tk_sel ^= 1
        said.append(Talk.tk_sel)
    assert said[0] == 0 and 1 in said, said
    class Bag:                              # Mother Magpie can't be snared: the bag stays open
        mode, bctx, sel, bt = "bag", "battle", {"bag": 1}, object()
        class w:
            bag = {"Snare": 5}
        bag_rows = staticmethod(lambda: ["Stim", "Snare"])
    bot.item = "Snare"
    keys = [bot.pages(Bag) for _ in range(61)]
    assert keys[0] == "a" and keys[-1] == "b" and bot.no == {(id(Bag.bt), "Snare")}, "it gives up on it in this fight"
    for _ in range(300):
        for k, x in b.breed(rnd).items():
            assert playbot.GENES[k][1] <= x <= playbot.GENES[k][2], (k, x)
    for i in range(20 * 300):
        b.learn(GENES, 100, [], [], {})
    b.WAYS = 30
    b.learn(GENES, 100, [("0.1", "npc:%d" % i, 0, 1.0) for i in range(100)], [], {})
    assert len(b.ways) <= 30 and "0|map:A>B" in b.ways, "the memory does not grow for ever"
    assert len(b.curve) < 240 and len(b.pool) <= b.POOL and b.curve[-1][1] == 100, len(b.curve)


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
    g = playbot.play({"seed": 1, "way": "fighter"}, collections.Counter(), lambda k: None, lambda b: None, show, limit=1500)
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


def test_every_map_has_its_place_on_the_big_one():
    from dbound import world
    maps = world.all_maps()
    pos, lines = playbot.atlas(maps)
    assert set(pos) == set(maps) and min(min(p) for p in pos.values()) == 0
    own = {}
    for k, (x, y) in pos.items():
        for j, row in enumerate(maps[k]["rows"]):
            for i in range(len(row)):
                assert own.setdefault((x + i, y + j), k) == k, (k, own[(x + i, y + j)])
    x, y = pos["Peebles"]                   # its road north goes on where Route 41 begins
    assert pos["Route 41"] == (x + 7 - 6, y - len(maps["Route 41"]["rows"])), pos["Route 41"]
    assert len(lines) < len(maps)


def test_a_saved_run_opens_again():
    """Without any process: a farm that has only heard two diaries."""
    import threading
    def farm(d, n):
        f = playbot.Farm.__new__(playbot.Farm)
        f.saves, f.lock, f.names, f.total = d, threading.Lock(), {}, {"been:": 1, "beat:": 1, "note:": 1}
        f.now, f.bots, f.ran = [None] * n, [playbot.Tally() for _ in range(n)], [0] * n
        f.past, f.everyone = [collections.deque(maxlen=60) for _ in range(n)], playbot.Tally()
        f.fair, f.full = playbot.Tally(), playbot.Tally()
        f.seen, f.bugs, f.news, f.grown, f.every = collections.Counter(), {}, [], [(0, 1, 0)], 5
        f.done, f.keys, f.ms, f.t0 = 3, 40, 2000, 0
        f.scores, f.frames = {0: 77}, {}
        f.whole = [{"playthrough": "s%d-1" % n, "over": "complete"}]
        f.session, f.parent, f.best = "s%d" % n, None, types.SimpleNamespace(value=0)
        return f
    d = playbot.Diary()
    playbot.play({"seed": 3, "way": "fighter"}, collections.Counter(), lambda k: None, lambda b: None, d.see, limit=300)
    d = d.take()
    with tempfile.TemporaryDirectory() as t:
        f = farm(t, 2)
        assert f.files() == []
        f.diary(0, {"run": 0, "way": "fighter"}, d)
        f.diary(0, {"run": 4, "way": "story"}, d)
        assert f.past[0][0]["score"] == 77 and not f.scores
        f.diary(1, {"run": 1, "way": "masher"}, d)
        assert not f.fair.cells
        f.diary(1, {"run": 3, "way": "learner", "practice": True}, d)
        assert not f.fair.cells, "a run from a save is no fair one"
        f.diary(1, {"run": 5, "way": "learner"}, d)
        one = playbot.Tally()
        one.add(d)
        assert f.fair.pack() == one.pack()
        f.seen["been:Peebles"] = 7
        name = f.save()
        assert name != f.save() and len(f.files()) == 2 and f.files()[0]["done"] == 3
        for n in (2, 1, 5):                 # as many bots as then, fewer, more
            g = farm(t, n)
            g.done = 0
            kept = g.open(name)
            assert kept in [x["name"] for x in g.files()] and (g.done, g.keys, g.seen["been:Peebles"]) == (3, 40, 7)
            assert g.everyone.pack() == json.loads(json.dumps(f.everyone.pack())) and len(g.bots) == len(g.past) == n
            assert g.fair.pack() == json.loads(json.dumps(f.fair.pack()))
            assert g.bots[0].row() == f.bots[0].row() and g.ran[0] == 2 and len(g.past[0]) == 1
            g.diary(0, {"run": 9, "way": "story"}, d)       # and it goes on counting
            assert g.bots[0].row()["ms"] == 3 * f.fair.row()["ms"]
        for bad in ("../" + name, "nothing.json", ""):
            try:
                f.open(bad)
                assert False, bad
            except ValueError:
                pass


def test_the_learners_go_back_to_their_best_memory():
    b = playbot.Brain()
    def runs(score):
        out = []
        for _ in range(b.LONG):
            b.learn(GENES, score, [("0.1", "npc:x", 0, float(score))], [], {})
            out.append(b.judge())
        assert not any(out[:-1])
        return out[-1]
    assert not runs(300) and not runs(400) and b.top[0] == 400
    good = json.dumps([b.ways, b.usual, b.hits])
    assert not runs(380), "a little less may be bad luck"
    assert json.dumps([b.ways, b.usual, b.hits]) != good
    assert runs(300) and json.dumps([b.ways, b.usual, b.hits]) == good and b.top[0] == 395
    b.ways["0|npc:x"][1] = 1.0
    assert json.dumps(b.top[1:]) == good, "the kept memory is a copy"
    again = playbot.Brain().unpack(json.loads(json.dumps(b.pack())))
    assert again.pack() == b.pack()
    old = {k: v for k, v in b.pack().items() if k not in ("top", "lately")}
    assert playbot.Brain().unpack(old).top is None, "a memory from before opens"


def test_who_beat_the_bot_is_known():
    d, t = playbot.Diary(), playbot.Tally()
    playbot.play({"seed": 3, "way": "fighter"}, collections.Counter(), lambda k: None, lambda b: None, d.see, limit=1500)
    t.add(d.take())
    assert [sum(f[i] for f in t.foes.values()) for i in (0, 1)] == [t.row()["win"], t.row()["lose"]] and t.foes, t.foes
    assert playbot.Tally.unpack(json.loads(json.dumps(t.pack()))).foes == t.foes


def test_a_playthrough_goes_on_into_new_game_plus():
    """The ending is there: the bot saves, switches off and on and takes NEW GAME+. The next run goes on from the card."""
    import harness
    from dbound import savefile
    from dbound.world import World
    st = harness.FakeVM().storage
    w = World(3)
    w.give_starter("Gilla")
    w.seal_legacy()
    savefile.write(st, w.to_dict(), 0)
    card = {k: v for k, v in st.files.items() if k.startswith("picoware/dustbound/save")}
    marks, bugs, d = [], [], playbot.Diary()
    setup = {"seed": 4, "way": "full", "easy": True, "files": card}
    g = playbot.play(setup, collections.Counter(), marks.append, bugs.append, d.see, limit=7000)
    assert not bugs and "round:1" in marks and g.far[0] == 1 and g.keys.count("^") >= 2, (bugs, g.far)
    assert d.take()["stats"]["round"] == 1
    g2 = playbot.play(dict(setup, files=g.card), collections.Counter(), lambda k: None, bugs.append, lambda *a: None, limit=50)
    assert not bugs and g2.far[0] == 1, "it went on in round 1"
    again = playbot.Game(json.loads(json.dumps(setup)), lambda *a: None)
    again.begin()
    for c in g.keys[len(again.keys):]:
        again.tick(c)
    assert {k: again.vm.storage.files[k] for k in g.card} == g.card, "a report of such a run plays again"


def test_the_log_tells_all_of_a_run():
    """Its line in the log adds up, and a run of the best players is theirs alone."""
    t, d = playbot.Tally(), playbot.Diary()
    t.moves, t.fights = [], []
    setup = {"seed": 1, "way": "fighter", "run": 7, "id": "s-000007", "session": "s"}
    g = playbot.play(setup, collections.Counter(), lambda k: None, lambda b: None, d.see, limit=1500)
    d = d.take()
    t.add(d)
    for k in ("line", "log", "moves", "fights"):
        getattr(t, k).extend(d[k])
    r = json.loads(json.dumps(playbot.record(g, t, 0, 2)))
    assert (r["id"], r["mode"], r["slot"], r["score"], r["practice"]) == ("s-000007", "mixed", 2, None, False)
    assert r["win"] == sum(f[7] is True for f in r["fights"]) > 0 and r["lose"] == sum(f[7] is False for f in r["fights"]), r["fights"]
    assert all(f[8] > 0 and f[5] > 0 and f[6] > 0 for f in r["fights"]) and r["talk"] and all(len(x) == 3 for x in r["talk"])
    assert len(r["moves"]) == sum(m[1] for m in r["maps"].values()) and r["moves"][0] == [0, "Peebles"] and r["moves"][-1][1] == r["last"]["map"]
    b, rnd = playbot.Brain(), playbot.random.Random(1)
    b.pool = [[dict(GENES, value=float(i)), 30, 100.0 * i] for i in range(1, 11)] + [[dict(GENES, value=20.0), 2, 9999.0]]
    assert {b.champion(rnd)["value"] for _ in range(200)} == {float(i) for i in range(3, 11)}, "the eight best, as they are, and nobody who was lucky twice"
    assert playbot.setup_for(3, 5, True) == {"seed": 8, "way": "complete", "easy": False, "best": True}


def test_the_best_want_everything_and_go_on_where_they_were():
    """Two runs of one playthrough: the second has all that the first had, and both plays again key by key."""
    bugs, setup = [], {"seed": 5, "way": "complete", "easy": False, "run": 1, "genes": GENES, "best": True, "whole": {"id": "s-1"}}
    g = playbot.play(setup, collections.Counter(), lambda k: None, bugs.append, lambda *a: None, limit=2500)
    b = g.bot
    want = b.complete()
    assert not bugs and {k: n for k, (_, n) in want.items()} == {k: len(v) for k, v in b.all.items()}, (bugs, want)
    assert set(want) == set(b.KINDS) and want["places"][1] == len(playbot.Bot.land) and want["critters"][1] == len(g.data.SPECIES)
    assert want["places"][0] > 5 and want["people"][0] > 5 and want["jobs"][0] + want["notes"][0] > 1, want
    was = json.loads(g.card["picoware/dustbound/save.json"])
    assert "cheats" not in was["n"]
    whole = json.loads(json.dumps(b.pack()))
    g2 = playbot.play(dict(setup, seed=6, run=2, files=g.card, whole=whole), collections.Counter(), lambda k: None, bugs.append, lambda *a: None, limit=800)
    assert not bugs and json.loads(g2.card["picoware/dustbound/save.json"])["steps"] > was["steps"] and all(g2.bot.have[k] >= b.have[k] for k in b.have)
    assert {(k, n) for _, k, n in g2.bot.got} == {(k, n) for k in b.have for n in g2.bot.have[k] - b.have[k]}
    w = g2.world.World.from_dict(was)
    full = playbot.Finisher(g2, collections.Counter(), lambda k: None, playbot.Brain())
    full.have = {k: set(v) for k, v in full.all.items()}
    full.have["trainers"].discard("cinder")
    full.g.step = 9
    full.notice(g2.app, w)
    assert full.over is None
    full.add("trainers", "cinder")
    full.notice(g2.app, w)
    assert full.over == "complete" and not full.missing()
    full = playbot.Finisher(g2, collections.Counter(), lambda k: None, playbot.Brain())
    full.total, full.last, full.best = 10 ** 6, 0, 100
    full.old, full.hadf = (w, w.map, len(w.flags)), set(w.flags)
    full.notice(g2.app, w)
    assert full.over == "stuck"


def test_the_best_answer_gets_the_job_done():
    """They look ahead in a talk: what finishes a job comes first, what loses it never."""
    setup = {"seed": 5, "way": "complete", "easy": False, "run": 1, "genes": GENES, "whole": {"id": "s-1"}}
    g = playbot.Game(setup, lambda *a: None)
    b, w = playbot.Finisher(g, collections.Counter(), lambda k: None, playbot.Brain()), g.world.World()

    def best(tid, node):
        from dbound import talk
        cs = [c for c in b.tree(tid)[0][node] if c[0] == "c" and talk.test(w, c[1])]
        return max(cs, key=lambda c: b.choice(b.tree(tid)[0], c, w, (node,)))[2]
    w.caps = 100
    had = set(w.flags)
    assert "80 caps" in best("pip", "ask")
    assert "Walk with me" in best("tam", "start")
    assert "Wake her" in best("queen", "ask"), "a critter sent away can't be snared"
    assert set(w.flags) == had, "looking ahead changes nothing"


def test_the_log_becomes_parts_and_loses_nothing():
    """... also when its drive comes and goes, and it never makes a folder where a drive should be."""
    import gzip, time
    RunLog = playbot.RunLog

    def ids(*folders):
        out = []
        for d in folders:
            for n in sorted(os.listdir(d)):
                with (gzip.open if n.endswith(".gz") else open)(os.path.join(d, n), "rt") as t:
                    ls = [json.loads(x) for x in t]
                assert ls[0]["dustbound-runs"] == 1, n
                out += [x["id"] for x in ls[1:]]
        return sorted(out)
    with tempfile.TemporaryDirectory() as d:
        saves, drive = os.path.join(d, "saves"), os.path.join(d, "ExtSSD")
        os.mkdir(drive)
        far, home = os.path.join(drive, "Bot logs"), os.path.join(saves, "runs")
        assert RunLog.setting(saves) is None and not os.path.exists(saves)
        assert RunLog.setting(saves, far) == far == RunLog.setting(saves), "remembered"
        log = RunLog(saves, "s1", far)
        log.PART, log.FREE, there = 300, 0, [True]
        log.there = lambda f: there[0]
        log.add({"dustbound-runs": 1, "session": "s1"})
        log.start()

        def some(a, b, state):
            for i in range(a, b):
                log.add({"id": i, "x": "y" * 40})
            end = time.time() + 10
            while (log.todo.qsize() or log.doing) and time.time() < end:
                time.sleep(.01)
            assert log.state == state, log.state
        some(0, 30, "on")
        assert ids(far) == list(range(30)) and "s1-002.jsonl.gz" in os.listdir(far) and not os.path.exists(home)
        there[0] = False
        some(30, 40, "on: Mac, the log drive is missing")
        assert ids(home) == list(range(30, 40)) and all("-mac" in n for n in os.listdir(home)), os.listdir(home)
        there[0] = True
        some(40, 42, "on")
        log.close()
        assert ids(far, home) == list(range(42)) and all(n.endswith(".gz") for f in (far, home) for n in os.listdir(f))
        log.FREE = 1 << 62
        log.write("{}\n")
        assert log.state == "off: disk full" and ids(far, home) == list(range(42))
        # a log that broke off becomes a part at the next start, unless it may still be in use
        log = RunLog(saves, "s2")
        log.head, log.FREE = '{"dustbound-runs":1}\n', 0
        log.write('{"id":50}\n')
        p = os.path.join(home, "s2.jsonl")
        with open(p, "a") as f:
            f.write('{"id":')
        log.write('{"id":51}\n')
        with open(p) as f:
            assert f.read().splitlines()[-2:] == ['{"id":', '{"id":51}'], "a broken line stays alone"
        log = RunLog(saves, "s3")
        log.leftovers()
        assert os.path.exists(p)
        os.utime(p, (1, 1))
        log.leftovers()
        assert not os.path.exists(p) and os.path.exists(p[:-6] + "-001.jsonl.gz")
        assert RunLog.setting(saves, "") is None, "back home"
    assert not RunLog.there("/Volumes/No such drive/logs") and not RunLog.there("/Volumes") and RunLog.there("/tmp/x")


def test_places_to_grow_have_open_land():
    from dbound import world
    maps = world.all_maps()
    pos, _ = playbot.atlas(maps)
    land = playbot.frontier(maps, pos)
    assert set(land) == {k for k, m in maps.items() if "indoor" not in m}
    assert "N" not in land["Peebles"] and {s for v in land.values() for s in v} == set("NESW")


def test_no_bot_goes_in_circles_in_a_talk():
    """Marshal Cinder's questions lead back to each other, and only one answer ends them."""
    class G:
        setup, said, step = {"way": "chapter", "seed": 1}, [], 0

    class Talk:
        tk_sel, tk_head = 0, ("", "Marshal Cinder")

        class tk:
            shown = [(0, 0, "Why?"), (0, 0, "Who?"), (0, 0, "Settle it")]
    bot = playbot.Bot(G, collections.Counter({"talk:Marshal Cinder>Settle it": 9000}), lambda k: None)
    said = []
    for _ in range(12):
        Talk.tk.shown = list(Talk.tk.shown)
        while bot.answer(Talk) != "a":
            Talk.tk_sel = (Talk.tk_sel + 1) % 3
        said.append(Talk.tk_sel)
    assert 2 in said, said


def test_a_question_after_a_long_walk_is_no_trap():
    found = []
    G = type("G", (), {"found": lambda self, *what: found.append(what[0]), "setup": {"way": "story", "seed": 1}})()
    G.app = type("A", (), {"mode": "yesno", "w": None, "bt": None, "page": None})()
    bot = playbot.Bot(G, collections.Counter(), lambda k: None)
    bot.mode, bot.menu = "world", playbot.STUCK * 2     # (a thousand keys on the road, and only then the question)
    bot.watch()
    assert found == [], found
    bot.mode = "yesno"
    bot.watch()
    assert found == ["a screen nobody gets out of"], found


def test_what_was_learned_outlives_the_farm():
    with tempfile.TemporaryDirectory() as t:
        f = playbot.Farm.__new__(playbot.Farm)
        f.saves = os.path.join(t, "saves")
        f.brain = playbot.Brain()
        f.keep()
        assert not os.path.exists(f.saves), "nothing learned, nothing written"
        f.brain.learn(GENES, 120, [("0.1", "stroll", 0, 5.0)], [], {})
        f.keep()
        assert f.recall().pack() == f.brain.pack() and os.listdir(f.saves) == ["brain.json"]
        with open(f.memory(), "w") as o:
            o.write("{broken")
        assert f.recall().runs == 0 and os.listdir(f.saves) == ["brain.json.bad"], "put aside, not lost"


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
