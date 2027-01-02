# Dialogue trees, conditions, effects, karma and reputation, the ending, New Game+ and save v3.
import json, os, shutil, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "apps"))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
from dbound import data, talk                           # noqa: E402
from dbound.book import Book, FileCard                  # noqa: E402
from dbound.world import World, SAVE_V, alias           # noqa: E402
from dbound.mon import Mon                              # noqa: E402
import talk_check                                       # noqa: E402

CARD = FileCard(os.path.join(HERE, "..", "apps"))
import dbound.world as wd                               # noqa: E402  (world() below makes a World)
wd.mount(CARD)                  # the maps come from apps/dbound/maps.txt
MAPS = wd.all_maps()


class Text:
    """Storage.read over a string, in the chunks Book asks for."""
    def __init__(self, s):
        self.s, self.reads = s, 0

    def read(self, p, mode="r", index=0, count=0):
        self.reads += 1
        return self.s[index:] if count == 0 else self.s[index:index + count]


def run(tree_lines, w, picks=()):
    nodes, first = talk.parse(tree_lines)
    tk = talk.Talk(nodes, first, w)
    said, fx, picks = [], [], list(picks)
    while True:
        ev = tk.step()
        if ev[0] == "say":
            said += ev[1]
        elif ev[0] == "fx":
            fx.append(ev[1])
        elif ev[0] == "choose":
            tk.pick(picks.pop(0))
        else:
            return said, fx


def world():
    w = World(seed=2)
    w.give_starter("Gilla")
    return w


def lint_with(talk_txt=None, maps_txt=None):
    """talk_check.lint() on a copy of the game's text with talk.txt and maps.txt run through
    these functions (text -> text)."""
    d = tempfile.mkdtemp()
    try:
        os.makedirs(os.path.join(d, "dbound"))
        for name, change in (("talk.txt", talk_txt), ("ending.txt", None), ("maps.txt", maps_txt)):
            with open(os.path.join(HERE, "..", "apps", "dbound", name)) as f:
                t = f.read()
            with open(os.path.join(d, "dbound", name), "w") as f:
                f.write(change(t) if change else t)
        talk_check.use(d)
        return talk_check.lint()
    finally:
        talk_check.use()
        shutil.rmtree(d)


def swap(old, new):
    """A change for lint_with: the one place `old` stands becomes `new`."""
    def change(t):
        assert t.count(old) == 1, (old, t.count(old))
        return t.replace(old, new)
    return change


def told(found, level, text):
    return any(lv == level and text in msg for lv, where, msg in found)


def test_book_reads_one_block_at_a_time():
    src = "# header\n@a\n=start\nHello.\n\n# note\n@b\nBye.\n@last\nEnd."
    b, st = Book("x.txt"), Text(src)
    assert b.block(st, "a") == ["=start", "Hello."]
    assert b.block(st, "b") == ["Bye."] and b.block(st, "last") == ["End."]
    assert b.block(st, "nope") is None
    assert sorted(b.ids(st)) == ["a", "b", "last"]
    n = st.reads
    b.block(st, "b")
    assert st.reads == n + 2                              # indexed once, then its first line and its lines


def test_book_recovers_from_a_misread():
    b = Book("x.txt")

    class Bad:
        def read(self, *a):
            return ""
    assert b.block(Bad(), "a") is None and b.at is None
    assert b.block(Text("@a\nHi."), "a") == ["Hi."]       # scanned again once the card reads


def test_conditions():
    w = world()
    w.karma, w.caps, w.rep = 3, 40, {"town": 2}
    w.flags.add("met")
    w.bag["Super Stim"] = 1
    w.stats["lost:vex"] = 1
    for cond, want in (("", True), ("met", True), ("!met", False), ("karma>=3", True), ("karma>3", False),
                       ("caps<50 met", True), ("caps<50 !met", False), ("rep.town=2", True),
                       ("rep.raiders<0", False), ("has.Super_Stim", True), ("has.Stim>=3", False),
                       ("n.lost:vex", True), ("nope|met", True), ("nope|karma<0", False), ("lead>=5", True),
                       ("dex=1", True), ("ng=0", True), ("past.karma", False),
                       ("tier.vex", False), ("tier.vex=0", True)):
        assert talk.test(w, cond) == want, cond
    w.flags.add("beat:vex")                             # beaten on the second try (one loss counted)
    for cond, want in (("tier.vex", True), ("tier.vex=2", True), ("tier.vex>=3", False), ("tier.volta", False)):
        assert talk.test(w, cond) == want, cond


