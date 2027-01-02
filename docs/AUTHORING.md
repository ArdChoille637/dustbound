# Authoring tools

Tools for people making Dustbound's content: characters, maps, names and writing. They need only
Python 3 (no packages) and, for the sprite editor and the map painter, a web browser. Run them
from the repository folder. `tools/check.sh` runs the checks of all of them, so a broken file
never reaches the card.

| Tool | For |
|---|---|
| `tools/sprite_editor.html` | Drawing critter portraits and character looks in the browser |
| `tools/art_tool.py` | Bringing art in and out of the game (text blocks and PNGs), checking it, a contact sheet |
| `tools/map_painter.html` | Painting a map in the browser with the game's own tiles, and writing its block |
| `tools/map_check.py` | Checking, listing and drawing the maps |
| `tools/rename.py` | Renaming any critter, move, item, map, person or term everywhere at once |
| `tools/talk_check.py` | Checking, playing, mapping and exporting dialogue and the ending |
| `tools/evaluate_save.py` | Reading a save: karma, standing, the choices made, what New Game+ will remember |

The writing side (formats, limits, the guided outline) is in [WRITING.md](WRITING.md).

## Character models: portraits and looks

The game has two kinds of character art, both in the PicoCalc's four green shades:

- **Critter portraits**, 40x40, shown at 2x in menus and 3x in battle.
- **Character looks**, 16x16 overworld sprites, drawn facing down, up and left (the game mirrors
  left for right). Cells marked `h` and `b` take a hat and body shade from `art.LOOKS`, so one
  drawing can be worn in several colourings.

Built-in art is made from shapes in `art.py`. Hand-drawn art goes in `apps/dbound/portraits.txt`
and replaces the built-in art for whatever it holds. The file is read from the SD card one block
at a time, like the dialogue, so a hand-drawn character costs no memory until it's on screen.
`@look:kid` (Pip) and `@look:stranger` are the first two.

### Drawing a new character, start to finish

1. Open `tools/sprite_editor.html` in a browser (double-click it; it works offline).
2. Pick **character look** or **critter portrait** and type its name. To start from what's in the
   game, run `python3 tools/art_tool.py export critter Gilla`, paste the block into the editor and
   press **Load block**.
3. Draw. Pencil, fill, mirror and undo are there; right-click picks a colour. The preview shows it
   at the game's size, with the automatic dark outline for critters (untick it to draw your own).
4. Press **Copy block** and paste it into `apps/dbound/portraits.txt` (replacing the old block
   of that name), or **Save PNG** and run `python3 tools/art_tool.py import look <name> <file>.png`.
5. A **new look** also needs a line in `art.LOOKS` (its hat and body shades), and someone to wear
   it: the look named on a person's `npc` line in `maps.txt`. A **new critter** needs its `data.SPECIES`
   entry and a place in `data.DEX`.
6. `python3 tools/art_tool.py check`, then `python3 tools/art_tool.py sheet` to see everything on
   one sheet, then `tools/check.sh`. Copy `portraits.txt` to the card with the rest of `dbound/`.

Any paint program works as well: export a PNG with `art_tool.py export ... --png`, draw over it at
any whole-number scale, and import it. Colours snap to the nearest shade; transparent or pure
magenta pixels are see-through. `art_tool.py remove critter <name>` puts the built-in art back.

## Maps

Every map is one block of `apps/dbound/maps.txt`, opened by `@` and the map's name. The game reads
a block from the SD card when you walk into that map and keeps only that one in memory, so a new
map costs card space and no heap. The people on a map, their teams and their lines are part of its
block.

