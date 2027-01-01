import copy, json, os, sys
HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "apps"))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, os.path.join(HERE, "stubs"))
import harness
from dbound import data, savefile, world
from dbound.book import FileCard
from dbound.mon import Mon
from dbound.world import World, SAVE_V, alias
import evaluate_save as ev
import balance_sim as bs

world.mount(FileCard())         # the maps come from apps/dbound/maps.txt
MAPS = world.all_maps()

FIXTURE = os.path.join(HERE, "fixtures", "save-playtest1.json")


def load():
    return alias(json.load(open(FIXTURE)))     # (alias: as if written with today's names)


def levels(findings, kind):
    return [t for lv, t in findings if lv == kind]


def v2_save():
    """A v2 save as the game writes it: counters, play time, a critter in the box."""
    w = World(seed=4)
    w.give_starter("Tinker")
    w.add_caught(Mon("Glowrat", 4, w.rnd))
    w.storage.append(Mon("Yipper", 5, w.rnd))
    w.own("Yipper")
    w.stats = {"wild": 5, "trainer": 1, "win": 4, "run": 1, "caught": 1, "use:Snare": 2, "doc": 1}
    w.play_ms = 754321
    return json.loads(json.dumps(w.to_dict()))


# ---- the real save from the first full playthrough (v1.0.1, on the PicoCalc, 2026-11-28)
def test_playtest_save_loads_and_upgrades():
    """Every future version must still load a save written by v1.0.1, keeping every value."""
    d = load()
    again = World.from_dict(d).to_dict()
    assert {k: again[k] for k in d if k != "v"} == {k: d[k] for k in d if k != "v"}
    assert (again["v"], again["gv"], again["t"], again["n"]) == (SAVE_V, data.VERSION, 0, {})


def test_v2_save_round_trips():
    d = v2_save()
    w = World.from_dict(d)
    assert w.to_dict() == d
    assert (w.play_ms, w.stats["use:Snare"], w.storage[0].species) == (754000, 2, "Yipper")


# ---- save.json + save.bak on a fake SD card (the same calls as Picoware's Storage)
class FakeCard:
    def __init__(self):
        self.files = {}
        self.dirs = set()
        self.fail_writes = False

    def exists(self, p):
        return p in self.files or p in self.dirs

    def mkdir(self, p):
        self.dirs.add(p)
        return True

    def read(self, p, mode="r", index=0, count=0):
        s = self.files.get(p, "")
        return s[index:index + count] if count else s[index:]

    def write(self, p, s, mode="w"):
        if self.fail_writes:
            return False
        self.files[p] = s if mode == "w" else self.files.get(p, "") + s
        return True

    def remove(self, p):
        return self.files.pop(p, None) is not None

    def size(self, p):
        return len(self.files.get(p, ""))

    def deserialize(self, p):
        try:
            return json.loads(self.files[p])
        except (KeyError, ValueError):
            return {}                       # what Picoware returns for a bad file


def test_save_keeps_the_previous_save_as_backup():
    card = FakeCard()
    a, b = v2_save(), v2_save()
    b["steps"] = 99
    assert savefile.write(card, a) and savefile.BAK not in card.files
    assert savefile.write(card, b)
    assert json.loads(card.files[savefile.SAVE])["steps"] == 99
    assert json.loads(card.files[savefile.BAK]) == a


def test_a_damaged_save_never_replaces_the_backup():
    card = FakeCard()
    good = v2_save()
    savefile.write(card, good)
    savefile.write(card, good)                          # backup = good
    card.files[savefile.SAVE] = card.files[savefile.SAVE][:40]     # power died mid-write
    savefile.write(card, v2_save())
    assert json.loads(card.files[savefile.BAK]) == good


def test_load_falls_back_to_the_backup():
    card = FakeCard()
    savefile.write(card, v2_save())
    savefile.write(card, v2_save())
    card.files[savefile.SAVE] = '{"v": 2, "map": "Rou'
    seen = []
    w, bak = savefile.read(card, lambda where, e: seen.append(where))
    assert w is not None and bak and w.party[0].species == "Tinker"
    assert seen == ["load " + savefile.SAVE]
    card.files[savefile.BAK] = "{}"
    w, bak = savefile.read(card, lambda where, e: seen.append(where))
    assert w is None and not bak and len(seen) == 3
    assert savefile.read(FakeCard()) == (None, False)


def test_damaged_values_fail_the_load_instead_of_the_game():
    """A play time or counter that isn't a number would crash the game later, mid-play. The loader
    rejects it instead, so CONTINUE falls back to save.bak."""
    card = FakeCard()
    savefile.write(card, v2_save())
    bad = v2_save()
    bad["n"]["win"] = "lots"
    savefile.write(card, bad)
    w, bak = savefile.read(card)
    assert w is not None and bak and w.stats["win"] == 4


def test_a_failed_write_reports_failure():
    card = FakeCard()
    card.fail_writes = True
    assert not savefile.write(card, v2_save())
    card = FakeCard()
    card.size = lambda p: 10                            # the card kept only part of it
    assert not savefile.write(card, v2_save())


def test_playtest_save_facts():
    w = World.from_dict(load())
    assert [m.species for m in w.party] == ["Yipper", "Flyblow", "Glowrat", "Scorpling", "Tinker", "Hornback"]
    assert (w.map, w.px, w.py, w.steps, w.caps) == ("Brush Creek", 5, 3, 2352, 10)
    assert {"beat:sal", "beat:moe", "beat:vex", "boss", "starter"} <= set(w.flags)
    assert w.dex_state("Rattler") == 1 and w.dex_state("Gilla") == 0


def test_evaluator_accepts_the_real_save():
    findings, w = ev.check_save(load())
    assert w is not None
    assert not levels(findings, ev.ERR) and not levels(findings, ev.WARN), findings


# ---- the first real v2 save and log: v1.1.0 on the PicoCalc, playtest 2 (2026-11-28).
# tests/fixtures/playtest2/ is the card's picoware/dustbound/ folder as it came back.
PT2 = os.path.join(HERE, "fixtures", "playtest2")


def load2():
    return alias(json.load(open(os.path.join(PT2, "save.json"))))


