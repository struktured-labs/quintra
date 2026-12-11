#!/usr/bin/env python3
"""Lore A3 + A6 live-ROM contract (lane 14).

A3: (with the harness's cutscene mute lifted) walking up to a Colossus
    door shows the boss title card (dialog screen)
    with the final boss name. An immediate A cannot skip it, a later A
    returns to the live room, and the same approach does not show it again.
A6: walking near a dungeon wayfarer, without pressing anything, shows its
    lore line in a strip under the HUD (window row 1, WY 136 -> 128) for
    about two seconds. Then the HUD returns and the bark stays spent.

usage: PYTHONPATH=scripts/quintra_sitecustomize \\
       uv run --with pyboy python scripts/test_colossus_card_barks.py
"""
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_stage_states import (advance_to_sanctuary, boot_to_stage,  # noqa: E402
                               dungeon_size, graph_direction, put16,
                               select_rom_topology, symbol_addresses)
from test_dialogue import boot_waypoint  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom/working/quintra.gbc"
NOI = ROM.with_suffix(".noi").read_text()
OUT = ROOT / "tmp" / "lore_a3_a6"
SCREEN_ROOM, SCREEN_DIALOG = 5, 10
HUD_BLANK = 8
NAMES = ["HARKSTONE", "STORM SERPENT", "CINDER REX", "RIMEWEAVER", "BOGHEART",
         "DUSKHARROW", "SUN GOLEM", "BLOOD HYDRA", "THE UNNAMER"]
LINES = [
    ("IT HEARS YOUR NAME", "STONE THAT LISTENS", "IT HEARD THE TEAR"),
    ("COIL OF THE ROOTS", "ROOTS FED IT RAIN", "NOW IT EATS STORMS"),
    ("THE KILN KING", "THE KILN WOKE IT", "ASH KEEPS THE OATH"),
    ("IT BINDS THE THAW", "IT SPINS THE COLD", "INTO SILVER WEBS"),
    ("THE DROWNED PULSE", "A HEART SANK HERE", "STILL IT BEATS"),
    ("SCYTHE AT THE GATE", "ITS SCYTHE KEEPS", "NONE PASS TWICE"),
    ("NOON WITHOUT END", "GOLD THAT RECALLS", "THE FIRST FIRE"),
    ("THREE MOUTHS BLEED", "THE MOON BLEEDS", "INTO THREE MOUTHS"),
    ("LORD OF THE VOID", "IT EATS NAMES", "THEN THE ROADS"),
]
FAIL = []


def addr(name):
    m = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)
    if not m:
        raise SystemExit(f"missing symbol {name}")
    return int(m.group(1), 16)


SCREEN, PL, BARK = addr("_loop_current_screen"), addr("_player"), addr("_bark_state")
MUTE = addr("_attract_mute")


def check(ok, msg):
    print(("ok   " if ok else "FAIL ") + msg, flush=True)
    if not ok:
        FAIL.append(msg)


def font_tiles(text):
    return bytes(0 if c == " " else ord(c) - ord("A") + 11 for c in text)


def bg_has(pb, text):
    # Banked read: a host write to VBK can land between the game's own
    # VBK=1 attribute writes (the card paints across a frame boundary) and
    # turn them into tile writes, blanking letters.
    base = 0x9C00 if (pb.memory[0xFF40] & 0x08) else 0x9800
    want = font_tiles(text)
    return any(want in bytes(pb.memory[0, base + y * 32:base + y * 32 + 20])
               for y in range(18))


def tap(pb, button, held=6, released=8):
    pb.button_press(button)
    for _ in range(held):
        pb.tick()
    pb.button_release(button)
    for _ in range(released):
        pb.tick()


