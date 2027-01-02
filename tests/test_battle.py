import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "apps"))
from dbound import data, world
from dbound.book import FileCard
from dbound.mon import Mon, exp_for

world.mount(FileCard())         # the maps come from apps/dbound/maps.txt
MAPS = world.all_maps()
from dbound.battle import Battle, PLAYER, ENEMY, STRUGGLE, mult


class Seq:
    """Deterministic rnd(n): cycles through given raw values, clamped to n-1."""
    def __init__(self, vals):
        self.v = list(vals); self.i = 0
    def __call__(self, n):
        x = self.v[self.i % len(self.v)]; self.i += 1
        return min(x, n - 1)


class Lcg:
    def __init__(self, s=1): self.s = s
    def __call__(self, n):
        self.s = (self.s * 1103515245 + 12345) & 0x7FFFFFFF
        return (self.s >> 8) % n


def mon(sp, lv, dv=8):
    return Mon(sp, lv, dvs=(dv, dv, dv, dv, dv))


def test_every_item_is_listed_once_and_ids_are_unique():
    assert sorted(data.BAG) == sorted(data.ITEMS) and len(set(data.BAG)) == len(data.BAG)
    assert all(it in data.ITEMS for it in data.SHOP)
    ids = [n["id"] for m in MAPS.values() for n in m["npcs"]]
    assert len(ids) == len(set(ids)), ids


def test_revive_and_ap_items():
    data.ITEMS["Test Rev"] = (500, "revive", 50, "test")
    data.ITEMS["Test AP"] = (400, "ap", 5, "test")
    try:
        a, b = mon("Gilla", 10), mon("Burrowl", 10)
        bt = Battle([a, b], [mon("Glowrat", 3)], lambda n: 0, bag={"Test Rev": 1, "Test AP": 2})
        bt.start()
        b.hp = 0
        assert bt.use_item("Test AP", 0) == [("text", "It won't have any effect.")]   # nothing spent
        ev = bt.use_item("Test Rev", 1)
        assert ev[0] == ("text", "Used Test Rev.") and b.hp == b.maxhp * 50 // 100 and not b.fainted
        assert bt.bag["Test Rev"] == 0 and bt.used == {"Test Rev": 1}
        assert any(e[0] == "text" and "back on its feet" in e[1] for e in ev)
        a.pp = [0] * len(a.moves)
        bt.use_item("Test AP", 0)
        assert a.pp == [min(5, data.MOVES[m][3]) for m in a.moves] and bt.bag["Test AP"] == 1
        assert bt.use_item("Test Rev", 1) == [("text", "You have no Test Rev.")]
        c = mon("Tinker", 10)
        c.hp = 0
        c.revive(1)                             # 1 % of a small max HP still brings it back
        assert c.hp == 1
        c.pp[0] = 0
        assert c.restore_ap(99) and c.pp == [data.MOVES[m][3] for m in c.moves] and not c.restore_ap(99)
    finally:
        del data.ITEMS["Test Rev"], data.ITEMS["Test AP"]


def test_data_integrity():
    from dbound.ui import pages
    sets = {"beat:" + n["id"] for m in MAPS.values() for n in m["npcs"] if "team" in n}
    sets |= {n["flag"] for m in MAPS.values() for n in m["npcs"] if n.get("flag")}   # flags a win sets
    trees = {w[1:] for ln in open(os.path.join(os.path.dirname(__file__), "..", "apps", "dbound", "talk.txt")) if ln[:1] == "!" for w in ln.split() if w[:1] == "+"}
    for name, m in MAPS.items():
        assert len({len(r) for r in m["rows"]}) == 1, name
        for r in m["rows"]:
            for ch in r:
                assert ch in data.TILES, (name, ch)
        for (x, y), wp in m["warps"].items():
            dst, dx, dy, f = wp[:4]
            assert dst in MAPS and f in ("up", "down", "left", "right"), (name, wp)
            assert data.TILES[m["rows"][y][x]][1] or (x, y) in m.get("locks", ()), (name, x, y)                 # you can stand on the warp
            assert data.TILES[MAPS[dst]["rows"][dy][dx]][1], (name, dst, dx, dy)
            assert (dx, dy) not in MAPS[dst]["warps"], (name, wp)         # ... and arrive beside it
            assert all((n["x"], n["y"]) != (dx, dy) for n in MAPS[dst]["npcs"]), (name, wp)
            assert len(wp) == 4 or (len(wp) == 6 and isinstance(wp[4], str) and wp[5]), (name, wp)
            for t in (wp[4].split() if len(wp) > 4 else ()):                    # a gate nobody can open:
                assert any(c in t for c in "<>=.|!") or t in sets or t in trees or t[:5] == "done:", (name, wp)   # a flag no win sets
        assert sum(w for w, _, _ in m["wild"]) in (0, 100), name
        assert bool(m["wild"]) == (m["rate"] > 0), name        # a table needs a rate to be met at all,
        assert not m["wild"] or any(ch in r for r in m["rows"] for ch in m.get("den", ",")[0]), name     # and scrub to be met in
        assert not m.get("wild_post") or sum(w for w, _, _ in m["wild_post"]) == 100, name
        for _, sp, lv in list(m["wild"]) + list(m.get("wild_post", ())):
            assert sp in data.SPECIES and 1 <= lv <= 100, (name, sp, lv)
        for (x, y), it in m["items"].items():
            assert it in data.ITEMS or (it.startswith("note:") and it[5:] in [n[0] for n in data.NOTES]), (name, it)
            assert data.TILES[m["rows"][y][x]][1], (name, it)
        for n in m["npcs"]:
            for e in n.get("team", []):
                assert e[0] in data.SPECIES and 1 <= e[1] <= 100, (name, e)
                for mv in (e[2] if len(e) > 2 else ()):
                    assert mv in data.MOVES, (name, e)
                assert len(e) < 3 or 1 <= len(e[2]) <= 4, (name, e)
            if "heals" in n:
                assert n["heals"][0] in data.ITEMS and data.ITEMS[n["heals"][0]][1] == "heal"
            assert all(it in data.ITEMS for it in n.get("stock", ())), (name, n["id"])
            if n.get("role") in ("doc", "shop"):    # their name starts lines: "Doc: Good as new."
                assert len(n["name"]) <= 7, n["name"]
            assert all(isinstance(p, list) and 1 <= len(p) <= 3 for p in n.get("ending", ())), n["id"]
    for sp, s in data.SPECIES.items():
        for _, mv in data.learnset(sp):
            assert mv in data.MOVES, (sp, mv)
        assert all(t in data.TYPES for t in s[0])
    for it, v in data.ITEMS.items():
        assert len(pages(v[3])) == 1, it                 # the bag shows a description on one page


def test_stats_gen1_formula():
    m = mon("Gilla", 5)   # HP: (45+8)*2*5//100 + 5 + 10 = 5+15 = 20
    assert m.maxhp == (45 + 8) * 2 * 5 // 100 + 15
    assert m.str == (52 + 8) * 2 * 5 // 100 + 5
    assert m.moves == ["Tailsweep", "Hide Up"]


def test_hp_dv_from_low_bits():
    m = Mon("Yipper", 5, rnd=Seq([1, 0, 1, 1]))
    assert m.dvs == (0b1011, 1, 0, 1, 1)