def test_device_v2_save_loads_and_keeps_every_value():
    """Every future version must load the v2 save v1.1.0 wrote on the PicoCalc, keeping every value."""
    d = load2()
    w = World.from_dict(d)
    again = w.to_dict()
    assert {k: again[k] for k in d if k not in ("v", "gv")} == {k: d[k] for k in d if k not in ("v", "gv")}
    assert [m.species for m in w.party] == ["Rattler", "Gilla", "Hornback", "Flyblow", "Yipper", "Scorpling"]
    assert [m.species for m in w.storage] == ["Glowrat"]
    assert (w.play_ms, w.stats["wild"], w.stats["trainer"], w.stats["lose"], w.stats["caught"]) == \
        (1630000, 11, 4, 2, 6)
    findings, _ = ev.check_save(load2())
    assert not levels(findings, ev.ERR) and not levels(findings, ev.WARN), findings


def test_device_log_summary():
    """The device's own log: the memory numbers HARDWARE.md and roadmap 0.3 quote."""
    lines = ev.summarize_log(open(os.path.join(PT2, "log.txt")).read())
    assert lines[0] == "LOG: 2 session(s), 2 ended with a clean exit, 0 error(s)"
    row = {ln[4:26].strip(): ln.split()[-3:] for ln in lines if ln.startswith("    ")}
    assert row["title"] == ["101456", "56232", "(2)"] and row["map"] == ["66368", "45401", "(44)"]
    assert row["battle start"] == ["65344", "45378", "(15)"]
    assert row["battle end"] == ["62816", "22764", "(15)"]


# ---- playtest 3: v1.1.2 on the PicoCalc, both bosses beaten (2026-12-28).
# tests/fixtures/playtest3/ is the card's picoware/dustbound/ folder as it came back.
PT3 = os.path.join(HERE, "fixtures", "playtest3")


def raw3(name="save.json"):
    return open(os.path.join(PT3, name)).read()


def test_the_save_that_beat_the_last_boss_loads_and_keeps_every_value():
    """Every future version must load the save v1.1.2 wrote after Mayor Volta fell. What a newer
    format adds is added; nothing the player earned is changed."""
    was = alias(json.loads(raw3()))
    assert (was["v"], was["gv"], was["map"], was["x"], was["y"]) == (2, "v1.1.2", "Route 73", 5, 2)
    card = FakeCard()
    card.files[savefile.SAVE], card.files[savefile.BAK] = raw3(), raw3("save.bak")
    w, from_backup = savefile.read(card)                # the way CONTINUE loads it
    assert w is not None and not from_backup and not w.moved
    now = w.to_dict()
    same = [k for k in was if k not in ("v", "gv", "heal", "flags", "n")]
    assert {k: now[k] for k in same} == {k: was[k] for k in same}
    assert now["flags"] == sorted(was["flags"] + ["end"])                   # beating her was the ending then
    assert now["n"] == dict(was["n"], **{"tier:vex": 3, "tier:volta": 3})   # (the test of old wins says why)
    assert now["heal"] == ["Hillsboro Clinic", 5, 3, "up"]                     # the medic has a room now
    assert (w.map, w.px, w.py, w.face) == ("Route 73", 5, 2, "right")
    assert [(m.species, m.level) for m in w.party] == [("Burrowl", 16), ("Scorpling", 13), ("Rattler", 14),
                                                       ("Yipper", 14), ("Glowrat", 14), ("Tinker", 12)]
    assert [(m.species, m.level) for m in w.storage] == [("Glowrat", 3), ("Gilla", 6)]
    assert (w.caps, w.steps, w.play_ms) == (147, 2342, 4934000)
    assert [w.stats[k] for k in ("wild", "trainer", "win", "lose", "run", "caught")] == [50, 10, 48, 3, 4, 5]


def test_the_evaluator_accepts_the_save_and_the_backup_of_playtest_3():
    for name, volta in (("save.json", True), ("save.bak", False)):      # (the backup: before her last fight)
        findings, w = ev.check_save(alias(json.loads(raw3(name))))
        assert w is not None and not levels(findings, ev.ERR) and not levels(findings, ev.WARN), (name, findings)
        assert (w.tier("vex"), w.tier("volta"), "end" in w.flags) == (3, 3 if volta else 0, volta), name


def test_the_card_of_playtest_3_counts_as_finished():
    """The title offers NEW GAME+ for it: beating Mayor Volta was the ending in v1.1.2."""
    card = FakeCard()
    card.files[savefile.SAVE] = raw3()
    assert savefile.peek(card)[5]
    card.files[savefile.SAVE] = raw3("save.bak")        # she still stood when the backup was written
    assert not savefile.peek(card)[5]


def test_the_log_of_playtest_3():
    """Three launches, each after its own power-on: the first logged no exit (switched off at the
    title), and the third began before the second had ended by the power-on clock. So no launch
    is compared with another, and nothing counts as lost between launches."""
    lines = ev.summarize_log(raw3("log.txt"))
    assert lines[0] == "LOG: 3 session(s), 2 ended with a clean exit, 0 error(s)"      # (the exit of the
    assert any("no exit" in ln and "10s after power-on" in ln for ln in lines), lines   # older session, cut
    row = {ln[4:26].strip(): ln.split()[-3:] for ln in lines if ln.startswith("    ")}   # off above, isn't one)
    assert row["title"] == ["144688", "77387", "(3)"] and row["map"] == ["120432", "77199", "(102)"]
    assert row["battle start"] == ["120704", "77188", "(50)"]
    assert row["battle end"] == ["119744", "77199", "(50)"]
    text = "\n".join(lines)
    assert "launch 1" not in text and "lost between launches" not in text, text


# ---- the evaluator must notice damage
def broken(mutate):
    d = copy.deepcopy(load())
    mutate(d)
    return ev.check_save(d)[0]


