"""The controller (dbound/app.py) run headless: the battery timer and low-battery autosave, the
out-of-memory retry on animation frames, the SCREEN brightness steps, a trainer's walk-up, and
what the game gives back when it stops. tests/stubs/harness.py stands in for the device."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "stubs"))
from harness import FakeVM, boot, new_game, press, tick, wait, settle, read_on, log_of
from dbound import art, savefile, world
from dbound.app import BATT_MS, LOW_BATT

MAPS = world.all_maps()         # (the harness mounted the repo's maps.txt)


# ---- where the game lies on the card
def test_the_game_looks_for_its_files_where_the_tools_put_them():
    # Picoware's games folder. The sound pack and the notes are read by their full card path, so
    # a game installed anywhere else runs silent and shows smudged notes without an error.
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
    import push
    from dbound import notes, snd
    assert push.DEST == "/sd/picoware/apps/games"
    card = [push.DEST[len("/sd/"):] + "/" + rel for _, rel in push.collect()]      # an install's files
    assert snd.STORE + "town.wav" in card and notes.STORE in card
    assert snd.ROOT == "/" + snd.STORE                  # play_wav: the same folder from the card's root
    app, vm = boot()
    assert app.snd.ok and vm.audio.played == ["town"]


def test_the_simulators_test_entry_says_whether_it_found_the_sound_pack():
    # tools/sim_smoke.py fails a scenario without "[DbScene] sound on": that line is what catches a
    # game that looks for its sound pack in the wrong folder in the simulator
    import contextlib, io
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "sim"))
    import DbScene
    for sound, word in ((True, "on"), (False, "off")):
        vm = FakeVM(sound=sound)
        vm.storage.files["picoware/dustbound/scenario.txt"] = "party"
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            assert DbScene.start(vm) is True
        DbScene.stop(vm)
        assert "[DbScene] sound %s\n" % word in out.getvalue(), out.getvalue()


# ---- battery (hardware:HW-1, HW-6, runtime:R4)
def test_battery_is_read_on_its_own_timer_while_keys_are_pressed():
    app, vm = new_game()
    assert app.batt == 80
    vm.battery.percentage = 41
    for i in range(BATT_MS // 500 + 2):         # a key every half second: never idle
        tick(app, ("left", "right")[i % 2], 500)
        settle(app)
    assert app.batt == 41 and savefile.SAVE not in vm.storage.files


def test_low_battery_autosaves_once_during_active_play():
    app, vm = new_game()
    vm.battery.percentage = LOW_BATT - 1
    pages = []
    for i in range(3 * BATT_MS // 500):
        tick(app, ("left", "right")[i % 2], 500)
        settle(app)
        pages += read_on(app)
    assert pages == ["Battery low! Your game / was saved automatically."]
    assert savefile.SAVE in vm.storage.files and app.w.stats["saves"] == 1
    assert "item" in vm.audio.played and log_of(vm).count("saved") == 1


def test_low_battery_in_a_menu_saves_back_on_the_map():
    app, vm = new_game()
    press(app, "start")
    assert app.mode == "start"
    vm.battery.percentage = 3
    wait(app, BATT_MS + 1000, 500)
    assert app.batt == 3 and app.low_due and savefile.SAVE not in vm.storage.files
    press(app, "b")
    assert app.mode == "world"
    tick(app)
    assert savefile.SAVE in vm.storage.files and read_on(app) == ["Battery low! Your game / was saved automatically."]
    assert not app.low_due and app.low_saved


def test_a_failed_low_battery_save_is_tried_again():
    app, vm = new_game()
    vm.battery.percentage = 2
    vm.storage.fail = (savefile.SAVE,)
    wait(app, BATT_MS + 1000, 500)
    assert savefile.SAVE not in vm.storage.files and app.page is None and not app.low_saved
    assert "save FAILED" in log_of(vm) and app.w.stats.get("saves", 0) == 0
    vm.storage.fail = ()
    wait(app, BATT_MS + 1000, 500)
    assert savefile.SAVE in vm.storage.files and app.low_saved


def test_no_gauge_without_a_battery_and_no_autosave_while_charging():
    app, vm = new_game()
    vm.battery.percentage = 0                   # no cells fitted, or the read failed
    wait(app, BATT_MS + 1000, 500)
    assert app.batt is None and app.hud_info()[1] is None and savefile.SAVE not in vm.storage.files
    app.redraw()
    assert not any(s.endswith("%") for s in vm.draw.shown)
    vm.battery.percentage = 4
    sys.modules["picoware_southbridge"] = type(sys)("picoware_southbridge")
    sys.modules["picoware_southbridge"].is_battery_charging = lambda: True
    try:
        wait(app, BATT_MS + 1000, 500)
        assert app.batt == 4 and savefile.SAVE not in vm.storage.files and app.page is None
        app.redraw()
        assert "4%" in vm.draw.shown
        sys.modules["picoware_southbridge"].is_battery_charging = lambda: False
        wait(app, BATT_MS + 1000, 500)
        assert savefile.SAVE in vm.storage.files
    finally:
        del sys.modules["picoware_southbridge"]


# ---- out of memory on an animation frame (runtime:R2)
def out_of_memory_once(app):
    """The next tile built raises MemoryError, as on a full heap; -> a list that gets the call."""
    real, hits = art.tile, []

    def tile(ch):
        if not hits:
            hits.append(ch)
            raise MemoryError("simulated")
        return real(ch)
    app.free_memory()                           # empty caches, so the next frame must build tiles
    art.tile = tile
    return hits, real


def test_a_step_frame_recovers_from_out_of_memory():
    app, vm = new_game()
    x = app.w.px
    hits, real = out_of_memory_once(app)
    try:
        press(app, "left")
    finally:
        art.tile = real
    assert hits and app.w.px == x - 1 and app.mode == "world" and app.anim is None
    assert "ERROR in draw world step (recovered): MemoryError: simulated" in log_of(vm)


def spot_setup():
    app, vm = new_game()
    app.w.load_map("Route 41", 5, 14, "up")
    sal = next(n for n in app.w.npcs if n["id"] == "sal")
    assert (sal["x"], sal["y"], sal["face"]) == (8, 13, "left")
    app.fast = False                            # real frame times: every frame can be looked at
    return app, vm, sal


def test_a_spotting_trainer_stays_put_until_the_walk_up(frames=None):
    """runtime:R9: the step frame must not show the trainer already beside the player."""
    app, vm, sal = spot_setup()
    seen, real = [], app.ow.draw

    def draw(w, *a, **k):
        seen.append((sal["x"], sal["y"]))
        return real(w, *a, **k)
    app.ow.draw = draw
    tick(app, "up")                             # the step into Sal's line of sight
    assert app.w.py == 13 and seen == [(8, 13)]
    wait(app, 4000, 10)
    assert seen[1] == (8, 13)                   # the '!' frame, still at the start
    assert seen[2:5] == [(7, 13), (6, 13), (6, 13)][:len(seen) - 2] or seen[2:4] == [(7, 13), (6, 13)]
    assert (sal["x"], sal["y"]) == (6, 13) and "spot" in vm.audio.played
    assert read_on(app)[:1] and app.mode in ("battle", "world", "talk")     # (Sal talks first)


def test_the_walk_up_recovers_from_out_of_memory_too():
    app, vm, sal = spot_setup()
    tick(app, "up")
    hits, real = out_of_memory_once(app)
    try:
        wait(app, 4000, 10)
    finally:
        art.tile = real
    assert hits and (sal["x"], sal["y"]) == (6, 13)
    assert "draw world step (recovered)" in log_of(vm)


def test_a_draw_that_fails_twice_still_leaves_the_trainer_beside_you():
    app, vm, sal = spot_setup()
    tick(app, "up")
    real = art.tile
    app.free_memory()
    art.tile = lambda ch: (_ for _ in ()).throw(MemoryError("still full"))
    try:
        wait(app, 4000, 10)
        assert False, "a second MemoryError should reach Picoware"
    except MemoryError:
        pass
    finally:
        art.tile = real
    assert (sal["x"], sal["y"]) == (6, 13)


def test_stepping_left_draws_the_column_scrolling_in_on_the_right():
    """runtime:R8: mid-step left, the screen's last 16 px belong to a 12th column."""
    app, vm = new_game()
    app.w.load_map("Route 41", 5, 14, "left")
    xs = []
    real = app.g.blit
    app.ow.g.blit = lambda x, y, w, h, buf, *a: xs.append((x, w)) or real(x, y, w, h, buf, *a)
    app.ow.draw(app.w, -16, 0, 1)
    assert max(x + w for x, w in xs) >= 320 and min(x for x, w in xs) == 0   # (the blit clips at 320)
    del xs[:]
    app.ow.draw(app.w, 16, 0, 1)
    assert max(x + w for x, w in xs) >= 320 and min(x for x, w in xs) == 0   # (the blit clips at 320)


