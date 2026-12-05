"""The device tools, tested without a device: tools/fix_picoware_dirs.py on a small FAT32 image
built in a temporary folder, tools/push.py against a stand-in FTP connection, tools/install-to-sd.sh
on a folder that stands in for the card, and tools/sim_smoke.py's own checks without the simulator.

Nothing here touches a real disk or the network: the fixer is given an image file (never a /dev
path; the one /dev test replaces diskutil), push.py's connect() is replaced, and the installer is
given a temporary folder as its card and a stand-in diskutil.
"""
import contextlib, hashlib, io, json, os, plistlib, struct, subprocess, sys, tempfile, types
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import fix_picoware_dirs as fix
import push
import sim_smoke

SEC = 512
SPC, RSV, NFATS, FATSZ = 8, 32, 2, 8            # 4 KB clusters, data starts at sector 48
DATA = RSV + NFATS * FATSZ
NCLUS = 16
ROOT_CL, PW_CL, APPS_CL, DB_CL, WAV_CL, GAMES_CL = 2, 3, 4, 5, 6, 7


def ent(name, attr=0x20, cluster=0, size=0):
    """One 32-byte 8.3 directory entry; name is 'BASE.EXT' or '.'/'..'."""
    if name in (".", ".."):
        raw = name.ljust(11).encode()
    else:
        base, _, ext = name.partition(".")
        raw = (base.ljust(8) + ext.ljust(3)).upper().encode()
    e = bytearray(32)
    e[0:11] = raw
    e[11] = attr
    struct.pack_into("<H", e, 20, cluster >> 16)
    struct.pack_into("<H", e, 26, cluster & 0xFFFF)
    struct.pack_into("<I", e, 28, size)
    return bytes(e)


def folder(me, parent, *more):
    return ent(".", 0x10, me) + ent("..", 0x10, parent) + b"".join(more)


def our_short_names(n):
    """n of the game's own file names that fit 8.3 as they are."""
    names = sorted(x for x in fix.OURS
                   if "." in x and len(x.partition(".")[0]) <= 8 and len(x.partition(".")[2]) <= 3
                   and x.endswith(".py"))
    assert len(names) >= n, names
    return names[:n]


def make_image(path, serial=0x1234ABCD, stale=None, full=True):
    """A FAT32 volume with picoware/apps/games/dbound made the way Picoware makes it: the first
    sector written, the rest of the cluster left as it was (stale)."""
    img = bytearray((DATA + NCLUS * SPC) * SEC)
    bs = bytearray(SEC)
    struct.pack_into("<HBHB", bs, 11, SEC, SPC, RSV, NFATS)
    struct.pack_into("<I", bs, 36, FATSZ)
    struct.pack_into("<I", bs, 44, ROOT_CL)
    struct.pack_into("<I", bs, 67, serial)
    bs[82:90] = b"FAT32   "
    bs[510:512] = b"\x55\xaa"
    img[0:SEC] = bs
    for f in range(NFATS):
        for cl in (0, 1, ROOT_CL, PW_CL, APPS_CL, DB_CL, WAV_CL, GAMES_CL):
            struct.pack_into("<I", img, (RSV + f * FATSZ) * SEC + cl * 4, 0x0FFFFFFF)

    def put(cl, data, sector=0):
        off = (DATA + (cl - 2) * SPC + sector) * SEC
        img[off:off + len(data)] = data

    put(ROOT_CL, ent("PICOWARE", 0x10, PW_CL))
    put(PW_CL, folder(PW_CL, 0, ent("APPS", 0x10, APPS_CL)))
    put(APPS_CL, folder(APPS_CL, PW_CL, ent("GAMES", 0x10, GAMES_CL)))
    put(GAMES_CL, folder(GAMES_CL, APPS_CL, ent("DBOUND", 0x10, DB_CL)))
    files = [ent(n, 0x20, 0, 100) for n in our_short_names(13 if full else 5)]
    put(DB_CL, folder(DB_CL, GAMES_CL, ent("WAV", 0x10, WAV_CL), *files))   # 16 slots = a full sector
    put(WAV_CL, folder(WAV_CL, DB_CL))
    if stale is None:       # leftovers of deleted files: a 0-byte entry of ours, then plain bytes
        stale = ent(our_short_names(1)[0], 0x20, 0, 0) + bytes(range(1, 200)) * 3
    put(DB_CL, stale, sector=1)
    open(path, "wb").write(img)
    return path


