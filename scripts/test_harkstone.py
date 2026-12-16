#!/usr/bin/env python3
"""Live-ROM contract for Harkstone, the stage-1 BG-tile Colossus (#1445).

Spec: docs/superpowers/specs/2026-12-16-harkstone-overhaul.md
  - the stone is drawn from bank-1 BG tiles at the core's well;
  - a jump streams it: the old well is the room's floor again and the new
    stone stands complete a few frames after the core lands;
  - the well-jump timing is the original (enemy_boss_motion.c case 0): 96
    frames a jump, and the core is pinned to its well's anchor;
  - the stone is a wall to the hero;
  - shots on the shut stone do nothing; damage lands only while the core is
    open (the punish window after a landing);
  - a landing on the hero pushes them clear and hurts;
  - the kill leaves the wreck, which the hero can cross.
"""
import re
from pathlib import Path

from test_boss_identity import EN, ENEMY_STATUS as STATUS, PL, TM, addr, enter_boss, put16
from quintra_vram import vram

ROOT = Path(__file__).resolve().parent.parent
GEN = (ROOT / "src/render/harkstone_gen.c").read_text()
SHOTS = ROOT / "tmp"
ANCHORS = [(24, 48), (96, 32), (176, 72)]
WELLS = [(2, 5), (11, 3), (21, 8)]          # body top-left tile
HK = 6                                       # body tiles a side
ROOM_W, BGT_FLOOR = 20, 1
PUNISH = 34
PLAYER_HP = PL + 2


def array(name):
    body = re.search(rf"{name}\[\d+\] = \{{(.*?)\}};", GEN, re.S).group(1)
    return [int(v, 16) for v in re.findall(r"0x([0-9A-F]{2})", body)]


BODY_MAP, BODY_ATTR = array("hk_body_map"), array("hk_body_attr")
WRECK_MAP = array("hk_wreck_map")
WRECK_TILES = bytes(array("hk_wreck_tiles"))
HK_WELL, HK_WINDOW, HK_DEAD = addr("_hk_well"), addr("_hk_window"), addr("_hk_dead")


def ent16(pb, e, off):
    v = pb.memory[e + off] | pb.memory[e + off + 1] << 8
    return v - 0x10000 if v & 0x8000 else v


def bg(pb, bank, x, y):
    return vram(pb, bank, 0x9800 + y * 32 + x)


def hold_safe(pb):
    pb.memory[PL + 15] = 255                 # i-frames: the probe must not die
    pb.memory[PLAYER_HP] = max(pb.memory[PLAYER_HP], 8)


def clear_hostile_shots(pb):
    en = addr("_entities")
    for i in range(32):
        e = en + i * 28
        if pb.memory[e] == 1 and not pb.memory[e + 1] & 0x10:
            pb.memory[e] = pb.memory[e + 1] = 0


def stone_at(pb, w, cmap=BODY_MAP, attrs=BODY_ATTR):
    """Mismatched cells between the BG map at well w and the stone's map."""
    bad = []
    tx, ty = WELLS[w]
    for r in range(HK):
        for c in range(HK):
            i = r * HK + c
            if not cmap[i]:
                continue
            if bg(pb, 0, tx + c, ty + r) != cmap[i] or (
                    attrs and bg(pb, 1, tx + c, ty + r) != attrs[i]):
                bad.append((tx + c, ty + r))
    return bad


def floor_at(pb, w):
    """Cells of well w that do not show the room's own tile."""
    bad = []
    tx, ty = WELLS[w]
    for r in range(HK):
        for c in range(HK):
            x, y = tx + c, ty + r
            want = pb.memory[TM + y * ROOM_W + x] if x < ROOM_W else BGT_FLOOR
            if bg(pb, 0, x, y) != want:
                bad.append((x, y))
    return bad


def wait_jump(pb, boss, limit=200):
    start = pb.memory[boss + 15]
    for f in range(limit):
        hold_safe(pb)
        clear_hostile_shots(pb)
        pb.tick()
        if pb.memory[boss + 15] != start:
            return f + 1
    raise AssertionError("the core never jumped")


