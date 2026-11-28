import copy, json, os, sys
HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "apps"))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
from dbound import data
from dbound.world import World
import evaluate_save as ev
import balance_sim as bs

FIXTURE = os.path.join(HERE, "fixtures", "save-playtest1.json")


def load():
    return json.load(open(FIXTURE))


def levels(findings, kind):
    return [t for lv, t in findings if lv == kind]


# ---- the real save from the first full playthrough (v1.0.1, on the PicoCalc, 2026-11-28)
def test_playtest_save_loads_and_round_trips():
    """Every future version must still load a save written by v1.0.1."""
    d = load()
    w = World.from_dict(d)
    assert w.to_dict() == d


def test_playtest_save_facts():
    w = World.from_dict(load())
    assert [m.species for m in w.party] == ["Yipper", "Flyblow", "Glowrat", "Scorpling", "Tinker", "Hornback"]
    assert (w.map, w.px, w.py, w.steps, w.caps) == ("Cactus Flats", 5, 3, 2352, 10)
    assert {"beat:sal", "beat:moe", "beat:vex", "boss", "starter"} <= w.flags
    assert w.dex_state("Rattler") == 1 and w.dex_state("Gilla") == 0


def test_evaluator_accepts_the_real_save():
    findings, w = ev.check_save(load())
    assert w is not None
    assert not levels(findings, ev.ERR) and not levels(findings, ev.WARN), findings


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
        "on the boss": lambda d: d.update(map="Cactus Flats", x=5, y=2),
        "bad status": lambda d: d["party"][1].__setitem__("st", "burning"),
        "seven critters": lambda d: d["party"].append(copy.deepcopy(d["party"][0])),
        "boss flag without the win": lambda d: d["flags"].remove("boss"),
        "item that isn't there": lambda d: d["flags"].append("item:Route 1:0:0"),
        "dv out of range": lambda d: d["party"][2].__setitem__("d", [1, 2, 3, 4, 99]),
        "move not in the table": lambda d: d["party"][2]["m"].__setitem__(0, "Hyper Beam"),
    }
    for name, mutate in cases.items():
        assert levels(broken(mutate), ev.ERR), "not caught: " + name


def test_evaluator_warns_on_odd_but_loadable_saves():
    f = broken(lambda d: d["flags"].append("own:Rattler"))
    assert any("Rattler" in t for t in levels(f, ev.WARN))
    f = broken(lambda d: d.__setitem__("extra", 1))
    assert any("extra" in t for t in levels(f, ev.WARN))
    f, w = ev.check_save({"v": 1})
    assert w is None and levels(f, ev.ERR)


# ---- the difficulty simulator (structure only: balance numbers change on purpose)
def test_balance_sim_is_deterministic_and_terminates():
    d = load()
    npc = bs.trainer("vex")
    a = bs.run(lambda rnd: bs.fresh(d["party"], "strongest"), npc, 40, seed=3)
    b = bs.run(lambda rnd: bs.fresh(d["party"], "strongest"), npc, 40, seed=3)
    assert a == b
    assert 0.0 <= a["win"] <= 1.0 and a["turns"] < bs.MAX_TURNS


def test_every_trainer_is_simulated():
    assert [n["id"] for _, n in bs.trainers()] == ["sal", "moe", "vex"]


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); n += 1
    print(n, "save tests passed")
