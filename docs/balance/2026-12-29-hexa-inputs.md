# Hexa Dragmar and Corvin's aim taps (#1437)

Keep the current three-frame dodge rule. On the Dec 29 main build, Corvin
still loses more often than Picsean and Vespine, but the old 2.5× gap in
hits per minute is gone. Only 10 of his 286 HP drops were projectile hits
on a frame with both a direction and A pressed.

## Normal, guaranteed stage 9 kit, bot tier

Each hero played seeds 1–24 with the default start jitter and a 43,200-frame
cap. No fight timed out. A hit is one frame on which HP fell, even for a
multi-HP loss. Each rate pools hits and frames across fights and scales to
3,600 frames per minute.

| Hero | Clears | Frames | Hits | Hits/min | Body | Shot | Damage over time |
|---|---:|---:|---:|---:|---:|---:|---:|
| Corvin | 14/24 | 285,240 | 286 | 3.61 | 140 | 116 | 30 |
| Picsean | 18/24 | 307,091 | 286 | 3.35 | 149 | 128 | 9 |
| Vespine | 17/24 | 312,490 | 266 | 3.06 | 175 | 59 | 32 |

Each cell below gives HP drops per minute **in that input state**. The
labels describe the controller sent on the frame the HP loss was observed.
A button can be held across several frames. B is ignored. A late hit or a
burn tick can follow an earlier mistake, so these counts alone cannot
establish what caused a hit.

| Hero | Direction + A (tap) | Direction without A (walk) | A without direction (fire) | Neither (still) |
|---|---:|---:|---:|---:|
| Corvin | 2.30 | 8.15 | 1.33 | 1.89 |
| Picsean | 2.98 | 5.97 | 1.34 | 2.29 |
| Vespine | 1.26 | 7.38 | 0.68 | 2.74 |

Corvin lost HP on 38 of 59,439 tap frames, including 19 body hits and
9 damage ticks. On walk frames he took 119 body hits, 59 shots and 12
damage ticks. The next useful probe is the approach to body contact during
movement. Check which bodies he meets and whether a safe route was available
before drawing a conclusion about hero balance.

## Paired pilot experiments

Only the two room-range heroes in Hexa's room changed. The pilot normally
preserves an aim tap when its first three simulated frames are clear of
shots and the second pose is clear of hazards. Extending the shot check to
eight frames lets the pilot evade earlier. The second experiment does that
only when a two-frame tap followed by six stationary frames would also
meet a shot. Both experiments used the same ROM and seeds 1–12.

| Shot check | Corvin clears | Hits/min | Picsean clears | Hits/min |
|---|---:|---:|---:|---:|
| Three frames | 7/12 | 3.50 | 10/12 | 2.89 |
| Eight frames | 7/12 | 3.72 | 9/12 | 3.45 |
| Both paths threatened | 8/12 | 3.32 | 9/12 | 3.18 |

Neither change improved both heroes. A one-win difference in twelve fights
is too little evidence to tune either kit. The original pilot remains in use.

## Repeat the baseline

The ROM was built from 5d73927f8, SHA-256
`cc34b7be023930c459abaa02abd0d72223a1bdb8217aea520280d0cab9f4a536`.
The damage hooks use the matching compiler listings under `obj/`.
From the repository root with PyBoy installed and the working ROM built,
run the following through the host's job runner.

```sh
export PYTHONPATH=scripts/quintra_sitecustomize:scripts
python3 scripts/make_stage_states.py --stage 9 --difficulty normal --out tmp/hexa-states
python3 scripts/balance_arena.py --kinds hexa --stages 9 --skills bot \
  --heroes corvin picsean vespine --seeds 24 --jobs 1 --input-stats \
  --state-dir tmp/hexa-states --out tmp/balance/hexa-inputs.csv
```

The optional `input_stats` CSV column contains JSON. For each input state,
`frames` counts exposure and `hits` maps damage sources to counts. Missing
sources count as zero. Sum the four frame counts and the four sets of hit
counts to recover each row's `frames` and `hits`. The comparison excludes
the initial idle jitter, as the arena harness does.
