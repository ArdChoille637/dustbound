"""Where the talking happens: the dex's conversation page, the one line a person says on the map
before it opens, the dex's pages (critters, messages, jobs, notes) and the terminals. Run
headless on tests/stubs/harness.py; the trees and lists are the game's own talk.txt unless a
test puts its own on the card."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "stubs"))
from harness import FakeVM, boot, press, read_on, settle, tick
from dbound import converse, data
from dbound.menus import START_ITEMS
from dbound.mon import Mon
from dbound.ui import TEXT_Y
from dbound.world import World

TALK_TXT = "picoware/apps/games/dbound/talk.txt"
MAPS_TXT = "picoware/apps/games/dbound/maps.txt"


def game(mapname, x, y, face, talk=None, maps=None, lead=None):
    """A game standing at x, y. talk: this text is the card's talk.txt (a test's own trees and
    lists). maps: a function that changes the card's maps.txt."""
    converse.TALK.forget()
    vm = FakeVM()
    if talk is not None:
        vm.storage.files[TALK_TXT] = talk
    if maps is not None:
        vm.storage.files[MAPS_TXT] = maps(vm.storage.files[MAPS_TXT])
    app, vm = boot(vm)
    app.fast = True
    w = app.w = World()
    w.give_starter(data.STARTERS[0])
    if lead:
        w.party[0] = Mon(lead[0], lead[1], w.rnd)
    w.load_map(mapname, x, y, face)
    app.enter_world()
    app.redraw()
    return app, vm


def open_dex(app):
    assert app.mode == "world"
    app.sel["start"] = START_ITEMS.index("DEX")
    press(app, "start", "a")


def to_choice(app, limit=60):
    """A through the text until the conversation waits for a choice."""
    while limit and not (app.mode == "talk" and app.page is None and app.tk is not None and app.tk.shown):
        press(app, "a")
        limit -= 1
    assert limit, "no choice came up (mode %s)" % app.mode
    return [c[2] for c in app.tk.shown]


def watch_map(app):
    """-> a list that gets the game's mode each time the map is drawn."""
    seen, real = [], app.ow.draw

    def draw(*a, **k):
        seen.append(app.mode)
        return real(*a, **k)
    app.ow.draw = draw
    return seen


# ---- the conversation page
def test_a_conversation_has_its_own_page_and_the_map_is_not_drawn_under_it():
    app, vm = game("Dry Wells", 12, 6, "right")                 # facing Pip
    maps = watch_map(app)
    press(app, "a")
    labels = to_choice(app)
    assert "talk" not in maps, "the map was drawn under the conversation"
    shown = vm.draw.shown
    assert "DEX LINK" in shown and "Pip" in shown and "Dry Wells" in shown
    assert labels and all(vm.draw.at[s][1] < TEXT_Y for s in labels)        # the choices: on the page
    assert app.last_page and all(vm.draw.at[s][1] >= TEXT_Y for s in app.last_page)    # her last line stays


def test_a_person_says_one_line_on_the_map_and_then_the_dex_opens():
    app, vm = game("Dry Wells", 12, 6, "right")
    bark = next(n for n in app.w.npcs if n["id"] == "pip")["bark"]
    press(app, "a")
    assert app.mode == "world" and app.page == bark[:2] and len(bark) <= 2
    press(app, "a")
    assert app.mode == "talk" and app.page[0].startswith("Pip: My Yipper pup")


def test_b_at_a_choice_leaves_the_conversation_for_later():
    app, vm = game("Dry Wells", 12, 6, "right")
    press(app, "a")
    to_choice(app)
    assert "B: later" in vm.draw.shown
    flags, karma = set(app.w.flags), app.w.karma
    press(app, "b")
    assert app.mode == "world" and app.tk is None and app.page is None
    assert app.w.flags == flags and app.w.karma == karma
    press(app, "a")                                             # she is still there, with the same ask
    assert "Sorry, kid. Not my problem." in to_choice(app)


def test_a_trainer_who_stopped_you_wants_an_answer():
    app, vm = game("Route 1", 4, 13, "down")
    app.world_events(app.w.press("right"))                      # into Drifter Sal's sight
    settle(app)
    labels = to_choice(app)
    assert "Toll this!" in labels and "B: later" not in vm.draw.shown
    press(app, "b")
    assert app.mode == "talk" and [c[2] for c in app.tk.shown] == labels


