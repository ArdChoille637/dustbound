# dbound/savefile.py - saving and loading on the SD card, with a backup (pure Python: the host
# tests run it against a fake card). There are three save slots: save.json, save2.json, save3.json.
# A save first keeps the slot's previous save as save.bak if that file is whole, then writes the
# slot and checks its size, so at every moment one complete save of it is on the card even if the
# power dies mid-write. Loading tries the slot, then save.bak. The slots share that one backup: a
# save in slot 2 or 3 says so ("slot": 1 or 2), and settle() gives a damaged slot its backup back
# before another slot needs the file. The folder is only safe for seven files (docs/HARDWARE.md):
# these four, options.json and log.txt make six. Overwriting a file reuses its own place there.
from json import dumps
from dbound.data import ALIASES
from dbound.world import World

DIR = "picoware/dustbound"
SAVE = DIR + "/save.json"
SAVES = (SAVE, DIR + "/save2.json", DIR + "/save3.json")
BAK = DIR + "/save.bak"


def whole(s):
    return s[:1] == "{" and s[-1:] == "}"


def write(st, d, slot=0):
    """Picoware Storage st, save dict d -> True when the slot holds all of it."""
    path = SAVES[slot]
    if slot:                            # (slot 1 has no mark, like every save from before v2.3)
        d["slot"] = slot
    if not st.exists(DIR):
        st.mkdir(DIR)
    s = dumps(d)
    if st.exists(path):
        n = st.size(path)
        old = st.read(path)
        if whole(old) and not (st.write(BAK, old) and st.size(BAK) == n):
            return False                # the backup didn't land: the slot still holds the good one
        old = None
    return bool(st.write(path, s)) and st.size(path) == len(s.encode())     # size() is in bytes


def owner(st):
    """The slot save.bak belongs to, or None without a backup."""
    if not st.exists(BAK):
        return None
    t = st.read(BAK)
    return 1 if '"slot": 1' in t else 2 if '"slot": 2' in t else 0


def info(d):
    """What the list of saves shows of save dict d: (map, critter, level, seconds, New Game+ number,
    reached the ending?). A save from before v1.3 (format 2) has no "end" flag: beating the last boss
    was the ending then, as world.migrate knows. In a newer one her "beat:" flag alone says nothing."""
    f, p = d["flags"], (d["party"] or [{"s": "", "l": 0}])[0]
    return (ALIASES.get(d["map"], d["map"]), ALIASES.get(p["s"], p["s"]), p["l"], int(d.get("t", 0)),
            int(d.get("ng", 0)), "end" in f or (d["v"] == 2 and "beat:volta" in f))


def peek(st, slot=0):
    """-> info() of the save in a slot, None when it is empty, () when nothing in it can be read."""
    out = None
    for path in (SAVES[slot], BAK):
        try:
            if st.exists(path) and (path != BAK or owner(st) == slot):
                out = ()
                return info(st.deserialize(path))
        except Exception:
            pass
    return out


def settle(st, slot):
    """Before play in `slot` starts to use save.bak: if the backup is all that is left of another
    slot (its own file is damaged), put it back there."""
    n = owner(st)
    if n is not None and n != slot and not whole(st.read(SAVES[n]) if st.exists(SAVES[n]) else ""):
        t = st.read(BAK)
        if whole(t):
            st.write(SAVES[n], t)


def copy(st, slot, to):
    """Copy a slot into an empty one -> True when it is all there."""
    d = st.deserialize(SAVES[slot]) if st.exists(SAVES[slot]) else None
    if not d and owner(st) == slot:
        d = st.deserialize(BAK)
    if not d:
        return False
    d.pop("slot", None)
    return write(st, d, to)


def erase(st, slot):
    """Empty a slot, its backup too -> True when it is gone."""
    if owner(st) == slot:
        st.remove(BAK)
    if st.exists(SAVES[slot]):
        st.remove(SAVES[slot])
    return peek(st, slot) is None


def read(st, log=None, slot=0):
    """-> (World, True if it came from the backup), or (None, False). log(where, error) is
    told about each file that could not be loaded."""
    for path in (SAVES[slot], BAK):
        try:
            if not st.exists(path) or (path == BAK and owner(st) != slot):
                continue
            d = st.deserialize(path)         # {} when the file isn't valid JSON
            if not d:
                raise ValueError("not a save file")
            w = World.from_dict(d)
            if w.moved and log:
                log("load " + path, ValueError("position %s not on the map: moved to the clinic" % w.moved))
            return w, path == BAK
        except Exception as e:
            if log:
                log("load " + path, e)
    return None, False
