# Simulator-only test entry (not shipped): jumps straight into a game state so screens can be
# checked without replaying the game. The scenario name is read from
# picoware/dustbound/scenario.txt on the simulator's SD card (SCENARIO below is the default).
#   wild    - wild Glowrat battle on Route 41 with a Lv8 Burrowl
#   trainer - walk into Drifter Sal's line of sight
#   boss    - Boss Vex battle
#   vexend  - Boss Vex vs a Lv40 Clawmaw (his pages open the gate north)
#   bossend - Marshal Cinder vs a Lv60 Clawmaw (ending)   lose - Vex vs a Lv2 Glowrat (blackout)
#   gate    - on the Flats below the north gate, Vex not beaten: it stays shut
#   north   - the same after Vex: through the gate to Route 73
#   volta   - in Hillsboro, one step below Mayor Volta's line of sight
#   aim     - after Wren's lesson: a leg shot at a wild Plodshell on Route 73
#   medic   - in Hillsboro's clinic at the Medic's counter, the party hurt (the second clinic)
#   trader  - in Hillsboro's store at the Trader's counter: buy a Pick-Me-Up
#   door    - in Hillsboro below the clinic's door: a step up leads into the room behind it
#   cole    - in Pip's house at Digger Cole's table: his dialogue tree, a question and goodbye
#   wren    - on Route 73 one step outside Scout Wren's sight, with a Lv40 Clawmaw: her tree, a
#             choice, the fight and the aim lesson after it
#   shop    - facing the Trading Post clerk
#   party   - start menu -> party, with a mixed team
#   oom     - the first battle draw runs out of memory (must recover and log it)
#   box     - in the clinic facing the terminal: its list, then the storage (full party, 9 in the box)
#   catch7  - full party vs a 1-HP wild Glowrat: the catch must go to the box
#   continue - title screen with a damaged save.json and a good save.bak
#   notes   - facing the old-timer: his Field Note, then START -> DEX -> its NOTES page
#   sell    - facing the Trading Post clerk: SELL a Snare
#   doc     - after the boss, having met a Rattler: Doc's heal, snakebite note and a starter gift
#   talk    - facing Pip in Peebles: her dialogue tree, walking past her (a choice)
#   slots   - the same card: SAVES on the title, a save copied, the copy erased, the save played
#   ngplus  - title screen with a finished save: NEW GAME+, then talk to the Stranger who remembers
#   msgs    - Vex beaten and left waiting: START -> DEX opens on MESSAGES, and he is answered there
#   term    - in the clinic facing the terminal: its list, and the Courier Office's entry on it
#   jobs    - the same terminal: take Doc's census, then read it under START -> DEX -> JOBS
# New ground, on the Proving Ground below (a map of this entry's own, not one of the game's):
#   rest    - facing the rest spot with a hurt critter: A heals it
#   ledge   - a hop east, round and a hop west, then one down and on across the dry wash to the
#             sign at its end
#   lock    - with the lamp, facing the rusted lock: it stays shut; the one beside it opens, and
#             the dark floor behind it is walked to the sign there
#   dark    - no lamp, beside the dark floor: turned back, then on down the lit side
#   flood   - the storm flag set, above the wash: it is water now and can't be crossed
# A wild critter on its tile, on the same map:
#   beast   - facing the Yipper: its line, the fight, and on across the tile it stood on
#   back    - it was beaten before, and the hunt is posted again: it is back, and falls again
# Storm season (v1.4), on the game's own maps:
#   valve   - in the Waterworks at the green valve, the line primed: it drains the Deep Tank
#   brine   - in the Deep Tank, still full, facing Old Brine with a Lv40 Clawmaw
#   wash    - on Bottom Road in a storm: the low ground runs, and going round is the way
#   post    - in Hilltop Camp at the terminal, the relay boxes mended: the courier post to Peebles
# The underground (v1.5), on the game's own maps:
#   pan     - on the Mudflat with the water nearly gone: it runs low, then out
#   gas     - on Mine Level 2 below the bad air: the critter stops, and so does the courier
#   dell    - facing Shift Boss Dell with a Lv40 Clawmaw: his fight, and the ground that kicks
# Release 1.9:
#   grey    - a wild fight going badly, and a good heart: the Grey Coat steps in
#   grow    - a Gilla one fight short of changing: a wild Glowrat, and then a Beadback
# Raider country (v1.6):
#   patrol  - on Char Hollow two steps from Raider Dray, who walks up and down: into his sight
#   ash     - Warden Embry in his smoke, with a burned Lv60 Clawmaw: the burn stings, the fight is won
#   tag     - in the Crane Yard at the last of the four tags
# The fort (v1.7):
#   pair    - Captain Vane against two Lv30 critters: the captains trade places
#   ruin    - in Peebles at the burned house, everyone come to raise it: the last question
# The crater (v1.8):
#   queen   - in Queen's Hollow: wake the Glass Queen, a pair of critters that don't glow
#   shade   - in Peebles on a second run: the last courier, with the last run's party
# The testers' page (v1.8.1):
#   gamble  - beside Dealer Beau at the Caravan Ring: a hand of Twenty-One, a throw, a race, and out
#   hidden  - on the Towpath beside the round rock: it gives way, and down to Lock Fourteen's first lever
#   ice     - in the Ice House: one push up slides to the far wall
#   bank    - a terminal's box: 100 caps in, and out of the page again
#   drifter - on Route 73 with a drifter three steps from stepping out: the purse, and the fight
#   cheats  - the START menu with CHEATS in it: to chapter 9 and on to another place
# The communes (v2.2):
#   commune - at Brush Creek beside Steward Hedda: found it, build, staff, and leave again
# Battles over WiFi:
#   link    - the START menu, on a WiFi whose gateway is the pocket server that sim_smoke.py runs
# tools/sim_smoke.py runs all of them.
SCENARIO = "wild"
_app = None
_slow = 0               # so many frames take 5 ms at least: a server answers in its own time, and a
                        # script counts frames
