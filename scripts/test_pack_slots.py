#!/usr/bin/env python3
"""Live-ROM contract for the PACK SLOTS page (#301).

Start a Wolfkin run, poke a Pack (two Rift Bombs, a Power Stone, an Antidote,
an Echo Prism) and the Hookshot key item, then Pack -> SELECT (B ITEMS) ->
SELECT (PACK SLOTS) and check:
  * the 8x2 grid: one icon per filled slot, in slot order, none for empties;
  * USED 05/16 and SLOT nn, and the gold cursor box moving with the d-pad;
  * the ITEM panel: name, stack count, TOOL vs RELIC, EMPTY;
  * EQUIPPED: the Hookshot key icon in gold (it is the equipped B item);
  * a tap on a relic stays on the page; holding A drops one copy;
  * SELECT goes on to GEAR, and a tap on a tool spends it and resumes play.
"""
import os
import sys
from pathlib import Path

import test_b_item_picker as B

OUT = Path(os.environ.get("QUINTRA_PACK_SLOTS_OUT", str(B.ROOT / "tmp" / "pack-slots")))
OUT.mkdir(parents=True, exist_ok=True)

RIFT_BOMB, POWER_STONE, ECHO_PRISM, ANTIDOTE = 40, 22, 34, 49
SPR_RIFT_BOMB, SPR_POWER_STONE, SPR_ECHO, SPR_ANTIDOTE = 152, 133, 145, 238
SPR_WAYGEAR_HOOK = 206
CELL_TILE = 0xF2
SPR_GRID, SPR_KEYS = 8, 24
SCRATCH = B.addr("_reach_queue") + 262   # SCRATCH_PACK_SLOTS (spawn_reach.h)
FAIL = []


def check(ok, msg):
    print(("ok   " if ok else "FAIL ") + msg, flush=True)
    if not ok:
        FAIL.append(msg)


def oam(pb, i):
    b = 0xFE00 + 4 * i
    return pb.memory[b], pb.memory[b + 1], pb.memory[b + 2], pb.memory[b + 3]


def cell_attr(pb, slot):
    col, row = 2 + (slot & 7) * 2, 2 + (2 if slot & 8 else 0)
    vbk = pb.memory[0xFF4F]
    pb.memory[0xFF4F] = 1
    pal = pb.memory[B.map_base(pb) + row * 32 + col] & 7
    pb.memory[0xFF4F] = vbk
    return pal


def text(pb, y):
    return B.decode_row(pb, y, 1, 18)


def pack(pb):
    return list(pb.memory[B.INV0:B.INV0 + 16])


def open_slots(pb):
    B.open_aim(pb)
    B.open_aim(pb)
    check(B.decode_row(pb, 0, 4, 12).strip() == "PACK SLOTS",
          f"SELECT twice opens PACK SLOTS ({B.decode_row(pb, 0, 4, 12)!r})")


