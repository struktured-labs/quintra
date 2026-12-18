# Village grid (#1533)

Each village (rooms 63 and 136) is a 3x3 grid of screens, three times the
old three-screen village. The screen index stays in
`run_state.world_return_screen`, so there is no WRAM or suspend-record growth (#1499).

```
 quarter(2)  arrival(0)  market(1)        row 0   (N gate leaves the village)
 garden(3)   green(4)    row(5)           row 1
 pond(6)     lane(7)     meadow(8)        row 2
```

* Screens 0-2 keep their layouts, residents and wares byte for byte. The
  arrival square gains a south door into the green. The quarter and market
  still link only to the arrival square: the quarter's Antidote sits by its
  south wall and sells on contact.
* Streets 3-8 are scenery and townsfolk: no wares, so `shop_note_bought`'s
  "not market, not arrival → quarter" branch is never reached from them.
  Each street has one or two townsfolk: the Bellkeeper's pickup kind with
  `ai_data[1]` = topic 1..7, re-skinned with resident sprites. Each has two pages
  of lines. They carry no bell bark.
* Every link is two-way, and doors sit only at edge midpoints. The single exit
  stays the arrival square's north gate.
* All tables (terrain op lists, links, folk, names, dialog) live in
  `src/game/town_layout.c`, `#pragma bank 52`. procgen, room, dialog,
  room_render and map call into it once per use.
* The compass draws the 3x3 board, with the market coin, the current screen and
  the north gate. The area label names each street.

Pinned by `scripts/test_village_size.py`:
* both villages: BFS over the doors, 9 screens, two-way links on the grid,
  the north gate as the only exit, door-to-door reachability on foot,
  townsfolk present and no wares on the streets;
* room 63: CONTINUE restores each screen.
