#!/usr/bin/env python3
"""#2011: The transform still leaves one accessible half-heart after
the midway Kilnback drop has been collected. It must stay clear of fire
through the unfold. test_cinder_kill_hearts leaves both on the floor.
"""
from pathlib import Path
import os

from test_boss_identity import EN, PL, TM, addr, enter_boss, put16
from test_colossal_cinder import (
    CINDER_PHASE, CINDER_ALIVE, keep_alive, clear_hostiles,
)

ROOT = Path(__file__).resolve().parent.parent
ENTITY_SIZE = 28
ENT_PICKUP = 3
EF_ACTIVE = 0x01
PICKUP_HEART_HALF = 0
HP = 14
ROOM_W, ROOM_H = 20, 17
BGT_WALL, BGT_WALL_CRACK = 2, 24

F_TX = addr("_cinder_fire_tx")
F_TY = addr("_cinder_fire_ty")
F_SZ = addr("_cinder_fire_size")
F_TTL = addr("_cinder_fire_ttl")
WORLD_W = addr("_room_world_width")
WORLD_H = addr("_room_world_height")
PREVIEW = Path(os.environ.get(
    "CINDER_HEAL_PREVIEW",
    ROOT / "tmp" / "cinder-rex-phase-heal.png",
))


def entity_xy(pb, ep):
    return pb.memory[ep + 3], pb.memory[ep + 7]


def heart_pickups(pb):
    found = []
    for i in range(32):
        ep = EN + i * ENTITY_SIZE
        if (pb.memory[ep] == ENT_PICKUP
                and pb.memory[ep + 1] & EF_ACTIVE
                and pb.memory[ep + 17] == PICKUP_HEART_HALF):
            found.append(ep)
    return found


def tile_at(pb, tx, ty):
    if tx < 0 or ty < 0 or ty >= ROOM_H:
        return BGT_WALL
    if tx < ROOM_W:
        return pb.memory[TM + ty * ROOM_W + tx]
    return 1  # streamed wide-arena extension is walkable floor


def tile_walkable(tile):
    return tile not in (0, BGT_WALL, BGT_WALL_CRACK)


def footprint_walkable(pb, x, y):
    for dx, dy in ((1, 1), (14, 1), (1, 14), (14, 14)):
        if not tile_walkable(tile_at(pb, (x + dx) >> 3, (y + dy) >> 3)):
            return False
    return True


def overlaps_fire(pb, x, y):
    tx0, ty0 = x >> 3, y >> 3
    tx1, ty1 = (x + 15) >> 3, (y + 15) >> 3
    for i in range(8):
        if not pb.memory[F_TTL + i]:
            continue
        fx, fy, s = pb.memory[F_TX + i], pb.memory[F_TY + i], pb.memory[F_SZ + i]
        if tx1 >= fx and tx0 < fx + s and ty1 >= fy and ty0 < fy + s:
            return True
    return False


def reachable_from_player(pb, x, y):
    px = pb.memory[PL + 9] + 8
    py = pb.memory[PL + 11] + 12
    world_w = pb.memory[WORLD_W] or 160
    world_h = pb.memory[WORLD_H] or 136
    max_tx, max_ty = world_w >> 3, world_h >> 3
    start = (px >> 3, py >> 3)
    goals = {
        ((x + 1) >> 3, (y + 1) >> 3),
        ((x + 14) >> 3, (y + 1) >> 3),
        ((x + 1) >> 3, (y + 14) >> 3),
        ((x + 14) >> 3, (y + 14) >> 3),
    }
    stack = [start]
    seen = {start}
    while stack:
        tx, ty = stack.pop()
        if (tx, ty) in goals:
            goals.remove((tx, ty))
            if not goals:
                return True
        for nx, ny in ((tx - 1, ty), (tx + 1, ty), (tx, ty - 1), (tx, ty + 1)):
            if (nx, ny) in seen:
                continue
            if nx < 0 or ny < 0 or nx >= max_tx or ny >= max_ty:
                continue
            if not tile_walkable(tile_at(pb, nx, ny)):
                continue
            seen.add((nx, ny))
            stack.append((nx, ny))
    return False


