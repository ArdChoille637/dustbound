#!/usr/bin/env python3
"""Generate Dustbound's original chiptune music + sound effects as WAVs (Mac-side).

Format matches what ships and works on the PicoCalc today (Pico Bomber): 8-bit unsigned PCM,
mono, 11025 Hz. Picoware streams WAVs from SD non-blocking and mixes effects over music, so
music loops are re-triggered by duration (written to apps/dbound/sndinfo.py).

    python3 tools/make_audio.py
"""
import math
import os
import random
import struct

RATE = 11025
# Picoware adds an effect to the music and clips the sum before the volume is applied, so the two
# share the 127 steps of an 8-bit sample: the loudest music plus the loudest effect must fit.
MUSIC_PEAK = 56
FX_PEAK = 70
# The speaker amps cut everything below about 226 Hz (docs/HARDWARE.md), so the bass lines, written
# in octaves 2-3, are played one octave higher.
BASS_UP = 1
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
OUT = os.path.join(ROOT, "apps", "dbound", "wav")

NAMES = {"C": 0, "C#": 1, "D": 2, "D#": 3, "E": 4, "F": 5, "F#": 6, "G": 7, "G#": 8, "A": 9, "A#": 10, "B": 11}


def freq(n):
    if n == "r":
        return 0.0
    name, octave = n[:-1], int(n[-1])
    semis = NAMES[name] + (octave + 1) * 12 - 69
    return 440.0 * 2 ** (semis / 12)


BEATS = {"w": 4, "h": 2, "q": 1, "e": 0.5, "s": 0.25, "dq": 1.5, "de": 0.75}


def parse(seq):
    out = []
    for tok in seq.split():
        n, d = tok.split("/")
        out.append((freq(n), BEATS[d]))
    return out


def square(f, n, duty, vol, t0=0):
    if f <= 0:
        return [0.0] * n
    period = RATE / f
    res = []
    for i in range(n):
        ph = ((t0 + i) % period) / period
        env = 1.0 if i < n - 60 else max(0.0, (n - i) / 60)       # tiny release, no clicks
        res.append(vol * env * (1 if ph < duty else -1))
    return res


def tri(f, n, vol, t0=0):
    if f <= 0:
        return [0.0] * n
    period = RATE / f
    res = []
    for i in range(n):
        ph = ((t0 + i) % period) / period
        env = 1.0 if i < n - 60 else max(0.0, (n - i) / 60)
        res.append(vol * env * (4 * abs(ph - 0.5) - 1))
    return res


def voice(seq, bpm, kind, vol, duty=0.25, up=0):
    spb = RATE * 60 / bpm
    buf, t = [], 0
    for f, beats in parse(seq):
        f *= 2 ** up
        n = int(spb * beats)
        part = square(f, int(n * 0.9), duty, vol, t) if kind == "sq" else tri(f, int(n * 0.95), vol, t)
        buf += part + [0.0] * (n - len(part))
        t += n
    return buf


def hats(bars, bpm, vol, every=0.5):
    spb = RATE * 60 / bpm
    total = int(spb * 4 * bars)
    buf = [0.0] * total
    rnd = random.Random(7)
    step = int(spb * every)
    for start in range(0, total, step):
        for i in range(min(220, total - start)):
            buf[start + i] += vol * (rnd.random() * 2 - 1) * (1 - i / 220)
    return buf


def mix(*voices):
    n = max(len(v) for v in voices)
    out = [0.0] * n
    for v in voices:
        for i, s in enumerate(v):
            out[i] += s
    return out


def peak(data):
    """How far an 8-bit sample block swings from the middle (128)."""
    return max(abs(b - 128) for b in data)


def write_all(sounds, limit):
    """Write a group of sounds; one that would peak above limit is turned down to it, the others
    keep their level. -> {name: length in ms}"""
    return {k: write(k, v, min(120, limit / max(abs(s) for s in v))) for k, v in sounds.items()}


def write(name, samples, gain=120):
    os.makedirs(OUT, exist_ok=True)
    data = bytes(128 + int(gain * s) for s in samples)
    assert peak(data) <= 127, name
    path = os.path.join(OUT, name + ".wav")
    with open(path, "wb") as f:
        f.write(b"RIFF" + struct.pack("<I", 36 + len(data)) + b"WAVE")
        f.write(b"fmt " + struct.pack("<IHHIIHH", 16, 1, 1, RATE, RATE, 1, 8))
        f.write(b"data" + struct.pack("<I", len(data)) + data)
    return len(samples) * 1000 // RATE


# ------------------------------------------------------------------ music (original compositions)
TOWN_LEAD = ("E4/q G4/q C5/h D5/q C5/q A4/h G4/q A4/q C5/q E5/q D5/w "
             "E5/q D5/q C5/h A4/q C5/q G4/h F4/q A4/q G4/q E4/q C4/w")
TOWN_BASS = ("C3/h G2/h F2/h C3/h A2/h E2/h G2/h G2/h "
             "C3/h E3/h F2/h C3/h F2/h G2/h C3/w")
ROUTE_LEAD = ("G4/e B4/e D5/q D5/e E5/e D5/q B4/e G4/e A4/q B4/h "
              "C5/e B4/e A4/q G4/e A4/e B4/q A4/h D4/h "
              "G4/e B4/e D5/q G5/q F#5/e E5/e D5/q B4/q C5/h "
              "E5/e D5/e C5/q B4/e A4/e G4/q G4/w")


