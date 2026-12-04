"""The balance and economy targets as tests (roadmap 1.3 and 1.4), so later content can't break
them without a failing check. The numbers come from tools/balance_sim.py, which plays the game's
own battle engine; the trial counts here are smaller than its defaults to keep the check quick."""
import os, sys
HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "apps"))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
import balance_sim as bs


def test_starter_and_boss_targets():
    bad = bs.misses(bs.targets(n=2400, seed=1))
    assert not bad, "1.3 balance targets missed:\n  " + "\n  ".join(bad)


def test_economy_targets():
    bad = bs.econ_misses()
    assert not bad, "1.4 economy targets missed:\n  " + "\n  ".join(bad)


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); n += 1
    print(n, "balance tests passed")