def cluster_bytes(path, cl=DB_CL):
    with open(path, "rb") as f:
        f.seek((DATA + (cl - 2) * SPC) * SEC)
        return f.read(SPC * SEC)


def tool(tmp, *args):
    """Run the fixer's main() on an image; -> (exit code, what it printed)."""
    old_argv, old_backups = sys.argv, fix.BACKUPS
    sys.argv, fix.BACKUPS = ["fix_picoware_dirs.py"] + list(args), os.path.join(tmp, "sd-backups")
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            code = fix.main()
    finally:
        sys.argv, fix.BACKUPS = old_argv, old_backups
    return code, out.getvalue()


def backup_json(tmp):
    d = os.path.join(tmp, "sd-backups")
    names = [n for n in os.listdir(d) if n.endswith(".json")]
    assert len(names) == 1, names
    return os.path.join(d, names[0])


# ---- fix_picoware_dirs.py

def test_report_only_writes_nothing():
    with tempfile.TemporaryDirectory() as tmp:
        img = make_image(os.path.join(tmp, "card.img"))
        before = open(img, "rb").read()
        code, out = tool(tmp, img)
        assert code == 0 and "BROKEN" in out and "Dry run" in out, out
        assert open(img, "rb").read() == before
        assert not os.path.exists(os.path.join(tmp, "sd-backups"))


def test_apply_clears_after_the_first_sector_and_backs_up():
    with tempfile.TemporaryDirectory() as tmp:
        img = make_image(os.path.join(tmp, "card.img"))
        before = cluster_bytes(img)
        whole = open(img, "rb").read()
        code, out = tool(tmp, img, "--apply")
        assert code == 0 and "FIXED picoware/apps/games/dbound" in out, out
        after = cluster_bytes(img)
        assert after[:SEC] == before[:SEC]                      # the folder's entries are kept
        assert after[SEC:].count(0) == len(after) - SEC
        now = open(img, "rb").read()                            # and nothing else on the card moved
        lo = (DATA + (DB_CL - 2) * SPC) * SEC
        assert now[:lo] == whole[:lo] and now[lo + SPC * SEC:] == whole[lo + SPC * SEC:]
        meta = json.load(open(backup_json(tmp)))
        assert meta["serial"] == 0x1234ABCD and meta["data_sector"] == DATA
        assert open(meta["bin"], "rb").read() == before


def test_a_second_apply_is_a_no_op():
    with tempfile.TemporaryDirectory() as tmp:
        img = make_image(os.path.join(tmp, "card.img"))
        assert tool(tmp, img, "--apply")[0] == 0
        fixed = open(img, "rb").read()
        code, out = tool(tmp, img, "--apply")
        assert code == 0 and "already clean" in out and "Nothing to fix." in out, out
        assert open(img, "rb").read() == fixed
        backup_json(tmp)                                        # still just the one backup


def test_a_folder_with_room_is_left_alone():
    with tempfile.TemporaryDirectory() as tmp:
        img = make_image(os.path.join(tmp, "card.img"), full=False)
        before = open(img, "rb").read()
        code, out = tool(tmp, img, "--apply")
        assert code == 0 and "still has room" in out, out
        assert open(img, "rb").read() == before


def test_unknown_entries_that_hold_something_stop_the_fix():
    # 0 bytes long, but a folder, or pointing at a cluster: either way it may be somebody's data
    for label, stale in (("a folder", ent("PHOTOS", 0x10, 0, 0)),
                         ("has a cluster", ent("LETTER.TXT", 0x20, 9, 0)),
                         ("has a size", ent("LETTER.TXT", 0x20, 0, 12))):
        with tempfile.TemporaryDirectory() as tmp:
            img = make_image(os.path.join(tmp, "card.img"), stale=stale + b"\x07" * 64)
            before = open(img, "rb").read()
            code, out = tool(tmp, img, "--apply")
            assert code == 2 and "NOT FIXED" in out and "unknown names" in out, (label, out)
            assert open(img, "rb").read() == before, label
            assert not os.path.exists(os.path.join(tmp, "sd-backups")), label


