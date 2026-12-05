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


def test_every_aim_policy_plays_a_battle_and_the_report_prints_them():
    """balance_sim --aim (roadmap 3.2): play(aim=...) hands each policy's choice to Battle.fight."""
    import io
    from contextlib import redirect_stdout
    from dbound import data
    from dbound.mon import Mon
    make = lambda rnd: [Mon("Gilla", 10, rnd)] + [Mon("Yipper", 9, rnd) for _ in range(3)]   # noqa: E731
    for name, pol in bs.AIMS.items():
        r = bs.run(make, bs.trainer("vex"), 8, 1, pol)
        assert 0.0 <= r["win"] <= 1.0 and r["turns"] < bs.MAX_TURNS, name
    out = io.StringIO()
    with redirect_stdout(out):
        bs.report_aim(24, 1)
    assert all(name in out.getvalue() for name in bs.AIMS) and all(sp in out.getvalue() for sp in data.STARTERS)


def test_smart_aim_goes_for_the_arms_only_of_a_physical_hitter():
    """ARMS lowers STR, which only FERAL, SCALE and GRIT attacks use: judged by the foe's moves."""
    from dbound.battle import Battle
    from dbound.mon import Mon

    def pick(foe_sp):
        me, foe = Mon("Gilla", 10, dvs=(8,) * 5), Mon(foe_sp, 10, dvs=(8,) * 5)
        foe.hp = foe.maxhp = 999                    # no finishing blow
        return bs.smart_aim(Battle([me], [foe], lambda n: 0), me.moves.index("Tailsweep"))
    assert bs.physical_foe(Mon("Hornback", 10)) and pick("Hornback") == 3        # Gilla is faster
    assert not bs.physical_foe(Mon("Flyblow", 10)) and pick("Flyblow") != 3      # VENOM: special


def test_the_reports_return_their_misses_and_main_turns_them_into_an_exit_code():
    import io
    from contextlib import redirect_stdout
    out = io.StringIO()
    with redirect_stdout(out):
        assert bs.main(["--economy"]) == 0
    assert "ALL ECONOMY TARGETS MET" in out.getvalue()
    real = bs.econ_misses
    bs.econ_misses = lambda: ["a made-up miss"]
    try:
        out = io.StringIO()
        with redirect_stdout(out):
            assert bs.main(["--economy"]) == 1
        assert "MISSED:" in out.getvalue() and "a made-up miss" in out.getvalue()
    finally:
        bs.econ_misses = real


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); n += 1
    print(n, "balance tests passed")
