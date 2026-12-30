# Playtest 9 checklist (v1.8, the crater)

What only the PicoCalc can answer about v1.8.1. [PLAYTEST-8-CHECKLIST.md](PLAYTEST-8-CHECKLIST.md)
still holds for the fort; this list is what is new. A save with Marshal Cinder beaten finds the south gate of
Dry Wells open. Afterwards run
`python3 tools/evaluate_save.py <the card's picoware/dustbound/save.json>`.

To get to a chapter quickly, turn CHEATS on in OPTIONS ([README](../README.md#cheats-for-testing)). Levels, tries and
play time only mean something in a game without them.

## Memory

- [ ] The title says **v1.8.1**, and the game starts. Lowest free heap at the title and in play:
  the model expects about 99 KB and 75 KB after a launch as tight as the worst of 12-28.
- [ ] No `ERROR` line in the report after a full session.
- [ ] `maps.txt` holds 104 maps. Note the slowest door (Queen's Hollow is the very last).
- [ ] The ending is read in two pieces now. Is there a pause between Raising Day's slide and the next?

## After the ending

- [ ] Was it clear that the south gate had opened? Did Fay's message in MESSAGES bring you to the crater?
- [ ] The Glass Queen: levels and tries. (Aimed for: a Lv37 lead with three Lv34 wins about 6 in 10 without items.)
  Did the glow make you bring something that glows? Was it clear that she can be left alone, and how?
- [ ] The two bounties, and Volta's second fight if she kept her chair: too easy, too hard?
- [ ] On the clinic's terminal: "About the notes" and "How it turned out". Does the first one say it plainly enough?

## New Game+

- [ ] Start NEW GAME+ from a finished save. Late in the run, does the last courier stand by the south gate with the
  party you finished with?
- [ ] Old Mail (ask the Stranger what is in the bag): were the four letters about things you did?

## LINK (battles over WiFi, [LINK.md](LINK.md))

- [ ] Make the server from this same release (`python3 tools/make_server.py`) and start it on a phone or computer.
- [ ] START, LINK: does the PicoCalc join the WiFi and find the server? Play one PRACTICE match, then close LINK.
- [ ] Afterwards the game still runs as before. The lines with "link" in `log.txt` tell the free memory: the model
  expects at least 70 KB in a match.

## Time

- [ ] Play time from the ending to the Queen (the report shows it).
