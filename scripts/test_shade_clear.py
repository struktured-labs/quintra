"""ROM regression (#1495): a Shade never rematerializes on, or beside, the hero.

teleport_tick (enemy_ai.c) put a vanished Shade back at a random offset of up
to 28 px from the hero's top-left, rejecting only |dx| + |dy| < 16. The 6x6
body could still land at (+0..10, +4..14), inside aabb_overlap_player's
hurtbox (x+5..10, y+9..14): contact damage on the frame it appeared, with no
tell. The lane-5 soak traced 2 kills and 20 hits to Shade bodies; one
Wolfkin s8 court hit landed with the Shade overlapping on arrival.

The fix rejects any spot whose box comes within SHADE_CLEAR = 6 px of the
hurtbox or overlaps the 16x16 sprite: dx in -6..16 and dy in -5..20 are
never drawn.

This test drives hundreds of rematerializations in one live Shade room.
After every tick it sets the Shade's timer (ai_data[1]) one tick short of
its next transition: a present Shade blinks out on the next tick, and a
vanished one tries to return on the tick after that. The hero stands still
with HP held full. Each return is checked against the cleared box.

    uv run --with "pyboy==2.7.0" --with pillow --with numpy \\
        python scripts/test_shade_clear.py
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import quintra_pyboy_env as qe  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ROM = Path(os.environ.get("QUINTRA_TEST_ROM", ROOT / "rom/working/quintra.gbc"))
STATES = Path(os.environ.get("QUINTRA_STATE_DIR", ROOT / "tmp/stage-states"))
STATE = "quintra-stage-06-entry-wolfkin.pyboy"
SHADE = 7
MOVERS = 1, 2               # entity.h ENT_PROJECTILE, ENT_ENEMY
BLINK_RATE = 110            # content/src/enemies.rs SHADE blink_rate
GONE_TICKS = 45             # teleport_tick's absence
CLEAR = 6                   # enemy_ai.c SHADE_CLEAR
FRAMES = 4000
MIN_RETURNS = 300
SEEK = 3000                 # frames to wait for a Shade to show up


def forbidden(dx: int, dy: int, clear: int = CLEAR) -> bool:
    """The 6x6 body within `clear` px of the x+5..10, y+9..14 hurtbox, or
    (with the full margin) over the hero's 16x16 sprite: dy reaches -5."""
    top = -5 if clear == CLEAR else 4 - clear
    return -clear <= dx <= 10 + clear and top <= dy <= 14 + clear


def main() -> int:
    env = qe.QuintraPyBoyEnv(ROM)
    env.load_state(STATES / STATE)
    mem = env.pb.memory
    ents, player = env.addrs["_entities"], env.addrs["_player"]

    def shades():
        return [s for s in range(32)
                if mem[ents + s * 28] and mem[ents + s * 28 + 17] == SHADE]

    def shade_slot():
        # A present Shade off camera is not ticked. A vanished one always
        # is, and it comes back flagged on screen, so take one mid-blink.
        return next((s for s in shades() if mem[ents + s * 28 + 19] == 1), None)

    slot = None
    for _ in range(SEEK):
        env.pb.tick()
        slot = shade_slot()
        if slot is not None:
            break
    if slot is None:
        print(f"[shade-clear] FAIL no Shade within {SEEK} frames of {STATE}")
        return 1
    # The Shade alone: a touch or a shot from anything else knocks the hero
    # back, sometimes on the very tick of a return, and the offset would then be
    # read from where the hero went, not from where the game measured it.
    def clear_others():
        for s in range(32):
            if s != slot and mem[ents + s * 28] in MOVERS:
                mem[ents + s * 28] = 0
    b = ents + slot * 28
    room = env.observe(include_tiles=False)["room"]
    returns, touching, bad = 0, 0, []
    prev = mem[b + 19]
    for f in range(FRAMES):
        mem[player + 2] = mem[player + 1]           # hold HP full
        clear_others()
        env.pb.tick()
        if not mem[b] or mem[b + 17] != SHADE:
            print(f"[shade-clear] FAIL the Shade left slot {slot} at f{f}")
            return 1
        mode = mem[b + 19]
        if prev == 1 and mode == 0:
            o = env.observe(include_tiles=False)
            sx = next(h for h in o["hostiles"] if h.get("slot") == slot)
            dx, dy = sx["x"] - o["x"], sx["y"] - o["y"]
            returns += 1
            touching += forbidden(dx, dy, 0)
            if forbidden(dx, dy):
                bad.append(f"f{f}: returned at ({dx:+d}, {dy:+d}) from the hero")
        prev = mode
        mem[b + 18] = (BLINK_RATE if mode == 0 else GONE_TICKS) - 1
    print(f"[shade-clear] {returns} returns in room {room}: {touching} on the "
          f"hurtbox, {len(bad)} within {CLEAR} px of it")
    for line in bad[:10]:
        print(f"  FAIL {line}")
    if returns < MIN_RETURNS:
        print(f"[shade-clear] FAIL only {returns} returns (need {MIN_RETURNS})")
        return 1
    if bad:
        print("[shade-clear] FAIL")
        return 1
    print("[shade-clear] PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
