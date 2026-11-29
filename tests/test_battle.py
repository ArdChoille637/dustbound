import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "apps"))
from dbound import data
from dbound.mon import Mon, exp_for
from dbound.battle import Battle, PLAYER, ENEMY, mult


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


def test_data_integrity():
    for name, m in data.MAPS.items():
        assert len({len(r) for r in m["rows"]}) == 1, name
        for r in m["rows"]:
            for ch in r:
                assert ch in data.TILES, (name, ch)
        for (x, y), (dst, dx, dy, f) in m["warps"].items():
            assert dst in data.MAPS
            assert data.TILES[data.MAPS[dst]["rows"][dy][dx]][1], (name, dst, dx, dy)
        assert sum(w for w, _, _ in m["wild"]) in (0, 100), name
        for n in m["npcs"]:
            for e in n.get("team", []):
                assert e[0] in data.SPECIES and 1 <= e[1] <= 100, (name, e)
                for mv in (e[2] if len(e) > 2 else ()):
                    assert mv in data.MOVES, (name, e)
                assert len(e) < 3 or 1 <= len(e[2]) <= 4, (name, e)
            if "heals" in n:
                assert n["heals"][0] in data.ITEMS and data.ITEMS[n["heals"][0]][1] == "heal"
    for sp, s in data.SPECIES.items():
        for _, mv in s[4]:
            assert mv in data.MOVES, (sp, mv)
        assert all(t in data.TYPES for t in s[0])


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
        sent += sum(1 for e in ev if e == ("send", ENEMY))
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


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); n += 1
    print(n, "battle tests passed")
