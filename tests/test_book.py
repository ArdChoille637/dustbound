"""The text books on the card (book.py): the packed index, names that share a tag, stale reads."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "stubs"))
import harness                      # noqa: F401  (puts apps/ and the Picoware stubs on the path)
from dbound import book
from dbound.book import Book, FileCard


class Card:
    def __init__(self, text):
        self.text, self.reads = text, []

    def read(self, path, mode="r", index=0, count=0):
        self.reads.append(count)
        return self.text[index:index + count] if count else self.text[index:]


def test_every_block_comes_back_wherever_the_chunks_fall():
    want = [("b%d" % i, ["line %d" % j * 7 for j in range(i % 9)]) for i in range(60)]
    text = "# a comment\n\n" + "\n".join("@%s\n%s" % (k, "\n".join(v)) for k, v in want)
    old = book.CHUNK
    try:
        for size in (7, 64, 1024, len(text), len(text) + 1):
            for t in (text, text + "\n"):
                book.CHUNK = size
                b, c = Book("x"), Card(t)
                assert b.ids(c) == [k for k, _ in want]
                for k, v in want:
                    assert b.block(c, k) == v, (size, k)
                assert b.block(c, "nobody") is None and b.at is not None    # missing is not unreadable
    finally:
        book.CHUNK = old


def test_the_index_costs_three_bytes_a_block():
    b = Book("talk.txt")
    n = len(b.ids(FileCard()))
    assert n > 25 and type(b.at) is bytearray and len(b.at) == (n + 1) * 3


def test_two_names_with_one_tag_are_told_apart():
    assert book._tag("Ab") == book._tag("BC")               # 65*31+98 == 66*31+67
    b, c = Book("x"), Card("@Ab\none\n@BC\ntwo\n")
    assert b.block(c, "BC") == ["two"] and b.block(c, "Ab") == ["one"]
    c = Card("@Ab\none\n")
    b.forget()
    assert b.block(c, "BC") is None and b.at is not None


def test_no_block_of_the_game_is_too_long_for_the_index():
    for name in ("maps.txt", "talk.txt", "portraits.txt", "dex.txt"):
        b = Book(name)
        for k in b.ids(FileCard()):
            assert b.block(FileCard(), k) is not None and b.at is not None, (name, k)
        assert max(b.at[i + 1] << 8 | b.at[i + 2] for i in range(3, len(b.at), 3)) < 4800, name    # (it is read in one piece)


def test_a_file_that_changed_or_a_short_read_drops_the_index():
    b, c = Book("x"), Card("@a\none\n@b\ntwo\n")
    assert b.block(c, "b") == ["two"]
    c.text = "@a\none and more\n@b\ntwo\n"
    assert b.block(c, "b") is None and b.at is None
    assert b.block(c, "b") == ["two"]
    c.text = c.text[:-3]
    assert b.block(c, "b") is None and b.at is None


class Ready(Card):
    """A card with index.txt beside the book x."""
    def __init__(self, text, index=None):
        super().__init__(text)
        self.index = "other.txt 000001\nx %s\n" % bytes(Book("x")._scan(Card(text))).hex() if index is None else index

    def read(self, path, mode="r", index=0, count=0):
        if path.endswith("index.txt"):
            return self.index
        return super().read(path, mode, index, count)


def test_the_index_on_the_card_saves_reading_the_whole_book():
    text = "# words\n" + "".join("@b%d\n%s\n" % (i, "line " * (i % 50)) for i in range(900))
    b, c = Book("x"), Ready(text)
    assert b.block(c, "b899") == [("line " * 49).strip()] and len(c.reads) < 12, len(c.reads)
    for i in range(0, 900, 37):
        assert b.block(c, "b%d" % i) == ([("line " * (i % 50)).strip()] if i % 50 else [])
    assert b.block(c, "nobody") is None and b.at is not None


def test_an_index_that_does_not_fit_the_book_is_not_used():
    text = "@a\none\n@b\ntwo\n"
    good = Ready(text).index
    for bad in ("", "x", "x \n", "x zz\n", "x 00\n", good[:-4], "xx" + good):
        b = Book("x")
        assert b.block(Ready(text, bad), "b") == ["two"], bad
    for new in (text + "@c\nthree\n", "@b\ntwo\n"):           # somebody wrote more, or less
        assert Book("x").block(Ready(new, good), "b") == ["two"], new
    b, c = Book("x"), Ready("@abc\n1\n@b\n22\n", good)        # as long as before, but not the same
    got = [b.block(c, "b") for _ in range(3)]
    assert got[-1] == ["22"], got


def test_the_games_index_is_up_to_date_and_the_game_starts_with_few_reads():
    sys.path.insert(0, os.path.join(HERE, "..", "tools"))
    import make_index
    assert make_index.main(["--check"]) == 0
    for name in make_index.BOOKS:
        b, n = Book(name), [0]

        class Count(FileCard):
            def read(self, *a):
                n[0] += 1
                return super().read(*a)
        b.block(Count(), "")
        assert b.at is not None and n[0] < 8, (name, n)


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); n += 1
    print(n, "book tests passed")