def test_evaluator_catches_corruption():
    cases = {
        "exp below the level": lambda d: d["party"][4].__setitem__("x", 10),
        "ap above max": lambda d: d["party"][0]["p"].__setitem__(0, 99),
        "hp above max": lambda d: d["party"][0].__setitem__("h", 500),
        "unknown species": lambda d: d["party"][0].__setitem__("s", "Dodo"),
        "unknown item": lambda d: d["bag"].__setitem__("Nuke", 1),
        "negative caps": lambda d: d.__setitem__("caps", -5),
        "inside a wall": lambda d: d.update(x=0, y=0),
        "on the doc": lambda d: d.update(map="Clinic", x=4, y=1),
        "on a trainer who has not lost": lambda d: d.update(map="Route 73", x=7, y=17),
        "bad status": lambda d: d["party"][1].__setitem__("st", "burning"),
        "seven critters": lambda d: d["party"].append(copy.deepcopy(d["party"][0])),
        "boss flag without the win": lambda d: d["flags"].remove("boss"),
        "item that isn't there": lambda d: d["flags"].append("item:Route 41:0:0"),
        "dv out of range": lambda d: d["party"][2].__setitem__("d", [1, 2, 3, 4, 99]),
        "move not in the table": lambda d: d["party"][2]["m"].__setitem__(0, "Hyper Beam"),
    }
    for name, mutate in cases.items():
        assert levels(broken(mutate), ev.ERR), "not caught: " + name


def test_a_save_on_the_cell_a_beaten_trainer_left_is_not_damage():
    """Vex walks up to you, so after the fight the cell it stood on (on the way north) is free."""
    d = copy.deepcopy(load())
    d.update(map="Brush Creek", x=5, y=2)
    findings, w = ev.check_save(d)
    assert not levels(findings, ev.ERR), findings
    assert (w.px, w.py) == (5, 2) and w.npc_at(5, 2) is None and w.npc_at(5, 3)["id"] == "vex"


def test_evaluator_warns_on_odd_but_loadable_saves():
    f = broken(lambda d: d["flags"].append("own:Rattler"))
    assert any("Rattler" in t for t in levels(f, ev.WARN))
    f = broken(lambda d: d.__setitem__("extra", 1))
    assert any("extra" in t for t in levels(f, ev.WARN))
    f, w = ev.check_save({"v": 1})
    assert w is None and levels(f, ev.ERR)


def test_evaluator_reads_v2_saves():
    findings, w = ev.check_save(v2_save())
    assert w is not None and not levels(findings, ev.ERR) and not levels(findings, ev.WARN), findings
    text = "\n".join(ev.describe(v2_save(), w))
    assert "play time 0:12 h" in text and "5 wild, 1 trainer -> 4 won" in text and "Snare x2" in text

    def v2(mutate):
        d = v2_save()
        mutate(d)
        return ev.check_save(d)[0]
    assert levels(v2(lambda d: d.pop("n")), ev.ERR)
    assert levels(v2(lambda d: d.__setitem__("t", -3)), ev.ERR)
    assert levels(v2(lambda d: d["n"].__setitem__("win", -1)), ev.ERR)
    assert levels(v2(lambda d: d["n"].__setitem__("win", 9)), ev.WARN)        # 6 started, 11 ended
    assert levels(v2(lambda d: d["n"].__setitem__("dance", 1)), ev.WARN)
    assert levels(v2(lambda d: d["box"].extend([d["box"][0]] * 20)), ev.ERR)  # 21 in the box
    gone = v2(lambda d: d["box"].clear())                                       # Yipper is gone
    assert any("Yipper" in t for t in levels(gone, ev.WARN))
    released = v2(lambda d: (d["box"].clear(), d["n"].__setitem__("released", 1)))
    assert not levels(released, ev.WARN) and any("released" in t for t in levels(released, ev.OK))


def test_the_evaluator_knows_the_tries_a_boss_took():
    def v2(mutate):
        d = v2_save()                           # playtest 2: Sal and Moe beaten, Vex not
        d["flags"] = sorted(d["flags"] + ["beat:vex", "boss"])
        mutate(d)
        return d, ev.check_save(d)
    d, (f, w) = v2(lambda d: d["n"].__setitem__("tier:vex", 2))
    assert not levels(f, ev.ERR) and not levels(f, ev.WARN), f
    assert "Boss Vex on try 2" in "\n".join(ev.describe(d, w))
    d, (f, w) = v2(lambda d: d["n"].__setitem__("lost:vex", 5))        # counted losses, no tier kept
    assert "Boss Vex on try 3+" in "\n".join(ev.describe(d, w)) and not levels(f, ev.ERR)
    def before_v13(d):                          # the same save as v1.1.2 wrote it: five fights with
        d["v"] = 2                              # trainers, three of them beaten, no count per boss
        for k in ("k", "rep", "ng", "pa"):
            d.pop(k)
        d["n"].update(trainer=5, win=6, lose=2)
        d["flags"] = sorted(d["flags"] + ["beat:sal", "beat:moe"])
    d, (f, w) = v2(before_v13)
    assert not levels(f, ev.ERR) and not levels(f, ev.WARN), f
    assert any("Boss Vex was beaten before v1.3" in t and "treated as try 3+" in t for t in levels(f, ev.OK)), f
    assert "Boss Vex treated as try 3+ (won before v1.3)" in "\n".join(ev.describe(d, w))
    d, (f, w) = v2(lambda d: (before_v13(d), d["n"].update(trainer=3, win=4, lose=0)))     # no fight lost
    assert "Boss Vex on try 1" in "\n".join(ev.describe(d, w)) and not any("treated" in t for t in levels(f, ev.OK))
    d, (f, w) = v2(lambda d: (before_v13(d), d["n"].pop("trainer"), d["n"].update(wild=10)))    # no counter
    assert "Boss Vex treated as try 1 (won before v1.3, tries unknown)" in "\n".join(ev.describe(d, w))
    assert levels(v2(lambda d: d["n"].__setitem__("tier:vex", 7))[1][0], ev.ERR)
    assert levels(v2(lambda d: d["n"].__setitem__("tier:volta", 1))[1][0], ev.WARN)     # not beaten
    assert levels(v2(lambda d: d["n"].__setitem__("tier:nobody", 1))[1][0], ev.WARN)


