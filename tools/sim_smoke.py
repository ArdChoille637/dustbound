#!/usr/bin/env python3
"""Simulator smoke run: plays every scenario headless in Picoware's desktop simulator.

    python3 tools/sim_smoke.py              # every scenario (a few minutes)
    python3 tools/sim_smoke.py box oom      # just these
    python3 tools/sim_smoke.py --show box   # also print each run's transcript

Each scenario starts the real game in a prepared state (tests/sim/DbScene.py) and presses the
keys below. It passes when the simulator printed no traceback or error, every text page it
expects appeared, and the black-box log on the simulated SD card holds the lines it expects.
The game is opened the way a player opens it: it lies in picoware/apps/games on the card and
the simulator picks it from Picoware's Games menu. "launch" opens the real entry
(apps/Dustbound.py) that way, the others the test entry.
The last frame of each run is saved as tests/sim/shots/<name>.png (not committed).
The simulator is far bigger than the PicoCalc (64-bit, 16 MiB heap), so this proves the flows
work, not that they fit in the device's memory.

Every run builds its own simulated SD card in a temporary folder and removes it at the end. The
card's three game entries are links to the checkout this script lives in, so a run always tests
its own checkout's code (a worktree included), and runs side by side do not touch each other.
Nothing is written into the Picoware checkout. PICOWARE=<dir> names one other than
~/Claude/picoware.

Exit code: 0 = all passed, 1 = a scenario failed, 2 = the simulator wasn't found.
"""
import argparse
import contextlib
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
PICOWARE = os.environ.get("PICOWARE", os.path.expanduser("~/Claude/picoware"))
SIM = os.path.join(PICOWARE, "builds/MicroPython/desktop/micropython")
SHOTS = os.path.join(ROOT, "tests/sim/shots")
LINKS = {"DbScene.py": "tests/sim/DbScene.py", "Dustbound.py": "apps/Dustbound.py", "dbound": "apps/dbound"}
APPS = "picoware/apps"      # Picoware looks for a module here first...
GAMES = APPS + "/games"     # ...and then here, where the game lies (the Games menu lists this folder)
GAP = 25                    # input polls between key presses (lets animations finish)
# --game opens the game by walking Picoware's menus, which takes a varying number of polls, and a
# script's waits count from the simulator's start. Keys sent before the game is open land in the
# menus and shift every later key by one, so every script first waits as long as the simulator
# itself waits before --keys with --game (run.py: delayed_loops = 180).
LAUNCH = 180