def test_a_boss_has_his_say_on_the_dex_after_the_fight():
    app, vm = game("Cactus Flats", 5, 3, "up", lead=("Clawmaw", 40))
    maps = watch_map(app)
    press(app, "a")                                             # Boss Vex
    to_choice(app)
    press(app, "down", "a")                                     # "Let's get this over with."
    limit = 400
    while limit and not (app.mode == "talk" and app.tk is not None and app.tk.shown):
        press(app, "a")                                         # the fight, then his pages
        limit -= 1
    assert "beat:vex" in app.w.flags and "Walk away, Vex. Don't come back." in [c[2] for c in app.tk.shown]
    assert "DEX LINK" in vm.draw.shown and "Boss Vex" in vm.draw.shown and "talk" not in maps
    press(app, "b")                                             # not now: the road is open anyway
    assert app.mode == "world" and not app.w.flags & {"vex_exiled", "vex_robbed", "vex_redeemed", "vex_tried"}


def test_the_ending_keeps_its_title_cards():
    app, vm = game("Tinroof", 6, 6, "up")
    app.play_ending()
    app.run_q()
    assert app.mode == "talk" and "Cactus Flats" in vm.draw.shown and "DEX LINK" not in vm.draw.shown


def test_a_tree_can_heal_when_someone_is_there_to_do_it():
    rest = "@oldtimer\nOld-timer: Sit. Rest a while.\n! heal\nOld-timer: Better?\n"
    app, vm = game("Dry Wells", 4, 9, "left", talk=rest)       # facing the old-timer
    app.w.party[0].hp = 1
    press(app, "a")
    said = read_on(app)
    assert "Old-timer: Let me patch / up your critters." in said and said[-1] == "Old-timer: Better?"
    assert app.w.party[0].hp == app.w.party[0].maxhp and app.mode == "world"
    # from a list nobody is there: the tree goes on without it
    app, vm = game("Dry Wells", 7, 9, "up", talk="@inbox\nrest | Doc | Rest\n@rest\nDoc: Rest.\n! heal\nDoc: Bye.\n")
    app.w.party[0].hp = 1
    open_dex(app)
    press(app, "a")
    assert read_on(app) == ["Doc: Rest.", "Doc: Bye."] and app.w.party[0].hp == 1 and app.mode == "msgs"


def over_head(vm, x, y):
    """The rectangles drawn in the strip above the head of someone whose tile is at screen x, y."""
    return [r for r in vm.draw.filled if x <= r[0] < x + 32 and y - 24 <= r[1] < y - 8 and r[2] <= 16]


def test_a_marker_stands_over_someone_with_something_to_say():
    app, vm = game("Dry Wells", 12, 8, "up")                    # Pip (13, 6) is up and to the right
    pip = next(n for n in app.w.npcs if n["id"] == "pip")
    assert pip["mark"] == "!pip_helped !pip_refused"
    x, y = (13 - 12 + 4) * 32, 32 + (6 - 8 + 4) * 32            # her tile on the screen
    assert over_head(vm, x, y), "no marker over Pip"
    assert not over_head(vm, x - 32, y) and not over_head(vm, x + 32, y)
    app.w.flags.add("pip_helped")                               # she has said her piece
    app.redraw()
    assert not over_head(vm, x, y)


# ---- the dex's pages
MAIL = """
@inbox
# who wants a word
[starter] hello | Doc | Welcome, courier | doc
[karma>=5] thanks | Dry Wells | Thank you
[never] nobody | Nobody | Never shown

@hello
Doc: The road is long.
> Thanks, Doc. -> a
> We'll see. -> b
=a
! karma+5
Doc: Good luck out there.
=b
Doc: Hm.

@thanks
Dry Wells: The whole town says thanks.
"""


def test_the_dex_has_four_pages_and_left_and_right_turn_them():
    app, vm = game("Dry Wells", 7, 9, "up", talk="")
    assert "NOTES" not in START_ITEMS                           # the notes are a page of the dex now
    open_dex(app)
    assert app.mode == "dex"
    for name in ("CRITTERS", "MESSAGES", "JOBS", "NOTES"):
        assert name in vm.draw.shown and vm.draw.at[name][1] < 24, name
    seen = []
    for _ in range(4):
        press(app, "right")
        seen.append(app.mode)
    assert seen == ["msgs", "jobs", "notes", "dex"]
    press(app, "left")
    assert app.mode == "notes"
    press(app, "b")
    assert app.mode == "start"


