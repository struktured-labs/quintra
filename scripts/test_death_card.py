#!/usr/bin/env python3
"""Death card + CHOOSE YOUR VESSEL, all five heroes (lane 14 design fold).

For every class: pick it on the class screen (checks the epithet/vow rows),
start a run, take a fatal hostile shot, and check the death card shows that
hero's REAL class sprite at 2x (OBJ palette 1 == the class body palette the
class screen used), the big score, and a lore line. Screenshots go to
tmp/death_card/ for review.

The death card is parked (d354dc66: main keeps its #189 GAME OVER), and
death_screen.c compiles only with -DQUINTRA_DEATH_CARD. Without the card in
the ROM the card half is skipped and the five CHOOSE YOUR VESSEL pages, which
are live, are still checked (#369). The flag alone does not revive the card:
death still routes to gameover.c until the other revival steps at the top of
death_screen.c are done too (point gameover_enter/gameover_tick at
death_screen_enter/death_screen_tick, call death_record_now from
room_start_death). A flag-only build fails with one message naming that
routing (#806).

usage: uv run --with pyboy python scripts/test_death_card.py
"""
import re
import shutil
import sys
import tempfile
from pathlib import Path

from pyboy import PyBoy

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom/working/quintra.gbc"
NOI = ROM.with_suffix(".noi").read_text()
OUT = ROOT / "tmp/death_card"

EPITHETS = ["FANG OF FLAME", "SCALE OF STONE", "WING OF SHADOW",
            "FIN OF TIDE", "STING OF BLOOM"]
VOWS = ["FANG GUARDS FLAME", "SCALE HOLDS STONE", "WING READS SHADOW",
        "FIN REMEMBERS TIDE", "STING DEFIES ROT"]
NAMES = ["wolfkin", "sauran", "corvin", "picsean", "vespine"]


def addr(name):
    m = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)
    if not m:
        raise RuntimeError(f"missing symbol {name}")
    return int(m.group(1), 16)


RS, PL, EN, SCREEN, DEATH_TIMER, REACH_QUEUE = map(addr, (
    "_run_state", "_player", "_entities", "_loop_current_screen", "_death_timer",
    "_reach_queue"))
DS_PHASE = REACH_QUEUE + 196   # death_screen_phase, SCRATCH_GAMEOVER[0] (#572)
CARD_BUILT = "DEF _death_screen_enter " in NOI   # -DQUINTRA_DEATH_CARD
DS_ENTER = addr("_death_screen_enter") if CARD_BUILT else None   # bank<<16|addr


def font_tiles(text):
    return bytes(0 if c == " " else ord(c) - ord("A") + 11 for c in text)


def press(pb, button, held=4, released=4):
    pb.button_press(button)
    for _ in range(held):
        pb.tick()
    pb.button_release(button)
    for _ in range(released):
        pb.tick()


def bg_row(pb, y, x, n, attrs=False):
    base = 0x9C00 if (pb.memory[0xFF40] & 0x08) else 0x9800
    # Banked read: a host write to VBK can land between the game's own
    # VBK=1 attribute writes and turn them into tile writes.
    bank = 1 if attrs else 0
    return bytes(pb.memory[bank, base + y * 32 + x:base + y * 32 + x + n])


def obj_palette(pb, slot):
    # Read back through the CGB palette ports from the TEST side only; the
    # cartridge itself never reads OCPD.
    out = []
    for i in range(8):
        pb.memory[0xFF6A] = slot * 8 + i
        out.append(pb.memory[0xFF6B])
    return bytes(out)


def put_fix8(pb, address, pixels):
    raw = pixels << 8
    for i in range(4):
        pb.memory[address + i] = (raw >> (i * 8)) & 0xFF


