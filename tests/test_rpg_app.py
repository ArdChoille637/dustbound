# Host tests of the game's screens (app.py and its mixins) with Picoware stubbed out: talk to
# people, pick dialogue choices, pay a toll, beat the boss, watch the ending, save, and start
# New Game+ from the title. The simulator scenarios (tools/sim_smoke.py) still check the real
# Picoware; these run anywhere in a second.
import gc, json, os, sys, types
HERE = os.path.dirname(os.path.abspath(__file__))
APPS = os.path.join(HERE, "..", "apps")
sys.path.insert(0, APPS)

# ---- stand-ins for MicroPython and Picoware
_clock = [0]


def _ticks():
    _clock[0] += 50
    return _clock[0]


utime = types.ModuleType("utime")
utime.ticks_ms = _ticks
utime.ticks_diff = lambda a, b: a - b
sys.modules["utime"] = utime
gc.mem_free = lambda: 100000
gc.mem_alloc = lambda: 50000
names = ("UP DOWN LEFT RIGHT CENTER BACK START W A S D ENTER SPACE Z J BACKSPACE ESCAPE X K M TAB").split()
buttons = types.ModuleType("picoware.system.buttons")
for i, nm in enumerate(names):
    setattr(buttons, "BUTTON_" + nm, i + 1)
for mod in ("picoware", "picoware.system"):
    sys.modules[mod] = types.ModuleType(mod)
sys.modules["picoware.system.buttons"] = buttons

from dbound import data, blackbox, notes                    # noqa: E402
from dbound.book import FileCard                            # noqa: E402
from dbound.mon import Mon                                  # noqa: E402
from dbound.world import World                              # noqa: E402
from dbound import converse                                 # noqa: E402
from dbound.app import App                                  # noqa: E402

KEY = {"a": buttons.BUTTON_ENTER, "b": buttons.BUTTON_BACKSPACE, "up": buttons.BUTTON_UP,
       "down": buttons.BUTTON_DOWN, "left": buttons.BUTTON_LEFT, "right": buttons.BUTTON_RIGHT,
       "start": buttons.BUTTON_M}


class Draw:
    def _fill_rectangle(self, *a):
        pass

    def _text(self, *a):
        pass

    def _bytearray(self, *a):
        pass

    def swap(self):
        pass

    def set_brightness(self, v):
        pass


class Storage:
    """The game's own files come from the repo; the save folder lives in a dict."""
    def __init__(self):
        self.files = {}
        self.repo = FileCard(APPS)

    def exists(self, p):
        return p in self.files or p == "picoware/dustbound" or (
            p.startswith("picoware/apps/games/") and self.repo.exists(p) and not p.endswith("town.wav"))

    def read(self, p, mode="r", index=0, count=0):
        if p in self.files:
            t = self.files[p]
            return t[index:] if count == 0 else t[index:index + count]
        return self.repo.read(p, mode, index, count)

    def write(self, p, s, mode="w"):
        self.files[p] = self.files.get(p, "") + s if mode == "a" else s
        return True

    def size(self, p):
        return len(self.files.get(p, ""))

    def mkdir(self, p):
        return True

    def serialize(self, d, p):
        self.files[p] = json.dumps(d)

    def deserialize(self, p):
        try:
            return json.loads(self.files[p])
        except Exception:
            return {}


class VM:
    has_audio = False
    battery = None
    time = None

    def __init__(self, storage=None):
        self.draw = Draw()
        self.storage = storage or Storage()
        self.button = -1

    def back(self):
        pass


def new_app(storage=None):
    vm = VM(storage)
    blackbox.begin(vm.storage)
    notes.forget()
    converse.TALK.forget()
    converse.ENDING.forget()
    a = App(vm)
    a.fast = True
    a.seen = []                 # every text page shown
    return a


def tick(a, key=None):
    a.vm.button = KEY[key] if key else -1
    a.tick()
    a.vm.button = -1
    if a.page is not None and (not a.seen or a.seen[-1] is not a.page):
        a.seen.append(a.page)


def busy(a):
    return a.q or a.anim is not None or a.hold_ms or a.page is not None


def drive(a, picks=(), limit=4000):
    """Play on: A through text, the given choice labels (a substring each, in order) in
    dialogue, FIGHT with the first move in battle, YES at a yes/no. Stops when the game waits
    for something else (the world, a menu) or limit ticks pass."""
    picks = list(picks)
    for _ in range(limit):
        if a.page is not None:
            tick(a, "a")
        elif busy(a):
            tick(a)
        elif a.mode == "talk" and a.tk is not None and a.tk.shown:
            labels = [c[2] for c in a.tk.shown]
            assert picks, "a choice came up with no pick left: %r" % labels
            want = picks.pop(0)
            i = next(i for i, lab in enumerate(labels) if want in lab)
            for _ in range(i):
                tick(a, "down")
            tick(a, "a")
        elif a.mode == "battle" and a.bstate in ("menu", "moves"):
            tick(a, "a")
        elif a.mode == "yesno":
            tick(a, "a")
        else:
            return picks
    raise AssertionError("still going after %d ticks (mode %s)" % (limit, a.mode))


