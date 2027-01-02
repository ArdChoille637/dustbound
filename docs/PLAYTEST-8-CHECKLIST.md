# Playtest 8 checklist (v1.7, the fort)

What only the PicoCalc can answer about v1.7.0. [PLAYTEST-7-CHECKLIST.md](PLAYTEST-7-CHECKLIST.md)
still holds for chapters 8 and 9; this list is what is new. A save with Quartermaster Rook beaten starts at
the north gate of The Crusher. Afterwards run
`python3 tools/evaluate_save.py <the card's picoware/dustbound/save.json>`.

## Memory

- [ ] The title says **v1.7.0**, and the game starts. Lowest free heap at the title and in play:
  the model expects about 102 KB and 78 KB after a launch as tight as the worst of 12-28.
- [ ] No `ERROR` line in the report after a full session.
- [ ] `maps.txt` holds 97 maps. Note the slowest door (The Cellar and War Room are at the end).
- [ ] The dex shows each critter's words (they come from the card now). Is the wait noticeable when paging?

## Chapter 10: the Rust Road

- [ ] Four lieutenants: is it clear which two will talk, and why?
- [ ] The two captains: levels and tries. (Aimed for: a Lv33 lead with three Lv30 wins about 6 to 7 in 10 without items.)
  Is "They trade places!" read as a rule?

## Chapter 11: Rustgate

- [ ] Marshal Cinder: levels and tries. (Aimed for: Lv35 with three Lv32 wins about 7 in 10.) Did the hot floor make
  you switch?
- [ ] Which of the three endings, and did "Dry Wells first" make sense?

## Jobs

- [ ] Five new ones: Two Thirds of What, The Cold Box, Drops in a Barrel, Thirty Kinds, Raising Day. Which were never found?

## Time

- [ ] Play time at the captains and at the ending (the report shows it).
