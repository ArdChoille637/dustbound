"""LINK in the START menu (dbound/link.py) run headless against a real pocket server: finding it,
picking critters, whole matches, a lost connection, and that nothing of it reaches the solo game.
Game and server share one thread and one clock: every frame of the game is a step of the server."""
import gc, json, os, socket, sys, time, types, weakref
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "stubs"))
sys.path.insert(0, os.path.join(HERE, "..", "server"))
from harness import KEY, FakeVM, boot, new_game, press, tick, settle, read_on, log_of
import utime
import dustlink
from dbound import data, savefile
from dbound.app import BATT_MS, OPTS
from dbound.menus import START_ITEMS
from dbound.mon import Mon
from picoware.system import buttons, settings


class Lcg:
    def __init__(self, s=1): self.s = s
    def __call__(self, n):
        self.s = (self.s * 1103515245 + 12345) & 0x7FFFFFFF
        return (self.s >> 8) % n


# ---- the WiFi as Picoware shows it, and a server on this machine
class Wlan:
    def __init__(self, gate, up):
        self.gate, self.up, self.joined, self.on = gate, up, [], False
        self.takes = True               # connect() works out

    def ifconfig(self):
        return ("127.0.0.1", "255.0.0.0", self.gate if self.up else "0.0.0.0", "0.0.0.0")

    def active(self, on=None):
        self.on = self.on if on is None else on
        return self.on

    def connect(self, ssid, password):
        self.joined.append((ssid, password))
        self.up = self.takes


class Wifi:
    def __init__(self, gate, up=True):
        self.wlan = Wlan(gate, up)

    def is_connected(self):
        return self.wlan.up


PORT = [47701]


class Server(dustlink.Server):
    def step(self, ms=20):
        super().step(ms)
        if sys.platform == "darwin":
            time.sleep(.004)            # (a Mac's firewall takes some 10 ms to hand over a connection)