def main():
    pb = B.boot_wolfkin_pack()
    try:
        inv = [RIFT_BOMB, RIFT_BOMB, POWER_STONE, ANTIDOTE, ECHO_PRISM] + [0xFF] * 11
        for i, v in enumerate(inv):
            pb.memory[B.INV0 + i] = v
        B.grant(pb, B.ITEM_HOOKSHOT)
        pb.memory[B.ACTIVE] = B.ITEM_HOOKSHOT
        open_slots(pb)

        check("USED 05" in text(pb, 1) and "SLOT 01" in text(pb, 1), f"header counts 5 slots ({text(pb, 1)!r})")
        m = B.map_base(pb)
        boxes = all(pb.memory[m + (2 + (s // 8) * 2) * 32 + 2 + (s % 8) * 2] == CELL_TILE
                    for s in range(16))
        check(boxes, "all 16 cells drawn as boxes")
        want = [SPR_RIFT_BOMB, SPR_RIFT_BOMB, SPR_POWER_STONE, SPR_ANTIDOTE, SPR_ECHO]
        got = [oam(pb, SPR_GRID + s)[2] for s in range(5)]
        check(got == want, f"slot icons in slot order {got}")
        check(all(oam(pb, SPR_GRID + s)[0] == 0 for s in range(5, 16)),
              "empty slots draw no icon")
        check(oam(pb, SPR_GRID + 1)[1] - oam(pb, SPR_GRID)[1] == 16,
              "neighbouring cells are 16 px apart")
        check(cell_attr(pb, 0) == 1 and cell_attr(pb, 1) == 0, "gold cursor on slot 1")
        check("RIFT BOMB" in text(pb, 8).upper() and "X2" in text(pb, 8),
              f"ITEM names the stack ({text(pb, 8)!r})")
        check("TOOL" in text(pb, 9), f"bomb is a TOOL ({text(pb, 9)!r})")
        keys = [oam(pb, SPR_KEYS + k) for k in range(4)]
        shown = [k for k in keys if k[0]]
        check(len(shown) == 1 and shown[0][2] == SPR_WAYGEAR_HOOK
              and shown[0][3] & 7 == 2,
              f"KEYS shows only the equipped Hookshot, in gold ({keys})")
        check("KEYS" in text(pb, 15), "KEYS row labelled")
        B.save_shot(pb, "pack-slots")

        B.press(pb, "right")
        B.press(pb, "right")
        check(pb.memory[SCRATCH] == 2 and cell_attr(pb, 2) == 1 and cell_attr(pb, 0) == 0,
              "RIGHT twice moves the cursor to slot 3")
        check("POWERSTONE" in text(pb, 8).upper().replace(" ", ""),
              f"slot 3 is the Power Stone ({text(pb, 8)!r})")
        check("RELIC" in text(pb, 9) and "ALWAYS ON" in text(pb, 9),
              f"relic reads as always on ({text(pb, 9)!r})")
        B.press(pb, "a")
        pb.tick(10)
        check(pb.memory[B.SCREEN] == B.SCREEN_INVENTORY and pack(pb) == inv,
              "tapping a relic changes nothing")
        B.press(pb, "down")
        check(pb.memory[SCRATCH] == 10 and "EMPTY" in text(pb, 8),
              f"DOWN reaches empty slot 11 ({text(pb, 8)!r})")
        B.press(pb, "left")
        check(pb.memory[SCRATCH] == 9, "LEFT steps back within the row")
        B.press(pb, "up")
        B.press(pb, "left")
        B.press(pb, "left")
        B.press(pb, "left")
        B.press(pb, "left")
        B.press(pb, "left")
        B.press(pb, "left")
        B.press(pb, "left")
        check(pb.memory[SCRATCH] == 2, "LEFT wraps around the row")

        # Hold A on the Power Stone: it drops, and the count follows.
        pb.button_press("a")
        pb.tick(50)
        pb.button_release("a")
        pb.tick(8)
        after = pack(pb)
        check(after.count(POWER_STONE) == 0 and after.count(RIFT_BOMB) == 2,
              f"holding A dropped the Power Stone ({after})")
        check("USED 04" in text(pb, 1), f"header recounts ({text(pb, 1)!r})")
        check(pb.memory[B.SCREEN] == B.SCREEN_INVENTORY, "drop stays on the page")
        B.save_shot(pb, "pack-slots-after-drop")

        B.open_aim(pb)
        check("WAYGEAR" in B.decode_row(pb, 0, 4, 12), "SELECT goes on to GEAR")
        B.press(pb, "b")
        pb.tick(30)
        check(pb.memory[B.SCREEN] == B.SCREEN_ROOM, "B resumes the room")

        # A tap on a tool spends one and resumes play.
        pb.tick(30)
        B.press(pb, "start", held=8, released=16)
        pb.tick(16)
        open_slots(pb)
        check(pb.memory[SCRATCH] == 0, "the cursor starts on slot 1 again")
        slot = pack(pb).index(RIFT_BOMB)
        for _ in range(slot):
            B.press(pb, "right")
        B.press(pb, "a")
        pb.tick(30)
        check(pb.memory[B.SCREEN] == B.SCREEN_ROOM, "using a tool resumes the room")
        check(pack(pb).count(RIFT_BOMB) == 1, f"the tool was spent ({pack(pb)})")
    finally:
        pb.stop(save=False)
    if FAIL:
        print(f"[pack-slots] FAIL: {len(FAIL)} check(s)")
        return 1
    print(f"[pack-slots] PASS  shots in {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
