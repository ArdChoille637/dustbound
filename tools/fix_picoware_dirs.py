#!/usr/bin/env python3
"""Repair folders that Picoware itself created on a PicoCalc SD card (FAT32).

The bug (Picoware src/MicroPython/sd/fat32.c):
  fat32_dir_create_unlocked() writes only the FIRST 512-byte sector of a new folder's cluster
  ("." and ".." plus zeros). The cluster's other sectors keep stale bytes from deleted files.
  Picoware always writes a long-name entry, so every file takes two 32-byte slots. Once a folder
  made on the device holds 7 files, its first sector is full and every lookup of a name that is
  not in it runs into the stale bytes. Creating an 8th file then fails ("550 Failed to open file"
  over FTP). Reading the stale bytes can also crash the device:
  fat32_dir_read_unlocked() uses the stale long-name sequence number unchecked as a buffer offset.

The fix: zero exactly the never-initialised sectors (2nd..last) of the folder's single cluster,
which is what the driver should have done. Nothing else on the card is touched. The original bytes
are saved first (sd-backups/), and --restore puts them back.

    sudo python3 tools/fix_picoware_dirs.py              # report only (card mounted as PICOCALC)
    sudo python3 tools/fix_picoware_dirs.py --apply      # fix, then fsck (read-only) and remount
    sudo python3 tools/fix_picoware_dirs.py --restore sd-backups/<file>.json

It unmounts the card while it works and mounts it again afterwards. It refuses internal disks.
"""
import argparse
import json
import os
import plistlib
import struct
import subprocess
import sys
import time

SECTOR = 512
EOC = 0x0FFFFFF8
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
BACKUPS = os.path.join(ROOT, "sd-backups")
TARGETS = ("picoware/apps/dbound", "picoware/apps/dbound/wav")
EXPECTED = ("dustbound.py", "app.py", "art.py", "battle.py", "data.py", "fight.py", "menus.py",
            "mon.py", "scene.py", "snd.py", "sndinfo.py", "ui.py", "world.py", ".wav")