def serve(level=20, seed=5):
    while True:
        PORT[0] += 1
        try:
            return Server(dustlink.Hub(level, Lcg(seed), lambda: utime.NOW[0] // 1000), (PORT[0],), "none")
        except OSError:
            assert PORT[0] < 47900


def here(srv):
    return "127.0.0.1:%d" % srv.ports[0]


def nobody(held=[]):
    """An address where nothing listens, and nothing else can: this keeps the port."""
    held.append(socket.socket())
    held[-1].bind(("127.0.0.1", 0))
    return "127.0.0.1:%d" % held[-1].getsockname()[1]


def linked(srv, opts=None, party=("Gilla", "Tinker", "Hornback", "Yipper"), wifi=None):
    """-> (app with LINK open, its vm): a game of its own, on a WiFi whose gateway is the server."""
    app, vm = new_game()
    app.w.party[:] = [Mon(sp, 7 + i, app.w.rnd) for i, sp in enumerate(party)]
    vm.wifi = wifi or Wifi(here(srv))
    if opts is not None:
        app.opts["link"] = opts
    open_link(app)
    return app, vm


def open_link(app):
    if app.mode != "start":
        press(app, "start")
    app.sel["start"] = START_ITEMS.index("LINK")
    press(app, "a")


def go(app, srv, until, what="", limit=600, key=None):
    """Frames of 50 ms for the game and steps for the server until until() holds."""
    for _ in range(limit):
        if until():
            return
        tick(app, key)
        assert all(len(s) <= 24 for s in lk(app).note), lk(app).note        # what fits in the text box
        if srv:
            srv.step(0)
    raise AssertionError("never happened: %s (on screen: %s)" % (what, app.vm.draw.shown))


def shows(app, *words):
    """Is each of these on the frame that was last shown, as a part of one of its strings?"""
    return all(any(w in s for s in app.vm.draw.shown) for w in words)


def lk(app):
    """The Link object: the app holds it only by the methods that stand in for its own."""
    return app.d_link.__self__


def row(app, name):
    """Move LINK's cursor to the row that starts with name."""
    for _ in range(12):
        if lk(app).rows()[lk(app).sel][0].startswith(name):
            return
        press(app, "down")
    raise AssertionError("no row " + name)


# ---- opening and closing
def test_link_is_in_the_start_menu_and_leaves_nothing_behind():
    app, vm = new_game()
    vm.wifi = Wifi(nobody())
    assert START_ITEMS.index("LINK") == START_ITEMS.index("QUIT") - 1
    assert "dbound.link" not in sys.modules             # it costs nothing until it is opened
    before = sorted(vars(app))
    open_link(app)
    assert app.mode == "link" and "dbound.link" in sys.modules and shows(app, "LINK")
    assert " link | free " in log_of(vm)                # the heap with LINK in it
    press(app, "b")
    assert app.mode == "start" and shows(app, "QUIT")
    assert sorted(vars(app)) == before
    assert "dbound.link" not in sys.modules and not hasattr(sys.modules["dbound"], "link")
    open_link(app)                                      # ... and opens again
    assert app.mode == "link"
    press(app, "b")


def test_picoware_keeps_the_wifi_on_while_link_is_open_and_only_then():
    srv = serve()
    app, vm, rival = match(srv)                 # (Picoware turns it off after 30 s without a key)
    assert vm.low_power_mode_allowed is False
    app.stop()                                  # the Home key in the middle of a match
    assert vm.low_power_mode_allowed is True
    srv.close()
    app, vm = linked(None, wifi=Wifi(nobody()))
    assert vm.low_power_mode_allowed is False
    press(app, "b")
    assert app.mode == "start" and vm.low_power_mode_allowed is True


def test_a_picoware_without_that_switch_links_all_the_same():
    app, vm = new_game()

    class Old(type(vm)):
        def __setattr__(self, k, v):
            if k == "low_power_mode_allowed":
                raise AttributeError(k)
            object.__setattr__(self, k, v)
    vm.__class__ = Old
    vm.wifi = Wifi(nobody())
    open_link(app)
    assert app.mode == "link"
    press(app, "b")
    assert app.mode == "start"
    app.stop()


def test_closing_link_gives_its_memory_back():
    srv = serve()
    app, vm, rival = match(srv)
    orders(app, srv, rival)
    press(app, "right", "down", "a")                    # RUN: a question that leads back into LINK
    assert shows(app, "Give up this match?")
    press(app, "a")
    link, module = weakref.ref(lk(app)), weakref.ref(sys.modules["dbound.link"])

    class Strict(type(app)):
        def __delattr__(self, k):
            # MicroPython leaves the value of a deleted attribute in memory (py/objtype.c), and with
            # it everything that hangs on it: nothing may be deleted before it is emptied
            assert getattr(self, k) is None, k
            object.__delattr__(self, k)
    app.__class__ = Strict
    press(app, "b")
    gc.collect()
    assert app.mode == "start" and link() is None and module() is None
    srv.close()


def test_without_a_critter_there_is_nothing_to_link():
    app, vm = new_game()
    app.w.party[:] = []
    vm.wifi = Wifi(nobody())
    open_link(app)
    assert read_on(app) == ["You need a critter for / that."] and app.mode == "start"
    assert "dbound.link" not in sys.modules


def test_a_full_memory_costs_a_message_not_the_game():
    app, vm = new_game()

    def full(app):
        raise MemoryError("simulated")
    sys.modules["dbound.link"] = types.SimpleNamespace(Link=full)
    try:
        open_link(app)
    finally:
        del sys.modules["dbound.link"]
    assert read_on(app) == ["Not enough memory. Save, / then switch off and on."] and app.mode == "start"
    assert "ERROR in link: MemoryError: simulated" in log_of(vm)


def test_a_picocalc_without_wifi_says_so():
    for w in (None, Wifi(nobody())):
        app, vm = new_game()
        if w:
            w.wlan = None                               # Picoware's object without a WiFi chip behind it
        vm.wifi = w
        open_link(app)
        tick(app)
        assert app.mode == "link" and shows(app, "No WiFi in this device."), vm.draw.shown
        press(app, "b")
        assert app.mode == "start"
    app, vm = new_game()                                # an older Picoware without the attribute
    open_link(app)
    tick(app)
    assert shows(app, "No WiFi in this device.")
    press(app, "b")


def test_a_picocalc_whose_firmware_knows_no_network_says_so_too():
    app, vm = new_game()                                # (MicroPython for a Pico without WiFi has no socket module)
    was = sys.modules["socket"]
    sys.modules["socket"] = None
    try:
        open_link(app)
    finally:
        sys.modules["socket"] = was
    assert read_on(app) == ["No WiFi in this device."] and app.mode == "start"
    assert "dbound.link" not in sys.modules


# ---- the WiFi and the server
def test_it_joins_the_wifi_that_picoware_knows():
    srv = serve()
    settings.Settings.wifi_settings = {"ssid": "Mo's Phone", "password": "tumbleweed"}
    try:
        w = Wifi(here(srv), up=False)
        w.wlan.takes = False                            # the phone's hotspot is still off
        app, vm = linked(srv, wifi=w)
        go(app, srv, lambda: w.wlan.joined, "a try to join")
        assert w.wlan.on and w.wlan.joined == [("Mo's Phone", "tumbleweed")]
        assert shows(app, "Joining the WiFi", "Mo's Phone")
        go(app, srv, lambda: len(w.wlan.joined) > 1, "another try")
        assert len(w.wlan.joined) == 2                  # not one in every frame
        w.wlan.up = True
        go(app, srv, lambda: shows(app, "Nobody is waiting yet."), "the server")
        assert log_of(vm).count("joins the WiFi") == 1 and not any(w in log_of(vm) for w in ("tumbleweed", "Mo's"))
        press(app, "b")
        settings.Settings.wifi_settings = {"ssid": "", "password": ""}
        app, vm = linked(srv, wifi=Wifi(here(srv), up=False))
        go(app, srv, lambda: shows(app, "Picoware"), "advice")
        assert shows(app, "No WiFi yet. Set it up", "in Picoware's WiFi app.") and app.vm.wifi.wlan.joined == []
    finally:
        del settings.Settings.wifi_settings
        srv.close()


def test_a_picoware_without_wifi_settings_gets_the_same_advice():
    app, vm = linked(None, wifi=Wifi(nobody(), up=False))       # (the stand-in for Settings has none)
    go(app, None, lambda: shows(app, "No WiFi yet. Set it up"), "advice")


def test_the_log_tells_once_what_went_wrong():
    srv = serve()
    srv.hub.answer = lambda q: 5
    app, vm = linked(srv, {"host": nobody()}, wifi=Wifi(here(srv)))
    for _ in range(400):
        tick(app)
        srv.step(0)
    lines = [ln for ln in log_of(vm).split("\n") if " link 127" in ln]
    assert len(lines) == 2 and here(srv) in lines[0] and app.opts["link"]["host"] in lines[1], lines
    assert "Traceback" not in log_of(vm)
    srv.hub.answer = lambda q: {"game": "dustbound"}    # one of ours, but broken
    for _ in range(600):
        tick(app)
        srv.step(0)
    assert log_of(vm).count("ERROR in link") == 1 and app.mode == "link"
    srv.close()


def test_game_and_server_mean_the_same_line():
    linked(None, wifi=Wifi(nobody()))
    link = sys.modules["dbound.link"]
    assert (link.LINK, link.PORT) == (dustlink.LINK, dustlink.PORT)


def test_the_wifis_gateway_is_asked_first():
    srv = serve()                                       # a phone with a hotspot or a board is its own gateway
    app, vm = linked(srv)
    assert shows(app, "Looking for a server...")
    go(app, srv, lambda: shows(app, "Nobody is waiting yet."), "the server")
    assert shows(app, "Everyone fights at L20.", here(srv))
    for _ in range(200):
        tick(app)
        srv.step(0)
    assert log_of(vm).count("link %s: found %s L20" % (here(srv), data.VERSION)) == 1
    srv.hub.answer({"op": "join", "name": "FLINT", "team": [{"s": "Yipper", "l": 9}]})
    go(app, srv, lambda: shows(app, "Someone is waiting!"), "the other player")
    srv.close()


def test_without_an_answer_there_the_last_address_is_tried():
    srv = serve(level=0)
    app, vm = linked(srv, {"host": here(srv)}, wifi=Wifi(nobody()))
    go(app, srv, lambda: shows(app, "Nobody is waiting yet."), "the server")
    assert shows(app, "Everyone at their own L.", here(srv))
    srv.close()
    go(app, None, lambda: shows(app, "No server answers."), "the loss of it")    # it was switched off
    again = Server(srv.hub, srv.ports, "none")
    go(app, again, lambda: shows(app, "Nobody is waiting yet."), "the server again")
    again.close()


def digits(app, text):
    for ch in text:
        app.vm.button = {".": buttons.BUTTON_PERIOD, ":": buttons.BUTTON_COLON}.get(ch) or buttons.BUTTON_0 + int(ch)
        utime.NOW[0] += 50
        app.tick()
        app.vm.button = -1


def test_an_address_is_typed_and_kept():
    srv = serve()
    app, vm = linked(srv, wifi=Wifi(nobody()))
    go(app, None, lambda: shows(app, "No server answers."), "no server")
    row(app, "SERVER")
    press(app, "a")
    assert shows(app, "Type its address and", "press Enter.")
    digits(app, "127.0.0.")
    press(app, "b")                                     # Backspace takes one back
    digits(app, ".1:%d" % srv.ports[0])
    assert shows(app, here(srv) + "_")
    press(app, "a")
    go(app, srv, lambda: shows(app, "Nobody is waiting yet."), "the server")
    press(app, "b")
    assert json.loads(vm.storage.files[OPTS])["link"]["host"] == here(srv)
    again, vm2 = boot(FakeVM(), json.loads(vm.storage.files[OPTS]))
    assert again.opts["link"]["host"] == here(srv)
    srv.close()


def test_what_is_no_address_is_not_taken():
    # it would count as a name, and the game would stand still while a name server is asked for it
    app, vm = linked(None, {"host": "10.0.0.7"}, wifi=Wifi(nobody()))
    row(app, "SERVER")
    press(app, "a")
    for bad in ("192.168.1.256", "192.168.1", "1.2.3.4.5", "1..2.3", "10.0.0.8:", "10.0.0.8:70000", "10.0.0.8:0", "8"):
        digits(app, bad)
        press(app, "a")
        assert shows(app, bad + "_", "That is no address.") and lk(app).home == "10.0.0.7", bad
        for _ in range(100):
            tick(app)                                   # the words stay until something is typed
        assert shows(app, "That is no address."), bad
        press(app, *["b"] * len(bad))
        assert shows(app, "Type its address and"), bad
    digits(app, "10.0.0.8:5000")
    press(app, "a")
    assert lk(app).typed is None and lk(app).home == "10.0.0.8:5000"
    press(app, "b")
    app, vm = linked(None, {"host": "fritz.box"}, wifi=Wifi(nobody()))      # (written into options.json by hand)
    assert lk(app).home == "" and lk(app).online(utime.NOW[0])
    press(app, "b")


def test_typing_can_be_called_off():
    app, vm = linked(None, {"host": "10.0.0.7"}, wifi=Wifi(nobody()))
    row(app, "SERVER")
    press(app, "a")
    digits(app, "19")
    press(app, "b", "b", "b")                           # both digits, then out of it
    assert app.mode == "link" and shows(app, "10.0.0.7") and not shows(app, "Type its address")
    press(app, "a", "a")                                # nothing typed: nothing changed
    assert shows(app, "10.0.0.7")
    digits(app, "5")                                    # a digit means something only while typing
    assert shows(app, "10.0.0.7")
    press(app, "b")
    assert app.mode == "start"


def test_the_options_screen_keeps_what_link_saved():
    app, vm = linked(None, {"host": "10.0.0.7", "name": "SAGE"}, wifi=Wifi(nobody()))
    press(app, "b")
    app.sel["start"] = START_ITEMS.index("OPTIONS")
    press(app, "a", "a", "b")                           # music off
    o = json.loads(vm.storage.files[OPTS])
    assert o["music"] is False and o["link"]["host"] == "10.0.0.7" and o["link"]["name"] == "SAGE"
    for bad in ('"x"', "[1]", '{"link": 5}', '{"link": {"host": 5, "name": [], "vs": 3}}'):
        vm = FakeVM()                                   # an options file edited by hand costs nothing
        vm.storage.files[OPTS] = bad
        app, vm = boot(vm)
        vm.wifi = Wifi(nobody())
        from dbound.world import World
        app.w = World()
        app.w.give_starter("Gilla")
        app.enter_world()
        open_link(app)
        for _ in range(100):
            tick(app)
        assert app.mode == "link", bad
        press(app, "b")


def test_a_server_of_another_release_is_not_used():
    srv = serve()
    real = data.VERSION
    try:
        app, vm = linked(srv)
        data.VERSION = "v1.2.0-alpha.3"                 # what the server says (it shares the table here)
        srv.step(0)
        greeting = srv.hub.answer
        srv.hub.answer = lambda q: dict(greeting(q), v="v9.9.0-alpha.1") if q["op"] == "hi" else greeting(q)
        data.VERSION = real
        go(app, srv, lambda: shows(app, "v9.9.0"), "the difference")
        assert shows(app, "The server has v9.9.0,", "this game %s." % real.split("-")[0])
        row(app, "FIGHT")
        press(app, "a")
        assert app.mode == "link" and srv.hub.matches == []
        srv.hub.answer = lambda q: dict(greeting(q), link=2)        # the lines would mean something else
        go(app, srv, lambda: shows(app, "The server has %s," % real.split("-")[0]), "the difference")
        srv.hub.answer = lambda q: {"hello": "I am a printer"}
        go(app, srv, lambda: shows(app, "No server answers."), "a stranger's answer")
        srv.hub.answer = greeting
        go(app, srv, lambda: shows(app, "Nobody is waiting yet."), "the server")
    finally:
        data.VERSION = real
        srv.close()


# ---- before a match
def found(srv, opts=None, party=("Gilla", "Tinker", "Hornback", "Yipper")):
    """LINK open, the server found."""
    app, vm = linked(srv, opts, party)
    go(app, srv, lambda: shows(app, "Nobody is waiting yet."), "the server")
    return app, vm


def test_three_critters_at_the_most_go_along_in_the_order_they_were_picked():
    srv = serve(level=0)                                # (critters as they are)
    app, vm = found(srv)
    assert shows(app, "1 Gilla", "2 Tinker", "3 Hornback", "- Yipper")
    row(app, "- Yipper")
    press(app, "a")
    assert shows(app, "- Yipper", "Three critters at the")          # no room: said, not swapped
    row(app, "1 Gilla")
    press(app, "a")
    assert shows(app, "- Gilla", "1 Tinker", "2 Hornback", "- Yipper")
    row(app, "- Yipper")
    press(app, "a")
    row(app, "2 Hornback")
    press(app, "a")
    assert shows(app, "- Gilla", "1 Tinker", "- Hornback", "2 Yipper")
    app.w.party[3].moves = ["Snarl", "Claw"]
    row(app, "FIGHT")
    press(app, "a")
    go(app, srv, lambda: srv.hub.matches, "the seat")
    team = srv.hub.matches[0].teams[0]
    assert [m.species for m in team] == ["Tinker", "Yipper"] and team[1].moves == ["Snarl", "Claw"]
    assert [(m.level, m.dvs) for m in team] == [(m.level, m.dvs) for m in (app.w.party[1], app.w.party[3])]
    srv.close()


def test_a_bosss_own_critter_stays_at_home_when_everyone_fights_at_one_level():
    srv = serve()
    app, vm = found(srv, party=("Clawmaw", "Gilla", "Tinker", "Yipper"))
    assert shows(app, "- Clawmaw", "1 Gilla", "2 Tinker", "- Yipper")
    row(app, "- Clawmaw")
    press(app, "a")
    assert shows(app, "- Clawmaw", "Clawmaw is too strong", "for a fair match.")
    assert max(len(sp) for sp in data.DEX) + len(" is too strong") <= 24
    press(app, "b", "b", "b")
    srv.close()
    srv = serve(level=0)
    app, vm = found(srv, party=("Clawmaw", "Gilla"))
    assert shows(app, "1 Clawmaw", "2 Gilla")
    srv.close()


def test_nobody_goes_in_without_a_critter():
    srv = serve()
    app, vm = found(srv, party=("Gilla",))
    row(app, "1 Gilla")
    press(app, "a")
    row(app, "FIGHT")
    press(app, "a")
    assert shows(app, "Pick a critter first.")
    go(app, srv, lambda: shows(app, "Nobody is waiting yet."), "the usual words again")
    assert srv.hub.matches == []
    srv.close()


def test_each_row_says_what_its_keys_do():
    srv = serve()
    app, vm = found(srv)
    for name, hint in (("NAME", "Left/Right: change"), ("1 Gilla", "A: in or out"), ("- Yipper", "A: in or out"),
                       ("FIGHT", "A: find a rival"), ("PRACTICE", "A: against the server"),
                       ("SERVER", "A: type its address")):
        row(app, name)
        assert shows(app, hint + "   B: close"), (name, vm.draw.shown)
    press(app, "a")
    assert shows(app, "B: take one back") and not shows(app, "B: close")
    srv.close()


def test_a_name_from_the_servers_list():
    srv = serve()
    app, vm = found(srv)
    first = app.d_link.__self__.name                    # one is given out, and it is not always the same
    assert first in dustlink.NAMES
    press(app, "right")
    i = dustlink.NAMES.index(first)
    assert shows(app, dustlink.NAMES[(i + 1) % 16])
    press(app, "left", "left")
    name = dustlink.NAMES[(i - 1) % 16]
    assert shows(app, name)
    press(app, "b")
    assert json.loads(vm.storage.files[OPTS])["link"]["name"] == name
    writes = vm.storage.files.pop(OPTS)
    open_link(app)
    assert shows(app, name)
    press(app, "b")
    assert OPTS not in vm.storage.files                 # nothing new: nothing written
    app.opts["link"] = {"name": "MICHAEL"}              # not one of the list (a file edited by hand)
    open_link(app)
    go(app, srv, lambda: lk(app).name in dustlink.NAMES, "a name of the list")
    srv.close()


def test_waiting_for_the_other_player_and_giving_up_on_it():
    srv = serve()
    app, vm = found(srv)
    row(app, "FIGHT")
    press(app, "a")
    go(app, srv, lambda: shows(app, "Waiting for another"), "the queue")
    assert shows(app, "player.", "B: stop waiting") and srv.hub.answer({"op": "hi"})["wait"] == 1
    for _ in range(20 * dustlink.GHOST):                # it keeps its place for as long as it waits
        tick(app)
        srv.step(0)
    assert srv.hub.answer({"op": "hi"})["wait"] == 1
    press(app, "down", "a", "left")                     # the rows are not for now
    assert shows(app, "Waiting for another") and len(srv.hub.matches) == 1
    press(app, "b")
    assert app.mode == "link"
    go(app, srv, lambda: srv.hub.matches == [], "the free seat")
    go(app, srv, lambda: shows(app, "Nobody is waiting yet."), "the usual words again")
    srv.close()


def test_giving_up_before_the_server_has_answered_leaves_no_seat_behind():
    srv = serve()
    app, vm = found(srv)
    row(app, "FIGHT")
    press(app, "a")
    for _ in range(3):
        tick(app)                                       # the question is on its way ...
    press(app, "b")
    go(app, srv, lambda: shows(app, "Nobody is waiting yet."), "the usual words again", limit=60)
    assert srv.hub.matches == []                        # ... and what it got is given back
    srv.close()


def test_the_wait_goes_on_when_the_server_was_away():
    srv = serve()
    app, vm = found(srv)
    row(app, "FIGHT")
    press(app, "a")
    go(app, None, lambda: shows(app, "The server is silent."), "a word about it")     # (nobody steps the server)
    go(app, srv, lambda: shows(app, "Waiting for another"), "the queue")
    assert len(srv.hub.matches) == 1                    # however often it had to ask
    go(app, None, lambda: shows(app, "The server is silent."), "a word about it")
    utime.NOW[0] += 1000 * dustlink.GHOST               # the server forgot the seat: it takes a new one
    go(app, srv, lambda: shows(app, "Waiting for another"), "the queue")
    assert srv.hub.answer({"op": "hi"})["wait"] == 1
    press(app, "b")
    srv.close()


def test_critters_that_the_server_does_not_take():
    srv = serve()
    app, vm = found(srv)
    real = srv.hub.answer
    srv.hub.answer = lambda q: {"err": "team"} if q["op"] == "join" else real(q)
    row(app, "FIGHT")
    press(app, "a")
    go(app, srv, lambda: shows(app, "refuses"), "the refusal")
    press(app, "up")                                    # and the rows are free again
    assert app.mode == "link" and lk(app).id is None
    srv.close()


def test_a_full_server_is_said():
    srv = serve()
    app, vm = found(srv)
    yip = [{"s": "Yipper", "l": 9}]
    for _ in range(2 * dustlink.MATCHES):
        assert "id" in srv.hub.answer({"op": "join", "name": "FLINT", "team": yip})
    row(app, "FIGHT")
    press(app, "a")
    go(app, srv, lambda: shows(app, "This server is full."), "the full house")
    assert app.mode == "link"
    press(app, "b")
    assert app.mode == "start"
    srv.close()


# ---- a match
class Rival:
    """The player on some other device: asks the server directly, and picks the first move it can."""
    def __init__(self, srv, *mons, name="FLINT", **more):
        self.hub, self.r = srv.hub, {}
        self.say("join", name=name, team=[{"s": sp, "l": 20, "m": mv} for sp, mv in mons], **more)
        self.id = self.r["id"]

    def say(self, op, **q):
        self.r = self.hub.answer(dict(q, op=op, id=getattr(self, "id", ""), n=self.r.get("n", 0)))

    def turn(self):
        self.say("poll")
        ask = self.r.get("ask")
        if ask == "act":
            pp = self.r["me"][2]
            self.say("act", t=self.r["t"], a=["m", next((i for i, n in enumerate(pp) if n), 0), 0])
        elif ask == "swap":
            self.say("act", t=self.r["t"], a=["s", next(i for i, h in enumerate(self.r["me"][1]) if h)])


def match(srv, *mons, **more):
    """-> (app in a match, its vm, the rival)."""
    app, vm = found(srv, **more)
    rival = Rival(srv, *(mons or (("Rattler", []), ("Plodshell", []))))
    row(app, "FIGHT")
    press(app, "a")
    go(app, srv, lambda: app.mode == "battle", "the match")
    return app, vm, rival


def orders(app, srv, rival=None, limit=900):
    """Turn every page until the game asks for orders again (or the match is over)."""
    pages = []
    for _ in range(limit):
        if app.mode == "battle" and app.bstate == "menu" and app.page is None and not app.q or app.mode == "yesno":
            return pages
        if app.page is not None and (not pages or pages[-1] != app.page):
            pages.append(app.page)
        if app.mode == "party" and app.page is None:                    # a critter is down: the next one
            p = app.w.party
            tick(app, "down" if p[app.psel].fainted or app.psel == app.bt.p.active else "a")
        else:
            tick(app, "a" if app.page is not None else None)
        if rival:
            rival.turn()
        srv.step(0)
    raise AssertionError("no orders: %s" % app.vm.draw.shown)


def solo(app):
    """The solo game as a save would hold it, without the clock."""
    d = app.w.to_dict()
    return json.dumps({k: v for k, v in d.items() if k != "t"}, sort_keys=True)


def test_a_whole_match_and_the_solo_game_stays_as_it_was():
    srv = serve()
    app, vm = found(srv)
    app.w.party[0].hp = 3                               # hurt, poisoned: the server's copy is well
    app.w.party[0].status = "poison"
    before, world, party = solo(app), app.w, list(app.w.party)
    rival = Rival(srv, ("Rattler", []), ("Plodshell", []))
    row(app, "FIGHT")
    press(app, "a")
    go(app, srv, lambda: app.mode == "battle", "the match")
    assert app.page == ["FLINT squares up!"] and "battle" in vm.audio.played
    said = orders(app, srv, rival)
    me = lk(app).name
    assert ["%s sends out Gilla!" % me] in [[" ".join(p)] for p in said]
    assert app.dmon[0].species == "Gilla" and app.dmon[1].species == "Rattler" and app.dmon[0].level == 20
    assert app.disp[0] == app.dmax[0] == app.dmon[0].maxhp > party[0].maxhp
    for _ in range(80):
        if app.mode == "yesno":
            break
        press(app, "a", "a")                            # FIGHT, the first move
        said += orders(app, srv, rival)
    r = rival.r
    assert r["ask"] == "over" and shows(app, "Fight again?")
    won = r["win"] == 0
    assert ["%s wins!" % (me if won else "FLINT")] in said, said[-6:]
    assert shows(app, "You %d, FLINT %d." % (won, not won))
    press(app, "down", "a")                             # NO
    assert app.mode == "link" and app.w is world and app.bt is None
    assert app.w.party == party and solo(app) == before
    kept = json.loads(vm.storage.files[OPTS])["link"]
    assert kept["vs"] == {"FLINT": [int(won), int(not won)]}
    assert vm.audio.played[-1] == "town" and "ERROR" not in log_of(vm)
    go(app, srv, lambda: shows(app, "Nobody is waiting yet."), "the server")
    press(app, "b", "b")
    assert app.mode == "world" and app.k_battle.__func__ is type(app).k_battle
    srv.close()


def test_waiting_for_the_others_choice():
    srv = serve()
    app, vm, rival = match(srv)
    orders(app, srv)
    press(app, "a", "a")
    assert app.bstate == "events" and "Waiting" not in str(vm.draw.shown)       # not a flash of it in every turn
    go(app, srv, lambda: shows(app, "Waiting for FLINT..."), "the wait")
    press(app, "a", "up", "right")
    assert shows(app, "Waiting for FLINT...") and app.bsel == 0
    go(app, srv, lambda: shows(app, "FLINT is silent", "for 1"), "a word on the silence")
    rival.turn()
    said = orders(app, srv, rival)
    assert any("used" in " ".join(p) for p in said) and lk(app).r["t"] == 1
    srv.close()


def test_the_battle_menu_in_a_match():
    srv = serve()
    app, vm, rival = match(srv)
    orders(app, srv, rival)
    press(app, "down", "a")                             # BAG
    assert app.page == ["No bags in a link", "battle."]
    press(app, "a")
    assert app.mode == "battle" and app.bstate == "menu"
    press(app, "right", "a")                            # RUN
    assert app.mode == "yesno" and shows(app, "Give up this match?")
    press(app, "down", "a")                             # NO
    assert app.mode == "battle" and app.bstate == "menu"
    press(app, "a", "a")                                # YES
    assert app.mode == "link"
    go(app, srv, lambda: rival.turn() or rival.r["ask"] == "over", "the end over there")
    assert rival.r["win"] == 1 and app.opts["link"]["vs"] == {"FLINT": [0, 1]}
    srv.close()


def test_giving_up_on_somebody_who_does_not_choose():
    srv = serve()
    app, vm, rival = match(srv)
    orders(app, srv)
    press(app, "a", "a")
    go(app, srv, lambda: shows(app, "Waiting for FLINT..."), "the wait")
    press(app, "b")
    assert shows(app, "Give up this match?")
    press(app, "b")                                     # no
    assert app.mode == "battle" and shows(app, "Waiting for FLINT...")
    press(app, "b", "a")
    assert app.mode == "link"
    go(app, srv, lambda: srv.hub.matches[0].left[1], "the goodbye")
    srv.close()


def test_giving_up_while_the_choice_is_still_on_its_way():
    for anew in (False, True):                          # ... to a server that was started anew, too
        srv = serve()
        app, vm, rival = match(srv)
        orders(app, srv, rival)
        press(app, "a", "a")                            # a move, but nothing gets through just now
        press(app, "b")
        assert shows(app, "Give up this match?")
        press(app, "a")
        assert app.mode == "link" and app.bt is None
        if anew:
            srv.hub.matches[:] = []
        for _ in range(100):
            if not anew:
                rival.turn()
            tick(app)
            srv.step(0)
            assert app.mode == "link" and app.bt is None and app.page is None and lk(app).id is None, anew
        assert shows(app, "Nobody is waiting yet.") and app.opts["link"]["vs"] == {"FLINT": [0, 1]}
        assert anew or (rival.r["ask"], rival.r["win"]) == ("over", 1)
        press(app, "b")
        assert app.mode == "start"
        srv.close()


def test_the_end_of_the_match_closes_what_is_open_and_other_news_waits():
    for key, what in (("b", "Give up this match?"), (None, "CRIT")):
        srv = serve()
        app, vm, rival = match(srv)
        orders(app, srv)
        if key:
            press(app, "a", "a")
            go(app, srv, lambda: shows(app, "Waiting for FLINT..."), "the wait")
            press(app, "b")
            rival.turn()                                # the turn is played, but the question comes first
            for _ in range(60):
                tick(app)
                srv.step(0)
            assert app.mode == "yesno" and shows(app, what)
        else:
            press(app, "right", "a")
            assert app.mode == "party"
        rival.say("leave")                              # (what was asked no longer matters, and YES is no loss now)
        go(app, srv, lambda: app.mode == "battle" and app.page, "the news")
        said = orders(app, srv)
        assert ["FLINT left the match."] in said and shows(app, "You 1, FLINT 0."), said
        press(app, "down", "a")
        assert app.mode == "link" and app.yn is None
        srv.close()


def test_a_low_battery_saves_the_solo_game_from_link_as_well():
    for playing in (False, True):
        srv = serve()
        app, vm, rival = match(srv)
        orders(app, srv, rival)
        if not playing:
            press(app, "down", "right", "a", "a")       # RUN, YES
            assert app.mode == "link"
        lk(app).w.caps = 777
        vm.battery.percentage = 5
        assert savefile.SAVE not in vm.storage.files
        for _ in range(BATT_MS // 50 + 5):
            tick(app)
            srv.step(0)
        assert json.loads(vm.storage.files[savefile.SAVE])["caps"] == 777, playing
        assert app.low_saved and app.w is (app.w if playing else lk(app).w)
        if playing:
            assert app.mode == "battle" and app.bstate == "menu" and app.page is None and app.w is not lk(app).w
            press(app, "down", "right", "a", "a")
        go(app, srv, lambda: shows(app, "Battery low! Your game", "was saved automatically."), "word of it")
        go(app, srv, lambda: shows(app, "Nobody is waiting yet."), "the usual words again")
        assert log_of(vm).count(" saved") == 1
        vm.battery.percentage = 80
        srv.close()


def test_the_other_critters_and_switching():
    srv = serve()
    app, vm, rival = match(srv)
    orders(app, srv, rival)
    solo_party = lk(app).w.party
    press(app, "right", "a")                            # CRIT
    assert app.mode == "party" and shows(app, "Gilla", "Tinker", "Hornback") and not shows(app, "Yipper")
    assert shows(app, ":L20")
    press(app, "a")
    assert app.page == ["Gilla is already", "out there!"]
    press(app, "a", "down", "a")
    go(app, srv, lambda: rival.turn() or app.page is not None, "the turn")
    said = orders(app, srv, rival)
    assert app.dmon[0].species == "Tinker" == app.bt.p.mon.species
    assert [m.species for m in solo_party] == ["Gilla", "Tinker", "Hornback", "Yipper"]
    assert any("Gilla, fall back!" in " ".join(p) for p in said)
    assert app.disp[0] == app.bt.p.mon.hp and srv.hub.matches[0].duel.side(1).active == 1
    srv.close()


def test_everyone_can_aim_in_a_match():
    srv = serve()
    app, vm, rival = match(srv)
    orders(app, srv, rival)
    assert "aim" not in lk(app).w.flags
    press(app, "a")
    moves = app.bt.p.mon.moves
    i = next(i for i, m in enumerate(moves) if data.MOVES[m][1] and data.MOVES[m][4] != "high_crit")
    press(app, *["down"] * i)
    press(app, "right", "right")
    assert shows(app, "<LEGS>")
    acts = []
    real = srv.hub.act
    srv.hub.act = lambda m, s, t, a: acts.append((s, t, a)) or real(m, s, t, a)
    press(app, "a")
    go(app, srv, lambda: acts, "the choice")
    assert acts[0] == (1, 0, ["m", i, 2]) and "aim" not in lk(app).w.stats
    srv.close()


def test_a_move_without_ap_is_refused_here():
    srv = serve()
    app, vm, rival = match(srv)
    orders(app, srv, rival)
    app.bt.p.mon.pp[0] = 0
    press(app, "a", "a")
    assert app.page == ["No AP left for that", "move!"]
    press(app, "a")
    assert app.bstate == "menu" and lk(app).ask == "act"
    srv.close()


def test_practice_needs_nobody_and_is_not_counted():
    srv = serve()
    app, vm = found(srv)
    row(app, "PRACTICE")
    press(app, "a")
    go(app, srv, lambda: app.mode == "battle", "the match")
    assert app.page == ["SPAR-9 squares up!"]
    orders(app, srv)
    for _ in range(80):
        if app.mode == "yesno":
            break
        press(app, "a", "a")
        orders(app, srv)
    assert shows(app, "Fight again?") and (shows(app, "You win!") or shows(app, "You lose."))
    press(app, "a")                                     # YES: the same kind of match again
    go(app, srv, lambda: app.mode == "battle", "another match")
    assert app.page == ["SPAR-9 squares up!"] and lk(app).tally == {}
    srv.close()


def test_fighting_the_same_rival_again():
    srv = serve()
    app, vm, rival = match(srv, ("Glowrat", ["Claw"]))
    srv.hub.matches[0].duel.p.mon.hp = 1                # (the rival's: they sat down first)
    orders(app, srv, rival)
    for _ in range(9):
        if app.mode == "yesno":
            break
        press(app, "a", "a")
        orders(app, srv, rival)
    assert shows(app, "You 1, FLINT 0.")
    press(app, "a")
    go(app, srv, lambda: shows(app, "Waiting for another"), "the queue")
    rival.say("leave")
    rival = Rival(srv, ("Glowrat", ["Claw"]))
    go(app, srv, lambda: app.mode == "battle", "the next match")
    orders(app, srv, rival)
    d = srv.hub.matches[0].duel
    for m in d.p.party:
        m.hp = 1
    for _ in range(20):
        if app.mode == "yesno":
            break
        press(app, "a", "a")
        orders(app, srv, rival)
    kept = json.loads(vm.storage.files[OPTS])["link"]["vs"]["FLINT"]
    assert sum(kept) == 2 and kept[0] >= 1, (kept, rival.r)
    srv.close()


def test_the_rival_leaves():
    srv = serve()
    app, vm, rival = match(srv)
    orders(app, srv, rival)
    press(app, "a")                                     # looking at the moves just then
    rival.say("leave")
    go(app, srv, lambda: app.page == ["FLINT left the match."], "the news")
    press(app, "a")
    assert shows(app, "You 1, FLINT 0.")
    press(app, "b")
    assert app.mode == "link"
    srv.close()


def test_status_and_a_draw_look_right():
    srv = serve()
    app, vm, rival = match(srv, ("Rattler", ["Venom Spit"]))
    orders(app, srv, rival)
    d = srv.hub.matches[0].duel
    d.e.mon.status, d.p.mon.status = "poison", "sleep"  # (the app sits on side 1)
    d.p.mon.sleep = 5
    press(app, "a", "a")
    orders(app, srv, rival)
    assert shows(app, "PSN", "SLP")
    d.e.mon.hp = d.p.mon.hp = 1
    d.p.mon.status = "poison"
    for m in d.e.party[1:]:
        m.hp = 0
    m = app.bt.p.mon
    i = next(i for i, mv in enumerate(m.moves) if not data.MOVES[mv][1])        # nobody hits: the venom does it
    rival.hub.answer({"op": "act", "id": rival.id, "n": 0, "t": lk(app).r["t"], "a": ["m", 0, 0]})
    press(app, "a")
    press(app, *["down"] * i)
    press(app, "a")
    orders(app, srv, rival)
    r = rival.r
    assert shows(app, "Fight again?") and r["ask"] == "over"
    srv.close()
    srv = serve()
    app, vm, rival = match(srv)
    orders(app, srv, rival)
    m = srv.hub.matches[0]
    m.duel.over = 2
    m.tell([("text", "Nobody is left standing.")])
    go(app, srv, lambda: app.page, "the news")
    press(app, "a")
    assert shows(app, "Nobody won.", "Fight again?") and lk(app).tally == {}
    srv.close()


def test_health_and_ap_are_the_servers():
    srv = serve()
    app, vm, rival = match(srv)
    orders(app, srv, rival)
    me = srv.hub.matches[0].duel.side(1)
    me.party[2].hp = 7                                  # (nothing in the game does that to a critter on the bench)
    press(app, "a", "a")
    orders(app, srv, rival)
    assert app.bt.p.mon.pp == me.mon.pp != [data.MOVES[m][3] for m in me.mon.moves]
    assert [m.hp for m in app.bt.p.party] == [m.hp for m in me.party]
    press(app, "right", "a")
    assert shows(app, "7/ %d" % me.party[2].maxhp)
    srv.close()


def test_the_others_choice_shows_soon():
    srv = serve()
    app, vm, rival = match(srv)
    orders(app, srv)
    for _ in range(3):
        press(app, "a", "a")
        go(app, srv, lambda: shows(app, "Waiting for FLINT..."), "the wait")
        rival.turn()
        go(app, srv, lambda: app.page is not None, "the turn", limit=40)        # two seconds
        srv.hub.matches[0].duel.p.mon.hp = srv.hub.matches[0].duel.e.mon.hp = 40        # (nobody goes down here)
        orders(app, srv)
    srv.close()


# ---- trouble on the line
def test_a_choice_survives_a_lost_connection():
    srv = serve()
    app, vm, rival = match(srv)
    orders(app, srv, rival)
    press(app, "a", "a")
    go(app, None, lambda: shows(app, "The server is silent."), "a word about it")
    assert shows(app, "Trying again...") and app.mode == "battle"
    rival.turn()
    said = orders(app, srv)                             # it is back: the turn is played once
    assert srv.hub.matches[0].turn == 1 and sum("Gilla used" in " ".join(p) for p in said) <= 1
    rival.turn()
    press(app, "a", "a")                                # the answer to a choice is lost on its way
    for _ in range(3):
        tick(app)
        if sys.platform == "darwin":
            time.sleep(.02)             # (the choice goes out only once the connection stands)
    for _ in range(1000):
        if srv.hub.matches[0].turn == 2:
            break
        srv.step(1)
    assert srv.hub.matches[0].turn == 2, "the choice never came"
    lk(app).hang()
    said = orders(app, srv)
    assert sum("Gilla used" in " ".join(p) for p in said) == 1, said
    srv.close()


def test_the_wifi_goes_away_during_a_match():
    srv = serve()
    app, vm, rival = match(srv)
    orders(app, srv, rival)
    lan = vm.wifi.wlan
    settings.Settings.wifi_settings = {"ssid": "Mo's Phone", "password": "tumbleweed"}
    try:
        lan.up = lan.takes = False
        press(app, "a", "a")
        go(app, srv, lambda: shows(app, "The server is silent."), "a word about it")
        assert lan.joined and app.mode == "battle"
        lan.up = True
        rival.turn()
        said = orders(app, srv, rival)
        assert any("used" in " ".join(p) for p in said) and app.mode == "battle"
    finally:
        del settings.Settings.wifi_settings
        srv.close()


def test_a_match_that_the_server_forgot():
    srv = serve()
    app, vm, rival = match(srv)
    orders(app, srv, rival)
    srv.hub.matches[:] = []                             # it was started anew
    go(app, srv, lambda: app.mode == "link", "the way out")
    assert shows(app, "This match is gone.") and app.w is lk(app).w and app.bt is None
    assert app.page is None and app.q == []
    go(app, srv, lambda: shows(app, "Nobody is waiting yet."), "the server")
    srv.close()


def test_an_answer_that_makes_no_sense_ends_the_match_not_the_game():
    for bad in ({"ev": [["send", 1, 5, 5, "Dragon", 20, 0]]}, {"ev": 7}, {"me": None}, {"ask": None, "ev": [[]]},
                {"ev": [["text", "Fine."], ["hp", 3, 1, 1]]}, {"ev": [["hp", 0, "x", 40]]}, {"ev": [["hp", 1, 5, 0]]},
                {"ev": [["send", 0, 5, 5, "Gilla", 20, 7]]}, {"ev": [["sfx", "hit"], ["faint", None]]},
                {"st": [None]}, {"foe": 7}, {"ask": "over"}, {"ask": "over", "win": None}):
        srv = serve()
        app, vm, rival = match(srv)
        orders(app, srv, rival)
        real = srv.hub.state
        srv.hub.state = lambda m, s, n: dict(real(m, s, n), **bad) if s else real(m, s, n)
        press(app, "a", "a")
        go(app, srv, lambda: rival.turn() or app.mode == "link", "the way out")
        assert app.w is lk(app).w and shows(app, "The server sent", "something odd."), bad
        assert "ERROR in link" in log_of(vm)
        srv.hub.state = real
        go(app, srv, lambda: shows(app, "Nobody is waiting yet."), "the server")
        srv.close()


def test_a_greeting_that_makes_no_sense_is_no_server():
    for bad in ({"names": None}, {"rate": "x"}, {"lv": "x"}, {"link": None}):
        srv = serve()
        real = srv.hub.answer
        srv.hub.answer = lambda q: dict(real(q), **bad)
        app, vm = linked(srv)
        go(app, srv, lambda: shows(app, "The server sent", "something odd.") or shows(app, "The server has"), "a word about it")
        for _ in lk(app).rows():                        # nothing here may need what it said
            press(app, "left", "a")
            assert app.mode == "link" and lk(app).id is None and lk(app).found is None, bad
            if lk(app).typed is not None:
                press(app, "b")
            press(app, "down")
        srv.hub.answer = real
        go(app, srv, lambda: shows(app, "Nobody is waiting yet."), "the server")
        press(app, "b")
        srv.close()


def test_an_answer_without_an_end_is_cut_off():
    ear = socket.socket()
    ear.bind(("127.0.0.1", 0))
    ear.listen(4)
    app, vm = linked(None, wifi=Wifi("127.0.0.1:%d" % ear.getsockname()[1]))
    for _ in range(3):
        tick(app)
    c = ear.accept()[0]
    c.sendall(b"x" * 20000)
    for _ in range(10):                                 # half a second: long before it gives up waiting
        tick(app)
    assert "ValueError no answer" in log_of(vm)
    press(app, "b")
    c.close()
    ear.close()


def test_every_connection_is_closed():
    # CPython closes what nobody holds any more. MicroPython doesn't, and a PicoCalc has only a few to give
    made = []

    class Socket(socket.socket):
        def __init__(self, *a):
            socket.socket.__init__(self, *a)
            made.append(self)
    srv = serve()
    app, vm, rival = match(srv)
    sys.modules["dbound.link"].socket = types.SimpleNamespace(socket=Socket, getaddrinfo=socket.getaddrinfo)
    orders(app, srv, rival)
    for _ in range(200):
        tick(app)
        srv.step(0)
    press(app, "a", "a")
    orders(app, srv, rival)
    press(app, "down", "right", "a", "a")               # RUN, YES
    assert app.mode == "link"
    press(app, "b")
    assert app.mode == "start" and len(made) > 5 and [s.fileno() for s in made] == [-1] * len(made)
    srv.close()


def test_the_clock_may_start_over():
    # ticks_ms() does that after 12 days
    was = utime.NOW[0]
    srv = serve()
    asked = []
    real = srv.hub.answer
    srv.hub.answer = lambda q: asked.append(utime.NOW[0]) or real(q)
    app, vm = found(srv)
    try:
        utime.NOW[0] = (1 << 30) - 3000
        lk(app).hang()
        go(app, srv, lambda: asked[-1] > (1 << 30) + 3000, "a question after it")
        assert lk(app).found
        utime.NOW[0] = (2 << 30) - 1000                 # a question that nobody answers
        lk(app).hang()
        lk(app).wait = 0
        for _ in range(60):
            tick(app)
        assert "link %s: no answer" % here(srv) in log_of(vm)
        settings.Settings.wifi_settings = {"ssid": "Mo's Phone", "password": "tumbleweed"}
        vm.wifi.wlan.up = vm.wifi.wlan.takes = False    # a WiFi that is gone
        utime.NOW[0] = (3 << 30) - 5000
        lk(app).hang()
        for _ in range(20 * 25):
            tick(app)
        assert len(vm.wifi.wlan.joined) == 2            # ... and is tried again after 15 s
    finally:
        settings.Settings.wifi_settings = None
        del settings.Settings.wifi_settings
        press(app, "b")
        srv.close()
        utime.NOW[0] = was


def test_a_page_on_screen_is_not_cut_short_by_news():
    srv = serve()
    app, vm, rival = match(srv)
    page = app.page
    rival.say("leave")                                  # while "FLINT squares up!" is being read
    for _ in range(80):
        tick(app)
        srv.step(0)
    assert app.page == page
    orders(app, srv)
    go(app, srv, lambda: app.page == ["FLINT left the match."], "the news")
    srv.close()


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_") and (len(sys.argv) < 2 or sys.argv[1] in k):
            f(); n += 1
    print(n, "link tests passed")
