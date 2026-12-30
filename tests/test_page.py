"""Release 1.9: speech and story on pages of their own, what a choice could lead to, saves that
can't be forgotten, and the Grey Coat (who keeps away on the road and steps into a bad fight)."""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "stubs"))
from harness import FakeVM, boot, new_game, press, read_on, settle, tick
from dbound import talk, world
from dbound.battle import Battle
from dbound.mon import Mon
from dbound.ui import leaves as lay, LINE
from dbound.world import World

SAVE = "picoware/dustbound/save.json"


# ---- pages
def test_paragraphs_share_a_page_and_are_not_cut_when_they_fit_one():
    ps = lay(["Doc: " + "word " * 12, "Doc: " + "more " * 12, "Doc: end"], "Doc", 8)
    assert all(len(p) <= 8 and all(len(s) <= LINE for s in p) for p in ps)
    assert ps[0][0].startswith("word") and "" in ps[0] and " ".join(sum(ps, [])).split().count("more") == 12
    assert "Doc:" not in str(ps)
    long = lay(["x" + " abcde" * 60], "", 8)
    assert len(long) > 1 and all(0 < len(p) <= 8 for p in long)
    assert lay([], "Doc") == []


def test_speech_never_opens_in_the_small_box():
    """Every person's plain lines, on every map: a full page, with their name over it."""
    app, vm = new_game()
    for name in world.all_maps():
        for n in world.get_map(name)["npcs"]:
            said = n.get("talk")
            if isinstance(said, list):
                app.world_events([("text", said, n)], talk=True)
                assert app.sheet and app.sheet[1] == n["name"], n
                assert " ".join(read_on(app)).replace(" / ", " ")
    app.world_events([("text", ["DRY WELLS"])], talk=True)      # a sign is not somebody talking
    assert app.page == ["DRY WELLS"] and app.sheet is None


def test_a_new_game_and_waking_up_are_told_on_a_dark_page():
    app, vm = boot()
    app.fast = True
    press(app, "a")
    assert app.sheet == ("", "DUSTBOUND", "", "") and "DUSTBOUND" in vm.draw.shown
    read_on(app)
    app.w.give_starter("Gilla")
    app.bt = None
    app.leave_battle("lose", None)
    app.run_q()
    settle(app)
    assert app.sheet[1] == "OUT COLD"


# ---- what a choice could lead to
TREE = """=ask
> Give -> give
> [never] Hidden -> give
> {karma>=3} Trust me. -> good | bad
> Why? -> why
=give
! take.Stim karma+2 rep.town+1 echo.gave +gave
[gave] -> more
=more
! done.pup
> Next -> far
=far
! caps+500
=good
! caps+50
=bad
! fight
=why
Because.
-> ask"""


def test_hints_say_what_the_next_step_does_and_nothing_after_the_next_choice():
    w = World()
    nodes, _ = talk.parse(TREE.split("\n"))
    ask = {c[2]: c for c in nodes["ask"]}

    def h(label):
        return [t for t, _ in talk.hints(nodes, w, ask[label], "ask")]
    assert h("Give") == ["-Stim", "Karma +", "Dry Wells +", "Job done", "Remembered"]
    assert "gave" not in w.flags                    # looking changes nothing
    assert h("Trust me.") == ["Karma 0/3", "Fight"]
    w.karma = 3
    assert h("Trust me.") == ["Karma 3/3", "+50 caps"]
    assert h("Why?") == ["Just talk"]


def test_no_choice_in_the_game_breaks_its_hint():
    from dbound.book import Book
    book, st, w = Book("talk.txt"), FakeVM().storage, World()
    w.give_starter("Gilla")
    before, n = set(w.flags), 0
    for tid in book.ids(st):
        try:
            nodes, _ = talk.parse(book.block(st, tid))
        except ValueError:
            continue
        for k in nodes:
            for c in nodes[k]:
                if c[0] == "c":
                    got = talk.hints(nodes, w, c, k)
                    assert got and all(t and s in (-1, 0, 1) for t, s in got), (tid, k, c)
                    assert 6 * len(got[0][0]) + 26 <= 314, got[0]
                    n += 1
    assert n > 400 and w.flags == before


def test_hints_stand_under_their_choice():
    app, vm = new_game()
    app.w.load_map("Dry Wells", 12, 6, "right")
    press(app, "a")
    read_on(app)
    at = vm.draw.at
    assert "Job lost" in vm.draw.shown
    assert at["Job lost"][1] > at["Sorry, kid. Not my problem."][1] > at["Here's 80 caps. Buy one."][1]


# ---- saves
def quiet(app):
    for _ in range(4):
        tick(app)


