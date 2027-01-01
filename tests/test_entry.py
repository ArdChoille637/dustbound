"""The entry point (apps/Dustbound.py) under Picoware's load / start / stop / unload cycle.

Picoware imports the app, then forgets every module whose __file__ lies in the apps folder, and
only then calls start(); it runs the same cleanup again when the next app is opened
(picoware/system/app_loader.py cleanup_modules, picoware/applications/applications/custom.py).
A package without __init__.py has no __file__, so it survived that cleanup and a relaunch ran on
a mix of stale and fresh modules (runtime:R1). A failed start left the music playing and the
backlight dimmed (runtime:R7).

CPython cannot import dbound/app.py (utime, picoware) or dbound/blackbox.py (gc.mem_free), so
an import hook serves small stand-ins for those two. Everything else here is the real code.
"""
import contextlib, importlib.util, io, os, sys, tempfile
APPS = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "apps"))
sys.path.insert(0, APPS)

LOG = []        # what the stand-ins were asked to do, in order
FAIL = {}       # step -> exception the stand-in App raises there


def hit(step):
    LOG.append(step)
    if step in FAIL:
        raise FAIL[step]


FAKES = {
    "dbound.blackbox": '''
def begin(storage): LOG.append("begin")
def line(s): LOG.append("log " + s)
def mark(s): LOG.append("mark %s, %d of the game's modules loaded" % (s, len(ours())))
def error(where, e): LOG.append("log ERROR in %s: %s: %s" % (where, type(e).__name__, e))
''',
    "dbound.app": '''
from dbound import data, art, blackbox, savefile, notes     # the same shape as the real app.py:
from dbound.ui import pages                                  # some modules come from the package,
from dbound.world import World                               # some by their full name
class App:
    mode = "title"
    def __init__(self, vm):
        hit("App()")
        self.vm = vm
        vm.music = vm.dimmed = True             # the real one starts the title track here
    def redraw(self): hit("redraw")
    def tick(self): hit("tick")
    def free_memory(self): hit("free_memory")
    def stop(self):
        hit("stop")
        self.vm.music = self.vm.dimmed = False
''',
}


class Fakes:
    """Import hook for the two stand-ins. Every import builds a new module, as a real one does."""
    def find_spec(self, name, path=None, target=None):
        return importlib.util.spec_from_loader(name, self) if name in FAKES else None

    def create_module(self, spec):
        return None

    def exec_module(self, mod):
        mod.__file__ = os.path.join(APPS, *mod.__name__.split(".")) + ".py"    # where the real one is
        mod.LOG, mod.hit, mod.ours = LOG, hit, ours
        exec(FAKES[mod.__name__], mod.__dict__)


sys.meta_path.insert(0, Fakes())


class VM:
    storage = None
    music = dimmed = False

    def back(self):
        LOG.append("back")


def ours():
    return sorted(k for k in sys.modules if k == "dbound" or k.startswith("dbound."))


# stop()'s last log line: the heap once the game is gone, taken when none of its modules is loaded
UNLOADED = "mark unloaded, 0 of the game's modules loaded"


def fresh():
    """A clean slate for one test (done by hand: not with the code under test)."""
    for k in ours() + ["Dustbound"]:
        sys.modules.pop(k, None)
    del LOG[:]
    FAIL.clear()


def picoware_cleanup():
    """AppLoader.cleanup_modules: forget every module whose __file__ lies in the apps folder
    ("/picoware/apps/" on the device, APPS here)."""
    path_str = APPS + os.sep
    for mod_name, mod in list(sys.modules.items()):
        if hasattr(mod, "__file__") and mod.__file__:
            if path_str in mod.__file__:
                del sys.modules[mod_name]


def load_entry():
    """Picoware opening the app: load_app() imports it, then the app list's stop() runs the
    cleanup while the new view holds on to the module's start / run / stop."""
    entry = __import__("Dustbound")
    picoware_cleanup()
    return entry