def test_an_empty_unknown_leftover_does_not_stop_the_fix():
    with tempfile.TemporaryDirectory() as tmp:      # a failed upload's 0-byte entry holds nothing
        img = make_image(os.path.join(tmp, "card.img"), stale=ent("LETTER.TXT", 0x20, 0, 0) + b"\x07" * 64)
        code, out = tool(tmp, img, "--apply")
        assert code == 0 and "FIXED" in out, out


def test_restore_puts_the_bytes_back_and_keeps_what_was_there():
    with tempfile.TemporaryDirectory() as tmp:
        img = make_image(os.path.join(tmp, "card.img"))
        before = open(img, "rb").read()
        assert tool(tmp, img, "--apply")[0] == 0
        fixed = cluster_bytes(img)
        code, out = tool(tmp, img, "--restore", backup_json(tmp))
        assert code == 0 and "Restored 1 cluster(s)" in out, out
        assert open(img, "rb").read() == before
        undo = [n for n in os.listdir(os.path.join(tmp, "sd-backups")) if "before-restore" in n]
        assert len(undo) == 1
        assert open(os.path.join(tmp, "sd-backups", undo[0]), "rb").read() == fixed


def test_restore_refuses_another_card():
    with tempfile.TemporaryDirectory() as tmp:
        img = make_image(os.path.join(tmp, "card.img"))
        assert tool(tmp, img, "--apply")[0] == 0
        other = make_image(os.path.join(tmp, "other.img"), serial=0x0BADF00D)
        before = open(other, "rb").read()
        code, out = tool(tmp, other, "--restore", backup_json(tmp))
        assert code == 1 and "NOT RESTORED" in out and "different card" in out, out
        assert open(other, "rb").read() == before
        assert not [n for n in os.listdir(os.path.join(tmp, "sd-backups")) if "before-restore" in n]


def test_restore_refuses_a_backup_that_does_not_fit():
    with tempfile.TemporaryDirectory() as tmp:
        img = make_image(os.path.join(tmp, "card.img"))
        assert tool(tmp, img, "--apply")[0] == 0
        fixed = open(img, "rb").read()
        path = backup_json(tmp)
        good = json.load(open(path))

        def refused(change, word):
            meta = json.loads(json.dumps(good))
            change(meta)
            json.dump(meta, open(path, "w"))
            code, out = tool(tmp, img, "--restore", path)
            assert code == 1 and word in out, (word, out)
            assert open(img, "rb").read() == fixed, word

        refused(lambda m: m.update(sectors_per_cluster=64), "sectors per cluster")
        refused(lambda m: m.update(bin=m["bin"] + ".gone"), "missing")
        refused(lambda m: m["clusters"][0].update(first_sector=DATA), "layout")     # the root folder
        refused(lambda m: m["clusters"][0].update(cluster=WAV_CL, first_sector=DATA + (WAV_CL - 2) * SPC),
                "no longer at cluster")
        old = json.loads(json.dumps(good))          # a backup from before this check: still usable
        del old["serial"], old["data_sector"]
        json.dump(old, open(path, "w"))
        assert tool(tmp, img, "--restore", path)[0] == 0


def test_a_dev_path_gets_the_same_checks_as_a_volume_name():
    calls = []

    def fake_run(info):
        def run(cmd):
            calls.append(cmd)
            return 0, plistlib.dumps(info).decode()
        return run

    real, old_argv = fix.run, sys.argv
    try:
        for info, word in (({"Internal": True, "FilesystemType": "msdos", "DeviceIdentifier": "disk0s1"}, "internal"),
                           ({"Internal": False, "FilesystemType": "apfs", "DeviceIdentifier": "disk4s1"}, "not a FAT")):
            del calls[:]
            fix.run = fake_run(info)
            sys.argv = ["fix_picoware_dirs.py", "/dev/rdisk9s9", "--apply"]
            try:
                fix.main()
                assert False, "accepted " + word
            except SystemExit as e:
                assert word in str(e), e
            assert calls == [["diskutil", "info", "-plist", "/dev/rdisk9s9"]]      # never unmounted
    finally:
        fix.run, sys.argv = real, old_argv


# ---- push.py