def test_a_flag_that_a_fights_own_line_sets_counts_as_set():
    """maps.txt: a won, lost or caught line can set a flag that a tree then reads."""
    read = swap("Old-timer: Raiders sit on Route 41.", "[sal_down] Old-timer: Raiders sit on Route 41.")
    assert told(lint_with(read), "warn", "flag 'sal_down' is read but no tree ever sets it")
    for old, new in (("  won rep.raiders-1 rep.town+1", "  won +sal_down rep.raiders-1 rep.town+1"),
                     ("  lost rep.raiders+1\n  before @sal", "  lost +sal_down rep.raiders+1\n  before @sal")):
        assert not told(lint_with(read, swap(old, new)), "warn", "'sal_down'"), new
    pest = swap("item 10 20 Stim\n", "item 10 20 Stim\nnpc pest 4 20 right critter Pest\n  critter Yipper 4\n"
                "  caught +sal_down\n")
    assert not told(lint_with(read, pest), "warn", "'sal_down'")


def test_the_checker_knows_tiers_and_wants_a_real_trainer():
    out = []
    talk_check.check_word("tier.vex>=2", "here", out, (set(), set()))
    talk_check.check_word("!tier.volta", "here", out, (set(), set()))
    assert out == [], out
    talk_check.check_word("tier.nobody>=2", "here", out, (set(), set()))
    assert len(out) == 1 and out[0][0] == "error" and "nobody with a team has the id 'nobody'" in out[0][2], out


def test_a_list_gives_the_entries_whose_condition_holds():
    w = world()
    ls = ["[karma>=2] thanks | Peebles | Thank you", "hello | Doc | Welcome, courier | doc",
          "[!starter] early | Doc | Before your first critter", "not a list line", "a | b"]
    assert talk.index(ls, w) == [("hello", "Doc", "Welcome, courier", "doc")]
    w.karma = 2
    assert talk.index(ls, w) == [("thanks", "Peebles", "Thank you", ""), ("hello", "Doc", "Welcome, courier", "doc")]
    assert talk.index([], w) == [] and talk.index((), w) == []


def test_the_checker_reads_a_list_as_a_list():
    line = "clinic_log | Clinic | Day 212\n"
    for new, level, text in (
            ("no_such_tree | Clinic | Day 212\n", "error", "@term_clinic lists @no_such_tree, which talk.txt doesn't have"),
            ("inbox | Clinic | Day 212\n", "error", "@term_clinic lists @inbox, which is a list itself"),
            ("clinic_log | Clinic\n", "error", "a list line is: [condition] tree | Who | About what | look"),
            ("clinic_log | %s | Day 212\n" % ("W" * 19), "error", "who is over 18 characters (19)"),
            ("clinic_log | Clinic | %s\n" % ("A" * 28), "error", "about what is over 27 characters (28)"),
            ("clinic_log | %s | %s\n" % ("W" * 16, "A" * 17), "error",
             "33 characters of who and about what; a row of the list holds 32"),
            ("clinic_log | Clinic | Day 212 | wizard\n", "error", "no look 'wizard'"),
            ("[karma>=lots] clinic_log | Clinic | Day 212\n", "error", "'lots' is not a whole number"),
            ("", "warn", "@clinic_log isn't opened by anyone in maps.txt or by a list")):
        found = lint_with(swap(line, new))
        assert told(found, level, text), (new, found)
    assert told(lint_with(swap("=bye\nCourier Office: Keep your", "=bye\n! heal\nCourier Office: Keep your")),
                "warn", "heal in a tree a list opens: nobody is there to do it")
    # a list no terminal names is an unused block; one a terminal names is not
    found = lint_with(maps_txt=swap("terminal term_tinroof\n", ""))
    assert told(found, "warn", "@term_tinroof isn't opened by anyone in maps.txt or by a list"), found
    assert not told(talk_check.lint(), "warn", "isn't opened")


