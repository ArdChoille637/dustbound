"""Storm season's content (v1.4) played on the real maps and dialogue: the roads each tier opens,
both chapters by fight and by talk, and all ten jobs with their endings."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from test_rpg_app import busy, new_app, start, tick, drive, text
from dbound import data, talk
from dbound.mon import Mon

SIDES = {"up": (0, 1), "down": (0, -1), "left": (1, 0), "right": (-1, 0)}      # stand here, face that way


def game(*flags, lead=("Gilla", 60), at=("Hillsboro", 6, 9, "up")):
    """The app standing somewhere on the real maps, with these flags and a critter that wins."""
    a = new_app()
    w = start(a, *at, lead=lead)
    w.flags.update(flags)
    a.check_mail(False)
    return a, w


def meet(a, where, who, *picks):
    """Walk up to npc `who`, press A and pick these answers. -> everything said."""
    w = a.w
    w.load_map(where, 1, 1, "down")
    n = next(n for n in w.npcs if n["id"] == who)
    for face, (dx, dy) in SIDES.items():
        x, y = n["x"] + dx, n["y"] + dy
        if 0 <= x < w.w and 0 <= y < w.h and not w.blocked(x, y):
            break
    else:
        raise AssertionError("nobody can stand beside " + who)
    w.load_map(where, x, y, face)
    a.enter_world()
    a.seen.clear()
    tick(a, "a")
    assert drive(a, picks) == [], "%s left picks over" % who
    assert a.mode == "world", a.mode
    return text(a)


def read(a, list_id, tid, *picks):
    """Open entry tid of a terminal or the dex and pick these answers."""
    a.mode = "term"
    a.sel["ix"] = 0
    a.ix_load(list_id)
    i = [e[0] for e in a.ix].index(tid)
    a.sel["ix"] = i
    a.seen.clear()
    a.ix_open("TERMINAL")
    a.seen.append(a.page or [])
    assert drive(a, picks) == []
    a.mode = "world"
    return text(a)


def listed(a, list_id):
    a.mode = "term"
    a.ix_load(list_id)
    a.mode = "world"
    return [e[0] for e in a.ix]


def roads(w, here):
    """The maps this one's exits let you into right now."""
    w.load_map(here, 1, 1, "down")
    return {to[0] for to in w.m["warps"].values() if len(to) < 5 or talk.test(w, to[4])}


# ---------------------------------------------------------------- the roads after a boss
def test_the_road_east_opens_with_volta_and_forks_by_how_many_tries_she_took():
    a, w = game()
    assert "East Fork" not in roads(w, "Hillsboro")
    w.flags.add("beat:volta")
    assert "East Fork" in roads(w, "Hillsboro")
    for tier, want in ((1, {"Old Flume"}), (2, {"Old Flume", "Pipe Road"}), (3, {"Old Flume", "Pipe Road", "Culvert"})):
        w.stats["tier:volta"] = tier
        assert roads(w, "East Fork") - {"Hillsboro"} == want, tier
        assert "Three roads" in meet(a, "East Fork", "odell", "I'm off")
    w.stats["tier:volta"] = 1
    w.flags.add("beat:brine")
    assert len(roads(w, "East Fork")) == 4              # with the tank clear every gate stands open


def test_the_road_to_the_mesa_forks_by_how_many_tries_old_brine_took():
    a, w = game("beat:volta")
    assert "Spillway" not in roads(w, "Waterworks")
    w.flags.add("beat:brine")
    assert "Spillway" in roads(w, "Waterworks")
    for tier, n in ((1, 1), (2, 2), (3, 3)):
        w.stats["tier:brine"] = tier
        assert len(roads(w, "Spillway") - {"Waterworks"}) == n, tier
        assert "Three roads" in meet(a, "Spillway", "juno", "Thanks, Juno")
    w.stats["tier:brine"] = 1
    w.flags.add("beat:quill")
    assert len(roads(w, "Spillway")) == 4