def test_the_evaluator_tells_a_trainer_talked_past_from_one_beaten():
    """A tree can settle a trainer without a fight (Sal's toll, Bo's wiring): beat:<id> is set and
    no prize is paid. The report must not count those as wins or as caps earned."""
    def told(*flags):
        d = v2_save()
        d["flags"] = sorted(set(d["flags"]) | set(flags))
        return "\n".join(ev.describe(d, ev.check_save(d)[1]))
    moe = next(n for m in ev.MAPS.values() for n in m["npcs"] if n["id"] == "moe")
    prize = moe.get("reward", 20) * moe["team"][-1][1]
    t = told("beat:sal", "echo:paid_sal", "beat:moe", "boss", "beat:vex", "beat:bo", "echo:outread_bo")
    assert "STORY: trainers beaten: Prospector Moe, Boss Vex; talked past: Drifter Sal, Mechanic Bo; still to fight:" in t, t
    vex = next(n for m in ev.MAPS.values() for n in m["npcs"] if n["id"] == "vex")
    assert "; %d earned from trainer prizes" % (prize + vex.get("reward", 20) * vex["team"][-1][1]) in t, t
    t = told("beat:sal", "echo:scared_sal")                 # the other way past him
    assert "trainers beaten: none; talked past: Drifter Sal; still to fight:" in t, t
    sal = next(n for m in ev.MAPS.values() for n in m["npcs"] if n["id"] == "sal")
    t = told("beat:sal", "beat:bo")                         # fought: no tree left its mark
    assert "trainers beaten: Drifter Sal, Mechanic Bo; still to fight:" in t and "talked past" not in t, t
    assert "; %d earned from trainer prizes" % (sal.get("reward", 20) * sal["team"][-1][1] + 20 * 11) in t, t


def test_the_evaluator_knows_the_messages_that_were_read():
    def check(*flags):
        d = v2_save()
        d["flags"] = sorted(d["flags"] + list(flags))
        return ev.check_save(d)[0]
    f = check("r:clinic_log", "r:vex_after")            # trees the terminal and the dex list
    assert not levels(f, ev.ERR) and not levels(f, ev.WARN), f
    assert any("flag r:pip: no list opens the tree pip" in t for t in levels(check("r:pip"), ev.WARN))
    assert any("flag r:nothing: no list opens the tree nothing" in t for t in levels(check("r:nothing"), ev.WARN))


def test_the_evaluator_knows_jobs():
    def check(*flags):
        d = v2_save()
        d["flags"] = sorted(d["flags"] + list(flags))
        f, w = ev.check_save(d)
        return f, "\n".join(ev.describe(d, w))
    f, text = check("job:census", "job:pup", "done:pup")
    assert not levels(f, ev.ERR) and not levels(f, ev.WARN), f
    assert "JOBS: Doc's Census (open), Pup's Sting (done)" in text
    assert "job:census" not in text.split("CHOICES:")[1].split("\n")[0]       # jobs have their own line
    f, text = check("job:pup", "fail:pup")
    assert "JOBS: Pup's Sting (failed)" in text and not levels(f, ev.WARN)
    assert "JOBS: none taken" in check()[1]
    assert any("flag job:nothing: no such job" in t for t in levels(check("job:nothing")[0], ev.WARN))
    assert any("flag done:census without job:census" in t for t in levels(check("done:census")[0], ev.WARN))


def test_evaluator_knows_the_clinic_to_wake_up_in():
    d = v2_save()
    d["heal"] = ["Clinic", 4, 3, "up"]
    findings, w = ev.check_save(d)
    assert w is not None and not levels(findings, ev.ERR) and not levels(findings, ev.WARN), findings
    d["heal"] = ["Clinic", 0, 0, "up"]                  # inside a wall
    assert any("wake up in" in t for t in levels(ev.check_save(d)[0], ev.WARN))


def test_log_summary():
    log = "\n".join([
        "== start, 40s after power-on",
        "    0 v1.1.0 title | free 90000 used 150000 big 60000",
        "    9 map Route 41 | free 80000 used 160000 big 50000",
        "   30 battle wild Glowrat Lv3 | free 70000 used 170000 big 40000",
        "   31 ERROR in draw battle (recovered): MemoryError: memory allocation failed, allocating 9000 bytes"
        " | free 20000 used 220000 big 8000",
        "      Traceback (most recent call last):",
        '        File "dbound/app.py", line 181, in _draw',
        "   55 battle end win | free 60000 used 180000 big 30000",
        "   70 battle sal Yipper Lv5 | free 75000 used 165000 big 45000",
        "   80 exit",
        "== start, 900s after power-on",
        "    0 v1.1.0 title | free 85000 used 155000 big 55000",
    ])
    lines = ev.summarize_log(log)
    text = "\n".join(lines)
    assert "2 session(s), 1 ended with a clean exit, 1 error(s)" in text
    row = {ln[4:26].strip(): ln.split()[-3:] for ln in lines if ln.startswith("    ")}
    assert row["battle start"] == ["70000", "40000", "(2)"]      # the lowest of the two battles
    assert row["title"] == ["85000", "55000", "(2)"] and row["map"] == ["80000", "50000", "(1)"]
    assert row["at an error"] == ["20000", "8000", "(1)"]
    assert "error: draw battle (recovered): MemoryError" in text and "allocating 9000 bytes" in text


def test_log_summary_compares_the_launches_of_one_power_on():
    log = "\n".join([
        "== start, 40s after power-on | free 230000 used 120000 big 200000",
        "    0 v1.3.0 title | free 178000 used 172000 big 90000",
        "   80 exit",
        "   80 unloaded | free 229000 used 121000 big 190000",
        "== start, 200s after power-on | free 228000 used 122000 big 190000",
        "    0 v1.3.0 title | free 169000 used 181000 big 80000",
        "  300 exit",
        "  300 unloaded | free 204000 used 146000 big 150000",
        "== start, 600s after power-on | free 203000 used 147000 big 150000",
        "    0 v1.3.0 title | free 144000 used 206000 big 70000",
        "== start, 30s after power-on | free 231000 used 119000 big 200000",     # switched off and on
        "    0 v1.3.0 title | free 179000 used 171000 big 90000",
    ])
    lines = [" ".join(ln.split()) for ln in ev.summarize_log(log)]
    text = "\n".join(lines)
    assert "LOG: 4 session(s), 2 ended with a clean exit, 0 error(s)" in text
    assert "launch 1 230000 178000 229000 40s" in lines and "launch 2 228000 169000 204000 200s" in lines
    assert "launch 3 203000 144000 - 600s" in lines             # (each with when it started)
    assert len([ln for ln in lines if ln.startswith("launch ")]) == 3       # one launch: nothing to compare
    assert "27.0 KB lost between launches before the game loads: over the 5 KB target (ROADMAP G7)" in text
    assert "the game left 1.0 KB behind in launch 1, 24.0 KB in launch 2" in text
    ok = log.replace("free 204000", "free 227500").replace("free 203000", "free 227000")
    text = "\n".join(" ".join(ln.split()) for ln in ev.summarize_log(ok))
    assert "3.0 KB lost between launches before the game loads: within the 5 KB target (ROADMAP G7)" in text
    # a log from before the start line had numbers (playtest 3): the titles are what there is
    old = "\n".join(ln.split(" | ")[0] if ln.startswith("==") else ln for ln in log.splitlines() if "unloaded" not in ln)
    lines = [" ".join(ln.split()) for ln in ev.summarize_log(old)]
    assert "launch 1 - 178000 - 40s" in lines and "launch 3 - 144000 - 600s" in lines
    assert any(ln.startswith("34.0 KB lost between launches at the title") for ln in lines), lines
    assert not any(ln.startswith("launch") for ln in ev.summarize_log("== start, 40s after power-on\n    0 v1 title | free 9 used 9 big 9"))


