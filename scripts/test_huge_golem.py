#!/usr/bin/env python3
"""Live-ROM contract for the huge Golem (#1306): a BG statue with sprite fists.

Spec: docs/superpowers/specs/2026-12-15-huge-golem.md
  - the torso is drawn from bank-1 BG tiles where the spec puts it;
  - the core (HP owner) never moves;
  - the hero cannot walk into the statue; a shot into the statue away from
    the core still hurts the core;
  - a fist slams down where the hero stood, does damage there, and does none
    while it rests or tracks (enemy bullets are cleared so only fists count);
  - the fists keep moving through the half-HP stagger;
  - never more than 10 sprites on a line through the fight.
"""
import re
from pathlib import Path

from test_boss_identity import PL, addr, enter_boss, put16
from quintra_vram import vram

ROOT = Path(__file__).resolve().parent.parent
GEN = (ROOT / "src/render/golem_huge_gen.c").read_text()
GEN_H = (ROOT / "src/render/golem_huge_gen.h").read_text()
GH_W = int(re.search(r"#define GH_W (\d+)", GEN_H).group(1))
GH_H = int(re.search(r"#define GH_H (\d+)", GEN_H).group(1))
GH_X0, GH_Y0 = (28 - GH_W) // 2, 1
TORSO = (GH_X0 * 8, GH_Y0 * 8, GH_W * 8, GH_H * 8)    # x, y, w, h (world px)


def array(name):
    body = re.search(rf"{name}\[\d+\] = \{{(.*?)\}};", GEN, re.S).group(1)
    return [int(v, 16) for v in re.findall(r"0x([0-9A-F]{2})", body)]


TMAP, TATTR = array("gh_torso_map"), array("gh_torso_attr")
SCRATCH = addr("_reach_queue") + int(re.search(
    r"SCRATCH_GOLEM\s+\(\(u8 \*\)reach_queue \+ (\d+)\)",
    (ROOT / "src/game/spawn_reach.h").read_text()).group(1))
FX, FY, FH, FS, FT = range(5)
REST, TRACK, DROP, LANDED, RETURN, SWEEP = range(6)
LANDED_TICKS, HURT_LANDED = 36, 6
PLAYER_HP = PL + 2          # player.hp (half-hearts)
SHOTS = ROOT / "tmp"


def ent16(pb, e, off):
    return pb.memory[e + off] | pb.memory[e + off + 1] << 8


def fist(pb, i):
    b = SCRATCH + i * 5
    return [pb.memory[b + k] for k in range(5)]


def bg(pb, bank, x, y):
    return vram(pb, bank, 0x9800 + y * 32 + x)


def oam_line_max(pb):
    tall = pb.memory[0xFF40] & 0x04
    rows = [0] * 160
    for s in range(40):
        y = pb.memory[0xFE00 + s * 4] - 16
        for line in range(max(0, y), min(144, y + (16 if tall else 8))):
            rows[line] += 1
    return max(rows)


def clear_hostile_shots(pb):
    en = addr("_entities")
    for i in range(32):
        e = en + i * 28
        if pb.memory[e] == 1 and not pb.memory[e + 1] & 0x10:
            pb.memory[e] = pb.memory[e + 1] = 0


def hold_safe(pb):
    pb.memory[PL + 15] = 255           # i-frames: the probe must not die