class Volume:
    def __init__(self, path, write=False):
        self.path = path
        self.fd = os.open(path, os.O_RDWR if write else os.O_RDONLY)
        bs = self.read(0, 1)
        if bs[510:512] != b"\x55\xaa":
            raise SystemExit("%s: no FAT boot sector (55AA missing)" % path)
        bps, spc, rsv, nfats = struct.unpack_from("<HBHB", bs, 11)
        if bps != SECTOR or bs[82:90] != b"FAT32   ":
            raise SystemExit("%s: not FAT32 with 512-byte sectors" % path)
        self.spc, self.rsv, self.nfats = spc, rsv, nfats
        self.fatsz = struct.unpack_from("<I", bs, 36)[0]
        self.root = struct.unpack_from("<I", bs, 44)[0]
        self.data = rsv + nfats * self.fatsz

    def read(self, sector, count):
        b = os.pread(self.fd, count * SECTOR, sector * SECTOR)
        if len(b) != count * SECTOR:
            raise SystemExit("short read at sector %d" % sector)
        return b

    def write(self, sector, data):
        assert len(data) % SECTOR == 0
        if os.pwrite(self.fd, data, sector * SECTOR) != len(data):
            raise SystemExit("short write at sector %d" % sector)

    def csec(self, cluster):
        return self.data + (cluster - 2) * self.spc

    def fat(self, cluster):
        off = cluster * 4
        return struct.unpack_from("<I", self.read(self.rsv + off // SECTOR, 1), off % SECTOR)[0] & 0x0FFFFFFF

    def chain(self, cluster, limit=4096):
        out = []
        while 2 <= cluster < EOC and len(out) < limit:
            out.append(cluster)
            cluster = self.fat(cluster)
        return out


def entries(raw):
    """Live entries in a block of directory bytes: (name, short, attr, cluster, size, slot).
    Stops at the end marker (first byte 0x00)."""
    lfn = {}
    for i in range(0, len(raw) - 31, 32):
        e = raw[i:i + 32]
        if e[0] == 0x00:
            return
        if e[0] == 0xE5:
            lfn = {}
            continue
        if e[11] == 0x0F:
            lfn[e[0] & 0x3F] = (e[1:11] + e[14:26] + e[28:32]).decode("utf-16-le", "replace")
            continue
        base, ext = e[0:8].decode("latin1").rstrip(), e[8:11].decode("latin1").rstrip()
        short = base + ("." + ext if ext else "")
        name = "".join(lfn[k] for k in sorted(lfn)).split("\x00")[0].rstrip("￿") if lfn else short
        lfn = {}
        cl = (struct.unpack_from("<H", e, 20)[0] << 16) | struct.unpack_from("<H", e, 26)[0]
        yield name, short, e[11], cl, struct.unpack_from("<I", e, 28)[0], i // 32


def find_dir(vol, path):
    """(cluster, parent cluster) of a folder, reading parents one sector at a time so a damaged
    folder is never read past the entry we need."""
    cl, parent = vol.root, 0
    for part in path.split("/"):
        hit, end = None, False
        for c in vol.chain(cl):
            for s in range(vol.spc):
                sec = vol.read(vol.csec(c) + s, 1)
                for name, short, attr, sub, size, slot in entries(sec):
                    if part.lower() in (name.lower(), short.lower()) and attr & 0x10:
                        hit = sub
                        break
                end = any(sec[i] == 0x00 for i in range(0, SECTOR, 32))
                if hit or end:
                    break
            if hit or end:
                break
        if not hit:
            return None, None
        parent, cl = cl, hit
    return cl, parent


def inspect(vol, path):
    """-> dict with the verdict for one folder."""
    cl, parent = find_dir(vol, path)
    r = {"path": path, "cluster": cl, "fix": False}
    if cl is None:
        r["msg"] = "not on the card - nothing to do"
        return r
    s0 = vol.read(vol.csec(cl), 1)
    names = [n for n, s, a, c, z, i in entries(s0) if n not in (".", "..")]
    r["names"] = names
    dot_ok = s0[0:11] == b".          " and s0[32:43] == b"..         "
    dot_cl = (struct.unpack_from("<H", s0, 20)[0] << 16) | struct.unpack_from("<H", s0, 26)[0]
    if not dot_ok or dot_cl != cl:
        r["msg"] = "first sector doesn't start with '.'/'..' for this folder - leaving it alone"
        return r
    chain = vol.chain(cl)
    if len(chain) != 1:
        r["msg"] = "folder spans %d clusters - not the simple case, leaving it alone" % len(chain)
        return r
    if vol.spc == 1:
        r["msg"] = "1-sector clusters - this card can't have the stale-sector problem"
        return r
    if any(s0[i] == 0x00 for i in range(0, SECTOR, 32)):
        r["msg"] = "first sector still has room (end marker present) - lookups never reach stale data"
        return r
    rest = vol.read(vol.csec(cl) + 1, vol.spc - 1)
    if rest.count(0) == len(rest):
        r["msg"] = "already clean"
        return r
    # Stale bytes can include old directory entries from deleted folders. Name any that look like
    # Dustbound files: these folders only ever held Dustbound files, which get re-copied anyway.
    seen = []
    for i in range(0, len(rest), 32):
        e = rest[i:i + 32]
        if e[11] == 0x0F and 1 <= (e[0] & 0x3F) <= 20:
            txt = (e[1:11] + e[14:26] + e[28:32]).decode("utf-16-le", "replace").split("\x00")[0]
            if any(x in txt.lower() for x in EXPECTED):
                seen.append(txt)
    r["seen"] = seen
    r["fix"] = True
    r["stale"] = sum(1 for k in range(vol.spc - 1) if rest[k * SECTOR:(k + 1) * SECTOR].count(0) != SECTOR)
    r["msg"] = "BROKEN: first sector full, %d of %d later sectors hold stale bytes" % (r["stale"], vol.spc - 1)
    return r


def run(cmd):
    p = subprocess.run(cmd, capture_output=True)     # fsck echoes garbage names: decode leniently
    return p.returncode, (p.stdout + p.stderr).decode("utf-8", "replace").strip()


def resolve(volume):
    """/Volumes/<volume> -> (diskXsY, raw device path, mount point). Refuses internal disks."""
    code, out = run(["diskutil", "info", "-plist", "/Volumes/" + volume])
    if code:
        raise SystemExit("No volume /Volumes/%s - is the SD card in the Mac? (diskutil list external)" % volume)
    info = plistlib.loads(out.encode())
    if info.get("Internal", True) and not info.get("RemovableMediaOrExternalDevice", False):
        raise SystemExit("/Volumes/%s is on an internal disk - refusing." % volume)
    if info.get("FilesystemType") != "msdos":
        raise SystemExit("/Volumes/%s is not a FAT volume (%s) - refusing." % (volume, info.get("FilesystemType")))
    dev = info["DeviceIdentifier"]
    return dev, "/dev/r" + dev, info.get("MountPoint")


def fsck(raw):
    code, out = run(["fsck_msdos", "-n", raw])
    lines = [ln for ln in out.splitlines() if ln.strip()]
    if code < 0:
        print("  fsck_msdos -n (read-only) crashed (signal %d) - the stale entries confuse it too" % -code)
    else:
        print("  fsck_msdos -n (read-only): exit %d%s" % (code, " (clean)" if code == 0 else ""))
    for ln in lines[-12:]:
        print("   |", ln)
    return code


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("device", nargs="?", help="raw device or image (default: the card mounted as --volume)")
    ap.add_argument("--volume", default="PICOCALC")
    ap.add_argument("--apply", action="store_true", help="zero the stale sectors (after backing them up)")
    ap.add_argument("--restore", metavar="BACKUP_JSON", help="put backed-up bytes back")
    ap.add_argument("--no-fsck", action="store_true")
    a = ap.parse_args()

    dev = mounted = None
    raw = a.device
    if not raw:
        dev, raw, mounted = resolve(a.volume)
        code, out = run(["diskutil", "unmount", "/dev/" + dev])
        if code:
            raise SystemExit("Couldn't unmount %s: %s" % (dev, out))
        print("Unmounted %s (%s) while working on it." % (a.volume, dev))
    try:
        if not os.access(raw, os.R_OK):
            raise SystemExit("Can't read %s - run with sudo." % raw)
        if a.restore:
            meta = json.load(open(a.restore))
            vol = Volume(raw, write=True)
            data = open(meta["bin"], "rb").read()
            vol.write(meta["first_sector"], data)
            os.fsync(vol.fd)
            print("Restored %d bytes at sector %d." % (len(data), meta["first_sector"]))
            return 0
        vol = Volume(raw, write=a.apply)
        print("FAT32: %d sectors/cluster (%d KB clusters), root cluster %d" %
              (vol.spc, vol.spc * SECTOR // 1024, vol.root))
        results = [inspect(vol, p) for p in TARGETS]
        for r in results:
            print("- %s: %s" % (r["path"], r["msg"]))
            if r.get("names"):
                print("    first sector holds: %s" % ", ".join(r["names"]))
            if r.get("seen"):
                print("    stale area mentions: %s (old/unfinished entries - files get re-copied)" %
                      ", ".join(r["seen"][:8]))
        if not a.no_fsck and raw.startswith("/dev/"):
            fsck(raw)
        todo = [r for r in results if r["fix"]]
        if not todo:
            print("Nothing to fix.")
            return 0
        if not a.apply:
            print("Dry run - run again with --apply to fix %d folder(s)." % len(todo))
            return 0
        os.makedirs(BACKUPS, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        for r in todo:
            first = vol.csec(r["cluster"])
            orig = vol.read(first, vol.spc)
            base = os.path.join(BACKUPS, "%s-%s-cluster%d" % (stamp, r["path"].replace("/", "_"), r["cluster"]))
            open(base + ".bin", "wb").write(orig)
            json.dump({"device": raw, "path": r["path"], "cluster": r["cluster"], "first_sector": first,
                       "sectors": vol.spc, "bin": base + ".bin"}, open(base + ".json", "w"), indent=1)
            vol.write(first + 1, bytes((vol.spc - 1) * SECTOR))
            os.fsync(vol.fd)
            after = vol.read(first, vol.spc)
            ok = after[:SECTOR] == orig[:SECTOR] and after[SECTOR:].count(0) == (vol.spc - 1) * SECTOR
            print("%s %s: zeroed %d sector(s); backup %s.json" %
                  ("FIXED" if ok else "VERIFY FAILED", r["path"], vol.spc - 1, base))
            if not ok:
                return 1
        if not a.no_fsck and raw.startswith("/dev/"):
            fsck(raw)
        return 0
    finally:
        if dev:
            code, out = run(["diskutil", "mount", "/dev/" + dev])
            print("Mounted %s again." % a.volume if code == 0 else "Remount failed: %s" % out)


if __name__ == "__main__":
    sys.exit(main())
