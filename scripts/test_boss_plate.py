#!/usr/bin/env python3
"""Live-ROM contract: the (mini)boss HP plate is its own overlay row (#314).

While a stage boss or a miniboss lives, the WINDOW starts one row higher
(WY 128): map row 0 is a 16-segment HP plate and map row 1 is the ordinary
HUD. The contextual lane (Will meter) stays on the HUD and keeps updating
through the fight; it is no longer replaced by the boss bar.

Covered: all nine stage bosses (plate shown full, drains, hides on the kill,
Will lane live), a Pack round trip and a cold CONTINUE in a boss room, and
the miniboss kinds: a Warden Sentinel, a Bellwarden (stage 7+), and the
Dread Reaper hunt target. Stills land in tmp/boss-plate/.
"""
import io
import sys
from pathlib import Path

from pyboy import PyBoy

from make_stage_states import (
    advance_to_boss, advance_to_sanctuary, boot_to_stage, select_rom_topology,
    symbol_addresses,
)
from quintra_topology import dungeon_size, mission_graph
from test_stage_archetypes import addr, generated_room

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom/working/quintra.gbc"
OUT = ROOT / "tmp/boss-plate"

WY, WX, VBK = 0xFF4A, 0xFF4B, 0xFF4F
WIN_MAP = 0x9C00
HUD_HEART_FULL, HUD_HEART_EMPTY = 4, 6
HUD_BLANK, HUD_DIGIT_0 = 8, 9
HUD_BAR_FULL, HUD_BAR_EMPTY = 26, 27
PLATE_SEGS, PLATE_COL = 16, 2
WILL_PAL = 5

ENTITY_SIZE = 28
ENT_ENEMY = 2
ENEMY_STONE_SENTINEL = 1
ENEMY_DREAD_BELL = 20
ENEMY_STAGE_REAPER = 34
ENEMY_AUX_BELLWARDEN = 0xB1
PL_HP_MAX, PL_HP, PL_WILL, PL_LEVEL = 1, 2, 42, 48
SCREEN_ROOM = 5

select_rom_topology(ROM)
A = symbol_addresses(ROM)
EN, PL, RS = A["_entities"], A["_player"], A["_run_state"]
ENCOUNTER_KIND = addr("_room_encounter_kind")   # 6 = HUNT


def win_row(pb, row, bank=0):
    keep = pb.memory[VBK]
    pb.memory[VBK] = bank
    base = WIN_MAP + row * 32
    data = list(pb.memory[base:base + 20])
    pb.memory[VBK] = keep
    return data


def tick(pb, n=1):
    for _ in range(n):
        pb.memory[PL + PL_HP] = pb.memory[PL + PL_HP_MAX]   # stay alive
        pb.tick()


def plate_body(pb):
    """The one live body the HUD plate should follow, or None."""
    kind = pb.memory[ENCOUNTER_KIND]
    for i in range(32):
        e = EN + i * ENTITY_SIZE
        if pb.memory[e] != ENT_ENEMY or not pb.memory[e + 1] & 1:
            continue
        eid = pb.memory[e + 17]
        if eid == ENEMY_STONE_SENTINEL:
            return e
        if eid == ENEMY_DREAD_BELL and pb.memory[e + 19] == ENEMY_AUX_BELLWARDEN:
            return e
        if eid == ENEMY_STAGE_REAPER and kind == 6:
            return e
    return None


def plate_segments(pb):
    row = win_row(pb, 0)
    bar = row[PLATE_COL:PLATE_COL + PLATE_SEGS]
    assert set(bar) <= {HUD_BAR_FULL, HUD_BAR_EMPTY}, f"plate row is not a bar: {row}"
    full = bar.count(HUD_BAR_FULL)
    assert bar == [HUD_BAR_FULL] * full + [HUD_BAR_EMPTY] * (PLATE_SEGS - full), bar
    return full


def assert_hud_row(pb, row, label):
    tiles = win_row(pb, row)
    assert HUD_HEART_FULL <= tiles[0] <= HUD_HEART_EMPTY, (
        f"{label}: HUD hearts not on window row {row}: {tiles}")


