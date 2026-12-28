#!/usr/bin/env python3
"""ROM regression: final boss art and behavior differ from the first boss."""
import re
import os
from pathlib import Path

from pyboy import PyBoy
from quintra_maxwill import pin_full_art  # noqa: E402
from quintra_vignettes import reach_title, mute_vignettes
from quintra_vram import vram
from quintra_topology import (
    STAGE_BOSS_ROOM, STAGE_START, dungeon_direction, dungeon_size,
)

ROOT = Path(__file__).resolve().parent.parent
ROM = Path(os.environ.get('QUINTRA_TEST_ROM', ROOT / "rom/working/quintra.gbc"))
NOI = ROM.with_suffix(".noi").read_text()
ROOM_W = 20
SPR_BOSS_BIG = 40


def addr(name):
    match = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)
    if not match:
        raise RuntimeError(f"missing symbol {name}")
    return int(match.group(1), 16)


RS, PL, EN, TM, LARGE, WORLD_W, WORLD_H, CAMERA_X, CAMERA_Y, SCREEN = map(
    addr,
    ("_run_state", "_player", "_entities", "_room_tilemap",
     "_procgen_current_room_is_large", "_room_world_width",
     "_room_world_height", "_room_camera_x", "_room_camera_y",
     "_loop_current_screen"),
)
ENEMY_STATUS = addr("_enemy_status_kind")


def put16(pb, address, value):
    pb.memory[address] = value & 0xFF
    pb.memory[address + 1] = (value >> 8) & 0xFF


def projection_cells(pb, width=28, height=17):
    """BG cells still using the retired colossus mural ids (55..63)."""
    count = sum(
        55 <= vram(pb, 0, 0x9800 + y * 32 + x) <= 63
        for y in range(height) for x in range(width))
    return count


# Authored Colossus HP; Normal and Easy keep 40/32/27% for stages 1-3 (#661)
# and 40/45/20% for stages 7-9 (#202).
AUTHORED_COLOSSUS_HP = {0: 220, 1: 240, 2: 240, 6: 230, 7: 150, 8: 220}


def authored_fight(pb, boss=None, stage=None):
    """Drive a Colossus fight as authored, for mechanics tests: turn off
    Normal's Colossus damage cut (FIGHT_SOAK_OFF in fight_relief.h) and,
    given the boss and its stage, restore its authored HP and latched max
    (ai_data[6]). The trims themselves are pinned by main() below."""
    pb.memory[addr("_colossus_soak_carry")] = 0xFF
    if boss is not None and stage in AUTHORED_COLOSSUS_HP:
        pb.memory[boss + 14] = pb.memory[boss + 23] = AUTHORED_COLOSSUS_HP[stage]


MENU_CLOCK = object()