GROUND = ("music route", "border o",
          "|oooooooooo",
          "|o..z.>.<.o",
          "|o........o",
          "|ovvvooLoLo",
          "|o........o",
          "|o...o.::.o",
          "|owwwo.::.o",
          "|o.....S..o",
          "|ooSooooooo",
          "lock 6 3", "needs party>=1", "open .",
          "lock 8 3", "needs padlock", "says It's rusted shut.", "open .",
          "flood storm",
          "sign 2 8 The creek is low today.",
          "sign 6 7 Good thing you|brought a lamp.",
          "npc chain 8 5 up critter Loose Yipper", "critter Yipper 2 Snarl",
          "before The Yipper bares|its teeth.", "after It limps off into|the scrub.",
          "back hunt", "won -hunt")
GROUND_AT = {"rest": (3, 2, "up"), "ledge": (4, 1, "right"), "lock": (8, 2, "down"), "dark": (5, 5, "right"),
             "flood": (2, 5, "down"), "beast": (8, 4, "down"), "back": (8, 4, "down")}


def start(vm):
    # A failed start is logged and cleaned up the way the real entry (apps/Dustbound.py) does it.
    global _app
    try:
        return _start(vm)
    except Exception as e:
        print("[DbScene] start failed:", type(e).__name__, e)
        try:
            if _app is not None:
                _app.stop()
        except Exception:
            pass
        _app = None
        try:
            from dbound import blackbox
            blackbox.error("start", e)
        except Exception:
            pass
        return False


