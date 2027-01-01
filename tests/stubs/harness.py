import os
"""Runs the real controller (dbound/app.py and its mixins) headless under CPython.

    from harness import boot, press, wait, FakeVM
    app, vm = boot()                # the title screen, on a fake card with the sound pack

The stand-ins beside this file replace what only exists on the device: utime (a clock the test
moves), Picoware's button codes and Settings, and the two gc calls blackbox.py uses. Everything
in apps/ is the real code. Nothing here knows about balance numbers.
"""
import gc, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
for p in (HERE, os.path.normpath(os.path.join(HERE, "..", "..", "apps"))):
    if p not in sys.path:
        sys.path.insert(0, p)
if not hasattr(gc, "mem_free"):         # MicroPython's heap numbers, for blackbox.heap()
    gc.mem_free = lambda: 100000
    gc.mem_alloc = lambda: 250000
import utime
from picoware.system import buttons
from dbound import world
from dbound.book import FileCard

# A World made before any App exists reads its maps straight from the repo; an App mounts its
# own vm's card (FakeVM below carries the same maps.txt).
world.mount(FileCard(os.path.normpath(os.path.join(HERE, "..", "..", "apps"))))

KEY = {"up": buttons.BUTTON_UP, "down": buttons.BUTTON_DOWN, "left": buttons.BUTTON_LEFT,
       "right": buttons.BUTTON_RIGHT, "a": buttons.BUTTON_ENTER, "b": buttons.BUTTON_BACKSPACE,
       "start": buttons.BUTTON_TAB}


class Draw:
    def __init__(self):
        self.calls = 0
        self.swaps = 0
        self.texts = []             # every string drawn since the last swap
        self.shown = []             # ... and the ones on the frame that was last shown
        self.fills = []             # every filled rectangle (x, y, w, h) since the last swap
        self.filled = []            # ... and the ones on the frame that was last shown
        self.brightness = []        # every value written to the backlight
        self.at = {}

    def _fill_rectangle(self, x, y, w, h, c):
        self.calls += 1
        self.fills.append((x, y, w, h))

    def _text(self, x, y, s, c, f):
        assert 0 <= x < 320 and 0 <= y < 320, (x, y, s)
        self.texts.append(s)
        self.at[s] = (x, y)         # where each string was last drawn

    def _bytearray(self, x, y, w, h, buf, *a):
        assert len(buf) == w * h and x >= 0 and y >= 0

    def swap(self):
        self.swaps += 1
        self.shown, self.texts = self.texts, []
        self.filled, self.fills = self.fills, []

    def set_brightness(self, v):
        self.brightness.append(v)


class Card:
    """Picoware's Storage: nothing raises, a missing file reads as "" and a bad one as {}."""
    def __init__(self):
        self.files = {}
        self.dirs = set()
        self.fail = ()              # paths whose writes fail

    def exists(self, p):
        return p in self.files or p in self.dirs

    def mkdir(self, p):
        self.dirs.add(p)
        return True

    def read(self, p, mode="r", index=0, count=0):
        s = self.files.get(p, "")
        return s[index:index + count] if count else s[index:]

    def write(self, p, s, mode="w"):
        if p in self.fail:
            return False
        self.files[p] = s if mode == "w" else self.files.get(p, "") + s
        return True

    def remove(self, p):
        return self.files.pop(p, None) is not None

    def size(self, p):
        return len(self.files.get(p, "").encode())

    def serialize(self, d, p):
        return self.write(p, json.dumps(d))

    def deserialize(self, p):
        try:
            return json.loads(self.files[p])
        except (KeyError, ValueError):
            return {}


class Audio:
    def __init__(self):
        self.volume = 77            # what the system had before the game set its own
        self.volumes = []
        self.played = []
        self.stops = 0
        self.busy = False           # True: the mixer has no free stream

    def play_wav(self, path):
        if self.busy:
            return False
        self.played.append(path.rsplit("/", 1)[1][:-4])
        return True

    def stop(self):
        self.stops += 1

    def set_volume(self, v):
        assert 0 <= v <= 100
        self.volume = v
        self.volumes.append(v)


class Battery:
    percentage = 80


class Clock:
    is_set = False
    time = "12:34:56"


class FakeVM:
    def __init__(self, sound=True):
        self.draw = Draw()
        self.storage = Card()
        self.audio = Audio()
        self.battery = Battery()
        self.time = Clock()
        self.has_audio = True
        self.button = -1
        self.backs = 0
        if sound:
            self.storage.files["picoware/apps/games/dbound/wav/town.wav"] = "RIFF"
        apps = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "apps", "dbound")
        for name in ("talk.txt", "ending.txt", "portraits.txt", "maps.txt", "dex.txt", "cheats.txt", "commune.txt", "contract.txt", "learn.txt"):    # the text an install carries
            with open(os.path.join(apps, name)) as f:
                self.storage.files["picoware/apps/games/dbound/" + name] = f.read()

    def back(self):
        self.backs += 1


def boot(vm=None, opts=None):
    """-> (App on the title screen, its vm). opts: the dict in options.json, if any."""
    from dbound import blackbox
    from dbound.app import App, OPTS
    vm = vm or FakeVM()
    if opts is not None:
        vm.storage.files[OPTS] = json.dumps(opts)
    blackbox.begin(vm.storage)
    app = App(vm)
    app.redraw()
    return app, vm


def tick(app, key=None, ms=50):
    """One frame, ms later, with at most one key press (Picoware shows a key for one frame)."""
    utime.NOW[0] += ms
    app.vm.button = KEY[key] if key else -1
    app.tick()
    app.vm.button = -1


def wait(app, ms, step=50):
    for _ in range(ms // step):
        tick(app, None, step)


def settle(app, limit=4000):
    """Let animations and pauses run out (not text pages: those wait for a key)."""
    while limit > 0 and (app.anim is not None or app.hold_ms):
        tick(app)
        limit -= 1
    assert limit > 0, "the animation never ended"


def press(app, *keys):
    """Press keys one after another, letting each one's animations finish."""
    for k in keys:
        tick(app, k)
        settle(app)


def leaves(app):
    """The page on screen as two-line leaves "a / b", the way the tests quote the writing. The small
    box is one leaf. A full page (App.tell) is taken apart into its paragraphs, each with its
    speaker's name back in front of it: tests/test_page.py looks at the layout itself."""
    if app.page is None:
        return []
    if app.sheet is None:
        return [" / ".join(app.page)]
    from dbound.ui import pages
    what, who, about, look = app.sheet
    out = []
    for para in "\n".join(app.page).split("\n\n"):
        para = para.replace("\n", " ")
        head = para.split(": ")[0]
        if (look or what not in ("", "FIELD NOTE")) and look != "note" and (head == para or len(head) > 18):
            para = who + ": " + para
        out += [" / ".join(p) for p in pages(para)]
    return out


def read_on(app, limit=200):
    """Press A through every queued text page; -> the leaves shown."""
    seen = []
    while app.page is not None and limit > 0:
        seen += leaves(app)
        press(app, "a")
        limit -= 1
    return seen


def new_game(starter=0):
    """-> (App walking around the first map with a starter, vm)."""
    app, vm = boot()
    app.fast = True
    from dbound.world import World
    from dbound import data
    app.w = World()
    app.w.give_starter(data.STARTERS[starter])
    app.enter_world()
    app.redraw()
    return app, vm


def log_of(vm):
    from dbound.blackbox import LOG
    return vm.storage.files.get(LOG, "")