class FakeFTP:
    def __init__(self, card):
        self.card, self.sent = card, []

    def cwd(self, p):
        pass

    def size(self, p):
        if p not in self.card:
            raise push.ftplib.error_perm("550")
        return len(self.card[p])

    def storbinary(self, cmd, f):
        self.card[cmd[5:]] = f.read()
        self.sent.append(cmd[5:])

    def retrbinary(self, cmd, cb):
        cb(self.card[cmd[5:]])

    def quit(self):
        pass

    close = quit


GAMES = "/sd/picoware/apps/games/"      # where push.py and the installer put the game


def run_push(tmp, files, card, send_all=False, dest=None):
    """push() with these local files [(rel, bytes)] and this card {remote path: bytes}."""
    local = []
    for rel, data in files:
        p = os.path.join(tmp, rel.replace("/", "_"))
        open(p, "wb").write(data)
        local.append((p, rel))
    ftp = FakeFTP(card)
    saved = (push.collect, push.connect, push.CONF_DIR, push.MANIFEST, push.time.sleep)
    push.collect, push.connect = (lambda: local), (lambda host, port: ftp)
    push.CONF_DIR, push.MANIFEST = tmp, os.path.join(tmp, "pushed.json")
    push.time.sleep = lambda s: None
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            bad = push.push("calc", 21, dest or push.DEST, False, send_all, False)
    finally:
        push.collect, push.connect, push.CONF_DIR, push.MANIFEST, push.time.sleep = saved
    return bad, ftp.sent


def test_push_sends_a_remade_wav_of_the_same_length():
    wav, code = "dbound/wav/hit.wav", "dbound/data.py"
    with tempfile.TemporaryDirectory() as tmp:
        card = {GAMES + wav: b"A" * 400}                    # from the Mac install, never pushed
        # first push: the WAV is on the card at the right size, so it is not sent again
        bad, sent = run_push(tmp, [(code, b"x = 1\n"), (wav, b"A" * 400)], card)
        assert bad == 0 and sent == [GAMES + code], sent
        man = json.load(open(os.path.join(tmp, "pushed.json")))["calc/sd/picoware/apps/games"]
        assert man[wav] == hashlib.sha1(b"A" * 400).hexdigest()
        # nothing changed: nothing is sent
        assert run_push(tmp, [(code, b"x = 1\n"), (wav, b"A" * 400)], card) == (0, [])
        # the sound is made again with the same length: now it goes over
        bad, sent = run_push(tmp, [(code, b"x = 1\n"), (wav, b"B" * 400)], card)
        assert bad == 0 and sent == [GAMES + wav], sent
        assert card[GAMES + wav] == b"B" * 400
        assert run_push(tmp, [(code, b"x = 1\n"), (wav, b"B" * 400)], card) == (0, [])


def test_push_sends_a_wav_whose_size_differs_and_code_that_changed():
    wav, code = "dbound/wav/hit.wav", "dbound/data.py"
    with tempfile.TemporaryDirectory() as tmp:
        card = {GAMES + wav: b"A" * 300, GAMES + code: b"x = 1\n"}
        bad, sent = run_push(tmp, [(code, b"x = 1\n"), (wav, b"A" * 400)], card)
        assert bad == 0 and sorted(sent) == sorted(GAMES + r for r in (code, wav))
        bad, sent = run_push(tmp, [(code, b"x = 2\n"), (wav, b"A" * 400)], card)
        assert bad == 0 and sent == [GAMES + code]


def test_push_goes_to_the_games_folder_and_refuses_beside_an_older_copy():
    # Picoware looks in picoware/apps before picoware/apps/games: a launcher left there by an
    # install from before the move is the one that runs, whatever is pushed to games/
    code = "dbound/data.py"
    assert push.DEST == GAMES.rstrip("/") and push.OLD == "/sd/picoware/apps"
    for old in ("Dustbound.py", "Dustbound.mpy"):
        with tempfile.TemporaryDirectory() as tmp:
            card = {"/sd/picoware/apps/" + old: b"old"}
            bad, sent = run_push(tmp, [(code, b"x = 1\n")], card)
            assert bad == 1 and sent == [] and list(card) == ["/sd/picoware/apps/" + old], old
            del card["/sd/picoware/apps/" + old]            # the Mac install removed it
            assert run_push(tmp, [(code, b"x = 1\n")], card) == (0, [GAMES + code])
    with tempfile.TemporaryDirectory() as tmp:              # asked to push to the old folder itself
        card = {"/sd/picoware/apps/Dustbound.py": b"old"}
        bad, sent = run_push(tmp, [("Dustbound.py", b"new")], card, dest=push.OLD)
        assert bad == 0 and card == {"/sd/picoware/apps/Dustbound.py": b"new"}


