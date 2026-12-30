# LINK: battles over WiFi

Two people fight each other with their own critters. A small program, the **pocket server**, runs
the battle on somebody's phone, on a computer or on a microcontroller board. Each player uses a
PicoCalc (START, then LINK) or any phone with a browser, so one PicoCalc is enough for two.

There is no internet in it and no account: everything stays in the WiFi that the players share.

> **State on 2026-12-29:** tested on a computer, in Picoware's simulator and in a phone-sized
> browser. Not tried yet on a real PicoCalc, iPhone, Android phone or board.

| LINK on the PicoCalc | The page on a phone |
|---|---|
| ![LINK on the PicoCalc](link.png) | <img src="link-phone.png" alt="The page on a phone" width="260"> |

## 1. Get the server

```bash
python3 tools/make_server.py
```

writes the same server twice into `dist/`:

- `dustbound-server.py`, one file for a phone or a computer (Python 3.8 or newer);
- `dustbound-server/`, a folder for a board (MicroPython 1.28 or newer).

Make it again with every new version of the game: game and server only talk to each other when both
are the same release (the `v1.3.1` part of the version). The network, password and level that you
wrote into `dist/dustbound-server/main.py` stay; `dustbound-server.py` starts at level 20 again.

## 2. Start it

**On an iPhone or iPad.** Install **a-Shell** (free) from the App Store.

1. Bring `dustbound-server.py` to the phone (AirDrop, iCloud Drive or a mail to yourself) and save it
   with the Files app under On My iPhone, a-Shell.
2. Settings, Personal Hotspot: let others join, and turn on **Maximize Compatibility** (iPhone 12 or
   newer). The PicoCalc only knows 2.4 GHz WiFi, and that switch turns the hotspot to it. Stay on
   this screen until everyone has joined: only then is an iPhone's hotspot sure to be found.
3. Then, in a-Shell, type `python3 dustbound-server.py`. If iOS asks about devices on the local
   network, allow it.
4. The page for playing on this phone opens inside a-Shell. Keep a-Shell on the screen while you
   play: iOS stops an app that isn't, and the server with it. Once a-Shell is back in front the
   server goes on where it stopped, so nothing is lost when somebody joins late. For the same reason,
   don't open the page in Safari on this phone; on every other phone any browser will do.

**On an Android phone.** Install **Termux** from F-Droid (the copy on Google Play is outdated).

1. In Termux: `pkg install python`, then `termux-setup-storage`. Put `dustbound-server.py` into the
   phone's Download folder.
2. Turn the phone's hotspot on, at 2.4 GHz (on some phones the switch is called Extend compatibility).
3. `python ~/storage/downloads/dustbound-server.py`. To play on this phone as well, open the address
   that it prints in the browser. If the server stops while the browser is open, choose "Acquire
   wakelock" in Termux's notification.

**On a computer.** `python3 dustbound-server.py` (on Windows `python dustbound-server.py`), in the
same WiFi as the players. If the firewall asks, allow it for private networks.

**On a board** (Raspberry Pi Pico W or Pico 2 W, or an ESP32 with MicroPython).

