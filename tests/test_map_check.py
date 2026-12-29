"""tools/map_check.py: the checker every map passes before it reaches the card. The game's own
maps must be clean, and each kind of mistake a map author can make must be named with its line."""
import os, shutil, subprocess, sys, tempfile
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "apps"))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import map_check as mc                                  # noqa: E402

SRC = open(os.path.join(ROOT, "apps", "dbound", "maps.txt")).read()


def lint_text(text):
    d = tempfile.mkdtemp()
    try:
        p = os.path.join(d, "maps.txt")
        with open(p, "w") as f:
            f.write(text)
        return mc.lint(p)
    finally:
        shutil.rmtree(d)


def broken(old, new):
    """The findings for the game's maps with `old` (which must be there once) changed to `new`,
    and the line number the change starts on."""
    assert SRC.count(old) == 1, (old, SRC.count(old))
    return lint_text(SRC.replace(old, new)), SRC[:SRC.index(old)].count("\n") + 1


def said(found, level, text, line=None):
    return any(lv == level and text in msg and (line is None or where.split(" ")[0] == "maps.txt:%d" % line)
               for lv, where, msg in found)


def test_the_games_own_maps_are_clean():
    assert mc.lint() == [], mc.lint()


def test_a_line_the_game_would_not_read_is_named_with_its_line():
    found, at = broken("  role doc\n\n@Trading Post", "  role doc\n  hat red\n\n@Trading Post")
    assert said(found, "error", "not a map line: 'hat red'", at + 1), found
    found, at = broken("warp 4 4 Clinic 4 5 up", "warp 4 4 Clinic 4 up")
    assert said(found, "error", "warp needs: x y Map x y facing", at), found
    found, at = broken("rate 26\nwild 40 Glowrat 3", "rate lots\nwild 40 Glowrat 3")
    assert said(found, "error", "'lots' is not a whole number", at), found
    found, at = broken("npc doc 4 1 down doc Doc", "npc doc 4 1 north doc Doc")
    assert said(found, "error", "'north' is not a facing", at), found
    found, at = broken("  role doc\n\n@Trading Post", "  role smith\n\n@Trading Post")
    assert said(found, "error", "no role 'smith'", at), found
    found, at = broken("@Clinic\nmusic town", "@Clinic\nmusic jazz")
    assert said(found, "error", "no music 'jazz'", at + 1), found
    found, at = broken("warp 4 4 Clinic 4 5 up\n", "  needs party>=1\nwarp 4 4 Clinic 4 5 up\n")
    assert not said(found, "error", "not a map line"), found          # (it follows a warp: the gate above)
    found, at = broken("@Clinic\nmusic town", "@Clinic\n  needs party>=1\nmusic town")
    assert said(found, "error", "needs belongs under a warp", at + 1), found


def test_rows_tiles_and_the_tile_limit():
    found, at = broken("|#B______P#", "|#B______P")
    assert said(found, "error", "9 tiles wide, the first row is 10", at), found
    found, at = broken("|#B______P#", "|#B___Z__P#")
    assert said(found, "error", "tile 'Z' isn't in data.TILES", at), found
    found, at = broken("|T.oo...==...,,,T", "|T.oo^H_==C#B,,,T")       # Dry Wells: 10 kinds, now 16
    assert said(found, "error", "16 kinds of tile", None), found
    found, at = broken("@Clinic\nmusic town\nindoor\n", "@Clinic\nmusic town\nindoor\nwarp 4 6 Dry_Wells 4 5 down\n")
    assert said(found, "error", "two warps at (4, 6)"), found
    assert said(lint_text("@Empty\nmusic town\n"), "error", "a map without rows")


