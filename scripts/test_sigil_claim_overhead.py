#!/usr/bin/env python3
"""Live-ROM contract (#313): a claimed Rift Sigil is held above the head.

On a 3DS stream the Stage 6 and Stage 8 claim ceremonies showed the key
beside the hero's head, or not at all. For every class, this boots Stage 6,
crosses a real maze edge into the large Sigil room (its guard pack left in
place), steps onto the Sigil and watches the whole two-second ceremony:

  * OAM 39 shows the Sigil tile, horizontally centred on the champion's
    16x16 body (hero OAM 0 x + 4), its bottom row 3+ px above the crown;
  * no other sprite with the Sigil tile is drawn on or beside the hero;
  * the ceremony still ends on the KEY CLAIMED dialogue.

SIGIL_SHOTS=dir saves a five-class montage of the held key.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_puzzles as tp  # noqa: E402
from make_stage_states import (  # noqa: E402
    boot_to_stage, cross_graph_edge, normalize_compact_source,
    select_rom_topology, symbol_addresses,
)
from quintra_topology import (  # noqa: E402
    STAGE_START, dungeon_predecessor, dungeon_size, mission_graph,
)

STAGE = 6
SPR_ITEM_RIFT_SIGIL = 151
PICKUP_RIFT_SIGIL = 11
OAM_ICON = 39
LEAD_IN = 3                 # frames the held key may take to reach OAM
SCREEN_DIALOG = 10
CLASSES = ("Wolfkin", "Sauran", "Corvin", "Picsean", "Vespine")
REWARD = tp.addr("_room_major_reward_pending")
SCREEN = tp.addr("_loop_current_screen")


def oam(pb, slot):
    return [pb.memory[0xFE00 + slot * 4 + k] for k in range(4)]


def enter_sigil_room(class_id):
    si = STAGE - 1
    select_rom_topology(tp.ROM)
    addrs = symbol_addresses(tp.ROM)
    pb, _ram, _entry = boot_to_stage(tp.ROM, addrs, si, "normal", class_id)
    seed = sum(pb.memory[tp.RS + 2 + i] << (8 * i) for i in range(4))
    local = mission_graph(dungeon_size(si), seed, si)["sigil"]
    target = STAGE_START[si] + local
    source, direction_id = dungeon_predecessor(local, dungeon_size(si), seed, si)
    pb.memory[tp.RS + 1] = STAGE_START[si] + source
    pb.memory[tp.RS + 6] = 0xFF
    pb.memory[tp.LOCKED] = 0
    pb.memory[tp.COMBAT] = 0
    normalize_compact_source(pb, addrs)
    for i in range(32):
        ep = tp.EN + i * 28
        if pb.memory[ep] == 2:
            pb.memory[ep] = pb.memory[ep + 1] = 0
    direction = ("up", "right", "down", "left")[direction_id]
    cross_graph_edge(pb, tp.PL, tp.TM, direction)
    for _ in range(150):
        pb.tick()
        if pb.memory[tp.RS + 1] == target:
            break
    pb.button_release(direction)
    for _ in range(90):
        pb.tick()
    assert pb.memory[tp.RS + 1] == target, f"{CLASSES[class_id]}: not in Sigil room"
    return pb


def claim(class_id, shots):
    name = CLASSES[class_id]
    pb = enter_sigil_room(class_id)
    sigils = [tp.EN + i * 28 for i in range(32)
              if pb.memory[tp.EN + i * 28] == 3
              and pb.memory[tp.EN + i * 28 + 17] == PICKUP_RIFT_SIGIL]
    assert len(sigils) == 1, f"{name}: expected one Rift Sigil, saw {len(sigils)}"
    ep = sigils[0]
    pb.memory[tp.PL + 15] = 120   # no contact damage while we stand still
    tp.put16(pb, tp.PL + 9, (pb.memory[ep + 3] - 2) & 0xFF)
    tp.put16(pb, tp.PL + 11, (pb.memory[ep + 7] - 9) & 0xFF)
    for _ in range(30):
        pb.tick()
        if pb.memory[REWARD]:
            break
    assert pb.memory[REWARD], f"{name}: stepping on the Sigil did not claim it"
    gaps = set()
    frames = 0
    while pb.memory[REWARD] and frames < 130:
        pb.tick()
        frames += 1
        if not pb.memory[REWARD]:
            break
        hy, hx = oam(pb, 0)[:2]
        iy, ix, it, _ip = oam(pb, OAM_ICON)
        # OAM is double-buffered (#512): when the claim frame overruns, the
        # first ceremony frames can still show the previous build (#679).
        # Allow a short lead-in; once the key is up it must stay up.
        if not gaps and frames <= LEAD_IN and not (it == SPR_ITEM_RIFT_SIGIL and iy):
            continue
        assert it == SPR_ITEM_RIFT_SIGIL and iy, f"{name}: no key in OAM 39"
        assert ix == hx + 4, (
            f"{name}: key x {ix} is not centred over the hero (OAM x {hx})")
        gap = hy - iy - 8
        assert gap >= 3, f"{name}: key only {gap}px above the crown"
        assert gap <= 6, f"{name}: key floats {gap}px off the head"
        gaps.add(gap)
        for slot in range(4, 39):
            y, x, t, _p = oam(pb, slot)
            if t == SPR_ITEM_RIFT_SIGIL and 0 < y < 160:
                assert not (hx - 12 <= x <= hx + 20 and hy - 20 <= y <= hy + 20), (
                    f"{name}: a second Sigil sprite (OAM {slot}) sits beside "
                    f"the hero at {(x, y)} vs hero {(hx, hy)}")
        if frames == 40 and shots is not None:
            img = pb.screen.image.copy().convert("RGB")
            sx, sy = hx - 8, hy - 16
            shots.append(img.crop((sx - 12, sy - 20, sx + 28, sy + 20)))
    for _ in range(10):
        pb.tick()
    assert pb.memory[SCREEN] == SCREEN_DIALOG, (
        f"{name}: ceremony did not end on the KEY CLAIMED page")
    pb.stop(save=False)
    print(f"  {name}: key centred over the head, {min(gaps)}-{max(gaps)} px "
          f"above the crown for {frames} frames")


def main():
    out = os.environ.get("SIGIL_SHOTS")
    shots = [] if out else None
    for class_id in range(5):
        claim(class_id, shots)
    if out:
        from PIL import Image
        sheet = Image.new("RGB", (40 * 5 * 4, 40 * 4))
        for i, im in enumerate(shots):
            sheet.paste(im.resize((160, 160), Image.NEAREST), (i * 160, 0))
        Path(out).mkdir(parents=True, exist_ok=True)
        sheet.save(Path(out) / "sigil_claim_overhead.png")
    print("[sigil-claim-overhead] PASS every class holds the Rift Sigil "
          "above the head in the Stage 6 large room")


if __name__ == "__main__":
    main()