# name: (keys, text that must appear in the output, text that must appear in log.txt)
# keys: wN = wait N polls; a key name (enter, down, right, back, ...) presses it; key*N repeats.
# Text pages print as "line 1 / line 2", wrapped at 24 characters the way the game shows them.
SCENARIOS = {
    "launch": ("w40", [], ["title |", "after power-on | free "]),
    "wild": ("w60 enter*10", ["A Glowrat bursts out of / the scrub!"], ["battle wild Glowrat Lv3 |"]),
    "trainer": ("w40 down right enter down*2 enter enter*30", ["Drifter Sal: Hey! You / look like you got a",
                "[mode] talk", "Drifter Sal squares up!"], ["battle sal "]),
    "boss": ("w60 enter*40", ["Boss Vex squares up!"], ["battle vex "]),
    "bossend": ("w60 enter*260", ["Marshal Cinder squares / up!", "[mode] talk",
                "The end of the road. / It's open. It has been", "[mode] yesno", "Your progress was saved"],
                ["battle cinder ", "battle end win |", "ending |", "ending reached", "saved"]),
    "vexend": ("w60 enter*120", ["The gate north of the / creek swings open."], ["battle end win |"]),
    "gate": ("w40 up enter", ["Vex: Nobody goes north!"], ["map Brush Creek |"]),
    "north": ("w40 up w20", [], ["map Brush Creek |", "map Route 73 |"]),
    "volta": ("w40 up enter*10", ["[mode] talk", "Mayor Volta squares up!"], ["battle volta "]),
    "door": ("w40 up w20", ["[at] Hillsboro Clinic 4,5"], ["map Hillsboro |", "map Hillsboro Clinic |"]),
    "cole": ("w40 enter*4 down enter enter", ["[page] talk | Digger Cole: A courier, / in my house. The last",
             "[mode] talk", "Digger Cole: Wells. / Every one deeper than", "Digger Cole: Hm. We'll / see."],
             ["map Pip's House |"]),
    "wren": ("w40 up enter*50", ["[page] talk | Scout Wren: Hold it. / This is Hillsboro's road,", "[mode] talk",
             "Scout Wren squares up!", "Scout Wren: Not bad! / Press LEFT or RIGHT on a",
             "Scout Wren: There's / shade by the road,"], ["battle wren ", "battle end win |"]),
    "aim": ("w60 enter*3 right right enter enter*4", ["Wild Plodshell's AGI / fell!"], ["battle wild Plodshell Lv11 |"]),
    "medic": ("w40 enter*4", ["Medic: Let me patch / up your critters.", "Medic: Good as new. / Come back any time."], []),
    "trader": ("w40 enter*3 down*4 enter enter", ["Trader: Welcome! / Take a look around.", "[mode] shop",
               "Pick-Me-Up x1. Thank / you!"], []),
    "lose": ("w60 enter*40", ["You wake up on a cot"], ["battle end lose |", "map Clinic |"]),
    "shop": ("w40 enter*2", ["Clerk: Welcome!"], []),
    "party": ("w40 enter", ["[mode] party"], []),
    "oom": ("w60 enter*8", ["simulated MemoryError", "A Glowrat bursts out"],
            ["ERROR in draw battle (recovered): MemoryError: simulated |", "free "]),
    "box": ("w40 enter*3 right down enter*2 enter left enter*2 enter right down*2 enter down*2 enter*3 back",
            ["The terminal flickers / to life.", "[mode] term", "Your party is full. / Store a critter first.",
             "Burrowl went into / the box.", "[mode] yesno",
             "Rattler scampers off / into the brush.", "[mode] world"], ["map Clinic |"]),
    "catch7": ("w60 enter*2 down enter*2 enter*8", ["Snared! Glowrat is / yours!",
               "Your party is full, so / Glowrat is in the box.",
               "Use a storage terminal: / Doc's or Hillsboro's."], ["battle end caught |"]),
    "notes": ("w40 enter*9 down*3 enter enter tab down*2 enter left enter", ["Old-timer: Got a minute, / courier?",
              "Hot skin and confused? / That's heatstroke.",
              "Added to your Field / Notes: Heatstroke.", "[mode] notes"], []),
    "sell": ("w40 enter*2 down enter enter enter", ["[mode] shopmenu", "Sold Snare x1 / for 50 caps.", "[mode] sell"], []),
    "doc": ("w40 enter*14", ["Snakebite? Keep still, / stay calm, get help.", "Added to your Field / Notes: Snakebite.",
            "Antidote's for critters. / A bitten person needs a", "You received Gilla!"], []),
    "talk": ("w40 enter*3 down*2 enter enter*2", ["[page] talk | Pip: Hey, courier!",
             "[page] talk | Pip: My Yipper pup got / stung by a Scorpling.", "New job: / Pup's Sting",
             "[mode] talk", "Job failed: / Pup's Sting", "Pip: ...Fine. Go on, / then."], []),
    "ngplus": ("w40 down enter enter*4 down*3 right*5 enter enter*9",
               ["The tri-state, again. / The road looks the same,", "[mode] talk",
                "Stranger: You handed Vex / a broom instead of a"], ["new game+ 1"]),
    "slots": ("w40 up enter*2 down*2 enter*2 down enter up enter up enter*2 up enter*2 w20 enter",
              ["[mode] slots", "Copied to slot 2.", "[mode] yesno", "Slot 2 is empty now.",
               "Welcome back. You're in"], ["loaded save.json"]),
    "msgs": ("w40 tab down*2 enter enter enter*4 enter enter*3 back back back",
             ["[mode] msgs", "[page] talk | Boss Vex: ...Fine. Take / the road. The creek is", "[mode] talk",
              "Boss Vex: Fine. The hills / are big. You won't see", "The gate north of the / creek swings open."], []),
    "term": ("w40 enter*2 down enter enter*6 down*3 enter enter*2 back",
             ["The terminal flickers / to life.", "[mode] term", "[page] talk | Courier Office: Welcome / to the road, courier.",
              "[mode] talk", "Courier Office: Keep / your critters fed and", "your canteen full."], []),
    "jobs": ("w40 enter*2 down*2 enter enter enter enter enter back tab down*2 enter right*2 enter enter back back",
             ["[mode] term", "[page] talk | Doc: Courier. I keep a / record of every critter",
              "New job: / Doc's Census", "Doc: Good. Your dex / counts what you own.", "[mode] jobs",
              "Doc wants eight kinds of / critter caught. Your dex"], []),
    "rest": ("w40 enter enter enter", ["You rest in the shade / for a while.",
             "Your critters are / rested and ready."], ["map Proving Ground |"]),
    "ledge": ("w40 right down right*2 up left down left*4 down*4 enter",
              ["[at] Proving Ground 8,1", "[at] Proving Ground 2,4", "[at] Proving Ground 2,6",
               "[page] world | The creek is low today."], ["map Proving Ground |"]),
    "lock": ("w40 down enter left*2 down*4 enter", ["[page] world | It's rusted shut.", "[at] Proving Ground 6,3",
             "[at] Proving Ground 6,6", "[page] world | Good thing you / brought a lamp."], ["map Proving Ground |"]),
    "dark": ("w40 right enter down*2", ["[page] world | It's too dark to go on / without a lamp.",
             "[at] Proving Ground 5,7"], ["map Proving Ground |"]),
    "flood": ("w40 down w20 enter w20 left up", ["[at] Proving Ground 1,5", "[at] Proving Ground 1,4"],
              ["map Proving Ground |"]),
    "beast": ("w40 enter enter*30 down*2", ["The Yipper bares / its teeth.",
              "The Yipper stands its / ground!", "Wild Yipper went down!", "It limps off into / the scrub.",
              "[at] Proving Ground 8,6"], ["battle chain Yipper Lv2 |", "battle end win |"]),
    "back": ("w40 enter enter*30 down*2", ["The Yipper stands its / ground!", "Wild Yipper went down!",
             "[at] Proving Ground 8,6"], ["battle chain Yipper Lv2 |", "battle end win |"]),
    "valve": ("w40 enter*6 up", ["[mode] talk", "A roar, deep down. The"], []),
    "brine": ("w40 enter*60", ["The water heaves. A /", "Its shell locks tighter /", "Your dex chimes:"], ["battle brine ", "battle end win |"]),
    "wash": ("w40 right enter w20", ["[at] Bottom Road 5,6"], ["map Bottom Road |"]),
    "post": ("w40 enter*2 down*2 enter enter*2 enter w20", ["[mode] term", "[at] Peebles 7,9"],
             ["map Hilltop Camp |", "map Peebles |"]),
    "pan": ("w40 up*2 enter*2 up left*3 right*3 left*3 right*3 left*3", ["Water's running low. / Find some shade, soon.", "The water's gone. Your / critters can't go far"], ["map Mudflat |"]),
    "gas": ("w40 down*4", ["[at] Mine Level 2 11,7"], ["map Mine Level 2 |"]),
    "dell": ("w40 enter*60", ["The ground isn't done", "Shift Boss Dell: Stop. / Stop."], ["battle dell ", "battle end win |"]),
    "patrol": ("w40 left left enter*4", ["Dray: Halt! I've walked"], ["map Char Hollow |", "battle dray "]),
    "ash": ("w60 enter*80", ["Smoke! Any move that", "The burn stings Clawmaw!"], ["battle ash ", "battle end win |"]),
    "tag": ("w40 enter*4", ["That's four. Keeper Ilse"], ["map Crane Yard |"]),
    "pair": ("w60 enter*45", ["Every third turn they", "They trade places!"], ["battle vane "]),
    "ruin": ("w40 enter*9", ["They've all come. Reed", "By dark it has a roof."], ["map Peebles |"]),
    "queen": ("w40 enter*2 down enter*60", ["She's asleep. Every / scale is", "The glass glows.", "The glow wears Clawmaw"],
              ["battle queen ", "battle end win |"]),
    "shade": ("w40 enter*4 down*2 enter*40", ["Last Courier squares up!", "Yipper", "carrying my mail"],
              ["battle shade ", "battle end win |"]),
    "grey": ("w60 enter*24", ["Somebody in a grey coat", "A Super Stim for each of"], ["battle wild Hornback Lv9 |"]),
    "grow": ("w60 enter*30", ["Gilla is changing..."], ["battle end win |"]),
    "continue": ("w40 enter*4", ["Your last save was / damaged, so the one",
                 "Welcome back. You're in / Route 41."],
                 ["ERROR in load picoware/dustbound/save.json: ValueError: not a save file", "loaded save.bak"]),
    "commune": ("w40 enter w60 enter w60 enter w60 enter w60 enter w60 enter w60 down w10 enter w20 down w10 enter "
                "w20 left w10 back w40", ["[mode] commune", "Then it's a commune."], []),
    "gamble": ("w40 enter w60 enter w60 enter w60 enter w60 enter w60 enter w60 right w10 enter w30 right w20 enter w60 back w20",
               ["[mode] gamble"], []),
    "hidden": ("w40 right w20 enter w60 enter w40 right w60", ["The rock rolls aside."], ["map Lock Fourteen"]),
    "ice": ("w40 up w30 left w30", ["[mode] world"], []),
    "bank": ("w60 enter w30 down enter w30 back w30", ["[mode] gamble"], []),
    "drifter": ("w40 up w30 up w30 up w30 up w60 enter w40 up w60 enter w40 up w60 enter w60 enter w60 enter w60 enter w60",
                ["of mine against yours, for 1500 caps", "[mode] yesno"], ["battle drifter "]),
    "cheats": ("w40 up enter*2 w20 down*8 enter w40 back up enter*2 w20 enter", [], ["map Mill Fork |"]),
    "link": ("w40 down*6 enter w100 up*2 enter w80 enter*5 w60 enter*4 w60 enter*4 w60 enter*3 w40 down enter w20 back "
             "w20 enter w60 back w20 back w20",     # (PRACTICE, three turns of Claw, no other match; LINK once more)
             ["[mode] link", "[page] battle | SPAR-9 squares up!", "FLINT sends out Burrowl!", "Foe Yipper went down!",
              "FLINT wins!", "[mode] yesno", "[mode] world"], ["link battle |"]),
}
# Output lines with "Error" in them that a scenario causes on purpose
NOISE = {"oom": ("simulated MemoryError",),
         "continue": ("Error deserializing file picoware/dustbound/save.json",)}