# ---------------------------------------------------------------- chapter 3: the Waterworks
def test_the_valves_drain_the_tank_only_in_the_order_of_the_log():
    a, w = game("beat:volta")
    assert "BLUE" in read(a, "term_works", "works_log")
    assert "kicks" in meet(a, "Waterworks", "v_red", "Turn")
    assert "v2" not in w.flags and w.stats.get("tier:volta") is None
    meet(a, "Waterworks", "v_blue", "Turn")
    assert "kicks" in meet(a, "Waterworks", "v_green", "Turn")
    assert "v1" not in w.flags                           # and it starts over
    for v in ("v_blue", "v_red", "v_green"):
        meet(a, "Waterworks", v, "Turn")
    assert "drained" in w.flags
    w.load_map("Deep Tank", 6, 10, "up")
    assert not w.wet


def test_old_brine_can_be_fought_or_let_out():
    a, w = game("beat:volta")
    w.load_map("Deep Tank", 6, 10, "up")
    assert w.wet
    meet(a, "Deep Tank", "brine")                        # with the water up it does not wait to be asked
    assert "beat:brine" in w.flags and "passed:brine" not in w.flags and "storms" in w.flags
    b, w = game("beat:volta", "drained")
    before = w.karma
    meet(b, "Deep Tank", "brine", "Open the back gate")
    assert {"beat:brine", "passed:brine", "storms"} <= set(w.flags) and w.karma == before + 1
    assert w.tier("brine") == 1 and w.stats.get("trainer", 0) == 0
    w.load_map("Deep Tank", 6, 10, "up")
    assert not [n for n in w.npcs if n["id"] == "brine"]
    caps = w.caps
    assert "threw a punch" in read(b, "inbox", "tank_news") and w.caps == caps + 300
    assert "300" not in read(b, "inbox", "tank_news") and w.caps == caps + 300        # paid once


def test_old_brine_comes_back_to_be_snared_after_the_tower():
    a, w = game("beat:volta", "beat:brine", "storms", "drained")
    w.load_map("Deep Tank", 6, 10, "up")
    assert not [n for n in w.npcs if n["id"] == "brine"]
    w.flags.add("beat:quill")
    w.load_map("Deep Tank", 6, 10, "up")
    n = next(n for n in w.npcs if n["id"] == "brine")
    assert [t[:2] for t in w.trainer_team(n) and n["team2"]] == [("Brineback", 21)]
    a.start_battle(w.trainer_team(n), n)
    assert a.bt.rule is None
    w.flags.add("brine_home")
    w.load_map("Deep Tank", 6, 10, "up")
    assert not [n for n in w.npcs if n["id"] == "brine"]


# ---------------------------------------------------------------- chapter 4: Radio Hill
def test_quill_can_be_beaten_and_each_answer_about_the_tower_is_kept():
    for pick, flag, karma, caps in (("Everyone", "quill_open", 1, 0), ("Let Pell", "quill_left", 0, 0),
                                    ("Whoever pays", "quill_sold", -3, 500)):
        a, w = game("beat:volta", "beat:brine", "storms")
        w.karma = -3
        meet(a, "Relay Room", "quill", "Open the door", pick)
        assert {"beat:quill", flag} <= set(w.flags) and "end" not in w.flags and w.has_note("lightning"), pick
        assert w.karma == -3 + karma and "relay_ask" in listed(a, "inbox")


def test_a_packed_bag_talks_quill_round_and_a_thin_one_does_not():
    a, w = game("beat:volta", "beat:brine", "storms")
    said = meet(a, "Relay Room", "quill", "[Go-bag]", "Open the door", "Everyone")
    assert "good wishes" in said and "passed:quill" not in w.flags
    a, w = game("beat:volta", "beat:brine", "storms")
    for it in ("Canteen", "Lamp", "Whistle", "Radio"):
        w.bag[it] = 1
    meet(a, "Relay Room", "quill", "[Go-bag]")
    assert {"beat:quill", "passed:quill"} <= set(w.flags)
    assert "quill_after" in listed(a, "inbox")           # who the warnings belong to can be settled
    meet(a, "Relay Room", "quill", "Let Pell")           # to his face or over the dex
    assert "quill_left" in w.flags and "quill_after" not in listed(a, "inbox")


