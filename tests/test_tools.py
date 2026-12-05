"""The device tools, tested without a device: tools/fix_picoware_dirs.py on a small FAT32 image
built in a temporary folder, and tools/push.py against a stand-in FTP connection.

Nothing here touches a real disk or the network: the fixer is given an image file (never a /dev
path; the one /dev test replaces diskutil), and push.py's connect() is replaced.
"""
import contextlib, hashlib, io, json, os, plistlib, struct, sys, tempfile
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import fix_picoware_dirs as fix
import push

SEC = 512
SPC, RSV, NFATS, FATSZ = 8, 32, 2, 8            # 4 KB clusters, data starts at sector 48
DATA = RSV + NFATS * FATSZ
NCLUS = 16
ROOT_CL, PW_CL, APPS_CL, DB_CL, WAV_CL = 2, 3, 4, 5, 6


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
    """A FAT32 volume with picoware/apps/dbound made the way Picoware makes it: the first sector
    written, the rest of the cluster left as it was (stale)."""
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
        for cl in (0, 1, ROOT_CL, PW_CL, APPS_CL, DB_CL, WAV_CL):
            struct.pack_into("<I", img, (RSV + f * FATSZ) * SEC + cl * 4, 0x0FFFFFFF)

    def put(cl, data, sector=0):
        off = (DATA + (cl - 2) * SPC + sector) * SEC
        img[off:off + len(data)] = data

    put(ROOT_CL, ent("PICOWARE", 0x10, PW_CL))
    put(PW_CL, folder(PW_CL, 0, ent("APPS", 0x10, APPS_CL)))
    put(APPS_CL, folder(APPS_CL, PW_CL, ent("DBOUND", 0x10, DB_CL)))
    files = [ent(n, 0x20, 0, 100) for n in our_short_names(13 if full else 5)]
    put(DB_CL, folder(DB_CL, APPS_CL, ent("WAV", 0x10, WAV_CL), *files))    # 16 slots = a full sector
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
        assert code == 0 and "FIXED picoware/apps/dbound" in out, out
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


def run_push(tmp, files, card, send_all=False):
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
            bad = push.push("calc", 21, "/sd/picoware/apps", False, send_all, False)
    finally:
        push.collect, push.connect, push.CONF_DIR, push.MANIFEST, push.time.sleep = saved
    return bad, ftp.sent


def test_push_sends_a_remade_wav_of_the_same_length():
    wav, code = "dbound/wav/hit.wav", "dbound/data.py"
    with tempfile.TemporaryDirectory() as tmp:
        card = {"/sd/picoware/apps/" + wav: b"A" * 400}     # from the Mac install, never pushed
        # first push: the WAV is on the card at the right size, so it is not sent again
        bad, sent = run_push(tmp, [(code, b"x = 1\n"), (wav, b"A" * 400)], card)
        assert bad == 0 and sent == ["/sd/picoware/apps/" + code], sent
        man = json.load(open(os.path.join(tmp, "pushed.json")))["calc"]
        assert man[wav] == hashlib.sha1(b"A" * 400).hexdigest()
        # nothing changed: nothing is sent
        assert run_push(tmp, [(code, b"x = 1\n"), (wav, b"A" * 400)], card) == (0, [])
        # the sound is made again with the same length: now it goes over
        bad, sent = run_push(tmp, [(code, b"x = 1\n"), (wav, b"B" * 400)], card)
        assert bad == 0 and sent == ["/sd/picoware/apps/" + wav], sent
        assert card["/sd/picoware/apps/" + wav] == b"B" * 400
        assert run_push(tmp, [(code, b"x = 1\n"), (wav, b"B" * 400)], card) == (0, [])


def test_push_sends_a_wav_whose_size_differs_and_code_that_changed():
    wav, code = "dbound/wav/hit.wav", "dbound/data.py"
    with tempfile.TemporaryDirectory() as tmp:
        card = {"/sd/picoware/apps/" + wav: b"A" * 300, "/sd/picoware/apps/" + code: b"x = 1\n"}
        bad, sent = run_push(tmp, [(code, b"x = 1\n"), (wav, b"A" * 400)], card)
        assert bad == 0 and sorted(sent) == sorted("/sd/picoware/apps/" + r for r in (code, wav))
        bad, sent = run_push(tmp, [(code, b"x = 2\n"), (wav, b"A" * 400)], card)
        assert bad == 0 and sent == ["/sd/picoware/apps/" + code]


def test_the_installer_makes_the_save_folder_and_nothing_inside_it():
    sh = open(os.path.join(ROOT, "tools", "install-to-sd.sh")).read()
    assert 'mkdir -p "$SD/picoware/dustbound"' in sh
    code = [ln for ln in sh.splitlines() if "picoware/dustbound" in ln and not ln.startswith("#")]
    assert code == ['mkdir -p "$SD/picoware/dustbound"']        # made, never filled or cleared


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
