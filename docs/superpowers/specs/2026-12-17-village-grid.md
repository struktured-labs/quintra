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

## The second village differs (#1534)

Each table in `town_layout.c` is indexed by village: `village()` is 0 in room 63
and 1 in room 136 (from `room_counter`, so it survives suspend/CONTINUE with no new
state).

* **Room 63**: dark grass, with the streets in a lattice around the well green
  (10 two-way streets).
* **Room 136**: a sunlit pilgrim town before the Golden Temple, on pale
  pebbled ground (`BGT_FLOOR3`, floor palette). One road winds from the
  arrival square: temple court → potters' yard → oasis pool → field → old
  rampart → the hermit's grove at its end (8 streets). It has its own street
  names, landmarks and seven townsfolk (topics 8-14).
* Both keep the civic row: arrival square with the gate north, market east and
  forge quarter west, with the same residents, wares and services. The balance
  pilot (`quintra_balance_bot.lua` town branch) and `shop_note_bought` depend on
  that row. Room 136's arrival square swaps its trees for standing stones.
* Street labels are drawn in bank 52 (`town_draw_area_label`); the civic row
  keeps `tiles_draw_area_label` kinds 2-4.
* `WILD_SAND` was tried for the ground and rejected: indoors it takes the
  door palette and renders near black, which reads as night (and would blur
  into #1535's Duskwild).

Pinned by `scripts/test_village_second_visit.py`: 9 + 9 screens; the street graphs differ
by cell; 34% of tiles agree overall (the bound is < 60%) and every screen
differs by more than 40%; every service is offered in both villages.
