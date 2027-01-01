"""Storm season's rules (v1.4): the ground's rules in a boss fight, a boss settled by talking,
the weather, the go-bag, wild critters off the scrub, and the courier post."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "stubs"))
sys.path.insert(0, HERE)
from harness import press
from dbound import data, talk, world
from dbound.battle import Battle, RULES, PLAYER, ENEMY
from dbound.mon import Mon
from test_ground import NAME, again, app_on, on, pages_of

D8 = (8,) * 5


def low(n):
    return 0


def high(n):
    return n - 1        # (low would never roll a damage factor over 217)


def fight(rule=None, boss=True, me=("Gilla", 30), foe=("Plodshell", 30), rnd=high, **npc):
    n = dict({"id": "big", "name": "Big One", "wild": True}, **npc)
    if boss:
        n["boss"] = True
    return Battle([Mon(me[0], me[1], dvs=D8)], [Mon(foe[0], foe[1], dvs=D8)], rnd, trainer=n, bag={"Snare": 3}, rule=rule)


# ---------------------------------------------------------------- the ground's rules
def test_a_shell_locks_tighter_every_turn_up_to_the_limit():
    b = fight("shell", me=("Gilla", 5), foe=("Plodshell", 60))
    assert ("text", RULES["shell"]) in b.start()
    for want in (1, 2, 3, 4, 5, 6, 6):
        b.p.mon.hp = b.p.mon.maxhp = 900
        b.e.st["def"] = want - 1 if want < 6 else b.e.st["def"]
        b.fight(0)
        assert b.e.st["def"] == want
    assert not any("tighter" in e[1] for e in b.fight(0) if e[0] == "text")


def test_lightning_goes_for_the_faster_critter():
    for foe, side in ((("Plodshell", 30), PLAYER), (("Yipper", 60), ENEMY)):
        b = fight("storm", foe=foe, rnd=low)
        ev = []
        b.arena(ev)
        assert ("status", side) in ev and b.side(side).mon.status == "stun"
        b.side(1 - side).mon.status = "poison"
        b.arena(ev)                             # one with something wrong already is left alone
        assert len([e for e in ev if e[0] == "status"]) == 1
    b = fight("storm")
    ev = []
    b.arena(ev)
    assert ev == []                             # two times in three nothing strikes


def test_every_rule_can_be_said_and_no_rule_changes_nothing():
    b = fight(None)
    ev = []
    b.arena(ev)
    assert ev == [] and not any(e == ("text", t) for t in RULES.values() for e in b.start())


def test_a_wild_boss_cannot_be_snared_until_it_is_back():
    b = fight()
    assert b.use_item("Snare") == [("text", "It's far too strong to snare!")] and b.bag["Snare"] == 3
    b = fight(again=True)
    b.use_item("Snare")
    assert b.bag["Snare"] == 2
    b = fight(boss=False)
    b.use_item("Snare")
    assert b.bag["Snare"] == 2


def test_the_map_says_which_rule_holds():
    lines = ["|....", "|....", "npc big 1 0 down critter Big One", "critter Plodshell 9", "boss", "rule shell !valve"]
    for flags, rule in (((), "shell"), (("valve",), None)):
        app, vm = app_on(lines, 1, 1, "up", flags=flags)
        n = app.w.npcs[0]
        app.start_battle(app.w.trainer_team(n), n)
        assert app.bt.rule == rule


# ---------------------------------------------------------------- settled without a fight
def test_talking_past_a_boss_counts_the_tries_and_leaves_a_mark():
    lines = ["|....", "|....", "npc big 1 0 down boss Big One", "team Plodshell 9", "boss", "flag done_big"]
    for lost, tier in ((0, 1), (1, 2), (7, 3)):
        w = on(lines, 1, 1)
        w.stats["lost:big"] = lost
        talk.apply(w, ["pass.big"])
        assert {"beat:big", "passed:big", "done_big"} <= set(w.flags) and w.tier("big") == tier
        assert w.beaten(w.npcs[0]) and w.interact()[0][0] == "text"
        w.stats["lost:big"] = 0
        talk.apply(w, ["pass.big"])
        assert w.tier("big") == tier            # settled once, for good


def test_a_wild_boss_that_is_settled_goes_away_at_once():
    w = on(["|....", "|....", "npc big 1 0 down critter Big One", "critter Plodshell 9", "boss"], 1, 1)
    talk.apply(w, ["pass.big"])
    assert w.npcs == [] and not again(w).npcs


# ---------------------------------------------------------------- the weather
def test_the_sky_turns_with_the_steps_once_storm_season_has_begun():
    w = on(["|....", "|...."], 0, 0)
    w.steps = 60 * 6
    assert w.sky() == 0 and not talk.test(w, "sky>=1")
    w.flags.add("storms")
    seen = []
    for k in range(9):
        w.steps = 60 * k + 59
        seen.append(w.sky())
    assert seen == [0, 0, 0, 0, 0, 1, 2, 2, 0]
    w.steps = 60 * 7
    assert talk.test(w, "sky=2")


def test_a_storm_is_announced_by_the_radio_or_where_the_wash_can_be_seen():
    for bag, lines, says in (({"Radio": 1}, ["|...."], world.STORM_RADIO), ({}, ["|...."], None),
                             ({}, ["flood sky=2", "|....", "|.w.."], world.STORM_SIGNS)):
        w = on(lines, 0, 0, "right", flags=("storms",))
        w.bag.update(bag)
        w.steps = 60 * 5 - 1
        got = [e[1] for e in w.press("right") if e[0] == "text"]
        assert got == ([says] if says else [])
        assert not [e for e in w.press("right") if e[0] == "text"]
    assert all(len(ln) <= 24 for ln in world.STORM_RADIO + world.STORM_SIGNS)


def test_the_warning_is_not_lost_when_the_weather_turns_at_a_map_edge():
    a = ["|....", "|....", "warp 3 0 Spillway 7 6 down"]
    w = on(a, 2, 0, "right", flags=("storms",))
    w.bag["Radio"] = 1
    w.steps = 60 * 5 - 1
    ev = w.press("right")
    assert ("warp", "Spillway") in ev and ("text", world.STORM_RADIO) in ev


def test_a_packed_go_bag_halves_what_a_hazard_costs():
    w = on(["|...."], 0, 0)
    m = w.party[0]
    m.hp = m.maxhp
    w.hurt()
    assert m.hp == m.maxhp - m.maxhp // 4
    w.bag.update({"Lamp": 1, "Radio": 1, "Whistle": 2})
    assert w.kit() == 3 and talk.test(w, "kit>=3 kit<4")
    m.hp = m.maxhp
    w.hurt()
    assert m.hp == m.maxhp - m.maxhp // 8
    m.hp = 1
    w.hurt()
    assert m.hp == 1
    m.hp = 0
    w.hurt()
    assert m.hp == 0


# ---------------------------------------------------------------- the go-bag
def test_kept_items_show_on_the_road_only_and_are_never_used_up():
    app, vm = app_on(["|....", "|...."], 0, 0)
    w = app.w
    w.bag["Lamp"] = 1
    app.open_bag("world")
    assert "Lamp" in app.bag_rows(True) and "Lamp" not in app.sell_rows()
    app.sel["bag"] = app.bag_rows(True).index("Lamp")
    press(app, "a")
    assert pages_of(app) == ["You keep that in your / go-bag."] and w.bag["Lamp"] == 1
    kits = [it for it in data.ITEMS if data.ITEMS[it][1] == "kit"]
    assert len(kits) == 5 and set(data.BAG) == set(data.ITEMS)
    b = Battle(w.party, [Mon("Yipper", 3)], low, bag=w.bag)
    assert b.use_item("Lamp") == [("text", "It won't have any effect.")] and w.bag["Lamp"] == 1


def test_the_new_shop_items_do_what_they_say():
    w = on(["|...."], 0, 0)
    m = w.party[0]
    bag = {"Wake-Up": 1, "Field Kit": 1}
    m.status, m.sleep, m.hp = "sleep", 5, 1
    b = Battle(w.party, [Mon("Tincrab", 2)], lambda n: n - 1, bag=bag)
    b.use_item("Wake-Up")
    assert m.status is None
    m.hp = 1
    b.use_item("Field Kit")
    assert m.hp > m.maxhp - 10 and bag == {"Wake-Up": 0, "Field Kit": 0}
    assert data.ITEMS["Wire Snare"][2] < data.ITEMS["Snare"][2]     # a lower factor holds better


# ---------------------------------------------------------------- wild critters off the scrub
def test_a_den_replaces_the_scrub_and_gives_the_battle_its_words():
    lines = ["den _: dark", "|.__,", "rate 255", "wild 100 Glowrat 3"]
    w = on(lines, 0, 0, "right")
    assert any(e[0] == "wild" for e in w.press("right"))
    w = on(lines, 2, 0, "right")
    assert w.press("right") == [("moved",)]     # scrub is quiet here
    app, vm = app_on(lines, 0, 0, "right")
    press(app, "right")
    assert any("bursts out" in p and "of the dark" in p.replace(" / ", " ") for p in pages_of(app))


# ---------------------------------------------------------------- other effects
def test_sick_and_hurt_are_effects():
    w = on(["|...."], 0, 0)
    assert talk.apply(w, ["sick", "hurt"]) == []
    assert w.party[0].status == "poison" and w.party[0].hp < w.party[0].maxhp


def test_a_long_talk_at_a_hub_does_not_end_by_itself():
    nodes, first = talk.parse(["=a", "> Again -> b", "> Bye -> c", "=b", "Yes.", "-> a", "=c", "Bye."])
    t = talk.Talk(nodes, first, on(["|...."], 0, 0))
    for _ in range(200):
        assert t.step()[0] == "choose"
        t.pick(0)
        assert t.step() == ("say", ["Yes."])
    nodes, first = talk.parse(["=a", "-> b", "=b", "-> a"])
    assert talk.Talk(nodes, first, on(["|...."], 0, 0)).step() == ("end",)      # a loop still ends


def test_the_courier_post_puts_you_down_in_another_town():
    app, vm = app_on(["|....", "|...."], 0, 0)
    app.travel("Hillsboro:6:9:up")
    app.run_q()
    pages_of(app)
    assert (app.w.map, app.w.px, app.w.py, app.w.face, app.mode) == ("Hillsboro", 6, 9, "up", "world")
    assert talk.apply(app.w, ["go.Peebles:7:9:up"]) == ["go.Peebles:7:9:up"]
    app.travel("Nowhere:1:1:up")
    assert app.w.map == "Hillsboro"


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_") and getattr(f, "__module__", "") == __name__:
            f(); n += 1
    print(n, "storm season tests passed")
