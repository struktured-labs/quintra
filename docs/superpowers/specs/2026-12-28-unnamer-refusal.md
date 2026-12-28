# The Unnamer's Refusal (#1910)

Code: `src/game/unnamer_refuse.c` (bank 73, with `unnamer_bar.c`). Test:
`scripts/test_unnamer_refuse.py`. The bat itself is the kit's pearl
(`2026-12-25-bullet-kit.md`) and the shared rule in `bullet_home.c`.

As Act III and Act IV begin he turns to steel inside a ring of shards. Nothing
gets through: every weapon, spell and Will art clinks, and his health is held.
He throws an orb; any hero bats it home with a timed A.

| | Returns to break it | Shards |
|---|---|---|
| Act III | 2 | 4 |
| Act IV | 3 | 6 |
| Easy | one fewer | two fewer |

- **An orb:** a 28-tick tell, thrown from at least 56 px (he moves to another
  anchor if the hero crowds him), steered at the hero until it is 28 px away.
  1 px a tick, and half again faster each time he sends it back.
- **The last return** costs him the orb's 10 and leaves him open for 210 ticks.
- **Nobody is stuck:** an orb that lands costs one bullet hit. After three
  misses the next return is the last; after six the ring falls by itself, with
  a shorter opening (90 ticks).
- **Alone on stage:** no other bullet, star, rift or Halo while it runs. A
  Boss Rush rally that is due goes first. Act IV's Halos come after it.
- **Not in the post-win descent.**
- He never applies Mute, which would stop the hero batting.

Campaign Normal pays for the openings with 200 health (was 176) and 80 back at
an act (was 56). Against Sauran, whose hits take twice as long to undo that, he
takes 45 back and his hits cost 160% of their share (was 133%).
