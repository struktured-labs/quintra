#!/usr/bin/env python3
"""Live-ROM contract (#316): unkillable note crawlers in music-puzzle rooms.

Each run boots a stage, crosses a real maze edge into the stage's deep-switch
note room (Aether Lattice switch row, still unsolved) and checks the ruling:

  * count: 1 on Stages 3, 4 and 6, 2 on Stage 7, none on Stage 5 (its Mire
    Spore owns the shared OBJ slot); immortal Bubble body + crawler tag;
  * movement: at most 1 px per 2 frames, never on a note plate, and it
    keeps moving (follows walls instead of sticking in a corner);
  * sight: with the champion on a clear row it charges along that row;
  * contact: exactly one heart even with high DEF, then DISARM for ~45
    frames (6 status ticks);
  * shots pass through: a live player shot and a boomerang cross the body,
    stay alive, and leave no HP loss or status (STOP) on it;
  * a crawler shoved onto a note plate walks back off it;
  * solving the phrase sends the crawlers away.
"""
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

ENEMY_BUBBLE = 44
AUX_IMMORTAL = 0xB7
AUX_CRAWLER = 0xC5
PUZZLE_PHASE_SWITCH = 3
QSTATUS_DISARM = 14
PUZZLE = tp.addr("_room_puzzle_kind")
PHASE_BIT = tp.addr("_room_puzzle_phase_bit")
STATUS_KIND = tp.addr("_player_status_kind")
STATUS_TICKS = tp.addr("_player_status_ticks")
STATUS_ENEMY = tp.addr("_enemy_status_kind")
BOOMERANG = 0xF4
DUNGEON_PHASE = 28
PLATES_X, PLATES_Y, PLATES_N = (tp.addr("_room_rune_x"), tp.addr("_room_rune_y"),
                                tp.addr("_room_rune_count"))
EXPECT = {3: 1, 4: 1, 5: 0, 6: 1, 7: 2}


def get16(pb, a):
    v = pb.memory[a] | (pb.memory[a + 1] << 8)
    return v - 0x10000 if v & 0x8000 else v


def crawlers(pb):
    out = []
    for i in range(32):
        ep = tp.EN + i * 28
        if (pb.memory[ep] == 2 and pb.memory[ep + 1] & 1
                and pb.memory[ep + 17] == ENEMY_BUBBLE
                and pb.memory[ep + 22] == AUX_CRAWLER):
            out.append(ep)
    return out


def clear_others(pb):
    for i in range(32):
        ep = tp.EN + i * 28
        if pb.memory[ep] in (1, 2) and not (
                pb.memory[ep] == 2 and pb.memory[ep + 22] == AUX_CRAWLER):
            pb.memory[ep] = pb.memory[ep + 1] = 0


def enter_note_room(stage):
    si = stage - 1
    select_rom_topology(tp.ROM)
    addrs = symbol_addresses(tp.ROM)
    pb, _ram, _entry = boot_to_stage(tp.ROM, addrs, si, "normal", 0)
    seed = sum(pb.memory[tp.RS + 2 + i] << (8 * i) for i in range(4))
    local = mission_graph(dungeon_size(si), seed, si)["deep_switch"]
    target = STAGE_START[si] + local
    source, direction_id = dungeon_predecessor(local, dungeon_size(si), seed, si)
    pb.memory[tp.RS + 1] = STAGE_START[si] + source
    pb.memory[tp.RS + 6] = 0xFF
    pb.memory[tp.LOCKED] = 0
    pb.memory[tp.COMBAT] = 0
    normalize_compact_source(pb, addrs)
    for i in range(32):
        ep = tp.EN + i * 28
        if pb.memory[ep] in (1, 2):
            pb.memory[ep] = pb.memory[ep + 1] = 0
    direction = ("up", "right", "down", "left")[direction_id]
    cross_graph_edge(pb, tp.PL, tp.TM, direction)
    for _ in range(150):
        pb.memory[tp.PL + 15] = 120
        pb.tick()
        if pb.memory[tp.RS + 1] == target:
            break
    pb.button_release(direction)
    # The room counter flips as the slide starts; the puzzle (plates, then
    # crawlers) is prepared when it lands, ~30 frames later.
    for _ in range(240):
        pb.memory[tp.PL + 15] = 120
        pb.tick()
        if pb.memory[PLATES_N]:
            break
    for _ in range(10):
        pb.memory[tp.PL + 15] = 120
        pb.tick()
    assert pb.memory[tp.RS + 1] == target, f"S{stage}: not in the note room"
    assert pb.memory[PUZZLE] == PUZZLE_PHASE_SWITCH, (
        f"S{stage}: deep switch room has puzzle kind {pb.memory[PUZZLE]}")
    bit = pb.memory[PHASE_BIT]
    assert bit and not pb.memory[tp.RS + DUNGEON_PHASE] & bit, (
        f"S{stage}: switch row began solved")
    return pb


