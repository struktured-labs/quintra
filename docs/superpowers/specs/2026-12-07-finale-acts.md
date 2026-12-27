# Finale acts: Blood Hydra and Void Lord (#318)

Stage 8 Blood Hydra and Stage 9 Void Lord were three-phase fights like every
other Colossus (full, 1/2, 1/4), and the playtest read them as single-pattern
fights. They now have four acts. The new act starts at 3/4 health. Every act
change uses the shared transition: a 40-tick freeze, a cleared screen, the
phase voice, and (new for these two) a short screen shake.

| HP          | act  | `x_frac` | `boss_phase` | Blood Hydra                               | Void Lord                                     |
|-------------|------|----------|--------------|-------------------------------------------|-----------------------------------------------|
| > 3/4       | I    | 1        | 0            | five-stream stack (unchanged)             | World Collapse cycle (unchanged)              |
| <= 3/4      | II   | 2        | 0            | alternates stack with **Three Heads**     | **Rift Lances** before each Collapse          |
| <= 1/2      | III  | 3        | 1            | Three Heads, Bloodtide, base stack cycle  | **Gravity Well** before each Collapse         |
| <= 1/4      | IV   | 4        | 2            | heads + tide per cast (base every 4th), faster weave | Lances, then Well, then Collapse              |

`boss_phase` keeps its shared meaning (half and quarter health), so area
blasts, summons, shot patterns, and the signature crises still start where
they did. `boss_act` (0..3) is new and drives only the finale volleys in
`src/game/finale_acts.c` (bank 32).

## Patterns

- **Three Heads.** Three necks (boss centre and 20 px either side) each aim a
  straight lane shot at the hero, so shots converge from three origins.
- **Bloodtide.** A four-arm cross of curving arc shots that turns 45 degrees
  per cast: a slow pinwheel, never a fixed safe line.
- **Rift Lances.** The body anchors the weak point is not on flash and fire
  one aimed lane each. Anchors 1 and 3 are 8 px apart, so 3 fires only while
  the weak point is on 1.
- **Gravity Well.** Six slow shots appear on a 48 px ring around the hero and
  fall inward. Two neighbouring ring points stay open as the way out.

All shots go through `boss_projectile_spawn`, so the existing hostile and
sprite budget still caps screen density. Void's World Collapse state byte
(`ai_data[4]`) gains values 2 and 3 for "rift fired"; only value 1 means
charging, which is what the safe-corner flicker checks.

## Tests

`scripts/test_finale_acts.py` drives each act threshold on the live ROM and
checks the phase byte, `boss_act`, `boss_phase`, and that the act's own shots
appear. Tests that poke the phase byte for stages 7 and 8 use the four-act
numbering.

HP caps are unchanged here; durability is #323.

## The Unnamer's length (#1872)

His health was cut to 20% on Dec 11 and 25% on Dec 15, for a test pilot whose
faults were found later. At 55 HP he fell in half a minute. On Normal, in the
campaign:

| What | Was | Now |
|---|---|---|
| health (`normal_colossus_hp_pct`) | 55 | 176 |
| health back at each act (`UB_PHASE_HP`) | none | 56, up to his full |
| a point of health every 3 s | yes | no, the acts give it |
| his bullets (`UB_BULLET_FULL`) | 3 | 1 |
| all his hits (`UNNAMER_NORMAL_PCT`) | 100% | 53% |
| Sauran's and Vespine's own share of that | 75%, 75% | 100%, 64% (Corvin keeps 75%) |

Touches and the Doom Strike ignore the shares. The marked attacks are what a
player is meant to read, so they keep their price against the bullets, and all
of them give time to be read (a player needs about 21 ticks to see a mark):

- the ring on the hero's old spot stands 48 ticks (it was 32), on every mode;
- World Collapse charges 132 ticks below half health too (it was 114), on
  Normal's campaign;
- no Rift Lance comes out of a rift beside the hero, nor out of one that was not
  marked first, on every mode.

Easy has 66 HP (it was 44; 88 beat worn-down heroes too often) and, beyond the
ring, the lances and the landing grace, nothing else new. Boss Rush and the descent keep their health, hits and slow healing.