def walking_bass(roots):
    out = []
    for r in roots:
        f = r[:-1]
        o = int(r[-1])
        fifth = {"G": "D", "C": "G", "D": "A", "E": "B", "A": "E", "F": "C", "B": "F#"}[f]
        fo = o + (1 if fifth in ("C", "D") and f in ("G", "A", "B", "F", "E") else 0)
        out.append("%s/q %s%d/q %s/q %s%d/q" % (r, fifth, fo, r, fifth, fo))
    return " ".join(out)


ROUTE_BASS = walking_bass(["G2", "E2", "C3", "D3", "G2", "G2", "C3", "G2"])
BATTLE_LEAD = ("A4/e A4/e C5/e A4/e E5/q D5/q C5/e B4/e A4/e G4/e A4/h "
               "A4/e A4/e C5/e A4/e F5/q E5/q D5/e C5/e B4/e C5/e B4/h "
               "E5/e E5/e D5/e C5/e D5/q B4/q C5/e B4/e A4/e B4/e G4/h "
               "A4/e C5/e E5/e A5/e G5/q E5/q A5/h A4/h")


def pump(roots):
    out = []
    for r in roots:
        hi = r[:-1] + str(int(r[-1]) + 1)
        out.append(" ".join(["%s/e %s/e" % (r, hi)] * 4))
    return " ".join(out)


BATTLE_BASS = pump(["A2", "A2", "F2", "G2", "A2", "E2", "F2", "A2"])
VICTORY = "C5/e E5/e G5/e C6/q r/e G5/e C6/h"
HEAL = "C5/e E5/e G5/e E5/e C6/q"


def tracks():
    return write_all({
        "town": mix(voice(TOWN_LEAD, 96, "sq", 0.32), voice(TOWN_BASS, 96, "tri", 0.45, up=BASS_UP)),
        "route": mix(voice(ROUTE_LEAD, 132, "sq", 0.30, 0.125), voice(ROUTE_BASS, 132, "tri", 0.45, up=BASS_UP)),
        "battle": mix(voice(BATTLE_LEAD, 160, "sq", 0.28),
                      voice(BATTLE_BASS, 160, "sq", 0.18, 0.5, up=BASS_UP), hats(8, 160, 0.10)),
        "victory": voice(VICTORY, 140, "sq", 0.35),
        "heal": voice(HEAL, 150, "sq", 0.35),
    }, MUSIC_PEAK)


# ------------------------------------------------------------------ sound effects
def sweep(f0, f1, ms, duty=0.5, vol=0.5):
    n = RATE * ms // 1000
    out, ph = [], 0.0
    for i in range(n):
        f = f0 + (f1 - f0) * i / n
        ph = (ph + f / RATE) % 1.0
        out.append(vol * (1 - i / n) * (1 if ph < duty else -1))
    return out


def noise(ms, vol=0.6, seed=1):
    r = random.Random(seed)
    n = RATE * ms // 1000
    return [vol * (r.random() * 2 - 1) * (1 - i / n) for i in range(n)]


def notes(seq, bpm=200, vol=0.4):
    return voice(seq, bpm, "sq", vol)


def effects():
    fx = {
        "blip": sweep(1800, 1800, 30, 0.5, 0.3),
        "bump": sweep(120, 80, 60, 0.5, 0.5),
        "hit": mix(noise(80, 0.6), sweep(300, 90, 80, 0.5, 0.3)),
        "super": mix(noise(140, 0.7, 2), sweep(220, 60, 140, 0.5, 0.45)),
        "weak": sweep(500, 300, 50, 0.5, 0.3),
        "crit": noise(60, 0.7, 3) + [0.0] * 300 + noise(90, 0.7, 4),
        "miss": sweep(900, 250, 110, 0.5, 0.3),
        "faint": sweep(700, 90, 420, 0.5, 0.4),
        "throw": sweep(250, 1200, 160, 0.5, 0.35),
        "catch": sweep(900, 900, 40, 0.5, 0.35) + [0.0] * 1500 + sweep(900, 900, 40, 0.5, 0.35)
        + [0.0] * 1500 + notes("C6/e G6/q", 220, 0.35),
        "levelup": notes("C5/s E5/s G5/s C6/e G5/s C6/q", 180, 0.35),
        "item": notes("G5/s C6/e", 200, 0.35),
        "run": sweep(400, 1600, 200, 0.5, 0.3),
        "door": notes("E5/s C5/s", 220, 0.3),
        "encounter": sweep(1500, 200, 250, 0.5, 0.35) + sweep(1500, 200, 250, 0.5, 0.35)
        + sweep(1200, 150, 300, 0.5, 0.35),
        "poison": sweep(300, 200, 70, 0.5, 0.3),
        "spot": notes("E6/s r/s E6/s B6/e", 240, 0.35),
    }
    write_all(fx, FX_PEAK)
    return sorted(fx)


def loudest(names):
    return max(peak(open(os.path.join(OUT, n + ".wav"), "rb").read()[44:]) for n in names)


if __name__ == "__main__":
    info = tracks()
    fx = effects()
    assert loudest(info) + loudest(fx) <= 127, "music plus an effect would clip"
    with open(os.path.join(ROOT, "apps", "dbound", "sndinfo.py"), "w") as f:
        f.write("# Generated by tools/make_audio.py - music lengths (ms) for loop re-triggering.\n")
        f.write("MUSIC_MS = %r\n" % info)
        f.write("LOOPING = ('town', 'route', 'battle')\n")
        f.write("EFFECTS = %r\n" % (tuple(fx),))
    total = sum(os.path.getsize(os.path.join(OUT, n)) for n in os.listdir(OUT))
    print("music:", info)
    print("effects:", len(fx), " total %d KB in %s" % (total // 1024, OUT))