```
@Brush Creek                         the map's name, as the game shows it
music route                           its track (town, route, ...)
border T                              the tile drawn beyond the edges (none: black)
terminal term_clinic                  what the map's terminals (tile "P") list: a list in talk.txt
flood sky=2                           while this holds, the map's low ground (tile "w") is water
dry                                   open desert: the courier's water runs down here
gas !fan                              while this holds, the map's bad air (tile "g") is shut
den _: dark                           wild critters are met on these tiles too, and "the dark" is
                                      what they burst out of (without the line: scrub)
|TTTTTT==TTTTTT                       a row of tiles, one character each, behind a "|"
|T,,,,,==,,,,,T                       (the legend is data.TILES: "," scrub, "=" path, ...)
rate 26                               chance of a wild critter per step in scrub, out of 256
wild 40 Glowrat 3                     weight, species, level: one line per kind
wildif boss                           the wild lines after this replace the table once this holds
wild 30 Rattler 9
warp 6 0 Route_73 6 22 up              stepping on (6, 0) leads to Route 73 at (6, 22), facing up
  needs beat:vex                      ...only when this holds (any dialogue condition)
  says Vex: Nobody goes north!        what you read when it doesn't (lines split by "|")
lock 4 9                              the lock tile ("L") at (4, 9): shut until its needs holds
  needs done:rats                     ...which is any dialogue condition (none: it opens at a push)
  says Chained shut.|Moe has the key. what you read while it is shut ("It's locked." without it)
  open =                              the tile it becomes once open (a door, "D", without it)
gate 5 3 sw:lock_a !sw:lock_b         a gate (tile "G" shut, "h" open): open while this holds
lever 6 5 sw:lock_a                   a lever ("I"): A turns these flags over, and the gates follow
sign 6 7 PEEBLES|Clinic west.       a sign at (6, 7) and its lines
  note water                          the Field Note it hands out
item 3 4 Super_Stim                   something to pick up (item 3 4 note:boil is a note page)
npc vex 6 3 down boss Boss Vex        a person: id, x, y, facing, look, then the name
  if !vex_redeemed                    only there while this holds
  talk @pip                           what they say: a tree in talk.txt, or line|line
  bark Pip: Hey, courier!             the first lines of the page, above what the tree says
  mark !pip_helped !pip_refused       a speech bubble over their head while this holds
  role shop                           doc heals and hands out starters, shop trades
  stock Stim Snare                    what this shop sells (without it: data.SHOP)
  note heat                           the Field Note they hand out
  at 1 9 9 left                       where they stand at one hour (0 morning, 1 noon, 2 evening, 3 night)
  roam 2                              they stroll, at most this many cells from their spot
  sight 4                             a trainer: how far they see you (3 without it)
  patrol 7                            a trainer who walks: 7 cells the way they face, and back
  team Rattler 9                      one line per critter: species, level
  team Clawmaw 12 Rend Dust_Cloud     ...and, when given, its moves
  heals Stim 1                        the item they use on a hurt critter, and how many
  reward 60                           caps per level of their last critter (20 without it)
  level 13                            a boss: who walks in with nobody this strong is told what it takes
  boss                                victory jingle and a pause when they fall
  rule shell !valve                   the ground's rule in this fight (battle.RULES), while this holds
  flag boss                           the flag their defeat sets (beat:<id> is set anyway)
  won rep.raiders-2 karma+1           effects when you beat them, as in dialogue
  lost rep.raiders+1                  effects when they beat you
  before Vex: This is MY flat.        said as they walk up (or a tree: before @vex)
  after @vex_after                    said once beaten, and whenever you talk to them later
  back rematch                        beaten, they fight once more when you walk in while this holds...
  team Clawmaw 30                     ...with the team lines after it, if there are any
npc chain 9 4 left critter Loose Clawmaw    a wild critter on a tile: the look "critter"
  critter Clawmaw 14                  ...and this line: species, level and, when given, its moves
  before It bares its teeth.          said before the fight (nothing without it)
  won caps+150 -hunt                  effects when it is beaten
  caught caps+300 -hunt               effects when it is snared (its won line without this one)
  back hunt                           beaten or snared, it is there again when you walk in while this holds
```

Rules of the format:

- Positions count from 0 at the top left. Every row of a map has the same length.
- Inside a line, a name writes its spaces as `_` (`Route_73`, `Super_Stim`, `Dust_Cloud`). The
  map's own `@` line and a person's name at the end of an `npc` line are written as shown.