def test_warps_lead_somewhere_you_can_stand():
    found, at = broken("warp 4 4 Clinic 4 5 up", "warp 4 4 Clinik 4 5 up")
    assert said(found, "error", "no map 'Clinik'", at), found
    found, at = broken("warp 4 4 Clinic 4 5 up", "warp 4 4 Clinic 4 55 up")
    assert said(found, "error", "(4, 55) is off Clinic", at), found
    found, at = broken("warp 4 4 Clinic 4 5 up", "warp 4 4 Clinic 0 5 up")
    assert said(found, "error", "lands on a tile nobody can stand on", at), found
    found, at = broken("warp 4 4 Clinic 4 5 up", "warp 4 4 Clinic 4 6 up")
    assert said(found, "error", "lands on another warp", at), found
    found, at = broken("warp 4 4 Clinic 4 5 up", "warp 4 4 Clinic 4 1 up")
    assert said(found, "error", "lands on someone or something", at), found          # on Doc
    found, at = broken("warp 4 4 Clinic 4 5 up", "warp 3 4 Clinic 4 5 up")
    assert said(found, "error", "is on a tile nobody can step on", at), found
    found, at = broken("warp 4 4 Clinic 4 5 up", "warp 4 44 Clinic 4 5 up")
    assert said(found, "error", "(4, 44) is off the map", at), found
    found, at = broken("warp 4 6 Dry_Wells 4 5 down\nwarp 5 6 Dry_Wells 4 5 down\nnpc doc",
                       "warp 4 6 Trading_Post 4 5 up\nwarp 5 6 Trading_Post 4 5 up\nnpc doc")
    assert said(found, "warn", "nothing in Clinic leads back to Dry Wells"), found


def test_gates_and_conditions():
    found, at = broken("  needs beat:vex", "  needs beat:vexx")
    assert said(found, "error", "nobody with a team has the id 'vexx'", at), found
    found, at = broken("  needs beat:vex", "  needs tier.vex>=2")
    assert found == [], found
    found, at = broken("  needs beat:vex", "  needs tier.vexx>=2")
    assert said(found, "error", "nobody with a team has the id 'vexx'", at), found
    found, at = broken("  needs beat:vex", "  needs sunshine>=2")
    assert said(found, "error", "unknown number 'sunshine'", at), found
    found, at = broken("  needs beat:vex", "  needs gate_open")
    assert said(found, "warn", "flag 'gate_open' is read but nothing ever sets it", at), found
    found, at = broken("  if ng>=1", "  if rep.nobody>=1")
    assert said(found, "error", "no faction 'nobody'", at), found
    found, at = broken("wildif boss", "wildif has.Gold_Bar")
    assert said(found, "error", "no item 'Gold_Bar'", at), found
    found, at = broken("  needs beat:vex\n  says Vex: Nobody goes north!", "  needs beat:vex")
    assert said(found, "warn", "a gate without says", at - 1), found
    found, at = broken("  says Vex: Nobody goes north!", "  says Vex: Nobody goes north, I said!")
    assert said(found, "warn", "over 24 characters", at), found


def test_people_teams_and_things():
    found, at = broken("npc clerk 4 1 down clerk Clerk", "npc doc 4 1 down clerk Clerk")
    assert said(found, "error", "the id 'doc' is used twice", at), found
    found, at = broken("npc clerk 4 1 down clerk Clerk", "npc clerk 4 1 down wizard Clerk")
    assert said(found, "error", "no look 'wizard'", at), found
    found, at = broken("npc clerk 4 1 down clerk Clerk", "npc clerk 0 1 down clerk Clerk")
    assert said(found, "error", "stands on a tile nobody can stand on", at), found
    found, at = broken("npc clerk 4 1 down clerk Clerk", "npc clerk 4 1 down clerk")
    assert said(found, "error", "npc needs: id x y facing look Name", at), found
    found, at = broken("  team Yipper 5", "  team Yippee 5")
    assert said(found, "error", "no critter 'Yippee'", at), found
    found, at = broken("  team Yipper 5", "  team Yipper 0")
    assert said(found, "error", "level 0", at), found
    found, at = broken("  team Yipper 5", "  team Yipper 5 Bite")
    assert said(found, "error", "no move 'Bite'", at), found
    found, at = broken("  team Yipper 5", "  team Yipper 5 Claw Snarl Rend Lunge Grind")
    assert said(found, "error", "5 moves", at), found
    found, at = broken("  team Yipper 5\n", "".join("  team Yipper %d\n" % (5 + i) for i in range(7)))
    assert said(found, "error", "a team of 7", at + 6), found
    found, at = broken("  heals Stim 1", "  heals Snare 1")
    assert said(found, "error", "'Snare' doesn't heal", at), found
    found, at = broken("  stock Snare Stim Super_Stim", "  stock Snare Stimm Super_Stim")
    assert said(found, "error", "no item 'Stimm'", at), found
    found, at = broken("item 10 7 Antidote", "item 10 7 Antidot")
    assert said(found, "error", "no item 'Antidot'", at), found
    found, at = broken("item 1 3 note:boil", "item 1 3 note:broil")
    assert said(found, "error", "no field note 'broil'", at), found
    found, at = broken("  note lost", "  note found")
    assert said(found, "error", "no field note 'found'", at), found
    found, at = broken("item 10 7 Antidote", "item 0 7 Antidote")
    assert said(found, "error", "lies on a tile nobody can stand on", at), found
    found, at = broken("item 10 7 Antidote", "item 8 13 Antidote")          # where Sal stands
    assert said(found, "error", "two things at (8, 13)", at), found
    found, at = broken("  won rep.raiders-1 rep.town+1", "  won rep.raiders-1 fight")
    assert said(found, "error", "'fight' can't follow a battle", at), found
    found, at = broken("  won rep.raiders-1 rep.town+1", "  won rep.pirates-1")
    assert said(found, "error", "no faction 'pirates'", at), found
    found, at = broken("npc oldtimer 3 9 right elder Old-timer\n", "npc oldtimer 3 9 right elder Old-timer\n  sight 4\n")
    assert said(found, "warn", "sight without a team", at + 1), found