def test_log_summary_does_not_take_two_power_ons_for_one():
    """The first launch after a power-on has the cleanest heap, so launches of different
    power-ons must not be compared: that would call the launch memory (ROADMAP G7) fine with
    nothing relaunched. A launch belongs to the power-on of the one before it only if it started
    after that one could have ended."""
    def launches(log):
        return [" ".join(ln.split()) for ln in ev.summarize_log(log) if ln.strip().startswith("launch ")]
    log = "\n".join([
        "== start, 20s after power-on | free 230000 used 120000 big 200000",
        "    0 v1.3.0 title | free 178000 used 172000 big 90000",
        "  300 exit",                                                           # played five minutes,
        "== start, 45s after power-on | free 229500 used 120500 big 200000",   # ...switched off and on
        "    0 v1.3.0 title | free 177500 used 172500 big 90000",
    ])
    assert launches(log) == []
    assert "lost between launches" not in "\n".join(ev.summarize_log(log))
    same = log.replace("45s after", "330s after")                   # after the first one ended: one power-on
    assert launches(same) == ["launch 1 230000 178000 - 20s", "launch 2 229500 177500 - 330s"]
    text = "\n".join(" ".join(ln.split()) for ln in ev.summarize_log(same))
    assert "0.5 KB lost between launches before the game loads: within the 5 KB target (ROADMAP G7)" in text
    assert "as far as the clock tells" in text                      # (a power cycle and a longer wait look the same)


def test_log_summary_does_not_compare_with_a_launch_that_logged_no_exit():
    """Leaving the game logs "exit" on every ordinary way out. A launch without one was cut off by
    the power switch or a reset (or it hung), so the launch after it follows a new power-on as far
    as the log tells, however late on the clock it began (playtest 3: switched off at the title).
    And an exit above the first start line is the end of an older session the game has trimmed
    away: it is not the clean exit of a session in the file."""
    log = "\n".join([
        "(older lines removed)",
        " 2521 saved",
        " 2530 exit",
        "== start, 10s after power-on | free 230000 used 120000 big 200000",
        "    3 v1.3.0 title | free 178000 used 172000 big 90000",
        "== start, 430s after power-on | free 221000 used 129000 big 190000",
        "    3 v1.3.0 title | free 169000 used 181000 big 80000",
        "   26 exit",
    ])
    lines = [" ".join(ln.split()) for ln in ev.summarize_log(log)]
    assert lines[0] == "LOG: 2 session(s), 1 ended with a clean exit, 0 error(s)"
    assert [ln for ln in lines if ln.startswith("no exit logged")] and "10s after power-on" in lines[1], lines
    assert not any(ln.startswith("launch ") for ln in lines) and "lost between launches" not in "\n".join(lines)
    left = log.replace("== start, 430s", "    9 exit\n== start, 430s")      # the first one left the game
    lines = [" ".join(ln.split()) for ln in ev.summarize_log(left)]
    assert lines[0] == "LOG: 2 session(s), 2 ended with a clean exit, 0 error(s)"
    assert not any(ln.startswith("no exit logged") for ln in lines)
    assert "launch 1 230000 178000 - 10s" in lines and "launch 2 221000 169000 - 430s" in lines
    assert "9.0 KB lost between launches before the game loads: over the 5 KB target (ROADMAP G7)" in lines


def test_log_summary_calls_only_a_fall_a_loss():
    def said(*free):
        log = "\n".join("== start, %ds after power-on | free %d used 9 big 9\n    0 v1.3.0 title | free 9 used 9 big 9"
                        "\n    5 exit" % (100 * i, f) for i, f in enumerate(free, 1))
        return "\n".join(" ".join(ln.split()) for ln in ev.summarize_log(log))
    assert "0.0 KB lost between launches before the game loads: within" in said(228000, 230000)     # it rose
    assert "38.0 KB lost between launches before the game loads: over" in said(150000, 178000, 140000)
    assert "6.0 KB lost between launches before the game loads: over" in said(230000, 224000, 229000)


def test_log_summary_reads_past_lines_a_power_loss_cut_short():
    log = "\n".join([
        "== start, 40s after power-on | free",                         # cut after the word
        "    0 v1.3.0 title | free 178000 used 172000 big 90000",
        "    9 map Route 41 | free 80000 used",                          # cut in the numbers
        "   20 exit",
        "== start, 900s after power-on | free 229000 used 121000 big 190000",
        "    0 v1.3.0 title | free 177000 used 173000 big 90000",
        "   12 map Route 41 | free 8x000 used 160000 big 50000",        # not a number
        "   30 battle wild Glowrat Lv3 | free 70000 us== start, 1500s after power-on | free 228000 used 9 big 9",
        "    0 v1.3.0 title | free 176000 used 174000 big 90000",
        "   50 exit",
    ])
    lines = ev.summarize_log(log)
    text = "\n".join(" ".join(ln.split()) for ln in lines)
    assert "LOG: 3 session(s), 2 ended with a clean exit, 0 error(s)" in text
    assert "4 line(s) could not be read (cut short, by a power loss perhaps)" in text
    row = {ln[4:26].strip(): ln.split()[-3:] for ln in lines if ln.startswith("    ")}
    assert row["title"] == ["176000", "90000", "(3)"] and "map" not in row
    assert "launch 1 - 178000 - 40s" in text and "launch 2 229000 177000 - 900s" in text
    assert "launch 3" not in text               # (the launch after the power loss: a new power-on)