def plate_boxes(pb):
    n = pb.memory[PLATES_N]
    return [(pb.memory[PLATES_X + k] * 8, pb.memory[PLATES_Y + k] * 8) for k in range(n)]


def roam(pb, stage, frames=600):
    """Player parked out of reach; watch every crawler move."""
    plates = plate_boxes(pb)
    bodies = crawlers(pb)
    last = {ep: (get16(pb, ep + 3), get16(pb, ep + 7)) for ep in bodies}
    seen = {ep: {last[ep]} for ep in bodies}
    for f in range(frames):
        pb.memory[tp.PL + 15] = 120
        pb.tick()
        for ep in bodies:
            assert pb.memory[ep + 1] & 1, f"S{stage}: a crawler vanished while roaming"
            x, y = get16(pb, ep + 3), get16(pb, ep + 7)
            lx, ly = last[ep]
            # PyBoy ticks can straddle two game frames on a busy frame.
            assert abs(x - lx) + abs(y - ly) <= 2, (
                f"S{stage}: crawler jumped {(lx, ly)} -> {(x, y)} (faster than half speed)")
            for px, py in plates:
                assert not (x + 6 >= px and x + 1 < px + 8
                            and y + 6 >= py and y + 1 < py + 8), (
                    f"S{stage}: crawler at {(x, y)} stands on plate {(px, py)}")
            last[ep] = (x, y)
            seen[ep].add((x >> 3, y >> 3))
    for ep in bodies:
        assert len(seen[ep]) >= 8, (
            f"S{stage}: crawler only visited {len(seen[ep])} cells in {frames} frames")
    return {ep: len(s) for ep, s in seen.items()}


FLOOR = {1, 19, 20}


def find_lane(pb):
    """A core row with 9 open floor tiles in a row (no plates): (tx, ty)."""
    for ty in range(2, 15):
        for tx in range(1, 11):
            if all(pb.memory[tp.TM + ty * 20 + tx + k] in FLOOR for k in range(9)):
                return tx, ty
    raise AssertionError("no open 9-tile lane in the core tilemap")


def check_sight(pb, stage):
    ep = crawlers(pb)[0]
    tx, ty = find_lane(pb)
    # Crawler at the lane's west end (plain crawl, heading north so only
    # sight can turn it east); the champion 56 px east on the same row.
    tp.put16(pb, ep + 3, tx * 8)
    tp.put16(pb, ep + 7, ty * 8)
    pb.memory[ep + 15] = 0
    pb.memory[ep + 21] = 0
    tp.put16(pb, tp.PL + 9, tx * 8 + 3 + 56 - 8)
    tp.put16(pb, tp.PL + 11, ty * 8 + 3 - 10)
    for _ in range(8):
        pb.memory[tp.PL + 15] = 120
        pb.tick()
        if pb.memory[ep + 15] & 4:
            break
    assert pb.memory[ep + 15] == (4 | 1), (
        f"S{stage}: crawler state {pb.memory[ep + 15]} -- did not charge east at a champion in sight")
    d0 = abs(get16(pb, ep + 3) - (get16(pb, tp.PL + 9) + 5))
    for _ in range(20):
        pb.memory[tp.PL + 15] = 120
        pb.tick()
    d1 = abs(get16(pb, ep + 3) - (get16(pb, tp.PL + 9) + 5))
    assert d0 - 12 <= d1 < d0 - 6, f"S{stage}: charge closed {d0} -> {d1} in 20 frames, not ~10 px"