# Scenarios that open the real entry instead of DbScene. They run with an empty dbound folder in
# picoware/apps, which is what an install from before the game moved to games/ leaves behind once
# its files are deleted: Picoware finds that folder first, and the entry must still load the game
# that lies beside it.
REAL = ("launch",)
# Scenarios that need a pocket server (server/dustlink.py): one runs beside them, and its address
# follows the scenario's name in scenario.txt.
SERVED = ("link",)


def showed(want, out):
    """Was this text on a page? The small box prints its two lines as "a / b" and a full page prints
    whole paragraphs, so where a line broke doesn't matter."""
    return want.replace(" / ", " ").rstrip(" /") in out.replace(" / ", " ")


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


def make_card(tmp):
    """This run's simulated SD card: tmp/sd, holding only links to this checkout's game. The
    simulator adds what Picoware itself needs (settings, its bundled apps) when it starts."""
    games = os.path.join(tmp, "sd", GAMES)
    os.makedirs(games)
    for name, rel in LINKS.items():
        os.symlink(os.path.join(ROOT, rel), os.path.join(games, name))


@contextlib.contextmanager
def pocket_server():
    """A server for link battles: -> its address. Its dice always fall the same way and its trainer
    always brings Yippers, however the dex grows, so that a script can know how the match goes."""
    sys.path[0:0] = [os.path.join(ROOT, "apps"), os.path.join(ROOT, "server")]
    import dustlink
    with socket.create_server(("127.0.0.1", 0)) as s:       # (a port that is free)
        port = s.getsockname()[1]
    seed = [6]

    def dice(n):
        seed[0] = (seed[0] * 1103515245 + 12345) & 0x7FFFFFFF
        return (seed[0] >> 8) % n

    hub = dustlink.Hub(20, dice, lambda: int(time.monotonic()))
    hub.drill_team = lambda team: [dustlink.Mon("Yipper", hub.level, dice) for _ in team]
    srv = dustlink.Server(hub, (port,), "")
    end = threading.Event()

    def serve():
        while not end.is_set():
            srv.step(2)
    t = threading.Thread(target=serve, daemon=True)
    t.start()
    try:
        yield "127.0.0.1:%d" % port
    finally:
        end.set()
        t.join()
        srv.close()