def test_messages_lists_who_wants_a_word_and_a_plays_it_on_the_dex():
    app, vm = game("Dry Wells", 7, 9, "up", talk=MAIL)
    assert app.mail == 1 and "MSG 1" in vm.draw.shown           # the map's top bar says so
    open_dex(app)
    assert app.mode == "msgs"                                   # unread mail: the dex opens on it
    shown = vm.draw.shown
    assert "Welcome, courier" in shown and "Doc" in shown and "Thank you" not in shown and "Never shown" not in shown
    press(app, "a")
    assert app.mode == "talk" and "r:hello" in app.w.flags
    assert {"MESSAGES", "Doc", "Welcome, courier"} <= set(vm.draw.shown)
    assert to_choice(app) == ["Thanks, Doc.", "We'll see."]
    press(app, "a")
    assert read_on(app) == ["Doc: Good luck out / there."] and app.w.karma == 5
    assert app.mode == "msgs" and app.page is None              # back on the list, which has grown
    assert "Thank you" in vm.draw.shown and "Welcome, courier" in vm.draw.shown
    assert app.mail == 1                                        # the new one is unread
    press(app, "down", "a")
    assert read_on(app) == ["Dry Wells: The whole / town says thanks."]
    assert app.mode == "msgs" and app.mail == 0 and {"r:hello", "r:thanks"} <= app.w.flags


def test_a_message_left_with_b_stays_on_the_list():
    app, vm = game("Dry Wells", 7, 9, "up", talk=MAIL)
    open_dex(app)
    press(app, "a")
    to_choice(app)
    press(app, "b")
    assert app.mode == "msgs" and app.w.karma == 0 and "Welcome, courier" in vm.draw.shown
    press(app, "b", "b")
    assert app.mode == "world" and "MSG" not in " ".join(vm.draw.shown)     # read, so the bar is quiet


def test_an_empty_list_says_so_and_a_card_without_the_list_is_no_trouble():
    for text in ("", "@inbox\n[never] hello | Doc | Welcome\n"):
        app, vm = game("Dry Wells", 7, 9, "up", talk=text)
        assert app.mail == 0
        open_dex(app)
        assert app.mode == "dex"
        press(app, "right")
        assert app.mode == "msgs" and "No messages." in vm.draw.shown
        press(app, "a", "down", "up")                           # nothing to open or move to
        assert app.mode == "msgs"


def test_a_new_message_chimes_on_the_map():
    app, vm = game("Dry Wells", 12, 6, "right", talk=MAIL + """
@pip
Pip: Take this luck with you.
! karma+5
""")
    press(app, "a", "a")                                        # her line on the map, then the dex
    assert app.mode == "talk"
    said = read_on(app)
    assert said[0].startswith("Pip: Take this luck") and said[-1] == "Your dex chimes: / a new message."
    assert app.mode == "world" and app.mail == 2 and "MSG 2" in vm.draw.shown


def test_notes_are_a_page_of_the_dex():
    app, vm = game("Dry Wells", 7, 9, "up", talk="")
    app.w.find_note("heat")
    open_dex(app)
    press(app, "left")
    assert app.mode == "notes" and "Heatstroke" in vm.draw.shown
    press(app, "b", "b")
    assert app.mode == "world"


# ---- jobs
JOBS = """
@jobs
# the work a courier can take on
census | Doc | Doc's Census | doc
pup | Pip | Pup's Sting
[never] ghost | Nobody | Never listed

@census
[done:census] Doc has your count on file.
[fail:census] You gave the census up.
[!done:census !fail:census] -> open
=open
Doc wants eight kinds caught.
> Got it. -> ok
> Drop this job. -> drop
=ok
Doc: Good hunting.
=drop
! fail.census
Doc: A pity.

@pup
Pip's pup was stung.

@inbox
[starter] offer | Doc | A job for you | doc

@offer
Doc: I need a count of the critters.
! job.census
Doc: Eight will do.
> Done already! -> done
> On my way. -> go
=done
! done.census karma+1
Doc: That was quick.
=go
Doc: Good.
"""


def jobs_page(app):
    """START -> DEX, then to the JOBS page."""
    open_dex(app)
    while app.mode != "jobs":
        press(app, "right")


