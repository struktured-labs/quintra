#!/usr/bin/env python3
"""ROM contract (#579): a fall in a live Colossus fight keeps the arena-door
suspend save, so the title's CONTINUE retries the fight instead of replaying
the stage. Normal and Easy both get it; the run is not recorded as over.

Uses the progression-matched boss checkpoints from ``make stage-states``
(stage 1 Normal, stage 3 Normal = Cinder Rex, stage 3 Easy). Death anywhere
else still wipes the suspend save: ``test_gameover.py`` keeps that contract.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from quintra_pyboy_env import DEFAULT_ROM, QuintraPyBoyEnv
from quintra_sram import META_BANK, SUSPEND_BANK, sram_read, sram_u16

ROOT = Path(__file__).resolve().parent.parent
STATES = ROOT / "tmp/stage-states"
SCREEN_TITLE, SCREEN_ROOM, SCREEN_GAMEOVER = 1, 5, 11
CASES = (("quintra-stage-01-boss-wolfkin.pyboy", "normal"),
         ("quintra-stage-03-boss-corvin.pyboy", "normal"),
         ("quintra-stage-03-boss-picsean-easy.pyboy", "easy"))


def font_tiles(text):
    return bytes(0 if c == " " else ord(c) - ord("A") + 11 for c in text)


def put_fix8(mem, address, pixels):
    raw = pixels << 8
    for i in range(4):
        mem[address + i] = (raw >> (i * 8)) & 0xFF


def tick(pb, n):
    for _ in range(n):
        pb.tick()


def press(pb, button):
    pb.button_press(button)
    tick(pb, 4)
    pb.button_release(button)
    tick(pb, 4)


def giant(obs):
    return next((h for h in obs["hostiles"] if h["giant"]), None)


def run_case(env, name, difficulty):
    obs = env.load_state(STATES / name)
    pb, mem, a = env.pb, env.pb.memory, env.addrs
    pl, en, screen = a["_player"], a["_entities"], a["_loop_current_screen"]
    assert obs["screen"] == SCREEN_ROOM and giant(obs), f"{name}: not a live Colossus fight"
    boss_room, boss_hp = obs["room"], giant(obs)["hp"]
    assert sram_read(pb, SUSPEND_BANK, 0xA000, 2) == b"QS", \
        f"{name}: the arena door left no suspend save"
    door_hp = mem[pl + 2]
    runs = sram_u16(pb, META_BANK, 0xA005) if sram_read(pb, META_BANK, 0xA000, 2) == b"QM" else 0

    # Fight a little so the fall happens mid-fight, then deliver one fatal
    # hostile projectile through combat_resolve() (as test_gameover.py does).
    tick(pb, 120)
    mem[pl + 2] = 1
    mem[pl + 15] = 0
    px = mem[pl + 9] | (mem[pl + 10] << 8)
    py = mem[pl + 11] | (mem[pl + 12] << 8)
    shot = next(en + i * 28 for i in range(32) if not (mem[en + i * 28 + 1] & 1))
    for i in range(28):
        mem[shot + i] = 0
    mem[shot] = 1
    mem[shot + 1] = 3
    put_fix8(mem, shot + 2, px + 5)
    put_fix8(mem, shot + 6, py + 9)
    mem[shot + 14] = 1
    mem[shot + 16] = 20
    mem[shot + 25] = 0x77
    mem[shot + 26] = 4
    # Normal's stage 1-3 Colossus fights cut every hit with a carried
    # remainder (#661); a full carry makes this one cost at least 1 HP.
    noi = Path(DEFAULT_ROM).with_suffix(".noi").read_text()
    carry = int(re.search(r"DEF _colossus_soak_carry 0x([0-9A-Fa-f]+)", noi).group(1), 16)
    mem[carry] = 99
    for _ in range(240):
        pb.tick()
        if mem[screen] == SCREEN_GAMEOVER:
            break
    assert mem[screen] == SCREEN_GAMEOVER, f"{name}: the fatal hit never reached Game Over"

    tick(pb, 400)
    bg = 0x9C00 if (mem[0xFF40] & 0x08) else 0x9800
    row13 = bytes(mem[bg + 13 * 32:bg + 13 * 32 + 20])
    assert font_tiles("CONTINUE AT GATE") in row13, \
        f"{name}: Game Over did not offer the Colossus checkpoint: {list(row13)}"
    assert sram_read(pb, SUSPEND_BANK, 0xA000, 2) == b"QS", \
        f"{name}: a Colossus fall wiped the arena-door suspend save"
    if runs or sram_read(pb, META_BANK, 0xA000, 2) == b"QM":
        assert sram_u16(pb, META_BANK, 0xA005) == runs, \
            f"{name}: a checkpointed fall was recorded as a finished run"

    press(pb, "start")
    for _ in range(300):
        pb.tick()
        if mem[screen] == SCREEN_TITLE:
            break
    assert mem[screen] == SCREEN_TITLE, f"{name}: Game Over did not return to the title"
    tick(pb, 90)
    for _ in range(6):
        press(pb, "a")
        tick(pb, 60)
        if mem[screen] == SCREEN_ROOM:
            break
    tick(pb, 120)
    obs = env.observe(include_tiles=False)
    assert obs["screen"] == SCREEN_ROOM, f"{name}: CONTINUE did not resume the run"
    assert obs["room"] == boss_room, \
        f"{name}: CONTINUE resumed room {obs['room']}, not the Colossus arena {boss_room}"
    g = giant(obs)
    assert g and g["hp"] == boss_hp, \
        f"{name}: the retried Colossus is not fresh: {g and g['hp']} vs {boss_hp}"
    assert obs["hp"] == door_hp, \
        f"{name}: the retry did not restore door HP: {obs['hp']} vs {door_hp}"
    print(f"[colossus-checkpoint] {name} ({difficulty}): fall -> CONTINUE -> "
          f"room {boss_room}, boss {boss_hp} HP, hero {door_hp} HP")


def main() -> int:
    missing = [n for n, _ in CASES if not (STATES / n).exists()]
    if missing:
        print(f"[colossus-checkpoint] FAIL missing stage states (make stage-states): {missing}")
        return 1
    env = QuintraPyBoyEnv(DEFAULT_ROM)
    try:
        for name, difficulty in CASES:
            run_case(env, name, difficulty)
    finally:
        env.close()
    print("[colossus-checkpoint] PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
