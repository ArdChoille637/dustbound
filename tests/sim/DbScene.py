# Simulator-only test entry (not shipped): jumps straight into a game state so screens can be
# checked without replaying the game. The scenario name is read from
# picoware/dustbound/scenario.txt on the simulator's SD card (SCENARIO below is the default).
#   wild    - wild Glowrat battle on Route 1 with a Lv8 Burrowl
#   trainer - walk into Drifter Sal's line of sight
#   boss    - Boss Vex battle
#   bossend - Boss Vex vs a Lv40 Clawmaw (ending)      lose - vs a Lv2 Glowrat (blackout)
#   shop    - facing the Trading Post clerk
#   party   - start menu -> party, with a mixed team
#   oom     - the first battle draw runs out of memory (must recover and log it)
#   box     - in the clinic facing the storage terminal: full party, 9 critters in the box
#   catch7  - full party vs a 1-HP wild Glowrat: the catch must go to the box
#   continue - title screen with a damaged save.json and a good save.bak
#   notes   - facing the old-timer: his Field Note, then START -> NOTES
#   sell    - facing the Trading Post clerk: SELL a Snare
#   doc     - after the boss, having met a Rattler: Doc's heal, snakebite note and a starter gift
#   talk    - facing Wren in Dry Wells: her dialogue tree, walking past her (a choice)
#   ngplus  - title screen with a finished save: NEW GAME+, then talk to the Stranger who remembers
# tools/sim_smoke.py runs all of them.
SCENARIO = "wild"
_app = None


def start(vm):
    global _app
    from dbound import blackbox
    blackbox.begin(vm.storage)
    sc = SCENARIO
    try:
        sc = vm.storage.read("picoware/dustbound/scenario.txt").strip() or sc
    except Exception:
        pass
    print("[DbScene] scenario", sc)
    from dbound.world import World
    from dbound.mon import Mon
    if sc == "continue":
        from json import dumps
        from dbound import savefile
        w = World(seed=9)
        w.give_starter("Gilla")
        w.load_map("Route 1", 6, 20, "up")
        w.stats = {"wild": 3, "win": 3}
        vm.storage.write(savefile.BAK, dumps(w.to_dict()))
        vm.storage.write(savefile.SAVE, '{"v": 2, "map": "Rou')     # cut off mid-write
    if sc == "ngplus":                  # a save that reached the ending, with things to remember
        from json import dumps
        from dbound import savefile
        w = World(seed=9)
        w.give_starter("Gilla")
        w.flags.update(("boss", "beat:vex", "end", "vex_redeemed", "echo:redeemed_vex", "wren_helped",
                        "echo:helped_wren"))
        w.karma = 6
        vm.storage.write(savefile.SAVE, dumps(w.to_dict()))
    from dbound.app import App
    a = App(vm)
    a.fast = True                   # script waits count input polls, not ms: no anim timing
    _app = a
    if sc in ("continue", "ngplus"):
        a.redraw()
        return True
    w = a.w = World(seed=7)
    w.give_starter("Burrowl")
    w.party[0] = Mon("Burrowl", 8, w.rnd)
    if sc == "trainer":
        w.load_map("Route 1", 4, 12, "down")
        a.enter_world()
        a.redraw()
    elif sc in ("shop", "sell"):
        w.load_map("Trading Post", 4, 3, "up")
        a.enter_world()
        a.redraw()
    elif sc == "talk":
        w.load_map("Dry Wells", 12, 6, "right")
        a.enter_world()
        a.redraw()
    elif sc == "notes":
        w.load_map("Dry Wells", 4, 9, "left")
        a.enter_world()
        a.redraw()
    elif sc == "doc":
        w.flags.update(("boss", "beat:vex", "seen:Rattler"))
        w.load_map("Clinic", 4, 3, "up")
        a.enter_world()
        a.redraw()
    elif sc in ("boss", "bossend", "lose"):
        if sc == "boss":
            w.party += [Mon("Hornback", 10, w.rnd), Mon("Rattler", 9, w.rnd)]
        elif sc == "bossend":           # one-shots everything: reaches the ending quickly
            w.party[0] = Mon("Clawmaw", 40, w.rnd)
        else:                           # a lone Lv2 critter: reaches the blackout quickly
            w.party[0] = Mon("Glowrat", 2, w.rnd)
        w.load_map("Cactus Flats", 5, 6, "up")
        a.enter_world()
        n = w.npcs[0]
        a.q.append(("do", a.start_battle, w.trainer_team(n), n))
        a.run_q()
    elif sc == "party":
        w.party += [Mon("Glowrat", 4, w.rnd), Mon("Scorpling", 6, w.rnd)]
        w.own("Glowrat")
        w.own("Scorpling")
        w.party[1].hp = 3
        w.party[2].status = "poison"
        w.load_map("Route 1", 6, 20, "up")
        a.enter_world()
        a.open_start()
    elif sc in ("box", "catch7"):
        for sp, lv in (("Glowrat", 4), ("Scorpling", 6), ("Yipper", 5), ("Flyblow", 6), ("Hornback", 7)):
            w.add_caught(Mon(sp, lv, w.rnd))
        if sc == "box":
            for i in range(9):
                w.add_caught(Mon(("Rattler", "Glowrat", "Yipper")[i % 3], 3 + i, w.rnd))
            w.storage[1].hp = 2
            w.load_map("Clinic", 8, 2, "up")
            a.enter_world()
            a.redraw()
        else:
            w.load_map("Route 1", 2, 2, "down")
            a.enter_world()
            m = w.make_wild("Glowrat", 3)
            m.hp = 1
            a.q.append(("do", a.start_battle, [m], None))
            a.run_q()
    elif sc == "oom":
        w.load_map("Route 1", 2, 2, "down")
        a.enter_world()
        real = a.d_battle

        def flaky():
            a.d_battle = real
            print("[DbScene] simulated MemoryError while drawing the battle")
            raise MemoryError("simulated")

        a.d_battle = flaky
        a.q.append(("do", a.start_battle, [w.make_wild("Glowrat", 3)], None))
        a.run_q()
    else:
        w.load_map("Route 1", 2, 2, "down")
        a.enter_world()
        a.q.append(("do", a.start_battle, [w.make_wild("Glowrat", 3)], None))
        a.run_q()
    return True


_shown = None


def run(vm):
    global _shown
    if _app is not None:
        _app.tick()
        pg = (_app.mode, _app.page)     # transcript of every text page, for checking flows
        if pg != _shown:
            _shown = pg
            if _app.page:
                from gc import mem_alloc  # heap in use when the page shows (64-bit sim sizes)
                print("[page]", _app.mode, "|", " / ".join(_app.page), "| heap", mem_alloc())
            else:
                print("[mode]", _app.mode)


def stop(vm):
    global _app
    if _app is not None:
        _app.stop()
    _app = None
