# Writing for Dustbound: a guided outline

Every line of writing in the game today is a placeholder. This guide is how the real writing goes
in: what to decide first, how each kind of text works, the limits the PicoCalc screen sets, and how
to check your work before it reaches the device. Work through it in order the first time.

The tools it mentions are described in [AUTHORING.md](AUTHORING.md).

## 1. The limits (read these first)

| What | Limit | Checked by |
|---|---|---|
| A row of text | 24 characters. Longer lines wrap at a space by themselves | `talk_check.py` warns about a single word over 24 |
| A page | 2 lines. The player presses A for the next page | |
| A dialogue line | Any length, but each line starts a new page. Aim for 1 or 2 pages (up to about 48 characters) | |
| A choice label | 36 characters, 4 choices at most | `talk_check.py` (error) |
| A bark (the line a person hails the courier with, at the top of their page) | 1 page: 2 lines of 24 | `map_check.py` warns |
| An entry of a list (MESSAGES on the dex, a terminal) | Who: 18 characters. About what: 27. Both together: 32 | `talk_check.py` (error) |
| A job's name | 24 characters | `talk_check.py` (error) |
| Fixed lines in `maps.txt` (signs, plain NPC lines) | 24 characters each | `talk_check.py` warns |
| Critter log entry | About 96 characters (2 lines of 48 on the summary screen) | |
| Field Note | 1 to 6 lines of 24, and a real public source | `tests/test_notes.py` |
| Names | Critters up to 10 characters, items up to 12, people up to 14 fit every screen | |
| Characters | Plain ASCII only: straight quotes `'` and `"`, three dots `...` not an ellipsis, no dashes longer than `-` | `talk_check.py` (error) |
| Audience | About age 10 and up: no gore, and first aid only as far as the public is taught (ROADMAP D8) | review |

## 2. Decide the world before the words

Fill in this worksheet before writing a single line. Keep it in this file, under section 2, so
every writer works from the same page.

**Setting (placeholder today: the Mojave, years after a war, critters and couriers).**
- Where and when is it? What happened to the world?
- What does an ordinary day look like in a town? What is scarce?
- What are critters to people: pets, tools, wildlife, danger?

**Tone.** Pick three words and one sentence of example dialogue that sounds right. The placeholder
tone is dry, sun-baked and kind under the surface: "Keep your canteen full."

**Factions.** The game tracks standing with each faction in `data.FACTIONS`. Today: `town`
(Peebles), `tinroof` and `raiders`. For each faction, write who they are, what they want from the courier,
what pleases them and what angers them. A new faction is one line in `data.FACTIONS`.

**Places.** One paragraph each for Peebles, Route 41, Brush Creek, Route 73 and Hillsboro (with the
rooms behind their doors: the two clinics, the Trading Post, Hillsboro's store and Pip's house), plus
every place in the roadmap's drops (B: the underground, C: the raider fort).

**Glossary.** Words the world uses (caps, Snare, Stim, courier, scrub...). Rename anything with
`tools/rename.py` (see AUTHORING.md) so the change reaches every file and old saves keep loading.

## 3. A sheet for every character

Copy this for each person. The cast today is in the table below it.

```
NAME:            (14 characters or fewer)          ID: (lowercase, never shown, never renamed)
WHERE:           map, and where they stand          LOOK: art.LOOKS name (AUTHORING.md for new ones)
ROLE:            what they do in the story
VOICE:           three words, and one sample line
WANTS / FEARS:
KNOWS:           what they can tell the courier
KARMA:           how they treat a good courier (karma >= 4) and a bad one (karma <= -4)
STANDING:        which faction they belong to, and how that colours what they say
CONSEQUENCES:    the flags their choices set, and where those flags pay off later
NEW GAME+ ECHO:  what they remember (past:<x>) when the road is walked again
```