def test_barks_and_marks():
    found, at = broken("  bark Pip: Hey, courier!\n", "  bark Pip: Hey, courier! You have to help me!\n")
    assert said(found, "warn", "line over 24 characters (39)", at), found
    found, at = broken("  bark Pip: Hey, courier!\n", "  bark One.|Two.|Three.\n")
    assert said(found, "warn", "a bark is one page (two lines); this one has 3", at), found
    found, at = broken("  role doc\n\n@Trading Post", "  role doc\n  bark Doc: Hm?\n\n@Trading Post")
    assert said(found, "warn", "a bark without a tree: it is never said", at + 1), found
    found, at = broken("  mark !pip_helped !pip_refused\n", "  mark !pip_helped karma>=lots\n")
    assert said(found, "error", "'lots' is not a whole number", at), found
    found, at = broken("  mark !pip_helped !pip_refused\n", "  mark never_set\n")
    assert said(found, "warn", "flag 'never_set' is read but nothing ever sets it", at), found
    found, at = broken("  mark !pip_helped !pip_refused\n", "  mark !pip_helped\n  mark !pip_refused\n")
    assert said(found, "error", "two mark lines for Pip (the other: line %d)" % at, at + 1), found
    found, at = broken("@Clinic\nmusic town", "@Clinic\nmark starter\nmusic town")
    assert said(found, "error", "mark belongs under an npc", at + 1), found


def test_a_terminal_needs_its_tile_and_its_list():
    found, at = broken("terminal term_clinic\n", "terminal no_such_list\n")
    assert said(found, "error", "talk.txt has no list @no_such_list", at), found
    found, at = broken("@Trading Post\nmusic town", "@Trading Post\nterminal term_clinic\nmusic town")
    assert said(found, "warn", "a list for a terminal, but no terminal tile (P) on this map", at + 1), found
    found, at = broken("terminal term_clinic\n", "terminal term_clinic lobby\n")
    assert said(found, "error", "terminal needs: the list's name in talk.txt", at), found
    found, at = broken("npc doc 4 1 down doc Doc\n  role doc\n", "npc doc 4 1 down doc Doc\n  terminal term_clinic\n  role doc\n")
    assert said(found, "error", "two terminal lines", at + 1), found


def test_wild_tables():
    found, at = broken("wild 40 Glowrat 3", "wild 35 Glowrat 3")
    assert said(found, "error", "wild weights add up to 95", None), found
    found, at = broken("wild 40 Glowrat 3", "wild 40 Glowcat 3")
    assert said(found, "error", "no critter 'Glowcat'", at), found
    found, at = broken("wild 40 Glowrat 3", "wild 40 Glowrat 300")
    assert said(found, "error", "level 300", at), found
    found, at = broken("rate 26\nwild 40 Glowrat 3", "rate 300\nwild 40 Glowrat 3")
    assert said(found, "error", "rate 300", at), found
    found, at = broken("@Clinic\nmusic town\nindoor\n", "@Clinic\nmusic town\nindoor\nrate 20\n")
    assert said(found, "error", "rate 20 but no wild lines"), found
    found, at = broken("@Clinic\nmusic town\nindoor\n", "@Clinic\nmusic town\nindoor\nrate 20\nwild 100 Glowrat 3\n")
    assert said(found, "warn", "no scrub"), found