def check_contact(pb, stage):
    ep = crawlers(pb)[0]
    # The crawler alone: a rune room's source keeps sending others (#1771).
    pb.memory[tp.SPAWNER_STATE] = 0
    for i in tp.active_hostiles(pb):
        if tp.EN + i * 28 != ep:
            pb.memory[tp.EN + i * 28] = pb.memory[tp.EN + i * 28 + 1] = 0
    pb.memory[tp.PL + 6] = 9          # high DEF: a normal 2-damage body would deal 1
    pb.memory[tp.PL + 2] = 10
    pb.memory[STATUS_KIND] = 0
    pb.memory[STATUS_TICKS] = 0
    hit = False
    for _ in range(8):
        tp.put16(pb, tp.PL + 9, get16(pb, ep + 3) - 5)
        tp.put16(pb, tp.PL + 11, get16(pb, ep + 7) - 9)
        pb.memory[tp.PL + 15] = 0
        pb.tick()
        if pb.memory[tp.PL + 2] < 10:
            hit = True
            break
    assert hit, f"S{stage}: touching a crawler did no damage"
    assert pb.memory[tp.PL + 2] == 8, f"S{stage}: crawler hit cost {10 - pb.memory[tp.PL + 2]} half-hearts, not 2"
    assert pb.memory[STATUS_KIND] == QSTATUS_DISARM, f"S{stage}: no DISARM after contact"
    assert pb.memory[STATUS_TICKS] == 6, f"S{stage}: DISARM ticks {pb.memory[STATUS_TICKS]}, not 6"
    tp.put16(pb, tp.PL + 9, 16)
    tp.put16(pb, tp.PL + 11, 16)
    frames = 0
    while pb.memory[STATUS_KIND] == QSTATUS_DISARM and frames < 120:
        pb.memory[tp.PL + 15] = 120
        pb.tick()
        frames += 1
    assert 36 <= frames <= 56, f"S{stage}: DISARM lasted {frames} frames, not ~45"
    return frames


def fire_at(pb, ep, aux=0):
    slot = next(tp.EN + i * 28 for i in range(32) if not pb.memory[tp.EN + i * 28 + 1] & 1)
    for k in range(28):
        pb.memory[slot + k] = 0
    x, y = get16(pb, ep + 3), get16(pb, ep + 7)
    pb.memory[slot] = 1               # ENT_PROJECTILE
    pb.memory[slot + 1] = 0x17        # active | player projectile | on screen
    tp.put16(pb, slot + 3, x - 2)
    tp.put16(pb, slot + 7, y)
    pb.memory[slot + 14] = 1          # pierce
    pb.memory[slot + 16] = 60         # lifetime
    pb.memory[slot + 23] = aux        # ai_data[6]: shot kind
    pb.memory[slot + 25] = 0x44
    pb.memory[slot + 26] = 5          # damage
    return slot