def test_damage_matches_hand_computed():
    a, t = mon("Yipper", 10), mon("Hornback", 10)
    b = Battle([a], [t], Seq([255]))     # rnd 255 -> max roll, no crit (255 >= agi/2)
    dmg, e10 = b.damage(a, b.p, t, b.e, data.FERAL, 40, crit=False)
    base = (2 * 10 // 5 + 2) * 40 * a.str // t.end // 50 + 2
    base += base // 2                     # STAB (Yipper is FERAL)
    assert e10 == 10 and dmg == base * 255 // 255


def test_type_chart_and_immunity():
    a, t = mon("Rattler", 10), mon("Tinker", 10)
    b = Battle([a], [t], Seq([255]))
    dmg, e10 = b.damage(a, b.p, t, b.e, data.VENOM, 60, False)
    assert (dmg, e10) == (0, 0)
    a2, t2 = mon("Hornback", 10), mon("Yipper", 10)
    b2 = Battle([a2], [t2], Seq([255]))
    _, e = b2.damage(a2, b2.p, t2, b2.e, data.GRIT, 70, False)
    assert e == 20


def test_crit_doubles_level():
    a, t = mon("Yipper", 10), mon("Gilla", 10)
    b = Battle([a], [t], Seq([255]))
    n, _ = b.damage(a, b.p, t, b.e, data.FERAL, 40, False)
    c, _ = b.damage(a, b.p, t, b.e, data.FERAL, 40, True)
    assert c > n                              # level doubled (~1.45x at low levels, Gen-1 "+2" term)
    b.e.st["def"] = 6                         # +6 END: normal hits shrink, crits ignore stages
    n6, _ = b.damage(a, b.p, t, b.e, data.FERAL, 40, False)
    c6, _ = b.damage(a, b.p, t, b.e, data.FERAL, 40, True)
    assert n6 < n and c6 == c


def test_stage_table():
    assert mult(0) == 100 and mult(-6) == 25 and mult(6) == 400 and mult(2) == 200


def test_catch_easier_at_low_hp():
    def rate(hp_frac, seed):
        rng = Lcg(seed); n = 0
        for _ in range(400):
            t = mon("Scorpling", 5)
            t.hp = max(1, t.maxhp * hp_frac // 100)
            b = Battle([mon("Gilla", 5)], [t], rng)
            n += b.catch_roll(t, 12)[0]
        return n
    assert rate(10, 3) > rate(100, 3)


def test_catch_always_when_asleep_and_lucky():
    t = mon("Clawmaw", 20)
    b = Battle([mon("Gilla", 5)], [t], Seq([3]))
    t.status = "sleep"
    assert b.catch_roll(t, 12)[0]


def test_full_wild_battle_to_win_and_exp():
    p, e = mon("Hornback", 12), mon("Glowrat", 3)
    b = Battle([p], [e], Lcg(5))
    b.start()
    x0 = p.exp
    for _ in range(30):
        b.fight(0)
        if b.result:
            break
    assert b.result == "win" and p.exp > x0


def test_trainer_sends_next_and_pays():
    trainer = {"name": "T", "reward": 20}
    p = mon("Hornback", 30)
    b = Battle([p], [mon("Yipper", 3), mon("Yipper", 4)], Lcg(2), trainer=trainer)
    sent = 0
    for _ in range(40):
        ev = b.fight(0)
        sent += sum(1 for e in ev if e[:2] == ("send", ENEMY))
        if b.result:
            break
    assert b.result == "win" and sent == 1 and b.caps_won == 20 * 4


def test_lose_and_forced_switch():
    p1, p2 = mon("Glowrat", 2), mon("Glowrat", 2)
    b = Battle([p1, p2], [mon("Clawmaw", 30)], Lcg(9))
    for _ in range(10):
        b.fight(0)
        if b.need_switch or b.result:
            break
    assert b.need_switch and p1.fainted
    b.switch(1)
    assert b.p.active == 1 and not b.need_switch
    for _ in range(10):
        b.fight(0)
        if b.result:
            break
    assert b.result == "lose"


def test_poison_ticks_and_venom_immune():
    p, e = mon("Gilla", 10), mon("Yipper", 10)
    b = Battle([p], [e], Seq([0]))
    e.status = "poison"
    ev = []
    b.residual(ENEMY, ev)
    assert e.hp == e.maxhp - max(1, e.maxhp // 16)
    r = mon("Rattler", 10)
    b2 = Battle([p], [r], Seq([0]))
    ev = []
    b2.apply_effect(PLAYER, "poison", ev, secondary=False)
    assert r.status is None


def test_run_from_wild_not_trainer():
    b = Battle([mon("Yipper", 10)], [mon("Glowrat", 3)], Seq([0]))
    b.run()
    assert b.result == "run"
    b2 = Battle([mon("Yipper", 10)], [mon("Glowrat", 3)], Seq([0]), trainer={"name": "T"})
    b2.run()
    assert b2.result is None


def test_items_and_snare_consumed():
    p = mon("Gilla", 10); p.hp = 5
    bag = {"Stim": 1, "Snare": 1}
    b = Battle([p], [mon("Glowrat", 2)], Lcg(4), bag=bag)
    b.use_item("Stim")
    assert bag["Stim"] == 0 and p.hp >= 5 + 20 - 10   # healed, then maybe hit
    b.use_item("Snare")
    assert bag["Snare"] == 0


def test_level_up_learns_move():
    m = mon("Tinker", 8)
    msgs = m.gain_exp(exp_for(9) - m.exp)
    assert m.level == 9 and "Laser" in m.moves and any("learned Laser" in s for s in msgs)


def test_save_roundtrip():
    m = mon("Rattler", 7); m.hp = 3; m.status = "poison"
    n = Mon.from_dict(m.to_dict())
    assert (n.species, n.level, n.hp, n.status, n.moves, n.maxhp) == (m.species, m.level, 3, "poison", m.moves, m.maxhp)


def test_team_entries_take_moves():
    from dbound.mon import team
    t = team([("Hornback", 10, ["Rockfall", "Sandkick"]), ("Yipper", 5)], Lcg(1))
    assert t[0].moves == ["Rockfall", "Sandkick"] and t[0].pp == [15, 35]
    assert t[1].moves == ["Claw", "Snarl"]


def test_trainer_ai_prefers_super_effective():
    # Glowrat (RAD) gets no STAB from either move and both are 40-power physical, so only the type
    # chart separates them: GRIT hits FERAL x2, FERAL vs FERAL is x1.
    p = mon("Yipper", 10)
    e = Mon("Glowrat", 10, dvs=(8,) * 5, moves=["Claw", "Sandkick"])
    b = Battle([p], [e], Lcg(3), trainer={"name": "T"})
    assert b.ai_score("Sandkick") > b.ai_score("Claw")
    picks = [b.enemy_move() for _ in range(400)]
    assert picks.count("Sandkick") > 300      # best move 3 turns in 4, and often on the 4th


def test_trainer_ai_never_wastes_a_move_on_an_immune_foe():
    p = mon("Tinker", 10)                     # TECH: VENOM does nothing
    e = Mon("Rattler", 10, dvs=(8,) * 5, moves=["Barb", "Claw"])
    b = Battle([p], [e], Lcg(4), trainer={"name": "T"})
    assert all(b.enemy_move() == "Claw" for _ in range(300))
    w = Battle([p], [e], Lcg(4))              # wild critters still pick at random
    assert "Barb" in [w.enemy_move() for _ in range(50)]
    p = mon("Tincrab", 14)                    # TECH again, against a Claw too weak to estimate:
    e = Mon("Scorpling", 13, dvs=(8,) * 5, moves=["Neurotoxin", "Spit", "Claw", "Barb"])
    b = Battle([p], [e], Lcg(4), trainer={"name": "T"})
    b.e.st["atk"], b.p.st["def"] = -1, 1      # (an arms shot and a Hide Up: it does 1 to 4)
    assert b.estimate(ENEMY, "Claw") == 0 and b.ai_score("Claw") == 1      # a hit is still a hit
    assert all(b.enemy_move() == "Claw" for _ in range(300))
    for foe, sp, mv in (("Tinker", "Glowrat", "Irradiate"), ("Scorpling", "Rattler", "Spit")):
        e = Mon(sp, 12, dvs=(8,) * 5, moves=[mv])       # an attack whose poison cannot take (TECH,
        b = Battle([mon(foe, 12)], [e], Lcg(4), trainer={"name": "T"})      # VENOM) loses the bonus,
        est = b.estimate(ENEMY, mv)                                         # never the attack
        assert 0 < est < b.p.mon.hp and b.ai_score(mv) == est * data.MOVES[mv][2] // 100, (foe, mv)
        b = Battle([mon("Yipper", 12)], [e], Lcg(4), trainer={"name": "T"})
        assert b.ai_score(mv) > b.estimate(ENEMY, mv) * data.MOVES[mv][2] // 100, mv    # (FERAL: it pays)


def test_trainer_ai_skips_status_when_it_can_finish():
    p = mon("Yipper", 10); p.hp = 2
    e = Mon("Scorpling", 10, dvs=(8,) * 5, moves=["Neurotoxin", "Claw"])
    b = Battle([p], [e], Lcg(5), trainer={"name": "T"})
    assert b.ai_score("Neurotoxin") == 0 and b.ai_score("Claw") > 0
    p.hp = p.maxhp
    assert b.ai_score("Neurotoxin") > 0       # a healthy foe is worth stunning


def test_boss_heals_once_at_low_hp():
    tr = {"name": "Boss", "heals": ("Super Stim", 1)}
    p, e = mon("Gilla", 12), mon("Hornback", 10)
    b = Battle([p], [e], Seq([0]), trainer=tr)
    e.hp = e.maxhp // 5
    ev = []
    act = b.enemy_move()
    assert act == ("heal", "Super Stim")
    b.enemy_act(act, ev)
    assert b.heals_left == 0 and e.hp == min(e.maxhp, e.maxhp // 5 + 50)
    e.hp = 1
    assert not isinstance(b.enemy_move(), tuple)   # none left


def test_boss_heal_goes_before_the_players_move():
    tr = {"name": "Boss", "heals": ("Super Stim", 1)}
    p, e = mon("Yipper", 20), mon("Hornback", 10)
    b = Battle([p], [e], Seq([0, 255]), trainer=tr)  # (a Seq of only 0s would spin the 217..255 roll)
    e.hp = 3
    ev = b.fight(0)
    texts = [x[1] for x in ev if x[0] == "text"]
    assert texts[0] == "Boss used a Super Stim!"


def texts_of(ev):
    return [x[1] for x in ev if x[0] == "text"]


# ---- a double KO (engine:R4). The Seqs below are: hit, no crit, top damage roll. With no AP on
# either side nobody picks a move, so Struggle (and its recoil) is the only thing rolled.
def test_double_ko_with_nobody_left_standing_is_a_loss():
    for trainer in (None, {"name": "T", "reward": 25}):
        p, e = mon("Yipper", 10), mon("Glowrat", 5)
        p.pp, e.pp = [0] * len(p.pp), [0] * len(e.pp)
        p.hp = e.hp = 1
        x0 = p.exp
        b = Battle([p], [e], Seq([0, 255, 255]), trainer=trainer)
        ev = b.fight(0)                       # the Yipper is faster: its recoil takes it down too
        texts = texts_of(ev)
        assert p.fainted and e.fainted
        assert b.result == "lose" and b.caps_won == 0 and not b.need_switch
        assert p.exp == x0 and not any("EXP" in s for s in texts)
        assert not any("You beat" in s or "caps" in s for s in texts)
        assert texts[-2:] == ["No critters left to fight!", "The heat takes you..."]
        assert [x[1] for x in ev if x[0] == "faint"] == [ENEMY, PLAYER]


def test_double_ko_from_the_enemys_recoil_is_a_loss_too():
    p, e = mon("Hornback", 5), mon("Yipper", 10)
    e.pp = [0] * len(e.pp)
    p.hp = e.hp = 1
    b = Battle([p], [e], Seq([0, 255, 255]), trainer={"name": "T", "reward": 25})
    ev = b.fight(0)                           # the foe is faster and Struggles first
    assert p.fainted and e.fainted and p.pp[0] == data.MOVES[p.moves[0]][3]
    assert b.result == "lose" and b.caps_won == 0
    assert not any("You beat" in s or "caps" in s for s in texts_of(ev))


def test_double_ko_is_still_a_win_with_another_critter_standing():
    p, p2, e = mon("Yipper", 10), mon("Gilla", 5), mon("Glowrat", 5)
    p.pp, e.pp = [0] * len(p.pp), [0] * len(e.pp)
    p.hp = e.hp = 1
    b = Battle([p, p2], [e], Seq([0, 255, 255]), trainer={"name": "T", "reward": 25})
    ev = b.fight(0)
    assert p.fainted and e.fainted and not p2.fainted
    assert b.result == "win" and b.caps_won == 25 * 5 and not b.need_switch
    assert texts_of(ev)[-1] == "Yipper went down!" and ("text", "T pays up: 125 caps.") in ev
    # ...and one in the middle of a trainer's team goes on: next foe out, the player must switch
    p, p2, e, e2 = mon("Yipper", 10), mon("Gilla", 5), mon("Glowrat", 5), mon("Glowrat", 4)
    p.pp, e.pp = [0] * len(p.pp), [0] * len(e.pp)
    p.hp = e.hp = 1
    b = Battle([p, p2], [e, e2], Seq([0, 255, 255]), trainer={"name": "T", "reward": 25})
    ev = b.fight(0)
    assert b.result is None and b.need_switch and b.e.mon is e2 and ("send", ENEMY, e2.hp, e2.maxhp) in ev


# ---- status moves and the type chart (engine:R6)
def test_status_move_does_nothing_where_the_type_chart_says_no_effect():
    # VENOM has no effect on TECH, so Neurotoxin (VENOM, stun) can't stun a Tinker either.
    a = Mon("Rattler", 10, dvs=(8,) * 5, moves=["Neurotoxin", "Venom Fang"])
    t = mon("Tinker", 10)
    b = Battle([a], [t], Seq([0]))            # (every roll hits; a x0 never reaches the damage roll)
    ev = []
    b.use_move(PLAYER, "Neurotoxin", ev)
    assert t.status is None and a.pp[0] == 19     # the AP is spent all the same
    assert ev == [("text", "Rattler used Neurotoxin!"), ("text", "Wild Tinker shrugs it off.")]
    ev2 = []
    b.use_move(PLAYER, "Venom Fang", ev2)         # the same line a damaging VENOM move gets
    assert ev2[-1] == ev[-1] and t.hp == t.maxhp
    y = mon("Yipper", 10)                         # it still lands on everything else
    b = Battle([a], [y], Seq([0]))
    b.use_move(PLAYER, "Neurotoxin", [])
    assert y.status == "stun"
    b = Battle([a], [t], Seq([255]))              # and it can miss first, as a damaging move can
    ev = []
    b.use_move(PLAYER, "Neurotoxin", ev)
    assert ev[-1] == ("text", "But it missed!")


def test_trainer_ai_never_wastes_a_status_move_on_an_immune_foe():
    p = mon("Tinker", 10)
    e = Mon("Rattler", 10, dvs=(8,) * 5, moves=["Neurotoxin", "Claw"])
    b = Battle([p], [e], Lcg(6), trainer={"name": "T"})
    assert Battle.immune(p, "stun", data.VENOM) and not Battle.immune(p, "stun")
    assert b.ai_score("Neurotoxin") == 0 and b.ai_score("Claw") > 0
    assert all(b.enemy_move() == "Claw" for _ in range(300))
    y = mon("Yipper", 10)                         # against anything else it is still worth using
    b2 = Battle([y], [e], Lcg(6), trainer={"name": "T"})
    assert not Battle.immune(y, "stun", data.VENOM) and b2.ai_score("Neurotoxin") > 0
    assert "Neurotoxin" in [b2.enemy_move() for _ in range(200)]


def test_ai_and_engine_agree_on_status_immunity():
    # Every foe-targeting status move against every species: the engine's "shrugs it off" and
    # immune() say the same thing: VENOM (Neurotoxin) against TECH, and a burn against RAD (1.6).
    for sp in data.DEX:
        for mv in sorted(data.MOVES):
            mtype, power, _, _, eff, _ = data.MOVES[mv]
            if power or eff in ("def_up", "atk_up", "spd_up2", "heal_half"):
                continue
            t = mon(sp, 10)
            a = Mon("Yipper", 10, dvs=(8,) * 5, moves=[mv, "Claw"])
            b = Battle([t], [a], Seq([0]), trainer={"name": "T"})
            ev = []
            b.use_move(ENEMY, mv, ev)
            shrug = ev[-1] == ("text", "%s shrugs it off." % sp)
            assert shrug == Battle.immune(t, eff, mtype), (sp, mv)
            assert shrug == ((mtype == data.VENOM and data.TECH in t.types)
                             or (eff == "burn" and data.RAD in t.types)), (sp, mv)
            if shrug:
                assert t.status is None and not any(b.p.st.values()), (sp, mv)
                assert b.ai_score(mv) == 0, (sp, mv)


def test_status_immunity_follows_the_chart_and_spares_self_targeting_moves():
    # Only VENOM has a x0 today and no VENOM move lowers a stat or targets its user, so borrow
    # two for the test: pretend FERAL and TECH do nothing to SCALE.
    old = (data.CHART[data.FERAL][data.SCALE], data.CHART[data.TECH][data.SCALE])
    data.CHART[data.FERAL][data.SCALE] = data.CHART[data.TECH][data.SCALE] = 0
    try:
        g = mon("Gilla", 10)                                      # SCALE
        y = mon("Yipper", 10)
        b = Battle([g], [y], Seq([0]), trainer={"name": "T"})
        ev = []
        b.use_move(ENEMY, "Snarl", ev)                            # FERAL, lowers the foe's STR
        assert ev[-1] == ("text", "Gilla shrugs it off.") and b.p.st["atk"] == 0
        assert b.ai_score("Snarl") == 0
        t = Mon("Tinker", 13, dvs=(8,) * 5)                       # Overclock and Self-Repair: TECH
        b = Battle([g], [t], Seq([0]), trainer={"name": "T"})
        t.hp = t.maxhp // 2 + 1
        assert b.ai_score("Overclock") > 0                        # aimed at itself: still useful
        ev = []
        b.use_move(ENEMY, "Overclock", ev)
        assert b.e.st["spd"] == 2 and ev[-1] == ("text", "Foe Tinker's AGI rose sharply!")
        t.hp = 1
        b.use_move(ENEMY, "Self-Repair", ev)
        assert t.hp == 1 + t.maxhp // 2
    finally:
        data.CHART[data.FERAL][data.SCALE], data.CHART[data.TECH][data.SCALE] = old
    assert data.CHART[data.FERAL][data.SCALE] == 5 and data.CHART[data.TECH][data.SCALE] == 20


# ---- poison on the turns the player spends on something else (engine:R8). The foe has no AP
# in these, so it Struggles and a 255 makes it miss: only the poison changes anybody's HP.
def poison_setup(seq, hp=20):
    p, q, e = mon("Gilla", 10), mon("Hornback", 10), mon("Yipper", 10)
    p.status = q.status = "poison"
    p.hp = q.hp = hp
    e.pp = [0] * len(e.pp)
    b = Battle([p, q], [e], Seq(seq), bag={"Stim": 2, "Snare": 2, "Antidote": 1})
    return p, q, e, b


def test_player_poison_ticks_on_item_switch_failed_run_and_failed_catch():
    p, q, e, b = poison_setup([255])
    ev = b.use_item("Stim")                   # +20 to the full 30, then the venom
    assert p.hp == p.maxhp - 1 and ev[-2:] == [("hp", PLAYER, p.hp, p.maxhp), ("text", "Venom eats at Gilla!")]
    assert texts_of(ev)[-2] == "But it missed!" and b.result is None and not b.need_switch

    p, q, e, b = poison_setup([255])
    ev = b.switch(1)                          # the one coming in is poisoned: it ticks, the benched one doesn't
    assert q.hp == 20 - q.maxhp // 16 and p.hp == 20 and ev[-1] == ("text", "Venom eats at Hornback!")

    p, q, e, b = poison_setup([255])
    ev = b.run()                              # AGI 14 against 19 and a 255: no escape
    assert b.result is None and p.hp == 19 and ev[0] == ("text", "Couldn't get away!")
    assert ev[-1] == ("text", "Venom eats at Gilla!")

    p, q, e, b = poison_setup([255])
    ev = b.use_item("Snare")                  # a 255 is over the Yipper's catch rate
    assert b.result is None and b.bag["Snare"] == 1 and p.hp == 19
    assert ev[-1] == ("text", "Venom eats at Gilla!")

    p, q, e, b = poison_setup([255])
    e.status = "poison"                       # both sides tick once, the foe's first
    ev = b.use_item("Stim")
    assert texts_of(ev)[-2:] == ["Venom eats at Wild Yipper!", "Venom eats at Gilla!"]
    assert e.hp == e.maxhp - e.maxhp // 16 and p.hp == p.maxhp - 1


def test_no_poison_tick_on_a_catch_an_escape_a_cure_or_a_forced_switch():
    p, q, e, b = poison_setup([0])
    ev = b.use_item("Snare")                  # caught: the battle is over
    assert b.result == "caught" and p.hp == 20 and not any("Venom" in s for s in texts_of(ev))

    p, q, e, b = poison_setup([0])
    ev = b.run()                              # got away
    assert b.result == "run" and p.hp == 20 and len(ev) == 2

    p, q, e, b = poison_setup([255])
    ev = b.use_item("Antidote")               # cured before the tick
    assert p.status is None and p.hp == 20 and not any("Venom" in s for s in texts_of(ev))

    p, q, e, b = poison_setup([255], hp=1)
    b.use_item("Stim", 1)                     # (the venom downs the Gilla: see the next test)
    assert b.need_switch and q.hp == 21
    ev = b.switch(1)                          # the replacement comes in for free: no foe turn, no tick
    assert ev == [("send", PLAYER, 21, q.maxhp), ("text", "You're up, Hornback!")] and q.hp == 21


def test_poison_faint_on_such_a_turn_forces_a_switch_or_loses():
    p, q, e, b = poison_setup([255], hp=1)
    ev = b.use_item("Stim", 1)                # heal the benched one; the venom takes the Gilla
    assert p.fainted and b.need_switch and b.result is None
    assert ev[-5:] == [("hp", PLAYER, 0, p.maxhp), ("text", "Venom eats at Gilla!"), ("sfx", "faint"),
                       ("faint", PLAYER), ("text", "Gilla went down!")]
    assert b.switch(1)[0] == ("send", PLAYER, q.hp, q.maxhp) and b.p.mon is q and not b.need_switch

    p, q, e, b = poison_setup([255], hp=1)
    ev = b.switch(1)                          # the Hornback comes in at 1 HP and the venom takes it
    assert q.fainted and not p.fainted and b.need_switch and b.result is None
    assert texts_of(ev)[-2:] == ["Venom eats at Hornback!", "Hornback went down!"]

    for act in (lambda b: b.run(), lambda b: b.use_item("Snare")):
        p, q, e, b = poison_setup([255], hp=1)
        ev = act(b)                           # a failed escape, a failed catch: the same
        assert p.fainted and b.need_switch and b.result is None
        p, q, e, b = poison_setup([255], hp=1)
        q.hp = 0                              # with nobody on the bench the turn loses the battle
        ev = act(b)
        assert p.fainted and b.result == "lose" and not b.need_switch
        assert texts_of(ev)[-4:] == ["Venom eats at Gilla!", "Gilla went down!",
                                     "No critters left to fight!", "The heat takes you..."]
        assert [x[1] for x in ev if x[0] == "faint"] == [PLAYER]


def test_no_poison_tick_after_the_foe_ends_the_turn():
    # The foe knocks the poisoned critter out: one faint, no venom line for it afterwards.
    p, q, e, b = poison_setup([0, 0, 255, 255], hp=1)
    e.pp = [data.MOVES[m][3] for m in e.moves]            # (pick Claw, hit, no crit, top roll)
    ev = b.use_item("Stim", 1)
    assert p.fainted and b.need_switch
    assert [x[1] for x in ev if x[0] == "faint"] == [PLAYER] and not any("Venom" in s for s in texts_of(ev))
    # The foe's own poison finishes it: the battle is won, so the player's poison stays its hand.
    p, q, e, b = poison_setup([255])
    e.status, e.hp = "poison", 1
    ev = b.use_item("Stim")
    assert b.result == "win" and p.hp == p.maxhp and "Venom eats at Gilla!" not in texts_of(ev)
    # A double KO from the foe's Struggle on a failed escape: a loss (engine:R4), nothing after it.
    p, q, e, b = poison_setup([255, 0, 255, 255], hp=1)   # (no escape, then hit, no crit, top roll)
    q.hp, e.hp = 0, 1
    ev = b.run()
    assert p.fainted and e.fainted and b.result == "lose" and b.caps_won == 0
    assert [x[1] for x in ev if x[0] == "faint"] == [ENEMY, PLAYER] and not any("Venom" in s for s in texts_of(ev))


def test_poison_ticks_once_a_turn_in_a_fight_too():
    p, q, e, b = poison_setup([255])
    e.status = "poison"
    ev = b.fight(0)                           # both miss; each side's venom follows its own move
    assert p.hp == 19 and e.hp == e.maxhp - e.maxhp // 16
    assert sorted(s for s in texts_of(ev) if "Venom" in s) == ["Venom eats at Gilla!", "Venom eats at Wild Yipper!"]


# ---- Struggle and running out of AP
def test_player_with_no_ap_struggles_and_takes_recoil():
    p, e = mon("Hornback", 10), mon("Tinker", 10)
    p.pp = [0] * len(p.pp)
    b = Battle([p], [e], Seq([1, 0, 255, 255]))   # the Tinker picks Overclock; then hit, no crit, top roll
    ev = b.fight(1)                               # any slot: with no AP anywhere it is Struggle
    dmg = (2 * 10 // 5 + 2) * 50 * p.str // e.end // 50 + 2      # power 50, no type: no STAB, no chart
    assert e.hp == e.maxhp - dmg and p.hp == p.maxhp - dmg // 2 and p.pp == [0, 0]
    texts = texts_of(ev)
    assert "Hornback used Struggle!" in texts and texts[-1] == "Hornback is hit with recoil!"
    assert ("sfx", "hit") in ev and ev[-2] == ("hp", PLAYER, p.hp, p.maxhp)


def test_a_move_with_no_ap_costs_no_turn_and_a_used_one_costs_one_ap():
    p, e = mon("Yipper", 10), mon("Glowrat", 3)
    rng = Seq([255])                              # (everything misses)
    b = Battle([p], [e], rng)
    full = list(p.pp)
    p.pp[0] = 0
    assert b.fight(0) == [("text", "No AP left for that move!")]
    assert rng.i == 0 and e.pp == [35, 25]        # nothing was rolled: the foe did not get a turn
    ev = b.fight(2)
    assert p.pp == [0, full[1], full[2] - 1]      # spent even though it missed
    assert "Yipper used Lunge!" in texts_of(ev) and e.hp == e.maxhp


def test_enemy_with_no_ap_struggles():
    for trainer in (None, {"name": "T"}):
        p, e = mon("Gilla", 10), mon("Yipper", 10)
        e.pp = [0] * len(e.pp)
        b = Battle([p], [e], Seq([0, 255, 255]), trainer=trainer)
        assert b.enemy_move() == STRUGGLE
        ev = []
        b.enemy_act(STRUGGLE, ev)
        dmg = (2 * 10 // 5 + 2) * 50 * e.str // p.end // 50 + 2
        assert p.hp == p.maxhp - dmg and e.hp == e.maxhp - dmg // 2 and e.pp == [0, 0, 0]
        assert ev[0] == ("text", "%s used Struggle!" % b.name(ENEMY))
        assert ev[-1] == ("text", "%s is hit with recoil!" % b.name(ENEMY))
        e.pp[1] = 3                               # one move with AP left: it is the only choice
        b.rnd = Lcg(7)
        assert all(b.enemy_move() == "Snarl" for _ in range(60))


# ---- sleep and stun
def test_sleep_turn_flow():
    p, e = mon("Yipper", 10), mon("Hornback", 10)
    b = Battle([p], [e], Seq([0, 255, 255, 99]))  # hit, no crit, top roll, no side effect
    e.status, e.sleep = "sleep", 2
    full = list(e.pp)
    ev = []
    b.use_move(ENEMY, "Sandkick", ev)
    assert ev == [("text", "Wild Hornback is out like a light.")] and (e.status, e.sleep) == ("sleep", 1)
    ev = []
    b.use_move(ENEMY, "Sandkick", ev)             # the turn it wakes up is lost as well
    assert ev == [("status", ENEMY), ("text", "Wild Hornback woke up!")] and e.status is None
    assert e.pp == full and p.hp == p.maxhp and b.rnd.i == 0
    ev = []
    b.use_move(ENEMY, "Sandkick", ev)             # only now does it act
    assert ev[0] == ("text", "Wild Hornback used Sandkick!") and e.pp[0] == full[0] - 1 and p.hp < p.maxhp


def test_sleep_lasts_one_to_seven_turns_and_does_not_stack():
    g = Mon("Glowrat", 10, dvs=(8,) * 5)          # knows Rad Haze
    for roll, turns in ((0, 1), (6, 7)):
        y = mon("Yipper", 10)
        b = Battle([g], [y], Seq([0, roll]))      # hit, then the length
        ev = []
        b.use_move(PLAYER, "Rad Haze", ev)
        assert (y.status, y.sleep) == ("sleep", turns) and ev[-1] == ("text", "Wild Yipper fell asleep!")
        ev = []
        b.use_move(PLAYER, "Rad Haze", ev)        # already asleep
        assert ev[-1] == ("text", "But it failed!") and y.sleep == turns
    y.sleep = 1                                   # a sleeper in a real turn: no move, no AP, the foe still acts
    b = Battle([y], [mon("Glowrat", 3)], Seq([255]))
    full = list(y.pp)
    texts = texts_of(b.fight(0))
    assert "Yipper woke up!" in texts and "Wild Glowrat used Irradiate!" in texts
    assert y.pp == full and not any(s.startswith("Yipper used") for s in texts)


def test_stun_turn_flow_and_speed():
    p, e = mon("Yipper", 10), mon("Gilla", 10)
    b = Battle([p], [e], Seq([62]))
    fast = b.eff_speed(b.p)
    p.status = "stun"
    assert fast == p.agi and b.eff_speed(b.p) == fast // 4
    full = list(p.pp)
    ev = []
    b.use_move(PLAYER, "Claw", ev)                # a 62 is under 63: it can't move, and spends no AP
    assert ev == [("text", "Yipper is stunned stiff!")] and p.pp == full and e.hp == e.maxhp
    b.rnd = Seq([63, 0, 255, 255])                # a 63 lets it act: then hit, no crit, top roll
    ev = []
    b.use_move(PLAYER, "Claw", ev)
    assert ev[0] == ("text", "Yipper used Claw!") and p.pp[0] == full[0] - 1 and e.hp < e.maxhp
    assert p.status == "stun"                     # it never wears off in battle
    # AGI 19 against 14, but stunned it moves second (the Gilla picks Hide Up, which rolls nothing)
    p, e = mon("Yipper", 10), mon("Gilla", 10)
    p.status = "stun"
    b = Battle([p], [e], Seq([1, 63, 0, 255, 255]))
    used = [s for s in texts_of(b.fight(0)) if " used " in s]
    assert used == ["Wild Gilla used Hide Up!", "Yipper used Claw!"]


# ---- accuracy
def test_accuracy_stage_math():
    def hits(move, roll, acc=0, eva=0):
        a, t = Mon("Glowrat", 10, dvs=(8,) * 5, moves=["Claw", "Lunge", "Rad Haze"]), mon("Yipper", 10)
        b = Battle([a], [t], Seq([roll, 255, 255]))   # the roll, then no crit and the top damage roll
        b.p.st["acc"], b.e.st["eva"] = acc, eva
        ev = []
        b.use_move(PLAYER, move, ev)
        return ("text", "But it missed!") not in ev

    def edge(move, thr, acc=0, eva=0):                # hits below the threshold, misses from it up
        return hits(move, thr - 1, acc, eva) and not hits(move, thr, acc, eva)
    assert edge("Claw", 255)                          # 100%: 255/256, the Gen-1 miss
    assert edge("Lunge", 95 * 255 // 100) and edge("Rad Haze", 60 * 255 // 100)
    assert edge("Claw", 255 * 66 // 100, acc=-1)      # one stage down: x0.66
    assert edge("Claw", 255 * 66 // 100, eva=1)       # the foe's evasion up is the same step
    assert edge("Claw", 255 * 66 // 100 * 66 // 100, acc=-1, eva=1)
    assert edge("Claw", 255 * 25 // 100, acc=-6) and edge("Claw", 255 * 25 // 100 * 25 // 100, acc=-6, eva=6)
    assert edge("Lunge", 95 * 255 // 100 * 66 // 100, acc=-1)
    assert edge("Lunge", 255, acc=1)                  # 242 x1.5 is capped at 255
    assert edge("Claw", 255, acc=6, eva=-6)


def test_self_targeting_moves_never_miss_and_dust_cloud_stacks():
    g, h = mon("Gilla", 10), mon("Hornback", 10)
    b = Battle([g], [h], Seq([255]))
    b.p.st["acc"] = -6
    ev = []
    b.use_move(PLAYER, "Hide Up", ev)             # no accuracy roll at all
    assert b.p.st["def"] == 1 and b.rnd.i == 0 and ev[-1] == ("text", "Gilla's END rose!")
    b = Battle([g], [h], Seq([0]))
    for n in range(1, 7):
        b.use_move(ENEMY, "Dust Cloud", [])
        assert b.p.st["acc"] == -n
    ev = []
    b.use_move(ENEMY, "Dust Cloud", ev)
    assert b.p.st["acc"] == -6 and ev[-1] == ("text", "Nothing happened!")


# ---- EXP
def test_exp_is_split_between_the_critters_that_fought():
    for trainer, total in ((None, 50 * 5 // 7), ({"name": "T"}, 50 * 5 // 7 * 15 // 10)):
        a, c, d = mon("Yipper", 10), mon("Gilla", 10), mon("Hornback", 10)
        e = mon("Glowrat", 5)                     # base EXP 50
        b = Battle([a, c, d], [e], Seq([255]), trainer=trainer)
        b.switch(1)                               # (the foe misses) Yipper and Gilla have both been out
        assert b.participants == {0, 1}
        x = [m.exp for m in (a, c, d)]
        e.hp = 0
        ev = []
        b.check_faints(ev)
        share = total // 2                        # the Hornback sat out: the bench gets half a share
        assert [m.exp - x[i] for i, m in enumerate((a, c, d))] == [share, share, share // 2]
        gained = [s for s in texts_of(ev) if "EXP" in s]
        assert gained == ["Yipper gained %d EXP!" % share, "Gilla gained %d EXP!" % share,
                          "The rest got %d EXP." % (share // 2)]
    assert total == 52                            # x1.5 from a trainer's critter


def test_exp_skips_the_fainted_and_starts_over_with_each_foe():
    a, c = mon("Yipper", 10), mon("Gilla", 10)
    e, e2 = mon("Glowrat", 5), mon("Glowrat", 5)
    b = Battle([a, c], [e, e2], Seq([255]), trainer={"name": "T"})
    b.switch(1)
    a.hp = 0                                      # the Yipper fought and is down: the Gilla gets it all
    x = c.exp
    e.hp = 0
    b.check_faints([])
    assert c.exp - x == 52 and a.exp == exp_for(10) and b.e.mon is e2
    assert b.participants == {1}                  # only the one that is out counts for the next foe
    a.hp, x = a.maxhp, c.exp                      # back on its feet (a revive): the bench share
    e2.hp = 0
    b.check_faints([])
    assert c.exp - x == 52 and a.exp == exp_for(10) + 26 and b.result == "win"


# ---- running
def test_failed_run_costs_the_turn_and_each_try_gets_easier():
    p, e = mon("Hornback", 10), mon("Yipper", 10) # AGI 13 against 19: no free escape
    b = Battle([p], [e], Seq([255, 0, 0, 255, 255]))      # no escape; the foe picks Claw: hit, no crit, top roll
    ev = b.run()
    assert b.result is None and b.runs == 1 and p.hp < p.maxhp and e.pp[0] == 34
    assert texts_of(ev)[:2] == ["Couldn't get away!", "Wild Yipper used Claw!"]

    def escapes(roll, tried):
        p, e = mon("Hornback", 10), mon("Yipper", 10)
        e.pp = [0] * len(e.pp)                    # (after a failed try its Struggle misses on the 255)
        b = Battle([p], [e], Seq([roll, 255]))
        b.runs = tried
        b.run()
        return b.result == "run"
    f = p.agi * 32 // (e.agi // 4)
    assert f == 104
    assert escapes(f + 29, 0) and not escapes(f + 30, 0)  # first try: a roll under F + 30
    assert escapes(f + 59, 1) and not escapes(f + 60, 1)  # every try adds 30
    assert escapes(255, 5)                                # the sixth is over 255: it always works


# ---- 1.3 rebalance: the crit line and Burrowl's fifth move
def test_high_crit_chance_per_species():
    """Rend (high crit) crits base AGI // 2 * 8 times in 256: always at base AGI 64 or more.
    The 1.3 tuning leans on which side of that line each Rend user is."""
    def chance(sp):
        b = Battle([mon(sp, 10)], [mon("Glowrat", 5)], Seq([0]))
        return sum(b.crit_roll(b.p.mon, True) for b.rnd in [lambda n, x=x: x for x in range(256)])
    assert chance("Burrowl") == 255           # 66 AGI: every roll but 255
    assert chance("Yipper") == 255
    assert chance("Clawmaw") == 192           # 48 AGI: 3 in 4, tuned for the boss fight
    assert chance("Gilla") == 216 and chance("Tinker") == 176
    for sp, s in data.SPECIES.items():        # the rule itself, for every species
        assert chance(sp) == min(255, s[1][3] // 2 * 8), sp


def test_fifth_move_pushes_out_the_oldest():
    b = mon("Burrowl", 11)                    # Snarl, Rake and Lunge (Lv7), Dust Cloud (Lv8)
    assert b.moves == ["Snarl", "Rake", "Lunge", "Dust Cloud"]
    b.pp[1] = 3
    msgs = b.gain_exp(exp_for(12) - b.exp)
    assert b.level == 12 and b.moves == ["Rake", "Lunge", "Dust Cloud", "Rend"]
    assert b.pp == [3, 20, 20, 10]            # AP moves with its move; the new one starts full
    assert msgs[-2:] == ["Burrowl forgot Snarl and", "learned Rend!"]
    assert mon("Burrowl", 12).moves == ["Rake", "Lunge", "Dust Cloud", "Rend"]    # a wild one: newest four


def test_burrowl_gets_rend_at_12_and_a_lighter_crit_move_before_it():
    """Decision 4 of the expansion plan: Rend (85, sure crit at Burrowl's AGI) came at Lv7 and
    carried the early game. It now comes at Lv12; from Lv7 Burrowl has Lunge and Rake, a lighter
    move with the same sure crit, which keeps it level with the other starters at Vex
    (tests/test_balance.py). From Lv15 its four moves are the ones it always ended with."""
    assert "Rend" not in mon("Burrowl", 11).moves and "Rend" in mon("Burrowl", 12).moves
    assert mon("Burrowl", 6).moves == ["Claw", "Snarl"]
    assert mon("Burrowl", 7).moves == ["Claw", "Snarl", "Rake", "Lunge"]
    assert mon("Burrowl", 15).moves == ["Lunge", "Dust Cloud", "Rend", "Grind"]
    rake, rend = data.MOVES["Rake"], data.MOVES["Rend"]
    assert rake[0] == data.FERAL and rake[4] == "high_crit" and rake[1] < rend[1] and rake[2] == 100
    assert [sp for sp in data.SPECIES if any(mv == "Rake" for _, mv in data.learnset(sp))] == ["Burrowl", "Barrowl"]
    m = mon("Burrowl", 11)                    # levelling up from Lv6 learns the same moves
    g = mon("Burrowl", 6)
    g.gain_exp(exp_for(11) - g.exp)
    assert g.moves == m.moves


# ---- Drop A: aimed shots (unlocked by Wren's "aim" flag; the engine takes aim from the UI)
def one_move(sp, lv, move):
    m = mon(sp, lv)
    m.moves, m.pp = [move], [data.MOVES[move][3]]
    return m


def test_an_aimed_shot_costs_2_ap_and_hits_7_times_in_8():
    for aim, roll, hit in ((0, 223, True), (2, 223, False), (2, 222, True), (1, 222, True), (1, 223, False)):
        p, e = one_move("Gilla", 10, "Tailsweep"), mon("Hornback", 10)
        b = Battle([p], [e], Seq([roll, 255, 255]))     # accuracy 100: 255 in 256, 223 aimed
        b.use_move(PLAYER, "Tailsweep", [], aim)
        assert p.pp == [35 - (2 if aim else 1)] and (e.hp < e.maxhp) == hit, (aim, roll)
    p, e = one_move("Gilla", 10, "Tailsweep"), mon("Hornback", 10)
    b = Battle([p], [e], Seq([254, 255, 255]))
    b.p.st["acc"] = 1                             # 382 in 256: 7/8 of that is still a sure hit,
    b.use_move(PLAYER, "Tailsweep", [], 2)        # so the 7/8 comes before the cap of 255
    assert e.hp < e.maxhp


def test_a_head_shot_quadruples_the_crit_odds_and_a_high_crit_move_gets_none():
    g = mon("Gilla", 10)                          # base AGI 55: 27 in 256, 108 at the head
    assert Battle.crit_chance(g, False) == 27 and Battle.crit_chance(g, False, True) == 108
    assert Battle.crit_chance(g, True) == Battle.crit_chance(g, True, True) == 216
    for sp, s in data.SPECIES.items():
        assert Battle.crit_chance(mon(sp, 5), False, True) == min(255, s[1][3] // 2 * 4), sp
    for aim, roll, crit in ((1, 107, True), (1, 108, False), (2, 26, True), (2, 27, False)):
        p, e = one_move("Gilla", 10, "Tailsweep"), mon("Hornback", 10)
        e.hp = e.maxhp = 999
        ev = []                                   # hit, the crit roll, top damage roll
        Battle([p], [e], Seq([0, roll, 255])).use_move(PLAYER, "Tailsweep", ev, aim)
        assert ("A critical hit!" in texts_of(ev)) == crit, (aim, roll)     # only the head gets x4
    p, e = one_move("Burrowl", 12, "Rend"), mon("Hornback", 12)
    b = Battle([p], [e], Lcg(3))
    b.fight(0, 1)                                 # HEAD on Rend is just a body shot: 1 AP
    assert p.pp == [data.MOVES["Rend"][3] - 1]


def test_legs_and_arms_shots_lower_agi_and_str_down_to_minus_2():
    for aim, k, label in ((2, "spd", "AGI"), (3, "atk", "STR")):
        p, e = one_move("Gilla", 10, "Tailsweep"), mon("Hornback", 10)
        e.hp = e.maxhp = 999
        b = Battle([p], [e], Seq([0, 255, 255]))   # hit, no crit, top roll
        said = []
        for _ in range(3):
            ev = []
            b.use_move(PLAYER, "Tailsweep", ev, aim)
            said.append(texts_of(ev))
        assert b.e.st[k] == -2 and "Wild Hornback's %s fell!" % label in said[1], said
        assert not any("fell" in s for s in said[2])          # the third hit: already at -2
    for aim, hp in ((1, 999), (2, 1), (3, 1)):    # a head shot lowers nothing, nor does a limb
        p, e = one_move("Gilla", 10, "Tailsweep"), mon("Hornback", 10)      # shot that drops the foe
        e.hp = e.maxhp = hp
        b = Battle([p], [e], Seq([0, 255, 255]))
        ev = []
        b.use_move(PLAYER, "Tailsweep", ev, aim)
        assert e.hp < hp and e.fainted == (hp == 1) and not any(b.e.st.values()), aim
        assert not any("fell" in s for s in texts_of(ev)), aim


def test_aiming_needs_an_attack_and_the_ap_to_pay_for_it():
    p, e = mon("Gilla", 10), mon("Hornback", 10)
    e.hp = e.maxhp = 999
    i, h = p.moves.index("Tailsweep"), p.moves.index("Hide Up")
    p.pp[i] = 1
    b = Battle([p], [e], Seq([0, 255, 255]))
    assert b.fight(i, 1) == [("text", "Not enough AP to aim!")] and p.pp[i] == 1 and b.rnd.i == 0
    ap = p.pp[h]
    b.fight(h, 2)                                 # a status move is never aimed: 1 AP, no drop
    assert p.pp[h] == ap - 1 and b.e.st["spd"] == 0
    p.pp = [0] * len(p.pp)                        # nor is Struggle
    b.fight(i, 2)
    assert b.e.st["spd"] == 0 and e.hp < 999
    p, e = one_move("Gilla", 10, "Tailsweep"), one_move("Hornback", 10, "Hide Up")
    p.pp = [2]                                    # exactly 2 AP is enough
    b = Battle([p], [e], Seq([0, 0, 255, 255]))   # the foe's pick; then hit, no crit, top roll
    b.fight(0, 2)
    assert p.pp == [0] and b.e.st["spd"] == -1


def test_the_ai_estimate_counts_crits_at_raw_stats():
    p, e = mon("Gilla", 10), mon("Hornback", 10)
    b = Battle([p], [e], Seq([0]))
    b.e.st["def"] = 2                             # a body hit sees the stage, a crit does not

    def dmg(lv, d):
        x = min(997, (2 * lv // 5 + 2) * 45 * p.str // d // 50) + 2
        x += x // 2                               # Tailsweep is SCALE, like Gilla
        for t in e.types:
            x = x * data.CHART[data.SCALE].get(t, 10) // 10
        return x
    body, crit = dmg(10, e.end * mult(2) // 100), dmg(20, e.end)
    assert b.estimate(PLAYER, "Tailsweep") == (body * 229 + crit * 27) // 256 * 236 // 255
    assert b.estimate(PLAYER, "Tailsweep", True) == (body * 148 + crit * 108) // 256 * 236 // 255


def test_the_ai_estimate_is_the_crit_weighted_mean_of_what_damage_deals():
    """Every species against every species with every attack of its learnset, at three levels and
    sets of stages (all different, so a mixed-up one shows; the third reaches the quartering of
    stats over 255 and the 997 cap). estimate() must be damage() at the top roll without and with
    a crit, weighted by the crit odds, times 236/255: the mean of the 217..255 roll."""
    n = 0
    for lv, atk, spc, df, fspc in ((5, 0, 0, 0, 0), (30, 2, -3, 6, -1), (100, 6, 5, -6, -5)):
        for sp, s in data.SPECIES.items():
            for sq in data.SPECIES:
                p, e = mon(sp, lv), mon(sq, lv)
                b = Battle([p], [e], Seq([255]))
                b.p.st["atk"], b.p.st["spc"], b.e.st["def"], b.e.st["spc"] = atk, spc, df, fspc
                for _, move in data.learnset(sp):
                    mtype, power, _, _, eff, _ = data.MOVES[move]
                    if not power:
                        continue
                    body = b.damage(p, b.p, e, b.e, mtype, power, False)[0]
                    crit = b.damage(p, b.p, e, b.e, mtype, power, True)[0]
                    for head in (False, True):            # (a head shot: tools/balance_sim.py asks)
                        w = Battle.crit_chance(p, eff == "high_crit", head)
                        want = (body * (256 - w) + crit * w) // 256 * 236 // 255
                        assert b.estimate(PLAYER, move, head) == want, (sp, sq, move, lv, head)
                        n += 1
    assert n > 5000


def test_ai_score_weighs_accuracy_overkill_a_finishing_blow_and_a_status_rider():
    data.MOVES["Test Sure"] = (data.FERAL, 40, 100, 35, None, 0)
    data.MOVES["Test Wild"] = (data.FERAL, 40, 80, 35, None, 0)
    data.MOVES["Test Sting"] = (data.FERAL, 40, 100, 35, "poison", 30)
    try:
        p, e = mon("Yipper", 10), mon("Gilla", 10)
        b = Battle([p], [e], Lcg(1), trainer={"name": "T"})
        d = b.estimate(ENEMY, "Test Sure")
        assert 2 < d < p.hp
        assert b.ai_score("Test Sure") == d and b.ai_score("Test Wild") == d * 80 // 100
        assert b.ai_score("Test Sting") == d + d * 30 // 200       # it may poison a healthy foe
        p.hp = d - 1                              # it would finish: no credit past the foe's HP,
        assert b.ai_score("Test Sure") == p.hp + p.hp // 2          # half as much again for the kill
        assert b.ai_score("Test Wild") == p.hp * 80 // 100 + p.hp * 80 // 200
    finally:
        for k in ("Test Sure", "Test Wild", "Test Sting"):
            del data.MOVES[k]


def test_a_boss_heals_only_under_a_quarter_hp_and_only_on_a_coin_flip():
    for hp, coin, heal in ((9, 0, True), (9, 1, False), (10, 0, False)):
        e = mon("Hornback", 20)
        e.maxhp, e.hp = 40, hp
        b = Battle([mon("Gilla", 20)], [e], Seq([coin]), trainer={"name": "T", "heals": ("Stim", 1)})
        assert (b.enemy_move() == ("heal", "Stim")) == heal, (hp, coin)


def test_a_def_down_move_lowers_end():
    data.MOVES["Test Grind"] = (data.GRIT, 55, 95, 25, "def_down", 30)
    try:
        p, e = one_move("Burrowl", 15, "Test Grind"), mon("Hornback", 15)
        e.hp = e.maxhp = 999
        b = Battle([p], [e], Seq([0, 255, 255, 0]))   # hit, no crit, top roll, then the 30% effect
        ev = []
        b.use_move(PLAYER, "Test Grind", ev)
        assert b.e.st["def"] == -1 and texts_of(ev)[-1] == "Wild Hornback's END fell!"
    finally:
        del data.MOVES["Test Grind"]


def test_the_bench_gets_half_a_share_in_one_line():
    a, c, d, f = mon("Yipper", 10), mon("Gilla", 10), mon("Hornback", 10), mon("Tinker", 10)
    f.hp = 0                                      # the two standing on the bench get 26 each,
                                                  # the fainted one nothing
    b = Battle([a, c, d, f], [mon("Glowrat", 5)], Seq([255]), trainer={"name": "T"})
    x = [m.exp for m in (a, c, d, f)]
    b.e.mon.hp = 0
    ev = []
    b.check_faints(ev)
    assert [m.exp - x[i] for i, m in enumerate((a, c, d, f))] == [52, 26, 26, 0]
    assert [s for s in texts_of(ev) if "EXP" in s] == ["Yipper gained 52 EXP!", "The rest got 26 EXP."]


def test_the_smallest_bench_share_is_1():
    party = [mon(sp, 10) for sp in ("Yipper", "Gilla", "Hornback", "Tinker", "Burrowl")]
    b = Battle(party, [mon("Glowrat", 1)], Seq([255]))        # wild, Lv1: 7 EXP between four fighters
    b.participants = {0, 1, 2, 3}
    x = [m.exp for m in party]
    b.e.mon.hp = 0
    ev = []
    b.check_faints(ev)
    assert [m.exp - x[i] for i, m in enumerate(party)] == [1, 1, 1, 1, 1]
    assert "The rest got 1 EXP." in texts_of(ev)


def test_a_bench_level_up_is_told_in_full_and_leaves_the_hp_bar_alone():
    a, c = mon("Yipper", 10), mon("Gilla", 14)
    c.exp = exp_for(15) - 1                       # one short of Lv15, where a Gilla learns a fifth move
    b = Battle([a, c], [mon("Glowrat", 5)], Seq([255]))
    b.e.mon.hp = 0
    ev = []
    b.check_faints(ev)
    said = texts_of(ev)
    i = said.index("The rest got 17 EXP.")
    assert said[i + 1:i + 4] == ["Gilla grew to Lv15!", "Gilla forgot Tailsweep and", "learned Rockfall!"]
    assert c.moves == ["Hide Up", "Barb", "Jawlock", "Rockfall"] and c.pp == [30, 35, 15, 15]
    assert not [x for x in ev if x[0] == "hp"]    # the bar on screen is the Yipper's
    a.exp = exp_for(11) - 1                       # the one that is out: its bar grows with it
    b = Battle([a, c], [mon("Glowrat", 5)], Seq([255]))
    b.e.mon.hp = 0
    ev = []
    b.check_faints(ev)
    assert [x for x in ev if x[0] == "hp"] == [("hp", PLAYER, a.hp, a.maxhp)] and a.level == 11


def test_a_double_ko_that_wins_still_pays_the_bench():
    p, c, d, e = mon("Yipper", 10), mon("Gilla", 10), mon("Hornback", 10), mon("Glowrat", 5)
    p.pp, e.pp = [0] * len(p.pp), [0] * len(e.pp)
    p.hp = e.hp = 1                               # Struggle and its recoil: both go down
    x = [m.exp for m in (p, c, d)]
    b = Battle([p, c, d], [e], Seq([0, 255, 255]), trainer={"name": "T", "reward": 25})
    ev = b.fight(0)
    assert p.fainted and b.result == "win"        # nobody fought and stands: half of the whole 52
    assert [m.exp - x[i] for i, m in enumerate((p, c, d))] == [0, 26, 26]
    assert [s for s in texts_of(ev) if "EXP" in s] == ["The rest got 26 EXP."]


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); n += 1
    print(n, "battle tests passed")
