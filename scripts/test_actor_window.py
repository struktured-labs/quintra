#!/usr/bin/env python3
"""Live-ROM contract: OBJ 208..223 shows the right actor.

Peaceful big actors (wayfarer 208, merchant 212, ...) and the 16x16 dungeon
specialists (Hex Walker and Bane Brute 208, Zag Dart and Vault Hand 212, ...)
share these tiles. Two clashes were seen in play:

  court   a Hex Walker streamed in the stage 2 foyer left the turn-court
          wayfarer drawn as a blue wizrobe until a conversation reloaded
          the room's tiles.
  resume  leaving the Pack reloads the civic atlas, so a live Zag Dart in a
          Riftwild field drew as the merchant until its next animation beat.

Usage: PYTHONPATH=scripts/quintra_sitecustomize \
       uv run --with pyboy==2.7.0 python scripts/test_actor_window.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import numpy as np

import quintra_vram
from make_stage_states import (
    advance_to_court, boot_to_stage, select_rom_topology, symbol_addresses,
)
from test_overworld import exit_at
from test_riftwild_landmarks import ROUTE, boot_world

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom/working/quintra.gbc"
ENTITY_SIZE = 28
ENT_ENEMY, ENT_PICKUP = 2, 3
PICKUP_WAYFARER = 21
HEX_WALKER, BANE_BRUTE, ZAG_DART = 36, 38, 39
SCREEN_ROOM, SCREEN_INVENTORY = 5, 9
FAIL: list[str] = []


def check(ok: bool, message: str) -> None:
    print(("  ok   " if ok else "  FAIL ") + message)
    if not ok:
        FAIL.append(message)


def c_bytes(path: str, name: str) -> bytes:
    text = (ROOT / path).read_text()
    body = re.search(name + r"\[\d*\] = \{(.*?)\};", text, re.S).group(1)
    return bytes(int(x, 16) for x in re.findall(r"0x[0-9A-Fa-f]{2}", body))


RESIDENT = c_bytes("src/render/tiles_town.c", "sprite_town_resident_big")
ATLAS = c_bytes("src/render/enemy_anim_gen.c", "enemy_anim_atlas")
UNIT = c_bytes("src/render/enemy_anim_gen.c", "enemy_anim_unit")
TILES = c_bytes("src/render/enemy_anim_gen.c", "enemy_anim_tiles")


def frames(eid: int) -> list[bytes]:
    unit, n = UNIT[eid], TILES[eid]
    return [ATLAS[(unit + k * n) * 16:(unit + k * n + n) * 16] for k in (0, 1)]


def vram(pb, tile: int, count: int) -> bytes:
    # Bank 0 by name. A frame can end while the game has bank 1 selected (every
    # 16th in the court, a hostile's animation), and a plain read then sees that
    # bank: blank here. One frame's shift put the check on it (#1843).
    return bytes(quintra_vram.vram(pb, 0, 0x8000 + tile * 16, 0x8000 + (tile + count) * 16))


def entities(pb, en: int, kind: int):
    for slot in range(32):
        e = en + slot * ENTITY_SIZE
        if pb.memory[e] == kind and pb.memory[e + 1] & 1:
            yield e


def press(pb, button: str, held: int = 8, released: int = 16) -> None:
    pb.button_press(button)
    pb.tick(held)
    pb.button_release(button)
    pb.tick(released)


def first_lit_frame(pb, limit: int = 120) -> int:
    """Tick until the resumed room is drawn (more than one colour)."""
    for frame in range(limit):
        pb.tick()
        shot = pb.screen.ndarray[:, :, :3].reshape(-1, 3)
        if len(np.unique(shot, axis=0)) > 1:
            return frame
    return -1


def court_case() -> None:
    print("[actor-window] stage 2 court after a foyer Hex Walker")
    select_rom_topology(ROM)
    addrs = symbol_addresses(ROM)
    en = addrs["_entities"]
    stage = 1
    pb, _ram, _entry = boot_to_stage(ROM, addrs, stage, "normal", 0)
    try:
        foyer = list(entities(pb, en, ENT_ENEMY))
        check(bool(foyer), "the stage 2 foyer has a hostile to stand in")
        walker = foyer[0]
        pb.memory[walker + 17] = HEX_WALKER
        pb.memory[walker + 12] = 208
        pb.tick(40)
        check(vram(pb, 208, 4) in frames(HEX_WALKER),
              "the walker streams its robe into 208..211")
        advance_to_court(pb, addrs, stage)
        pb.tick(60)
        way = [e for e in entities(pb, en, ENT_PICKUP)
               if pb.memory[e + 17] == PICKUP_WAYFARER]
        check(len(way) == 1, "the turn court holds its wayfarer")
        check(vram(pb, 208, 4) == RESIDENT,
              "the court wayfarer draws as the elder, not the wizrobe")
        clash = [pb.memory[e + 17] for e in entities(pb, en, ENT_ENEMY)
                 if pb.memory[e + 17] in (HEX_WALKER, BANE_BRUTE)]
        check(not clash, f"no 208-window specialist shares the court ({clash})")
    finally:
        pb.stop(save=False)


def resume_case() -> None:
    print("[actor-window] Riftwild field: Zag Dart after the Pack")
    addrs = symbol_addresses(ROM)
    en = addrs["_entities"]
    screen = addrs["_loop_current_screen"]
    pb = boot_world()
    try:
        dart = None
        for _screen, x, y in ROUTE:
            exit_at(pb, x, y)
            pb.tick(20)
            live = list(entities(pb, en, ENT_ENEMY))
            if live:
                dart = live[0]
                break
        check(dart is not None, "the Riftwild route reaches a field with a hostile")
        if dart is None:
            return
        pb.memory[dart + 17] = ZAG_DART
        pb.memory[dart + 12] = 212
        pb.tick(40)
        check(vram(pb, 212, 4) in frames(ZAG_DART),
              "the dart streams its wings into 212..215")
        press(pb, "start")
        pb.tick(20)
        check(pb.memory[screen] == SCREEN_INVENTORY, "START opens the Pack")
        press(pb, "b", held=5, released=0)
        lit = first_lit_frame(pb)
        check(lit >= 0 and pb.memory[screen] == SCREEN_ROOM,
              "B resumes the field")
        check(vram(pb, 212, 4) in frames(ZAG_DART),
              "the first resumed frame draws the dart, not the merchant")
    finally:
        pb.stop(save=False)


def main() -> int:
    court_case()
    resume_case()
    if FAIL:
        print(f"[actor-window] FAIL: {len(FAIL)} check(s)")
        return 1
    print("[actor-window] PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
