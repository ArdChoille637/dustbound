import os, sys
HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "apps"))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
from dbound import data, notes, world
from dbound.book import FileCard
from dbound.world import World

world.mount(FileCard())         # the maps come from apps/dbound/maps.txt
MAPS = world.all_maps()
from dbound.mon import Mon
from note_sources import SOURCES

TXT = os.path.join(HERE, "..", "apps", "dbound", "notes.txt")


class Card:
    """Picoware Storage.read(path, mode, index, count) over the real notes.txt (count 0 = all)."""
    def __init__(self, text=None):
        self.text = open(TXT).read() if text is None else text
        self.reads = 0
        self.counts = []

    def read(self, p, mode="r", index=0, count=0):
        assert p == notes.STORE
        self.reads += 1
        self.counts.append(count)
        return self.text[index:] if count == 0 else self.text[index:index + count]


def raw():
    return open(TXT, "rb").read()


def test_file_is_plain_ascii_lines():
    b = raw()
    assert b.decode("ascii") and b"\r" not in b and b.endswith(b"\n")
    ids = [ln.split("|")[0] for ln in b.decode().splitlines()]
    assert len(ids) == len(set(ids)), "duplicate note id in notes.txt"
    assert set(ids) == {n[0] for n in data.NOTES}, "notes.txt and data.NOTES list different notes"


def test_every_note_has_a_checked_source_and_fits_the_box():
    for nid, title, src, where in data.NOTES:
        assert src in SOURCES, "%s: source %r is not in tools/note_sources.py" % (nid, src)
        assert SOURCES[src][1] and all(u.startswith("https://") for u in SOURCES[src][1]), src
        assert len(title) <= 16, (nid, title)            # the NOTES list column
        ls = notes.lines(Card(), nid)
        assert 1 <= len(ls) <= 6, (nid, ls)               # 1 to 3 pages of 2 lines
        for ln in ls:
            assert 0 < len(ln) <= 24, "%s: line over 24 characters: %r" % (nid, ln)


def test_index_is_read_in_small_chunks_and_matches_the_file():
    notes.forget()
    c = Card()
    for ln in raw().decode().splitlines():
        nid = ln.split("|")[0]
        assert notes.lines(c, nid) == ln.split("|")[1:]
    assert c.reads > 1 and all(0 < k <= notes.CHUNK for k in c.counts)   # never the whole file
    assert notes.lines(c, "nope") is notes.SMUDGED        # an unknown id is smudged, not a crash
    notes.forget()


def test_unreadable_card_gives_a_fallback_not_a_crash():
    notes.forget()
    assert notes.lines(Card(text=""), "heat") is notes.SMUDGED
    c = Card()
    assert notes.lines(c, "heat")[0] == "Hot skin and confused?"   # index built
    c.text = ""                                           # Picoware's read() returns "" on an error
    assert notes.lines(c, "water") is notes.SMUDGED
    c.text = open(TXT).read()                             # the card is back: it reads again
    assert notes.lines(c, "water")[0].startswith("Out here")
    from dbound.ui import pages
    assert pages(notes.SMUDGED)                           # the NOTES screen always has a page
    notes.forget()


def test_every_note_can_be_found_in_the_world():
    """Each note is handed out somewhere: a sign, a hidden spot, a pickup, a person or Doc."""
    placed = set(data.DOC_NOTES) | {"snakebite"}
    for m in MAPS.values():
        placed |= set(m.get("notes", {}).values())
        placed |= {it[5:] for it in m["items"].values() if it.startswith("note:")}
        placed |= {n["note"] for n in m["npcs"] if "note" in n}
    for path in ("talk.txt", "ending.txt"):                # people who hand one out in a tree
        for ln in open(os.path.join(HERE, "..", "apps", "dbound", path)):
            placed |= {t[5:] for t in ln.split() if t.startswith("note.")}
    assert placed == {n[0] for n in data.NOTES}, placed ^ {n[0] for n in data.NOTES}


def test_old_timer_sign_and_hidden_note():
    w = World(seed=3)
    w.give_starter("Gilla")
    w.load_map("Dry Wells", 4, 9, "left")                # the old-timer is at (3, 9)
    assert data.TILES[w.tile(4, 9)][1]                     # standing on something walkable
    ev = w.interact()
    assert ev[0][:2] == ("tree", "oldtimer")               # his tree hands out the heat note
    from dbound import talk
    from dbound.book import Book, FileCard
    tk = talk.load(Book("talk.txt"), FileCard(os.path.join(HERE, "..", "apps")), "oldtimer", w)
    out = [tk.step() for _ in range(4)]
    assert ("fx", "note.heat") in out, out
    w.load_map("Route 1", 8, 22, "up")                    # the sign at (8, 21)
    assert data.TILES[w.tile(8, 22)][1]
    ev = w.interact()
    assert ev[0][0] == "text" and ("note", "water") in ev
    (x, y), nid = next(iter(MAPS["Route 1"]["notes"].items()))
    if nid == "water":
        (x, y), nid = list(MAPS["Route 1"]["notes"].items())[1]
    w.load_map("Route 1", x, y + 1, "up")
    assert data.TILES[w.tile(x, y + 1)][1]
    ev = w.interact()
    assert ("note", nid) in ev


def test_found_note_is_a_flag_and_survives_a_save():
    w = World(seed=3)
    w.give_starter("Gilla")
    assert w.find_note("heat") and not w.find_note("heat")    # only the first time counts
    w2 = World.from_dict(w.to_dict())
    assert w2.has_note("heat") and not w2.has_note("lost")


def test_note_pickup_goes_to_notes_not_the_bag():
    (x, y), it = next((k, v) for k, v in MAPS["Cactus Flats"]["items"].items() if v.startswith("note:"))
    w = World(seed=3)
    w.give_starter("Gilla")
    w.load_map("Cactus Flats", x, y + 1, "up")
    ev = w.interact()
    assert ("note", it[5:]) in ev and it not in w.bag
    assert w.item_at(x, y) is None                        # picked up: gone from the map


def test_doc_hands_out_one_note_per_visit():
    w = World(seed=3)
    w.give_starter("Gilla")
    seq = []
    while len(seq) < 10:
        nid = w.doc_note()
        if nid is None:
            break
        seq.append(nid)
        w.find_note(nid)
    assert seq == list(data.DOC_NOTES)                    # in order, then nothing more
    w2 = World(seed=3)
    w2.give_starter("Gilla")
    w2.see("Rattler")
    assert w2.doc_note() == "snakebite"                   # after a Rattler fight, that comes first


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); n += 1
    print(n, "notes tests passed")
