# Stand-in for MicroPython's utime (host tests only): a clock the test moves by hand. Like the real
# one, ticks_ms() starts over at 2 ** 30 (after 12 days), and only ticks_diff() knows how to subtract.
NOW = [1000]


def ticks_ms():
    return NOW[0] & 0x3FFFFFFF


def ticks_diff(a, b):
    return ((a - b + 0x20000000) & 0x3FFFFFFF) - 0x20000000