def start(entry, vm):
    """entry.start(vm) -> (its result, what it printed)."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        ok = entry.start(vm)
    return ok, out.getvalue()


# ---- runtime:R1: the package must be unloadable
def test_picowares_cleanup_unloads_the_whole_package():
    fresh()
    import dbound
    from dbound import data, art, mon, battle, world, savefile, notes, ui
    assert dbound.__file__ and dbound.__file__.startswith(APPS + os.sep), \
        "apps/dbound/__init__.py is missing: the package has no __file__ for Picoware to match"
    assert "dbound" in ours() and len(ours()) >= 9
    picoware_cleanup()
    assert ours() == [], "Picoware's cleanup left these loaded: %s" % ours()
    import dbound as pkg2
    from dbound import art as art2, world as world2
    assert pkg2 is not dbound and art2 is not art and world2 is not world
    assert world2.World is not world.World


def test_importing_the_entry_loads_no_game_module():
    # Picoware cleans up between importing the entry and calling start(): a top-level
    # "from dbound import ..." in Dustbound.py would be forgotten again before start() runs,
    # and start() would then import a second copy next to it
    fresh()
    entry = __import__("Dustbound")
    assert ours() == [] and entry._app is None
    picoware_cleanup()
    assert "Dustbound" not in sys.modules       # yet Picoware's view still calls into it:
    ok, _ = start(entry, VM())
    assert ok is True and entry._app is not None
    entry.stop(VM())


def test_stop_drops_the_caches_and_unloads_the_game():
    fresh()
    entry, vm = load_entry(), VM()
    assert start(entry, vm) == (True, "")
    assert "dbound" in ours() and "dbound.app" in ours() and "dbound.art" in ours()
    art = sys.modules["dbound.art"]
    art.creature("Gilla")
    art.sprite_runs("player", "down")
    art.tile(".")
    assert art._mon_cache and art._spr_cache and art._tile_cache
    entry.run(vm)
    entry.stop(vm)
    assert LOG == ["begin", "App()", "redraw", "tick", "stop", "log exit", UNLOADED]
    assert not art._mon_cache and not art._spr_cache and not art._tile_cache
    assert ours() == [] and entry._app is None
    assert vm.music is False


def test_relaunch_runs_on_one_fresh_set_of_modules():
    fresh()
    vm = VM()
    entry = load_entry()
    assert start(entry, vm)[0] is True
    first = dict((k, sys.modules[k]) for k in ours())
    entry.stop(vm)
    picoware_cleanup()                          # the next app is opened, or the list is left
    entry2 = load_entry()                       # ...and Dustbound is chosen again
    assert entry2 is not entry
    assert start(entry2, vm)[0] is True
    assert ours() == sorted(first)
    for k in first:
        assert sys.modules[k] is not first[k], k + " is the previous launch's module"
    app = sys.modules["dbound.app"]
    assert app.art is sys.modules["dbound.art"]
    assert app.blackbox is sys.modules["dbound.blackbox"]
    assert app.savefile is sys.modules["dbound.savefile"] and app.savefile.World is app.World
    assert app.data is sys.modules["dbound.world"].data
    entry2.stop(vm)
    assert ours() == []


def test_start_does_not_trust_a_package_left_loaded():
    # belt and braces: a card without __init__.py (or an older Picoware rule) leaves the bare
    # package behind with its submodules as attributes; start() must not build on it
    fresh()
    vm = VM()
    assert start(load_entry(), vm)[0] is True   # ...and it is never stopped
    stale = dict((k, sys.modules[k]) for k in ours())
    stale["dbound.art"].creature("Gilla")
    for k in ours():
        if k != "dbound":
            del sys.modules[k]                  # what the cleanup did before __init__.py existed
    entry = __import__("Dustbound")             # the relaunch gets a new entry module
    del sys.modules["Dustbound"]
    assert start(entry, vm)[0] is True
    assert not stale["dbound.art"]._mon_cache
    for k in stale:
        assert sys.modules[k] is not stale[k], k
    assert sys.modules["dbound.app"].art is sys.modules["dbound.art"]
    entry.stop(vm)


def test_start_loads_the_package_beside_the_entry_not_one_found_earlier():
    # Picoware searches picoware/apps before picoware/apps/games, where the game lies. An install
    # from before the move leaves a dbound folder in picoware/apps, and that one is found first.
    # (MicroPython takes even an empty folder for the package: the simulator's "launch" scenario
    # covers that. CPython needs an __init__.py in it to do the same.)
    fresh()
    with tempfile.TemporaryDirectory() as older:
        os.mkdir(os.path.join(older, "dbound"))
        open(os.path.join(older, "dbound", "__init__.py"), "w").close()
        sys.path.insert(0, older)
        try:
            import dbound
            assert dbound.__file__.startswith(older)        # the search order is the device's
            fresh()
            entry, vm, order = load_entry(), VM(), list(sys.path)
            for launch in (1, 2):                           # stop() unloads the package: every start
                assert start(entry, vm) == (True, ""), launch      # imports it again
                assert sys.modules["dbound"].__file__.startswith(APPS + os.sep), launch
                assert sys.modules["dbound.world"].__file__.startswith(APPS + os.sep), launch
                assert sys.path == order, launch            # and it is Picoware's again afterwards
                entry.stop(vm)
        finally:
            sys.path.remove(older)
            fresh()


class FailOnce:
    """An import of dbound that fails the first time, as one can on the device (MemoryError)."""
    def find_spec(self, name, path=None, target=None):
        if name == "dbound":
            sys.meta_path.remove(self)
            raise MemoryError("no room to import the package")
        return None


def test_a_failed_import_of_the_package_beside_the_entry_leaves_the_search_path_as_it_was():
    # The import beside the entry is only a first try: when it fails, start() goes on as before
    # (and logs what its own imports run into), and Picoware's search path is left as it was.
    fresh()
    entry, vm, order = load_entry(), VM(), list(sys.path)
    hook = FailOnce()
    sys.meta_path.insert(0, hook)
    try:
        assert start(entry, vm) == (True, "")
        assert hook not in sys.meta_path                  # the failure did happen
        assert sys.path == order
        entry.stop(vm)
    finally:
        if hook in sys.meta_path:
            sys.meta_path.remove(hook)
        fresh()


def test_stop_is_safe_when_nothing_started():
    fresh()
    entry = load_entry()
    entry.stop(VM())
    assert LOG == [] and ours() == [] and entry._app is None


def test_stop_survives_a_failing_app_and_a_failing_cache_drop():
    fresh()
    entry, vm = load_entry(), VM()
    assert start(entry, vm)[0] is True
    FAIL["stop"] = RuntimeError("mixer gone")
    sys.modules["dbound.art"].drop_caches = lambda: 1 // 0
    entry.stop(vm)
    assert ours() == [] and entry._app is None
    FAIL.clear()
    assert start(entry, vm)[0] is True          # and the same module starts again cleanly
    entry.stop(vm)
    assert LOG[-3:] == ["stop", "log exit", UNLOADED] and ours() == []


# ---- runtime:R7: a failed start must not leave the app half running
def test_failed_first_draw_stops_the_app_logs_and_unloads():
    fresh()
    entry, vm = load_entry(), VM()
    FAIL["redraw"] = MemoryError("no room for the title")
    FAIL["free_memory"] = RuntimeError("must not be needed to log")
    ok, out = start(entry, vm)
    assert ok is False and entry._app is None
    assert out.startswith("[Dustbound] start failed: MemoryError")
    assert LOG == ["begin", "App()", "redraw", "stop", "log ERROR in start: MemoryError: no room for the title"]
    assert vm.music is False and vm.dimmed is False
    assert ours() == []
    entry.run(vm)                               # Picoware does not call it, but it must not crash
    entry.stop(vm)                              # View.start() False -> back() -> stop()
    assert LOG[5:] == ["back"] and ours() == []


def test_failed_start_survives_a_failing_stop():
    fresh()
    entry, vm = load_entry(), VM()
    FAIL["redraw"] = ValueError("bad frame")
    FAIL["stop"] = RuntimeError("mixer gone")
    ok, _ = start(entry, vm)
    assert ok is False and entry._app is None
    assert LOG == ["begin", "App()", "redraw", "stop", "log ERROR in start: ValueError: bad frame"]
    assert ours() == []


def test_failed_construction_has_nothing_to_stop():
    fresh()
    entry, vm = load_entry(), VM()
    FAIL["App()"] = MemoryError("compile")
    ok, _ = start(entry, vm)
    assert ok is False and entry._app is None
    assert LOG == ["begin", "App()", "log ERROR in start: MemoryError: compile"]
    assert ours() == []
    FAIL.clear()
    assert start(entry, vm)[0] is True          # a later try on the same module works
    entry.stop(vm)
    assert ours() == []


def test_garbage_is_collected_often_while_the_game_runs_and_as_before_afterwards():
    import gc
    was, seen = gc.threshold if hasattr(gc, "threshold") else None, [4321]
    gc.threshold = lambda *n: seen.append(n[0]) if n else seen[-1]      # as MicroPython has it
    try:
        fresh()
        entry, vm = load_entry(), VM()
        assert start(entry, vm)[0] is True and seen == [4321, 32768]
        entry.stop(vm)
        assert seen == [4321, 32768, 4321]                  # Picoware's own setting is back
        entry.stop(vm)
        assert seen == [4321, 32768, 4321]
        FAIL["redraw"] = MemoryError("no room")
        assert start(entry, vm)[0] is False and seen[3:] == [32768, 4321]
    finally:
        FAIL.clear()
        if was:
            gc.threshold = was
        else:
            del gc.threshold


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); n += 1
    print(n, "entry tests passed")
