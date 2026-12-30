# Playtest 7 checklist (v1.6, Raider country)

What only the PicoCalc can answer about v1.6.0. [PLAYTEST-6-CHECKLIST.md](PLAYTEST-6-CHECKLIST.md)
still holds for chapters 5 to 7; this list is what is new. A save with Foreman Brack beaten starts at
the west side of Cactus Flats. Afterwards run
`python3 tools/evaluate_save.py <the card's picoware/dustbound/save.json>`.

## Memory

- [ ] The title says **v1.6.0**, and the game starts. Lowest free heap at the title and in play:
  the model expects about 101 KB and 77 KB after a launch as tight as the worst of 12-28.
- [ ] No `ERROR` line in the report after a full session.
- [ ] `maps.txt` holds 77 maps. Note the slowest door (The Crusher and Back Fence are at the end).

## Patrols

- [ ] Raider Dray on Char Flats is the first. Is it clear that Dray moves only when you do?
- [ ] Was any patrol passed without a fight? Was one ever unfair (walked into your back from off the screen)?
- [ ] The Crane Yard has three at once. Does walking there feel slower than elsewhere?

## Chapter 8: the Burn Line

- [ ] Lastgreen's three houses: found and made ready before the lookout, or after a first try?
- [ ] Warden Embry: levels and tries. (Aimed for: a Lv29 lead with three Lv26 wins about 6 in 10 without items.) Was it
  noticed that plain moves still land in the smoke?
- [ ] A burned critter: is `BRN` seen, and does the Cool Wrap get used?

## Chapter 9: the Scrapyard

- [ ] The Tire Maze: a good maze, or only a slow one?
- [ ] Sal's Debt: paid, fought or sold? Was the back fence found?
- [ ] Quartermaster Rook: levels and tries. (Aimed for: Lv31 with three Lv28 wins 6 to 7 in 10.) Does "takes a cut!"
  read as her rule, and did it change what was used?
- [ ] Rook's question ends the story and plays the ending.

## Jobs

- [ ] Five new ones: Go Early, The Clean Room, Sal's Debt, Four Tags, Lights On. Which were never found?

## Time

- [ ] Play time at Embry and at the ending (the report shows it).
