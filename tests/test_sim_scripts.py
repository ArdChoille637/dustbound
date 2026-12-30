"""The simulator's scenarios (tools/sim_smoke.py) replayed on the host: the same test entry
(tests/sim/DbScene.py), the same key scripts and the same checks on the pages and the log, one
run() per input poll, with tests/stubs/harness.py standing in for Picoware.

The simulator keeps the last word: it runs the real Picoware under MicroPython. But it is only
built on the owner's Mac, so a key script that no longer matches the game would otherwise show
up there, 13 minutes into the full gate. This shows it wherever the tests run."""
import contextlib, importlib.util, io, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "stubs"))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
from harness import FakeVM, KEY, log_of
import utime
import sim_smoke

SIM_KEY = {"enter": "a", "back": "b", "tab": "start", "up": "up", "down": "down", "left": "left",
           "right": "right"}                    # a script's key names -> the game's
NOTES = os.path.join(HERE, "..", "apps", "dbound", "notes.txt")


def scene():
    """A fresh copy of the test entry, as the simulator loads it for every run."""
    spec = importlib.util.spec_from_file_location("DbScene", os.path.join(HERE, "sim", "DbScene.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Wifi:
    """The simulator's WiFi, as far as the link scene and LINK use it."""
    def __init__(self):
        self.wlan, self.net = self, None

    def ifconfig(self, net=None):
        self.net = net or self.net
        return self.net

    def connect(self, ssid):
        pass

    def is_connected(self):
        return self.net is not None


def replay(name, scenario=None):
    """Play one scenario -> (problems, everything printed, log.txt), problems worded as
    sim_smoke.run() words them."""
    if name in sim_smoke.SERVED:
        with sim_smoke.pocket_server() as at:
            return play(name + " " + at, scenario or sim_smoke.SCENARIOS[name])
    return play(name, scenario or sim_smoke.SCENARIOS[name])


def play(name, scenario):
    spec, want_out, want_log = scenario
    sc, vm = scene(), FakeVM()
    vm.wifi = Wifi()
    vm.storage.files["picoware/dustbound/scenario.txt"] = name
    with open(NOTES) as f:                      # (the harness's card carries no Field Notes)
        vm.storage.files["picoware/apps/games/dbound/notes.txt"] = f.read()
    out = io.StringIO()

    def poll(key=None):
        utime.NOW[0] += 50
        vm.button = KEY[SIM_KEY[key]] if key else -1
        sc.run(vm)
        vm.button = -1

    with contextlib.redirect_stdout(out):
        assert sc.start(vm) is True
        for tok in spec.split():
            key, _, n = tok.partition("*")
            for _ in range(int(n or 1)):
                if key[0] == "w" and key[1:].isdigit():
                    for _ in range(int(key[1:])):
                        poll()
                else:
                    poll(key)
                    for _ in range(sim_smoke.GAP):
                        poll()
        for _ in range(20):                     # (the simulator runs 20 frames past the script)
            poll()
        sc.stop(vm)
    text, log = out.getvalue(), log_of(vm)
    problems = ["output: " + ln.strip() for ln in text.splitlines()
                if ("Traceback" in ln or "Error" in ln) and not any(s in ln for s in sim_smoke.NOISE.get(name, ()))]
    problems += ["never showed: " + s for s in want_out if not sim_smoke.showed(s, text)]
    problems += ["log.txt lacks: " + s for s in want_log if s not in log]
    if "[DbScene] sound on" not in text:
        problems.append("the sound pack was not found where the game looks for it")
    return problems, text, log


def test_every_scenario_plays_on_the_host_as_its_script_expects():
    bad = {}
    for name in sim_smoke.SCENARIOS:
        if name in sim_smoke.REAL:              # (opened through Picoware's own menus: test_entry.py)
            continue
        problems = replay(name)[0]
        if problems:
            bad[name] = problems
    assert not bad, "\n".join("%s: %s" % (k, "; ".join(v)) for k, v in bad.items())


def test_the_replay_notices_a_script_that_no_longer_matches_the_game():
    keys, pages, log = sim_smoke.SCENARIOS["talk"]
    assert replay("talk", (keys, pages + ["Pip: Never said."], log))[0] == ["never showed: Pip: Never said."]
    assert replay("talk", (keys, pages, ["no such line"]))[0] == ["log.txt lacks: no such line"]
    short = replay("talk", ("w40 enter", pages, log))[0]       # one key: the tree never gets going
    assert short and all(p.startswith("never showed: ") for p in short), short


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); n += 1
    print(n, "simulator script tests passed")