def test_push_keeps_its_records_per_folder():
    # what was pushed to picoware/apps says nothing about the file of the same name in games/
    code = "dbound/data.py"
    with tempfile.TemporaryDirectory() as tmp:
        card = {}
        assert run_push(tmp, [(code, b"x = 1\n")], card, dest=push.OLD) == (0, ["/sd/picoware/apps/" + code])
        card[GAMES + code] = b"x = 7\n"                     # another build of it, the same length
        assert run_push(tmp, [(code, b"x = 1\n")], card) == (0, [GAMES + code])
        assert card[GAMES + code] == b"x = 1\n"
        assert sorted(json.load(open(os.path.join(tmp, "pushed.json")))) == \
            ["calc/sd/picoware/apps", "calc/sd/picoware/apps/games"]


def test_the_installer_makes_the_save_folder_and_nothing_inside_it():
    sh = open(os.path.join(ROOT, "tools", "install-to-sd.sh")).read()
    assert 'mkdir -p "$SD/picoware/dustbound"' in sh
    code = [ln for ln in sh.splitlines() if "picoware/dustbound" in ln and not ln.startswith("#")]
    assert code == ['mkdir -p "$SD/picoware/dustbound"']        # made, never filled or cleared


def put(card, *rels):
    for rel in rels:
        os.makedirs(os.path.dirname(os.path.join(card, rel)), exist_ok=True)
        open(os.path.join(card, rel), "w").write("on the card before: " + rel)