# ---------------------------------------------------------------- the jobs
def test_the_go_bag_fills_one_job_at_a_time():
    a, w = game(at=("Peebles", 4, 9, "left"))
    pack = lambda: meet(a, "Peebles", "oldtimer", "What should a courier pack", "careful")  # noqa: E731
    pack()
    assert "job:gobag" in w.flags
    assert "No canteen" in pack()
    for it in ("Whistle", "Canteen", "Med Tin"):
        w.bag[it] = 1
    assert "lamp" in pack() and w.bag["Lamp"] == 1 and "lamp" in w.flags and "done:gobag" not in w.flags
    w.bag["Radio"] = 1
    pack()
    assert "done:gobag" in w.flags


def test_tam_is_found_where_he_was_last_seen_or_sent_home_alone():
    a, w = game()
    meet(a, "Peebles", "bea", "Where did you see", "I'll go")
    meet(a, "Route 41", "tam", "Walk with me")
    meet(a, "Peebles", "bea")
    assert "done:stayput" in w.flags and w.bag["Whistle"] == 1 and w.has_note("plan")
    a, w = game()
    meet(a, "Peebles", "bea", "I'll go")
    meet(a, "Route 41", "tam", "Off you go")
    meet(a, "Peebles", "bea")
    assert "drawer" not in meet(a, "Peebles", "bea")
    assert "fail:stayput" in w.flags and not w.bag.get("Whistle") and w.has_note("plan")
    meet(a, "Cistern", "sol")                            # the bag can still be filled
    assert w.bag["Whistle"] == 1


def test_moes_shack_is_cleaned_wet_or_dry_and_opens_his_claim():
    for pick, sick in (("Bleach", False), ("Sweep", True)):
        a, w = game("beat:sal", "beat:moe")
        assert "Moe's Claim" not in roads(w, "Route 41")
        meet(a, "Route 41", "moe", "Want a hand", pick)
        assert "done:ratmess" in w.flags and w.has_note("droppings")
        assert bool(w.party[0].status) == sick
        assert "Moe's Claim" in roads(w, "Route 41")


def test_the_water_run_goes_wrong_through_the_wash_and_right_by_the_road():
    a, w = game("beat:vex", "beat:volta")
    read(a, "inbox", "well_low", "haul")
    assert "job:waterrun" in w.flags
    hp = w.party[0].hp
    meet(a, "Hillsboro", "rusk", "Take the creek")
    assert "cans" not in w.flags and w.party[0].hp < hp
    meet(a, "Hillsboro", "rusk", "Take the road")
    assert "cans" in w.flags and w.map == "Peebles"
    meet(a, "Cistern", "sol")
    assert "done:waterrun" in w.flags and "cans" not in w.flags and w.bag["Canteen"] == 1


def test_the_well_ledger_can_be_nailed_up_sold_or_burnt():
    for pick, flag in (("Nail it", "ledger_out"), ("pay to lose", "ledger_sold"), ("Burn it", "ledger_burnt")):
        a, w = game("beat:volta", "pump_talk", "met_nettie", "bo_told", "ines_told", "beat:bo", "beat:ines")
        meet(a, "Town Hall", "nettie", "price of water", "Just looking")
        assert "job:ledger" in w.flags
        meet(a, "Route 73", "ines", "May I see that ledger", "Sleep well")
        assert "ledger_book" in w.flags
        meet(a, "Town Hall", "nettie", "price of water", pick)
        assert {"done:ledger", flag} <= set(w.flags)


def test_the_loose_clawmaw_is_beaten_or_led_home():
    a, w = game("beat:vex", "vex_exiled", at=("Peebles", 7, 9, "up"))
    read(a, "inbox", "chain_ask")
    w.bag["Trail Mix"] = 1
    meet(a, "Brush Creek", "maw", "raisins")
    assert {"done:chain", "passed:maw"} <= set(w.flags) and not w.bag.get("Trail Mix")
    a, w = game("beat:vex", "vex_exiled", "job:chain")
    meet(a, "Brush Creek", "maw", "Get ready")
    assert "done:chain" in w.flags and "passed:maw" not in w.flags


