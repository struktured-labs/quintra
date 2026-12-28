# Bogheart's roots (#1905)

Picture, from the game: `evidence/fixes/bogheart-roots-1905.png` (top row: the
four stages; below: Acts II, III and IV with the hero in four places).
Code: `src/game/bog_roots.c` (bank 70), called from `bogheart.c`.

## The problem, measured

A hero could go back to one spot under the valve and tap the attack.

- Pinned, HP refilled, 30 s an act: 53 of 105 spots lost nothing in Act I, 5 in
  Act II, 15 in Act III. The safest was 40 to 52 px straight below the valve.
- With real HP, dodging and then walking back there, the average tier won 16 of
  40 fights and Wolfkin and Vespine 16 of 16. That camper is the one to beat.

## The attack

Every fourth beat, in place of that beat's curtain and spores. Easy, Boss Rush
and the post-win descent: every eighth beat.

| Stage | Ticks (Easy) | On the floor |
|---|---|---|
| Cracks | 40 (60) | They run out from the heart to the walls. Harmless. |
| Sap | 32 (48) | It fills the cracks from the heart outward and pulses. Harmless. |
| Roots | 24 | The whole web erupts in one frame. It hurts. |
| Limp | 16 | The web goes back into the ground, all but the hero's strand. |
| Strand | 200, 130, 120, 90 by act (half) | The strand that came up where the hero stood stays, and hurts. |

- **The web** is laid once, round the hero: a strand through them and one five
  tiles out on each side. Act II adds strands beside the heart, across the arena
  and a ring; Act III a second ring. At most 31, 95, 120 and 121 tiles by act.
- **Going back costs more than moving on.** The old strand stays up, and a hero
  who is within 20 px of the last web's centre when it has wilted gets the next
  one on the very next beat.
- **Damage:** raw 2 in Acts I-II and 4 in Acts III-IV, before the hero's share:
  half an HP and one HP for Wolfkin. Easy: raw 1.
- **Sound:** the shared floor cues of #1903, big size.

## One thing at a time

- Nothing but the hero's own strand comes within three tiles of them on either
  side (two along the strand), so there is always a way out: from 172 places in
  every act, at most 7 px, 30 of the 72 ticks for an average reaction and the
  slowest hero.
- The heartbeat does not thump over a web: its shove threw the hero onto a root.
- The web waits for bog water and Act III's pools to drain, and a new flood
  waits for the web, so the pools are down about half of Act III. The bog water
  comes a beat later than before.
- No web in Swallow, in a gasp or as the raw heart tears loose; each of them
  calls off one that is up.

## How it fits

- BG tiles only, no sprites. Bank-1 slots 30 to 41, unused in this arena.
- The cracks borrow BGPAL_CRACK, as the flood does; sap and roots wear the
  heart's own palette.
- The eruption loads twelve tiles instead of redrawing up to 121 cells.
- State: boss_overlay's ROOTS guest, 280 bytes that were free in this fight.
- The leeches moved to `bog_leech.c`: bank 54 was full.
