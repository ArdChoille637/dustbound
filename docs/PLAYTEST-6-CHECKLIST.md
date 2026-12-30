# Playtest 6 checklist (v1.5, The underground)

What only the PicoCalc can answer about v1.5.0. [PLAYTEST-5-CHECKLIST.md](PLAYTEST-5-CHECKLIST.md)
still holds for chapters 3 and 4; this list is what is new. A save with Operator Quill beaten starts
at the new east gate of Mesa Camp. Afterwards run
`python3 tools/evaluate_save.py <the card's picoware/dustbound/save.json>`.

## Memory

- [ ] The title says **v1.5.0**, and the game starts. Lowest free heap at the title and in play:
  the model expects about 108 KB and 85 KB after a launch as tight as the worst of 12-28.
- [ ] No `ERROR` line in the report after a full session.
- [ ] The newer critters' pictures come from the card (`portraits.txt`). Is there a wait when one
  bursts out of the scrub, or when the dex scrolls past number 16?
- [ ] `maps.txt` holds 56 maps. Note the slowest door (Deep Vein and Mine Level 2 are at the end).

## Critters that change

- [ ] A starter changes after the battle that brings it to Lv22. Is it clear what happened?

## Chapter 5: the pan

- [ ] The thin water gauge under the top bar: noticed? Is it clear that shade fills it?
- [ ] Runner Dace on Bone Flats. Which answer was picked first?
- [ ] Caravan Master Sura: levels and tries. (Aimed for: a Lv23 lead with three Lv20 wins about 7
  in 10 without items.) Is it felt that the slower critter strikes first?

## Chapter 6: Glasswater

- [ ] Chief Marrow's first talk. Was the shake a surprise? Under the table, or for the door?
- [ ] Shift Boss Dell: levels and tries. (Aimed for: Lv25 with three Lv22 wins 6 in 10.) Does
  "The ground groans..." read as a warning in time to raise END?
- [ ] The four props: findable without help?

## Chapter 7: the mine

- [ ] The dark corner and the bad air of Mine Level 2. Was the critter's warning heeded?
- [ ] Foreman Brack: levels and tries, with the three drillers home and without. (Aimed for: Lv27
  with three Lv24 wins 6 in 10, and 5 in 10 while the roof is loose.)
- [ ] His question ends the story and plays the ending. Afterwards the back of the mine leads to
  Moe's Claim and Route 1.

## Jobs

- [ ] Eight new ones: The Letter, Down on the Pan, Count the Cracks, Three Doors, Smell of Gas,
  Little Bat, Three Below, Two Dozen Kinds. Which were never found?

## Time

- [ ] Play time at Sura, at Dell and at the ending (the report shows it).