- The indented lines belong to the `warp`, `lock`, `sign` or `npc` above them.
- A wild critter standing on a tile is an `npc` with a `critter` line ("A wild critter on a tile"
  below).
- A line starting with `#` is a comment. Text is plain ASCII, 24 characters a line.
- A map uses at most 10 kinds of tile, its border and what its locks open to included: the tile
  cache holds no more.
- A line the game doesn't know stops the map from loading. The check below says which.
- A tree never plays over the map: it opens on a full page that starts with the person's `bark`
  ([WRITING.md](WRITING.md), "Where a conversation plays"). A bark goes with `talk @tree` or
  `before @tree`; plain `line|line` talk needs none.

Conditions (`needs`, `if`, `wildif`, `flood`) are the ones dialogue uses: a flag (`beat:vex`), `!` for not,
`a|b` for either, and numbers such as `party>=1`, `karma>=3` or `n.lose<2`
([WRITING.md](WRITING.md) lists them all).

**Puzzles and hidden doors** (v2.5). A `lock` on any solid tile but "L" is a hidden door: it looks like the wall it
is in, opens for good at the first push once its `needs` holds (without one, always), and its `says` lines tell what
happened. Put the `warp` on the same cell. Levers turn `sw:` flags over, and gates read them; a lever may turn two. On ice
(tile `i`) the courier slides on until something is in the way or the ice ends. The check walks every such map lever by
lever and refuses one where something can't be had or anybody could get stuck. Keep trainers and wild critters off them.

**Roads by tier.** Where the courier may go after a boss depends on how many tries the boss took.
`tier.vex` is 1 for a first-try win, 2 for a second and 3 for three or more, and it never changes
after that win. A first-try courier gets the long road and the jobs along it; more tries open
shorter ones. (v1.1.2 kept no count per boss. A boss beaten in a save from then is treated as one
try more than the fights that save lost to trainers, since any of them may have been that boss:
the most it can have been, so no road is shut to an old save that earned it.)

```
warp 0 5 Old_Wash 11 5 left           the long road: open to everyone who beat Vex
  needs beat:vex
warp 6 0 Route_73 6 20 up              the main road: two tries or more
  needs tier.vex>=2
  says Office: Rated for the|long road, courier.
warp 11 5 Culvert 0 3 right           the sheltered road: three tries or more
  needs tier.vex>=3
  says Office: That road is|for couriers in trouble.
```

**A room behind a door, and people who change with the story** (v1.3). The inside of a building
is a map of its own, marked `indoor`. Put a door (`D`) in the building's wall and a `warp` on it
that leads to the cell above the room's mat; the mat's cells (`m`) each get a `warp` back to the
cell below the door. Someone behind a counter (`C`) is talked to across it, so a medic or a trader
stands behind theirs:

```
warp 2 4 Hillsboro_Clinic 4 5 up        in the town: the door at (2, 4) leads into the room
warp 4 6 Hillsboro 2 5 down             in the room: each cell of the mat leads back out
warp 5 6 Hillsboro 2 5 down
npc medic 5 1 down doc Medic          behind the counter in row 2
  role doc
```

A blackout wakes the courier on the cell where they were last healed, which is now a cell inside
a room. Hillsboro's clinic and store and Pip's house are built this way.

A plain line that should change with the story is written as the same person twice on one cell,
each with an `if` (the ids differ, and the check lets people with an `if` share a cell):

```
npc dot 3 8 right kid Dot             until the mayor is beaten
  if !beat:volta
  talk Dot: Two caps a cup!
npc dot2 3 8 right kid Dot            after it: the same child with another line
  if beat:volta
  talk Dot: The taps are open!
```

