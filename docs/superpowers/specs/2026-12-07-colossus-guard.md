# Colossus guard: bosses stop folding (#323)

Playtest (2026-11-29): "Bosses should have way higher defense so they don't
fold from one or a few hits." Measured on main before the change, the burst
kits were the problem, not raw ATK. Ember on, every Colossus already capped a
hit at 3, so ATK past about 4 changed nothing. But Corvin and Vespine land many
capped hits a second: Corvin killed the 150-HP Blood Hydra in **5.8 s** of free
damage (58 presses), Vespine in 7.6 s. Crystal and Verdant had no per-hit cap
at all, so Wolfkin hit them for up to 12.

## Change

1. **Guard credit.** A stage Colossus pays for damage from a credit pool.
   Each HP costs 7 frames of credit. Credit refills one per frame, up to 42
   (two capped hits). A hit it cannot pay for clinks off (tick SFX, no
   damage) and is spent like a hit, so pierce and blade lockout still work.
   Sustained damage tops out near 60/7 = 8.6 HP/s. A steady hitter under
   that rate never notices. Bursts, multi-shot spreads and full-Will MAX
   spam do. Code: `src/game/colossus_guard.c` (bank 32), called from
   `combat_shot_hit.c`. Hexa Dragmar keeps its own filter and is not guarded.
   Authored volleys (Spirit Convergence, Will MAX, Oath, Howl: shots flagged
   `PROJ_FLAG_CONVERGENCE`/`HOWL` without `PU_COPY`) skip the guard. They
   already have per-giant hit caps (4 Convergence hits, the Howl cap), and an
   absorbed lane would still burn one of those hits. Power-up copies carry
   the Convergence flag too, but they are ordinary fire and stay guarded.
   **Cinder Rex (Ember) is exempt.** Its head window already meters damage:
   #277 measured twenty even hits a bar, open about 25% of frames. Guarding
   it as well only lengthened the Ember fight. CI's stage 1-3 room status
   smoke caught that: status-death lift10 rose from about 4.8 to 5.48, over
   the 5.0 cap.
2. **Crystal and Verdant cap at 4 a hit** (Easy stays at 5). The Ember-on
   cap of 3 is unchanged. The cap still keys on the same Stone Sentinel
   giant test as before; only the stage-index floor moved from 2 to 0.

HP, boss damage dealt and player damage are unchanged.

## Hits-to-kill, before → after

`scripts/measure_boss_hits.py`, live ROM, headless. The Colossus is held in
its transition freeze (no motion, volleys or regen). The hero stands under
the core and taps A every 6 frames at the stage-state progression ATK. So the
seconds are the **floor** for free damage. A real fight with dodging takes
longer. Ember (stage 3) is the two-act Kilnback fight; its core is not
targetable from a standing start, so it is not in this table (pacing is #277).

| stage | Colossus | HP | Wolfkin | Sauran | Corvin | Picsean | Vespine |
|---|---|---|---|---|---|---|---|
| 1 | Crystal | 220 | 31h 12.4s → 66h 28.6s | 37h 18.1s → 55h 27.1s | 74h 14.6s → 74h 25.4s | 74h 20.1s → 74h 26.7s | 39h 14.5s → 60h 25.2s |
| 2 | Verdant | 240 | 33h 13.3s → 76h 32.5s | 35h 17.1s → 60h 29.6s | 70h 10.3s → 65h 30.2s | 60h 16.3s → 60h 31.7s | 40h 11.3s → 64h 27.6s |
| 4 | Frost | 150 | 65h 22.6s → 65h 22.6s | 50h 24.6s → 50h 24.6s | 50h 9.7s → 50h 16.9s | 50h 12.2s → 50h 18.2s | 51h 16.5s → 50h 17.0s |
| 5 | Mire | 255 | 93h 43.9s → 96h 44.5s | 83h 39.4s → 85h 41.4s | 80h 16.1s → 85h 30.6s | 79h 20.3s → 85h 32.7s | 80h 26.2s → 86h 31.4s |
| 6 | Shadow | 255 | 97h 39.1s → 97h 39.6s | 85h 36.5s → 85h 36.6s | 85h 14.9s → 85h 29.4s | 85h 21.3s → 85h 30.8s | 87h 25.1s → 87h 29.2s |
| 7 | Temple | 230 | 82h 36.6s → 82h 36.6s | 77h 33.1s → 77h 33.0s | 77h 13.5s → 77h 26.7s | 77h 19.2s → 77h 28.3s | 77h 22.9s → 77h 26.5s |
| 8 | Bloodmoon (Hydra) | 150 | 60h 23.9s → 60h 23.8s | 41h 11.3s → 48h 18.4s | 49h 5.8s → 50h 17.0s | 50h 12.2s → 50h 18.2s | 39h 7.6s → 50h 17.2s |
| 9 | Void | 220 | 84h 34.1s → 84h 34.1s | 74h 29.3s → 74h 29.3s | 74h 11.1s → 74h 25.4s | 74h 16.5s → 74h 25.7s | 74h 21.7s → 74h 25.1s |

ATK used (stage-state progression):

| stage | Wolfkin | Sauran | Corvin | Picsean | Vespine |
|---|---|---|---|---|---|
| 1 | 2 | 2 | 2 | 1 | 4 |
| 2 | 3 | 3 | 3 | 2 | 5 |
| 4 | 5 | 5 | 5 | 4 | 7 |
| 5 | 6 | 6 | 6 | 5 | 8 |
| 6 | 7 | 7 | 7 | 6 | 9 |
| 7 | 8 | 8 | 8 | 7 | 10 |
| 8 | 9 | 9 | 9 | 8 | 11 |
| 9 | 10 | 10 | 10 | 9 | 12 |

Max ATK (15) moves nothing past the per-hit cap: Corvin on the Hydra at ATK 15
is 17.0 s, Vespine 17.2 s. With Will refilled before every press (a MAX on
every press, far beyond what play allows), the Hydra lasts 16.4-18.4 s for
all five heroes. Before the guard, Corvin did it in 5.5 s.

## Tests

`scripts/test_boss_guard.py` (in `make verify`): the Hydra survives at least
15 s against Corvin and Vespine at max ATK and against each class's full-Will
MAX every press. Wolfkin's pace on the Hydra stays at 20-26 s. Crystal at max
ATK survives at least 20 s. Ordinary fire never removes more than two capped
hits in a frame; a MAX volley at most four (its own limiter).

`scripts/test_convergence_boss_cap.py` expectations move with this change:
chord on Crystal 28 → 16 (four 4-damage hits), eight same-frame ordinary
shots 56 → 4 on Crystal and 24 → 6 on Frost/Void, Easy Void 40 → 5.