def test_bo_pays_for_three_parts_from_wild_machines():
    a, w = game("beat:vex", "beat:wren", "beat:bo", "echo:outread_bo")
    meet(a, "Route 73", "bo", "Need anything", "Deal")
    assert "job:boparts" in w.flags
    for i in range(4):                                  # (the fourth drops nothing)
        a.start_battle([Mon("Tincrab", 5, w.rnd)], None)
        a.run_q()
        drive(a)
    assert w.stats["parts"] == 3
    caps = w.caps
    meet(a, "Route 73", "bo", "Need anything", "Caps, please")
    assert "done:boparts" in w.flags and w.caps == caps + 350


def test_a_bounty_pays_once_for_each_poster_taken():
    a, w = game("beat:vex", "beat:volta", "beat:brine", "storms")
    board = lambda *p: read(a, "term_hall", "bounty_board", *(p + ("Step away",)))    # noqa: E731
    for poster, where, who in (("Old Grudge", "Route 73", "grudge"), ("Greenback", "Old Flume", "greenback"),
                               ("Undertow", "Bottom Road", "undertow")):
        w.load_map(where, 1, 1, "down")
        assert not [n for n in w.npcs if n["id"] == who]
        board(poster)
        caps = w.caps
        meet(a, where, who)
        assert w.caps >= caps + 150, who
        w.load_map("Hillsboro", 6, 9, "up")
        w.load_map(where, 1, 1, "down")
        assert not [n for n in w.npcs if n["id"] == who], who
    board()
    assert "done:bounty" in w.flags
    board("Greenback")                                  # and again, snared this time
    w.load_map("Old Flume", 1, 13, "up")
    n = next(n for n in w.npcs if n["id"] == "greenback")
    a.start_battle(w.trainer_team(n), n)
    a.run_q()
    while a.mode != "battle" or a.bstate != "menu" or busy(a):
        tick(a, "a" if a.page is not None else None)
    caps = w.caps
    a.bt.e.mon.hp = 1
    a.bt.e.mon.status = "sleep"
    a.bt.rnd = lambda k: 0
    w.bag["Snare"] = 1
    a.bt.use_item("Snare")
    assert a.bt.result == "caught"
    a.end_battle()
    a.run_q()
    drive(a)
    assert w.caps == caps + 300 and "hunt_b" not in w.flags


def test_the_second_census_waits_for_sixteen_kinds():
    a, w = game("beat:vex", "done:census")
    read(a, "term_clinic", "census_desk", "Sixteen it is")
    assert "job:census2" in w.flags and "census_more" not in listed(a, "inbox")
    w.flags.update("own:" + sp for sp in data.DEX[:16])
    assert "census_more" in listed(a, "inbox")
    read(a, "term_clinic", "census_desk")
    assert "done:census2" in w.flags and "census_more" not in listed(a, "inbox")


def test_three_relay_boxes_bring_back_the_courier_post():
    a, w = game("beat:vex", "beat:volta", "beat:brine", "beat:quill", "quill_open", "end")
    assert "post" not in listed(a, "term_mesa")
    assert "Dead" in meet(a, "East Fork", "relay_a")
    read(a, "inbox", "relay_ask", "I'll see")
    for where, who in (("East Fork", "relay_a"), ("Spillway", "relay_b"), ("Route 73", "relay_c")):
        assert "done:relayline" not in w.flags
        meet(a, where, who)
    assert "done:relayline" in w.flags and w.stats["relays"] == 3
    for term, pick, town in (("term_mesa", "Peebles", "Peebles"), ("term_clinic", "Hillsboro", "Hillsboro"),
                             ("term_mesa", "Further out", "Hilltop Camp")):
        read(a, term, "post", *((pick, town) if pick != town else (pick,)))
        assert w.map == town and not w.blocked(w.px, w.py)