def assert_plate_up(pb, label):
    assert pb.memory[WY] == 128, f"{label}: WY {pb.memory[WY]}, want 128 (plate row)"
    assert pb.memory[WX] == 7, f"{label}: WX {pb.memory[WX]}"
    assert pb.memory[0xFF40] & 0x20, f"{label}: window hidden"
    assert_hud_row(pb, 1, label)
    return plate_segments(pb)


def assert_plate_down(pb, label):
    assert pb.memory[WY] == 136, f"{label}: WY {pb.memory[WY]} after the fight, want 136"
    assert_hud_row(pb, 0, label)


def will_lane(pb):
    """Window row 1 cols 12..15 (tiles, palettes) while the plate shows."""
    return win_row(pb, 1)[12:16], [a & 7 for a in win_row(pb, 1, 1)[12:16]]


def check_will_live(pb, label):
    """The Will lane stays on the HUD and redraws during the fight."""
    pb.memory[PL + PL_LEVEL] = 0
    pb.memory[PL + PL_WILL] = 0
    tick(pb, 3)
    tiles0, pals = will_lane(pb)
    assert pals == [WILL_PAL] * 4, f"{label}: lane palettes {pals}, Will is {WILL_PAL}"
    assert tiles0[0] == HUD_DIGIT_0, f"{label}: Will level digit {tiles0}"
    pb.memory[PL + PL_LEVEL] = 2
    tick(pb, 3)
    tiles2, pals = will_lane(pb)
    assert pals == [WILL_PAL] * 4 and tiles2[0] == HUD_DIGIT_0 + 2, (
        f"{label}: Will lane did not update to level 2: {tiles2} {pals}")
    return tiles0, tiles2