def colossus_card(stage, addrs):
    pb, _, _ = boot_to_stage(ROM, addrs, stage, "normal", 0)
    try:
        advance_to_sanctuary(pb, addrs, stage)
        # The harness mutes cutscene cards every frame (attract_mute); opt
        # back in now that boot timing no longer matters.
        os.environ["QUINTRA_KEEP_INTRO"] = "1"
        pb.memory[MUTE] = 0
        direction = graph_direction(dungeon_size(stage) - 2, dungeon_size(stage) - 1)
        x, y = {"up": (72, 8), "right": (136, 60), "down": (72, 112),
                "left": (8, 60)}[direction]
        put16(pb, addrs["_player"] + 9, x)
        put16(pb, addrs["_player"] + 11, y)
        for _ in range(180):
            pb.tick()
            if pb.memory[SCREEN] == SCREEN_DIALOG:
                break
        check(pb.memory[SCREEN] == SCREEN_DIALOG,
              f"stage {stage + 1}: Colossus door opens the title card")
        for _ in range(8):
            pb.tick()
        check(bg_has(pb, NAMES[stage]), f"stage {stage + 1}: card names {NAMES[stage]}")
        check(bg_has(pb, "COLOSSUS"), f"stage {stage + 1}: card says COLOSSUS")
        tap(pb, "a", 2, 2)
        check(pb.memory[SCREEN] == SCREEN_DIALOG,
              f"stage {stage + 1}: an immediate A does not skip the card")
        for _ in range(30):
            pb.tick()
        pb.screen.image.save(OUT / f"colossus-card-{stage + 1}.png")
        for line in LINES[stage]:
            check(bg_has(pb, line), f"stage {stage + 1}: card line {line!r}")
        if pb.memory[0xFF40] & 0x02:
            stray = [(pb.memory[0xFE00 + i * 4], pb.memory[0xFE01 + i * 4])
                     for i in range(40) if 16 <= pb.memory[0xFE00 + i * 4] < 160
                     and 8 <= pb.memory[0xFE01 + i * 4] < 168]
            check(not stray, f"stage {stage + 1}: no sprites over the card ({stray})")
        tap(pb, "a")
        for _ in range(30):
            if pb.memory[SCREEN] == SCREEN_ROOM:
                break
            pb.tick()
        check(pb.memory[SCREEN] == SCREEN_ROOM, f"stage {stage + 1}: A returns to the room")
        seen = set()
        for _ in range(120):
            pb.tick()
            seen.add(pb.memory[SCREEN])
        check(SCREEN_DIALOG not in seen,
              f"stage {stage + 1}: the card does not repeat on the same approach")
    finally:
        os.environ.pop("QUINTRA_KEEP_INTRO", None)
        pb.stop(save=False)


def wayfarer_bark():
    pb, speaker = boot_waypoint(0)
    try:
        check(pb.memory[BARK] == 0, "bark armed on room entry")
        check(pb.memory[0xFF4A] == 136, f"HUD at WY 136 before (WY={pb.memory[0xFF4A]})")
        x = pb.memory[speaker + 3] | pb.memory[speaker + 4] << 8
        y = pb.memory[speaker + 7] | pb.memory[speaker + 8] << 8
        put16(pb, PL + 9, x)
        put16(pb, PL + 11, max(0, y - 24))
        for _ in range(6):
            pb.tick()
        check(pb.memory[BARK] & 0x80, f"bark shows near the wayfarer (state {pb.memory[BARK]:#x})")
        check(pb.memory[0xFF4A] == 128, f"strip raises WY to 128 (WY={pb.memory[0xFF4A]})")
        check(pb.memory[SCREEN] == SCREEN_ROOM, "bark does not pause play")
        row = bytes(pb.memory[0, 0x9C20:0x9C34])
        check(sum(t != HUD_BLANK for t in row) >= 10, f"strip holds the line ({list(row)})")
        attrs = bytes(pb.memory[1, 0x9C20:0x9C34])
        check(all((a & 7) == 7 for a in attrs), "strip uses the HUD palette 7")
        pb.screen.image.save(OUT / "wayfarer-bark.png")
        for _ in range(140):
            pb.tick()
        check(pb.memory[0xFF4A] == 136, f"HUD back at WY 136 after ~2 s (WY={pb.memory[0xFF4A]})")
        check(pb.memory[BARK] == 1, "bark spent for this room")
        for _ in range(60):
            pb.tick()
        check(pb.memory[0xFF4A] == 136, "bark does not repeat in the same room")
        # Talking and coming back (a room resume) must not re-arm it. The
        # wayfarer drifts, so stand beside it again first.
        x = pb.memory[speaker + 3] | pb.memory[speaker + 4] << 8
        y = pb.memory[speaker + 7] | pb.memory[speaker + 8] << 8
        put16(pb, PL + 9, x)
        put16(pb, PL + 11, max(0, y - 20))
        for _ in range(4):
            pb.tick()
        tap(pb, "a")
        check(pb.memory[SCREEN] == SCREEN_DIALOG, "A still opens the full conversation")
        tap(pb, "b")
        for _ in range(40):
            pb.tick()
        check(pb.memory[SCREEN] == SCREEN_ROOM, "B returns to the room")
        check(pb.memory[BARK] == 1 and pb.memory[0xFF4A] == 136,
              f"no re-bark after the conversation (state {pb.memory[BARK]}, "
              f"WY {pb.memory[0xFF4A]})")
    finally:
        pb.stop(save=False)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    select_rom_topology(ROM)
    addrs = symbol_addresses(ROM)
    for stage in range(9):
        colossus_card(stage, addrs)
    wayfarer_bark()
    if FAIL:
        print(f"\n{len(FAIL)} FAILED")
        sys.exit(1)
    print(f"PASS colossus card + wayfarer bark; screenshots in {OUT}")


if __name__ == "__main__":
    main()
