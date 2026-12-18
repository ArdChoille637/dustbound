#!/usr/bin/env python3
"""Simulator smoke run: plays every DbScene scenario headless in Picoware's desktop simulator.

    python3 tools/sim_smoke.py              # every scenario (a few minutes)
    python3 tools/sim_smoke.py box oom      # just these
    python3 tools/sim_smoke.py --show box   # also print each run's transcript

Each scenario starts the real game in a prepared state (tests/sim/DbScene.py) and presses the
keys below. It passes when the simulator printed no traceback or error, every text page it
expects appeared, and the black-box log on the simulated SD card holds the lines it expects.
The last frame of each run is saved as tests/sim/shots/<name>.png (not committed).
The simulator is far bigger than the PicoCalc (64-bit, 16 MiB heap), so this proves the flows
work, not that they fit in the device's memory.

Exit code: 0 = all passed, 1 = a scenario failed, 2 = the simulator wasn't found.
"""
import argparse
import os
import shutil
import subprocess
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
PICOWARE = os.environ.get("PICOWARE", os.path.expanduser("~/Claude/picoware"))
SIM = os.path.join(PICOWARE, "builds/MicroPython/desktop/micropython")
SD = os.path.join(PICOWARE, "simulator/sdcard/picoware")
GAME_SD = os.path.join(SD, "dustbound")
SHOTS = os.path.join(ROOT, "tests/sim/shots")
LINKS = {"DbScene.py": "tests/sim/DbScene.py", "Dustbound.py": "apps/Dustbound.py", "dbound": "apps/dbound"}
GAP = 25                    # input polls between key presses (lets animations finish)
# --app opens the game by walking Picoware's menus, which takes a varying number of polls, and a
# script's waits count from the simulator's start. Keys sent before the game is open land in the
# menus and shift every later key by one, so every script first waits as long as the simulator
# itself waits before --keys with --app (run.py: delayed_loops = 180).
LAUNCH = 180

# name: (keys, text that must appear in the output, text that must appear in log.txt)
# keys: wN = wait N polls; a key name (enter, down, right, back, ...) presses it; key*N repeats.
# Text pages print as "line 1 / line 2", wrapped at 24 characters the way the game shows them.
SCENARIOS = {
    "wild": ("w60 enter*10", ["A Glowrat bursts out of / the scrub!"], ["battle wild Glowrat Lv3 |"]),
    "trainer": ("w40 down right enter*2 down*2 enter enter*30", ["Drifter Sal: Hey! You / look like you got a",
                "[mode] talk", "Drifter Sal squares up!"], ["battle sal "]),
    "boss": ("w60 enter*40", ["Boss Vex squares up!"], ["battle vex "]),
    "bossend": ("w60 enter*160", ["Boss Vex: So what now,", "Boss Vex: Fine. The / Mojave's big.",
                "The end of the road, for / now. Keep catching!", "[mode] yesno", "Your progress was saved"],
                ["battle end win |", "ending |", "ending reached", "saved"]),
    "lose": ("w60 enter*40", ["You wake up on a cot"], ["battle end lose |", "map Clinic |"]),
    "shop": ("w40 enter*2", ["Clerk: Welcome!"], []),
    "party": ("w40 enter", ["[mode] party"], []),
    "oom": ("w60 enter*8", ["simulated MemoryError", "A Glowrat bursts out"],
            ["ERROR in draw battle (recovered): MemoryError: simulated |", "free "]),
    "box": ("w40 enter*2 right down enter*2 enter left enter*2 enter right down*2 enter down*2 enter*3 back",
            ["The storage terminal / flickers to life.", "Your party is full. / Store a critter first.",
             "Burrowl went into / the box.", "[mode] yesno",
             "Rattler scampers off / into the scrub.", "[mode] world"], ["map Clinic |"]),
    "catch7": ("w60 enter*2 down enter*2 enter*8", ["Snared! Glowrat is / yours!",
               "Your party is full, so / Glowrat went to the box.",
               "Use the terminal in / Doc's clinic to see it."], ["battle end caught |"]),
    "notes": ("w40 enter*8 down*2 enter enter tab down*3 enter enter", ["Hot skin and confused? / That's heatstroke.",
              "Added to your Field / Notes: Heatstroke.", "[mode] notes"], []),
    "sell": ("w40 enter*2 down enter enter enter", ["[mode] shopmenu", "Sold Snare x1 / for 50 caps.", "[mode] sell"], []),
    "doc": ("w40 enter*14", ["Snakebite? Keep still, / stay calm, get help.", "Added to your Field / Notes: Snakebite.",
            "Antidote's for critters. / A bitten person needs a", "You received Gilla!"], []),
    "talk": ("w40 enter*4 down*2 enter enter", ["Wren: My Yipper pup got / stung by a Scorpling.", "[mode] talk",
             "Wren: ...Fine. Go on, / then."], []),
    "ngplus": ("w40 down enter enter*4 down*3 right*5 enter enter*7",
               ["The Mojave, again. The / road looks the same, but", "[mode] talk",
                "Stranger: You handed Vex / a broom instead of a"], ["new game+ 1"]),
    "continue": ("w40 enter*4", ["Your last save was / damaged, so the one",
                 "Welcome back. You're in / Route 1."],
                 ["ERROR in load picoware/dustbound/save.json: ValueError: not a save file", "loaded save.bak"]),
}
# Output lines with "Error" in them that a scenario causes on purpose
NOISE = {"oom": ("simulated MemoryError",),
         "continue": ("Error deserializing file picoware/dustbound/save.json",)}