def test_everything_on_a_map_can_be_reached():
    found, at = broken("|#B______P#\n|#__CCCC__#\n|#________#\n|#________#",
                       "|#B______P#\n|#__CCCC__#\n|#________#\n|##########")     # the clinic, cut in two
    assert said(found, "error", "Doc (4, 1) can't be reached", SRC[:SRC.index("npc doc ")].count("\n") + 1), found
    assert said(found, "error", "the terminal at (8, 1) can't be reached", at), found
    found, at = broken("warp 11 4 Trading_Post 4 5 up\n", "")
    assert said(found, "error", "nothing leads to Trading Post"), found
    found, at = broken("|T....==....T\n|T.T..==..T.T", "|TTTTTTTTTTTT\n|T.T..==..T.T")   # the Flats, cut in two:
    assert said(found, "error", "the Super Stim (10, 2) can't be reached"), found       # both ends have a way
    assert not said(found, "error", "Boss Vex"), found                                  # in, the sides don't


# ---- new ground (v1.3): rest spots, ledges, locks, dark floors, low ground that floods
def changed(*pairs):
    """The findings for the game's maps with each (old, new) pair applied (old must be there
    once), and a function that gives the line a piece of the changed text is on."""
    text = SRC
    for old, new in pairs:
        assert text.count(old) == 1, (old, text.count(old))
        text = text.replace(old, new)
    return lint_text(text), lambda piece: text[:text.index(piece)].count("\n") + 1


ROCKS = "|T.oo...==...,,,T"                 # Dry Wells, row 8: two rocks beside the road
DW_SIGN = "sign 6 7 DRY WELLS|Clinic west, Post east.|Route 1 to the north.\n"
POND = "|o~~~..=....o\n|o~~~..=.T..o\n|o,,,,,=,,,,o\n"    # Route 1, rows 15 to 17
R1_RATE = "rate 26\nwild 40 Glowrat 3"


def test_new_ground_laid_out_right_is_clean():
    found, at = changed(("|o.T..==..T.o", "|o.v..==..z.o"))        # Route 1: a ledge and a rest spot
    assert found == [], found
    found, at = changed((ROCKS, "|T.L....==...,,,T"),               # Dry Wells: a gate and its line
                        (DW_SIGN, DW_SIGN + "lock 2 8\n  needs starter\n  says Shut.\n  open =\n"))
    assert found == [], found
    found, at = changed((ROCKS, "|T.ww...==...,,,T"), (DW_SIGN, DW_SIGN + "flood starter\n"))
    assert found == [], found
    found, at = changed((POND, "|ov~~..=....o\n|o.~~..=.T..o\n|o,,,,,=,,,,o\n"))    # a hop down to the scrub
    assert found == [], found


def test_a_rest_spot_must_be_reachable():
    found, at = changed(("|ooooo==ooooo\n|o,,,,==,,,,o", "|zoooo==ooooo\n|o,,,,==,,,,o"))
    assert said(found, "error", "the rest spot at (0, 0) can't be reached", at("|zoooo")), found


def test_a_ledge_needs_a_place_to_start_and_a_place_to_land():
    found, at = changed(("|o.....==...o\n|oooooo==oooo", "|o.v...==...o\n|oooooo==oooo"))
    assert said(found, "warn", "the ledge at (2, 22) is never hopped: nobody can land at (2, 23)", at("|o.v...")), found
    found, at = changed(("|ooooo==ooooo\n|o,,,,==,,,,o", "|ooooo==ooooo\n|ov,,,==,,,,o"))
    assert said(found, "warn", "the ledge at (1, 1) is never hopped: nobody can stand at (1, 0)", at("|ov,,,")), found
    found, at = changed(("|o.T..==..T.o", "|o.>..==..T.o"))             # sideways: from (1, 4) to (3, 4)
    assert found == [], found