# ---- the difficulty simulator (structure only: balance numbers change on purpose)
def test_balance_sim_is_deterministic_and_terminates():
    d = load()
    npc = bs.trainer("vex")
    a = bs.run(lambda rnd: bs.fresh(d["party"], "strongest"), npc, 40, seed=3)
    b = bs.run(lambda rnd: bs.fresh(d["party"], "strongest"), npc, 40, seed=3)
    assert a == b
    assert 0.0 <= a["win"] <= 1.0 and a["turns"] < bs.MAX_TURNS


def test_every_trainer_is_simulated():
    ids = [n["id"] for _, n in bs.trainers()]
    assert ids[:7] == ["sal", "moe", "vex", "wren", "bo", "ines", "volta"]
    assert set(ids[7:]) == set(bs.STORM) | set(bs.UNDER) | set(bs.RAIDER) | set(bs.FORT) | (set(bs.CRATER) - {"volta2"}) | {
        i for _, road in bs.STORM_ROADS + bs.UNDER_ROADS + bs.RAIDER_ROADS + bs.FORT_ROADS + bs.CRATER_ROADS
        for i in road} | {n["id"] for m in bs.AGAIN for n in world.get_map(m)["npcs"] if "team" in n} | {
        i for _, bosses, roads in bs.ACTS for ids in [tuple(bosses)] + [r[1] for r in roads] for i in ids}   # (1.4 to 3.0)


# ---- v1.1.2 hardening: a failed backup, sizes in bytes, saves from before a data change
def test_a_failed_backup_leaves_the_save_alone():
    """If save.bak can't be written the card is failing: don't go on to rewrite save.json."""
    card = FakeCard()
    first = v2_save()
    assert savefile.write(card, first)
    real = card.write
    card.write = lambda p, s, mode="w": False if p == savefile.BAK else real(p, s, mode)
    later = v2_save()
    later["steps"] = 99
    assert not savefile.write(card, later)
    assert json.loads(card.files[savefile.SAVE]) == first and savefile.BAK not in card.files
    card.write = lambda p, s, mode="w": real(p, s[:20], mode) if p == savefile.BAK else real(p, s, mode)
    assert not savefile.write(card, later)              # only part of the backup landed
    assert json.loads(card.files[savefile.SAVE]) == first


def test_save_size_is_checked_in_bytes():
    """The card reports bytes. MicroPython's dumps leaves non-ASCII text as it is, so a save with
    such a character is longer in bytes than in characters and must still count as written."""
    class ByteCard(FakeCard):
        def size(self, p):
            return len(self.files.get(p, "").encode())

        def read(self, p, mode="r", index=0, count=0):
            s = self.files.get(p, "").encode()
            return (s[index:index + count] if count else s[index:]).decode()
    real = savefile.dumps
    savefile.dumps = lambda d: json.dumps(d, ensure_ascii=False)
    try:
        d = v2_save()
        d["flags"] = ["caf\u00e9"]
        card = ByteCard()
        assert savefile.write(card, d) and savefile.write(card, d)
        assert json.loads(card.files[savefile.BAK]) == d
    finally:
        savefile.dumps = real


def test_game_data_is_ascii():
    """Names end up in saves, on the card and on a screen with an ASCII font."""
    def walk(x):
        if isinstance(x, str):
            assert all(31 < ord(c) < 127 for c in x), x
        elif isinstance(x, dict):
            for k, v in x.items():
                walk(k); walk(v)
        elif isinstance(x, (list, tuple, set)):
            for v in x:
                walk(v)
    for table in (data.MOVES, data.SPECIES, data.ITEMS, MAPS, data.TILES, data.DEX, data.STARTERS):
        walk(table)


def test_saved_hp_never_exceeds_the_maximum():
    d = v2_save()
    d["party"][0]["h"] = 999                            # saved before a base stat was lowered
    d["box"][0]["h"] = -3
    w = World.from_dict(d)
    assert w.party[0].hp == w.party[0].maxhp and w.storage[0].hp == 0
    d["party"][0]["h"] = "full"                         # a damaged value still fails the load
    try:
        World.from_dict(d)
        assert False, "a non-number hp loaded"
    except TypeError:
        pass


def test_a_move_that_no_longer_exists_is_dropped():
    d = v2_save()
    m = d["party"][0]
    m["m"], m["p"] = ["Zap", "Thunderfist", "Overclock"], [7, 5, 3]
    w = World.from_dict(d)
    assert w.party[0].moves == ["Zap", "Overclock"] and w.party[0].pp == [7, 3]
    m["m"], m["p"] = ["Thunderfist"], [5]               # none left: the moves of its level, full AP
    t = World.from_dict(d).party[0]
    assert t.moves == Mon("Tinker", t.level).moves and t.pp == [data.MOVES[x][3] for x in t.moves]
    card = FakeCard()                                   # and through the card, with no fallback
    card.files[savefile.SAVE] = json.dumps(d)
    w, bak = savefile.read(card)
    assert w is not None and not bak


def test_an_item_that_no_longer_exists_is_dropped():
    d = v2_save()
    d["bag"] = {"Snare": 2, "Moon Rock": 1}
    assert World.from_dict(d).bag == {"Snare": 2}


def test_a_position_off_the_map_wakes_up_at_the_clinic():
    from dbound.world import HEAL_SPOT
    for change in ({"map": "Old Mine"}, {"x": 0, "y": 0}, {"x": 99}, {"y": -1}, {"f": "north"}):
        d = v2_save()
        d.update(change)
        if "map" not in change:
            rows = MAPS[d["map"]]["rows"]
            inside = 0 <= d["y"] < len(rows) and 0 <= d["x"] < len(rows[0])
            assert "f" in change or not inside or not data.TILES[rows[d["y"]][d["x"]]][1], change
        w = World.from_dict(d)
        assert (w.map, w.px, w.py, w.face) == HEAL_SPOT and w.moved, change
        assert w.party[0].species == "Tinker" and w.caps == d["caps"]      # nothing else is lost
    card, seen = FakeCard(), []
    d = v2_save()
    d["map"] = "Old Mine"
    card.files[savefile.SAVE] = json.dumps(d)
    w, bak = savefile.read(card, lambda where, e: seen.append((where, str(e))))
    assert w is not None and not bak and w.map == HEAL_SPOT[0]
    assert seen == [("load " + savefile.SAVE, "position Old Mine %d,%d not on the map: moved to the clinic"
                     % (d["x"], d["y"]))]