def enter_boss(stage, keep_open=False, clock=MENU_CLOCK, authored_hp=None, easy=False,
               beaten=None, hero=0):
    """Warp into stage's Colossus arena. `authored_hp` restores the authored
    fight (HP, the latched max in ai_data[6] and full damage) for mechanics
    tests; see authored_fight(). `clock` is loop_frame_counter at the
    confirming A, and so the run seed (#572 seed drift): by default what it
    was on Dec 25, so a slower boot does not deal every test a new dungeon.
    None leaves it alone. `easy` switches the run to Easy before the
    arena spawns (#1369's Easy HP pins). `beaten` overrides bosses_beaten
    (stage 8's arena with beaten >= 9 is the post-win descent, #1523)."""
    pb = PyBoy(str(ROM), window="null", cgb=True)
    reach_title(pb, ROM)
    pb.button("start")
    for _ in range(30):
        pb.tick()
    for _ in range(hero):        # class select opens on Wolfkin
        pb.button("down")
        for _ in range(16):
            pb.tick()
    # clock pins loop_frame_counter before the confirming A, so the run seed
    # (run_init: counter ^ const) does not drift with menu timing changes.
    lfc = addr("_loop_frame_counter")
    if os.environ.get("QUINTRA_PRINT_CLOCK"):
        print("[enter_boss] clock at A", pb.memory[lfc] | (pb.memory[lfc + 1] << 8))
    if clock is MENU_CLOCK:
        clock = 179 + 14 * hero
    if clock is not None:
        pb.memory[lfc] = clock & 0xFF
        pb.memory[lfc + 1] = (clock >> 8) & 0xFF
    pb.button("a")
    # Mute during the historical 60-frame post-confirm settle so the
    # foyer vignette cannot steal the door-walk budget.
    muted = False
    for _ in range(60):
        pb.tick()
        if not muted and pb.memory[SCREEN] in (3, 5, 6):
            mute_vignettes(pb, ROM)
            muted = True
    if not muted:
        mute_vignettes(pb, ROM)
    pin_full_art(pb, ROM)
    if easy:
        pb.memory[RS + 26] = 1   # run_state.difficulty = DIFFICULTY_EASY

    target = STAGE_BOSS_ROOM[stage]
    pb.memory[RS + 1] = target - 1
    pb.memory[RS + 11] = stage if beaten is None else beaten
    pb.memory[RS + 6] = 0xFF
    # Boss identity begins at an authored compact sanctuary threshold after
    # rewriting only the logical counter. Normalize the real wide foyer state
    # before taking that synthetic predecessor edge.
    pb.memory[LARGE] = 0
    pb.memory[WORLD_W], pb.memory[WORLD_H] = 160, 136
    pb.memory[CAMERA_X] = pb.memory[CAMERA_Y] = 0
    pb.memory[0xFF43] = pb.memory[0xFF42] = 0
    # The sanctuary before each boss correctly requires that stage's Rift
    # Sigil. This identity harness is sampling an already-qualified stage,
    # so grant that objective instead of mistaking its progression gate for
    # a failed room transition.
    # The descent's sanctuary wants every sigil (the run has all nine).
    put16(pb, RS + 23, (1 << stage) if beaten is None else 0x1FF)
    pb.memory[RS + 27] = (1 << 0) | (1 << 3) | (1 << 6) | (1 << 7)
    pb.memory[RS + 28] |= (1 << 2) | (1 << 7)
    for i in range(32):
        ep = EN + i * 28
        if pb.memory[ep] == 2:
            pb.memory[ep] = pb.memory[ep + 1] = 0
    source_local = target - 1 - STAGE_START[stage]
    target_local = target - STAGE_START[stage]
    direction = dungeon_direction(source_local, target_local)
    for tx, ty in {
        0: ((9, 0), (10, 0)), 1: ((19, 8), (19, 9)),
        2: ((9, 16), (10, 16)), 3: ((0, 8), (0, 9)),
    }[direction]:
        pb.memory[TM + ty * ROOM_W + tx] = 3
    x, y = {
        0: (72, 0), 1: (144, 60),
        2: (72, 120), 3: (0, 60),
    }[direction]
    put16(pb, PL + 9, x)
    put16(pb, PL + 11, y)
    for _ in range(50):
        pb.tick()
        if pb.memory[RS + 1] == target:
            break
    assert pb.memory[RS + 1] == target, f"could not enter boss stage {stage}"
    # room_counter advances at transition start; allow the banked generator
    # and fade-in to finish before inspecting entities and loaded OBJ tiles.
    for _ in range(60):
        pb.tick()

    boss = None
    for i in range(32):
        ep = EN + i * 28
        if pb.memory[ep] == 2 and pb.memory[ep + 17] == 1:
            boss = ep
            break
    active = [
        (pb.memory[EN + i * 28], pb.memory[EN + i * 28 + 1],
         pb.memory[EN + i * 28 + 17], pb.memory[EN + i * 28 + 19])
        for i in range(32) if pb.memory[EN + i * 28 + 1] & 1
    ]
    assert boss is not None, f"stage {stage} did not spawn its large boss: {active}"
    # The warp above rewrites bosses_beaten, which misses the Law Lock and
    # entry-cell caches (both keyed on it), so this room entry also rebuilds
    # them. On stage 8 the boss's first update lands 26 frames after the
    # settle, with player input frozen until then. boss_tick records max HP
    # in ai_data[6] on that first update: wait for it, so callers start on a
    # live room.
    for _ in range(120):
        if pb.memory[boss + 23]:
            break
        pb.tick()
    if authored_hp:
        authored_fight(pb)
        pb.memory[boss + 14] = pb.memory[boss + 23] = authored_hp
    assert pb.memory[boss + 12] == SPR_BOSS_BIG, "large boss tile slot drifted"
    assert pb.memory[boss + 20] & 1, "boss giant flag missing"
    variant = stage if beaten is None else beaten % 9
    assert pb.memory[boss + 19] == variant, "boss attack variant does not match stage"

    # CPU-visible VRAM reads are blocked during active LCD transfer. This
    # disposable test instance can disable the LCD after taking its screenshot
    # and then inspect the loaded OBJ bytes directly.
    shot = ROOT / "tmp" / f"boss-stage-{stage}.png"
    shot.parent.mkdir(exist_ok=True)
    pb.screen.image.save(shot)
    pb.memory[0xFF40] = pb.memory[0xFF40] & 0x7F
    # OBJ tile bytes live in VRAM bank 0, except the tall Duskharrow's
    # (stage 5, bank-1 OBJ 40..59 since #1306).
    art = bytes(vram(pb, 1 if stage == 5 else 0,
                     0x8000 + SPR_BOSS_BIG * 16,
                     0x8000 + (SPR_BOSS_BIG + 16) * 16))
    if keep_open:
        # Restore LCD before handing the live encounter to the phase test.
        pb.memory[0xFF40] = pb.memory[0xFF40] | 0x80
        return pb, boss
    pb.stop(save=False)
    return art


