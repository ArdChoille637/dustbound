"""Communes (v2.2, dbound/commune.py): the rules of a day, the page, and the save."""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "stubs"))
from harness import new_game, press, settle as calm
from dbound import commune as cm
from dbound.world import World

IDS = ["creek", "fork", "hill", "feli", "mill", "rust", "north", "mast", "race", "station", "laurel",
       "under"]
CHAIN = ("creek", "fork", "hill")


def place(people=2, food=6, water=6, scrap=0, levels=(0,) * 5, staff=(0,) * 4, lines=0):
    return [0, people, food, water, scrap] + list(levels) + list(staff) + [lines]


def world(**com):
    w = World(1)
    w.com = com
    return w


def after(w, days):
    w.steps += days * cm.DAY_STEPS
    return cm.settle(w, IDS)


def fed(**kw):
    kw = dict(dict(people=4, food=20, water=20, levels=(1, 1, 1, 0, 0), staff=(2, 1, 0, 0)), **kw)
    return place(**kw)


def test_a_new_commune_eats_its_stores_and_a_neglected_one_never_dies_out():
    w = world(creek=place())
    after(w, 1)
    assert w.com["creek"][:4] == [1, 2, 4, 4]
    news = after(w, 15)
    assert w.com["creek"][cm.PEOPLE] == 1 and "One stays on" in news["creek"][-1]
    assert min(w.com["creek"]) >= 0


def test_a_day_is_counted_once():
    w = world(creek=fed())
    after(w, 1)
    was = list(w.com["creek"])
    assert cm.settle(w, IDS) == {} and w.com["creek"] == was


def test_looking_every_day_or_once_a_week_comes_to_the_same():
    a, b = world(creek=fed(), fork=place()), world(creek=fed(), fork=place())
    for _ in range(7):
        after(a, 1)
    after(b, 7)
    assert a.com == b.com


def test_a_long_absence_counts_as_so_many_days():
    a, b = world(creek=fed()), world(creek=fed())
    after(a, 500)
    b.steps = 480 * cm.DAY_STEPS
    b.com["creek"][cm.DAY] = 480
    after(b, 20)
    assert a.com == b.com


def test_beds_and_food_bring_people_and_a_level_gives_two_beds():
    w = world(creek=fed(people=2, staff=(1, 1, 0, 0)))
    after(w, 1)
    assert w.com["creek"][cm.PEOPLE] == 3
    after(w, 9)
    assert w.com["creek"][cm.PEOPLE] <= 4 == cm.beds(w.com["creek"])


def test_a_supply_line_feeds_the_hungry_end_and_reaches_through_the_middle():
    alone = world(creek=fed(), fork=fed(), hill=place(food=0))
    after(alone, 1)
    assert alone.com["hill"][cm.PEOPLE] == 1
    w = world(creek=fed(lines=2), fork=fed(lines=4), hill=place(food=0))
    assert cm.group(w.com, IDS, "hill") == ["hill", "fork", "creek"]
    after(w, 1)
    assert w.com["hill"][cm.PEOPLE] == 2 and w.com["hill"][cm.FOOD] == 0
    assert "com:linked" in w.flags and "com:linked" not in alone.flags


def test_raiders_take_a_third_unless_somebody_watches():
    def rich(**kw):
        return world(creek=fed(food=40, water=40, scrap=20, **kw))
    w, g = rich(), rich(levels=(1, 1, 1, 0, 1), staff=(2, 1, 0, 1))
    assert "Raiders took" in after(w, 4)["creek"][-1]
    assert "Raiders looked" in after(g, 4)["creek"][-1]
    assert w.com["creek"][cm.FOOD] < g.com["creek"][cm.FOOD]


def test_nobody_is_ever_in_two_places():
    for people in range(1, 9):
        c = place(people=people, levels=(3,) * 5, staff=(2, 2, 2, 2), lines=5)
        cm.trim(c)
        assert cm.hands(c) >= 0 and min(c) >= 0, people


def test_six_well_run_communes_hold_for_a_hundred_days():
    w = World(1)
    w.com = {a: place(people=6, food=20, water=20, levels=(2, 2, 1, 1, 1), staff=(2, 2, 0, 1)) for a in IDS}
    for _ in range(100):
        after(w, 1)
    assert all(c[cm.PEOPLE] >= 6 for c in w.com.values()), w.com
    assert "com:strong" in w.flags


def test_the_save_keeps_them_and_an_old_save_has_none():
    w = world(creek=fed(lines=2), fork=fed())
    d = json.loads(json.dumps(w.to_dict()))
    assert World.from_dict(d).com == w.com
    del d["com"]
    assert World.from_dict(d).com == {}
    d["com"] = {"creek": [1, 2]}                # (damaged: that commune is founded anew)
    assert World.from_dict(d).com == {}


def opened(cid="creek"):
    app, vm = new_game()
    app.w.caps = 1000
    app.open_commune(cid)
    assert app.mode == "commune"
    return app, app.k_commune.__self__


def test_the_page_builds_staffs_links_and_unloads():
    app, p = opened()
    w, c = app.w, app.w.com["creek"]
    assert "com:creek" in w.flags and c[cm.PEOPLE] == 2
    press(app, "down", "right")
    assert p.msg == "Build it first."
    press(app, "a")                             # the garden, and an idle hand goes to it
    assert w.caps == 950 and c[cm.BUNKS + 1] == 1 and c[cm.STAFF] == 1
    press(app, "a")
    assert p.msg == "Not enough scrap here." and w.caps == 950
    press(app, "left")
    assert c[cm.STAFF] == 0
    press(app, "down", "down", "down", "down", "a")
    assert p.msg == "Nobody lives there yet."
    w.com["fork"] = place()
    press(app, "a")
    assert cm.linked(w.com, IDS, "fork", "creek") and cm.hands(c) == 1
    press(app, "a")
    assert not cm.linked(w.com, IDS, "fork", "creek")
    w.party and setattr(w.party[0], "hp", 1)
    press(app, "down", "down", "a")
    assert p.msg == "Your critters are rested." and all(m.hp == m.maxhp for m in w.party)
    c[cm.SCRAP] = 4
    press(app, "down", "a")
    assert c[cm.SCRAP] == 0 and w.caps == 970
    press(app, "b")
    assert app.mode == "world" and "d_commune" not in vars(app)
    assert "dbound.commune" not in sys.modules


def test_every_place_fits_its_page_and_lines_run_both_ways():
    app, p = opened()
    near = {s[0]: s[2].split() for s in p.sites}
    assert p.ids == IDS
    assert all(a in near[b] for a in near for b in near[a])
    for s in p.sites:
        assert 80 + (5 + len(s[2].split()) + 2) * 19 <= 256, s


def test_founding_takes_the_stewards_talk_and_a_hundred_caps():
    app, vm = new_game()
    w = app.w
    w.caps = 120
    w.flags.add("beat:vex")
    app.open_talk("st_creek")
    app.run_q()
    for _ in range(40):
        if app.mode == "commune":
            break
        press(app, "a")
        calm(app)
    assert app.mode == "commune" and w.caps == 20 and "creek" in w.com


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); n += 1
    print(n, "commune tests passed")