def text(a):
    return " ".join(" ".join(p) for p in a.seen)


def start(a, mapname, x, y, face, lead=("Burrowl", 8)):
    w = a.w = World(seed=11)
    w.give_starter("Burrowl")
    w.party[0] = Mon(lead[0], lead[1], w.rnd)
    w.load_map(mapname, x, y, face)
    a.enter_world()
    return w


# ---- tests
def test_talking_to_pip_and_walking_past():
    a = new_app()
    w = start(a, "Peebles", 12, 6, "right")               # Pip stands at (13, 6)
    tick(a, "a")
    assert drive(a, ["Not my problem"]) == []
    assert "pip_refused" in w.flags and "echo:refused_pip" in w.flags and w.karma == -1
    assert a.mode == "world" and "Scorpling" in text(a)
    a.seen.clear()
    tick(a, "a")
    drive(a)
    assert "Go away." in text(a)                            # she remembers


def test_a_failed_check_comes_back_to_the_choices():
    a = new_app()
    w = start(a, "Peebles", 12, 6, "right")
    tick(a, "a")
    drive(a, ["Keep it still", "Here's 80 caps"])          # no notes yet: the check fails
    assert "That's not helping" in text(a)
    assert "pip_helped" in w.flags and w.caps == data.START_CAPS - 80 and w.karma == 2


def test_the_old_timer_hands_out_his_note_in_the_tree():
    a = new_app()
    w = start(a, "Peebles", 4, 9, "left")
    tick(a, "a")
    drive(a, ["What else", "20 caps", "careful"][:2])
    assert w.has_note("heat") and "oldtimer_water" in w.flags and w.caps == data.START_CAPS - 20
    assert "Added to your Field" in text(a)


def test_paying_the_toll_skips_the_fight():
    a = new_app()
    w = start(a, "Route 41", 4, 13, "down")
    a.world_events(w.press("right"))                        # into Drifter Sal's sight
    drive(a, ["toll"])
    assert "beat:sal" in w.flags and w.caps == data.START_CAPS - 30 and w.rep["raiders"] == 1
    assert a.bt is None and w.stats.get("trainer", 0) == 0
    a.seen.clear()
    w.load_map("Route 41", 7, 13, "right")                   # his after-tree knows you paid
    tick(a, "a")
    drive(a)
    assert "Thanks for the caps" in text(a)


def test_failing_to_scare_sal_means_a_fight():
    a = new_app()
    w = start(a, "Route 41", 4, 13, "down", lead=("Burrowl", 5))
    a.world_events(w.press("right"))
    drive(a, ["Look at my critter"])
    assert "That runt" in text(a)
    assert "beat:sal" in w.flags and w.stats["trainer"] == 1 and w.stats["win"] == 1
    assert w.rep == {"raiders": -1, "town": 1}               # the trainer's "won" effects


def test_leaving_voltas_question_for_later_is_not_the_ending():
    """B at Mayor Volta's question leaves it under MESSAGES: she is beaten and the ending has not
    played. The title must not offer NEW GAME+ from such a save, or the run would be replaced
    without its ending. A save from v1.1.2 is different: beating her was the ending then."""
    a = new_app()
    w = start(a, "Hillsboro", 6, 3, "up", lead=("Clawmaw", 40))
    w.flags.update(("boss", "beat:vex"))
    tick(a, "a")
    try:
        drive(a, ["isn't yours to sell"])
        raise RuntimeError("her question never came up")
    except AssertionError as e:                             # her question after the fight: no pick given
        assert "Keep your chair" in str(e), e
    assert a.mode == "talk" and "beat:volta" in w.flags and "end" not in w.flags
    tick(a, "b")                                            # not now
    drive(a)
    assert a.mode == "world" and "end" not in w.flags
    assert a.save() and not a.can_ngp
    st = a.vm.storage
    saved = json.loads(st.files["picoware/dustbound/save.json"])
    assert "beat:volta" in saved["flags"] and "end" not in saved["flags"] and saved["v"] == 3

    b = new_app(st)                                         # back at the title, after a relaunch
    assert b.title_items() == ("CONTINUE", "NEW GAME", "SAVES"), b.title_items()
    tick(b, "a")                                            # CONTINUE: her question is still waiting
    drive(b)
    assert b.mode == "world" and "beat:volta" in b.w.flags and "end" not in b.w.flags

    old = {k: v for k, v in saved.items() if k not in ("k", "rep", "ng", "pa")}
    old["v"], old["gv"] = 2, "v1.1.2"                       # the same run as v1.1.2 wrote it
    st.files["picoware/dustbound/save.json"] = json.dumps(old)
    st.files.pop("picoware/dustbound/save.bak", None)
    assert new_app(st).title_items() == ("CONTINUE", "NEW GAME+", "NEW GAME", "SAVES")


