"""The gambling tables (v2.4, dbound/gamble.py): what the games pay, the limits, and the page."""
import os, random, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "stubs"))
from harness import new_game, press, settle as calm
from dbound import gamble as gm


def opened(caps=1000, limit="200", seed=1):
    app, vm = new_game()
    app.w.caps = caps
    app.open_gamble(limit)
    assert app.mode == "gamble"
    app.w.rnd = random.Random(seed).randrange
    return app, app.k_gamble.__self__


def test_an_ace_counts_as_eleven_while_it_fits():
    assert gm.total([0, 12]) == (21, True)
    assert gm.total([0, 0, 8]) == (21, True)
    assert gm.total([0, 12, 11]) == (21, False)
    assert gm.total([9, 11, 1]) == (22, False)


def test_every_bet_costs_a_little_on_average_and_never_pays_the_player():
    ways = [0] * 13
    for a in range(1, 7):
        for b in range(1, 7):
            ways[a + b] += 1
    dice = (sum(ways[:7]), ways[7], sum(ways[8:]))
    assert [gm.CALLS[i][1] * dice[i] * 100 // 360 for i in range(3)] == [83, 83, 83]
    assert sum(gm.WINS) == 40 and all(85 <= w * p * 10 // 40 <= 90 for w, p in zip(gm.WINS, gm.PAYS))


def test_twenty_one_settles_every_way_it_can_end():
    def ends(mine, house, draws=()):
        app, p = opened()
        p.g, p.stake = 0, 3                     # 100 caps
        p.table()
        p.state = "hand"
        p.put(100)
        p.mine, p.house, left = list(mine), list(house), list(draws)
        app.w.rnd = lambda n: left.pop(0)
        p.stand()
        assert p.state == "done" and not left
        return app.w.caps - 1000
    assert ends((0, 12), (8, 9)) == 150         # a natural pays 3 to 2
    assert ends((0, 12), (0, 11)) == 0
    assert ends((9, 9), (0, 11)) == -100
    assert ends((9, 9), (9, 7)) == 100
    assert ends((9, 7), (9, 8)) == -100
    assert ends((9, 8), (9, 8)) == 0
    assert ends((9, 2), (9, 5), (9,)) == 100    # the house draws to 17, and over
    assert ends((9, 2, 8), (0, 12)) == -100     # a 21 in three cards is no natural


def test_bets_stop_at_the_limit_and_at_the_last_cap():
    app, p = opened(1000, "200")
    press(app, "a")
    for _ in range(15):
        press(app, "right")
    assert gm.STAKES[p.stake] == 100            # (the next step is over the limit)
    app, p = opened(30, "20000")
    press(app, "a")
    for _ in range(15):
        press(app, "right")
    assert gm.STAKES[p.stake] == 25
    app, p = opened(9)
    press(app, "a")
    assert p.state == "pick" and "out of caps" in p.msg


def test_caps_add_up_over_hundreds_of_rounds_and_never_go_below_zero():
    for g in range(3):
        app, p = opened(2000, "1000", seed=g + 7)
        w = app.w
        press(app, *["down"] * g + ["a"])
        r = random.Random(g)
        for _ in range(900):
            press(app, r.choice(("a", "a", "a", "left", "right", "up", "down")))
            calm(app)
            assert w.caps >= 0
            if p.state == "pick":               # broke
                break
        for _ in range(12):
            if p.state == "done" or p.state == "pick":
                break
            press(app, "a")
            calm(app)
        n = w.stats
        assert n["bet:n"] > 20 and w.caps == 2000 + n.get("bet:won", 0) - n.get("bet:lost", 0), (g, n, w.caps)


def test_the_race_is_won_by_the_critter_it_says():
    app, p = opened(seed=9)
    press(app, "down", "down", "a")
    for _ in range(20):
        press(app, "a")
        calm(app)
        assert p.state == "done" and max(range(4), key=lambda i: p.at[i]) == p.win
        assert p.runners[p.win] in p.msg
        press(app, "a")


def test_the_page_opens_from_every_dealer_and_unloads():
    for tid in ("deal_hill", "deal_ring", "deal_bunk", "deal_mess"):
        app, vm = new_game()
        app.w.caps = 500
        app.open_talk(tid)
        app.run_q()
        for _ in range(20):
            if app.mode == "gamble":
                break
            press(app, "a")
            calm(app)
        assert app.mode == "gamble", tid
        press(app, "b")
        assert app.mode == "world" and "d_gamble" not in vars(app) and "dbound.gamble" not in sys.modules


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); n += 1
    print(n, "gamble tests passed")