def run(name, tmp, show=False, keys=None):
    if name in SERVED:
        with pocket_server() as at:
            return play(name, tmp, show, keys, at)
    return play(name, tmp, show, keys)


def play(name, tmp, show, keys, server=""):
    spec, want_out, want_log = SCENARIOS[name]
    if keys:                            # --keys: other presses (for a screenshot); no checks
        spec, want_out, want_log = keys, [], []
    keys = spec
    card = os.path.join(tmp, "sd")
    game = os.path.join(card, "picoware/dustbound")
    shutil.rmtree(game, ignore_errors=True)     # no saves or log left by the scenario before
    os.makedirs(game)
    with open(os.path.join(game, "scenario.txt"), "w") as f:
        f.write((name + " " + server).strip())
    log = os.path.join(game, "log.txt")
    text, polls = script(keys)
    spath = os.path.join(tmp, name + ".txt")
    with open(spath, "w") as f:
        f.write(text)
    bmp = os.path.join(tmp, name + ".bmp")
    real = name in REAL
    cmd = [SIM, "simulator/run.py", "--headless", "--board", "picocalc-pico2w", "--sd", card,
           "--game", "Dustbound" if real else "DbScene", "--audio", "silent", "--network", "offline",
           "--script", spath, "--frames", str(polls + 20), "--screenshot", bmp]
    left = os.path.join(card, APPS, "dbound")
    made = real and not os.path.lexists(left)   # (one already there is reported below)
    if made:
        os.makedirs(left)
    try:
        p = subprocess.run(cmd, cwd=PICOWARE, capture_output=True, text=True, timeout=900)
        out = p.stdout + p.stderr
    except subprocess.TimeoutExpired as e:
        got = e.stdout or ""            # bytes, even with text=True
        out = (got.decode("utf-8", "replace") if isinstance(got, bytes) else got) + "\n(timed out)"
    finally:
        if made:                        # the scenarios of a run share its card
            shutil.rmtree(left, ignore_errors=True)
    if show:
        print("\n".join(ln for ln in out.splitlines() if ln.startswith(("[page]", "[mode]", "[DbScene]"))))
    problems = []
    for ln in out.splitlines():
        if ("Traceback" in ln or "Error" in ln or "timed out" in ln) and \
                not any(s in ln for s in NOISE.get(name, ())):
            problems.append("output: " + ln.strip())
    for s in want_out:
        if not showed(s, out):
            problems.append("never showed: " + s)
    logtext = open(log).read() if os.path.exists(log) else ""
    for s in want_log:
        if s not in logtext:
            problems.append("log.txt lacks: " + s)
    if not real and "[DbScene] sound on" not in out:    # the game runs without its sound pack, silently
        problems.append("the sound pack was not found where the game looks for it")
    # The simulator re-points a card link when Picoware bundles an app of the same name, and a
    # bundled copy in picoware/apps is found before the one in games/: either way this run did
    # not test this checkout's code.
    for link, rel in LINKS.items():
        if os.path.realpath(os.path.join(card, GAMES, link)) != os.path.realpath(os.path.join(ROOT, rel)):
            problems.append("the card's %s is not this checkout's %s" % (link, rel))
        if os.path.lexists(os.path.join(card, APPS, link)) or \
                os.path.lexists(os.path.join(card, APPS, link.replace(".py", ".mpy"))):
            problems.append("the card has a %s in %s, which Picoware runs instead of this checkout's" % (link, APPS))
    if os.path.exists(bmp):
        os.makedirs(SHOTS, exist_ok=True)
        if shutil.which("sips"):
            subprocess.run(["sips", "-s", "format", "png", bmp, "--out", os.path.join(SHOTS, name + ".png")],
                           capture_output=True)
        else:
            shutil.copyfile(bmp, os.path.join(SHOTS, name + ".bmp"))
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
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))     # killed: still clean up below
    tmp = tempfile.mkdtemp(prefix="dustbound-sim-")
    failed = 0
    try:
        make_card(tmp)
        for name in names:              # one at a time: the scenarios of a run share its card
            problems, logtext = run(name, tmp, a.show, a.keys)
            if a.show and logtext:
                print(logtext.rstrip())
            print("%-9s %s" % (name, "ok" if not problems else "FAILED"))
            for s in problems:
                print("          " + s)
            failed += bool(problems)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("simulator smoke: %d of %d scenarios passed" % (len(names) - failed, len(names)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