def test_jobs_lists_the_jobs_taken_and_how_each_stands():
    app, vm = game("Dry Wells", 7, 9, "up", talk=JOBS)
    jobs_page(app)
    assert "No jobs yet." in vm.draw.shown and "Doc's Census" not in vm.draw.shown
    press(app, "a", "down")                                     # nothing to open or move to
    assert app.mode == "jobs"
    press(app, "b", "b")
    app.w.flags.update(("job:census", "job:pup", "done:census"))
    jobs_page(app)
    shown, at = vm.draw.shown, vm.draw.at
    assert {"Doc's Census", "Pup's Sting", "OPEN", "DONE"} <= set(shown), shown
    assert "Never listed" not in shown and "No jobs yet." not in shown
    assert at["Pup's Sting"][1] < at["Doc's Census"][1]         # what is still open stands first
    assert at["OPEN"][1] == at["Pup's Sting"][1] and at["DONE"][1] == at["Doc's Census"][1]
    assert at["OPEN"][0] > at["Pup's Sting"][0]
    press(app, "b", "b")
    app.w.flags.add("fail:pup")
    jobs_page(app)
    assert {"FAILED", "DONE"} <= set(vm.draw.shown) and "OPEN" not in vm.draw.shown


def test_a_reads_a_job_on_its_own_page_of_the_dex():
    app, vm = game("Dry Wells", 7, 9, "up", talk=JOBS)
    app.w.flags.update(("job:census", "job:pup"))
    jobs_page(app)
    press(app, "down", "a")                                     # Pup's Sting, the second of two
    assert app.mode == "talk" and {"JOBS", "Pip", "Pup's Sting"} <= set(vm.draw.shown)
    assert read_on(app) == ["Pip's pup was stung."]
    assert app.mode == "jobs" and "r:pup" not in app.w.flags    # (a job has its state; no unread mark)
    press(app, "up", "a")
    assert to_choice(app) == ["Got it.", "Drop this job."] and "Doc" in vm.draw.shown


def test_a_job_says_so_when_it_is_taken_finished_or_failed():
    app, vm = game("Dry Wells", 7, 9, "up", talk=JOBS)
    open_dex(app)
    assert app.mode == "msgs"
    press(app, "a")                                             # Doc's offer
    said = []
    while not (app.page is None and app.tk is not None and app.tk.shown):
        said.append(" / ".join(app.page))
        press(app, "a")
    assert said == ["Doc: I need a count of / the critters.", "New job: / Doc's Census", "Doc: Eight will do."]
    assert "job:census" in app.w.flags
    press(app, "a")                                             # "Done already!"
    assert read_on(app) == ["Job done: / Doc's Census", "Doc: That was quick."]
    assert app.w.karma == 1 and "done:census" in app.w.flags and app.mode == "msgs"
    # a job can be given up from its own page: it fails
    app, vm = game("Dry Wells", 7, 9, "up", talk=JOBS)
    app.w.flags.add("job:census")
    jobs_page(app)
    press(app, "a")
    to_choice(app)
    press(app, "down", "a")                                     # "Drop this job."
    assert read_on(app) == ["Job failed: / Doc's Census", "Doc: A pity."]
    assert app.mode == "jobs" and "FAILED" in vm.draw.shown and "fail:census" in app.w.flags


def test_a_job_the_list_does_not_have_goes_by_its_id():
    app, vm = game("Dry Wells", 12, 6, "right", talk="@pip\nPip: Find my hat.\n! job.hat\nPip: Please.\n")
    press(app, "a", "a")
    assert read_on(app) == ["Pip: Find my hat.", "New job: / hat", "Pip: Please."]
    jobs_page(app)
    assert "No jobs yet." in vm.draw.shown                      # nothing to show it with


def test_the_last_line_spoken_stays_in_the_box_after_a_job_is_announced():
    hat = "@pip\nPip: Find my hat.\n! job.hat\n> I will. -> a\n> No. -> b\n=a\nPip: Thanks!\n=b\nPip: Oh.\n"
    app, vm = game("Dry Wells", 12, 6, "right", talk=hat)
    press(app, "a", "a")
    assert app.page == ["Pip: Find my hat."]
    press(app, "a")
    assert app.page == ["New job:", "hat"]
    assert to_choice(app) == ["I will.", "No."]
    assert app.last_page == ["Pip: Find my hat."] and "Pip: Find my hat." in vm.draw.shown
    assert "New job:" not in vm.draw.shown


