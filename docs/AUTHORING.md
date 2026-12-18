# Authoring tools

Tools for people making Dustbound's content: characters, names and writing. They need only
Python 3 (no packages) and, for the sprite editor, a web browser. Run them from the repository
folder. `tools/check.sh` runs the checks of all of them, so a broken file never reaches the card.

| Tool | For |
|---|---|
| `tools/sprite_editor.html` | Drawing critter portraits and character looks in the browser |
| `tools/art_tool.py` | Bringing art in and out of the game (text blocks and PNGs), checking it, a contact sheet |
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
`@look:kid` (Wren) and `@look:stranger` are the first two.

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
   it: `"look": "<name>"` on a person in `data.py`. A **new critter** needs its `data.SPECIES`
   entry and a place in `data.DEX`.
6. `python3 tools/art_tool.py check`, then `python3 tools/art_tool.py sheet` to see everything on
   one sheet, then `tools/check.sh`. Copy `portraits.txt` to the card with the rest of `dbound/`.

Any paint program works as well: export a PNG with `art_tool.py export ... --png`, draw over it at
any whole-number scale, and import it. Colours snap to the nearest shade; transparent or pure
magenta pixels are see-through. `art_tool.py remove critter <name>` puts the built-in art back.

## Renaming

```bash
python3 tools/rename.py --list                          # every name, by kind
python3 tools/rename.py Glowrat Dimmouse                # what would change; nothing is written
python3 tools/rename.py Glowrat Dimmouse --apply        # do it
python3 tools/rename.py "Dry Wells" Saltpan --apply --docs   # README and docs too
tools/check.sh
```

It changes whole words only, with the same capitals, in the game, its text files, the tests and
the tools. Saves are never edited. Instead, a renamed critter, move, item or map is added to
`data.ALIASES`, and the game maps old names as it loads a save, so saves from before the rename
(and the playtest fixtures) keep loading. Lowercase ids (a person's `"id"`, tree names) are code
and stay as they are. Rename one name at a time and run the checks after each.

## Dialogue

```bash
python3 tools/talk_check.py                         # check every tree (also run by check.sh)
python3 tools/talk_check.py --play wren --caps 100  # play one in the terminal
python3 tools/talk_check.py --play vex_after --karma 5 --rep town=3 --choose 4
python3 tools/talk_check.py --ending --flags vex_robbed --karma -5   # preview an ending
python3 tools/talk_check.py --outline vex_after     # every node, condition and link
python3 tools/talk_check.py --script > SCRIPT.md    # all the game's writing in one file
```

The check finds: broken links and unreachable nodes, choice labels that don't fit, too many
choices, unknown items, factions, notes, sounds and effects, flags that are read but never set,
New Game+ memories nothing records, non-ASCII text, trees nobody uses, people who name a tree that
doesn't exist, and an ending that never unlocks New Game+. It also reads each block back the way
the game does, so what you check is what the PicoCalc reads.

State for `--play` and `--ending`: `--flags a,b --karma N --caps N --ng N --lead LV
--rep town=3,raiders=-2 --items Stim=2 --counters lose=3,lost:vex=1 --past karma=5`.

## Saves

`python3 tools/evaluate_save.py <save.json>` now also reports the courier's karma and standing,
the story choices made, what New Game+ will remember, and whether the ending was reached. Saves
from v1.0 and v1.1 still load; the next save upgrades them to format v3.