def test_the_checker_knows_jobs():
    assert "jobs" in talk_check.lists() and {"census", "pup"} <= set(talk_check.jobs())
    for old, new, level, text in (
            ("! job.census\n", "! job.cencus\n", "error", "'job.cencus': no job 'cencus' in the @jobs list"),
            ("[fail:pup] -> failed\n", "[fail:pop] -> failed\n", "error", "'fail:pop': no job 'pop' in the @jobs list"),
            ("pup | Pip | Pup's Sting | kid\n", "", "error", "'done.pup': no job 'pup' in the @jobs list"),
            ("pup | Pip | Pup's Sting | kid\n", "pup | Pip | %s | kid\n" % ("T" * 25), "error",
             "a job's name is over 24 characters (25)"),
            ("! job.census\n", "", "warn", "no tree gives out the job 'census' (job.census)"),
            ("! done.census give.Super_Stim give.Snare rep.town+1\n", "! give.Snare\n", "warn",
             "the job 'census' can never be finished (no tree has done.census)")):
        found = lint_with(swap(old, new))
        assert told(found, level, text), (new, found)
    # a job's own tree is opened by the list, like a message; a name of 24 characters fits
    found = lint_with(swap("pup | Pip | Pup's Sting | kid\n", "pup | Pip | %s | kid\n" % ("T" * 24)))
    assert not [f for f in found if f[0] == "error"], found
    assert not told(talk_check.lint(), "warn", "isn't opened") and not told(talk_check.lint(), "warn", "is read but")
    # the flags a job sets are flags a save can hold
    flags = talk_check.effects_set()[0]
    assert {"job:census", "done:census", "job:pup", "done:pup", "fail:pup"} <= flags and "fail:census" not in flags


def test_effects():
    w = world()
    ui = talk.apply(w, "+a -starter karma+2 karma-5 rep.town+3 rep.raiders-1 caps-600 give.Super_Stim "
                       "take.Stim count.x echo.y note.heat fight title.Hi_there".split())
    assert ui == ["note.heat", "fight", "title.Hi_there"]
    assert "a" in w.flags and "starter" not in w.flags and "echo:y" in w.flags
    assert (w.karma, w.rep, w.caps) == (-3, {"town": 3, "raiders": -1}, 0)  # caps never below 0
    assert w.bag["Super Stim"] == 1 and w.bag["Stim"] == 1 and w.stats["x"] == 1


def test_job_effects_take_finish_and_fail_a_job():
    w = world()
    assert talk.job_state(w, "census") == 0
    assert talk.apply(w, ["job.census"]) == ["job.census"] and talk.job_state(w, "census") == 1
    assert talk.apply(w, ["job.census"]) == []                  # taken already: nothing to announce
    assert talk.apply(w, ["karma+1", "done.census"]) == ["done.census"] and talk.job_state(w, "census") == 2
    assert talk.apply(w, ["done.census", "fail.census", "job.census"]) == []    # finished stays finished
    assert talk.job_state(w, "census") == 2
    assert talk.apply(w, ["fail.pup"]) == ["fail.pup"]          # failed before it was taken: it is listed
    assert talk.job_state(w, "pup") == 3 and "job:pup" in w.flags
    assert talk.apply(w, ["done.pup"]) == [] and talk.job_state(w, "pup") == 3
    assert talk.test(w, "job:census done:census !fail:census fail:pup !job:nothing")


def test_choices_checks_and_gotos():
    tree = ["=start", "Hi.", "[met] We've met.", "-> ask", "=ask", "> One -> one", "> [karma>=5] Hidden -> one",
            "> {karma>=1} [K1] Check -> pass | fail", "=one", "! karma+1", "One.", "=pass", "Passed.",
            "=fail", "Failed.", "-> ask"]
    w = world()
    said, _ = run(tree, w, [1, 0])                     # the check fails and comes back to the choices
    assert said == ["Hi.", "Failed.", "One."] and w.karma == 1
    w.flags.add("met")
    said, _ = run(tree, w, [1])                        # now it passes
    assert said == ["Hi.", "We've met.", "Passed."]
    w.karma = 0
    nodes, first = talk.parse(tree)
    tk = talk.Talk(nodes, first, w)
    tk.step()
    assert tk.step() == ("choose", ["One", "[K1] Check"])  # the hidden one isn't offered


def test_parse_errors():
    for bad in (["> no target"], ["> {karma>1} Check -> a"], ["[oops Hi"], ["=a", "=a"]):
        try:
            talk.parse(bad)
        except ValueError:
            continue
        raise AssertionError(bad)


