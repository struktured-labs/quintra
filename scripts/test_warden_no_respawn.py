#!/usr/bin/env python3
"""#1516: a beaten Warden stays gone when the hero re-enters its cell.

Mission cells are kept out of the ordinary respawn cooldown, and procgen.c's
mini-boss spawn checks only run_state_is_miniboss(), so every visit to a
Warden cell spawned a full-HP Warden, its escorts and its rewards, even after
the kill set RUN_WARDEN_BOON_BIT. The #1495 soak lost four stage-5 runs to
that Warden in room 91 (stage 5's Warden cell, local 4), whose bit the court
state already carries.

The stage-5 court state starts in room 92, next door. The maintained pilot
walks west into room 91 (frame ~800); once the room shows (palette_veil 0,
#1029), the test counts live Stone Sentinels:

  bit set (beaten)       -> none: the cell stays empty
  bit cleared (control)  -> one: a first visit still meets its Warden,
                            so the probe can see the body it looks for

    PYTHONPATH=scripts/quintra_sitecustomize \\
        uv run --with "pyboy==2.7.0" --with pillow --with numpy python scripts/test_warden_no_respawn.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from quintra_pyboy_env import QuintraPyBoyEnv  # noqa: E402
from qa_sweep import ROOM, seed_run  # noqa: E402
from run_pyboy_checkpoints import controller_action, reset_pilot  # noqa: E402

ROM = ROOT / "rom/working/quintra.gbc"
STATE = ROOT / "tmp/stage-states/quintra-stage-05-court-wolfkin.pyboy"
START_ROOM, WARDEN_ROOM = 92, 91
WARDEN_CELL = 4                  # room 91 - stage 5's start room 87
RS_PUZZLES, RS_WARDEN_CELL = 27, 41   # run_state_t offsets (run_state.h)
WARDEN_BOON_BIT = 1 << 3              # RUN_WARDEN_BOON_BIT
ENT_SIZE, ENEMY_STONE_SENTINEL = 28, 1
WALK_FRAMES = 1500
RUN_SEED = 0x1                         # the #1495 soak's seed (qa_sweep --seeds)


def sym(noi: str, name: str) -> int:
    found = re.search(rf"DEF {re.escape(name)} 0x([0-9A-Fa-f]+)", noi)
    if not found:
        raise SystemExit(f"[warden-respawn] FAIL: {name} not in the .noi")
    return int(found.group(1), 16)


def sentinels(mem, ent: int) -> list[tuple[int, int, int]]:
    out = []
    for slot in range(32):
        b = ent + slot * ENT_SIZE
        if mem[b + 1] & 1 and mem[b] == 2 and mem[b + 17] == ENEMY_STONE_SENTINEL:
            out.append((mem[b + 3] | mem[b + 4] << 8, mem[b + 7] | mem[b + 8] << 8,
                        mem[b + 14]))
    return out


def visit(beaten: bool) -> list[tuple[int, int, int]]:
    env = QuintraPyBoyEnv(ROM)
    env.load_state(STATE)
    pb, mem = env.pb, env.pb.memory
    noi = ROM.with_suffix(".noi").read_text()
    rs, ent = sym(noi, "_run_state"), sym(noi, "_entities")
    reset_pilot()
    veil = sym(noi, "_palette_veil")
    try:
        assert mem[rs + 1] == START_ROOM, f"state starts in room {mem[rs + 1]}, not {START_ROOM}"
        assert mem[rs + RS_WARDEN_CELL] == WARDEN_CELL, \
            f"stage 5's Warden cell is {mem[rs + RS_WARDEN_CELL]}, not {WARDEN_CELL}"
        assert mem[rs + RS_PUZZLES] & WARDEN_BOON_BIT, \
            "the court state should carry the beaten first Warden"
        seed_run(mem, rs, RUN_SEED)
        if not beaten:
            mem[rs + RS_PUZZLES] &= ~WARDEN_BOON_BIT & 0xFF
        # The maintained pilot walks west into room 91, as the soak did.
        for frame in range(WALK_FRAMES):
            if mem[env.addrs["_loop_current_screen"]] == ROOM:
                env._set_action(controller_action(env.observe(), frame))
            pb.tick()
            if mem[rs + 1] == WARDEN_ROOM and mem[veil] == 0:
                break
        else:
            raise SystemExit(f"[warden-respawn] FAIL: no shown room {WARDEN_ROOM} within "
                             f"{WALK_FRAMES} frames (room {mem[rs + 1]}, veil {mem[veil]})")
        # room_counter flips and the veil stays down while the generator is
        # still running (~25 frames on this court: the arrival frame stays
        # on screen, #1071); the spawn repair comes at its end. Count once
        # the game loop runs again.
        env._set_action(0)
        lfc = env.addrs["_loop_frame_counter"]
        last, settled = mem[lfc], 0
        for _ in range(240):
            pb.tick()
            settled = settled + 1 if mem[lfc] != last else 0
            last = mem[lfc]
            if settled >= 60:
                break
        else:
            raise SystemExit("[warden-respawn] FAIL: the game loop never ran again in room 91")
        return sentinels(mem, ent)
    finally:
        env.pb.stop(save=False)


def main() -> None:
    for path in (ROM, STATE):
        if not path.exists():
            raise SystemExit(f"[warden-respawn] FAIL: missing {path} (run make)")
    fresh = visit(beaten=False)
    assert len(fresh) == 1, \
        f"control: a first visit to the Warden cell should meet one Warden, saw {fresh}"
    again = visit(beaten=True)
    assert not again, \
        f"a beaten Warden came back on re-entry (#1516): {again}"
    x, y, hp = fresh[0]
    print(f"[warden-respawn] PASS a first visit meets the {hp}-HP Warden at ({x},{y});"
          " once beaten, its cell stays empty")


if __name__ == "__main__":
    main()
