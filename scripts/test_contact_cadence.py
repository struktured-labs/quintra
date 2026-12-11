#!/usr/bin/env python3
"""Contact damage cadence per game update, Cinder Maw and Cinder Kite (#228).

The balance harness budgets fights in emulated frames. A perf pass that
removes slowdown (#221) gives enemies more game updates per second, which
raised Maw/Kite deaths without any collision change. This contract pins the
part that must NOT move with frame rate: under continuous body contact the
hero loses the same damage on the same cadence measured in *game updates*
(loop_frame_counter), with the Normal 30-update recovery between hits.

Each update the enemy is re-seated on the hero; hostile shots and player
status are cleared so only body contact can deal damage. The report also
prints game updates per 600 emulated frames for this light scene.
"""
import os
import re
from pathlib import Path

from pyboy import PyBoy

ROOT = Path(__file__).resolve().parent.parent
ROM = Path(os.environ.get("QUINTRA_TEST_ROM", ROOT / "rom/working/quintra.gbc"))
NOI = ROM.with_suffix(".noi").read_text()


def addr(name):
    match = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)
    if not match:
        raise RuntimeError(f"missing symbol {name}")
    return int(match.group(1), 16)


PL, EN, SCREEN, FC = map(addr, (
    "_player", "_entities", "_loop_current_screen", "_loop_frame_counter"))
STATUS = addr("_player_status_kind")
ENEMY_COUNT = addr("_entity_enemy_count")
ENTITY_SIZE = 28
ENEMY_CINDER_MAW, ENEMY_CINDER_KITE = 14, 25
RECOVERY = 30        # Normal dungeon contact recovery (combat.c)
UPDATES = 400


def press(pb, button, held=4, released=4):
    pb.button_press(button)
    pb.tick(held)
    pb.button_release(button)
    pb.tick(released)


def put16(pb, where, value):
    pb.memory[where] = value & 0xFF
    pb.memory[where + 1] = (value >> 8) & 0xFF


def loop_count(pb):
    return pb.memory[FC] | (pb.memory[FC + 1] << 8)


def boot():
    pb = PyBoy(str(ROM), window="null", cgb=True)
    pb.tick(240)
    press(pb, "start")
    pb.tick(30)
    press(pb, "a")
    pb.tick(140)
    assert pb.memory[SCREEN] == 5, "did not reach a live room"
    # Let any room-entry rebuild finish: wait for two loop updates.
    start = loop_count(pb)
    for _ in range(600):
        pb.tick()
        if (loop_count(pb) - start) & 0xFFFF >= 2:
            break
    return pb


def clear_entities(pb):
    for i in range(32 * ENTITY_SIZE):
        pb.memory[EN + i] = 0


CONTACT_DAMAGE = {ENEMY_CINDER_MAW: 2, ENEMY_CINDER_KITE: 1}  # enemies.rs


def seat(pb, enemy, enemy_id):
    px = pb.memory[PL + 9] | (pb.memory[PL + 10] << 8)
    py = pb.memory[PL + 11] | (pb.memory[PL + 12] << 8)
    pb.memory[enemy] = 2                 # ENT_ENEMY
    pb.memory[enemy + 1] = 7             # active + alive + on-screen
    # Cover the hero's 6x6 hurtbox at (x+5, y+9) (aabb_overlap_player)
    # with the 8x8 body.
    put16(pb, enemy + 3, px + 4)         # pixel x (entity_t.x at +3)
    put16(pb, enemy + 7, py + 8)         # pixel y
    pb.memory[enemy + 14] = 99           # never dies to incidental fire
    pb.memory[enemy + 17] = enemy_id
    pb.memory[enemy + 25] = 0x88
    pb.memory[enemy + 26] = CONTACT_DAMAGE[enemy_id]
    # entity_spawn's bookkeeping: the room loop skips hostile work while
    # the live-enemy count reads zero.
    pb.memory[ENEMY_COUNT] = 1


def scrub(pb, enemy):
    """Remove everything but the seated body: shots, drops, FX."""
    for slot in range(32):
        base = EN + slot * ENTITY_SIZE
        if base != enemy and pb.memory[base] != 0:
            pb.memory[base] = pb.memory[base + 1] = 0
    pb.memory[STATUS] = 0


def measure(enemy_id):
    pb = boot()
    clear_entities(pb)
    pb.memory[PL + 1] = 255              # hp_max
    pb.memory[PL + 2] = 255              # hp
    pb.memory[PL + 15] = 0               # iframes
    enemy = EN
    hits = []
    start_frames = 0
    start = loop_count(pb)
    hp = pb.memory[PL + 2]
    while ((loop_count(pb) - start) & 0xFFFF) < UPDATES:
        seat(pb, enemy, enemy_id)
        pb.tick()
        start_frames += 1
        scrub(pb, enemy)
        now = loop_count(pb)
        new_hp = pb.memory[PL + 2]
        if new_hp < hp:
            hits.append(((now - start) & 0xFFFF, hp - new_hp))
        hp = new_hp
        if pb.memory[PL + 2] < 40:
            pb.memory[PL + 2] = hp = 255
    pb.stop(save=False)
    return hits, start_frames


def main():
    for name, enemy_id in (("Cinder Maw", ENEMY_CINDER_MAW),
                           ("Cinder Kite", ENEMY_CINDER_KITE)):
        hits, frames = measure(enemy_id)
        assert len(hits) >= 5, f"{name}: only {len(hits)} contact hits"
        gaps = [b[0] - a[0] for a, b in zip(hits, hits[1:])]
        damages = {d for _, d in hits}
        print(f"[contact-cadence] {name}: {len(hits)} hits in {UPDATES} "
              f"updates ({frames} emulated frames), gaps={sorted(set(gaps))}, "
              f"damage={sorted(damages)}")
        assert len(damages) == 1, f"{name}: contact damage varied {damages}"
        assert all(gap >= RECOVERY for gap in gaps), (
            f"{name}: a contact hit landed inside the {RECOVERY}-update "
            f"recovery: gaps {gaps}")
        # 30 recovery updates plus the 3-update hit-stop; the sampled
        # counter can land a turn either side of it.
        assert max(gaps) <= RECOVERY + 6, (
            f"{name}: contact cadence drifted per game update: {gaps}")
    print("[contact-cadence] PASS body contact cadence is fixed per game update")


if __name__ == "__main__":
    main()
