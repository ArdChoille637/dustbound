#!/usr/bin/env python3
"""Push Dustbound to the PicoCalc over WiFi using Picoware's built-in `ftp-server` app.

On the PicoCalc: Library > Applications > ftp-server (WiFi must be connected). It shows its IP;
BACK stops it. Then on the Mac:

    python3 tools/push.py                  # auto-find the device (saved host, then a LAN scan)
    python3 tools/push.py --host 192.168.0.50
    python3 tools/push.py --all            # also re-send WAVs that are already on the card
    python3 tools/push.py --dry-run        # list what would be sent

Code files are uploaded, read back and compared byte-for-byte before they are reported OK. The
sound pack (apps/dbound/wav, ~650 KB) rarely changes, so a WAV whose size on the card already
matches is skipped unless --all is given.

Quirks of the stock ftp-server that this respects: one client, one transfer at a time, one command
per packet (no pipelining), fixed passive data port 2122, no login (anyone on the LAN can write the
SD card while the app is open - close it with BACK when done), no MLSD/RNFR.
"""
import argparse
import ftplib
import io
import os
import socket
import sys
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
CONF = os.path.expanduser("~/.config/dustbound/host")
OLD_CONF = os.path.expanduser("~/.config/dustline/host")    # same PicoCalc, so reuse its address
DEST = "/sd/picoware/apps"          # SD card is mounted at /sd on the device
PKG = "dbound"


def collect():
    """[(local path, path relative to DEST)]: the entry file, the package, its sound pack."""
    out = [(os.path.join(ROOT, "apps", "Dustbound.py"), "Dustbound.py")]
    for sub in ("", "wav"):
        d = os.path.join(ROOT, "apps", PKG, sub)
        for name in sorted(os.listdir(d)):
            if name.endswith((".py", ".wav")) and not name.startswith("."):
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
        with socket.create_connection((ip, port), timeout=0.6) as s:
            s.settimeout(1.0)
            banner = s.recv(128).decode("latin1", "replace")
            return ip if "Picoware" in banner else None
    except OSError:
        return None


def find(port):
    base = local_ip().rsplit(".", 1)[0]
    with ThreadPoolExecutor(64) as ex:
        hits = [h for h in ex.map(lambda i: probe("%s.%d" % (base, i), port), range(1, 255)) if h]
    return hits[0] if hits else None


def ensure_dirs(ftp, path):
    cur = ""
    for part in [p for p in path.split("/") if p]:
        cur += "/" + part
        try:
            ftp.mkd(cur)
        except ftplib.error_perm:
            pass                     # already exists


def remote_size(ftp, path):
    try:
        return ftp.size(path)
    except ftplib.Error:
        return None


def push(host, port, dest, dry, send_all):
    files = collect()
    if dry:
        for src, rel in files:
            print("would send %-26s %7d bytes -> %s/%s" % (rel, os.path.getsize(src), dest, rel))
        return 0
    ftp = ftplib.FTP()
    ftp.connect(host, port, timeout=30)
    ftp.login()
    ftp.set_pasv(True)
    ftp.voidcmd("TYPE I")
    ensure_dirs(ftp, dest + "/" + PKG + "/wav")
    bad = sent = skipped = 0
    for src, rel in files:
        data = open(src, "rb").read()
        remote = dest + "/" + rel
        if rel.endswith(".wav") and not send_all and remote_size(ftp, remote) == len(data):
            skipped += 1
            continue
        ftp.storbinary("STOR " + remote, io.BytesIO(data))
        sent += 1
        if rel.endswith(".wav"):     # big + binary: a size check keeps the push quick
            ok = remote_size(ftp, remote) == len(data)
        else:
            buf = io.BytesIO()
            ftp.retrbinary("RETR " + remote, buf.write)
            ok = buf.getvalue() == data
        bad += not ok
        print("%-4s %-26s %7d bytes" % ("OK" if ok else "FAIL", rel, len(data)))
    if skipped:
        print("     (%d sound file(s) already on the card - skipped; --all re-sends them)" % skipped)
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
    ap.add_argument("--all", action="store_true", help="re-send WAVs even if already on the card")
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
        bad = push(host, a.port, a.dest, a.dry_run, a.all)
    except (OSError, ftplib.Error) as e:
        print("push failed:", type(e).__name__, e)
        return 1
    if not a.dry_run:
        os.makedirs(os.path.dirname(CONF), exist_ok=True)
        open(CONF, "w").write(host)
        print("%s - press BACK on the PicoCalc to close ftp-server, then open Dustbound." %
              ("DONE" if not bad else "%d file(s) FAILED" % bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