1. Put MicroPython on it ([Pico W](https://micropython.org/download/RPI_PICO_W/),
   [Pico 2 W](https://micropython.org/download/RPI_PICO2_W/)).
2. In `dist/dustbound-server/main.py`, change the password.
3. `pip install mpremote`, then in `dist/dustbound-server/`:
   `mpremote cp -r main.py dustlink.py page.html dbound :` and `mpremote reset`.

From then on the server starts whenever the board has power. It opens a WiFi network of its own,
**DUSTBOUND**: once that is in a phone's list of networks, the server runs. Phones may warn that it
has no internet: stay in it.

`LEVEL`, at the top of `main.py` and of `dustbound-server.py`, is the level at which everyone fights
(see [The match](#the-match)). On a phone or a computer the port can follow the command
(`python3 dustbound-server.py 5000`) when 4748 is taken.

## 3. Join

**With a PicoCalc.** Join the server's WiFi once in Picoware: Library, WiFi, **Scan**, pick the
network, answer Yes, type its password. (Pick it from the list: many an iPhone has a sign in its name
that the PicoCalc can't type.) From then on LINK joins it by itself. Picoware remembers one network,
so pick your home WiFi there again later. Then, in the game, START and **LINK**:

| Row | |
|---|---|
| NAME | Left/Right goes through the names that the server hands out |
| your critters | A takes one along or leaves it here; up to three, the number is the order |
| FIGHT | waits for the next player, then the match starts |
| PRACTICE | a match against the server's own trainer, SPAR-9 |
| SERVER | A types an address, for a server that isn't the hotspot or the board itself: `192.168.1.20`, or `192.168.1.20:5000` with another port |

The game asks the WiFi's gateway first. A phone's hotspot and a board's network are their own
gateway, so nothing has to be typed there. On a home WiFi, type the address that the server prints.

**With a phone.** Join the same WiFi and open the address that the server prints:

- `http://192.168.4.1` for a board,
- `http://172.20.10.1:4748` for an iPhone's hotspot,
- for any other hotspot, what your phone's WiFi details call router or gateway, with `:4748` behind it.

Pick a name and up to three critters, and tap **Fight someone**.

## The match

- Both choose, then the turn is played: switches first, then the moves by speed, as in the solo game.
- Everyone fights at level 20 and with the same talents, so a critter that was raised for longer is no
  stronger here. It brings its own moves; one that has fewer than four gets others that its kind
  knows by then. The bosses' own critters (Clawmaw, Sparkjaw) stay out.
- With `LEVEL = 0` on the server all of them come just as they are, those two as well. (Critters from
  a browser are at level 20 then, too.)
- Every critter arrives healthy. There are no bags, and nobody gains EXP or caps. Nothing of a match
  reaches your save.
- Everyone can aim (Left/Right in the move list), with or without Scout Wren's lesson.
- RUN gives up. While you wait for the other player, B asks whether to give up. Either way the match
  counts as lost.
- A player who is silent for 90 seconds loses the match. A lost connection comes back by itself.
  Somebody who is there but can't decide is not hurried.
- The game keeps count by the rival's name ("You 3, SAGE 2"). Practice isn't counted.

The server runs up to eight matches at once. It knows nothing about you but the name from its list
and your critters. There is no text to type, so nobody can write anything to a stranger. Whoever is in
the same WiFi can join: use a password that you only give to friends.

## When it doesn't work

| LINK says | What to do |
|---|---|
| No WiFi in this device. | The board in the PicoCalc has no WiFi (it takes a Pico W or Pico 2 W). |
| No WiFi yet. | Library, WiFi, Scan in Picoware. |
| Joining the WiFi ... | It tries again every 15 seconds. Is the hotspot on, and at 2.4 GHz? On an iPhone, open Settings, Personal Hotspot while the PicoCalc joins. |
| No server answers. | Is the server running, on an iPhone with a-Shell on the screen? On a home WiFi, type its address in SERVER. |
| That is no address. | Four numbers with periods between them, and a colon before the port if there is one: `192.168.1.20:5000`. |
| The server has v1.4.0, this game v1.3.1. | Bring the older of the two up to date. |
| ... is too strong for a fair match. | It is a boss's own critter. A server with `LEVEL = 0` takes it. |
| This server is full. | Eight matches are running. Try again in a moment. |
| The server is silent. Trying again... | The line is gone for the moment. It goes on where it stopped. |
| This match is gone. | The server was started again, or you were away for longer than it waits. |
| The server sent something odd. | Start the server again. If that doesn't help, make a new one (section 1). |
| Not enough memory. | Save, switch the PicoCalc off and on, and open LINK first. |

`picoware/dustbound/log.txt` on the card says more: each address that was asked, what answered, and
the memory that was free.

## For developers

- `server/dustlink.py`: the server. `Hub` has the requests and answers in its docstring, `Duel` the
  rules for two people on top of the game's own `battle.py`. It runs under CPython and MicroPython.
- `server/page.html`: the page for browsers. `tools/make_server.py` puts critters, portraits, moves
  and statuses into it, straight from the game's tables.
- `apps/dbound/link.py`: LINK in the game. The only game module that is not loaded at the start:
  START, LINK loads it and closing it takes it out of memory again (14 KB).
- `LINK` in both files is the version of what goes over the line. Raise it in both when an older game
  could no longer follow.
- Tests: `tests/test_link.py` (the game against a real server), `test_link_server.py` (the rules and
  what the server refuses), `test_link_net.py` (sockets, silence, broken lines), `test_link_page.py`
  (two phones in a real browser), `test_make_server.py` (both packages), and the scenario `link` of
  `tools/sim_smoke.py` (a whole match in the simulator).