# ---- SCREEN brightness (hardware:HW-2, HW-7)
def levels(base, chip=None):
    """The backlight values the four SCREEN options write when the game finds level `base`."""
    from picoware.system.settings import Settings
    Settings.screen_brightness = base
    if chip is not None:
        sys.modules["picoware_southbridge"] = type(sys)("picoware_southbridge")
        sys.modules["picoware_southbridge"].read_lcd_backlight = lambda: chip
    try:
        app, vm = boot()
        out = []
        for v in (100, 80, 60, 40):
            app.set_brightness(v)
            out.append(vm.draw.brightness[-1])
        app.stop()
        return out, vm.draw.brightness[-1]
    finally:
        Settings.screen_brightness = 100
        sys.modules.pop("picoware_southbridge", None)


def test_screen_levels_are_distinct_steps_of_16():
    assert levels(100) == ([100, 80, 64, 48], 100)      # the chip shows 96 / 80 / 64 / 48
    assert levels(50) == ([50, 32, 16, 16], 50)         # only three steps exist under 48
    assert levels(30) == ([30, 16, 16, 16], 30)
    assert levels(100, chip=240) == ([240, 192, 144, 96], 240)
    for base in range(16, 256):
        lv, back = levels(100, chip=base)
        assert back == base and lv[0] == base
        shown = [max(16, v // 16 * 16) for v in lv]     # what the chip makes of each
        assert shown[1:] == lv[1:]                      # the game only asks for real steps
        for a, b in zip(shown, shown[1:]):
            assert b < a or a == 16, (base, lv)         # each option is dimmer, down to the floor


def test_exit_restores_the_level_the_chip_had_not_the_saved_setting():
    assert levels(100, chip=160)[1] == 160              # set with the keyboard's brightness keys
    app, vm = boot()                                    # SCREEN never touched: nothing is written
    app.stop()
    assert vm.draw.brightness == []
    app, vm = boot(opts={"music": True, "sfx": True, "vol": 40, "bright": 60})
    assert vm.draw.brightness == [64] and app.bright == 60
    app.stop()
    assert vm.draw.brightness == [64, 100]


# ---- sound volume (runtime:R6, roadmap 1.6)
def test_default_volume_reaches_the_mixer_and_exit_gives_the_old_one_back():
    app, vm = boot()
    assert vm.audio.volumes == [60] and app.snd.volume == 60 and vm.audio.played == ["town"]
    app.stop()
    assert vm.audio.volume == 77 and vm.audio.stops >= 1
    app, vm = boot(opts={"music": False, "sfx": True, "vol": 30, "bright": 100})
    assert vm.audio.volume == 30 and not app.snd.music_on
    app.stop()
    assert vm.audio.volume == 77
    vm = FakeVM(sound=False)                    # no sound pack on the card: the mixer is left alone
    app, vm = boot(vm)
    app.stop()
    assert vm.audio.volumes == [] and vm.audio.played == []


# ---- Doc's clinic heals every critter you own
def doc_visit(app):
    w = app.w
    w.load_map("Clinic", 4, 3, "up")
    app.enter_world()
    app.redraw()
    press(app, "a")
    pages = []
    while app.page is not None or app.q:
        pages += read_on(app)
        settle(app)
    return pages


def test_doc_heals_the_box_as_well_as_the_party():
    app, vm = new_game()
    w = app.w
    w.flags.add("note:exhaustion")              # (no Field Note this visit: just the heal)
    w.flags.add("note:bleeding")
    w.party[0].hp = 1
    w.storage.append(w.make_wild("Glowrat", 5))
    w.storage.append(w.make_wild("Yipper", 5))
    w.storage[0].hp, w.storage[1].status = 0, "poison"
    pages = doc_visit(app)
    assert "Doc: I saw to the ones / in your box, too." in pages, pages
    for m in w.party + w.storage:
        assert m.hp == m.maxhp and m.status is None
    assert "heal" in vm.audio.played
    assert "Doc: I saw to the ones / in your box, too." not in doc_visit(app)   # all fine now


def after_battle(app, r, trainer):
    app.q = []
    app.leave_battle(r, trainer)
    app.run_q()
    pages = []
    while app.page is not None or app.q:
        pages += read_on(app)
        settle(app)
    return pages


def test_only_a_trainer_with_ending_pages_plays_an_ending():
    from dbound import data
    app, vm = new_game()
    npcs = {n["id"]: n for m in MAPS.values() for n in m["npcs"]}
    assert not any("THE END" in p for p in after_battle(app, "win", npcs["sal"]))
    app.w.flags.update(("beat:vex", "beat:volta"))        # (a trainer you haven't beaten fights)
    pages = after_battle(app, "win", npcs["vex"])         # Vex's tree: a choice, and no ending
    assert any("Take / the road" in p for p in pages) and not any("THE END" in p for p in pages), pages
    assert app.mode == "talk" and app.tk.shown and "end" not in app.w.flags
    app.talk_close()
    vm.audio.played[:] = []
    pages = after_battle(app, "win", npcs["volta"])       # the last boss: her tree leads to the ending
    assert any("Hillsboro's water" in p for p in pages) and "victory" in vm.audio.played, pages
    assert app.mode == "talk" and app.tk.shown
    app.talk_close()


def test_a_blackout_wakes_you_where_you_last_healed():
    app, vm = new_game()
    app.w.load_map("Hillsboro Clinic", 5, 3, "up")    # the second town's clinic: at its Medic's counter
    app.w.rest_here()
    app.w.load_map("Route 41", 6, 20, "up")
    app.redraw()
    assert "," in art._tile_cache               # the route's scrub
    app.w.party[0].hp = 0
    pages = after_battle(app, "lose", None)
    assert (app.w.map, app.w.px, app.w.py) == ("Hillsboro Clinic", 5, 3)
    assert "," not in art._tile_cache           # waking up in town drops the route's tiles too
    assert "Medic: Out cold, eh? / Your critters are fine." in pages, pages
    assert "...You wake up on a cot / back in town." in pages


# ---- a warp forgets the tiles the new map never draws (runtime:R11)
def test_a_warp_drops_the_tiles_the_new_map_does_not_use():
    from dbound import art, data
    app, vm = new_game()
    w = app.w
    w.px, w.py, w.face = 4, 5, "up"             # below the clinic door
    app.redraw()
    app.ow.crops["T"] = bytearray(512)          # (a left-edge crop, as a step left makes)
    assert "T" in art._tile_cache               # Peebles has cactus all round
    press(app, "up")
    settle(app)
    assert w.map == "Clinic"
    inside = {ch for row in MAPS["Clinic"]["rows"] for ch in row}
    assert set(art._tile_cache) <= inside and "T" not in art._tile_cache, sorted(art._tile_cache)
    assert set(app.ow.crops) <= inside | {""}, sorted(app.ow.crops)
    assert "_" in art._tile_cache               # the clinic's own floor was drawn (and kept)
    press(app, "down")                          # back out: the town's tiles come back as drawn
    settle(app)
    assert w.map == "Peebles" and "T" in art._tile_cache and "_" not in art._tile_cache


# ---- the simulator's test entry (runtime:R14)
def scene():
    import importlib.util
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sim", "DbScene.py")
    spec = importlib.util.spec_from_file_location("DbScene", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_simulator_entry_logs_its_exit_like_the_real_one():
    import contextlib, io
    sc, vm = scene(), FakeVM()
    vm.storage.files["picoware/dustbound/scenario.txt"] = "shop"
    with contextlib.redirect_stdout(io.StringIO()):
        assert sc.start(vm) is True
    assert sc._app.mode == "world"
    stops = vm.audio.stops
    sc.stop(vm)
    assert sc._app is None and vm.audio.stops > stops and vm.audio.volume == 77
    assert log_of(vm).rstrip().endswith("exit")


def test_the_log_says_how_much_heap_there_is_before_the_game_loads():
    # the first line of a session, written when only the log module is loaded: with the
    # "unloaded" line apps/Dustbound.py writes at the end, it shows what a launch leaves behind
    app, vm = boot()
    first = log_of(vm).splitlines()[0]
    assert first.startswith("== start, ") and first.endswith("s after power-on | free 100000 used 250000 big 99804"), first
    vm.storage.files[__import__("dbound.blackbox").blackbox.LOG] = "x" * 20000 + "\nkept line\n"
    app, vm = boot(vm)                                  # a long log is cut back first, as before
    lines = log_of(vm).splitlines()
    assert lines[0] == "(older lines removed)" and "kept line" in lines and lines[-2].startswith("== start, ")


def test_the_title_screen_only_cycles_through_species_with_a_portrait():
    from dbound import data
    app, vm = boot()
    shown = set()
    for _ in range(len(art.CREATURES) + 3):     # a full lap and a little more
        shown.add(data.DEX[app.title_i])
        wait(app, 3600, 100)                    # (it moves on after 3.5 s without a key)
    assert shown == set(art.CREATURES)


def test_the_new_simulator_scenarios_start_where_they_say():
    import contextlib, io
    from dbound import data
    where = {"gate": ("Brush Creek", None), "north": ("Brush Creek", None), "volta": ("Hillsboro", None),
             "medic": ("Hillsboro Clinic", "medic"), "trader": ("Hillsboro Store", "trader"),
             "vexend": ("Brush Creek", "vex"), "bossend": ("War Room", "cinder"), "aim": ("Route 73", "Plodshell"),
             "door": ("Hillsboro", None), "cole": ("Pip's House", "cole"), "wren": ("Route 73", None)}
    for name, (mapname, who) in where.items():
        sc, vm = scene(), FakeVM()
        vm.storage.files["picoware/dustbound/scenario.txt"] = name
        with contextlib.redirect_stdout(io.StringIO()):
            assert sc.start(vm) is True, name
        w = sc._app.w
        assert w.map == mapname and ("beat:vex" in w.flags) == (name not in ("gate", "vexend", "cole")), name
        if name in ("medic", "trader", "cole"):     # at the counter of the one the keys talk to
            assert w.interact()[0][-1]["id"] == who, name
        if name == "trader":
            assert w.caps >= data.ITEMS["Pick-Me-Up"][0] + 500, name
        if name in ("vexend", "bossend"):
            assert sc._app.bt.trainer["id"] == who, name
        if name == "aim":
            assert sc._app.bt.e.mon.species == who and "aim" in w.flags, name
        sc.stop(vm)


def test_the_simulator_entry_logs_a_failed_start():
    import contextlib, io
    from dbound import app as appmod
    sc, vm = scene(), FakeVM()
    real = appmod.App.enter_world

    def broken(self, *a):
        raise MemoryError("no room")

    appmod.App.enter_world = broken
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            assert sc.start(vm) is False
    finally:
        appmod.App.enter_world = real
    assert sc._app is None and vm.audio.volume == 77
    assert "ERROR in start: MemoryError: no room" in log_of(vm)


def battle_menu(app, foe):
    """A wild battle against `foe`, played up to the battle menu."""
    app.start_battle([foe], None)
    app.run_q()
    for _ in range(50):
        settle(app)
        read_on(app)
        if app.mode == "battle" and app.bstate == "menu":
            return
    raise AssertionError("the battle menu never came up")


def test_aiming_waits_for_wren_and_left_right_pick_the_part():
    from dbound import data
    from dbound.mon import Mon
    app, vm = new_game()                          # Gilla Lv5: Tailsweep, Hide Up
    battle_menu(app, Mon("Glowrat", 3, app.w.rnd))
    press(app, "a", "right")                      # FIGHT; no lesson yet: RIGHT does nothing
    assert app.bstate == "moves" and app.aim == 0 and "<AIM>" not in vm.draw.shown
    app.w.flags.add("aim")                        # Wren's lesson
    press(app, "right")
    assert app.aim == 1 and "<HEAD>" in vm.draw.shown and "AP -2" in vm.draw.shown
    press(app, "right", "left", "left")
    assert app.aim == 0 and "<AIM>" in vm.draw.shown and "AP" in vm.draw.shown
    press(app, "left")
    assert app.aim == 3 and "<ARMS>" in vm.draw.shown
    press(app, "down")                            # Hide Up: a status move is never aimed
    assert app.aim == 0 and not {"<AIM>", "<ARMS>"} & set(vm.draw.shown)
    press(app, "left")
    assert app.aim == 0
    press(app, "up", "left", "a")                 # Tailsweep at the arms
    assert app.w.party[0].pp[0] == data.MOVES["Tailsweep"][3] - 2 and app.w.stats["aim"] == 1 and app.aim == 0


def test_the_aim_counter_counts_shots_fired_not_shots_chosen():
    from dbound.mon import Mon
    app, vm = new_game()
    app.w.flags.add("aim")
    battle_menu(app, Mon("Glowrat", 3, app.w.rnd))
    app.bt.rnd = lambda n: n - 1                  # every roll at its top: both sides miss
    g = app.w.party[0]
    g.status, g.sleep = "sleep", 2                # asleep: the turn is lost and no AP goes
    press(app, "a", "right", "a")
    read_on(app)
    assert g.sleep == 1 and g.pp[0] == 35 and "aim" not in app.w.stats
    g.status, g.pp[0] = None, 1                   # awake, with 1 AP: not enough to aim
    press(app, "a", "right", "a")
    assert read_on(app) == ["Not enough AP to aim!"] and g.pp[0] == 1 and "aim" not in app.w.stats
    g.pp[0] = 2                                   # 2 AP: fired, and a miss is a shot too
    press(app, "a", "right", "a")
    assert "But it missed!" in read_on(app) and g.pp[0] == 0 and app.w.stats["aim"] == 1


def test_a_move_with_no_ap_cannot_be_aimed():
    from dbound.mon import Mon
    app, vm = new_game()
    app.w.flags.add("aim")
    battle_menu(app, Mon("Glowrat", 3, app.w.rnd))
    app.w.party[0].pp[0] = 0                      # (with every move at 0 it would be a Struggle)
    press(app, "a", "right")
    assert app.aim == 0 and "AP" in vm.draw.shown
    assert not {"AP -2", "<AIM>", "<HEAD>"} & set(vm.draw.shown)
    press(app, "left")
    assert app.aim == 0 and "<ARMS>" not in vm.draw.shown


def test_backing_out_drops_the_aim_and_a_high_crit_move_has_no_head_shot():
    from dbound.mon import Mon
    app, vm = new_game()
    app.w.flags.add("aim")
    battle_menu(app, Mon("Glowrat", 3, app.w.rnd))
    press(app, "a", "right", "b", "a")            # at the head, back to the menu, in again
    assert app.bstate == "moves" and app.aim == 0 and "<AIM>" in vm.draw.shown
    app.w.party[0].moves[0] = "Rend"              # it crits anyway: RIGHT goes body, legs, arms
    press(app, "right")
    assert app.aim == 2 and "<LEGS>" in vm.draw.shown
    press(app, "left")
    assert app.aim == 0 and "<AIM>" in vm.draw.shown


def test_a_blackout_after_the_tinroof_medic_wakes_you_in_tinroof():
    app, vm = new_game()
    app.w.flags.add("beat:vex")
    app.w.load_map("Hillsboro Clinic", 5, 3, "up")
    ev = app.w.interact()                       # the Medic is a doc: she heals and becomes home
    assert ev[0][0] == "heal" and ev[0][1]["id"] == "medic"
    app.w.rest_here()
    app.w.load_map("Route 73", 6, 20, "up")
    app.w.party[0].hp = 0
    pages = after_battle(app, "lose", None)
    assert (app.w.map, app.w.px, app.w.py) == ("Hillsboro Clinic", 5, 3)
    assert "Medic: Out cold, eh? / Your critters are fine." in pages, pages


# ---- the battle screen shows the HP of the moment, not of the end of the turn
def hp_shown(app, vm):
    """Read through a battle's queued pages; -> [(page, the player's "hp/max" on screen with it)]."""
    out = []
    while app.page is not None:
        app.redraw()
        out.append((" / ".join(app.page), [s for s in vm.draw.shown if "/" in s][-1]))
        press(app, "a")
    return out


def healed_battle():
    from dbound.mon import Mon
    app, vm = new_game()
    w = app.w
    w.party = [Mon("Glowrat", 3), Mon("Flyblow", 4)]
    for m in w.party:
        m.hp = 1
    w.heal_all()
    w.load_map("Route 41", 6, 20, "up")
    app.enter_world()
    app.start_battle([Mon("Glowrat", 3)], None)
    app.run_q()
    settle(app)
    read_on(app)
    app.bt.rnd = lambda n: 230 if n == 256 else 0   # every move hits, none crits
    return app, vm


def test_a_healed_critter_switched_in_shows_full_hp_until_it_is_hit():
    app, vm = healed_battle()
    m = app.w.party[1]
    app.act(app.bt.switch(1))
    settle(app)
    shown = hp_shown(app, vm)
    full = "%d/%3d" % (m.maxhp, m.maxhp)
    assert m.hp < m.maxhp and dict(shown)["You're up, Flyblow!"] == full, shown
    assert [s for p, s in shown if " used " in p] == [full], shown      # announced, not landed yet
    assert app.disp[0] == m.hp                  # and the bar has drained by the end


def test_a_level_up_raises_the_max_hp_on_screen_only_when_it_is_announced():
    from dbound.mon import exp_for
    app, vm = healed_battle()
    m = app.w.party[0]
    m.exp = exp_for(4) - 1
    m.agi = 200                                 # it moves first, so it is never hit
    app.bt.e.mon.hp = 1
    old = m.maxhp
    app.act(app.bt.fight(0))
    settle(app)
    shown = hp_shown(app, vm)
    assert m.level == 4 and m.hp == m.maxhp > old
    for page, hp in shown:
        if "grew to" in page:
            break
        assert hp == "%d/%3d" % (old, old), shown
    assert "grew to" in page and hp == "%d/%3d" % (m.maxhp, m.maxhp), shown


# ---- the maps on the card (maps.txt)
def test_an_install_carries_the_maps_and_the_title_logs_how_long_they_took_to_read():
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
    import push
    card = [push.DEST[len("/sd/"):] + "/" + rel for _, rel in push.collect()]      # an install's files
    assert world.MAPBOOK.path in card
    app, vm = boot()
    press(app, "a")                                 # NEW GAME
    assert app.w is not None and app.mode == "world"
    assert "maps read in " in log_of(vm), log_of(vm)


def test_a_card_without_its_maps_says_so_and_leaves_the_save_alone():
    """maps.txt missing from the card (an install that copied only the code): CONTINUE and NEW GAME
    both say so and start nothing. The save is fine, so it stays offered and is not written to."""
    from dbound.book import FileCard
    app, vm = new_game()
    assert app.save()
    saved = vm.storage.files[savefile.SAVE]
    vm = FakeVM()
    vm.storage.files[savefile.SAVE] = saved
    del vm.storage.files[world.MAPBOOK.path]
    try:
        app, vm = boot(vm)
        assert app.title_items() == ("CONTINUE", "NEW GAME", "SAVES")
        press(app, "a")                             # CONTINUE
        pages = read_on(app)
        assert pages == ["The maps can't be read. / Install the game again."], pages
        assert app.w is None and app.mode == "title" and app.title_items() == ("CONTINUE", "NEW GAME", "SAVES")
        press(app, "down", "a")                     # NEW GAME
        assert read_on(app) == pages and app.w is None and app.mode == "title"
        assert vm.storage.files[savefile.SAVE] == saved and savefile.BAK not in vm.storage.files
        assert "maps.txt can't be read" in log_of(vm), log_of(vm)
    finally:
        world.mount(FileCard())                     # (the next test's World reads the repo's maps)


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); n += 1
    print(n, "app tests passed")