def test_a_ledge_must_not_drop_you_where_there_is_no_way_out():
    found, at = changed((POND, "|ov~~..=....o\n|o.~~..=.T..o\n|oo,,,,=,,,,o\n"))    # a pit under the ledge
    assert said(found, "error", "no way out from (1, 16)", at("|o.~~..=.T..o")), found
    assert len(found) == 1, found


def test_locks_and_their_lines():
    gate = (ROCKS, "|T.L....==...,,,T")

    def lock(lines):
        return changed(gate, (DW_SIGN, DW_SIGN + lines))
    found, at = changed((DW_SIGN, DW_SIGN + "lock 2 8\n  needs starter\n"))
    assert said(found, "error", "the lock at (2, 8) is not on a lock tile (L): 'o' is there", at("lock 2 8")), found
    found, at = changed(gate)
    assert said(found, "warn", "a lock tile (L) at (2, 8) with no lock line: it never opens", at("|T.L....")), found
    found, at = lock("lock 2 8\n  open o\n")
    assert said(found, "error", "an open lock can't be 'o' (rock): nobody could walk through", at("  open o")), found
    found, at = lock("lock 2 8\n  open Q\n")
    assert said(found, "error", "tile 'Q' isn't in data.TILES", at("  open Q")), found
    found, at = lock("lock 2 8\n  open m\n")
    assert said(found, "error", "11 kinds of tile with what its locks open to"), found
    found, at = lock("lock 2 8\n  needs nokey\n")
    assert said(found, "warn", "flag 'nokey' is read but nothing ever sets it", at("  needs nokey")), found
    found, at = lock("lock 2 8\n  says This gate has been shut for years.\n")
    assert said(found, "warn", "over 24 characters", at("  says This gate")), found
    found, at = lock("lock 2 8\nlock 2 8\n")
    assert said(found, "error", "two locks at (2, 8)", at("lock 2 8\nlock 2 8") + 1), found
    found, at = lock("lock 2 80\n")
    assert said(found, "error", "the lock at (2, 80) is off the map", at("lock 2 80")), found
    found, at = changed((DW_SIGN, DW_SIGN + "  open =\n"))
    assert said(found, "error", "open belongs under a lock", at("  open =")), found
    found, at = lock("lock 2 8\nsign 2 8 Hello.\n")
    assert said(found, "error", "two things at (2, 8)"), found


def test_a_lock_is_a_way_through_and_a_lock_tile_without_a_line_is_a_wall():
    cut = ("|#B______P#\n|#__CCCC__#\n|#________#\n|#________#", "|#B______P#\n|#__CCCC__#\n|#________#\n|####L#####")
    found, at = changed(cut, ("  role doc\n\n@Trading Post", "  role doc\nlock 4 4\n\n@Trading Post"))
    assert found == [], found                   # Doc and the terminal are behind it, and reached
    found, at = changed(cut)
    assert said(found, "error", "Doc (4, 1) can't be reached"), found


def test_nobody_arrives_standing_in_a_lock():
    found, at = changed(("|T...=..==..=...T", "|T...L..==..=...T"), (DW_SIGN, DW_SIGN + "lock 4 5\n  open =\n"))
    assert said(found, "error", "the warp lands on a lock: Dry Wells (4, 5)"), found   # (the clinic's door mat)


def test_a_dark_floor_wants_a_lamp_somewhere_in_the_game():
    found, at = changed((ROCKS, "|T.::...==...,,,T"))
    assert said(found, "warn", "dark floor (:) but nothing in the game gives the lamp (+lamp)", at("|T.::")), found
    assert len(found) == 1, found


