# Stand-in for MicroPython's utime (host tests only): a clock the test moves by hand.
NOW = [1000]


def ticks_ms():
    return NOW[0]


def ticks_diff(a, b):
    return a - b