def drain_and_hide(pb, body, label, shot=None):
    hp = pb.memory[body + 14]
    tick(pb, 2)
    full = assert_plate_up(pb, label)
    assert full >= 1, f"{label}: plate empty on a live body"
    if shot:
        pb.screen.image.save(shot.with_name(shot.stem + "-full.png"))
    pb.memory[body + 14] = max(1, hp // 4)
    tick(pb, 2)
    drained = assert_plate_up(pb, label)
    assert drained < full, f"{label}: plate did not drain ({full} -> {drained})"
    if shot:
        pb.screen.image.save(shot.with_name(shot.stem + "-drained.png"))
    pb.memory[body] = 0
    pb.memory[body + 1] = 0
    # A finished hunt plays its completion beat before the next HUD poll.
    for _ in range(120):
        tick(pb)
        if pb.memory[WY] == 136:
            break
    assert_plate_down(pb, label)
    if shot:
        pb.screen.image.save(shot.with_name(shot.stem + "-hidden.png"))
    return full, drained


def wait_plate(pb, label, frames=240):
    for _ in range(frames):
        tick(pb)
        if pb.memory[WY] == 128 and plate_body(pb) is not None:
            return plate_body(pb)
    raise AssertionError(f"{label}: plate never rose (WY {pb.memory[WY]}, "
                         f"body {plate_body(pb)})")


def stage_bosses(stages):
    for stage in stages:
        label = f"stage {stage + 1} boss"
        pb, _ram, _ = boot_to_stage(ROM, A, stage, "normal", stage % 5)
        try:
            advance_to_sanctuary(pb, A, stage)
            advance_to_boss(pb, A, stage)
            body = wait_plate(pb, label)
            if stage == 0:
                pb.screen.image.save(OUT / "stage1-boss-plate-will0.png")
                w0, w2 = check_will_live(pb, label)
                pb.screen.image.save(OUT / "stage1-boss-plate-will2.png")
                print(f"[boss-plate] {label}: Will lane live {w0} -> {w2}")
                check_pack_round_trip(pb, label)
                # CONTINUE swaps in a cold-booted emulator; the drain and
                # hide checks then run on the continued fight.
                pb = check_continue(pb, stage, label)
                body = wait_plate(pb, f"{label} after CONTINUE")
            full, drained = drain_and_hide(pb, body, label,
                                           OUT / f"stage{stage + 1}-boss.png")
            print(f"[boss-plate] {label}: plate {full}/16 -> {drained}/16 -> hidden")
        finally:
            pb.stop(save=False)


def check_pack_round_trip(pb, label):
    pb.button_press("start"); tick(pb, 4); pb.button_release("start")
    for _ in range(90):
        tick(pb)
        if pb.memory[A["_loop_current_screen"]] != SCREEN_ROOM:
            break
    assert pb.memory[A["_loop_current_screen"]] != SCREEN_ROOM, "Pack did not open"
    tick(pb, 30)
    pb.button_press("start"); tick(pb, 4); pb.button_release("start")
    for _ in range(120):
        tick(pb)
        if pb.memory[A["_loop_current_screen"]] == SCREEN_ROOM:
            break
    wait_plate(pb, f"{label} after Pack", frames=60)
    assert_plate_up(pb, f"{label} after Pack")
    print(f"[boss-plate] {label}: plate back after a Pack round trip")


def check_continue(pb, stage, label):
    """Cold CONTINUE into the boss room raises the plate again."""
    room = pb.memory[RS + 1]
    battery = io.BytesIO()
    pb.stop(save=True, ram_file=battery)
    battery.seek(0)
    assert battery.read(2) == b"QS", f"{label}: no suspend save in the boss room"
    battery.seek(0)
    pb2 = PyBoy(str(ROM), window="null", cgb=True, ram_file=battery)
    pb2.tick(240)
    for _ in range(4):
        if pb2.memory[A["_loop_current_screen"]] == SCREEN_ROOM:
            break
        pb2.button_press("a"); pb2.tick(4); pb2.button_release("a")
        pb2.tick(120)
    assert pb2.memory[A["_loop_current_screen"]] == SCREEN_ROOM, "CONTINUE failed"
    assert pb2.memory[RS + 1] == room, (
        f"CONTINUE landed in room {pb2.memory[RS + 1]}, want boss room {room}")
    wait_plate(pb2, f"{label} after CONTINUE")
    assert_plate_up(pb2, f"{label} after CONTINUE")
    pb2.screen.image.save(OUT / f"stage{stage + 1}-boss-continue.png")
    print(f"[boss-plate] {label}: plate back after a cold CONTINUE")
    return pb2


def minibosses():
    seed = 0x51A70000
    for stage in (0, 4, 6):
        graph = mission_graph(dungeon_size(stage), seed, stage)
        label = f"stage {stage + 1} Warden"
        found = {}

        def probe(pb, _tiles, label=label, stage=stage, found=found):
            body = wait_plate(pb, label)
            found["id"] = pb.memory[body + 17]
            if stage >= 6:
                # The Bellwarden has no stored max: a Pack resume must not
                # re-read its hurt HP as full.
                hp = pb.memory[body + 14]
                pb.memory[body + 14] = max(1, hp // 4)
                tick(pb, 3)
                hurt = plate_segments(pb)
                check_pack_round_trip(pb, label)
                again = plate_segments(pb)
                assert again == hurt < PLATE_SEGS, (
                    f"{label}: plate {hurt} -> {again} across a Pack resume")
                pb.memory[body + 14] = hp
            drain_and_hide(pb, body, label, OUT / f"stage{stage + 1}-warden.png")

        generated_room(stage, seed, probe=probe, local_room=graph["warden"])
        want = ENEMY_DREAD_BELL if stage >= 6 else ENEMY_STONE_SENTINEL
        assert found.get("id") == want, f"{label}: plate followed id {found}"
        print(f"[boss-plate] {label} (enemy {found['id']}): shown, drains, hides")

    def progressed_backtrack(pb, _addrs):
        pb.memory[RS + 23] |= 0x01
        pb.memory[RS + 53] |= 1 << 4

    def probe_hunt(pb, _tiles):
        body = wait_plate(pb, "Reaper hunt")
        assert pb.memory[body + 17] == ENEMY_STAGE_REAPER, pb.memory[body + 17]
        drain_and_hide(pb, body, "Reaper hunt", OUT / "stage1-reaper-hunt.png")

    generated_room(0, seed, probe=probe_hunt, local_room=4,
                   pre_cross=progressed_backtrack)
    print("[boss-plate] Dread Reaper hunt: shown, drains, hides")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    stages = (0,) if "--quick" in sys.argv else range(9)
    stage_bosses(stages)
    if "--quick" not in sys.argv:
        minibosses()
    print("[boss-plate] PASS plate overlay for bosses and minibosses; "
          "Will lane live in the fight")


if __name__ == "__main__":
    main()
