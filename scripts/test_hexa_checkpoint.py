#!/usr/bin/env python3
"""ROM contract (#1300): a fall in Hexa Dragmar's sanctum is a checkpoint.

Hexa is meant to be learned over several attempts, so a death there keeps the
suspend save the sanctum's entry wrote (as #579 does for a Colossus arena
door): Game Over offers CONTINUE AT GATE, the run is not recorded as over,
and the title's CONTINUE drops the hero back into the sanctum against a
fresh Hexa with the HP it entered with. Before this, the fall wiped the save
and ended the run (Game Over offered TRY EASY MODE).

  uv run --with pyboy --with pillow python scripts/test_hexa_checkpoint.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import test_hexa_dragmar as th  # noqa: E402
from quintra_sram import META_BANK, SUSPEND_BANK, sram_read, sram_u16  # noqa: E402

SCREEN_TITLE, SCREEN_ROOM, SCREEN_GAMEOVER = 1, 5, 11


def font_tiles(text):
    return bytes(0 if c == " " else ord(c) - ord("A") + 11 for c in text)


def put_fix8(m, address, pixels):
    raw = pixels << 8
    for i in range(4):
        m[address + i] = (raw >> (i * 8)) & 0xFF


def main():
    pb = th.qualified_sanctum()
    m = pb.memory
    pl, en = th.PL, th.EN
    fails = []

    def check(ok, msg):
        if not ok:
            fails.append(msg)

    try:
        def suspend():
            return sram_read(pb, SUSPEND_BANK, 0xA000, 2) == b"QS"

        def runs():
            return (sram_u16(pb, META_BANK, 0xA005)
                    if sram_read(pb, META_BANK, 0xA000, 2) == b"QM" else 0)

        check(m[th.HEXA_ON] == 1 and suspend(), "the sanctum's entry left no suspend save")
        door_hp, runs0 = m[pl + 2], runs()
        core_hp = m[en + m[th.HEXA_CORE] * th.ENTITY + 14]

        # Fight a little: three heads out and the next one open (#1818). Then
        # one fatal hostile shot through combat_resolve.
        th.clear_to_phase(pb, 2)
        for _ in range(900):
            if m[th.SPOT] < 5 and m[th.OWED]:
                break
            th.hold_safe(pb)
            pb.tick()
        th.quiet(pb)
        m[th.UNSPAWNED] = m[th.OWED] = 0
        for _ in range(60):
            th.hold_safe(pb)
            pb.tick()
        heads = [m[th.LIMB_STATE + i] == th.OUT for i in range(5)]
        check(sum(heads) == 3 and m[th.HEAD_OPEN] < 5, f"no fight to lose: out {heads}, open {m[th.HEAD_OPEN]}")
        m[pl + 2], m[pl + 15] = 1, 0
        px = m[pl + 9] | (m[pl + 10] << 8)
        py = m[pl + 11] | (m[pl + 12] << 8)
        shot = next(en + i * 28 for i in range(32) if not (m[en + i * 28 + 1] & 1))
        for i in range(28):
            m[shot + i] = 0
        m[shot], m[shot + 1] = 1, 3
        put_fix8(m, shot + 2, px + 5)
        put_fix8(m, shot + 6, py + 9)
        m[shot + 14], m[shot + 16], m[shot + 25], m[shot + 26] = 1, 20, 0x77, 4
        for _ in range(600):
            pb.tick()
            if m[th.SCREEN] == SCREEN_GAMEOVER:
                break
        check(m[th.SCREEN] == SCREEN_GAMEOVER, "the fatal hit never reached Game Over")
        for _ in range(400):
            pb.tick()
        bg = 0x9C00 if (m[0xFF40] & 0x08) else 0x9800
        row13 = bytes(m[bg + 13 * 32:bg + 13 * 32 + 20])
        offered = font_tiles("CONTINUE AT GATE") in row13
        print(f"fall: Game Over offers CONTINUE AT GATE {offered}, suspend save {suspend()}, "
              f"runs {runs0} -> {runs()}")
        check(offered, "Game Over did not offer the sanctum checkpoint")
        check(suspend(), "a sanctum fall wiped the suspend save")
        check(runs() == runs0, f"a checkpointed fall was recorded as a finished run ({runs0} -> {runs()})")

        th.press(pb, "start")
        for _ in range(300):
            pb.tick()
            if m[th.SCREEN] == SCREEN_TITLE:
                break
        check(m[th.SCREEN] == SCREEN_TITLE, "Game Over did not return to the title")
        for _ in range(90):
            pb.tick()
        for _ in range(6):
            th.press(pb, "a")
            for _ in range(60):
                pb.tick()
            if m[th.SCREEN] == SCREEN_ROOM:
                break
        for _ in range(120):
            pb.tick()
        core = m[th.HEXA_CORE]
        hp_now = m[en + core * th.ENTITY + 14] if core < 32 else None
        print(f"continue: screen {m[th.SCREEN]}, hexa {m[th.HEXA_ON]}, core HP {hp_now} "
              f"(entry {core_hp}), hero HP {m[pl + 2]} (entry {door_hp})")
        check(m[th.SCREEN] == SCREEN_ROOM and m[th.HEXA_ON] == 1,
              "CONTINUE did not resume in the sanctum")
        check(hp_now == core_hp, f"the retried Hexa is not fresh: {hp_now} vs {core_hp}")
        check(m[pl + 2] == door_hp, f"the retry did not restore the entry HP: {m[pl + 2]} vs {door_hp}")
        # #1818: every head whole again, drawn and in the rules.
        states = [m[th.LIMB_STATE + i] for i in range(5)]
        hps = [m[th.HEAD_HP_AT + i] for i in range(5)]
        check(th.OUT not in states and len(set(hps)) == 1 and hps[0] and m[th.HEAD_OPEN] == 255
              and not m[th.HEADS_OUT] and not m[th.HEART] and m[th.PHASE] == 0,
              f"the retry kept the old fight: heads {states}, HP {hps}, open {m[th.HEAD_OPEN]}, "
              f"out {m[th.HEADS_OUT]}, heart {m[th.HEART]}, act {m[th.PHASE]}")
        import test_hexa_carapace as carapace
        check(not carapace.tile_faults(m) and not carapace.map_faults(m),
              f"the retry shows the old fight: {carapace.tile_faults(m)[:3]} {carapace.map_faults(m)[:3]}")
        # #1529: the retried fight plays Hexa's own theme (MUSIC_HEXA).
        track = m[th.addr("_music_track_id")]
        check(track == 25, f"the retried sanctum plays track {track}, not Hexa's theme (25)")
    finally:
        pb.stop(save=False)
    for f in fails:
        print("FAIL:", f)
    print("PASS" if not fails else f"FAIL ({len(fails)})")
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
