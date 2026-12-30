"""The balance and economy targets as tests (roadmap 1.3 and 1.4), so later content can't break
them without a failing check. The numbers come from tools/balance_sim.py, which plays the game's
own battle engine; the trial counts here are smaller than its defaults to keep the check quick."""
import os, sys
HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "apps"))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
import balance_sim as bs


def test_starter_and_boss_targets():
    """Seed 3 is the one that misses when Vex carries a Super Stim again (Drop A gave him a Stim to
    re-centre him after the AI learned to count crits); seed 1 alone does not notice. A second Stim
    stays inside the targets at both seeds, so the heal each boss was tuned with is pinned as data."""
    assert bs.trainer("vex")["heals"] == ("Stim", 1) and bs.trainer("volta")["heals"] == ("Super Stim", 1)
    for seed in (1, 3):
        bad = bs.misses(bs.targets(n=2400, seed=seed))
        assert not bad, "1.3 balance targets missed at seed %d:\n  " % seed + "\n  ".join(bad)


def test_volta_targets():
    """Drop A: Mayor Volta (party, solo, carry, the type check, catching pays, the Route 73 guardrails).
    Seed 4 is the one where a lone Lv15 Burrowl came closest to the limit before the cell ran n trials."""
    for seed in (1, 4):
        bad = bs.misses2(bs.targets2(n=2400, seed=seed))
        assert not bad, "Drop A balance targets missed at seed %d:\n  " % seed + "\n  ".join(bad)


def test_storm_season_targets():
    """1.4: Old Brine with the tank drained and full, Operator Quill in the storm, and their roads."""
    for seed in (1, 2):
        bad = bs.misses3(bs.targets3(n=2400, seed=seed))
        assert not bad, "Storm season targets missed at seed %d:\n  " % seed + "\n  ".join(bad)


def test_underground_targets():
    """1.5: Sura in the wind, Dell between aftershocks, Brack with his roof up and down, their roads."""
    for seed in (1, 2):
        bad = bs.misses4(bs.targets4(n=2400, seed=seed))
        assert not bad, "Underground targets missed at seed %d:\n  " % seed + "\n  ".join(bad)


def test_raider_country_targets():
    """1.6: Embry in his smoke, Rook with her cut, their roads."""
    for seed in (1, 2):
        bad = bs.misses5(bs.targets5(n=2400, seed=seed))
        assert not bad, "Raider country targets missed at seed %d:\n  " % seed + "\n  ".join(bad)


def test_economy_targets():
    bad = bs.econ_misses() + bs.econ2_misses()
    assert not bad, "1.4 economy targets missed:\n  " + "\n  ".join(bad)


def test_the_road_north_targets_notice_a_route_that_levels_or_pays_wrongly():
    """Each bound is tried at the last value inside it and the first one past it."""
    m, real = bs.MAPS["Route 73"], bs.MAPS["Route 73"]["wild"]
    for shift, miss in ((-1, True), (0, False), (4, False), (5, True)):     # 15.5, 14.2, 10.5 and 9.9
        m["wild"] = [(w, sp, lv + shift) for w, sp, lv in real]            # fights: the plan counts 15,
        try:                                                                # and 10 is two thirds of it
            assert any("wild fights" in ln for ln in bs.econ2_misses()) == miss, shift
        finally:
            m["wild"] = real
    npcs = [bs.trainer(nid) for nid in ("wren", "bo", "ines")]
    pay = [n["reward"] for n in npcs]
    for reward, miss in ((49, False), (50, True)):      # a purse of 3143, then 3176: three baskets are 3150
        for n in npcs:
            n["reward"] = reward
        try:
            assert any("purse at the Hillsboro shop" in ln and " > " in ln for ln in bs.econ2_misses()) == miss, reward
        finally:
            for n, r in zip(npcs, pay):
                n["reward"] = r
    assert not bs.econ2_misses()
    assert [round(x, 2) for x in bs.route2_pacing()[2:]] == [7.25, 14.16]   # a Lv11 lead; three Lv9 on half shares
    assert bs.route2_plan() == (16, 13) and bs.VOLTA_PARTY == (15, 13)      # the plan: the bench where Volta's
    for led in (bs.economy(blackout=True)["ledger"], bs.economy2(blackout=True)["ledger"]):   # targets play it,
        i = [step for step, _, _ in led].index("black out (lose half)")                      # the lead one over
        assert led[i][2] == led[i - 1][2] // 2          # a blackout leaves caps // 2, as World.blackout does


def test_every_aim_policy_plays_a_battle_and_the_report_prints_them():
    """balance_sim --aim (roadmap 3.2): play(aim=...) hands each policy's choice to Battle.fight."""
    import io, re
    from contextlib import redirect_stdout
    from dbound import data
    from dbound.mon import Mon
    make = lambda rnd: [Mon("Gilla", 10, rnd)] + [Mon("Yipper", 9, rnd) for _ in range(3)]   # noqa: E731
    for name, pol in bs.AIMS.items():
        r = bs.run(make, bs.trainer("vex"), 8, 1, pol)
        assert 0.0 <= r["win"] <= 1.0 and r["turns"] < bs.MAX_TURNS, name
    out, played, real = io.StringIO(), [0], bs.play

    def counting(*a, **k):
        played[0] += 1
        return real(*a, **k)
    bs.play = counting
    try:
        with redirect_stdout(out):
            bs.report_aim(24, 1)
    finally:
        bs.play = real
    text = out.getvalue()
    assert all(name in text for name in bs.AIMS) and all(sp in text for sp in data.STARTERS)
    assert "Boss Vex" not in text and "Scout Wren" not in text      # nobody aims before Wren's lesson
    assert all(who in text for who in ("Mechanic Bo", "Hermit Ines", "Mayor Volta"))
    said = [int(x) for x in re.findall(r"\((\d+) battles per figure\)", text)]   # each row says what it plays
    assert len(said) == 3 and played[0] == sum(said) * len(bs.AIMS) * len(data.STARTERS), (said, played)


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


def test_the_drop_a_reports_print_their_verdicts_and_main_exits_with_them():
    import io
    from contextlib import redirect_stdout

    def shown(f, *a):
        out = io.StringIO()
        with redirect_stdout(out):
            r = f(*a)
        return r, out.getvalue()
    bad, text = shown(bs.report_targets2, 165, 1)           # one battle per mix: quick, noisy, still printed
    assert "Drop A targets" in text and "Route 73 guardrail" in text and ("ALL DROP A TARGETS MET" in text) == (not bad)
    assert all(ln.strip() in text for ln in bad)
    bad, text = shown(bs.report_targets3, 48, 1)
    assert "Storm season targets" in text and ("ALL STORM SEASON TARGETS MET" in text) == (not bad)
    bad, text = shown(bs.report_targets4, 48, 1)
    assert "Underground targets" in text and ("ALL UNDERGROUND TARGETS MET" in text) == (not bad)
    _, text = shown(bs.report_economy)
    assert "The road north" in text and "Same road with one blackout on Route 73" in text and "Volta's prize =" in text
    _, text = shown(bs.report_pacing)
    assert "Route 73: avg " in text and "three Lv9 on the bench reach Lv13 in ~" in text
    assert "leave that lead at Lv16 and the bench at Lv13; Volta's targets play Lv15 + three Lv13" in text
    real = bs.misses2
    bs.misses2 = lambda t: ["a made-up Drop A miss"]
    try:
        code, text = shown(bs.main, ["--targets", "-n", "165"])
        assert code == 1 and "MISSED:" in text and "a made-up Drop A miss" in text
    finally:
        bs.misses2 = real


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); n += 1
    print(n, "balance tests passed")