def test_a_goto_loop_ends_instead_of_hanging():
    w = world()
    said, _ = run(["=a", "-> b", "=b", "-> a"], w)
    assert said == []


def test_every_tree_passes_the_checker():
    found = talk_check.lint()
    assert not found, found


def test_every_tree_the_maps_name_is_in_talk_txt():
    b = Book("talk.txt")
    for tid in talk_check.trees_used():
        assert b.block(CARD, tid), tid


def test_vex_choices_shape_the_ending():
    def ending(**k):
        w = world()
        w.flags.update(k.get("flags", ()))
        w.karma = k.get("karma", 0)
        w.rep.update(k.get("rep", {}))
        w.stats.update(k.get("n", {}))
        w.ng = k.get("ng", 0)
        said = []
        for tree in ("ending", "ending2", "ending3"):    # (one tree after the other, as the game plays it)
            tk = talk.load(Book("ending.txt"), CARD, tree, w)
            while True:
                ev = tk.step()
                if ev[0] == "end":
                    break
                if ev[0] == "say":
                    said += ev[1]
        return " ".join(said), w
    good, w = ending(flags=("vex_redeemed", "pip_helped"), karma=9, rep={"town": 6})
    assert "Vex swept Doc's clinic" in good and "cried over" in good and "Peebles grew" in good
    assert "Pip became a courier" in good and "good hand" in good and "end" in w.flags
    bad, _ = ending(flags=("vex_robbed", "pip_refused"), karma=-6, rep={"raiders": 4}, n={"lost:vex": 1})
    assert "ran with worse crews" in bad and "shrank" in bad and "quite got used to it" in bad
    again, _ = ending(ng=1)
    for said in (good, bad, again):     # the world always buries a coat, and the courier always walks on
        assert "Everything in it had been delivered" in said and "They buried the coat" in said
        assert "asleep in a barn" in said and "They've been to the funeral" in said
        assert "found the courier" not in said
    assert "buried this one" in again and "buried this one" not in good + bad
    assert "first day off" in good and "first day off" not in bad and "Not many came" in bad
    assert "remember a flood" in bad and "Vex won the first fight" in bad and "Vex swept" not in bad


def test_every_call_home_ends_back_on_the_road():
    # the courier's flaw: coming and not coming are both counted, and neither one is staying
    for pick, key in ((0, "later"), (1, "stayed")):
        w = world()
        for n in (1, 2, 3):
            tk = talk.load(Book("talk.txt"), CARD, "home_%d" % n, w)
            while True:
                ev = tk.step()
                if ev[0] == "end":
                    break
                if ev[0] == "choose":
                    tk.pick(pick)
            assert "home_%d" % n in w.flags and w.stats[key] == n


def test_trainer_wins_and_losses_move_reputation():
    w = world()
    sal = next(n for n in MAPS["Route 41"]["npcs"] if n["id"] == "sal")
    w.lost_to(sal)
    w.beat_trainer(sal, 30)
    assert w.rep == {"raiders": 0, "town": 1} and w.stats["lost:sal"] == 1


def test_karma_titles_and_reputation_words():
    w = world()
    for k, t in ((12, "Wellkeeper"), (4, "Good Hand"), (0, "Drifter"), (-5, "Rattlesnake"), (-20, "Dust Devil")):
        w.karma = k
        assert w.karma_title() == t
    assert [World.rep_word(v) for v in (7, 2, 0, -3, -9)] == ["Beloved", "Liked", "Known", "Disliked", "Hated"]