def script(spec):
    """'w60 enter*3 down' -> simulator script text and the number of polls it needs. The waits in
    a spec count from when the game has started (after LAUNCH)."""
    lines, polls = ["wait %d" % LAUNCH], LAUNCH
    for tok in spec.split():
        name, _, n = tok.partition("*")
        for _ in range(int(n or 1)):
            if name[0] == "w" and name[1:].isdigit():
                lines.append("wait " + name[1:])
                polls += int(name[1:])
            else:
                lines += ["keys " + name, "wait %d" % GAP]
                polls += 1 + GAP
    return "\n".join(lines) + "\n", polls


def link_game():
    """Point the simulator's SD card at this checkout's game. A link left by another checkout (a
    worktree, another clone) is repointed, so the run never tests someone else's code; the old
    targets are returned for unlink_game to put back. A real file or folder in the way is never
    touched: that's an error."""
    apps = os.path.join(SD, "apps")
    old = {}
    for name, rel in LINKS.items():
        p, want = os.path.join(apps, name), os.path.join(ROOT, rel)
        if os.path.islink(p):
            if os.path.realpath(p) == os.path.realpath(want):
                continue
            old[p] = os.readlink(p)
            os.remove(p)
            print("simulator link %s: was %s, now this checkout (put back after the run)" % (name, old[p]))
        elif os.path.lexists(p):
            unlink_game(old)
            raise SystemExit("%s is a real file or folder, not a link: move it away first" % p)
        os.symlink(want, p)
    return old


def unlink_game(old):
    """Put back the links link_game repointed."""
    for p, target in old.items():
        if os.path.islink(p):
            os.remove(p)
        os.symlink(target, p)


def run(name, show=False, keys=None):
    spec, want_out, want_log = SCENARIOS[name]
    if keys:                            # --keys: other presses (for a screenshot); no checks
        spec, want_out, want_log = keys, [], []
    keys = spec
    os.makedirs(GAME_SD, exist_ok=True)
    with open(os.path.join(GAME_SD, "scenario.txt"), "w") as f:
        f.write(name)
    log = os.path.join(GAME_SD, "log.txt")
    if os.path.exists(log):
        os.remove(log)
    text, polls = script(keys)
    os.makedirs(SHOTS, exist_ok=True)
    spath = os.path.join(SHOTS, name + ".txt")
    with open(spath, "w") as f:
        f.write(text)
    bmp = os.path.join(SHOTS, name + ".bmp")
    cmd = [SIM, "simulator/run.py", "--headless", "--board", "picocalc-pico2w", "--app", "DbScene",
           "--audio", "silent", "--network", "offline", "--script", spath,
           "--frames", str(polls + 20), "--screenshot", bmp]
    try:
        p = subprocess.run(cmd, cwd=PICOWARE, capture_output=True, text=True, timeout=900)
        out = p.stdout + p.stderr
    except subprocess.TimeoutExpired as e:
        out = (e.stdout or "") + "\n(timed out)"
    os.remove(spath)
    if show:
        print("\n".join(ln for ln in out.splitlines() if ln.startswith(("[page]", "[mode]", "[DbScene]"))))
    problems = []
    for ln in out.splitlines():
        if ("Traceback" in ln or "Error" in ln or "timed out" in ln) and \
                not any(s in ln for s in NOISE.get(name, ())):
            problems.append("output: " + ln.strip())
    for s in want_out:
        if s not in out:
            problems.append("never showed: " + s)
    logtext = open(log).read() if os.path.exists(log) else ""
    for s in want_log:
        if s not in logtext:
            problems.append("log.txt lacks: " + s)
    if os.path.exists(bmp) and shutil.which("sips"):
        subprocess.run(["sips", "-s", "format", "png", bmp, "--out", bmp[:-4] + ".png"], capture_output=True)
        os.remove(bmp)
    return problems, logtext


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("names", nargs="*", help="scenarios to run (default: all)")
    ap.add_argument("--show", action="store_true", help="print each run's text pages and the log")
    ap.add_argument("--keys", help="press these keys instead (e.g. 'w40 enter*2 right') and skip "
                                   "the checks: for a screenshot of a screen mid-scenario")
    a = ap.parse_args()
    if not os.path.exists(SIM):
        print("Picoware's desktop simulator isn't built at", SIM, "(set PICOWARE=...)")
        return 2
    names = a.names or list(SCENARIOS)
    unknown = [n for n in names if n not in SCENARIOS]
    if unknown:
        print("unknown scenario(s):", ", ".join(unknown), "- known:", ", ".join(SCENARIOS))
        return 2
    old = link_game()
    failed = 0
    try:
        for name in names:              # one at a time: they share the simulated SD card
            problems, logtext = run(name, a.show, a.keys)
            if a.show and logtext:
                print(logtext.rstrip())
            print("%-9s %s" % (name, "ok" if not problems else "FAILED"))
            for s in problems:
                print("          " + s)
            failed += bool(problems)
    finally:
        unlink_game(old)
    print("simulator smoke: %d of %d scenarios passed" % (len(names) - failed, len(names)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