def test_the_game_saves_itself_once_the_save_is_this_runs_own():
    app, vm = new_game()
    app.own_save = False                                        # another run's save is on the card
    app.auto_save()
    quiet(app)
    assert SAVE not in vm.storage.files
    assert app.save()                                           # by hand: from now on it is ours
    app.w.caps = 777
    app.auto_save()
    quiet(app)
    assert json.loads(vm.storage.files[SAVE])["caps"] == 777
    for off in ("opt", "cheat"):
        app.opts["auto"] = off != "opt"
        app.w.cheated = off == "cheat"
        app.w.caps = 5
        app.auto_save()
        quiet(app)
        assert json.loads(vm.storage.files[SAVE])["caps"] == 777, off


def test_a_first_game_is_its_own_save_and_a_new_one_beside_an_old_save_is_not():
    app, vm = boot()
    press(app, "a")
    assert app.own_save
    app.save()
    app2, _ = boot(vm)
    press(app2, "down", "a")                                    # NEW GAME over a CONTINUE
    assert not app2.own_save


def test_new_game_plus_asks_to_save_at_once():
    app, vm = new_game()
    app.w.flags.add("end")
    assert app.save()
    b, vm = boot(vm)
    b.fast = True
    press(b, "down", "a")
    read_on(b)
    assert b.mode == "yesno" and b.w.ng == 1 and not b.own_save
    press(b, "a")
    read_on(b)
    assert json.loads(vm.storage.files[SAVE])["ng"] == 1 and b.own_save
    assert '"end"' in vm.storage.files["picoware/dustbound/save.bak"]   # the finished run: the backup


def test_quitting_offers_to_save():
    from dbound.menus import START_ITEMS
    for keys, mode, saved in ((("a",), "title", True), (("down", "a"), "title", False), (("b",), "start", False)):
        app, vm = new_game()
        app.sel["start"] = START_ITEMS.index("QUIT")
        press(app, "start", "a")
        assert app.mode == "yesno"
        press(app, *keys)
        assert app.mode == mode and (SAVE in vm.storage.files) == saved, keys


# ---- the Grey Coat
def fight(friend=256, hp=1, **kw):
    party = [Mon("Gilla", 20), Mon("Tinker", 20), Mon("Yipper", 20)]
    party[0].hp = hp
    party[1].status, party[1].sleep, party[1].hp = "sleep", 3, 5
    party[2].hp = 0
    b = Battle(party, [Mon("Glowrat", 3)], lambda n: 0, **kw)
    b.friend = friend
    return b, party


def test_the_grey_coat_sees_to_everyone_still_standing_once():
    b, party = fight()
    ev = []
    b.grey_coat(ev)
    assert b.met and party[0].hp > 1 and party[1].hp == min(party[1].maxhp, 55)
    assert party[1].status is None and party[1].sleep == 0 and party[2].hp == 0     # nobody is raised
    assert ("friend", True) in ev and ("hp", 0, party[0].hp, party[0].maxhp) in ev
    party[0].hp, more = 1, []
    b.grey_coat(more)
    assert more == []


def test_the_grey_coat_stays_away_from_a_fight_that_goes_well_or_is_over():
    b, party = fight(hp=60)
    party[1].status = None
    ev = []
    b.grey_coat(ev)
    b, party = fight()
    b.result = "lose"
    b.grey_coat(ev)
    b, party = fight(friend=0)                                  # (a link battle, and the balance runs)
    b.grey_coat(ev)
    assert ev == [] and not b.met


def test_the_grey_coat_never_comes_twice_running_and_likes_a_good_heart():
    w = World()
    assert w.grey_luck() == 0
    w.stats["wild"] = 30
    plain, w.karma = w.grey_luck(), 5
    assert w.grey_luck() > plain > 0
    w.stats["grey:at"] = 25
    assert w.grey_luck() == 0


def test_the_grey_coat_cannot_be_reached():
    seen = gone = 0
    for steps in range(0, 200):
        w = World()
        w.give_starter("Gilla")
        w.stats["win"], w.steps, w.peace = 9, steps, True
        w.load_map("Route 1", 6, 13, "up")
        grey = [n for n in w.npcs if n["id"] == "grey"]
        if not grey:
            continue
        seen += 1
        for i in range(40):                                     # run straight at them
            here = [n for n in w.npcs if n["id"] == "grey"]
            if not here:
                break
            n = here[0]
            dx, dy = n["x"] - w.px, n["y"] - w.py
            assert abs(dx) + abs(dy) > 1, "caught"
            assert w.free(n["x"], n["y"]) or w.npc_at(n["x"], n["y"]) is n
            at = (w.px, w.py)
            for d in sorted(world.DIRS, key=lambda d: -(world.DIRS[d][0] * dx + world.DIRS[d][1] * dy)):
                w.press(d)
                if (w.px, w.py) != at:
                    break
        gone += not [n for n in w.npcs if n["id"] == "grey"]
    assert 5 <= seen <= 60 and gone > seen // 2, (seen, gone)


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); n += 1
    print(n, "page tests passed")