def test_new_game_plus_keeps_the_legacy_and_nothing_else():
    w = world()
    w.add_caught(Mon("Glowrat", 4, w.rnd))
    w.storage.append(Mon("Yipper", 5, w.rnd))
    w.release(0)
    w.flags.update(("boss", "beat:vex", "vex_robbed", "echo:robbed_vex", "note:heat", "seen:Rattler", "end"))
    w.karma, w.rep, w.caps = -4, {"town": 2}, 900
    w.stats.update({"win": 9, "lose": 3, "caught": 2})
    w.play_ms = 3600000
    v = w.new_game_plus(seed=3)
    assert v.ng == 1 and not v.party and not v.storage and v.caps == data.START_CAPS and v.karma == 0
    assert v.rep == {} and v.map == data.START[0]
    assert {"past:robbed_vex", "past:starter:Gilla", "past:released:Yipper", "note:heat", "seen:Rattler"} <= set(v.flags)
    assert not {"boss", "beat:vex", "vex_robbed", "end", "echo:robbed_vex", "own:Gilla"} & set(v.flags)
    assert v.past == {"win": 9, "lose": 3, "caught": 2, "trainer": 0, "wild": 0, "karma": -4, "dex": 2,
                      "notes": 1, "t": 3600}
    assert any(n["id"] == "stranger" for n in v.npcs)
    v.flags.add("echo:robbed_vex")                      # a second run's echoes join the first's
    v2 = v.new_game_plus()
    assert v2.ng == 2 and "past:robbed_vex" in v2.flags and v2.ng_levels() == 4
    v2.ng = 9
    assert v2.ng_levels() == 6                          # capped


def test_new_game_plus_toughens_wild_and_trainer_critters():
    w = world()
    w.ng = 1
    vex = next(n for n in MAPS["Brush Creek"]["npcs"] if n["id"] == "vex")
    lv = [m.level for m in w.trainer_team(vex)]
    assert lv == [10, 11, 11]                           # Lv8, 9, 9 and two more
    assert [m.moves for m in w.trainer_team(vex)][0] == ["Venom Fang", "Spit", "Neurotoxin", "Dust Cloud"]
    w.load_map("Route 41", 2, 2, "down")
    for _ in range(400):
        ev = w.press("down") + w.press("up")
        wild = [e for e in ev if e[0] == "wild"]
        if wild:
            assert wild[0][2] >= 5                       # Route 41 is Lv3-5, +2
            break
    else:
        raise AssertionError("no wild encounter in 800 scrub steps")


def test_the_starter_keeps_up_with_new_game_plus():
    """The road is 2 levels tougher per run: a level 5 starter lost all its first fights from the third on."""
    for ng, lv in ((0, 5), (1, 7), (2, 9), (3, 11), (9, 11)):
        w = World(1)
        w.ng = ng
        w.give_starter("Gilla")
        assert w.party[0].level == lv and w.party[0].hp == w.party[0].maxhp, (ng, w.party[0].level)


def test_npcs_can_wait_for_new_game_plus():
    w = world()
    assert not any(n["id"] == "stranger" for n in w.npcs)


def test_save_v3_round_trip_and_older_saves():
    w = world()
    w.karma, w.rep, w.ng, w.past = 5, {"town": 3}, 2, {"karma": -1}
    w.flags.update(("past:robbed_vex", "echo:helped_pip"))
    d = json.loads(json.dumps(w.to_dict()))
    assert d["v"] == SAVE_V == 3 and (d["k"], d["rep"], d["ng"], d["pa"]) == (5, {"town": 3}, 2, {"karma": -1})
    v = World.from_dict(d)
    assert v.to_dict() == d
    for k in ("k", "rep", "ng", "pa"):                  # a v2 save has none of these
        d.pop(k)
    v = World.from_dict(d)
    assert (v.karma, v.rep, v.ng, v.past) == (0, {}, 0, {})


def test_renamed_names_still_load():
    w = world()
    w.add_caught(Mon("Glowrat", 4, w.rnd))
    w.bag["Super Stim"] = 2
    w.count("use:Super Stim")
    w.flags.add("item:Route 41:1:10")
    d = json.loads(json.dumps(w.to_dict()))
    keep = dict(data.ALIASES)
    data.ALIASES.update({"Glowrat": "Glowmouse", "Super Stim": "Mega Stim", "Route 41": "Old Road", "Claw": "Talon"})
    try:
        a = alias(d)
        assert a["party"][1]["s"] == "Glowmouse" and "Talon" in a["party"][1]["m"]
        assert a["bag"] == {"Snare": 5, "Stim": 2, "Mega Stim": 2} and "use:Mega Stim" in a["n"]
        assert "own:Glowmouse" in a["flags"] and "item:Old Road:1:10" in a["flags"]
        assert a["flags"] == sorted(a["flags"]) and d["party"][1]["s"] == "Glowrat"    # (a copy)
    finally:
        data.ALIASES.clear()
        data.ALIASES.update(keep)


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); n += 1
    print("%d talk tests passed" % n)