def test_real_saves_load_where_they_were_saved():
    for d in (load(), load2()):
        w = World.from_dict(copy.deepcopy(d))
        assert not w.moved and (w.map, w.px, w.py, w.face) == (d["map"], d["x"], d["y"], d["f"])
        assert data.TILES[w.rows[w.py][w.px]][1]
        for m, x in zip(w.party + w.storage, d["party"] + d.get("box", [])):
            assert m.moves == x["m"] and m.pp == x["p"] and m.hp == min(x["h"], m.maxhp)


def test_migrate_upgrades_a_v1_save_step_by_step():
    from dbound.world import migrate
    d = load()
    assert "v" not in d or d["v"] == 1
    assert "t" not in d and "n" not in d
    m = migrate(copy.deepcopy(d))
    assert m["t"] == 0 and m["n"] == {} and m["party"] == d["party"]
    v2 = v2_save()
    assert migrate(copy.deepcopy(v2)) == v2             # a current save passes through untouched


def test_the_evaluator_only_lists_what_a_save_can_reach():
    """Drop A: Route 73 sits behind Vex's gate, so a pre-Vex save can't catch its species yet."""
    def at(flags, party=True):
        w = World()
        w.flags, w.party = set(flags), [Mon("Gilla", 5)] if party else []
        return w
    assert ev.reachable_maps(at((), False)) == {"Peebles", "Clinic", "Trading Post", "Pip's House", "Cistern"}
    assert "Route 73" not in ev.reachable_maps(at({"starter"})) and "Hillsboro" in ev.reachable_maps(at({"beat:vex"}))
    still = lambda d: next(ln for ln in ev.describe(d, ev.check_save(d)[1]) if "still catchable" in ln)
    assert "Plodshell" not in still(load2()) and "Plodshell" in still(load())   # playtest 2 / playtest 1


def test_the_evaluator_knows_what_lies_behind_the_gate():
    """The game cannot write a save that is north of Brush Creek, wakes up there, or has a win or
    a picked-up item there without having beaten Vex, nor one that aimed before Wren's lesson."""
    def north(mutate):
        d = v2_save()                           # playtest 2: Sal and Moe beaten, Vex not
        mutate(d)
        return ev.check_save(d)[0]
    f = north(lambda d: d.update(map="Hillsboro", x=6, y=10, f="up"))
    assert any("Hillsboro" in t and "position" in t for t in levels(f, ev.ERR)), f
    f = north(lambda d: d.update(heal=["Hillsboro", 2, 6, "up"]))
    assert any("Hillsboro" in t and "wake" in t for t in levels(f, ev.ERR)), f
    f = north(lambda d: d["flags"].append("beat:volta"))
    assert any("beat:volta" in t and "Hillsboro" in t for t in levels(f, ev.ERR)), f
    f = north(lambda d: d["flags"].append("item:Route 73:10:8"))        # Route 73's Trail Mix
    assert any("item:Route 73:10:8" in t and "Route 73" in t for t in levels(f, ev.ERR)), f
    f = north(lambda d: d["n"].__setitem__("aim", 2))
    assert any("aim" in t for t in levels(f, ev.WARN)) and not levels(f, ev.ERR), f
    f = north(lambda d: d.update(flags=sorted(d["flags"] + ["beat:vex", "boss", "beat:volta", "item:Route 73:10:8"])))
    assert not levels(f, ev.ERR) and not levels(f, ev.WARN), f      # ...and with Vex beaten, fine


def test_a_v2_save_that_beat_volta_counts_as_finished():
    """v1.1.2 had no "end" flag: beating Mayor Volta was the ending. Such a save gets the flag on
    load, so the title offers NEW GAME+, and the evaluator doesn't call that a repair."""
    d = v2_save()
    d["v"] = 2
    for k in ("k", "rep", "ng", "pa"):
        d.pop(k, None)
    d["flags"] = sorted(f for f in set(d["flags"]) | {"boss", "beat:vex", "beat:volta"} if f[:5] != "echo:")
    findings, w = ev.check_save(json.loads(json.dumps(d)))
    assert "end" in w.flags and ev.ending_reached(w) and not levels(findings, ev.ERR) and not levels(findings, ev.WARN), findings
    d["flags"].remove("beat:volta")
    assert "end" not in World.from_dict(json.loads(json.dumps(d))).flags


def test_a_save_from_the_road_north_loads_and_evaluates():
    """Drop A adds no save key: its state is flags, the `aim` counter and a heal spot in Hillsboro."""
    d = v2_save()
    d["map"], d["x"], d["y"], d["f"] = "Hillsboro", 6, 10, "up"
    d["heal"] = ["Hillsboro Clinic", 5, 3, "up"]
    d["flags"] = sorted(set(d["flags"]) | {"boss", "beat:vex", "aim", "beat:wren", "beat:bo", "beat:ines",
                                           "beat:volta", "end", "seen:Plodshell", "seen:Sparkjaw"})
    d["n"]["aim"] = 3
    findings, w = ev.check_save(d)
    assert w is not None and not levels(findings, ev.ERR) and not levels(findings, ev.WARN), findings
    assert (w.map, w.heal, w.stats["aim"]) == ("Hillsboro", ("Hillsboro Clinic", 5, 3, "up"), 3) and ev.ending_reached(w)
    assert World.from_dict(d).to_dict() == d
    d["n"]["aim"] = -1                                  # a counter can't go below zero
    assert levels(ev.check_save(d)[0], ev.ERR)


def test_a_renamed_town_keeps_your_wake_up_place():
    # the place you wake up at is a map name too, and an old save is upgraded under its new names
    old = dict(data.ALIASES)
    try:
        w = world.World(1)
        w.heal = ("Hillsboro Clinic", 5, 3, "up")
        d = w.to_dict()
        d["heal"] = ["Old Clinic", 5, 3, "up"]
        data.ALIASES["Old Clinic"] = "Hillsboro Clinic"
        assert world.World.from_dict(d).heal == ("Hillsboro Clinic", 5, 3, "up")
        v2 = json.loads(raw3())
        v2["heal"][0] = "Old Town"              # as if Hillsboro had been called that back then
        data.ALIASES["Old Town"] = "Hillsboro"
        assert world.World.from_dict(v2).heal == ("Hillsboro Clinic", 5, 3, "up")
        # and with any rename at all, the evaluator still finds nothing wrong with an old save
        assert not levels(ev.check_save(json.loads(raw3()))[0], ev.WARN)
    finally:
        data.ALIASES.clear()
        data.ALIASES.update(old)


