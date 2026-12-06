#!/usr/bin/env python3
"""Push Dustbound UPDATES to the PicoCalc over WiFi using Picoware's built-in `ftp-server` app.

The first install must come from the Mac (tools/install-to-sd.sh). Picoware's FAT32 driver only
initialises the first sector of a folder it creates, so a folder made over FTP breaks at its 8th
file: "550 Failed to open file", and reading it can crash the device (docs/HARDWARE.md). This tool
therefore never creates folders: it refuses until dbound/ and dbound/wav/ exist from a Mac install.
The game lies in Picoware's games folder (picoware/apps/games). It also refuses while a copy from
before that move is still in picoware/apps: Picoware would run that one, and the Mac install
removes it.

On the PicoCalc: Library > Applications > ftp-server (WiFi must be connected). It shows its IP;
BACK stops it. Then on the Mac:

    python3 tools/push.py                  # auto-find the device (saved host, then a LAN scan)
    python3 tools/push.py --host 192.168.0.50
    python3 tools/push.py --all            # re-send everything, even files already on the card
    python3 tools/push.py --verify         # also read code files back and compare byte-for-byte
    python3 tools/push.py --dry-run        # list what would be sent

Pushes are incremental and resumable: ~/.config/dustbound/pushed.json remembers what is on the card,
so only changed files are sent and an interrupted push carries on where it stopped. Every upload is
checked against its size on the card (SIZE) before it is reported OK.

Quirks of the stock ftp-server that this respects: one client, one transfer at a time, one command
per packet, fixed passive data port 2122, no login (anyone on the LAN can write the SD card while
the app is open - close it with BACK when done). It buffers up to 64 KB per transfer on a Pico 2 W,
so files are not read back unless asked. There is a short pause between files, and the push stops
early if the device stops answering.
"""
import argparse
import ftplib
import hashlib
import io
import json
import os
import socket
import sys
import time
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
CONF_DIR = os.path.expanduser("~/.config/dustbound")
CONF = os.path.join(CONF_DIR, "host")
MANIFEST = os.path.join(CONF_DIR, "pushed.json")
OLD_CONF = os.path.expanduser("~/.config/dustline/host")    # same PicoCalc, so reuse its address
DEST = "/sd/picoware/apps/games"    # SD card is mounted at /sd on the device; Picoware's games folder
OLD = "/sd/picoware/apps"           # where earlier versions lay: Picoware looks here first
PKG = "dbound"
PAUSE_S = 1.0                       # breathing room between files for the device's heap + WiFi


def collect():
    """[(local path, path relative to DEST)]: entry file, package code, then the sound pack."""
    out = [(os.path.join(ROOT, "apps", "Dustbound.py"), "Dustbound.py")]
    for sub in ("", "wav"):
        d = os.path.join(ROOT, "apps", PKG, sub)
        for name in sorted(os.listdir(d)):
            if name.endswith((".py", ".wav", ".txt")) and not name.startswith("."):
                out.append((os.path.join(d, name), "/".join(p for p in (PKG, sub, name) if p)))
    return out


def local_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    finally:
        s.close()


def probe(ip, port):
    try:
        with socket.create_connection((ip, port), timeout=0.8) as s:
            s.settimeout(1.5)
            banner = s.recv(128).decode("latin1", "replace")
            return ip if "Picoware" in banner else None
    except OSError:
        return None


def find(port):
    base = local_ip().rsplit(".", 1)[0]
    with ThreadPoolExecutor(64) as ex:
        hits = [h for h in ex.map(lambda i: probe("%s.%d" % (base, i), port), range(1, 255)) if h]
    return hits[0] if hits else None


def connect(host, port):
    ftp = ftplib.FTP()
    ftp.connect(host, port, timeout=30)
    ftp.login()
    ftp.set_pasv(True)
    ftp.voidcmd("TYPE I")
    return ftp


def dirs_exist(ftp, *paths):
    """Never MKD: folders that Picoware creates itself are only partly initialised and break once
    they hold 7 files (docs/HARDWARE.md), so the folders must come from a Mac install first."""
    for p in paths:
        try:
            ftp.cwd(p)
        except ftplib.error_perm:
            return p
    ftp.cwd("/")
    return None


def remote_size(ftp, path):
    try:
        return ftp.size(path)
    except ftplib.error_perm:
        return None


def load_manifest(host):
    try:
        m = json.load(open(MANIFEST))
        return m.get(host, {})
    except (OSError, ValueError):
        return {}


def save_manifest(host, files):
    try:
        m = json.load(open(MANIFEST))
    except (OSError, ValueError):
        m = {}
    m[host] = files
    os.makedirs(CONF_DIR, exist_ok=True)
    with open(MANIFEST, "w") as f:
        json.dump(m, f, indent=1, sort_keys=True)


def send_one(ftp, remote, data, verify):
    """Upload, then check the size on the card (and the bytes, if verify). True if it matches."""
    ftp.storbinary("STOR " + remote, io.BytesIO(data))
    if remote_size(ftp, remote) != len(data):
        return False
    if verify:
        buf = io.BytesIO()
        ftp.retrbinary("RETR " + remote, buf.write)
        return buf.getvalue() == data
    return True