def assert_hearts_ok(pb, when):
    hearts = heart_pickups(pb)
    assert len(hearts) == 1, (
        f"{when}: expected 1 half-heart, found {len(hearts)} at "
        f"{[entity_xy(pb, ep) for ep in hearts]}"
    )
    positions = [entity_xy(pb, ep) for ep in hearts]
    for x, y in positions:
        assert footprint_walkable(pb, x, y), (
            f"{when}: heart at {(x, y)} is not on walkable floor"
        )
        assert not overlaps_fire(pb, x, y), (
            f"{when}: heart at {(x, y)} overlaps a live fire pool; "
            f"pools={[(pb.memory[F_TX+i], pb.memory[F_TY+i], pb.memory[F_SZ+i], pb.memory[F_TTL+i]) for i in range(8) if pb.memory[F_TTL+i]]}"
        )
        assert reachable_from_player(pb, x, y), (
            f"{when}: heart at {(x, y)} is not reachable from the champion "
            f"at {(pb.memory[PL+9], pb.memory[PL+11])}"
        )
    return positions


def drive_to_transform(pb, boss):
    pb.memory[PL + 1] = pb.memory[PL + 2] = 255
    pb.memory[PL + 15] = 255
    clear_hostiles(pb)
    # Cross three bodies at once. Observe the first drop before asking
    # for the transform, since a frame can end inside pickup_spawn.
    pb.memory[boss + HP] = 204
    for _ in range(80):
        keep_alive(pb, 1)
        if pb.memory[CINDER_ALIVE] == 2:
            break
    assert pb.memory[CINDER_ALIVE] == 2
    kill_hearts = heart_pickups(pb)
    assert len(kill_hearts) == 1 and not pb.memory[kill_hearts[0] + 19]
    pb.memory[kill_hearts[0] + 1] = 0
    pb.memory[boss + HP] = 180
    for _ in range(80):
        keep_alive(pb, 1)
        if pb.memory[CINDER_PHASE] == 1:
            return
    raise AssertionError(
        f"pack did not begin metamorphosis "
        f"(phase={pb.memory[CINDER_PHASE]} alive={pb.memory[CINDER_ALIVE]})"
    )


def main():
    pb, boss = enter_boss(2, keep_open=True, authored_hp=240)
    assert pb.memory[CINDER_PHASE] == 0, "Cinder fight did not start in pack phase"
    drive_to_transform(pb, boss)
    assert pb.memory[CINDER_PHASE] == 1

    # The transform heart drops on the first metamorphosis tick. Crossing
    # 3/4 HP (the five 12-HP Kilnbacks are the first 60, #1480) runs the
    # shared Colossus phase beat, which holds the Cinder driver for ~40
    # frames; depending on frame phase it lands before or after the pack's
    # last death (#369). Wait, bounded, for that first transform tick.
    timer = addr("_cinder_timer")
    for _ in range(90):
        keep_alive(pb, 1)
        if pb.memory[timer] or pb.memory[CINDER_PHASE] != 1:
            break
    assert pb.memory[CINDER_PHASE] == 1 and pb.memory[timer], (
        f"metamorphosis never ticked (phase={pb.memory[CINDER_PHASE]} "
        f"timer={pb.memory[timer]})")
    # Park the champion on open floor so the reachability flood-fill is
    # honest and the preview shows the drop.
    put16(pb, PL + 9, 80)
    put16(pb, PL + 11, 112)
    pb.memory[PL + 15] = 255
    # The Ember arena is 224px wide. Park the camera on the shared
    # 160px window so the drop are on-screen for the preview.
    cam_x, cam_y = addr("_room_camera_x"), addr("_room_camera_y")
    pb.memory[cam_x] = pb.memory[cam_y] = 0
    pb.memory[0xFF43] = pb.memory[0xFF42] = 0
    keep_alive(pb, 2)
    positions = assert_hearts_ok(pb, "during transform")

    PREVIEW.parent.mkdir(parents=True, exist_ok=True)
    pb.screen.image.save(str(PREVIEW))

    for _ in range(120):
        pb.memory[PL + 15] = 255
        if pb.memory[CINDER_PHASE] == 2:
            break
        keep_alive(pb, 1)
    assert pb.memory[CINDER_PHASE] == 2, "Cinder Rex did not unfold"
    assert_hearts_ok(pb, "as phase 2 begins")

    print(
        f"[cinder-phase-heal] PASS one half-heart at {positions} "
        f"during transform, still present and clear of fire as Rex unfolds; "
        f"preview={PREVIEW}",
        flush=True,
    )
    pb.stop(save=False)


if __name__ == "__main__":
    main()