| Person | Where | Dialogue | Choices it records |
|---|---|---|---|
| Old-timer | Peebles | `@oldtimer` | `oldtimer_water`, `echo:kind_to_elder` |
| Pip (a kid) | Peebles | `@pip` | `pip_helped` or `pip_refused` (and their echoes); the job `pup` |
| Pip's pup | Pip's House, then beside Pip | a fixed line in each place | nothing: it is hurt until `pip_helped` |
| Digger Cole (Pip's father) | Pip's House | `@cole` | `cole_thanked`, `echo:cole_thanks`; he reads `pip_helped` and `pip_refused` |
| Hauler Hale | Clinic, then Peebles | a fixed line in each place | nothing: he is back on his feet once Vex is beaten |
| Trapper Nell | Trading Post | a fixed line (how to snare) | |
| Mayor Volta | Hillsboro, boss | `@volta`, `@volta_after` | before the fight `volta_why` and `volta_pressed` (`echo:pressed_volta`); after it `volta_kept`, `volta_stepped` or `volta_shaken` (and their echoes); her tree ends in the ending |
| Pumphand Rusk | Hillsboro | `@rusk` | `met_rusk`, `pump_talk`; he reads how Volta's story ended |
| Dot (a kid) | Hillsboro | a fixed line that changes with Volta's story | |
| Medic, Gran Tully | Hillsboro Clinic | code as for Doc; a fixed line; `@tinclinic_log` on the terminal | |
| Trader, Carter Brandt | Hillsboro Store | code as for the Clerk; a fixed line | |
| Stranger | Peebles, New Game+ only | `@stranger` | reads the last run's echoes |
| Doc | Clinic | code: `app.py` (starter, heal, notes, gifts); `@census_desk` on the Clinic's terminal | the job `census` |
| Clerk | Trading Post | code: `app.py`, `menus.py` | |
| Drifter Sal | Route 41, trainer | `@sal`, `@sal_after` | `echo:paid_sal` or `echo:scared_sal`, or a fight |
| Prospector Moe | Route 41, trainer | fixed `before` lines, `@moe_after` | `moe_helped` |
| Boss Vex | Brush Creek, boss | `@vex`, `@vex_after` | `vex_exiled`, `vex_robbed`, `vex_redeemed` or `vex_tried` |
| Scout Wren | Route 73, trainer | `@wren`, `@wren_after` (the aimed-shot lesson) | nothing; beating her sets `aim` and raises Hillsboro's standing |
| Mechanic Bo | Route 73, trainer | `@bo`, `@bo_after` | `echo:outread_bo` (four Field Notes talk him out of the fight), `bo_told`, `pump_talk` |
| Hermit Ines | Route 73, trainer | `@ines`, `@ines_after` | karma for manners, `ines_told`, `pump_talk`, `ines_fed` (`echo:fed_ines`) |

Storm season (v1.4) added these. Their trees, jobs and flags:

| Person | Where | Dialogue | Choices it records |
|---|---|---|---|
| Baker Bea, Tam | Peebles, Route 41 | `@bea`, `@tam` | the job `stayput`: `tam_spot`, `tam_found` or `tam_alone` |
| Keeper Sol | Cistern | `@sol` | ends `waterrun`; gives the whistle if `stayput` failed |
| Clerk Nettie, Farmer Teo | Town Hall | `@nettie`; a fixed line | the job `ledger`: `ledger_out`, `ledger_sold` or `ledger_burnt` |
| Gatehand Odell, Line Rider Juno | East Fork, Spillway | `@odell`, `@juno` | nothing: they explain the three roads |
| Lineman Hob, Linewoman Fern | Culvert, Linemen's Cut (the sheltered roads) | `@hob`, `@fern` and `_after` | `hob_gift`, `fern_gift` |
| Pumphand Ada | Waterworks | `@ada`, the valves `@valve_*`, `@works_log` | `v1`, `v2`, `drained` |
| Old Brine | Deep Tank, boss | `@brine` | `passed:brine` (`echo:freed_brine`), or a fight |
| Driver Moss, Old Hatch, Birdie | Hilltop Camp | `@moss`; fixed lines | |
| Assistant Pell | Pell's Place | `@pell`, `@relay_ask` in MESSAGES | the radio; the job `relayline` |
| Operator Quill | Relay Room, boss | `@quill`, `@quill_after` | `passed:quill` (`echo:freed_quill`), or a fight; then `quill_open`, `quill_left` or `quill_sold` (until v1.5 this played the ending) |

The underground (v1.5) added these:

| Person | Where | Dialogue | Choices it records |
|---|---|---|---|
| Wayfinder Nim, Glazier Una | River's Edge, Glass Gate | `@nim`, `@una` | nothing: they explain the three roads |
| Runner Dace | Bone Lick, then the Caravan Ring | `@dace` | the job `pan`: done (`echo:saved_dace`) or failed (`echo:left_dace`) |
| Auntie Reth, Old Miner Bram, Ladderman Isk | the sheltered roads | `@reth`, `@bram`, `@isk` and `_after` | `reth_gift`, `bram_gift`, `isk_gift`; each teaches the next boss's rule |
| Drover Gorse, Cook Juke, Teal | Caravan Ring | `@gorse`; fixed lines | |
| Caravan Master Sura | Sura's Tent, boss | `@sura`, `@sura_after` | `passed:sura` (`echo:sura_letter`: Quill's letter, and Dace brought home), or a fight; then `sura_both`, `sura_eyes` or `sura_paid` |
| Chief Marrow | Command Post | `@marrow` | the jobs `cracks` and `doors`; the shake in the middle of her first words |
| Lampmaker Orla | Felicity, then her house | `@orla` | the job `gasleak` |
| Potter Marit, Joiner Wen, Granny Ode | Felicity | `@marit`, `@wen`, `@ode` | `door_marit` (`marit_pots` or `marit_left`), `door_wen`, `door_ode` |
| Linnet and Peep the bat | Felicity, Mine Level 1 | `@linnet`, `@peep` | the job `canary`: `echo:found_peep` or `echo:freed_peep` |
| Shift Boss Dell | Mine Level 1, boss | `@dell`, `@dell_after` | `passed:dell` (four props counted), or a fight; then `dell_up`, `dell_told` or `dell_left` |
| Medic Imre | Clinic Tent | `@imre`, `@below_call` in MESSAGES | the job `below` |
| Ansel, Bettany, Cobb | Flooded Level, Mine Level 2 | `@ansel`, `@bettany`, `@cobb` | `out_a`, `out_b`, `out_c`; the third to come out ends the job, whoever it is |
| Foreman Brack | Deep Vein, boss | `@brack`, `@brack_after` | `passed:brack` (all three home), or a fight; then `brack_shut`, `brack_shared` or `brack_sold` (until v1.6 this played the ending) |