def _start(vm):
    global _app, _slow
    from dbound import blackbox
    blackbox.begin(vm.storage)
    sc = SCENARIO
    try:
        sc = vm.storage.read("picoware/dustbound/scenario.txt").strip() or sc
    except Exception:
        pass
    print("[DbScene] scenario", sc)
    sc, server = (sc + " ").split(" ", 1)
    from dbound import world
    from dbound.world import World
    from dbound.mon import Mon, exp_for
    world.mount(vm.storage)             # (a World made before the App exists needs the maps too)
    if sc == "continue":
        from json import dumps
        from dbound import savefile
        w = World(seed=9)
        w.give_starter("Gilla")
        w.load_map("Route 41", 6, 20, "up")
        w.stats = {"wild": 3, "win": 3}
        vm.storage.write(savefile.BAK, dumps(w.to_dict()))
        vm.storage.write(savefile.SAVE, '{"v": 2, "map": "Rou')     # cut off mid-write
    if sc in ("ngplus", "slots"):                  # a save that reached the ending, with things to remember
        from json import dumps
        from dbound import savefile
        w = World(seed=9)
        w.give_starter("Gilla")
        w.flags.update(("boss", "beat:vex", "end", "vex_redeemed", "echo:redeemed_vex", "pip_helped",
                        "echo:helped_pip", "beat:volta"))
        w.karma = 6
        vm.storage.write(savefile.SAVE, dumps(w.to_dict()))
    from dbound.app import App
    a = App(vm)
    a.fast = True                   # script waits count input polls, not ms: no anim timing
    _app = a
    print("[DbScene] sound", "on" if a.snd.ok else "off")      # off: no sound pack where snd.py looks
    if sc in ("continue", "ngplus", "slots"):
        a.redraw()
        return True
    w = a.w = World(seed=7)
    w.give_starter("Burrowl")
    w.party[0] = Mon("Burrowl", 8, w.rnd, ["Claw", "Snarl", "Rake", "Dust Cloud"])  # (Claw first: the
    # scripts in tools/sim_smoke.py press Enter on the first move, and "aim" needs one that hits)
    if sc == "trainer":
        w.load_map("Route 41", 4, 12, "down")
        a.enter_world()
        a.redraw()
    elif sc in ("shop", "sell"):
        w.load_map("Trading Post", 4, 3, "up")
        a.enter_world()
        a.redraw()
    elif sc == "link":
        from sys import modules         # the simulator's own sockets make their answers up: past them
        if "sim_usocket" in modules:
            modules["socket"] = modules["sim_usocket"]._socket
        lan = vm.wifi.wlan
        lan.ifconfig(("127.0.0.1", "255.0.0.0", server.strip(), "0.0.0.0"))
        lan.connect("Guest")
        a.opts["link"] = {"name": "FLINT"}
        _slow = 6000
        w.load_map("Route 41", 6, 20, "up")
        a.enter_world()
        a.open_start()
    elif sc == "cheats":
        a.opts["cheats"] = True
        w.load_map("Peebles", 7, 9, "up")
        a.enter_world()
        a.open_start()
    elif sc == "commune":
        w.flags.add("beat:vex")
        w.caps = 1000
        w.load_map("Brush Creek", 7, 6, "right")
        a.enter_world()
        a.redraw()
    elif sc == "gamble":
        w.caps = 5000
        w.load_map("Caravan Ring", 12, 6, "up")
        a.enter_world()
        a.redraw()
    elif sc == "hidden":
        w.load_map("Towpath", 6, 2, "right")
        a.enter_world()
        a.redraw()
    elif sc == "ice":
        w.load_map("Ice House", 7, 9, "up")
        a.enter_world()
        a.redraw()
    elif sc == "bank":
        w.caps = 5000
        w.load_map("Hillsboro Clinic", 4, 5, "up")
        a.enter_world()
        a.open_talk("bank")
        a.run_q()
    elif sc == "drifter":
        w.caps = 5000
        w.flags.update(("boss", "beat:vex", "beat:bo"))
        w.stats.update({"drift:next": 0, "drift:seed": 7, "drift:left": 3})
        w.load_map("Route 73", 6, 13, "up")
        w.m["rate"] = 1
        a.enter_world()
        a.redraw()
    elif sc == "cole":
        w.load_map("Pip's House", 3, 4, "up")
        a.enter_world()
        a.redraw()
    elif sc == "talk":
        w.load_map("Peebles", 12, 6, "right")
        a.enter_world()
        a.redraw()
    elif sc == "notes":
        w.load_map("Peebles", 4, 9, "left")
        a.enter_world()
        a.redraw()
    elif sc == "doc":
        w.flags.update(("boss", "beat:vex", "seen:Rattler"))
        w.load_map("Clinic", 4, 3, "up")
        a.enter_world()
        a.redraw()
    elif sc == "msgs":
        w.flags.update(("boss", "beat:vex"))
        w.load_map("Brush Creek", 5, 6, "up")
        a.enter_world()
        a.redraw()
    elif sc in ("valve", "brine", "wash", "post"):
        w.flags.update(("boss", "beat:vex", "beat:volta"))
        if sc == "valve":
            w.flags.update(("v1", "v2"))
        elif sc == "brine":
            w.party[0] = Mon("Clawmaw", 40, w.rnd)
        else:
            w.flags.update(("beat:brine", "storms", "done:relayline"))
        if sc == "wash":
            w.bag["Radio"] = 1
            w.steps = 60 * 6            # (the sixth turn of the weather: the storm)
        w.load_map(*{"valve": ("Waterworks", 13, 14, "right"), "brine": ("Deep Tank", 6, 4, "up"),
                     "wash": ("Bottom Road", 5, 6, "right"), "post": ("Hilltop Camp", 8, 5, "up")}[sc])
        a.enter_world()
        a.redraw()
    elif sc == "grey":
        w.party += [Mon("Tinker", 9, w.rnd), Mon("Yipper", 7, w.rnd)]
        w.party[0].hp, w.party[1].status, w.party[1].sleep = 7, "sleep", 3
        w.load_map("Route 41", 2, 2, "down")
        a.enter_world()
        a.start_battle([w.make_wild("Hornback", 9)], None)
        a.bt.friend = 256
        a.run_q()
    elif sc in ("pan", "gas", "dell", "grow"):
        w.flags.update(("boss", "beat:vex", "beat:volta", "beat:brine", "beat:quill", "beat:sura", "quill_open"))
        if sc == "pan":
            w.stats["water"] = 43
        elif sc == "dell":
            w.party[0] = Mon("Clawmaw", 40, w.rnd)
        elif sc == "grow":
            w.party[0] = Mon("Gilla", 21, w.rnd)
            w.party[0].exp = exp_for(22) - 1
        w.load_map(*{"pan": ("Mudflat", 8, 14, "up"), "gas": ("Mine Level 2", 11, 6, "down"),
                     "dell": ("Mine Level 1", 9, 7, "up"), "grow": ("Plant Gate", 8, 8, "up")}[sc])
        a.enter_world()
        a.redraw()
        if sc == "grow":
            a.start_battle([Mon("Glowrat", 8, w.rnd)], None)
            a.run_q()
        elif sc == "dell":
            n = next(n for n in w.npcs if n["id"] == "dell")
            a.start_battle(w.trainer_team(n), n)
            a.run_q()
    elif sc in ("term", "jobs"):
        w.load_map("Clinic", 8, 2, "up")
        a.enter_world()
        a.redraw()
    elif sc in GROUND_AT:
        if sc == "lock":
            w.flags.add("lamp")
        elif sc == "flood":
            w.flags.add("storm")
        elif sc == "back":
            w.flags.update(("beat:chain", "hunt"))
        w.party[0].hp = 1
        world._held = ("Proving Ground", world.parse_map(GROUND))   # the one map the game holds
        w.load_map("Proving Ground", *GROUND_AT[sc])
        a.enter_world()
        a.redraw()
    elif sc in ("patrol", "ash", "tag", "pair", "ruin", "queen", "shade"):
        w.flags.update(("boss", "beat:vex", "beat:volta", "beat:brine", "beat:quill", "beat:sura", "beat:brack"))
        w.party[0] = Mon("Clawmaw", 60, w.rnd)
        if sc == "tag":
            w.flags.update(("beat:ash", "job:tags", "tag_a", "tag_b", "tag_c"))
        if sc == "pair":
            w.party = [Mon("Plodshell", 38, w.rnd), Mon("Hornback", 38, w.rnd)]
        if sc == "ruin":
            w.flags.update(("beat:cinder", "job:raise", "raise_clear", "raise_reed", "raise_wen", "raise_hands"))
        if sc == "queen":
            w.flags.add("beat:cinder")
        if sc == "shade":
            w.flags.add("beat:cinder")
            w.ng, w.past = 1, {"karma": 6}
            w.crew = [("Yipper", 20, ["Claw", "Lunge"]), ("Tinker", 22, ["Zap"])]
        w.load_map(*{"patrol": ("Char Hollow", 10, 4, "left"), "ash": ("Lookout", 5, 6, "up"),
                     "tag": ("Crane Yard", 18, 11, "down"),
                     "pair": ("Gatehouse", 5, 6, "up"), "ruin": ("Peebles", 14, 8, "down"),
                     "queen": ("Queen's Hollow", 5, 4, "up"), "shade": ("Peebles", 10, 13, "up")}[sc])
        a.enter_world()
        a.redraw()
        if sc in ("ash", "pair"):
            if sc == "ash":
                w.party[0].status = "burn"
            n = next(n for n in w.npcs if n["id"] == {"ash": "ash", "pair": "vane"}[sc])
            a.start_battle(w.trainer_team(n), n)
            a.run_q()
    elif sc in ("boss", "bossend", "vexend", "lose"):
        if sc == "boss":
            w.party += [Mon("Hornback", 10, w.rnd), Mon("Rattler", 9, w.rnd)]
        elif sc in ("bossend", "vexend"):   # one-shots everything: reaches the pages quickly
            w.party[0] = Mon("Clawmaw", 40, w.rnd)
        else:                           # a lone Lv2 critter: reaches the blackout quickly
            w.party[0] = Mon("Glowrat", 2, w.rnd)
        if sc == "bossend":             # the last boss: Marshal Cinder
            w.flags.update(("boss", "beat:vex", "beat:volta", "beat:brine", "storms", "beat:quill", "quill_open",
                            "beat:sura", "sura_both", "beat:brack", "beat:ash", "ash_watch", "beat:rook", "rook_out",
                            "beat:vane", "vane_gate"))
            w.party[0] = Mon("Clawmaw", 60, w.rnd)
            w.load_map("War Room", 5, 6, "up")
        else:
            w.load_map("Brush Creek", 5, 6, "up")
        a.enter_world()
        n = next(n for n in w.npcs if n["id"] == ("cinder" if sc == "bossend" else "vex"))
        a.q.append(("do", a.start_battle, w.trainer_team(n), n))
        a.run_q()
    elif sc in ("gate", "north", "volta", "medic", "trader", "door", "wren"):
        if sc != "gate":
            w.flags.update(("boss", "beat:vex"))
        if sc == "volta":
            w.party += [Mon("Ramshack", 13, w.rnd), Mon("Glazard", 13, w.rnd), Mon("Hornback", 13, w.rnd)]
        if sc == "wren":                # one-shots her team: reaches the lesson quickly
            w.party[0] = Mon("Clawmaw", 40, w.rnd)
        w.party[0].hp = 1
        if sc == "trader":
            w.caps = 1000               # (a Pick-Me-Up costs 500: not the whole starting purse)
        w.load_map(*{"gate": ("Brush Creek", 6, 1, "up"), "north": ("Brush Creek", 6, 1, "up"),
                     "volta": ("Hillsboro", 6, 6, "up"), "medic": ("Hillsboro Clinic", 5, 3, "up"),
                     "trader": ("Hillsboro Store", 3, 3, "up"), "door": ("Hillsboro", 2, 5, "up"),
                     "wren": ("Route 73", 6, 18, "up")}[sc])
        a.enter_world()
        a.redraw()
    elif sc == "aim":
        w.flags.update(("boss", "beat:vex", "aim"))
        w.load_map("Route 73", 2, 9, "down")
        a.enter_world()
        a.start_battle([w.make_wild("Plodshell", 11)], None)
        a.bt.e.st["eva"] = -6           # an aimed shot (7 in 8) lands 255 times in 256, whatever else drew
        a.run_q()
    elif sc == "party":
        w.party += [Mon("Glowrat", 4, w.rnd), Mon("Scorpling", 6, w.rnd)]
        w.own("Glowrat")
        w.own("Scorpling")
        w.party[1].hp = 3
        w.party[2].status = "poison"
        w.load_map("Route 41", 6, 20, "up")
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
            w.load_map("Route 41", 2, 2, "down")
            a.enter_world()
            m = w.make_wild("Glowrat", 3)
            m.hp = 1
            a.q.append(("do", a.start_battle, [m], None))
            a.run_q()
    elif sc == "oom":
        w.load_map("Route 41", 2, 2, "down")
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
        w.load_map("Route 41", 2, 2, "down")
        a.enter_world()
        a.q.append(("do", a.start_battle, [w.make_wild("Glowrat", 3)], None))
        a.run_q()
    return True


