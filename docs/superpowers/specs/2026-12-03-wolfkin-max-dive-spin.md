# Wolfkin full-Will MAX: Sword Dive and Whirlwind

Date: 2026-12-03. Status: **implemented** (issue #438). Supersedes the
Moonfang Rush body-dash in `2026-11-12-wolfkin-will-wave.md` and moves the
Cross-Rend beat of `2026-11-17-max-will-v2.md`.

## Problem
Carmelo approved an FFA-style redesign in a live review on 2026-12-03. The
Moonfang Rush was a nine-tick shove that guarded only his front. The MAX
should split by input, as the FFA sword does. A held direction becomes a
committed dive out and back. No direction becomes a sustained whirlwind.

## Shared
- Each form spends one `will_level`. The shared 360-frame recast lock
  (`will_maxfx_arm_lock`) still applies.
- The ordinary 10-tick stab and 21-tick spin are unchanged.
- The MAX is bound to the champion, not to the held weapon. After a weapon
  swap it still uses the Claw Sword blade, so the blade art is loaded on
  every cast.
- Controller: `src/game/wolfkin_max.c` (bank 32).
  - Dive vs spin is decided at the cast from the frame's `input_keys`.
    room_tick masks only A/B, never the pad, and attract demos inject the
    pad there too.
  - While a MAX is live (and only then: there is no far call while idle),
    room.c calls `wolfkin_max_tick(keys)` once per logic tick from the
    movement block. That call flies the dive and trims the whirlwind's
    pace. When it returns nonzero, the dive owns the hero's position for
    that tick.

## 1) Sword Dive: d-pad held + A
- **Flight.** The hero and a parented stab blade (`SWORD_MAX_BLADE`, the
  stab's 4 or 3 pieces, MAX damage +6) fly along the aim.
  - Cardinal: 4 px per tick, up to 104 px.
  - Diagonal: 3 px per axis per tick, up to 72 px per axis.
  - No steering mid-dive.
  - A wall or obstacle (the walking collision contract, `room_step_ok`)
    starts the return at once. So does the room edge: he stops one pixel
    short of the door band (x/y ≥ 1, ≤ world − 17).
- **Return.** He moves back at the same speed to the **exact origin pixel**,
  which is his position on the tick the MAX committed.
- **Facing (#543).** Out, he faces the cardinal facing he cast with. At the
  turn he faces the other way and every blade piece turns 180° to lead him
  home. Held d-pad input cannot override either leg. Landing restores the
  cast facing.
- **I-frames.** Full i-frames for the out-and-back only. The dive holds
  `player.iframes` at 3, so `iframes & 4` stays clear and there is no hurt
  flicker. They drop to 0 on landing.
- **Cuts.** The blade hits each body once per leg:
  - Two latches: the swing latch and each piece's last-body memory are
    cleared at the turn.
  - Outbound hits knock bodies away. Return hits knock them toward the
    origin (`wolfkin_max_leg_dx/dy`).
  - The blade carries `PROJ_FLAG_CONVERGENCE`, so the Colossus convergence
    and stage caps apply.
- **Projectile fan, unchanged and once.** These spawn only at the cast and
  do not return with him:
  - the 3 Moonfang PROJ_SPIKE lanes (aim ±45°, damage +3/+2/+2);
  - the L2-L4 extra directions;
  - the 3-piece Will wave (with its frontal guard and Will palette flash).
  There is no second fan on the return.
- **Cross-Rend at the turnaround.** The scars trail the hero while he flies
  out.
  - When he turns, `will_maxfx_wolfkin_turn` pins the crescent 20 px ahead of
    his centre (14 per axis on a diagonal), kept 12 px inside the room.
  - It shears at `max(turn, 18) + 6` ticks. Its tiles load at f17, after the
    wave cels, and the art ends 8 ticks after the shear. The old 42-tick
    life is now only a 120-tick safety cap.
- **Recovery.** `fire_cooldown` is 24 after landing.

## 2) Whirlwind: A alone
- **Duration.** Starts on A with a neutral pad. It runs while A is held and
  ends on release (FFA behaviour) or at `WOLFKIN_SPIN_MAX_TICKS` (480 logic
  ticks, about 8 s; one constant to bump toward 10 s).
- **Blade.** The ordinary spin's four sprites (guard, blade, tip and the
  trailing arc) loop with no cock-back. One revolution is 16 video frames
  (2 per heading) on the hardware VBlank clock, not 16 logic ticks (#544):
  in a crowd the room loop takes 2-3 frames, and a tick-paced turn slowed
  to half speed and stuttered. Each tick advances the phase by the frames
  since the last tick, but never past the next heading, so no heading (and
  no stretch of the cut) is ever skipped. All four pieces share the phase,
  and the trailing arc never blanks. Each revolution clears the swing latch
  and each piece's last-body memory, so a body is cut about once every 16
  frames. Whirlwind cuts and ordinary kills never set hit-stop; a boss or
  warden kill keeps its deliberate big freeze.
- **Damage.** MAX damage +2, clamped to 5..7, with the convergence and
  Colossus caps.
- **Movement.** He can walk at about 75% pace. After room.c adds SPD to the
  step accumulator, the controller takes a quarter back (1 or 2 alternately
  at SPD 6). This is a per-logic-tick contract: the blade's per-tick cost
  matches the ordinary held spin's (~97 vs ~99 logic ticks per 120 frames).
- **Rules.**
  - No i-frames.
  - No lane fan, no wave and no will_maxfx art.
  - `will_level` is spent at the start, and the recast lock is armed when
    the spin ends.
  - Recovery is `fire_cooldown` 24.
  - A room change that clears the blade ends the spin.

## Tests
- `scripts/test_wolfkin_max_dive_spin.py` (new). Covers:
  - the dive's reach;
  - landing on the exact origin pixel;
  - i-frames in flight, dropped on landing;
  - one cut per leg with knockback away and then home;
  - one fan only;
  - the wall turn;
  - the room-edge stop;
  - Cross-Rend at the turn;
  - the whirlwind's start, hold, release, cap, revolution re-hits, no
    i-frames, pace and recast lock.
- `scripts/test_wolfkin_max_continuity.py` (#543, #544). Covers:
  - the dive's facing and blade heading on each leg, with the pad released
    or held, cardinal and diagonal, and the facing restored on landing;
  - the whirlwind in a ring of bodies for 400 frames: four pieces every
    frame, the arc never blank, one notch at most per frame, about 2
    frames a heading, no hold past one loop overrun, no hit-stop.
- `scripts/test_wolfkin_will_wave.py`: the wave and the frontal shot eat
  still hold. The guard-only rush checks became the dive's untouchable
  round trip and post-landing contact.
- `scripts/test_will_max.py`: counts the dive blade and waits for the
  landing before the partial-Will check.
- `scripts/test_will_max_v2.py`: the Wolfkin band is now 26..46, because
  the blade adds a cut per leg.