def test_boss_ending_save_and_new_game_plus():
    a = new_app()
    w = start(a, "Hillsboro", 6, 3, "up", lead=("Clawmaw", 60))
    w.flags.update(("boss", "beat:vex", "vex_redeemed", "echo:redeemed_vex", "pip_helped", "echo:helped_pip"))
    w.karma = 6
    tick(a, "a")                                            # talk to Mayor Volta, the last boss
    drive(a, ["isn't yours to sell", "Keep your chair"])
    assert "taps run brown" in text(a) and "end" not in w.flags and a.mode == "world"
    w.heal_all()
    w.load_map("Relay Room", 4, 4, "up")                    # the story goes on to Operator Quill
    w.flags.update(("beat:brine", "drained", "storms"))
    tick(a, "a")
    drive(a, ["Open the door", "Everyone"])
    assert "end" not in w.flags and a.mode == "world"
    w.heal_all()
    w.load_map("Deep Vein", 8, 6, "up")                     # and on to Foreman Brack, under the ground
    w.flags.update(("beat:sura", "sura_both", "beat:dell", "done:below"))
    tick(a, "a")
    drive(a, ["Put the pick down", "Give it to the crews"])
    assert "end" not in w.flags and a.mode == "world"
    w.heal_all()
    w.load_map("The Crusher", 5, 5, "up")                   # and west, to Quartermaster Rook
    w.flags.update(("beat:ash", "ash_watch", "done:early"))
    tick(a, "a")
    drive(a, ["Close the book", "Out loud"])
    assert "end" not in w.flags and a.mode == "world"
    w.heal_all()
    w.load_map("War Room", 5, 5, "up")                      # and north, to Marshal Cinder
    w.flags.update(("beat:vane", "vane_gate"))
    tick(a, "a")
    drive(a, ["About you", "open it myself", "Send them home"])
    t = text(a)
    for s in ("Only glow and rock", "what does a mayor do", "Open taps", "The tower called every", "Vex swept", "Pip's Yipper",
              "Hillsboro's water flows", "kept her chair", "carried double", "The crews dug slowly", "gone in nine minutes", "read the book out loud", "a blanket each", "The end of the road"):
        assert s in t, s
    assert {"end", "beat:volta", "volta_kept", "echo:kept_volta"} <= set(w.flags)
    assert w.karma == 11 and w.rep["tinroof"] == 4 and w.rep["mesa"] == 3 and w.rep["glass"] == 3
    st = a.vm.storage
    saved = json.loads(st.files["picoware/dustbound/save.json"])        # YES to "save your legacy"
    assert "end" in saved["flags"] and saved["v"] == 3 and saved["k"] == 11

    b = new_app(st)                                          # back at the title
    assert b.title_items() == ("CONTINUE", "NEW GAME+", "NEW GAME", "SAVES")
    tick(b, "down")
    tick(b, "a")
    drive(b)
    v = b.w
    assert v.ng == 1 and v.map == "Drowned Works" and "again" not in v.flags   # its own beginning (test_again.py)
    assert [(m.species, m.level) for m in v.party] == [("Clawmaw", 10)]     # one of the kind that led the last
    assert {"past:redeemed_vex", "past:helped_pip", "past:kept_volta", "past:starter:Burrowl"} <= set(v.flags)
    assert "echo:redeemed_vex" not in v.flags and "boss" not in v.flags and "end" not in v.flags
    assert v.past["karma"] == 11 and v.ng_levels() == 2
    v.load_map("Peebles", 7, 9, "up")
    assert any(n["id"] == "stranger" for n in v.npcs)        # NG+ only
    assert "The road remembers you" in text(b)
    v.load_map("Peebles", 11, 12, "right")
    b.seen.clear()
    tick(b, "a")
    drive(b, ["What do you want", "Leave me"])
    assert "handed Vex a broom" in text(b) and "Yipper pup still talks" in text(b)
    assert v.bag.get("Super Stim") == 1
    v.load_map("Peebles", 4, 9, "left")                   # the old-timer has a deja vu
    b.seen.clear()
    tick(b, "a")
    drive(b, ["careful"])
    assert "In a dream, maybe" in text(b)


def test_losing_to_a_trainer_is_remembered():
    a = new_app()
    w = start(a, "Brush Creek", 5, 3, "up", lead=("Glowrat", 2))
    tick(a, "a")
    drive(a, ["over with"])
    assert w.stats["lost:vex"] == 1 and w.stats["blackouts"] == 1 and w.map == "Clinic"
    assert w.rep == {"raiders": 1}


def test_courier_screen_draws():
    a = new_app()
    w = start(a, "Peebles", 7, 9, "up")
    w.karma, w.rep, w.ng = 5, {"town": 3, "raiders": -6}, 2
    a.mode = "courier"
    a.redraw()
    assert w.karma_title() == "Good Hand" and w.rep_word(-6) == "Hated"


def test_a_missing_tree_does_not_stop_the_game():
    a = new_app()
    start(a, "Peebles", 7, 9, "up")
    a.q.append(("do", a.open_talk, "no_such_tree", None))
    a.run_q()
    drive(a)
    assert a.mode == "world" and a.tk is None


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); n += 1
    print("%d app tests passed" % n)