_shown = None
_at = None


def run(vm):
    global _shown, _at, _slow
    if _app is not None:
        _app.tick()
        if _slow:
            from time import sleep
            sleep(0.005)
            _slow -= 1
        pg = (_app.mode, _app.page)     # transcript of every text page, for checking flows
        if pg != _shown:
            _shown = pg
            if _app.page:
                from gc import mem_alloc  # heap in use when the page shows (64-bit sim sizes)
                if _app.sheet is None:
                    print("[page]", _app.mode, "|", " / ".join(_app.page), "| heap", mem_alloc())
                else:                   # a full page: a line for each paragraph, with its speaker
                    who = _app.sheet[1] + ": " if any(_app.sheet[2:]) else ""
                    for para in "\n".join(_app.page).split("\n\n"):
                        para = para.replace("\n", " ")
                        print("[page]", _app.mode, "|", (para if para.startswith(who) else who + para), "| heap", mem_alloc())
            else:
                print("[mode]", _app.mode)
        w = _app.w                      # ...and of every cell stood on, for checking where a walk led
        at = getattr(w, "map", None) and (w.map, w.px, w.py)      # (none while a link battle is on)
        if at != _at:
            _at = at
            if at:
                print("[at] %s %d,%d" % at)


def stop(vm):
    global _app
    from gc import collect
    if _app is not None:
        try:
            _app.stop()
            from dbound import blackbox
            blackbox.line("exit")
        except Exception:
            pass
    _app = None
    collect()