def test_floods():
    found, at = changed((DW_SIGN, DW_SIGN + "flood starter\n"))
    assert said(found, "warn", "a flood line but no low ground (w) on this map", at("flood starter")), found
    found, at = changed((ROCKS, "|T.ww...==...,,,T"), (DW_SIGN, DW_SIGN + "flood wet\n"))
    assert said(found, "warn", "flag 'wet' is read but nothing ever sets it", at("flood wet")), found
    found, at = changed(("|T...=..==..=...T", "|T...w..==..=...T"), (DW_SIGN, DW_SIGN + "flood starter\n"))
    assert said(found, "error", "a way in lands on low ground at (4, 5)", at("|T...w..")), found
    found, at = changed((ROCKS, "|T.ww...==...,,,T"), (DW_SIGN, DW_SIGN + "flood starter\nflood starter\n"))
    assert said(found, "error", "two flood lines"), found
    found, at = changed((POND, "|ow~~..=....o\n|o.~~..=.T..o\n|oo,,,,=,,,,o\n"), (R1_RATE, "flood starter\n" + R1_RATE))
    assert said(found, "error", "in a flood (1, 16) is cut off: low ground is the only way there", at("|o.~~..=.T..o")), found
    found, at = changed(("|o....==....o\n|o.T..==..T.o", "|o....==..wwo\n|o.T..==..T.o"), (R1_RATE, "flood starter\n" + R1_RATE))
    assert said(found, "warn", "Prospector Moe stands on low ground", at("npc moe")), found     # (he is at 10, 3)


def test_a_drawn_map_names_its_locks_and_its_flood():
    d = tempfile.mkdtemp()
    try:
        p = os.path.join(d, "maps.txt")
        with open(p, "w") as f:
            f.write(SRC.replace(ROCKS, "|T.Lw...==...,,,T").replace(
                DW_SIGN, DW_SIGN + "lock 2 8\n  needs starter\n  open =\nflood starter !end\n"))
        text = mc.show("Dry Wells", p)
    finally:
        shutil.rmtree(d)
    assert "lock at (2, 8), needs starter: opens to =" in text and "low ground (w) floods when: starter !end" in text, text
    assert "  8 T.Lw...==...,,,T" in text


def test_names_and_the_file_itself():
    found, at = broken("@Clinic\n", "@Dry Wells\n")
    assert said(found, "error", "@Dry Wells is there twice", at), found
    assert not said(found, "error", "reads this map differently"), found
    found, at = broken("@Trading Post", "@Trading_Post")
    assert said(found, "error", "a map's name can't hold _", at), found
    found, at = broken("sign 6 7 DRY WELLS|", "sign 6 7 DRY W\xc9LLS|")
    assert said(found, "error", "not plain ASCII", at), found
    found, at = broken("sign 6 7 DRY WELLS|Clinic west, Post east.", "sign 6 7 DRY WELLS|Clinic to the west, Post east.")
    assert said(found, "warn", "over 24 characters", at), found
    found, at = broken("sign 6 7 DRY WELLS", "sign 5 7 DRY WELLS")
    assert said(found, "warn", "a sign on a tile you can walk on", at), found
    assert said(lint_text("# nothing here\n"), "error", "no maps")
    assert said(lint_text(SRC.replace("@Dry Wells", "@Dry Well")), "error", "the game starts in 'Dry Wells'")


def test_the_command_line_checks_lists_and_draws():
    tool = os.path.join(ROOT, "tools", "map_check.py")

    def run(*a):
        r = subprocess.run([sys.executable, tool] + list(a), capture_output=True, text=True, cwd=ROOT)
        return r.returncode, r.stdout + r.stderr
    rc, out = run()
    assert rc == 0 and out.strip().endswith("maps: 7 maps, 0 errors, 0 warnings"), out
    rc, out = run("--list")
    assert rc == 0 and "Dry Wells" in out and "16x14" in out and "Tinroof" in out, out
    rc, out = run("--show", "Cactus Flats")
    assert rc == 0 and "Boss Vex" in out and "needs beat:vex" in out and "TTTTTT1TTTTT" in out, out
    rc, out = run("--show", "Atlantis")
    assert rc == 2 and "no map 'Atlantis'" in out, out
    rc, out = run("--frobnicate")
    assert rc == 2 and "usage" in out, out
    d = tempfile.mkdtemp()
    try:
        p = os.path.join(d, "maps.txt")
        with open(p, "w") as f:
            f.write(SRC.replace("wild 40 Glowrat 3", "wild 40 Glowcat 3"))
        rc, out = run(p)
        assert rc == 1 and "no critter 'Glowcat'" in out and "1 error" in out, out
    finally:
        shutil.rmtree(d)


def test_the_gate_runs_the_map_check():
    sh = open(os.path.join(ROOT, "tools", "check.sh")).read()
    assert "tools/map_check.py" in sh and sh.index("tools/map_check.py") < sh.index("tools/talk_check.py")


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); n += 1
    print("%d map check tests passed" % n)