Raider country (v1.6) added these:

| Person | Where | Dialogue | Choices it records |
|---|---|---|---|
| Lineboss Alda, Scrap Scout Rill | Ash Gate, Smelter Fork | `@alda`, `@rill` | nothing: they explain the three roads |
| Lineman Kit | Fire Road | `@kit` | `wire_seen` |
| Old Hand Lorne, Fixer Zeb | the sheltered roads | `@lorne`, `@zeb` and `_after` | `lorne_gift`, `zeb_gift`; each teaches the next boss's rule |
| Teacher Amity | Schoolhouse, `@green_call` in MESSAGES | `@amity` | the jobs `early` and `smoke` |
| Orchardist Abel, Weaver Hattie, Old Bas | Lastgreen | `@abel`, `@hattie`, `@bas` | `ready_abel`, `ready_hattie`, `ready_bas` |
| Medic Rowan | Packing Shed | `@rowan` | the note on burns, once |
| Warden Embry | Lookout, boss | `@ash`, `@ash_after` | `passed:ash` (all three houses ready: `echo:ash_ready`), or a fight; then `ash_watch`, `ash_teach` or `ash_away` |
| Drifter Sal, Collector Grice | Barter Row, `@sal_call` in MESSAGES | `@sal_debt`, `@grice` | the job `salsdebt`: `echo:paid_debt`, `echo:fought_sal` or `echo:sold_sal`; the first two give `sal_key` (the back fence) and bring Sal back to Route 41 |
| Keeper Ilse | Barter Row | `@ilse`, the tags `@tag_*` | the job `tags`: `echo:read_tags` or `echo:sold_tags` |
| Watchman Dov | Bunkhouse | `@dov` | the job `lights` |
| Quartermaster Rook | The Crusher, boss | `@rook`, `@rook_after` | `passed:rook` (raider standing 3+, or 2000 caps: `echo:rook_even`), or a fight; then `rook_trade`, `rook_out` or `rook_deal` (until v1.7 this played the ending) |

The fort (v1.7) added these:

| Person | Where | Dialogue | Choices it records |
|---|---|---|---|
| Carter Wynn, Stable Hand Merle | Rust Road, Parade Ground | `@wynn`, `@merle` | nothing: they explain the three roads |
| Old Drummer Ansa, Baker Osric | the sheltered roads | `@ansa`, `@osric` and `_after` | `ansa_gift`, `osric_gift`; each teaches the next boss's rule |
| Mason Reed | Gate Camp | `@reed`, `@proof_board` on the terminal | the job `proof`: `p_wall`, with `p_count` (Rook's count on Barter Row's terminal) and `p_cellar` (The Cellar); `echo:hung_papers` or `echo:cinder_read` |
| Widow Sanna | Gate Camp, `@fort_call` in MESSAGES | fixed lines | nothing: her sons are in the Stockade until Cinder is beaten |
| Listener Noor, Posy | Aid Tent, Gate Camp | `@noor`, `@posy` | the note on stress; `posy_heard` (`echo:sat_with_posy`) |
| Lieutenants Harrow and Sabine | Fort Yard | `@harrow`, `@sabine` and `_after` | `passed:harrow` (Rook stopped paying), `passed:sabine` (Lastgreen is ready), or a fight |
| Lieutenants Crowe and Maddox | Fort Yard | fixed lines | nothing: they fight |
| Cook Barnaby | Mess Hall | `@barnaby` | the job `cold`: `cold_box`, then `echo:cold_box` or `echo:bad_soup` |
| Medic Adair | Stockade | `@adair` | the job `drops`: `drops_clear`, then `echo:eight_drops` or `echo:boiled_barrel` |
| Captains Vane and Holt | Gatehouse, boss | `@vane`, `@vane_after`, `@holt` | `passed:vane` (both lieutenants walked home), or a fight; then `vane_gate`, `vane_home` or `vane_mine` |
| Marshal Cinder | War Room, boss | `@cinder`, `@cinder_after` | `passed:cinder` (raider standing 5+: `echo:cinder_heard`; or the three papers: `echo:cinder_read`), or a fight; then `cinder_broken`, `cinder_peace` (raider standing 2+, or a good breakfast, or the papers on the nail) or `cinder_led` (karma -3 or less), and the ending |
| Old-timer, and what the riders left | Peebles, `@raise_call` in MESSAGES | `@ruin` | the job `raise`: `raise_clear`, then `raise_reed`, `raise_wen`, `raise_hands` (free from friends, paid from strangers), then `raise_same` or `raise_open` |

The crater (v1.8) added these. All of it opens when Marshal Cinder is beaten:

| Person | Where | Dialogue | Choices it records |
|---|---|---|---|
| Picturist Fay | Crater Camp, `@crater_call` in MESSAGES | `@fay`, `@lens_far`, `@lens_near` | the job `photo`: `met_fay`, `pic_far`, then `echo:kept_picture` or `echo:sold_picture`; the note on wild animals |
| Keeper Bess | Blockhouse | `@bess` | `bess_drill`; the note on a radiation alarm |
| The Glass Queen | Queen's Hollow, boss | `@queen` | `passed:queen` (with the far picture in the bag: `echo:left_queen`), or a fight: `queen_beat`, or `queen_home` if she is snared |
| The Long Shadow, Mother Magpie | South Trail, Crater Rim; `@crater_board` on the camp's terminal | fixed lines | `hunt_s`, `hunt_m`, and `hunt_q` for the Queen once more |
| Mayor Volta | Hillsboro, `@volta_call` in MESSAGES | `@volta`, `@volta_after` | `volta_again` (only if she kept her chair), then `volta_steps` while she is on them, and `volta_vote` |
| Stranger | Peebles, New Game+ | `@stranger`, `@mail_a` to `@mail_d` on four terminals | the job `mail`: `mail_peek` if any letter was read; `echo:mail_sealed` or `echo:mail_read` |
| Last Courier | Peebles, New Game+ | `@shade`, `@shade_after` | `passed:shade` (the karma of both runs lies in the same band: 4 or more, -4 or less, or between: `echo:same_road`), or a fight against the last run's party |

The clinic's terminal in Peebles has two more entries after the ending: `@truth` says that the Field Notes are real,
and `@again` tells the ending as the save stands now.

**The pump bill.** Bo, Ines and Rusk each know a piece of how Volta
prices water, and hearing any of them sets `pump_talk`. That opens one more thing to say to Volta
before her fight ("Folks say the pumps are paid for."), which sets `volta_pressed` and changes one
line of hers afterwards. The Well Ledger (Clerk Nettie, v1.4) pays it off: `pump_talk` opens the
question, Ines hands over the book, and `bo_told` is the second witness. The terminals in Hillsboro (`@pump_log`, `@tinclinic_log`) count the same cups.

## 4. Writing a conversation

### Where a conversation plays

No conversation opens over the map or over a battle. Every tree plays on its own page of the dex:
who is talking and their portrait at the top and the words below, eight rows to a page. Since v1.9
that goes for everybody's plain lines and for story pages too (a dark page with a title); the small
box over the map is only for signs, finds and notices.

**What a choice could lead to.** Under every choice the game writes what picking it does next: karma,
standing, caps, items, a fight, a job, "Remembered" (an `echo.`), and how the courier stands against
a `{check}` ("Field Notes 1/3"). It reads this off the tree's own effects, up to the next choice
(`talk.hints`), so there is nothing to write and it is never wrong. A choice that does nothing but
talk says "Just talk". Put an effect behind one more choice when it should come as a surprise.

- **On the road** a person opens with one short thing, their **bark** (`bark` in `maps.txt`),
  and then the dex opens with their tree. A person with something new to say can carry a small
  speech bubble over their head (`mark` in `maps.txt`).
- **B at a choice leaves the conversation for later.** Nothing is lost: the person keeps waiting,
  and the tree starts again from its first node next time. So write every tree to be safe to start
  twice: put what must happen once behind a flag (`[met_pip] -> again`). A trainer who stopped the
  courier wants an answer first, and so does the ending: B does nothing there.
- **MESSAGES** is the dex page for people who want a word and aren't standing in front of the
  courier: a boss after the fight, an office, a stranger. A new message chimes on the map and the
  top bar counts the unread ones (`MSG 2`). It can be answered anywhere outside battle.
- **Terminals** keep what a place has to say: notices, logs, the people of the town. A terminal
  lists them under its first line, the critter storage.

MESSAGES and every terminal are **lists** in `talk.txt` (below, "Lists").

### The workflow

1. **Outline the beats** in plain words: why the courier talks to them, what they want, the 2-4
   ways the courier can answer, and what each answer changes.
2. **Write the tree** in `apps/dbound/talk.txt` (format below). Start each line with the speaker,
   `Pip: ...`, so pages stay clear when the speaker changes.
3. **Check it**: `python3 tools/talk_check.py`. Fix every error; read every warning.
   Then `python3 tools/make_index.py`: it notes where each block starts, so the game starts quickly.
4. **Play it in the terminal** with the state you want to test:
   `python3 tools/talk_check.py --play pip --caps 100 --karma 3`. Add `--choose 2,1` to replay a path.
5. **See its shape**: `python3 tools/talk_check.py --outline pip` lists every node, condition and link.
6. **Hook it up**: in `maps.txt`, give the person `talk @<tree id>` (or `before` / `after` for a
   trainer) and a `bark`. A person who should only appear later gets `if <condition>`
   ([AUTHORING.md](AUTHORING.md), "Maps"). A tree nobody stands next to goes on a list instead:
   `@inbox` for the dex, or a terminal's list.
7. **Run `tools/check.sh`**, then play it on the PicoCalc.

### The format

```
@pip                                  a tree; its id is what maps.txt names
=start                                 a node (the first node is where it starts)
[pip_helped] -> thanks                a goto, taken only when the condition holds
Pip: My Yipper pup got stung.         a line of text
[past:helped_pip] Pip: Have we met?  a line shown only when the condition holds
-> ask
=ask
> [has.Antidote] Take my Antidote. -> give         a choice shown only when it holds
> {notes>=3} [Notes] Keep it still. -> calm | nocalm   a check: always shown; pass | fail
> Sorry, kid. Not my problem. -> refuse              a plain choice
=give
! take.Antidote karma+2 rep.town+1 +pip_helped echo.helped_pip   effects
Pip: Thank you!
```

A node with no goto and no choices at its end finishes the conversation. Choices always end their
node. Lines starting with `#` are comments.