def main():
    pb, boss = enter_boss(6, keep_open=True)
    SHOTS.mkdir(exist_ok=True)

    # 1. The torso is on screen as authored: ids in bank 0's map, the bank-1
    # attribute (bank bit, palette 5/6, flips) in bank 1's.
    for ty in range(GH_H):
        for tx in range(GH_W):
            i = ty * GH_W + tx
            if not TMAP[i]:
                continue
            at = (GH_X0 + tx, GH_Y0 + ty)
            assert bg(pb, 0, *at) == TMAP[i], f"torso tile at {at}"
            assert bg(pb, 1, *at) == TATTR[i], f"torso attr at {at}"
    cells = sum(1 for v in TMAP if v)

    # 2. The core is fixed on the sun-heart, through phase changes too.
    home = (ent16(pb, boss, 3), ent16(pb, boss, 7))
    assert TORSO[0] <= home[0] and home[0] + 32 <= TORSO[0] + TORSO[2], home
    seen_states, line_max, tells, prev_tell = set(), 0, 0, 0
    # #1583: the Sun Golem's volley pauses carry two SG_VOLLEY_SLACKs, so two
    # tells need some 1,000 frames.
    for f in range(1200):
        hold_safe(pb)
        pb.tick()
        tell = pb.memory[boss + 24]           # ai_data[7]: flash / volley tell
        tells += tell > prev_tell            # a fresh arming
        prev_tell = tell
        assert (ent16(pb, boss, 3), ent16(pb, boss, 7)) == home, f"core moved at {f}"
        seen_states |= {fist(pb, 0)[FS] & 0x7F, fist(pb, 1)[FS] & 0x7F}
        line_max = max(line_max, oam_line_max(pb))
        if f == 200:
            pb.screen.image.save(SHOTS / "huge-golem-fight.png")
    assert {TRACK, DROP, LANDED}.issubset(seen_states), seen_states
    # The volley tell re-arms only once the draw has counted the last down.
    assert tells >= 2, f"the volley tell armed {tells} time(s) in 1200 frames"
    assert line_max <= 10, f"{line_max} sprites on one line"

    # 3. The statue is a wall: walking north from under it stops at its foot.
    put16(pb, PL + 9, TORSO[0] + 24)
    put16(pb, PL + 11, TORSO[1] + TORSO[3] + 16)
    pb.button_press("up")
    for _ in range(60):
        hold_safe(pb)
        pb.tick()
    pb.button_release("up")
    y = ent16(pb, PL, 11)
    assert y + 8 >= TORSO[1] + TORSO[3], f"hero walked into the statue (y={y})"
    assert y + 8 <= TORSO[1] + TORSO[3] + 2, f"hero stopped short (y={y})"

    # 4. A shot into the statue hurts the core. Fire north from the statue's
    # left shoulder, clear of the core's own 32x32 box (x 96..127), so only
    # the statue-wide box can register the hit.
    put16(pb, PL + 9, TORSO[0])
    put16(pb, PL + 11, TORSO[1] + TORSO[3] - 8)
    assert TORSO[0] + 14 < home[0], "probe column overlaps the core"
    hp0 = pb.memory[boss + 14]
    for _ in range(90):
        hold_safe(pb)
        pb.button_press("a")
        pb.tick()
        pb.button_release("a")
        pb.tick()
    assert pb.memory[boss + 14] < hp0, "shots at the statue never hurt the core"
    assert (ent16(pb, boss, 3), ent16(pb, boss, 7)) == home, (
        f"shots moved the core: {home} -> {(ent16(pb, boss, 3), ent16(pb, boss, 7))}")

    # 5. A slam lands where the hero stood and hurts. Park the hero in the
    # open, wait for a fist to start tracking, then hold still with no
    # i-frames until it has landed.
    for _ in range(600):
        hold_safe(pb)
        pb.tick()
        if all(fist(pb, i)[FS] & 0x7F == REST for i in (0, 1)):
            break
    put16(pb, PL + 9, 40)
    put16(pb, PL + 11, 104)
    for _ in range(600):
        hold_safe(pb)
        pb.tick()
        if any(fist(pb, i)[FS] & 0x7F == TRACK for i in (0, 1)):
            break
    slammer = 0 if fist(pb, 0)[FS] & 0x7F == TRACK else 1
    assert fist(pb, slammer)[FS] & 0x7F == TRACK, "no fist ever tracked"
    hp_before, hit, landed_at = pb.memory[PLAYER_HP], False, None
    for _ in range(120):
        pb.memory[PL + 15] = 0
        clear_hostile_shots(pb)
        pb.tick()
        f = fist(pb, slammer)
        if f[FS] & 0x7F == TRACK:
            assert pb.memory[PLAYER_HP] == hp_before, "a tracking fist did damage"
        if f[FS] & 0x7F == LANDED and landed_at is None:
            landed_at = (f[FX], f[FY])
            pb.screen.image.save(SHOTS / "huge-golem-slam.png")
        if pb.memory[PLAYER_HP] < hp_before:
            hit = True
        if landed_at and f[FS] & 0x7F == RETURN:
            break
    assert landed_at, "the fist never landed"
    assert abs(landed_at[0] - 40) <= 8 and abs(landed_at[1] - 104) <= 8, (
        f"slam missed its mark: landed {landed_at}, hero at (40,104)")
    assert hit, "a slam on the hero did no damage"

    # 6. The half-HP stagger holds the core, not the fists.
    put16(pb, PL + 9, 16)
    put16(pb, PL + 11, 112)
    pb.memory[boss + 14] = max(1, pb.memory[boss + 23] // 2 - 1)
    staggered, before = False, [fist(pb, 0), fist(pb, 1)]
    for _ in range(40):
        hold_safe(pb)
        pb.tick()
        staggered |= pb.memory[boss + 5] != 0
        assert (ent16(pb, boss, 3), ent16(pb, boss, 7)) == home, (
            f"core moved in the stagger: {home} -> {(ent16(pb, boss, 3), ent16(pb, boss, 7))}")
    assert staggered, "the half-HP stagger never started"
    assert [fist(pb, 0), fist(pb, 1)] != before, "fists froze in the stagger"
    pb.stop(save=False)
    print(f"[huge-golem] PASS torso {GH_W}x{GH_H} ({cells} cells) on screen, "
          f"core fixed at {home}, statue blocks, shots hurt ({hp0}->lower), "
          f"slam landed at {landed_at}, fists move through the stagger, "
          f"max {line_max} OBJ/line")


if __name__ == "__main__":
    main()
