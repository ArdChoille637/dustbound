# dbound/book.py - text kept on the SD card and read one block at a time, so writing costs almost
# no heap: the game keeps only where each block starts. A book is a plain ASCII file of blocks,
# each opened by a line "@<id>" and running to the next "@" line. Lines starting with "#" are
# comments and blank lines are skipped. Used for dialogue trees (talk.txt), the ending
# (ending.txt), pixel portraits and sprites (portraits.txt) and the maps (maps.txt, world.py).
# notes.txt keeps its older one-line format (notes.py).
CHUNK = 256
ROOT = "picoware/apps/games/dbound/"            # storage path (no leading slash), beside the code


class Book:
    def __init__(self, name):
        self.path = ROOT + name
        self.at = None                      # id -> (offset, length), built on first use

    def _scan(self, st):
        """Read the file in small chunks and note where each block starts and ends (ASCII only,
        so a byte offset is a character offset)."""
        at, pos, carry, start = {}, 0, "", 0
        cur, cur_at = None, 0
        while True:
            s = st.read(self.path, "r", pos, CHUNK)
            if not s:
                break
            pos += len(s)
            carry += s
            while "\n" in carry:
                ln, carry = carry.split("\n", 1)
                if ln[:1] == "@":
                    if cur is not None:
                        at[cur] = (cur_at, start - cur_at)
                    cur, cur_at = ln[1:].strip(), start
                start += len(ln) + 1
            if len(s) < CHUNK:
                break
        if carry[:1] == "@":
            if cur is not None:
                at[cur] = (cur_at, start - cur_at)
            cur, cur_at = carry[1:].strip(), start
        start += len(carry)
        if cur is not None:
            at[cur] = (cur_at, start - cur_at)
        return at

    def block(self, st, bid):
        """The block's lines without its "@" line, comments or blank lines, or None when the
        block doesn't exist or the card can't be read. Picoware's Storage.read returns "" instead
        of raising on a read error, so a short or stale read counts as a failure and the index is
        dropped, to be scanned again next time."""
        try:
            if not self.at:
                self.at = self._scan(st) or None
            if bid not in self.at:
                return None
            off, n = self.at[bid]
            t = st.read(self.path, "r", off, n)
            ls = t.split("\n")
            if ls[0][1:].strip() == bid:
                return [ln.strip() for ln in ls[1:] if ln.strip() and ln.strip()[0] != "#"]
        except Exception:
            pass
        self.at = None
        return None

    def ids(self, st):
        if not self.at:
            self.at = self._scan(st) or None
        return list(self.at or ())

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