**Conditions** (all words must hold; `a|b` is either; `!a` is not):

| Write | Holds when |
|---|---|
| `met_pip` | the flag is set. Flag names never contain a `.` |
| `karma>=3`, `caps<50`, `lead>=8`, `party>=2`, `dex>=6`, `notes>=4`, `ng>=1` | the number compares (`> < >= <= = !=`) |
| `rep.town>=2` | standing with a faction from `data.FACTIONS` |
| `sky=2`, `kit>=5` | the weather once `storms` is set (0 clear, 1 warning, 2 storm), and how many different go-bag items are carried (Canteen, Lamp, Whistle, Radio, Med Tin) |
| `has.Antidote`, `has.Super_Stim>=2` | items in the bag (a space in a name is written `_`) |
| `n.lost:vex>=1`, `n.blackouts>=3`, `n.win>=10` | a counter from the save (`evaluate_save.py` lists them) |
| `tier.vex`, `tier.vex>=2`, `tier.volta=1` | the tries a trainer's first defeat took: 1, 2, or 3 for three or more; 0 (so `tier.vex` alone is false) while they stand. Roads out of a boss's town open by it |
| `past.karma>=4`, `past.lose>=3` | New Game+: the last run's karma, win, lose, caught, dex, notes, t (seconds) |
| `past:helped_pip` | New Game+: the last run set `echo.helped_pip` |
| `beat:sal`, `own:Gilla`, `seen:Rattler`, `note:heat`, `boss`, `end` | flags the game sets itself |
| `job:census`, `done:census`, `fail:census` | the job was taken, is finished, has failed ("Jobs", below) |

**Effects:**

| Write | Does |
|---|---|
| `+flag`, `-flag` | set or clear a flag. `+lamp` is the one the ground reads: with it the courier can walk on dark floors ([AUTHORING.md](AUTHORING.md#maps)) |
| `karma+2`, `karma-1` | move karma |
| `rep.town+1`, `rep.raiders-2` | move standing with a faction |
| `caps+50`, `caps-30` | caps (never below 0) |
| `give.Stim`, `take.Antidote` | an item in or out of the bag |
| `count.<name>` | add 1 to a counter in the save |
| `echo.<name>` | remember something for New Game+ (becomes `past:<name>`) |
| `job.census`, `done.census`, `fail.census` | take, finish or fail a job of the `@jobs` list. The dex says so, once: "New job:", "Job done:", "Job failed:" and its name |
| `note.heat` | hand over a Field Note (shows its lesson, adds it the first time) |
| `fight` | the trainer who's talking starts the battle (trainer trees only) |
| `pass.brine` | a boss is settled without a fight: beaten, its flag set, its tier as if won now, and `passed:brine` remembers how |
| `hurt`, `sick` | every critter with you loses a quarter of its HP (an eighth with three go-bag items), or the first is poisoned |
| `go.Hillsboro:6:9:up` | the courier wakes up in another town: map (`_` is a space), x, y, facing |
| `wake.The_Pen:3:9:up` | from now on a blackout wakes the courier here: map, x, y, facing |
| `join.Yipper:5`, `join.kin:5` | a critter joins for good, at that level and as much higher as the run's critters are. `kin` is a young one of the line that led the last run's party. It counts as the starter |
| `heal`, `shop`, `starter`, `bank` | Doc's heal, the shop, the starter pick, the box at the Courier Office |
| `ending` | start the ending (ending.txt) |
| `title.Peebles`, `title.` | ending slides: a title card (`_` is a space), or back to the map |
| `sfx.item`, `jingle.heal` | a sound from `apps/dbound/wav/` |
| `legacy` | the run is finished: NEW GAME+ unlocks (the ending's last slide) |

A trainer whose `before` tree ends without `fight`, and without setting `+beat:<id>` (paying them
off, scaring them away), fights anyway, so a trainer can never be walked past by accident.

### Lists: messages and terminals

A list is a block of `talk.txt` whose lines each name a tree, who it is from and what it is about:

```
@inbox                                the dex's MESSAGES page (this name is fixed)
[beat:vex !vex_exiled !vex_robbed !vex_redeemed !vex_tried] vex_after | Boss Vex | What now, courier? | boss

@term_clinic                          a terminal's list: the map names it, "terminal term_clinic"
office_hello | Courier Office | Your dex and you
clinic_log | Clinic | Day 212
```

- The line is `[condition] tree | Who | About what | look`. The condition and the look are
  optional. Without a look the page shows a terminal instead of a portrait.
- An entry shows while its condition holds. A message that should go away once it is answered
  needs a condition that the answer ends, as Vex's does above. An entry with no condition stays.
- An entry is marked unread until it is opened once (the game sets the flag `r:<tree>`).
- A tree opened from a list has nobody standing there, so `fight`, `heal`, `shop` and `starter`
  do nothing in it. The checker warns.
- A map gets its terminal's list with one line, `terminal <list>`, and needs a terminal tile (`P`).
  A terminal with nothing to read opens the critter storage directly.
- See what a list shows for a given state: `python3 tools/talk_check.py --play inbox --flags beat:vex`.

### Jobs

A job is one line of the `@jobs` list and three effects. Everything else about it is ordinary
dialogue, so a job is offered, moved along, finished and failed from `talk.txt` alone.

```
@jobs                                 the dex's JOBS page (this name is fixed)
census | Doc | Doc's Census | doc     id | who gave it | its name | look

@census                               the job's own tree: what JOBS reads out when it is opened
[done:census] -> done
[dex>=8] -> report
Doc wants eight kinds of critter caught.
=report
Eight kinds caught. Report it at the terminal in Doc's clinic.
=done
Doc has your count on file.
```

- **Offer** it wherever a tree runs, with `! job.census`: a person on the road, a message, a
  terminal entry. The dex says "New job:" and its name, and JOBS lists it as OPEN.
- **Move it along** with what the game already keeps: flags, counters, items, the dex. The job's
  own tree says where it stands (`[dex>=8] -> report`), and anyone's lines can read the same
  conditions.
- **Finish** it with `! done.census` beside its reward (`give.Super_Stim`, `caps+100`,
  `karma+1`), or **fail** it with `! fail.census`. A job that has ended stays ended: a later
  `done.` or `fail.` does nothing. The other effects on that line still run, so put a reward in a
  node that a finished job can't reach again (`[done:census] -> done` at the top of the tree).
- **Conditions:** `job:census` (taken), `done:census`, `fail:census`. `[!job:census]` hides an
  offer once it is taken.
- JOBS lists the jobs taken, what is still open first. A job nobody has given out isn't shown.
- Give every job at least two ways to end, and leave a memory for New Game+ where it ends
  (`echo.census_done`).
- The checker stops on a job effect or flag whose id isn't in `@jobs`, and warns about a job that
  no tree gives out or that can never be finished.
- See the list for a state: `python3 tools/talk_check.py --play jobs`. Play a job's page:
  `python3 tools/talk_check.py --play census --flags job:census,own:Gilla`.

Thirty-nine jobs are in the game. From v1.3: Doc's Census (taken and reported at the Clinic's terminal)
and Pup's Sting (Pip in Peebles; refusing her fails it). From v1.4: The Go-Bag (Old-timer), Rat
Mess (Moe), Stay Put (Baker Bea), Loose Chain (Vex), Bo's Parts, Water Run (Doc), The Well Ledger
(Clerk Nettie), Bounty Board (Hillsboro's town hall), Sixteen Kinds (Doc) and Relay Line (Pell). From v1.5: The Letter (Quill), Down on the Pan (Runner
Dace), Count the Cracks and Three Doors (Chief Marrow), Smell of Gas (Orla), Little Bat (Linnet), Three Below
(Medic Imre) and Two Dozen Kinds (Doc). From v1.6: Go Early and The Clean Room (Teacher Amity), Sal's Debt (Drifter
Sal), Four Tags (Keeper Ilse) and Lights On (Watchman Dov). From v1.7: Two Thirds of What (Mason Reed), The Cold Box
(Cook Barnaby), Drops in a Barrel (Medic Adair), Thirty Kinds (Doc) and Raising Day (Old-timer). From v1.8: One Good Picture
(Picturist Fay) and Old Mail (the Stranger, New Game+). From v2.5, each leading to a
puzzle map: Lock Fourteen (Auntie Reth), Nine Wires (Assistant Pell), The Lamp Cellar (Lampmaker Orla), Cold Feet (Pot
Boy Wim), The Dug Way (Medic Adair), Grandmother's Room (Keeper Bess) and Seven Corners (six brass corners, one in each
of them, for the survey map on the Lost Platform).