def main():
    pb, boss = enter_boss(0, keep_open=True, authored_hp=220)
    SHOTS.mkdir(exist_ok=True)
    for _ in range(10):
        hold_safe(pb)
        pb.tick()

    # 1. The stone stands at the core's well, tile for tile.
    w = pb.memory[boss + 15]
    assert pb.memory[HK_WELL] == w, (pb.memory[HK_WELL], w)
    assert not stone_at(pb, w), f"stone cells wrong at well {w}: {stone_at(pb, w)[:4]}"

    # 2. Jumps: the original 96-frame cycle; the core sits on its anchor; the
    # new stone is complete and the old well is floor again 8 frames later.
    wait_jump(pb, boss)
    gaps, settle = [], 0
    for _ in range(3):
        old = pb.memory[boss + 15]
        gaps.append(wait_jump(pb, boss) + settle)
        settle = 8
        new = pb.memory[boss + 15]
        assert (ent16(pb, boss, 3), ent16(pb, boss, 7)) == ANCHORS[new], (
            f"core off its anchor at well {new}")
        for _ in range(8):
            hold_safe(pb)
            pb.tick()
        assert not stone_at(pb, new), f"stone incomplete at well {new}"
        assert not floor_at(pb, old), f"well {old} not floor again: {floor_at(pb, old)[:4]}"
    assert gaps == [96, 96, 96], f"jump cycle drifted: {gaps}"
    pb.screen.image.save(SHOTS / "harkstone-stone.png")

    # 3. The stone is a wall: walking north from under well B stops at its foot.
    while pb.memory[boss + 15] != 1:
        wait_jump(pb, boss)
    for _ in range(10):
        hold_safe(pb)
        pb.tick()
    bx, by = WELLS[1][0] * 8, WELLS[1][1] * 8
    put16(pb, PL + 9, bx + 16)
    put16(pb, PL + 11, by + HK * 8 + 12)
    pb.button_press("up")
    for _ in range(40):
        hold_safe(pb)
        clear_hostile_shots(pb)
        pb.tick()
    pb.button_release("up")
    y = ent16(pb, PL, 11)
    assert y + 8 >= by + HK * 8, f"hero walked into the stone (y={y})"

    # 4. Armour: fire north into the stone across whole cycles. HP may only
    # fall on a frame the core is open (or the frame it shut).
    hp0 = pb.memory[boss + 14]
    hits, closed_hits, prev_window, closed = 0, 0, 0, []
    for f in range(480):
        hold_safe(pb)
        clear_hostile_shots(pb)
        put16(pb, PL + 9, bx + 16)
        put16(pb, PL + 11, by + HK * 8 + 2)
        hp = pb.memory[boss + 14]
        if f & 1:
            pb.button_press("a")
        else:
            pb.button_release("a")
        pb.tick()
        window = pb.memory[HK_WINDOW]
        slot = (boss - EN) // 28
        dot = pb.memory[STATUS + slot] in (1, 2, 9)   # poison, burn, bleed
        if pb.memory[boss + 14] < hp:
            hits += 1
            # A damage-over-time status from an open-window hit keeps
            # ticking (1 HP) on the shut stone; only shots are armoured.
            if not window and not prev_window and not (dot and hp - pb.memory[boss + 14] == 1):
                closed_hits += 1
                closed.append((f, hp, pb.memory[boss + 14], pb.memory[boss + 15],
                               pb.memory[HK_WELL], pb.memory[boss + 5]))
        prev_window = window
    pb.button_release("a")
    assert hits, "no shot ever hurt the open core"
    assert closed_hits == 0, f"{closed_hits} hits landed on the shut stone: {closed}"
    assert pb.memory[boss + 14] < hp0

    # 5. Crush: stand in the next well's footprint; the landing puts the hero
    # outside it and hurts.
    for _ in range(400):
        hold_safe(pb)
        clear_hostile_shots(pb)
        pb.tick()
        if pb.memory[boss + 15] == 1 and 0 < pb.memory[boss + 10] < 30:
            break
    dest = 2
    dx, dy = WELLS[dest][0] * 8, WELLS[dest][1] * 8
    put16(pb, PL + 9, dx + 16)
    put16(pb, PL + 11, dy + 16)
    hp_before = pb.memory[PLAYER_HP] = 12
    for _ in range(40):
        pb.memory[PL + 15] = 0
        clear_hostile_shots(pb)
        pb.tick()
        if pb.memory[boss + 15] == dest:
            break
    for _ in range(3):
        pb.tick()
    px, py = ent16(pb, PL, 9), ent16(pb, PL, 11)
    inside = px + 13 >= dx + 4 and px + 2 < dx + HK * 8 - 4 and py + 15 >= dy + 4 and py + 1 < dy + HK * 8 - 2
    assert pb.memory[boss + 15] == dest, "the core did not land on the hero's well"
    assert not inside, f"hero left inside the stone at {(px, py)}"
    assert pb.memory[PLAYER_HP] < hp_before, "the landing did not hurt"

    # 6. The kill: the wreck stands where the stone stood, its tiles are
    # loaded, and the hero can walk into it.
    # Kill it at well B: the floor below wells A and B is open, while well
    # C's foot is the wide arena's row-14 inlay, solid in any case.
    while pb.memory[boss + 15] != 1:
        wait_jump(pb, boss)
    for _ in range(10):
        hold_safe(pb)
        pb.tick()
    w = 1
    pb.memory[boss + 14] = 1
    tx, ty = WELLS[w]
    for _ in range(200):
        hold_safe(pb)
        clear_hostile_shots(pb)
        put16(pb, PL + 9, tx * 8 + 16)
        put16(pb, PL + 11, ty * 8 + HK * 8 + 2)
        pb.button_press("a")
        pb.tick()
        pb.button_release("a")
        pb.tick()
        if pb.memory[HK_DEAD]:
            break
    assert pb.memory[HK_DEAD], "Harkstone never fell"
    w = pb.memory[HK_WELL]                   # it may have jumped under fire
    tx, ty = WELLS[w]
    for _ in range(30):
        hold_safe(pb)
        pb.tick()
    assert not stone_at(pb, w, WRECK_MAP, None), f"wreck cells wrong: {stone_at(pb, w, WRECK_MAP, None)[:4]}"
    pb.screen.image.save(SHOTS / "harkstone-wreck.png")
    lcdc = pb.memory[0xFF40]
    pb.memory[0xFF40] = lcdc & 0x7F
    base = 0x8000 if lcdc & 0x10 else 0x9000     # BG tile addressing (LCDC.4)
    loaded = bytes(vram(pb, 1, base + 40 * 16, base + 55 * 16))
    pb.memory[0xFF40] = lcdc
    assert loaded == WRECK_TILES[:15 * 16], "wreck tiles not loaded at ids 40.."
    put16(pb, PL + 9, tx * 8 + 16)
    put16(pb, PL + 11, ty * 8 + HK * 8 + 4)
    pb.button_press("up")
    for _ in range(40):
        hold_safe(pb)
        pb.tick()
    pb.button_release("up")
    y = ent16(pb, PL, 11)
    assert y + 8 < ty * 8 + HK * 8, f"the wreck still blocks the hero (y={y})"

    # 7. The wreck persists across a full arena redraw (pack screen and back).
    screen = addr("_loop_current_screen")
    for key, want in (("start", 9), ("b", 5)):
        pb.button_press(key)
        for _ in range(120):
            pb.tick()
            if pb.memory[screen] == want:
                break
        pb.button_release(key)
        assert pb.memory[screen] == want, (key, pb.memory[screen])
        pb.tick(30)
    assert not stone_at(pb, w, WRECK_MAP, None), "the wreck did not survive the redraw"
    pb.stop(save=False)
    print(f"[harkstone] PASS stone at its wells, jumps every {gaps[0]} frames with "
          f"the floor restored, wall, {hits} open-core hits and 0 on the shut stone, "
          f"crush pushes clear, wreck stands, lets the hero through and survives a redraw")