def check_shot_passes(pb, stage):
    ep = crawlers(pb)[0]
    idx = (ep - tp.EN) // 28
    pb.memory[ep + 14] = 1            # one HP left: any real hit would kill
    for aux, what in ((0, "a shot"), (BOOMERANG, "a boomerang")):
        pb.memory[STATUS_ENEMY + idx] = 0
        slot = fire_at(pb, ep, aux)
        for _ in range(4):
            pb.memory[tp.PL + 15] = 120
            pb.tick()
        assert pb.memory[ep + 1] & 1 and pb.memory[ep + 17] == ENEMY_BUBBLE, (
            f"S{stage}: {what} killed the crawler")
        assert pb.memory[ep + 14] == 1, f"S{stage}: {what} damaged the crawler"
        assert pb.memory[slot + 1] & 1, (
            f"S{stage}: {what} stopped on the crawler instead of passing")
        assert pb.memory[STATUS_ENEMY + idx] == 0, (
            f"S{stage}: {what} left status {pb.memory[STATUS_ENEMY + idx]} on the crawler")
        pb.memory[slot] = pb.memory[slot + 1] = 0


def check_plate_escape(pb, stage):
    """Shoved onto a note plate (Will pylon, spawn repair), it walks off."""
    ep = crawlers(pb)[0]
    px, py = pb.memory[PLATES_X] * 8, pb.memory[PLATES_Y] * 8
    tp.put16(pb, ep + 3, px + 1)
    tp.put16(pb, ep + 7, py + 1)
    pb.memory[ep + 15] &= 3
    tp.put16(pb, tp.PL + 9, px - 40)
    tp.put16(pb, tp.PL + 11, py - 40)
    for _ in range(60):
        pb.memory[tp.PL + 15] = 120
        pb.tick()
    for qx, qy in plate_boxes(pb):
        x, y = get16(pb, ep + 3), get16(pb, ep + 7)
        assert not (x + 6 >= qx and x + 1 < qx + 8 and y + 6 >= qy and y + 1 < qy + 8), (
            f"S{stage}: crawler stuck on plate {(qx, qy)} at {(x, y)}")


def check_solve_dismisses(pb, stage):
    # Large rooms only tick bodies in view, so watch from beside the crawler.
    ep = crawlers(pb)[0]
    tp.put16(pb, tp.PL + 9, get16(pb, ep + 3) - 30)
    tp.put16(pb, tp.PL + 11, get16(pb, ep + 7) - 30)
    for _ in range(40):
        pb.memory[tp.PL + 15] = 120
        pb.tick()
    bit = pb.memory[PHASE_BIT]
    pb.memory[tp.RS + DUNGEON_PHASE] |= bit
    for _ in range(6):
        pb.memory[tp.PL + 15] = 120
        pb.tick()
    assert not crawlers(pb), f"S{stage}: crawlers stayed after the row was solved"


def run_stage(stage):
    pb = enter_note_room(stage)
    try:
        bodies = crawlers(pb)
        assert len(bodies) == EXPECT[stage], (
            f"S{stage}: {len(bodies)} crawlers, expected {EXPECT[stage]}")
        for ep in bodies:
            assert pb.memory[ep + 19] == AUX_IMMORTAL, f"S{stage}: crawler not immortal-tagged"
        if not bodies:
            print(f"  S{stage}: no crawlers (Mire Spore stage)")
            return
        clear_others(pb)
        tp.put16(pb, tp.PL + 9, 16)
        tp.put16(pb, tp.PL + 11, 16)
        cells = roam(pb, stage)
        check_sight(pb, stage)
        disarm = check_contact(pb, stage)
        check_shot_passes(pb, stage)
        check_plate_escape(pb, stage)
        check_solve_dismisses(pb, stage)
        print(f"  S{stage}: {len(bodies)} crawler(s), roamed {sorted(cells.values())} cells "
              f"in 600 frames off the plates, charged on sight, 1 heart + DISARM "
              f"{disarm}f, shot + boomerang passed through (no status), left a plate, gone on solve")
    finally:
        pb.stop(save=False)


def main():
    stages = [int(s) for s in sys.argv[1:]] or [3, 4, 5, 6, 7]
    for stage in stages:
        run_stage(stage)
    print("[note-crawlers] PASS unkillable crawlers roam unsolved note rooms per the #316 ruling")


if __name__ == "__main__":
    main()