def install(tmp, *rels):
    """Run tools/install-to-sd.sh on a folder that stands in for the card and already holds the
    files rels. diskutil is a stand-in that only notes how it was called.
    -> (exit code, what was printed, diskutil's calls, the card's folder)"""
    card, stub, calls = (os.path.join(tmp, n) for n in ("PICOCALC", "bin", "diskutil.calls"))
    os.makedirs(os.path.join(card, "picoware", "apps"))
    put(card, *rels)
    os.makedirs(stub)
    with open(os.path.join(stub, "diskutil"), "w") as f:
        f.write('#!/bin/sh\necho "$@" >> "%s"\n' % calls)
    os.chmod(os.path.join(stub, "diskutil"), 0o755)
    assert os.path.realpath(card).startswith(os.path.realpath(tempfile.gettempdir()) + os.sep)  # no real card
    env = dict(os.environ, SD=card, PATH=stub + os.pathsep + os.environ["PATH"])
    p = subprocess.run(["sh", os.path.join(ROOT, "tools", "install-to-sd.sh")], env=env,
                       capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr, open(calls).read().splitlines() if os.path.exists(calls) else [], card


OLDER = ("picoware/apps/Dustbound.mpy", "picoware/apps/dbound/app.mpy", "picoware/apps/dbound/wav/town.wav",
         "picoware/apps/._Dustbound.py")                # an install from before the move to games/


def test_the_installer_puts_the_game_in_the_games_folder_and_removes_an_older_copy():
    # Picoware looks in picoware/apps before picoware/apps/games, so a copy left there would run
    others = ("picoware/apps/Dustline.py", "picoware/apps/dust/game.py", "picoware/apps/games/Other.py",
              "picoware/dustbound/save.json")
    twins = ("picoware/apps/games/Dustbound.mpy", "picoware/apps/games/dbound/app.mpy")
    with tempfile.TemporaryDirectory() as tmp:
        code, out, ejects, card = install(tmp, *(OLDER + others + twins))
        assert code == 0 and "installed in Games and verified" in out, out
        assert ejects == ["eject " + card]
        apps = os.path.join(card, "picoware", "apps")
        for src, rel in push.collect():                 # the whole game, where push.py updates it
            assert open(os.path.join(card, push.DEST[len("/sd/"):], rel), "rb").read() == open(src, "rb").read(), rel
        assert sorted(os.listdir(apps)) == ["Dustline.py", "dust", "games"]
        assert sorted(os.listdir(os.path.join(apps, "games"))) == ["Dustbound.py", "Other.py", "dbound"]
        game = [n for _, _, names in os.walk(os.path.join(apps, "games", "dbound")) for n in names]
        assert len(game) == len(push.collect()) - 1 and not [n for n in game if n.endswith(".mpy")], game
        for rel in others:                              # nobody else's files, and never the save
            assert open(os.path.join(card, rel)).read() == "on the card before: " + rel
        assert os.listdir(os.path.join(card, "picoware", "dustbound")) == ["save.json"]


def test_the_installer_works_on_a_card_without_a_games_folder():
    with tempfile.TemporaryDirectory() as tmp:
        code, out, ejects, card = install(tmp)
        assert code == 0 and ejects == ["eject " + card], out
        assert sorted(os.listdir(os.path.join(card, "picoware", "apps", "games"))) == ["Dustbound.py", "dbound"]
        assert os.listdir(os.path.join(card, "picoware", "dustbound")) == []


def test_the_installer_keeps_the_older_copy_when_the_new_one_does_not_verify():
    with tempfile.TemporaryDirectory() as tmp:          # a file on the card that is not the game's
        code, out, ejects, card = install(tmp, "picoware/apps/games/dbound/leftover.py", *OLDER)
        assert code == 1 and "VERIFY FAILED" in out and ejects == [], out
        for rel in OLDER:
            assert os.path.exists(os.path.join(card, rel)), rel


# ---- sim_smoke.py (the card it builds and its own checks; the simulator itself is replaced)

def smoke(name, out, during=lambda card: None):
    """sim_smoke.run() of one scenario with a stand-in simulator: it prints out, writes a title
    line to the log and calls during(card).
    -> (problems, the simulator's arguments, what picoware/apps holds afterwards)"""
    seen = []

    def simulator(cmd, **kw):
        seen.append(list(cmd))
        card = cmd[cmd.index("--sd") + 1]
        with open(os.path.join(card, "picoware", "dustbound", "log.txt"), "w") as f:
            f.write("    0 v1.1.2 title | free 1 used 1 big 1\n")
        during(card)
        return types.SimpleNamespace(stdout=out, stderr="")

    real = sim_smoke.subprocess.run
    sim_smoke.subprocess.run = simulator
    try:
        with tempfile.TemporaryDirectory() as tmp:
            sim_smoke.make_card(tmp)
            problems = sim_smoke.run(name, tmp)[0]
            return problems, seen[0], sorted(os.listdir(os.path.join(tmp, "sd", "picoware", "apps")))
    finally:
        sim_smoke.subprocess.run = real


PARTY = "[DbScene] sound on\n[mode] party\n"          # what the party scenario must print


def test_the_smoke_opens_the_game_from_the_games_folder():
    seen = {}

    def look(card):
        apps = os.path.join(card, "picoware", "apps")
        seen.update(apps=os.listdir(apps), game=os.path.realpath(os.path.join(apps, "games", "dbound")))
    problems, cmd, after = smoke("party", PARTY, look)
    assert problems == [], problems
    assert cmd[cmd.index("--game") + 1] == "DbScene" and "--app" not in cmd
    assert seen == {"apps": ["games"], "game": os.path.realpath(os.path.join(ROOT, "apps", "dbound"))}, seen


def test_the_launch_scenario_opens_the_real_entry_beside_an_older_installs_empty_folder():
    seen = {}

    def look(card):
        seen["left"] = os.listdir(os.path.join(card, "picoware", "apps", "dbound"))
    problems, cmd, after = smoke("launch", "", look)
    assert problems == [] and seen == {"left": []}, (problems, seen)
    assert cmd[cmd.index("--game") + 1] == "Dustbound"
    assert after == ["games"]                           # the next scenario gets the card without it


def test_the_smoke_notices_code_that_is_not_this_checkouts():
    def bundled(card):      # Picoware's tree ships the game in picoware/apps: the simulator links it in
        open(os.path.join(card, "picoware", "apps", "Dustbound.mpy"), "w").close()
        os.mkdir(os.path.join(card, "picoware", "apps", "dbound"))
    problems = smoke("party", PARTY, bundled)[0]
    assert len(problems) == 2 and all("in picoware/apps, which Picoware runs instead" in s for s in problems), problems

    def repointed(card):    # ...or in games/: the simulator re-points the link of the same name
        link = os.path.join(card, "picoware", "apps", "games", "Dustbound.py")
        os.remove(link)
        os.symlink(os.path.join(ROOT, "tests", "sim", "DbScene.py"), link)
    problems = smoke("party", PARTY, repointed)[0]
    assert problems == ["the card's Dustbound.py is not this checkout's apps/Dustbound.py"], problems


def test_the_smoke_notices_a_game_that_found_no_sound_pack():
    problems = smoke("party", "[DbScene] sound off\n[mode] party\n")[0]
    assert problems == ["the sound pack was not found where the game looks for it"], problems


# ---- make_audio.py (its output: the sound pack that ships)

def wav_peaks():
    """{name: peak} of the shipped sounds, checking each is 8-bit mono 11025 Hz on the way."""
    d, out = os.path.join(ROOT, "apps", "dbound", "wav"), {}
    for n in sorted(os.listdir(d)):
        b = open(os.path.join(d, n), "rb").read()
        assert b[:4] == b"RIFF" and b[8:16] == b"WAVEfmt " and b[36:40] == b"data", n
        assert struct.unpack_from("<HHIIHH", b, 20) == (1, 1, 11025, 11025, 1, 8), n
        assert struct.unpack_from("<I", b, 40)[0] == len(b) - 44, n
        out[n[:-4]] = max(abs(x - 128) for x in b[44:])
    return out


def test_music_plus_the_loudest_effect_fits_in_8_bits():
    # Picoware adds the two and clips the sum before the volume is applied (hardware:HW-5)
    sys.path.insert(0, os.path.join(ROOT, "apps"))
    from dbound import sndinfo
    peaks = wav_peaks()
    assert set(peaks) == set(sndinfo.MUSIC_MS) | set(sndinfo.EFFECTS)
    music = max(peaks[n] for n in sndinfo.MUSIC_MS)
    fx = max(peaks[n] for n in sndinfo.EFFECTS)
    assert music + fx <= 127, (music, fx)
    assert min(peaks.values()) >= 30, peaks           # and nothing was turned down to a whisper


def test_music_lengths_match_the_files():
    sys.path.insert(0, os.path.join(ROOT, "apps"))
    from dbound import sndinfo
    for name, ms in sndinfo.MUSIC_MS.items():
        size = os.path.getsize(os.path.join(ROOT, "apps", "dbound", "wav", name + ".wav")) - 44
        assert size * 1000 // 11025 == ms, name
    # the loops the game re-triggers by length must not change length (v1.1.1 values)
    assert [sndinfo.MUSIC_MS[n] for n in sndinfo.LOOPING] == [19999, 14544, 12000]


def test_bass_lines_are_above_the_speaker_cutoff():
    import make_audio                       # hardware:HW-4: the amps cut below about 226 Hz
    for seq in (make_audio.TOWN_BASS, make_audio.ROUTE_BASS, make_audio.BATTLE_BASS):
        low = min(f for f, beats in make_audio.parse(seq) if f) * 2 ** make_audio.BASS_UP
        assert low >= 160, low              # E3 and up; it was E2 (82 Hz)


def test_the_art_sheet_draws_packed_sprites_and_grows_with_the_game():
    import preview_art
    from dbound import art, data
    w, h, img = preview_art.render()        # it crashed on packed rectangles from v1.0.1 on
    assert len(img) == w * h
    assert art.P332[3] in img[(h - preview_art.MON) * w:], "the last row of portraits is empty"
    for i in range(7):                      # more critters and looks than one sheet held
        data.SPECIES["Zz%d" % i] = None
        art.LOOKS["zz%d" % i] = (1, 2)
    try:
        w2, h2, img2 = preview_art.render()
    finally:
        for i in range(7):
            del data.SPECIES["Zz%d" % i], art.LOOKS["zz%d" % i]
    assert w2 == w and h2 > h
    assert art.P332[3] in img2[(h2 - preview_art.MON) * w2:], "the extra critters were not drawn"


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); n += 1
    print(n, "tools tests passed")