# ---- the two jobs the game has (its own talk.txt)
def test_docs_census_from_the_offer_to_the_reward():
    app, vm = game("Clinic", 8, 2, "up")                        # facing the clinic's terminal
    press(app, "a", "a", "down", "down", "a")                   # its entry "A count of critters"
    assert {"TERMINAL", "Doc", "A count of critters"} <= set(vm.draw.shown)
    assert to_choice(app) == ["I'll do it.", "Not now, Doc."]
    press(app, "a")
    assert read_on(app)[0] == "New job: / Doc's Census" and app.mode == "term"
    press(app, "a")                                             # asked again too early
    assert read_on(app)[0].startswith("Doc: Not eight kinds") and "done:census" not in app.w.flags
    for sp in data.DEX[:8]:
        app.w.own(sp)
    app.check_mail()
    assert app.mail == 1                                        # Doc writes: the count is in
    bag = dict(app.w.bag)
    press(app, "a")
    said = read_on(app)
    assert said[0] == "Job done: / Doc's Census" and said[1].startswith("Doc: Eight kinds!")
    assert app.w.bag["Super Stim"] == bag.get("Super Stim", 0) + 1 and app.w.bag["Snare"] == bag.get("Snare", 0) + 1
    assert app.mail == 0 and app.mode == "term"
    bag = dict(app.w.bag)
    press(app, "a")                                             # the reward comes once
    assert to_choice(app) == ["Sixteen it is.", "Not now, Doc."] and app.w.bag == bag      # ...and more kinds
    press(app, "b", "b")
    jobs_page(app)
    assert {"Doc's Census", "DONE"} <= set(vm.draw.shown)


def test_helping_pip_finishes_her_job_and_refusing_fails_it():
    for pick, flag, word in ((0, "done:pup", "Job done: / Pup's Sting"), (-1, "fail:pup", "Job failed: / Pup's Sting")):
        app, vm = game("Dry Wells", 12, 6, "right")
        app.w.bag["Antidote"] = 1
        press(app, "a")
        labels = to_choice(app)
        assert "job:pup" in app.w.flags and labels[0] == "Take my Antidote." and labels[-1].startswith("Sorry, kid.")
        assert app.last_page == ["don't have."]                 # her words stay up, not the notice
        press(app, *(["down"] * (pick % len(labels)) + ["a"]))
        assert read_on(app)[0] == word and flag in app.w.flags and app.mode == "world"


# ---- terminals
TERM = """
@term_clinic
# what the clinic's terminal holds
[starter] hello | Doc | Welcome, courier | doc
[never] nobody | Nobody | Never shown
log1 | Clinic | Day 12

@hello
Doc: The road is long.

@log1
Day 12. The well is low again.
"""


def test_a_terminal_lists_the_storage_and_what_its_map_keeps_on_it():
    app, vm = game("Clinic", 8, 2, "up", talk=TERM)            # facing the terminal
    assert app.w.m["terminal"] == "term_clinic"
    press(app, "a")
    assert app.page == ["The terminal flickers", "to life."]
    press(app, "a")
    assert app.mode == "term"
    shown = vm.draw.shown
    assert {"TERMINAL", "Clinic", "Critter storage", "Welcome, courier", "Doc", "Day 12"} <= set(shown)
    assert "Never shown" not in shown
    ys = [vm.draw.at[s][1] for s in ("Critter storage", "Welcome, courier", "Day 12")]
    assert ys == sorted(ys) and len(set(ys)) == 3               # the storage first, then the list
    press(app, "down", "down", "a")                             # the old log
    assert app.mode == "talk" and {"TERMINAL", "Clinic", "Day 12"} <= set(vm.draw.shown)
    assert read_on(app) == ["Day 12. The well is low / again."]
    assert app.mode == "term" and "r:log1" in app.w.flags and "r:hello" not in app.w.flags
    press(app, "up", "up", "a")                                 # the critter storage
    assert app.mode == "box"
    press(app, "b")
    assert app.mode == "world"


def test_b_logs_off_a_terminal():
    app, vm = game("Clinic", 8, 2, "up", talk=TERM)
    press(app, "a", "a")
    assert app.mode == "term" and "B: log off" in vm.draw.shown
    press(app, "b")
    assert app.mode == "world" and app.ix == ()


def test_a_terminal_with_nothing_to_read_is_just_the_storage():
    def bare(maps):                                             # a map that names no list
        assert maps.count("terminal term_clinic\n") == 1
        return maps.replace("terminal term_clinic\n", "")
    for kw in ({"talk": ""}, {"talk": "@term_clinic\n[never] hello | Doc | Welcome\n"}, {"talk": TERM, "maps": bare}):
        app, vm = game("Clinic", 8, 2, "up", **kw)
        press(app, "a", "a")
        assert app.mode == "box", kw


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); n += 1
    print(n, "dex tests passed")
