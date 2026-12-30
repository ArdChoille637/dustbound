# dbound/book.py - text kept on the SD card and read one block at a time, so writing costs almost
# no heap: the game keeps only where each block starts. A book is a plain ASCII file of blocks,
# each opened by a line "@<id>" and running to the next "@" line. Lines starting with "#" are
# comments and blank lines are skipped. Used for dialogue trees (talk.txt), the ending
# (ending.txt), pixel portraits and sprites (portraits.txt) and the maps (maps.txt, world.py).
# notes.txt keeps its older one-line format (notes.py).
from gc import collect

CHUNK = 1024
ROOT = "picoware/apps/games/dbound/"            # storage path (no leading slash), beside the code
REC = 5                                         # bytes a block takes in the index


def _tag(bid):
    h = 0
    for c in bid:
        h = (h * 31 + ord(c)) & 0xFFFF
    return h


class Book:
    """The index is one bytearray, five bytes a block: a 16-bit tag of the block's name and where
    it starts (24 bits), in file order, with the end of the file as a last entry. (A dict of names
    and offsets cost 58 bytes a block on the PicoCalc.) Two names may share a tag, so the "@" line
    that is read back decides."""
    def __init__(self, name):
        self.path = ROOT + name
        self.at = None                      # the index, built on first use

    def _scan(self, st, names=None):
        """Read the file in small chunks and note where each block starts (ASCII only, so a byte
        offset is a character offset). names: a list to add every block's name to."""
        at, pos, carry, start = bytearray(), 0, "", 0
        more = True
        while more:
            s = st.read(self.path, "r", pos, CHUNK)
            more = len(s) == CHUNK
            pos += len(s)
            carry += s
            i = 0
            while i < len(carry):
                j = carry.find("\n", i)
                if j < 0:
                    if more:
                        break
                    j = len(carry)
                if carry[i] == "@":
                    bid = carry[i + 1:j].strip()
                    self._add(at, _tag(bid), start + i)
                    if names is not None:
                        names.append(bid)
                i = j + 1
            start += min(i, len(carry))
            carry = carry[i:]
        if at:
            self._add(at, 0, pos)
        return at

    @staticmethod
    def _add(at, tag, off):
        at.append(tag >> 8)
        at.append(tag & 255)
        at.append(off >> 16)
        at.append(off >> 8 & 255)
        at.append(off & 255)

    def block(self, st, bid):
        """The block's lines without its "@" line, comments or blank lines, or None when the
        block doesn't exist or the card can't be read. Picoware's Storage.read returns "" instead
        of raising on a read error, so a short or stale read counts as a failure and the index is
        dropped, to be scanned again next time."""
        try:
            if not self.at:
                at = self._scan(st)
                collect()                   # the scan leaves the heap full of scraps: the index stays,
                self.at = bytearray(at) or None     # so it goes into the gap they leave, not above them
            at, tag = self.at, _tag(bid)
            for i in range(0, len(at) - REC, REC):
                if at[i] << 8 | at[i + 1] != tag:
                    continue
                off = at[i + 2] << 16 | at[i + 3] << 8 | at[i + 4]
                n = (at[i + 7] << 16 | at[i + 8] << 8 | at[i + 9]) - off
                t = st.read(self.path, "r", off, n)
                if t[:1] != "@" or len(t) != n:
                    raise ValueError("stale")
                ls = t.split("\n")
                if ls[0][1:].strip() == bid:
                    return [ln.strip() for ln in ls[1:] if ln.strip() and ln.strip()[0] != "#"]
                if _tag(ls[0][1:].strip()) != tag:
                    raise ValueError("stale")
            return None
        except Exception:
            pass
        self.at = None
        return None

    def ids(self, st):
        """Every block's name, in file order. Tools and tests only: it reads the whole file."""
        names = []
        self.at = self._scan(st, names) or None
        return names

    def forget(self):
        self.at = None


class FileCard:
    """Desktop stand-in for Picoware's Storage: reads the game's files from the repo (tools and
    tests). read(path, mode, index, count) like Storage.read; count 0 reads to the end."""
    def __init__(self, apps_dir=None):
        if apps_dir is None:                # the apps folder this module lies in
            import os
            apps_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.apps = apps_dir

    def read(self, path, mode="r", index=0, count=0):
        pre = "picoware/apps/games/"
        p = self.apps + "/" + path[len(pre):] if path.startswith(pre) else path
        with open(p) as f:
            f.seek(index)
            return f.read() if count == 0 else f.read(count)

    def exists(self, path):
        try:
            self.read(path, "r", 0, 1)
            return True
        except OSError:
            return False