def push(host, port, dest, dry, send_all, verify):
    files = collect()
    dest = dest.rstrip("/")             # --dest /sd/picoware/apps/games/ is the same folder
    if dry:
        for src, rel in files:
            print("would send %-26s %7d bytes -> %s/%s" % (rel, os.path.getsize(src), dest, rel))
        return 0
    card = host + dest                  # what is on the card is remembered per folder
    done = {} if send_all else load_manifest(card)
    ftp = connect(host, port)
    missing = dirs_exist(ftp, dest + "/" + PKG, dest + "/" + PKG + "/wav")
    if missing:
        print("%s isn't on the card. Do the first install from the Mac (tools/install-to-sd.sh):" % missing)
        print("folders Picoware creates over FTP break after 7 files. Updates over WiFi work after that.")
        ftp.quit()
        return len(files)
    old = [n for n in ("Dustbound.py", "Dustbound.mpy")
           if dest != OLD and remote_size(ftp, OLD + "/" + n) is not None]
    if old:
        print("An older copy (%s/%s) is still on the card, and Picoware runs that one instead of the"
              % (OLD, old[0]))
        print("game in %s. Put the card in the Mac and run tools/install-to-sd.sh once: it" % dest)
        print("removes the old copy. Updates over WiFi work after that.")
        ftp.quit()
        return len(files)
    bad = skipped = streak = 0
    for src, rel in files:
        data = open(src, "rb").read()
        digest = hashlib.sha1(data).hexdigest()
        remote = dest + "/" + rel
        if not send_all:
            # A WAV that was never pushed (it came with the Mac install) is taken on its size; once
            # it has been pushed its digest decides, so a re-made WAV of the same length is sent.
            known = done.get(rel) == digest or (rel.endswith(".wav") and rel not in done)
            if known and remote_size(ftp, remote) == len(data):
                if done.get(rel) != digest:         # taken on its size once: from now on by digest
                    done[rel] = digest
                    save_manifest(card, done)
                skipped += 1
                continue
        ok, err = False, ""
        for attempt in range(3):
            try:
                ok = send_one(ftp, remote, data, verify and not rel.endswith(".wav"))
                err = "" if ok else "size/bytes differ on the card"
                if ok:
                    break
            except (OSError, EOFError, ftplib.Error) as e:
                err = "%s %s" % (type(e).__name__, e)
            time.sleep(2.0 * (attempt + 1))         # let the device recover, then start clean
            try:
                ftp.close()
            except Exception:
                pass
            try:
                ftp = connect(host, port)
            except (OSError, ftplib.Error) as e:
                err = "device stopped answering (%s)" % e
                break
        print("%-4s %-26s %7d bytes%s" % ("OK" if ok else "FAIL", rel, len(data),
                                          "  (" + err + ")" if err else ""))
        if ok:
            done[rel] = digest
            save_manifest(card, done)               # progress survives a crash mid-push
            streak = 0
        else:
            bad += 1
            streak += 1
            if streak >= 2 or err.startswith("device stopped"):
                left = len(files) - files.index((src, rel)) - 1
                print("Stopping: the PicoCalc's ftp-server stopped responding (%d file(s) not tried)." % left)
                print("On the PicoCalc press BACK (or power-cycle it if frozen), reopen ftp-server and run")
                print("this again - files already sent are skipped.")
                return bad + left
        time.sleep(PAUSE_S)
    if skipped:
        print("     (%d file(s) already on the card and unchanged - skipped; --all re-sends them)" % skipped)
    try:
        ftp.quit()
    except Exception:
        pass
    return bad


def saved_host(port):
    for p in (CONF, OLD_CONF):
        if os.path.exists(p):
            h = open(p).read().strip()
            if h and probe(h, port):
                return h
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", help="PicoCalc IP (shown by the ftp-server app); default: saved or auto-found")
    ap.add_argument("--port", type=int, default=2121)
    ap.add_argument("--dest", default=DEST)
    ap.add_argument("--all", action="store_true", help="re-send every file, even unchanged ones")
    ap.add_argument("--verify", action="store_true", help="read code files back and compare bytes")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    host = a.host or os.environ.get("DUSTBOUND_HOST")
    if not host and not a.dry_run:
        host = saved_host(a.port)
        if not host:
            print("scanning the LAN for the ftp-server app on port %d ..." % a.port)
            host = find(a.port)
        if not host:
            print("No PicoCalc found. Start Library > Applications > ftp-server on the device "
                  "(WiFi connected), or pass --host <ip>.")
            return 2
    try:
        bad = push(host, a.port, a.dest, a.dry_run, a.all, a.verify)
    except (OSError, EOFError, ftplib.Error) as e:
        print("push failed:", type(e).__name__, e)
        print("Check the PicoCalc: reopen ftp-server (power-cycle it if frozen) and run this again.")
        return 1
    if not a.dry_run:
        os.makedirs(CONF_DIR, exist_ok=True)
        open(CONF, "w").write(host)
        if not bad:
            print("DONE - press BACK on the PicoCalc to close ftp-server, then open Dustbound.")
        else:
            print("%d file(s) not on the card yet - don't launch Dustbound until a push says DONE." % bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