def run_class(k, failures):
    with tempfile.TemporaryDirectory(prefix="quintra-dcard-") as td:
        cart = Path(td) / "quintra.gbc"
        shutil.copy2(ROM, cart)
        pb = PyBoy(str(cart), window="null", cgb=True)
        for _ in range(240):
            pb.tick()
        press(pb, "start")
        for _ in range(30):
            pb.tick()
        for _ in range(k):
            press(pb, "down")
        for _ in range(12):
            pb.tick()
        name = NAMES[k]
        if bg_row(pb, 0, 1, 18) != font_tiles("CHOOSE YOUR VESSEL"):
            failures.append(f"{name}: class header not CHOOSE YOUR VESSEL")
        ep = EPITHETS[k]
        if bg_row(pb, 10, 2, len(ep)) != font_tiles(ep):
            failures.append(f"{name}: epithet row != {ep}")
        if bg_row(pb, 10, 2, len(ep), attrs=True) != bytes([7] * len(ep)):
            failures.append(f"{name}: epithet not in the kit panel's gold")
        vow = VOWS[k]
        if bg_row(pb, 16, 1 + (18 - len(vow)) // 2, len(vow)) != font_tiles(vow):
            failures.append(f"{name}: vow row != {vow}")
        class_body = obj_palette(pb, 1)
        pb.screen.image.save(OUT / f"vessel-{name}.png")
        if not CARD_BUILT:
            pb.stop(save=False)
            return
        press(pb, "a")
        for _ in range(240):
            pb.tick()
            if pb.memory[SCREEN] == 5:
                break
        for _ in range(60):
            pb.tick()
        if pb.memory[SCREEN] != 5:
            failures.append(f"{name}: never reached ROOM ({pb.memory[SCREEN]})")
            pb.stop(save=False)
            return
        card_entered = []
        pb.hook_register(DS_ENTER >> 16, DS_ENTER & 0xFFFF,
                         lambda ctx: ctx.append(1), card_entered)
        pb.memory[RS + 14] = 0x80   # score 1920 (little endian 0x0780)
        pb.memory[RS + 15] = 0x07
        pb.memory[PL + 2] = 1
        pb.memory[PL + 15] = 0
        px = pb.memory[PL + 9] | (pb.memory[PL + 10] << 8)
        py = pb.memory[PL + 11] | (pb.memory[PL + 12] << 8)
        for _ in range(200):
            if pb.memory[SCREEN] == 11:
                break
            if not pb.memory[DEATH_TIMER]:
                slot = next((EN + i * 28 for i in range(32)
                             if not (pb.memory[EN + i * 28 + 1] & 1)), None)
                if slot is not None and pb.memory[PL + 2]:
                    for i in range(28):
                        pb.memory[slot + i] = 0
                    pb.memory[slot] = 1
                    pb.memory[slot + 1] = 3
                    put_fix8(pb, slot + 2, px + 5)
                    put_fix8(pb, slot + 6, py + 9)
                    pb.memory[slot + 14] = 1
                    pb.memory[slot + 16] = 20
                    pb.memory[slot + 25] = 0x77
                    pb.memory[slot + 26] = 4
                    pb.memory[PL + 15] = 0
            pb.tick()
        if pb.memory[SCREEN] != 11:
            failures.append(f"{name}: never reached the death card")
            pb.stop(save=False)
            return
        for _ in range(60):
            pb.tick()
        if not card_entered:
            failures.append(
                f"{name}: death card is compiled in but death never entered "
                "death_screen_enter; finish the revival at the top of "
                "src/game/death_screen.c (route gameover_enter/gameover_tick "
                "to the card, call death_record_now) (#806)")
            pb.stop(save=False)
            return
        if pb.memory[DS_PHASE] != 0:
            failures.append(f"{name}: skull pop phase missing")
        pb.screen.image.save(OUT / f"death-pop-{name}.png")
        for _ in range(300):
            if pb.memory[DS_PHASE] == 1:
                break
            pb.tick()
        if pb.memory[DS_PHASE] != 1:
            failures.append(f"{name}: skull never handed over to the card")
        for _ in range(110):   # into the hopeful half of the loop
            pb.tick()
        if bg_row(pb, 4, 11, 5) != bytes(0x40 + 14 + d for d in (0, 1, 9, 2, 0)):
            failures.append(f"{name}: big score is not 01920")
        if not any(bg_row(pb, 13, 1, 18)):
            failures.append(f"{name}: lore line blank")
        if obj_palette(pb, 1) != class_body:
            failures.append(f"{name}: death-card hero palette != class palette")
        oam = bytes(pb.memory[0xFE00:0xFE00 + 64])
        if any(oam[i * 4 + 2] != i or (oam[i * 4 + 3] & 0x0F) != 0x09
               for i in range(16)):
            failures.append(f"{name}: 2x hero OBJs not set up")
        pb.screen.image.save(OUT / f"death-card-{name}.png")
        pb.stop(save=False)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    failures = []
    for k in range(5):
        run_class(k, failures)
    for f in failures:
        print("FAIL", f)
    if failures:
        sys.exit(1)
    what = ("death card + vessel screen" if CARD_BUILT
            else "vessel screen (death card parked, not in this ROM)")
    print(f"PASS {what}, 5 heroes; screenshots in {OUT}")


if __name__ == "__main__":
    main()