Write the conditions so that only one of them holds at a time: the game talks to the first one
it finds. Who is there is decided when the courier walks into the map, so someone who moves
because of a choice (Pip's pup, Hauler Hale) has moved the next time the courier comes in. A save
made on a cell where somebody stands after an update loads with that person left out for one
visit, a medic or a trader excepted (`tools/evaluate_save.py` says so).

**A wild critter on a tile, and who comes back** (v1.3). A `critter` line under an `npc` puts a
wild critter on that tile instead of a person. It is in the way like anyone else, and it waits:
face it and press A (a `sight` line makes it come at you like a trainer). The fight goes by wild
rules, so it can be snared or run from, and it pays nothing by itself: put `caps+N` in its `won`
line. Beaten or snared it is gone for good, `beat:<id>` is set as for a trainer, and its `won` or
`caught` line runs. Run away or lose and it still stands there. With `boss` it has a tier like
any boss (`tier.<id>`), so a road can open by how many tries it took. The look `critter` is one
picture for every species; a critter that should have a picture of its own gets a look of its own
(above, "A **new look**").

`back <condition>` brings a beaten critter or trainer back. The game looks at the condition when
you walk into the map (or load a save there): if it holds, they are there for one more fight.
Win it and they are beaten again until you next come in, so nobody who is back can trap the
courier, sight line or not. `beat:<id>` stays set all along, so a gate that needs it stays open,
and a boss keeps the tier of its first defeat. A trainer returns with the `team` lines written
after `back` (the first team without any), a critter with the `critter` line after it. The same
`won`, `lost` and `caught` lines run every time. Three ways to use it:

```
  back hunt                           a hunt: posted on the board (a tree's +hunt)...
  won caps+150 -hunt                  ...and taken down by the win
  back end !sal_again                 a rematch: once more after the ending...
  won +sal_again                      ...and never again
  back end                            a wanderer: there again on every visit after the ending
```

A `won`, `lost` or `caught` line can also move a job along (`done.<id>`): the screen says so after
the fight.

**Storm season** (v1.4). Once a tree sets the flag `storms`, the sky turns with the steps walked:
of every 480 steps, 300 are clear (`sky=0`), 60 are a warning (`sky=1`) and 120 are a storm
(`sky=2`). The warning is announced on a map with a `flood` line, and everywhere once a Radio is in
the go-bag. Put `flood sky=2` on a map with a wash, and give the wash a dry way round.

**A boss with a rule, and a boss that is a critter** (v1.4). `rule <name> [condition]` under a
trainer or a critter changes the fight for as long as the condition holds, so something the courier
does on the map can take the rule away. There are ten: `shell` (the enemy's END goes up a stage
every turn, up to the limit), `storm` (one turn in three lightning stuns the faster of the two), `sand`
(the slower one strikes first), `quake` (every third turn an aftershock takes an eighth of both
critters' HP, never the last of it; the ground groans the turn before, and whoever raises END in the turn
after that keeps its feet), `cavein` (GRIT moves hit half as hard again, for both sides), `smoke` (a move with
an accuracy under 95 hits three times where it hit four, for both sides), `cut` (a healing item that
mends the courier's critter mends the enemy's by as much), `pair` (every third turn the enemy brings in the next
critter still standing, fresh) and `fire` (a critter that stays in for three turns burns, on both sides; one that
can't burn doesn't mind) and `glow` (whatever isn't RAD loses a sixteenth of its HP a turn, on both sides, but never
its last point).

A `crew` line gives a trainer the party your last run ended with (New Game+), two levels up. The `team` lines stay:
they are who comes when the save has no such party, as in one from before v1.8.
A `critter` with `boss` fights like a trainer's critter and can't be snared until it is `back`. The
effect `pass.<id>` in a tree settles a boss without a fight.

**Open desert** (v1.5). On a map with the line `dry` the courier's water runs down with every step: 60
steps, or 180 with a Canteen in the go-bag. With 15 steps left the game says so. After the last one every
critter in the party loses a sixteenth of its HP each six steps, never the last point. A rest spot fills it, and
so does any map without the line. The water carries over from one such map to the next. Keep every way
across two of them at 45 steps or less (`tests/test_mine.py` measures each), and put shade where a courier would stray to.

**Bad air** (v1.5). Tile `g` looks like the floor around it. While the map's `gas` condition holds nobody gets
in: the critter in the lead stops one step before it and says so, and the step after that backs the courier
out and costs HP. Once the condition ends (a fan, a job) it is plain floor. Like low ground, bad air may be
the short way but never the only way, and the check refuses a place it cuts off.

**Patrols** (v1.6). `patrol <cells>` under a trainer makes them pace: one step for every step the courier
takes, that many cells the way they face, a turn on the spot, and back. They see only the way they are
facing, wait for whatever stands in their way, and stop where they are beaten. The whole line has to be floor
without a way out on it (the check looks), and a patroller beaten anywhere on it must leave every road
open. `tests/test_raiders.py` tries each place, and also that a courier who counts can pass without a fight.

**People with their own hours** (v2.1). A day is 400 steps of the courier's, 100 for each hour: 0 morning,
1 noon, 2 evening, 3 night; the box at the top right shows it outdoors. `at <hour> x y facing` under a person
says where they stand at that hour, one line for each hour that differs from their `npc` line. People take
their new place when the map is entered, never in front of the courier, and stay on the old spot if the new one
is taken. `roam <cells>` lets them stroll around their spot; push against a stroller three times and you swap
places, so nobody can shut a road. Both are for people who only talk: a trainer or a shop has a post to keep.
Conditions read the hour as `hour=3`, on a map (`if boss hour=0|hour=3`) and in a tree. To move someone between
two maps, give each map its own `npc` line with the opposite hours, as with Hauler Hale.

**Burns** (v1.6). A status like poison: a sixteenth of the HP each turn, and FERAL, SCALE and GRIT moves hit at half
strength (a critical hit doesn't care). RAD critters don't burn. A Cool Wrap cures it.

**Critters that change** (v1.5). A species in `data.SPECIES` may end with `(level, "Next Form")`. The change
comes after a won battle (or a catch) that leaves the critter on its feet at that level or above. It keeps its moves, its
wounds and its place, and learns from the new form's list from then on. Give the new form a place in
`data.DEX` and a portrait. New portraits go in `portraits.txt`, not in `art.py`: only the first sixteen
critters are drawn in code, because every one of those takes half a kilobyte of memory all the time.

**Ground with rules of its own** (v1.3). Most tiles are either floor or wall. These seven do
more:

| Tile | What it is | The rule |
|---|---|---|
| `z` | rest spot | Solid. Face it and press A: the critters with you are healed (not the box), as often as you like. A blackout still wakes you at the last clinic |
| `v` `<` `>` | one-way ledge | Walked into the way it points (south, west, east), you hop over it onto the cell beyond. From every other side it is a wall, so there is no way back up |
| `L` | lock | A wall until what its `lock` line needs holds. Walk into it then (or press A) and it opens for good: it stays open when you come back, after a save, and if what it needed is lost again |
| `:` | dark floor | Floor nobody steps onto without the lamp: the flag `lamp`, which a tree gives with `+lamp`. Someone already in the dark can always walk out |
| `w` | low ground | Floor, and the short way across. While the map's `flood` condition holds it is running water: stepping at it asks "Turn back?". Yes costs nothing, no costs HP and you stay where you are. A flood that starts while you stand in the wash drags you to the last dry cell and costs HP |

What to keep in mind when drawing them:

- A ledge needs floor on both sides, and whatever is below it needs its own way out: the check
  refuses a ledge that drops the courier into a pit.
- Low ground may be the short way but never the only way: the check floods the map and refuses a
  place that is cut off, and a way in that lands on low ground (the game never loads you into
  water, so the flood would not come for someone walking in there).
- No way in may land on dark floor: whoever walked in there would be in the dark without the
  lamp. The check refuses it. (Should the lamp ever be lost in the dark, the game lets the courier
  walk on, so nobody is held there.)
- A lock can stand on a way out: the door is locked first and leads somewhere once open. A gate
  on a `warp` (`needs` under the warp) does the same without a tile of its own; use a lock when
  the door should look shut, or when it shuts off part of the same map.
- Wild critters are still met in scrub only, and trainers see across dark floor and low ground
  but not across a ledge, a lock or a rest spot.

```bash
python3 tools/map_check.py                    # check every map (also run by check.sh)
python3 tools/map_check.py --list             # every map on one line: size, people, ways out
python3 tools/map_check.py --show "Route 73"   # one map drawn in text, with its people and ways out
python3 tools/map_check.py draft.txt          # check a maps file that isn't in the game yet
```

The check names the line of every mistake it finds: rows of different lengths, tiles that don't
exist, an 11th kind of tile, a way out that lands in a wall, on a person or on another way out, a
map nothing leads to, people, critters, moves, items, looks and Field Notes that don't exist, wild
weights that don't add up to 100, a condition that names a number, faction or trainer the game
doesn't have, a line written twice under one person, a terminal's list that `talk.txt` doesn't
have, anything on a map that can't be walked to from its ways in, a lock line with no lock tile
under it or with an open tile nobody can walk on, a ledge that drops you where nothing leads back
out, a way in that lands on a lock, on dark floor or on low ground, and a place that a flood cuts off. Warnings
(the check still passes) are for lines over 24 characters, a road with no way back, a gate that
says nothing, a flag that nothing sets, a bark longer than one page or without a tree, a list for
a terminal on a map that has no terminal tile, a lock tile with no line, a ledge with no floor to
start from or land on, dark floor while nothing in the game gives the lamp, a `flood` line on a
map with no low ground, and someone standing on low ground. For a wild critter it refuses a second
critter or a team beside it and a `back` line with nobody to come back, and it warns about a
`reward` or `heals` line under one and a `caught` line under a person. A critter in the way does
not shut off what lies behind it: it can be beaten.

### Painting a map, start to finish

`tools/map_painter.html` paints the rows of a map with the game's own tiles, so nobody has to
count characters, and writes the block. It works offline and sends nothing anywhere. The map you
are on is kept in the browser, so closing the page loses nothing.

1. Open `tools/map_painter.html` in a browser (double-click it). Press **Open maps.txt or a saved
   block** and choose `apps/dbound/maps.txt`: the **Map** list then holds every map of the game.
   To work on one block only, paste it into the box under that and press **Open what is pasted**.
2. For a new map, set **wide** and **high**, pick the tile it is made of and press **New map**,
   then type its name. With a file open, the new map joins it at the end.
3. Paint. Pick a tile, then **Pencil**, **Fill** or **Box**. **Pick tile**, or a right-click,
   takes the tile under the pointer. **Undo** and **Redo** are Ctrl+Z and Ctrl+Y. **Resize** keeps
   what is painted and gives new cells the chosen tile. The line under the map reads the cell
   under the pointer, with its position as the lines want it: `(6, 0)`.
4. The lines of the block that are not rows are typed in the two boxes on the right, as described
   above. What stands on a cell is marked on the map: P a person, C a wild critter, W a way out,
   I an item, S a sign, L a lock line. **Add at a cell** writes a first line for the cell you
   click, to finish by hand (a lock and a sign get their tile with it), and **Find a cell's line**
   selects the line of a mark.
5. Under the map the painter counts the kinds of tile (10 at most, the border and what locks open
   to included) and the size of the block (4096 bytes at most), by the check's own rules.
6. **Copy the block** and paste it into `maps.txt` over the old block of that name, or at the end
   with a blank line before it. With a file open, **Save all the maps** writes the whole file
   with every change in it; a map that was not touched is written exactly as it was. A `*` in the
   list marks a map with changes. **Bring back the map from before** undoes the last New map or
   Open.
7. `python3 tools/map_check.py` (for a saved file, `python3 tools/map_check.py path/to/maps.txt`
   before it replaces the old one), `python3 tools/make_index.py` (the game still runs without it, but
   starts half a minute later), then `tools/check.sh`. The painter draws; the check is what
   finds a way out that leads nowhere or a person in a wall. A block saved by itself can be
   opened again later, but it can't be checked alone: its ways out name maps it doesn't hold.

The page carries its own copy of the tiles. After adding or redrawing a tile (`data.TILES`,
`art.py`), run `python3 tools/map_check.py --painter` to bring it up to date; the tests say so
when it is behind. `tests/test_painter.py` drives the page in a real browser where node and
Playwright are installed, and skips those tests where they are not.

### What a critter learns

`apps/dbound/learn.txt`, one line a critter in the critter log's order: `Gilla: 1 Tailsweep, 1 Hide Up, ...`, a level
and a move each. The game packs it into half a kilobyte when it starts; `data.learnset(species)` reads it. Run
`python3 tools/balance_sim.py --targets -n 2400` after a change.

## Renaming

```bash
python3 tools/rename.py --list                          # every name, by kind
python3 tools/rename.py Glowrat Dimmouse                # what would change; nothing is written
python3 tools/rename.py Glowrat Dimmouse --apply        # do it
python3 tools/rename.py "Peebles" Saltpan --apply --docs   # README and docs too
tools/check.sh
```

It changes whole words only, with the same capitals, in the game, its text files, the tests and
the tools. Saves are never edited. Instead, a renamed critter, move, item or map is added to
`data.ALIASES`, and the game maps old names as it loads a save, so saves from before the rename
(and the playtest fixtures) keep loading. Lowercase ids (a person's id, tree names) are code
and stay as they are. Rename one name at a time and run the checks after each. A name can't hold
a `_`: `maps.txt` writes a space that way.

## Dialogue

```bash
python3 tools/talk_check.py                         # check every tree (also run by check.sh)
python3 tools/talk_check.py --play pip --caps 100  # play one in the terminal
python3 tools/talk_check.py --play vex_after --karma 5 --rep town=3 --choose 4
python3 tools/talk_check.py --play inbox --flags beat:vex   # a list: what shows, what is hidden
python3 tools/talk_check.py --ending --flags vex_robbed --karma -5   # preview an ending
python3 tools/talk_check.py --outline vex_after     # every node, condition and link
python3 tools/talk_check.py --script > SCRIPT.md    # all the game's writing in one file
```

The check finds: broken links and unreachable nodes, choice labels that don't fit, too many
choices, unknown items, factions, notes, sounds and effects, flags that are read but never set,
New Game+ memories nothing records, non-ASCII text, trees nobody uses, people who name a tree that
doesn't exist, and an ending that never unlocks New Game+. In a list (the dex's `@inbox` and
`@jobs`, a terminal's) it finds entries that name no tree or another list, a who or an about-what
too long for its row, and a look that doesn't exist. For jobs it finds an effect or a flag that
names a job `@jobs` doesn't have, a job nobody gives out and a job that can never be finished. It
also reads each block back the way the game does, so what you check is what the PicoCalc reads.

State for `--play` and `--ending`: `--flags a,b --karma N --caps N --ng N --lead LV
--rep town=3,raiders=-2 --items Stim=2 --counters lose=3,lost:vex=1 --past karma=5`.

## Saves

`python3 tools/evaluate_save.py <save.json>` now also reports the courier's karma and standing,
the story choices made, the jobs taken and how each stands, what New Game+ will remember, and
whether the ending was reached. It counts the rests at rest spots beside the visits to Doc, and
checks every opened lock (the flag `open:<map>:<x>:<y>`) against the map. Saves
from v1.0 and v1.1 still load; the next save upgrades them to format v3.

## Contracts: `contract.txt`

`@places`: `[beat:<who you have beaten there>] map | near where`, in the order the game goes (later ones come up more
often). The map must be open country (a `rate` above 0, not `indoor`). `@wanted` and `@parcel`: what the office reads out,
with WHO for the name, then `|` and what they say to you. `@beast`: what the office reads out `|` the name people gave it
(16 characters at most). `@names`: who it can be. `tests/test_contract.py` checks all of it.