### Patterns that work (in the spirit of classic open-world RPG conversations)

- **Hub and spokes.** Put the choices in their own node (`=ask`). Questions that only give
  information go back to it (`-> ask`); choices that decide something leave it.
- **Three kinds of answer.** Usually one generous, one neutral, one selfish or hostile. Give the
  hostile one a cost the player can see coming, and the generous one a cost too (caps, an item).
- **Checks, shown openly.** Put the requirement in the label, `[Lv7]`, `[Notes]`, `[Town]`, and
  give the failure its own scene. A failure should teach or cost something, not just say "no".
  Checks the game supports today: the lead critter's level, Field Notes found, karma, standing,
  caps and items.
- **Never a dead end.** Every conversation can be left, and nothing the player needs to finish
  the game is locked behind a single choice.
- **How big is a choice?** Karma: +-1 for a small kindness or meanness, +-2 for one that costs
  something, +-3 for a defining act (what to do with Vex). Standing moves the same way; a boss win
  is +3 for the town.
- **Remember, then pay off.** Set a flag now (`+moe_helped`) and change a later line, a later
  conversation or an ending slide because of it. The best consequences show up where the player
  doesn't expect them.

## The courier

The courier never dies. The world only ever believes it (Michael, 2027-01-02: "the world always believes they died. So
tragic hero is subverted and there's reason for new game+, lore wise"). The flaw stays: they can't stop. Every delivery
saves a town and costs them a place in it. The intro plants it ("only the one run"), Doc, Pip and the Old-timer ask
them home (`@home_1` to `@home_3`, counters `later` and `stayed`), the house that burns has their name on its door, and
Marshal Cinder says it to their face. `@ending3` turns it round: Peebles finds a coat, a hat and an empty bag in the
snow, and buries the coat. The courier is four miles off, asleep in a barn, and free, until somebody has a letter.

That is why NEW GAME+ exists. Years have gone by, roads don't stay mended, and names are handed down: there's always a
Vex, a Doc, a child with a sick pup. Nobody knows the courier's face, because they have all been to the funeral. From
the second run on a stone stands at Peebles' south gate (`@stone_gate`). The Last Courier (`@shade`) and the Gray
Courier are the one the world buried, a story with boots on, and never a ghost of somebody who died.

Choices change who is saved and who comes to the funeral. Never let a line say, as a fact, that the courier died or
will die: people may believe it and say it, and the telling may not.

## 5. Consequences and the ending

The ending is a set of slides in `apps/dbound/ending.txt`, written in the same format. Each slide
starts with `! title.Name` and picks its lines with conditions. After Marshal Cinder,
`@cinder_after` asks what becomes of his people and runs `ending`; `Peebles first` leaves the question waiting in
MESSAGES. The slides are three trees, `ending`, `ending2` and `ending3`: the game reads each in one piece, and
smaller pieces fit more easily in the PicoCalc's memory. The last slide runs `legacy`. Preview any outcome with
`python3 tools/talk_check.py --ending --flags vex_redeemed,pip_helped --karma 8 --rep town=6`.

What feeds the ending today:

| Arc | Decided by | Ending slide |
|---|---|---|
| Vex's fate | the `@vex_after` choice: exile, rob, redeem (karma 3+), trial (town standing 3+) | Boss Vex |
| Peebles | town standing (wins over raiders, kindness), raider standing (paid tolls) | Peebles |
| Pip | helped or walked past | Peebles |
| Field Notes | how many were found | Field Notes |
| Critters | critters caught; losing to Vex at least once; 3+ blackouts | Critters |
| The pan | Sura's question, Dace | The Pan |
| The mine | Brack's question, the three drillers, the three doors | Felicity |
| The Burn Line | the question to Embry, the three houses | The Burn Line |
| The Scrapyard | Rook's question, Sal, the tags | Barter Row |
| The fort (the three main endings) | the question to Cinder; Vane's question; the papers, the barrel, the soup | Rustgate |
| Peebles burned | Raising Day: the same house, or one for whoever needs it | Raising Day |
| The Glass Queen | fought, snared or left alone; the picture kept or sold | The Glass Crater |
| The last courier's letters | posted sealed or read | Old Mail |
| The last courier | fought, or the same road twice | The Courier |
| The courier | karma | The Courier |
| A road walked before | New Game+ | The Courier |

**Adding an arc:** name the flag(s), decide where the player sets them, decide where they pay off
before the ending (a line, a conversation), then add the lines to the right slide (or a new slide
before `=fin`). Wins and losses count too: every trainer can have `won` and `lost` effects in
`maps.txt`, and the save counts `lost:<trainer>` and `blackouts`. A wild critter that stands on
a tile has them as well, with `caught` for when it is snared. These lines can set and clear flags
and move a job along (`done.<id>`), so a hunt or a rematch is posted by a tree (`+hunt`) and
taken down by the fight (`-hunt`): [AUTHORING.md](AUTHORING.md#maps), "A wild critter on a tile,
and who comes back". Whoever is posted is there the next time the courier walks into that map.

## 6. New Game+: what waits for the next run

When the ending is saved, the title screen offers NEW GAME+. The new run starts fresh (no
critters, items or caps) with wild and trainer critters 2 levels higher per run (up to 6), and keeps:

- every `echo:<x>` flag of the last run as `past:<x>` (and every older `past:` flag);
- the last run's numbers as `past.karma`, `past.win`, `past.lose`, `past.caught`, `past.dex`,
  `past.notes` and `past.t`;
- Field Notes found and the critter log's "seen" marks.

**Each run begins somewhere else** (v3.0). The trees `again1` to `again5` open runs two to six, and from
the seventh on `again6` lets the player choose. Each puts the courier (`go.`, `wake.`) at the start of a
short act on maps of its own, gives them a critter (`join.`), and lets them out near Peebles past a boss:

| Run | Tree | Begins in | Boss | Comes out at |
|---|---|---|---|---|
| NG+1 | `again1` | the Drowned Works | Gault | Cistern |
| NG+2 | `again2` | The Pen | Roe | Brush Creek, east |
| NG+3 | `again3` | Claim Nine | the Grinder, a critter | Route 41, east |
| NG+4 | `again4` | Wagon Camp | Lotte | Brush Creek, west |
| NG+5 | `again5` | The Empty Town | Hollow | Clinic |

The maps are in the last section of `maps.txt`. Their doors open from outside too, once that run has come. Keeper
Sol and Boss Vex speak of the act's boss later.

The game also echoes on its own: `echo:starter:<species>` (the first partner) and
`echo:released:<species>` (critters let go at the terminal).

**Writing for it.** Record more than you use. An `echo.` costs a few bytes and nothing on screen,
so add one wherever a choice says something about the player, even when nothing reads it yet. Then
pay it off in small ways: a line of deja vu (`@oldtimer`), a character who treats you differently
(`@vex`), someone who only exists for returning players (`@stranger`, `if ng>=1`), a gift
(`give.`). Ideas waiting for writers: critters you released turning up "oddly tame"; Sal
remembering the toll you paid; Doc recognising a courier who was there for every Field Note.

## 6b. The acts (v3.1)

After Marshal Cinder the story goes on in acts. Each has a marked section in `maps.txt` and `talk.txt` (from
`# ---- act 1, ...` to `# ---- end of act 1, ...`), an opening with a title card (`title.ACT_1:_THE_FERRY`), a last scene
(`title.END_OF_ACT_1`) that sets `act1_end`, jobs, and bosses listed in `ACTS` of `tools/balance_sim.py`.
`tests/test_acts.py` has a bot play each act from the first map to the last scene.

| Act | Begins | People | What it decides |
|---|---|---|---|
| 1, The Ferry | `@hazel`, Ferry Stage, north of Queen's Hollow | Hazel, Nora, Jute, Calder, Enoch, Irma, Clyde, Beulah | `jute_rail`; `calder_end`; `town_water`, `mill_water` or `both_water`; `ferry_paid`, `ferry_sick` or `ferry_any`; `north_knew`; `answered` |
| 2, Three Short, One Long | `@eastgate`, East Road, after Act 1 | Maribel, Hush, Bartram, Ione, Lemuel, Tizzy, June (on line nine), Hank, Clement | `hush_sings`; `current_all` or `current_her`; `heard_south`, `heard_north`, `heard_ione`; `june_kind`, `june_true` or `june_song`; `ione_relieved`; `tape_all` or `tape_kept` |
| 3, Powder | `@floyd2`, Dairy Barn, after Act 2 | Floyd, Millie, Maxine, Vivian, Enid, Ambrose, Pru, Crane, Lavinia, Winona | `parcel_peek`; `pru_told`; `ambrose_end`; `powder_shut`, `powder_kept` or `powder_blown`; `mule_race` or `mule_stays`; `key_me`, `key_long` or `key_us`; `home_open` |
| 4, The South Bank | `@della1`, South Trail, after Act 3 | Della, Adah, Estelle, Cornelius, Cosima, Dorothea, the Dabney Sisters, Solomon, Lucinda, Prewitt | `bridge_free` or `bridge_watch`; `wall_bridge`, `wall_table` or `wall_door`; `letter_read`; `seed_sown`; `deeds_burnt` or `deeds_back`; `signed_courier`, `signed_name` or `signed_cross`; `bridge_up` |
| 5, The Hollers | `@tally`, Ridge Gate, after Act 4 | Elspeth, Eben, Merritt, Isom, Tibor, Ophelia, Ardith, Mabelle, Oma, Garrick, Strake, Lockwood | `said_win`; `pages_in` or `pages_out`; `stone_one` or `stone_two`; `strake_sent` or `strake_hired`; `ledger_burnt`, `ledger_read` or `ledger_paid`; `strike_on` |
| 6, Below | `@isom3`, The Long Wall, after Act 5 | Garrick, Tibor, Ozias, Leocadia, Pia, Astrid, Basil, Clementine, Benedikt, Tobit | `tibor_writes` or `tibor_up`; `ozias_back`; `clem_looked`; `train_ran`; `home_key`; `doc_told`, `doc_hid` or `doc_took` |
| 7, The Last Circuit | `@deathbed`, Maysville Clinic, after Act 6 | Della, Ott, Abram, eight stewards, Oriole, Cinder, Vex, Pip, Doc | `sandwich`; `pip_bag` or `pip_nobag`; `key_back`; `stayed_home` or `couldnt_stay` |

## 7. The other written pieces

| Piece | Where | Notes |
|---|---|---|
| Signs | `maps.txt`, a map's `sign` lines | 3 lines of 24. A sign can hand out a Field Note (`note`) |
| Plain NPC lines | `maps.txt`, `talk line\|line` | Fine for one-line townsfolk; anything with a choice is a tree |
| Trainer lines | `maps.txt`, `before` / `after`: lines, or `@tree` | `before` plays as they walk up |
| Critter log | `apps/dbound/dex.txt`, one block a critter | One or two short sentences; what a field guide would say |
| Items | `data.py`, `ITEMS`, last field | What it does, in plain words |
| Field Notes | `apps/dbound/notes.txt` and `data.NOTES` | Real lessons only, each from a checked public source in `tools/note_sources.py`; see [SURVIVAL.md](SURVIVAL.md) |
| Story intro, Doc, the shop, battle messages | `app.py`, `menus.py`, `fight.py`, `battle.py` | In code today. A writer edits the quoted strings only |
| Ending | `apps/dbound/ending.txt` | Section 5 |

`python3 tools/talk_check.py --script > SCRIPT.md` writes every piece above into one file for
reading, review or a table read. Edit the sources, not that file.

## 8. Replacing the placeholders: a checklist

- [ ] Section 2 filled in and agreed.
- [ ] Names: run `tools/rename.py --list`, decide each real name, rename with `--apply`, run `tools/check.sh`.
- [ ] A character sheet (section 3) for every person.
- [ ] Every tree in `talk.txt` rewritten, checked and played in the terminal.
- [ ] The ending's slides rewritten, and every arc previewed with `--ending`.
- [ ] Signs, critter log, items and the code strings rewritten.
- [ ] Field Notes checked against their sources again if their words changed.
- [ ] `tools/check.sh` passes, and a play session on the PicoCalc passes `evaluate_save.py`.
- [ ] The placeholder notice removed from README.md and the top of `talk.txt` and `ending.txt`.
