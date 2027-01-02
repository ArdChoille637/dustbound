# Playtest 5 checklist (v1.4, Storm season)

What only the PicoCalc can answer about v1.4.0. [PLAYTEST-4-CHECKLIST.md](PLAYTEST-4-CHECKLIST.md)
still holds for memory and the dex; this list is what is new. The 12-28 save works: it starts in
Tinroof with Volta beaten and all three roads east open. Afterwards run
`python3 tools/evaluate_save.py <the card's picoware/dustbound/save.json>`.

## Memory

- [ ] The title says **v1.4.0**, and the game starts. Lowest free heap at the title and in play:
  the model expects about 114 KB and 91 KB after a launch as tight as the worst of 12-28.
- [ ] No `ERROR` line in the report after a full session.
- [ ] `maps.txt` is three times as long: is the wait at a door or a map edge still short? Note the
  slowest one (Relay Room and Moe's Claim are near the end of the file).

## Chapter 3: the Waterworks

- [ ] East gate of Tinroof, Gatehand Odell, then a road. Does the fork by tries read clearly?
- [ ] The Waterworks: is the valve order findable without help (terminal, Ada, Pipefitter Gus)?
- [ ] Old Brine with the tank full, then drained. Is the difference felt? How many tries, at what
  levels? (Aimed for: a Lv17 lead with three Lv15 wins about 8 in 10 drained, half as often full.)
- [ ] With the tank drained, the back gate is offered instead of a fight.

## Chapter 4: Radio Mesa

- [ ] After Brine the weather turns every 60 steps. Is the storm warning noticed? Is Wash Road
  passable by the high road while the wash runs?
- [ ] Operator Quill: levels and tries. (Aimed for: a Lv21 lead with three Lv18 wins 6 in 10
  without items.) Does the lightning feel fair?
- [ ] With four go-bag items he can be talked round.
- [ ] His question ends the story and plays the ending.

## Jobs

- [ ] Take as many of the ten as you like. Which ones were never found?
- [ ] The Go-Bag: is it clear where the five things come from?
- [ ] After Relay Line, a terminal in Dry Wells, Tinroof or Mesa Camp offers the courier post.

## Time

- [ ] Play time at Old Brine and at the ending (the report shows it). The plan wants about 20
  hours for the main road once every chapter is built.