def main():
    art = [enter_boss(stage) for stage in range(9)]
    assert len(set(art)) == 9, "not all nine stage bosses load distinct VRAM art"
    colossus, void_lord = art[0], art[8]
    assert colossus != void_lord, (
        f"Void Lord VRAM art equals first Colossus "
        f"(nonzero={sum(b != 0 for b in colossus)}, first={colossus[:8].hex()})"
    )
    differing = sum(a != b for a, b in zip(colossus, void_lord))
    assert differing >= 8, f"Void Lord crown is not visually substantial ({differing} bytes)"
    pb, void_lord = enter_boss(8, keep_open=True)
    # The final encounter's authored cap is 220 HP (it avoids a deterministic
    # late-collapse loss after the full World Collapse positioning test);
    # Normal keeps 80% of it, with more at each act (#1872: at 25% he fell
    # in half a minute); Easy 30%, Boss Rush 20%.
    assert pb.memory[void_lord + 14] == 200, (  # 220 x 0.91 (#1910)
        f"Void Lord HP balance cap drifted: {pb.memory[void_lord + 14]}")
    pb.stop(save=False)
    pb, temple = enter_boss(6, keep_open=True)
    assert pb.memory[temple + 14] == 230, (  # Normal full HP (#1369; Easy 40%)
        f"Golden Temple HP balance cap drifted: {pb.memory[temple + 14]}")
    pb.stop(save=False)
    pb, hydra = enter_boss(7, keep_open=True)
    # Bloodmoon's Hydra sets its own campaign HP (#1659, hydra_bar.h): HY_HP
    # on Normal, refilled at each act, and HY_EASY_HP_PCT of it on Easy.
    hy_h = (ROOT / "src/game/hydra_bar.h").read_text()
    hy_hp = int(re.search(r"#define HY_HP\s+(\d+)", hy_h).group(1))
    hy_easy = int(re.search(r"#define HY_EASY_HP_PCT\s+(\d+)", hy_h).group(1))
    assert pb.memory[hydra + 14] == hy_hp, (
        f"Bloodmoon Hydra HP drifted: {pb.memory[hydra + 14]}")
    pb.stop(save=False)
    pb, hydra = enter_boss(7, keep_open=True, easy=True)
    assert pb.memory[hydra + 14] == hy_hp * hy_easy // 100, (
        f"Bloodmoon Hydra Easy HP drifted: {pb.memory[hydra + 14]}")
    pb.stop(save=False)
    pb, boss = enter_boss(0, keep_open=True)
    # Stages 1-3 on Normal keep 40/32/27% of the authored cap (#579/#661);
    # the campaign Harkstone keeps HK_HP_NORMAL outright (#1657; was 102,
    # 220 x 0.40 = 88 x 255/220).
    hk_hp = int(re.search(r"#define HK_HP_NORMAL\s+(\d+)",
                          (ROOT / "src/game/harkstone.h").read_text()).group(1))
    assert pb.memory[boss + 14] == hk_hp, (
        f"starter Colossus pacing drifted: {pb.memory[boss + 14]}, want {hk_hp}")
    assert pb.memory[boss + 25] == 0xFF, "early Colossus contact body drifted"
    max_hp = pb.memory[boss + 23]  # ai_data[6], captured by boss_tick
    assert max_hp > 1, "boss never captured its starting HP for enrage"
    hostile_count = lambda: sum(
        pb.memory[EN + i * 28] == 1
        and pb.memory[EN + i * 28 + 1] & 1
        and not (pb.memory[EN + i * 28 + 1] & 0x10)
        for i in range(32)
    )
    # This test enters an already-live Colossus, so its opening 8-ring may
    # still occupy the shared entity table. Clear those disposable shots
    # before forcing the authored half-health Prism Lance.
    for i in range(32):
        ep = EN + i * 28
        if (pb.memory[ep] == 1 and pb.memory[ep + 1] & 1
                and not (pb.memory[ep + 1] & 0x10)):
            pb.memory[ep] = pb.memory[ep + 1] = 0
    # This is an identity contract for the authored Prism geometry, not a Mute
    # contract. Class-select input can deterministically tag the live boss with
    # a condition before this synthetic health rewrite, so normalize it here;
    # status behavior has its own direct ROM suite.
    pb.memory[ENEMY_STATUS + (boss - EN) // 28] = 0
    # Exercise the phase break in the new eastern chamber, where the warning
    # must remain a real world-space projectile pattern rather than depending
    # on the compact projection's decorative tile footprint.
    # Harkstone (#1445) casts its own Prism Lance on every other landing
    # from Act II (harkstone.c), with a 48-tick tell, in place of the shared
    # half-health signature (marked spent at spawn).
    assert pb.memory[boss + 20] & 0xA0 == 0xA0, "shared signature not retired"
    lance = addr("_hk_lance_t")
    pb.memory[boss + 14] = max_hp * 3 // 4 - 2
    saw_warning = 0
    prism_shots = 0
    for _ in range(600):
        pb.memory[PL + 15] = 255
        pb.memory[ENEMY_STATUS + (boss - EN) // 28] = 0
        if saw_warning:
            for i in range(32):     # the volley's shots are not the Lance
                ep = EN + i * 28
                if (pb.memory[ep] == 1 and pb.memory[ep + 1] & 1
                        and not (pb.memory[ep + 1] & 0x10)):
                    pb.memory[ep] = pb.memory[ep + 1] = 0
        pb.tick()
        if pb.memory[lance] > 1:
            saw_warning = max(saw_warning, pb.memory[lance])
        if saw_warning and not pb.memory[lance]:
            prism_shots = hostile_count()
            break
    assert saw_warning >= 40, f"Harkstone did not telegraph its Prism Lance: {saw_warning}"
    assert prism_shots == 3, (
        f"Harkstone did not emit its three-wide Prism Lance: {prism_shots}")
    pb.stop(save=False)
    pb, serpent = enter_boss(1, keep_open=True)
    assert pb.memory[serpent + 14] == 100, (  # 240 x 0.42 on Normal (#1481)
        f"Verdant Serpent HP pacing drifted: {pb.memory[serpent + 14]}")
    assert pb.memory[serpent + 25] == 0xDD, (
        "Verdant's mobile Serpent did not receive its fair contact body")
    pb.stop(save=False)
    pb, cinder = enter_boss(2, keep_open=True)
    # Ember is two fights in one: five Kilnback bands over the top quarter,
    # then the Kiln King, hurt only through its open door or, in a
    # backdraft, its soft brick. Normal keeps 66% of the 240 cap (#1480;
    # was 24% for Cinder Rex, #661, #1094); the Cinder tests drive the
    # authored 240.
    assert pb.memory[cinder + 14] == 158, (
        f"Kilnback/Kiln King pacing cap drifted: {pb.memory[cinder + 14]}")
    pb.stop(save=False)
    pb, frost = enter_boss(3, keep_open=True)
    assert pb.memory[frost + 14] == 255, (  # WYRM_HP, set by wyrm_spawn (#1505)
        f"Frost Vault HP balance cap drifted: {pb.memory[frost + 14]}")
    assert pb.memory[frost + 25] == 0xDD, (
        "Frost Vault giant did not receive its tighter late-run contact body")
    pb.stop(save=False)
    print(f"[boss-id] PASS 9/9 distinct runtime silhouettes; "
          f"Colossus vs crowned Void Lord differs {differing}/256 bytes; "
          f"variants 0..8; charged Prism Lance adds {prism_shots} shots")


if __name__ == "__main__":
    main()
