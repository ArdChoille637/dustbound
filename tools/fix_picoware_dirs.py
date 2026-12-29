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

The fix: keep the folder's first sector (the only one Picoware initialised) and zero everything
after it. That covers the rest of the first cluster and any cluster the device chained on while
retrying, which is what the driver should have produced. Entries past the first sector are listed
before anything is written; they can only be stale data or 0-byte leftovers of failed uploads.
The tool refuses if any of them holds data under a name that isn't a Dustbound file. The FAT is not
touched (a failed upload's cluster just becomes unused space). The original bytes are saved first
(sd-backups/), and --restore puts them back.

    sudo python3 tools/fix_picoware_dirs.py              # report only (card mounted as PICOCALC)
    sudo python3 tools/fix_picoware_dirs.py --apply      # fix, then fsck (read-only) and remount
    sudo python3 tools/fix_picoware_dirs.py --apply && tools/install-to-sd.sh   # fix + install
    sudo python3 tools/fix_picoware_dirs.py --restore sd-backups/<file>.json

It unmounts the card while it works and mounts it again afterwards. It refuses internal disks.
Exit code 2 means a folder is broken but was left alone, so a chained install doesn't run.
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
# The game's folders, and where an install from before the move to games/ put them: the Mac install
# deletes those, which is only safe once they are repaired.
TARGETS = ("picoware/apps/games/dbound", "picoware/apps/games/dbound/wav",
           "picoware/apps/dbound", "picoware/apps/dbound/wav")
SFN_OK = set(b"ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 !#$%&'()-@^_`{}~")


def our_names():
    """Every name Dustbound puts in dbound/ and dbound/wav/ (from this repo), lowercased."""
    names = {"wav"}
    for sub in ("", "wav"):
        d = os.path.join(ROOT, "apps", "dbound", sub)
        names.update(n.lower() for n in os.listdir(d) if not n.startswith("."))
    return names


OURS = our_names()


def ours(short):
    """Is an 8.3 name (lowercased) one of Dustbound's, allowing ~N short forms of long names?"""
    if short in OURS:
        return True
    base, _, ext = short.partition(".")
    if "~" in base:
        stem = base.split("~")[0]
        return any(n.partition(".")[0].startswith(stem) and n.partition(".")[2][:3] == ext for n in OURS)
    return False


def plausible(e):
    """Does a 32-byte slot look like a real 8.3 entry rather than stale data?"""
    if e[0] in (0x00, 0xE5, 0x20) or e[11] == 0x0F or e[11] & 0xC0:
        return False
    return all(c in SFN_OK for c in e[0:11])


def sfn(e):
    base, ext = e[0:8].decode("latin1").rstrip(), e[8:11].decode("latin1").rstrip()
    return (base + ("." + ext if ext else "")).lower()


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
        self.serial = struct.unpack_from("<I", bs, 67)[0]       # the volume's ID: tells cards apart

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
    """-> dict with the verdict for one folder. The region to clear is everything in the folder's
    cluster chain after the first sector (the only sector Picoware initialised)."""
    cl, parent = find_dir(vol, path)
    r = {"path": path, "cluster": cl, "fix": False, "ok": False}
    if cl is None:
        r.update(msg="not on the card - nothing to do", ok=True)
        return r
    s0 = vol.read(vol.csec(cl), 1)
    names = [n for n, s, a, c, z, i in entries(s0) if n not in (".", "..")]
    r["names"] = names
    dot_ok = s0[0:11] == b".          " and s0[32:43] == b"..         "
    dot_cl = (struct.unpack_from("<H", s0, 20)[0] << 16) | struct.unpack_from("<H", s0, 26)[0]
    if not dot_ok or dot_cl != cl:
        r["msg"] = "first sector doesn't start with '.'/'..' for this folder - leaving it alone"
        return r
    if not all(ours(n.lower()) for n in names):
        r["msg"] = "first sector holds non-Dustbound names - leaving it alone"
        return r
    if any(s0[i] == 0x00 for i in range(0, SECTOR, 32)):
        r.update(msg="first sector still has room (end marker present) - lookups never reach stale data", ok=True)
        return r
    chain = vol.chain(cl)
    region = []
    if vol.spc > 1:
        region.append((vol.csec(cl) + 1, vol.spc - 1))
    region += [(vol.csec(c), vol.spc) for c in chain[1:]]
    if not region:
        r.update(msg="nothing after the first sector", ok=True)
        return r
    data = b"".join(vol.read(sec, n) for sec, n in region)
    if data.count(0) == len(data):
        r.update(msg="already clean", ok=True)
        return r
    # FAT readers stop at the first slot whose first byte is 0x00, so only entries before it are
    # visible as files ("live"); anything after it is unreachable leftovers.
    dropped, unknown, hidden, live = [], [], 0, True
    for i in range(0, len(data), 32):
        e = data[i:i + 32]
        if e[0] == 0x00:
            live = False
        elif plausible(e):
            if live:
                dropped.append((sfn(e), struct.unpack_from("<I", e, 28)[0]))
                # It holds something if it has a size, is a folder, or points at a cluster.
                if (dropped[-1][1] or e[11] & 0x10 or e[20:22] != b"\0\0" or e[26:28] != b"\0\0") \
                        and not ours(dropped[-1][0]):
                    unknown.append(dropped[-1])
            else:
                hidden += 1
    r.update(chain=chain, region=region, dropped=dropped, hidden=hidden)
    if unknown:
        r["msg"] = "past the first sector there are entries with data under unknown names %s - not touching it" % (
            ", ".join("%s (%d bytes)" % d for d in unknown[:6]))
        return r
    r["fix"] = True
    r["msg"] = "BROKEN: first sector full, stale data after it (%d cluster(s), %d KB to clear)" % (
        len(chain), sum(n for _, n in region) * SECTOR // 1024)
    return r


def run(cmd):
    p = subprocess.run(cmd, capture_output=True)     # fsck echoes garbage names: decode leniently
    return p.returncode, (p.stdout + p.stderr).decode("utf-8", "replace").strip()


def resolve(volume):
    """/Volumes/<volume>, or a /dev/... path -> (diskXsY, raw device path, mount point). Refuses
    internal disks and anything that is not a FAT volume."""
    what = volume if volume.startswith("/dev/") else "/Volumes/" + volume
    code, out = run(["diskutil", "info", "-plist", what])
    if code:
        raise SystemExit("No volume %s - is the SD card in the Mac? (diskutil list external)" % what)
    info = plistlib.loads(out.encode())
    if info.get("Internal", True) and not info.get("RemovableMediaOrExternalDevice", False):
        raise SystemExit("%s is on an internal disk - refusing." % what)
    if info.get("FilesystemType") != "msdos":
        raise SystemExit("%s is not a FAT volume (%s) - refusing." % (what, info.get("FilesystemType")))
    dev = info["DeviceIdentifier"]
    return dev, "/dev/r" + dev, info.get("MountPoint")


def restore_refusal(vol, meta):
    """Why a backup must not be written to this volume ("" = it may). A restore writes whole
    clusters at fixed sectors, so it has to be the same card, laid out the same way, with the
    same folder still in the same place."""
    if meta["sectors_per_cluster"] != vol.spc:
        return "the backup is from a card with %d sectors per cluster, this one has %d" % (
            meta["sectors_per_cluster"], vol.spc)
    if "serial" in meta and (meta["serial"] != vol.serial or meta.get("data_sector") != vol.data):
        return "the backup is from a different card (volume ID %08X, this one is %08X)" % (
            meta["serial"], vol.serial)
    blob_len = os.path.getsize(meta["bin"]) if os.path.exists(meta["bin"]) else -1
    if blob_len != len(meta["clusters"]) * vol.spc * SECTOR:
        return "the backup's .bin file is missing or not the size the .json describes"
    first = meta["clusters"][0]
    if first["first_sector"] != vol.csec(first["cluster"]):
        return "the backup's sector numbers don't fit this card's layout"
    cl, _ = find_dir(vol, meta["path"])
    if cl != first["cluster"]:
        return "%s is no longer at cluster %d on this card" % (meta["path"], first["cluster"])
    s0 = vol.read(vol.csec(cl), 1)
    dot_cl = (struct.unpack_from("<H", s0, 20)[0] << 16) | struct.unpack_from("<H", s0, 26)[0]
    if s0[0:11] != b".          " or dot_cl != cl:
        return "cluster %d does not hold that folder any more" % cl
    return ""


def give_back(*paths):
    """Under sudo, hand files we created back to the user who ran sudo."""
    if os.geteuid() == 0 and os.environ.get("SUDO_UID"):
        for p in paths:
            os.chown(p, int(os.environ["SUDO_UID"]), int(os.environ.get("SUDO_GID", "20")))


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
    if not raw or raw.startswith("/dev/"):      # a real disk, however it was named: same checks
        dev, raw, mounted = resolve(raw or a.volume)
        code, out = run(["diskutil", "unmount", "/dev/" + dev])
        if code and mounted:
            raise SystemExit("Couldn't unmount %s: %s" % (dev, out))
        print("Unmounted %s (%s) while working on it." % (a.device or a.volume, dev))
    try:
        if not os.access(raw, os.R_OK):
            raise SystemExit("Can't read %s - run with sudo." % raw)
        if a.restore:
            meta = json.load(open(a.restore))
            vol = Volume(raw, write=True)
            why = restore_refusal(vol, meta)
            if why:
                print("NOT RESTORED: %s. Nothing was written." % why)
                return 1
            blob = open(meta["bin"], "rb").read()
            n = meta["sectors_per_cluster"] * SECTOR
            os.makedirs(BACKUPS, exist_ok=True)     # what is there now, in case this is a mistake
            undo = os.path.join(BACKUPS, "%s-before-restore-%s.bin" % (
                time.strftime("%Y%m%d-%H%M%S"), meta["path"].replace("/", "_")))
            open(undo, "wb").write(b"".join(vol.read(p["first_sector"], vol.spc) for p in meta["clusters"]))
            give_back(undo)
            for part in meta["clusters"]:
                vol.write(part["first_sector"], blob[part["offset"]:part["offset"] + n])
            os.fsync(vol.fd)
            print("Restored %d cluster(s) of %s (what was there is in %s)." % (
                len(meta["clusters"]), meta["path"], undo))
            return 0
        vol = Volume(raw, write=a.apply)
        print("FAT32: %d sectors/cluster (%d KB clusters), root cluster %d" %
              (vol.spc, vol.spc * SECTOR // 1024, vol.root))
        results = [inspect(vol, p) for p in TARGETS]
        for r in results:
            print("- %s: %s" % (r["path"], r["msg"]))
            if r.get("names"):
                print("    first sector holds: %s" % ", ".join(r["names"]))
            if r.get("dropped"):
                from collections import Counter
                cnt = Counter("%s%s" % (n, "" if z == 0 else " (%d B)" % z) for n, z in r["dropped"])
                print("    leftover entries past the first sector: %s" %
                      ", ".join("%s x%d" % (k, v) if v > 1 else k for k, v in sorted(cnt.items())))
            if r.get("hidden"):
                print("    + %d unreachable leftover entr%s after the end marker" %
                      (r["hidden"], "y" if r["hidden"] == 1 else "ies"))
        if not a.no_fsck and raw.startswith("/dev/"):
            fsck(raw)
        todo = [r for r in results if r["fix"]]
        refused = [r["path"] for r in results if not (r["fix"] or r["ok"])]
        if refused:
            print("NOT FIXED (left alone): %s - don't install until this is sorted out." % ", ".join(refused))
        if not todo:
            print("Nothing to fix." if not refused else "Nothing written.")
            return 2 if refused else 0
        if not a.apply:
            print("Dry run - run again with --apply to fix %d folder(s)." % len(todo))
            return 2 if refused else 0
        os.makedirs(BACKUPS, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        for r in todo:
            base = os.path.join(BACKUPS, "%s-%s-cluster%d" % (stamp, r["path"].replace("/", "_"), r["cluster"]))
            parts, blob = [], b""
            for c in r["chain"]:
                parts.append({"cluster": c, "first_sector": vol.csec(c), "offset": len(blob)})
                blob += vol.read(vol.csec(c), vol.spc)
            open(base + ".bin", "wb").write(blob)
            json.dump({"device": raw, "path": r["path"], "sectors_per_cluster": vol.spc, "clusters": parts,
                       "bin": base + ".bin", "serial": vol.serial, "data_sector": vol.data},
                      open(base + ".json", "w"), indent=1)
            give_back(base + ".bin", base + ".json")
            s0 = vol.read(vol.csec(r["cluster"]), 1)
            for sec, n in r["region"]:
                vol.write(sec, bytes(n * SECTOR))
            os.fsync(vol.fd)
            ok = vol.read(vol.csec(r["cluster"]), 1) == s0 and all(
                vol.read(sec, n).count(0) == n * SECTOR for sec, n in r["region"])
            print("%s %s: cleared %d KB after the first sector; backup %s.json" %
                  ("FIXED" if ok else "VERIFY FAILED", r["path"], sum(n for _, n in r["region"]) * SECTOR // 1024, base))
            if not ok:
                return 1
        if not a.no_fsck and raw.startswith("/dev/"):
            fsck(raw)
        return 2 if refused else 0
    finally:
        if dev:
            cmd = ["diskutil", "mount", "/dev/" + dev]
            user = os.environ.get("SUDO_USER") if os.geteuid() == 0 else None
            code, out = run(["sudo", "-u", user] + cmd) if user else run(cmd)
            if code and user:
                code, out = run(cmd)
            print("Mounted %s again." % a.volume if code == 0 else "Remount failed: %s" % out)


if __name__ == "__main__":
    sys.exit(main())