def test_no_trainer_who_walks_up_to_you_shuts_a_way_out():
    """A beaten trainer stays where they stopped until you leave: wherever that is, every exit that
    was open must stay open from where you stand."""
    from dbound.world import DIRS, World, all_maps
    a, _ = game()
    for name, m in all_maps().items():
        for wet in (False, True) if "flood" in m else (False,):
            w = World(seed=5)
            w.load_map(name, 0, 0, "up")
            w.npcs = [dict(n) for n in m["npcs"]]
            w.lay(wet)

            def reach(x, y):
                seen, todo = {(x, y)}, [(x, y)]
                while todo:
                    cx, cy = todo.pop()
                    for d, (dx, dy) in DIRS.items():
                        nx, ny = cx + dx, cy + dy
                        if w.tile(nx, ny) == " v<>"["udlr".find(d[0])]:
                            nx, ny = nx + dx, ny + dy
                        t = w.tile(nx, ny)
                        if (nx, ny) not in seen and (t == "L" or data.TILES[t][1] and not w.npc_at(nx, ny)):
                            seen.add((nx, ny))
                            todo.append((nx, ny))
                return seen
            for n in [n for n in w.npcs if "team" in n]:
                dx, dy = DIRS[n["face"]]
                ox, oy = n["x"], n["y"]
                for k in range(1, n.get("sight", 3) + 1):
                    x, y = ox + dx * k, oy + dy * k
                    if not data.TILES[w.tile(x, y)][1] or w.npc_at(x, y):
                        break
                    before = reach(x, y)
                    n["x"], n["y"] = x - dx, y - dy
                    cut = {e for e in m["warps"] if e in before} - reach(x, y)
                    n["x"], n["y"] = ox, oy
                    assert not cut, (name, wet, n["id"], (x, y), cut)


def test_pells_radio_can_be_had_before_the_tower_and_after_it():
    a, w = game("beat:volta", "beat:brine", "storms")
    meet(a, "Pell's Place", "pell", "Do you have a radio", "I'll talk to him")
    assert w.bag["Radio"] == 1 and w.has_note("texts")
    meet(a, "Pell's Place", "pell", "I'll talk to him")
    assert "Do you have a radio?" not in text(a)
    a.open_talk("pell", None, None, head=("", "", "", ""))
    a.run_q()
    while a.page is not None or a.q:
        tick(a, "a")
    assert not [c for c in a.tk.shown if "radio?" in c[2]]              # one a courier
    a, w = game("beat:volta", "beat:brine", "storms", "beat:quill", "quill_left", "met_pell")
    meet(a, "Pell's Place", "pell")
    assert w.bag["Radio"] == 1
    meet(a, "Pell's Place", "pell")
    assert w.bag["Radio"] == 1


def test_tam_answers_once():
    for pick, flag, karma in (("Off you go", "tam_alone", -1), ("Walk with me", "tam_found", 0)):
        a, w = game("job:stayput")
        w.load_map("Route 41", 2, 13, "left")
        a.enter_world()
        for picks in ((pick,), (), ()):
            tick(a, "a")
            assert drive(a, picks) == []
        assert w.karma == karma and flag in w.flags and len({"tam_alone", "tam_found"} & set(w.flags)) == 1


def test_sixteen_kinds_is_a_new_message_even_to_someone_who_read_the_first():
    a, w = game("beat:vex", "job:census")
    w.flags.update("own:" + sp for sp in data.DEX[:8])
    read(a, "inbox", "census_ready")
    w.flags.update(("done:census", "job:census2"))
    a.check_mail(False)
    before = a.mail
    w.flags.update("own:" + sp for sp in data.DEX[:16])
    a.check_mail(False)
    assert a.mail == before + 1


def test_every_job_has_a_line_for_each_state():
    a, w = game()
    ids = [e[0] for e in talk.index(talk_block("jobs", a), w)]
    for j in ids:
        for flags in ({"job:" + j}, {"job:" + j, "done:" + j, "echo:moe_wet", "passed:maw", "ledger_out"}):
            w.flags = type(w.flags)(flags)
            assert read_job(a, j).strip(), (j, flags)


def talk_block(name, a):
    from dbound.converse import TALK
    return TALK.block(a.vm.storage, name)


def read_job(a, j):
    a.seen.clear()
    a.open_talk(j, None, None, head=("JOBS", "", "", ""))
    a.run_q()
    a.seen.append(a.page or [])
    drive(a)
    return text(a)


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_") and getattr(f, "__module__", "") == __name__:
            f(); n += 1
    print(n, "season tests passed")
