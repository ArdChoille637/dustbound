# The authoring tools: art_tool.py (portraits.txt, PNGs), rename.py and talk_check.py. The ones
# that write files run on a copy of the repo in a temporary folder.
import os, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(ROOT, "apps"))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from dbound import art                                  # noqa: E402
import art_tool                                         # noqa: E402


def copy():
    d = tempfile.mkdtemp(prefix="dbound-")
    for sub in ("apps", "tests", "tools"):
        shutil.copytree(os.path.join(ROOT, sub), os.path.join(d, sub),
                        ignore=shutil.ignore_patterns("__pycache__", "shots", "*.wav"))
    os.makedirs(os.path.join(d, "apps", "dbound", "wav"), exist_ok=True)
    for f in os.listdir(os.path.join(ROOT, "apps", "dbound", "wav")):     # sounds: names only
        open(os.path.join(d, "apps", "dbound", "wav", f), "w").close()
    return d


def py(d, *args):
    p = subprocess.run([sys.executable] + list(args), cwd=d, capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


def test_portraits_file_is_well_formed():
    assert art_tool.cmd_check() == 0


def test_hand_drawn_looks_replace_the_built_in_sprite():
    keep = art.PIXELS
    try:
        art.PIXELS = lambda key: art_tool.rows_of(key)
        art._spr_cache.clear()
        own = art.sprite_runs("kid", "down")
        art.PIXELS = None
        art._spr_cache.clear()
        assert own != art.sprite_runs("kid", "down")
        art.PIXELS = lambda key: ["outline off"] + ["3" * 40] * 40 if key == "critter:Gilla" else None
        g = art.creature_grid("Gilla")
        assert set(g) == {3}                              # drawn exactly as given
        art.PIXELS = lambda key: ["." * 40] * 19 + ["." * 19 + "11" + "." * 19] + ["." * 40] * 20 \
            if key == "critter:Gilla" else None
        g = art.creature_grid("Gilla")
        assert g[19 * 40 + 19] == 1 and g[19 * 40 + 18] == 3   # and the automatic outline
    finally:
        art.PIXELS = keep
        art.drop_caches()


def test_png_round_trip_and_import():
    d = copy()
    try:
        tool = os.path.join("tools", "art_tool.py")
        rc, out = py(d, tool, "export", "critter", "Yipper", "--png", "y.png", "--scale", "5")
        assert rc == 0, out
        rc, before = py(d, tool, "export", "critter", "Yipper")
        rc, out = py(d, tool, "import", "critter", "Yipper", "y.png")
        assert rc == 0 and "saved" in out, out
        rc, after = py(d, tool, "export", "critter", "Yipper")
        assert after == before                            # pixel for pixel
        rc, out = py(d, tool, "export", "look", "stranger", "--png", "s.png")
        rc, out = py(d, tool, "import", "look", "stranger", "s.png")
        assert rc == 0, out
        rc, out = py(d, tool, "check")
        assert rc == 0, out
        open(os.path.join(d, "bad.txt"), "w").write("@critter:X\n" + "0" * 39 + "\n")
        rc, out = py(d, tool, "import", "critter", "Yipper", "bad.txt")
        assert rc == 1 and "not imported" in out
        rc, out = py(d, tool, "remove", "critter", "Yipper")
        assert rc == 0 and art_tool.rows_of("critter:Yipper") is None
    finally:
        shutil.rmtree(d)


def test_rename_everywhere_keeps_every_test_and_save_working():
    d = copy()
    try:
        tool = os.path.join("tools", "rename.py")
        rc, out = py(d, tool, "Glowrat", "Gilla")
        assert rc == 2 and "already a name" in out
        rc, out = py(d, tool, "Glowrat", "Dim_mouse")       # maps.txt writes a space as "_"
        assert rc == 2 and "isn't a usable name" in out, out
        rc, out = py(d, tool, "Glowrat", "Dimmouse")
        assert rc == 0 and "nothing written" in out
        for old, new in (("Glowrat", "Dimmouse"), ("Super Stim", "Big Stim"), ("Dry Wells", "Saltpan"),
                         ("Claw", "Talon"), ("Boss Vex", "Warlord Kess")):
            rc, out = py(d, tool, old, new, "--apply")
            assert rc == 0, out
        src = open(os.path.join(d, "apps", "dbound", "data.py")).read()
        assert '"Glowrat": "Dimmouse"' in src and '"Clawmaw"' in src and "Talonmaw" not in src
        assert "give.Big_Stim" in open(os.path.join(d, "apps", "dbound", "talk.txt")).read()
        maps = open(os.path.join(d, "apps", "dbound", "maps.txt")).read()
        assert "\n@Saltpan\n" in maps and "Dry Wells" not in maps and "Dry_Wells" not in maps
        assert "wild 40 Dimmouse 3" in maps and "Warlord_Kess" not in maps and " Warlord Kess\n" in maps
        rc, out = py(d, tool, "Trading Post", "Swap Shed", "--apply")
        assert rc == 0, out
        maps = open(os.path.join(d, "apps", "dbound", "maps.txt")).read()
        assert "\n@Swap Shed\n" in maps and " Swap_Shed " in maps and "Trading" not in maps
        for t in ("test_save.py", "test_world.py", "test_talk.py", "test_battle.py", "test_notes.py"):
            rc, out = py(d, os.path.join("tests", t))
            assert rc == 0, (t, out[-800:])
        rc, out = py(d, os.path.join("tools", "evaluate_save.py"), os.path.join("tests", "fixtures", "save-playtest1.json"))
        assert rc == 0 and "VALID" in out, out[-800:]
    finally:
        shutil.rmtree(d)


def test_talk_check_plays_and_exports():
    rc, out = py(ROOT, os.path.join("tools", "talk_check.py"), "--play", "vex_after", "--karma", "5", "--choose", "3")
    assert rc == 0 and "Sweeping a clinic" in out and "echo:redeemed_vex" in out, out
    rc, out = py(ROOT, os.path.join("tools", "talk_check.py"), "--script")
    assert rc == 0 and "## Dialogue trees" in out and "Boss Vex" in out
    rc, out = py(ROOT, os.path.join("tools", "talk_check.py"), "--outline", "pip")
    assert rc == 0 and "=refuse" in out


def test_talk_check_knows_the_lists():
    tc = os.path.join("tools", "talk_check.py")
    rc, out = py(ROOT, tc)
    assert rc == 0 and " trees, 16 lists, 0 errors, 0 warnings" in out.splitlines()[-1], out
    rc, out = py(ROOT, tc, "--play", "inbox", "--flags", "beat:vex")     # what the dex would list
    lines = [" ".join(ln.split()) for ln in out.splitlines()]
    assert rc == 0 and "shows vex_after Boss Vex: What now, courier?" in lines, out
    assert any(ln.startswith("hidden volta_after Mayor Volta: What does a mayor do? [beat:volta") for ln in lines), out
    rc, out = py(ROOT, tc, "--script")
    assert rc == 0 and "### @inbox  - a list: MESSAGES on the dex" in out, out
    assert "### @term_clinic  - a list: the terminal in Clinic" in out
    assert "### @clinic_log  - the list @term_clinic" in out
    assert "### @jobs  - a list: JOBS on the dex" in out and "### @census  - the list @jobs" in out
    rc, out = py(ROOT, tc, "--play", "jobs", "--flags", "job:census,done:census,job:pup")
    lines = [" ".join(ln.split()) for ln in out.splitlines()]           # how each job stands
    assert rc == 0 and "done census Doc: Doc's Census" in lines and "open pup Pip: Pup's Sting" in lines, out
    rc, out = py(ROOT, tc, "--play", "jobs")
    assert rc == 0 and "not taken census Doc: Doc's Census" in [" ".join(ln.split()) for ln in out.splitlines()], out
    rc, out = py(ROOT, tc, "--play", "census_desk", "--choose", "1")    # taking a job shows as its effect
    assert rc == 0 and "* job.census" in out and "job:census" in out.splitlines()[-1], out


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); n += 1
    print("%d tool tests passed" % n)