def wait_vx(pb, boss, below, limit=200):
    """Tick until the jump timer (entity vx) is under `below`."""
    for _ in range(limit):
        hold_safe(pb)
        clear_hostile_shots(pb)
        pb.tick()
        if 0 < pb.memory[boss + 10] < below:
            return
    raise AssertionError("the jump timer never ran down")


def hostile_shots(pb):
    en = addr("_entities")
    return sum(1 for i in range(32)
               if pb.memory[en + i * 28] == 1 and pb.memory[en + i * 28 + 1] & 1
               and not pb.memory[en + i * 28 + 1] & 0x10)


def hearing():
    """Spec §4: cracks, the meter, the answer and the long quiet window."""
    pb, boss = enter_boss(0, keep_open=True, authored_hp=220)
    noise = addr("_hk_noise")
    # 1. Cracks: 36 ticks out, the next well's floor (under the stone's
    # bottom row) shows the cracked tile on the amber crack palette.
    wait_jump(pb, boss)
    w = pb.memory[boss + 15]
    nxt = (w + 1) % 3
    wait_vx(pb, boss, 34)
    tx, ty = WELLS[nxt]
    row = BODY_MAP[(HK - 1) * HK:]
    cracked = [c for c in range(HK) if row[c]
               and bg(pb, 0, tx + c, ty + HK - 1) == 19 and bg(pb, 1, tx + c, ty + HK - 1) & 7 == 4]
    assert len(cracked) == sum(1 for c in row if c), f"cracks at well {nxt}: {cracked}"
    # 2. A quiet landing opens the long window.
    pb.memory[noise] = 0
    wait_jump(pb, boss)
    pb.tick()
    assert pb.memory[boss + 15] == nxt, "the stone did not land on its cracks"
    assert pb.memory[HK_WINDOW] >= 45, f"quiet landing window {pb.memory[HK_WINDOW]}, want ~50"
    # 3. Clanks on the shut stone fill the meter (every third is a step).
    for _ in range(200):
        hold_safe(pb)
        clear_hostile_shots(pb)
        pb.tick()
        if not pb.memory[HK_WINDOW] and pb.memory[boss + 10] > 40:
            break
    w = pb.memory[boss + 15]
    tx, ty = WELLS[w]
    n0 = pb.memory[noise]
    for f in range(40):
        hold_safe(pb)
        clear_hostile_shots(pb)
        put16(pb, PL + 9, tx * 8 + 16)
        put16(pb, PL + 11, ty * 8 + HK * 8 + 2)
        pb.button_press("a") if f & 1 else pb.button_release("a")
        pb.tick()
    pb.button_release("a")
    assert pb.memory[noise] > n0, f"clanks made no noise ({n0} -> {pb.memory[noise]})"
    # 4. A full meter is answered: the jump goes to the well nearest the
    # hero (not the next in turn), the Echo fires, and the meter empties.
    wait_jump(pb, boss)                 # a fresh cycle: its landing is unchosen
    w = pb.memory[boss + 15]
    turn = (w + 1) % 3
    target = [k for k in range(3) if k not in (w, turn)][0]
    ax, ay = ANCHORS[target]
    for _ in range(300):
        pb.memory[noise] = 3
        hold_safe(pb)
        clear_hostile_shots(pb)
        put16(pb, PL + 9, ax + 8)
        put16(pb, PL + 11, ay + 56 if target != 2 else ay - 40)
        pb.tick()
        if 0 < pb.memory[boss + 10] < 34:
            break
    tx, ty = WELLS[target]
    c = next(c for c in range(HK) if BODY_MAP[(HK - 1) * HK + c])
    assert bg(pb, 0, tx + c, ty + HK - 1) == 19, (
        f"the answer's cracks are not at the hero's well {target} (from {w}, turn {turn})")
    put16(pb, PL + 9, 8)                # out of the crush and the fan's path
    put16(pb, PL + 11, 112)
    shots, landed = 0, False
    for _ in range(60):
        hold_safe(pb)
        pb.tick()
        if pb.memory[boss + 15] != w:
            landed = True
            pb.tick()
            shots = hostile_shots(pb)
            break
    assert landed and pb.memory[boss + 15] == target, (
        f"answer landed at well {pb.memory[boss + 15]}, want {target}")
    assert shots >= 3, f"the Echo fired {shots} shots"
    assert pb.memory[noise] == 0, "the meter did not empty after the answer"
    assert pb.memory[HK_WINDOW] <= PUNISH, "a loud landing opened the long window"
    pb.screen.image.save(SHOTS / "harkstone-echo.png")
    # 5. Quiet decays the meter: one step per 192 ticks.
    pb.memory[noise] = 1
    for _ in range(230):
        hold_safe(pb)
        clear_hostile_shots(pb)
        put16(pb, PL + 9, 8)
        put16(pb, PL + 11, 112)
        pb.tick()
    assert pb.memory[noise] == 0, "noise never decayed"
    pb.stop(save=False)
    print("[harkstone] PASS cracks mark the landing, quiet landing opens 50, clanks fill "
          "the meter, a full meter turns the jump to the hero and fires the Echo, quiet decays it")


if __name__ == "__main__":
    main()
    hearing()