# ---- v2.3: three save slots and the backup they share
def slot_card(*steps):
    """A card with one save per slot; steps: how many steps each run has (None: an empty slot)."""
    card = FakeCard()
    for n, st in enumerate(steps):
        if st is not None:
            d = v2_save()
            d["steps"] = st
            assert savefile.write(card, d, n)
    return card


def steps_in(card, n):
    w, _ = savefile.read(card, None, n)
    return w and w.steps


def test_the_slots_are_kept_apart():
    card = slot_card(1, 2, 3)
    d = v2_save()
    d["steps"] = 22
    assert savefile.write(card, d, 1)
    assert [steps_in(card, n) for n in range(3)] == [1, 22, 3]
    assert savefile.owner(card) == 1 and json.loads(card.files[savefile.BAK])["steps"] == 2
    marked, plain = (levels(ev.check_save(x)[0], ev.WARN) for x in (d, {k: d[k] for k in d if k != "slot"}))
    assert d["slot"] == 1 and marked == plain, (marked, plain)           # (the save report knows the mark)


def test_a_slot_never_loads_the_backup_of_another():
    card = slot_card(1, 2, None)
    d = v2_save()
    d["steps"] = 11
    assert savefile.write(card, d)                      # the backup: slot 1, 1 step
    card.files[savefile.SAVES[1]] = '{"v": 3, "ma'
    assert savefile.read(card, None, 1) == (None, False) and savefile.peek(card, 1) == ()
    assert savefile.peek(card, 2) is None and steps_in(card, 2) is None
    card.files[savefile.SAVE] = '{"v": 3, "ma'
    assert steps_in(card, 0) == 1 and savefile.peek(card, 0)[0] == World(seed=4).map


def test_a_damaged_slot_gets_its_backup_back_before_another_slot_needs_the_file():
    card = slot_card(1, 2, None)
    d = v2_save()
    d["steps"] = 11
    assert savefile.write(card, d)
    card.files[savefile.SAVE] = card.files[savefile.SAVE][:40]      # the power died mid-write
    savefile.settle(card, 0)                                        # (playing that slot itself: nothing to do)
    assert not savefile.whole(card, savefile.SAVE)
    savefile.settle(card, 1)
    d["steps"] = 22
    assert savefile.write(card, d, 1)
    assert [steps_in(card, n) for n in (0, 1)] == [1, 22]


def test_copy_and_erase():
    card = slot_card(1, None, 3)
    assert savefile.copy(card, 2, 1) and steps_in(card, 1) == 3
    assert json.loads(card.files[savefile.SAVES[1]])["slot"] == 1
    assert savefile.write(card, v2_save(), 1) and savefile.owner(card) == 1
    assert savefile.erase(card, 1) and savefile.peek(card, 1) is None
    assert savefile.BAK not in card.files               # (or the slot would come back from it)
    assert [steps_in(card, n) for n in range(3)] == [1, None, 3]
    assert not savefile.copy(card, 1, 0) and steps_in(card, 0) == 1


def test_a_late_save_is_read_and_written_in_pieces():
    """A thousand names of things done: the same file as ever, but never in one piece (15 KB and more don't
    fit in the PicoCalc's memory at once)."""
    from dbound.world import Flags
    d = v2_save()
    d["flags"] = sorted({"item:Some Long Road:%d:%d" % (i % 23, i) for i in range(700)} | {"beat:t%d" % i for i in range(300)})
    d["com"] = {}
    st, parts = harness.FakeVM().storage, []
    real = st.write
    st.write = lambda p, s, mode="w": parts.append(len(s)) or real(p, s, mode)
    assert savefile.write(st, d) and st.files[savefile.SAVE] == json.dumps(d) and max(parts) <= 2 * savefile.STEP < 4096
    for step in (97, 333, 1024):
        savefile.STEP = step
        e = savefile.load(st, savefile.SAVE)
        assert type(e["flags"]) is Flags and sorted(e["flags"]) == d["flags"] and dict(e, flags=0) == dict(d, flags=0), step
    assert savefile.write(st, e) and whole_again(st, savefile.SAVE, d) and whole_again(st, savefile.BAK, d)
    for cut in range(0, len(st.files[savefile.SAVE]), 501):     # the power dies at any moment of it
        bad = harness.FakeVM().storage
        bad.files["x"] = st.files[savefile.SAVE][:cut]
        try:
            savefile.load(bad, "x")
        except ValueError:
            continue
        assert 0, cut


def whole_again(st, path, d):
    e = json.loads(st.files[path])
    return savefile.whole(st, path) and sorted(e.pop("flags")) == d["flags"] and e == {k: v for k, v in d.items() if k != "flags"}


def test_a_save_cut_short_between_two_pieces_never_looks_whole():
    d = v2_save()
    d["box"] = [dict(d["party"][0]) for _ in range(30)]
    st, real = harness.FakeVM().storage, None
    real, st.cuts = st.write, []
    st.write = lambda p, s, mode="w": real(p, s, mode) and (st.cuts.append(st.files[p]) or True)
    assert savefile.write(st, d) and len(st.cuts) > 3
    assert not [c for c in st.cuts[:-1] if c[-1] == "}"] and st.cuts[-1][-1] == "}"


def test_flags_are_a_set_of_names():
    from dbound.world import Flags
    f, s = Flags(("own:Yipper", "own:Yip", "end")), {"own:Yipper", "own:Yip", "end"}
    rnd = __import__("random").Random(4)
    names = ["own:%d" % i for i in range(60)] + ["n%d" % i for i in range(60)] + ["end", "own:Yip"]
    for i in range(3000):
        x = rnd.choice(names)
        getattr(f, "add" if i % 5 < 3 else "discard")(x)
        getattr(s, "add" if i % 5 < 3 else "discard")(x)
        assert (x in f) == (x in s) and len(f) == len(s)
    assert set(f) == s and len(list(f)) == len(s) and f.tally("own:") == len([x for x in s if x[:4] == "own:"])
    assert "own:Y" not in f and "" not in f and len(Flags()) == 0 and list(Flags()) == []


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); n += 1
    print(n, "save tests passed")
