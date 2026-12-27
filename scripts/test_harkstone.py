#!/usr/bin/env python3
"""Live-ROM contract for Harkstone, the stage-1 BG-tile Colossus (#1445).

Spec: docs/superpowers/specs/2026-12-16-harkstone-overhaul.md
  - the stone is drawn from bank-1 BG tiles at the core's well;
  - a jump streams it: the old well is the room's floor again and the new
    stone stands complete a few frames after the core lands;
  - the well-jump timing is the original (enemy_boss_motion.c case 0): 96
    frames a jump, and the core is pinned to its well's anchor;
  - the stone is a wall to the hero;
  - shots on the shut stone do nothing, nor does splash (#1522); damage
    lands only while the core is open (the punish window after a landing);
  - a landing on the hero pushes them clear and hurts;
  - the kill leaves the wreck, which the hero can cross.
"""
import io
import re
from pathlib import Path

from test_boss_identity import EN, ENEMY_STATUS as STATUS, PL, TM, addr, enter_boss, put16
from quintra_vram import vram
from quintra_harkstone import _header_int, breathe_next, guard_next

BREATH_HOLD = _header_int("HK_BREATH_HOLD")      # #1657
CRACK_TICKS = _header_int("HK_CRACK_TICKS")      # #1823: 56 (was 36)
BREATH_EVERY = _header_int("HK_BREATH_EVERY")
PUNISH = _header_int("HK_PUNISH_TICKS")          # #1657: 90 (was 34)
QUIET = _header_int("HK_QUIET_TICKS")            # #1657: 110 (was 50)

ROOT = Path(__file__).resolve().parent.parent
GEN = (ROOT / "src/render/harkstone_gen.c").read_text()
SHOTS = ROOT / "tmp"
ANCHORS = [(24, 48), (96, 32), (176, 72)]
WELLS = [(2, 5), (11, 3), (21, 8)]          # body top-left tile
HK = 6                                       # body tiles a side
ROOM_W, BGT_FLOOR = 20, 1
PLAYER_HP = PL + 2


def array(name):
    body = re.search(rf"{name}\[\d+\] = \{{(.*?)\}};", GEN, re.S).group(1)
    return [int(v, 16) for v in re.findall(r"0x([0-9A-F]{2})", body)]


BODY_MAP, BODY_ATTR = array("hk_body_map"), array("hk_body_attr")
WRECK_MAP = array("hk_wreck_map")
WRECK_ATTR = array("hk_wreck_attr")
WRECK_TILES = bytes(array("hk_wreck_tiles"))
HK_WELL, HK_WINDOW, HK_DEAD = addr("_hk_well"), addr("_hk_window"), addr("_hk_dead")
GEN_H = (ROOT / "src/render/harkstone_gen.h").read_text()
EAR_ID = int(re.search(r"#define HK_EAR_ID (\d+)", GEN_H).group(1))
EAR_STILL = 10                               # harkstone.c HK_EAR_STILL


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

    # 2. Jumps: the original 96-frame cycle, held HK_BREATH_HOLD longer after
    # a landing that opened the core (#1657); the core sits on its anchor;
    # the new stone is complete and the old well is floor again 8 frames
    # later.
    wait_jump(pb, boss)
    for _ in range(2):              # the landing's own tick opens the window
        hold_safe(pb)
        pb.tick()
    gaps, want, settle = [], [], 2
    for _ in range(BREATH_EVERY):
        old = pb.memory[boss + 15]
        want.append(96 + (BREATH_HOLD if pb.memory[HK_WINDOW] else 0))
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
    assert gaps == want, f"jump cycle drifted: {gaps}, want {want}"
    # One landing in HK_BREATH_EVERY opens: of that many, exactly one held.
    assert want.count(96 + BREATH_HOLD) == 1, f"breath landings: {want}"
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

    # 4. Armour: fire north into the stone across whole cycles, every landing
    # pinned to a breath landing. HP may only fall on a frame the core is open
    # (or the frame it shut).
    hp0 = pb.memory[boss + 14]
    hits, closed_hits, prev_window, closed = 0, 0, 0, []
    for f in range(480):
        hold_safe(pb)
        clear_hostile_shots(pb)
        put16(pb, PL + 9, bx + 16)
        put16(pb, PL + 11, by + HK * 8 + 2)
        if pb.memory[boss + 10] > CRACK_TICKS:
            breathe_next(pb)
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
            # A damage-over-time status from an open-window hit may tick
            # (1 HP) on the frame the stone shuts, before it is shrugged off.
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
    # outside it. It costs half a heart, walking or not (#1828).
    for _ in range(400):
        hold_safe(pb)
        clear_hostile_shots(pb)
        pb.tick()
        if pb.memory[boss + 15] == 1 and 0 < pb.memory[boss + 10] < 30:
            break
    dest = 2
    dx, dy = WELLS[dest][0] * 8, WELLS[dest][1] * 8
    jump = io.BytesIO()
    pb.save_state(jump)
    for walks in (True, False):
        jump.seek(0)
        pb.load_state(jump)
        put16(pb, PL + 9, dx)
        put16(pb, PL + 11, dy + 16)
        hp_before = pb.memory[PLAYER_HP] = 12
        for _ in range(40):
            pb.memory[PL + 15] = 0
            # Late, or the hero is past the middle and on the way out.
            if walks and pb.memory[boss + 10] <= 6:
                pb.button_press("right")
            clear_hostile_shots(pb)
            pb.tick()
            if pb.memory[boss + 15] == dest:
                break
        for _ in range(3):              # the stone lands within these
            pb.tick()
        pb.button_release("right")
        px, py = ent16(pb, PL, 9), ent16(pb, PL, 11)
        inside = (px + 13 >= dx + 4 and px + 2 < dx + HK * 8 - 4
                  and py + 15 >= dy + 4 and py + 1 < dy + HK * 8 - 2)
        assert pb.memory[boss + 15] == dest, "the core did not land on the hero's well"
        assert not inside, f"hero left inside the stone at {(px, py)}"
        lost = hp_before - pb.memory[PLAYER_HP]
        assert lost == 1, (
            f"the landing cost a {'walking' if walks else 'still'} hero {lost}")
    # 5b. The statue box's edge band (hero overlapping the west 4 px of the
    # box) is also cleared, or the hero could not move until the next jump.
    for _ in range(400):
        hold_safe(pb)
        clear_hostile_shots(pb)
        pb.tick()
        if pb.memory[boss + 15] == 2 and 0 < pb.memory[boss + 10] < 30:
            break
    dest = 0
    dx, dy = WELLS[dest][0] * 8, WELLS[dest][1] * 8
    for _ in range(40):
        hold_safe(pb)
        clear_hostile_shots(pb)
        put16(pb, PL + 9, dx - 12)
        put16(pb, PL + 11, dy + 16)
        pb.tick()
        if pb.memory[boss + 15] == dest:
            break
    pb.tick(3)
    px, py = ent16(pb, PL, 9), ent16(pb, PL, 11)
    boxed = px + 13 >= dx and px + 2 < dx + HK * 8 and py + 15 >= dy and py + 8 < dy + HK * 8
    assert pb.memory[boss + 15] == dest, "the core did not land at well A"
    assert not boxed, f"hero left in the statue box's edge at {(px, py)}"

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
        pb.memory[HK_WINDOW] = 34            # held open: the kill, not the beat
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
    assert not stone_at(pb, w, WRECK_MAP, WRECK_ATTR), f"wreck cells wrong: {stone_at(pb, w, WRECK_MAP, WRECK_ATTR)[:4]}"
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
    assert not stone_at(pb, w, WRECK_MAP, WRECK_ATTR), "the wreck did not survive the redraw"
    # The wreck is drawn in the floor palette, so BG 5/6 are the HUD's again
    # (notices, Will, MP): a HUD write to slot 5 stays put.
    a5 = addr("_palette_bg_shadow") + (5 * 4 + 1) * 2
    pb.memory[a5], pb.memory[a5 + 1] = 0x1F, 0x00
    pb.tick(20)
    assert palette_word(pb, 5, 1) == 0x001F, "the dead stone still claims BG 5 from the HUD"
    wx, wy = WELLS[w]
    pals = {bg(pb, 1, wx + c, wy + r) & 7
            for r in range(HK) for c in range(HK) if WRECK_MAP[r * HK + c]}
    assert pals == {0}, f"wreck cells are not on the floor palette: {pals}"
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
    # 1. Cracks: HK_CRACK_TICKS out, the next well's floor (under the stone's
    # bottom row) shows the cracked tile: amber on a breath landing (the core
    # opens), the wall's grey on a guard landing (it stays shut).
    wait_jump(pb, boss)
    guard_next(pb)
    w = pb.memory[boss + 15]
    gnext = (w + 1) % 3
    wait_vx(pb, boss, 34)
    tx, ty = WELLS[gnext]
    row = BODY_MAP[(HK - 1) * HK:]
    grey = [c for c in range(HK) if row[c]
            and bg(pb, 0, tx + c, ty + HK - 1) == 19 and bg(pb, 1, tx + c, ty + HK - 1) & 7 == 1]
    assert len(grey) == sum(1 for c in row if c), f"guard cracks at well {gnext}: {grey}"
    wait_jump(pb, boss)
    pb.tick()
    assert pb.memory[boss + 15] == gnext and pb.memory[HK_WINDOW] == 0, (
        f"a guard landing opened the core ({pb.memory[HK_WINDOW]})")
    breathe_next(pb)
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
    assert pb.memory[noise] - n0 <= 1, (
        f"40 frames of fire on the shut stone made {pb.memory[noise] - n0} noise steps (clanks are 1/16 ticks)")
    # Keep at it (following the stone) until a third clank makes a step.
    for f in range(300):
        if pb.memory[noise] > n0:
            break
        tx, ty = WELLS[min(pb.memory[HK_WELL], 2)]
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
    print(f"[harkstone] PASS cracks mark the landing, quiet landing opens {QUIET}, clanks fill "
          "the meter, a full meter turns the jump to the hero and fires the Echo, quiet decays it")


def ring_cells(w, r):
    """The Floor Ripple's cross at radius r around well w (harkstone.c
    rip_cell), before the floor/well filters."""
    tx, ty = WELLS[w]
    return [(tx + 2, ty - r), (tx + 3, ty - r),
            (tx + 2, ty + HK - 1 + r), (tx + 3, ty + HK - 1 + r),
            (tx - r, ty + 2), (tx - r, ty + 3),
            (tx + HK - 1 + r, ty + 2), (tx + HK - 1 + r, ty + 3)]


def open_floor(pb, x, y):
    if not (0 <= x < 28 and 1 <= y <= 15):
        return False
    if x >= ROOM_W:
        return 3 <= y <= 13 and x < 27        # column 27 is the east wall
    return pb.memory[TM + y * ROOM_W + x] in (1, 19, 20, 23)


def palette_word(pb, slot, colour):
    # palette_bg_shadow[slot][colour]
    a = addr("_palette_bg_shadow") + (slot * 4 + colour) * 2
    return pb.memory[a] | pb.memory[a + 1] << 8


def acts():
    """Spec §6: four acts; the Floor Ripple (II, IV); Act IV's darkness and
    Name Call ring on its guard landings; an act change staggers it shut."""
    pb, boss = enter_boss(0, keep_open=True, authored_hp=220)
    act = addr("_boss_act")
    top = pb.memory[boss + 23]
    # 1. Three quarters: Act II, behind a 40-tick stagger that opens the core.
    pb.memory[boss + 14] = top * 3 // 4 - 2
    for _ in range(4):
        hold_safe(pb)
        pb.tick()
    assert pb.memory[act] == 1, f"act {pb.memory[act]} at 3/4 HP, want 1 (Act II)"
    assert pb.memory[boss + 5], "no act-change stagger"
    # 2. The Floor Ripple: cracks out to 5 tiles, then a spike front that
    # hurts. Park the hero on the first spike cell of the landing well.
    while pb.memory[boss + 5]:
        hold_safe(pb)
        clear_hostile_shots(pb)
        pb.tick()
    wait_vx(pb, boss, 4)
    w = pb.memory[boss + 15]
    dest = (w + 1) % 3
    cells = {r: [c for c in ring_cells(dest, r) if open_floor(pb, *c)
                 and not any(0 <= c[0] - WELLS[j][0] < HK and 0 <= c[1] - WELLS[j][1] < HK
                             for j in range(3))] for r in range(1, 6)}
    assert cells[1], f"no ripple cell at radius 1 around well {dest}"
    hx, hy = cells[1][0]
    put16(pb, PL + 9, hx * 8 - 4)
    put16(pb, PL + 11, hy * 8 - 10)
    wait_jump(pb, boss)
    assert pb.memory[boss + 15] == dest
    # The cracks run out one radius a game pass, and a pass here can take more
    # than a frame: count passes, not frames.
    clock = addr("_loop_frame_counter")
    start = pb.memory[clock]
    for _ in range(24):
        pb.memory[PL + 15] = 255
        put16(pb, PL + 9, hx * 8 - 4)
        put16(pb, PL + 11, hy * 8 - 10)
        clear_hostile_shots(pb)
        pb.tick()
        if (pb.memory[clock] - start) & 0xFF >= 6:
            break
    cracked = [c for c in cells[5] if bg(pb, 0, *c) == 19]
    assert cracked == cells[5], f"ripple cracks at radius 5: {cracked} of {cells[5]}"
    pb.memory[PLAYER_HP] = 12
    hp_before, hurt, spiked = 12, False, set()
    for _ in range(40):
        pb.memory[PL + 15] = 0
        put16(pb, PL + 9, hx * 8 - 4)
        put16(pb, PL + 11, hy * 8 - 10)
        clear_hostile_shots(pb)
        pb.tick()
        spiked |= {r for r in cells for c in cells[r] if bg(pb, 0, *c) == 31}
        if pb.memory[PLAYER_HP] < hp_before:
            hurt = True
    assert spiked == set(cells), f"spike front reached radii {sorted(spiked)}"
    assert hurt, "the ripple's spikes did no damage"
    for _ in range(10):
        hold_safe(pb)
        pb.tick()
    left = [c for r in cells for c in cells[r] if bg(pb, 0, *c) in (19, 31)]
    assert not left, f"ripple left cells behind: {left}"
    # 3. Half: Act III, the Choir. After the stunner a stone stands in every
    # well; only the real one (the core's) has the live ear tile.
    pb.memory[boss + 14] = top // 2 - 2
    for _ in range(4):
        hold_safe(pb)
        pb.tick()
    assert pb.memory[act] == 2, f"act {pb.memory[act]} at 1/2 HP, want 2 (Act III)"
    for _ in range(60):
        hold_safe(pb)
        clear_hostile_shots(pb)
        put16(pb, PL + 9, 8)
        put16(pb, PL + 11, 112)
        pb.tick()
    real = pb.memory[boss + 15]
    ear_cells = [i for i, t in enumerate(BODY_MAP) if t == EAR_ID]
    for k in range(3):
        tx, ty = WELLS[k]
        want_ear = EAR_ID if k == real else EAR_STILL
        body = [i for i, t in enumerate(BODY_MAP)
                if t and i not in ear_cells and bg(pb, 0, tx + i % HK, ty + i // HK) != t]
        ears = [bg(pb, 0, tx + i % HK, ty + i // HK) for i in ear_cells]
        assert not body, f"Choir: well {k} body cells wrong {body[:4]}"
        assert set(ears) == {want_ear}, f"Choir: well {k} ears {ears}, want {want_ear}"
    pb.screen.image.save(SHOTS / "harkstone-choir.png")
    # A shot into an echo is spent with a full noise step and no damage.
    echo_w = (real + 1) % 3
    ex, ey = WELLS[echo_w]
    pb.memory[addr("_hk_noise")] = 0
    hp0 = pb.memory[boss + 14]
    for f in range(70):                 # the camera pans to the echo first
        hold_safe(pb)
        clear_hostile_shots(pb)
        if pb.memory[boss + 15] != real or pb.memory[addr("_hk_noise")]:
            break
        put16(pb, PL + 9, ex * 8 + 16)
        put16(pb, PL + 11, ey * 8 + HK * 8 + 2)
        pb.button_press("a") if f & 1 else pb.button_release("a")
        pb.tick()
    pb.button_release("a")
    heard = pb.memory[addr("_hk_noise")]
    if pb.memory[boss + 15] == real:
        assert heard == 1, f"a sweep into an echo made {heard} steps of noise, want 1"
        assert pb.memory[boss + 14] == hp0, "a shot into an echo hurt the core"
    # An echo fires its fan on alternate landings.
    fans = 0
    for _ in range(260):
        hold_safe(pb)
        put16(pb, PL + 9, 8)
        put16(pb, PL + 11, 112)
        pb.tick()
        fans = max(fans, hostile_shots(pb))
        if pb.memory[addr("_hk_noise")]:
            pb.memory[addr("_hk_noise")] = 0
    assert fans >= 3, f"no echo fan in two landings ({fans} shots)"
    # 4. A quarter: Act IV goes dark and calls a Shard Ring on each landing;
    # the echoes go back to floor. Let a Prism Cataclysm omen (#1578) end
    # first: its amber floor is not the room's own colour.
    doom = addr("_reach_queue") + 614
    for _ in range(300):
        if not pb.memory[doom]:
            break
        hold_safe(pb)
        pb.tick()
    bright = palette_word(pb, 0, 3)
    pb.memory[boss + 14] = top // 4 - 2
    for _ in range(4):
        hold_safe(pb)
        pb.tick()
    assert pb.memory[act] == 3, f"act {pb.memory[act]} at 1/4 HP, want 3 (Act IV)"
    dark = palette_word(pb, 0, 3)
    assert dark != bright and (dark & 31) <= (bright & 31) // 2, (
        f"Act IV did not darken the floor: {bright:#06x} -> {dark:#06x}")
    # Something relights the room (a Will wash, Blind ending): the shadow goes
    # bright; Act IV darkens it again within a few ticks.
    a0 = addr("_palette_bg_shadow") + 3 * 2
    pb.memory[a0], pb.memory[a0 + 1] = bright & 0xFF, bright >> 8
    for _ in range(20):
        hold_safe(pb)
        pb.tick()
    assert palette_word(pb, 0, 3) == dark, "Act IV did not re-darken a relit room"
    real = pb.memory[boss + 15]
    for k in range(3):
        if k == real:
            continue
        tx, ty = WELLS[k]
        stone = [i for i, t in enumerate(BODY_MAP) if t and bg(pb, 0, tx + i % HK, ty + i // HK) in (t, EAR_STILL)]
        assert not stone, f"Act IV: echo at well {k} still stands ({len(stone)} cells)"
    while pb.memory[boss + 5]:
        hold_safe(pb)
        clear_hostile_shots(pb)
        pb.tick()
    for _ in range(200):                # a fresh jump, before its crack tick
        hold_safe(pb)
        clear_hostile_shots(pb)
        pb.tick()
        if pb.memory[boss + 10] > CRACK_TICKS + 4:
            break
    for _ in range(300):                # the lance may be charging: wait it out
        hold_safe(pb)
        clear_hostile_shots(pb)
        put16(pb, PL + 9, 8)
        put16(pb, PL + 11, 112)
        if pb.memory[boss + 10] > CRACK_TICKS:
            guard_next(pb)              # the ring is a guard landing's
        pb.tick()
        if 0 < pb.memory[boss + 10] < 4:
            break
    w = pb.memory[boss + 15]
    for _ in range(10):
        hold_safe(pb)
        put16(pb, PL + 9, 8)
        put16(pb, PL + 11, 112)
        pb.tick()
        if pb.memory[boss + 15] != w:
            break
    pb.tick()
    shots = hostile_shots(pb)
    # #1766: the kit's ring of eight, open by three toward the hero.
    assert shots >= 5, f"Name Call fired {shots} shots on landing, want 5"
    pb.screen.image.save(SHOTS / "harkstone-act4.png")
    # 5. The kill relights the room.
    pb.memory[boss + 14] = 1
    tx, ty = WELLS[pb.memory[boss + 15]]
    for _ in range(300):
        hold_safe(pb)
        clear_hostile_shots(pb)
        keep = pb.memory[boss + 15]
        tx, ty = WELLS[keep]
        put16(pb, PL + 9, tx * 8 + 16)
        put16(pb, PL + 11, ty * 8 + HK * 8 + 2)
        pb.memory[HK_WINDOW] = 34            # held open: the kill, not the beat
        pb.button_press("a")
        pb.tick()
        pb.button_release("a")
        pb.tick()
        if pb.memory[HK_DEAD]:
            break
    assert pb.memory[HK_DEAD], "Harkstone never fell in Act IV"
    pb.tick(4)
    assert palette_word(pb, 0, 3) == bright, "the kill did not relight the room"
    pb.stop(save=False)
    print("[harkstone] PASS acts at 3/4, 1/2 and 1/4 with a stagger, the Choir (three stones, live ears on the real one, echoes clank loud and fire), the Floor Ripple cracks, "
          f"spikes (radii {sorted(spiked)}) and hurts then clears, Act IV darkens and "
          f"calls a ring of {shots}, the kill relights")


PYLONS = [(8, 12), (13, 11), (18, 5)]           # harkstone.c pylon_tx/ty
DOWN, UP, TUNED = 0, 1, 2


def resonance():
    """Spec §6 Act II: pylons rise; a shot tunes, a second shatters; a tuned
    pylon between the hero and the stone refracts the Prism Lance into it;
    without one the Lance hits the hero."""
    pb, boss = enter_boss(0, keep_open=True, authored_hp=220)
    pylon, lance = addr("_hk_pylon"), addr("_hk_lance_t")
    top = pb.memory[boss + 23]
    pb.memory[boss + 14] = top * 3 // 4 - 2
    for _ in range(50):
        hold_safe(pb)
        clear_hostile_shots(pb)
        put16(pb, PL + 9, 8)
        put16(pb, PL + 11, 112)
        pb.tick()
    up = [p for p in range(3) if pb.memory[pylon + p] == UP]
    assert 1 in up, f"pylon 1 (below well B) did not rise: states {[pb.memory[pylon + p] for p in range(3)]}"
    for p in up:
        tx, ty = PYLONS[p]
        assert bg(pb, 0, tx, ty) == 22 and bg(pb, 0, tx + 1, ty + 1) == 22, f"pylon {p} not drawn"
    # 1. Shoot pylon 0 from below: tuned (amber), then shattered (floor).
    p = up[0]
    tx, ty = PYLONS[p]
    seen = []
    for f in range(90):
        hold_safe(pb)
        clear_hostile_shots(pb)
        put16(pb, PL + 9, tx * 8)
        put16(pb, PL + 11, ty * 8 + 20)
        pb.button_press("a") if f % 12 == 0 else pb.button_release("a")
        pb.tick()
        st = pb.memory[pylon + p]
        if not seen or seen[-1] != st:
            seen.append(st)
        if st >= 3:
            break
    pb.button_release("a")
    assert TUNED in seen and seen[-1] >= 3, f"pylon {p} states under fire: {seen}"
    assert bg(pb, 0, tx, ty) != 22, "a shattered pylon still stands"
    # 2. Refraction: the hero south of well B with pylon 1 tuned between.
    def armed_at_b(hero):
        # A Lance every HK_LANCE_EVERY landings walks the wells: up to 12
        # landings before one arms at well B.
        for _ in range(1400):
            hold_safe(pb)
            clear_hostile_shots(pb)
            put16(pb, PL + 9, hero[0])
            put16(pb, PL + 11, hero[1])
            pb.tick()
            if pb.memory[lance] >= 40 and pb.memory[boss + 15] == 1:
                return True
        return False
    assert armed_at_b((104, 118)), "no Lance armed at well B"
    pb.memory[pylon + 1] = TUNED
    hp0 = pb.memory[boss + 14]
    staggered = False
    for _ in range(60):
        hold_safe(pb)
        clear_hostile_shots(pb)
        put16(pb, PL + 9, 104)
        put16(pb, PL + 11, 118)
        pb.tick()
        staggered |= pb.memory[boss + 5] >= 40
        if not pb.memory[lance]:
            break
    pb.tick()
    drop = hp0 - pb.memory[boss + 14]
    assert drop >= top // 10, f"refracted Lance took {drop} HP, want {top // 10}"
    assert staggered, "no stagger after a refracted Lance"
    assert pb.memory[pylon + 1] >= 3, "the refracting pylon did not shatter"
    pb.screen.image.save(SHOTS / "harkstone-refract.png")
    # 3. No tuned pylon: the Lance hits the hero in its lane.
    for _ in range(120):
        hold_safe(pb)
        clear_hostile_shots(pb)
        pb.tick()
        if not pb.memory[boss + 5]:
            break
    for p in range(3):
        if pb.memory[pylon + p] == TUNED:
            pb.memory[pylon + p] = UP
    assert armed_at_b((104, 118)), "no second Lance at well B"
    pb.memory[PLAYER_HP] = 12
    hurt = False
    for _ in range(60):
        pb.memory[PL + 15] = 0
        clear_hostile_shots(pb)
        put16(pb, PL + 9, 104)
        put16(pb, PL + 11, 118)
        pb.tick()
        if pb.memory[PLAYER_HP] < 12:
            hurt = True
            break
    assert hurt, "the Lance missed a hero standing in its lane"
    pb.stop(save=False)
    print(f"[harkstone] PASS Act II pylons rise ({len(up)}), tune then shatter under fire, "
          f"a tuned pylon refracts the Lance ({drop} HP and a stagger), else the Lance hits")


# Spells that hit a body directly through magic.c hit_body: Sauran's
# Thunder strike and Corvin's Hex burst (Wolfkin's Moonfire is a shot, which
# the collision armour already turns).
SPELL_CLASSES = ((1, "Thunder"), (2, "Hex"))


def spell_armour():
    """#1445 review: hero spells reach the body directly (magic.c hit_body),
    not through the shot collision that checks the armour. Tap B from below
    the stone: a shut stone loses nothing while MP is spent, then the same
    casts into an open core do take HP, so the spells really reach it."""
    pb, boss = enter_boss(0, keep_open=True, authored_hp=220)
    for _ in range(10):
        hold_safe(pb)
        pb.tick()

    def cast(cls, frames, window):
        spent = lost = 0
        pb.button_press("up")                     # face the stone; put16 pins x/y
        for f in range(frames):
            hold_safe(pb)
            clear_hostile_shots(pb)
            pb.memory[PL] = cls                   # player.class_id
            w = pb.memory[boss + 15]
            bx, by = WELLS[w][0] * 8, WELLS[w][1] * 8
            put16(pb, PL + 9, bx + 16)
            put16(pb, PL + 11, by + HK * 8 + 2)
            if pb.memory[boss + 10] > CRACK_TICKS:
                (breathe_next if window else guard_next)(pb)
            pb.memory[HK_WINDOW] = window
            pb.memory[PL + 3] = max(pb.memory[PL + 3], 9)
            if f % 40 == 0:
                pb.memory[PL + 4] = 9
            if pb.memory[boss + 14] < 40:         # keep the open core alive
                pb.memory[boss + 14] = 100
            mp, hp = pb.memory[PL + 4], pb.memory[boss + 14]
            if f % 40 < 4:
                pb.button_press("b")
            else:
                pb.button_release("b")
            pb.tick()
            pb.memory[HK_WINDOW] = window
            spent += pb.memory[PL + 4] < mp
            lost += max(0, hp - pb.memory[boss + 14])
        pb.button_release("b")
        pb.button_release("up")
        for _ in range(30):                       # let a strike in flight resolve
            hold_safe(pb)
            pb.memory[HK_WINDOW] = window
            hp = pb.memory[boss + 14]
            pb.tick()
            lost += max(0, hp - pb.memory[boss + 14])
        return spent, lost

    report = []
    for cls, name in SPELL_CLASSES:
        spent, lost = cast(cls, 400, 0)
        assert spent >= 5, f"{name}: the hero never cast ({spent} casts)"
        assert lost == 0, f"{name} took {lost} HP off the shut stone"
        spent_open, lost_open = cast(cls, 400, 34)
        assert spent_open >= 5 and lost_open > 0, (
            f"{name} on the open core: {spent_open} casts took {lost_open} HP; "
            "the shut-stone check proves nothing if the spell never reaches it")
        report.append(f"{name} {spent}/0 shut, {spent_open}/{lost_open} HP open")
    pb.stop(save=False)
    print("[harkstone] PASS spells on the shut stone take nothing: " + "; ".join(report))


# #1522: a PROJ_AUX_SPLASH blast (a fuse bomb's five, secondary_heavy.c)
# tests only its 18-pixel reach (combat.c splash_reaches_enemy) and goes
# straight to combat_apply_player_shot_hit, never the large-boss branch that
# asks the armour, so it used to hurt the shut stone.
PROJ_AUX_SPLASH = 0xF2


def plant_splash(pb, boss, damage=4):
    """projectile_spawn_splash's blast, centred on the boss's anchor. From
    slot 31 down: a free low slot can be claimed mid-frame by the boss."""
    for slot in range(31, -1, -1):
        e = EN + slot * 28
        if pb.memory[e] == 0:
            break
    else:
        raise AssertionError("no free entity slot for the splash")
    for k in range(28):
        pb.memory[e + k] = 0
    bx = pb.memory[boss + 3] | pb.memory[boss + 4] << 8
    by = pb.memory[boss + 7] | pb.memory[boss + 8] << 8
    put16(pb, e + 3, bx - 3)                # burst +7 meets the enemy's +4
    put16(pb, e + 7, by - 3)
    pb.memory[e + 12] = 0                   # sprite tile: unseen, harmless
    pb.memory[e + 13] = 4
    pb.memory[e + 14] = 8                   # hp (pierce)
    pb.memory[e + 16] = 3                   # state_timer: one sweep armed
    pb.memory[e + 22] = 0xFF                # ai_data[5]: no slot avoided
    pb.memory[e + 23] = PROJ_AUX_SPLASH     # ai_data[6]
    pb.memory[e + 24] = 1                   # ai_data[7]: freshly spawned
    pb.memory[e + 25] = 0xFF                # hitbox
    pb.memory[e + 26] = damage
    pb.memory[e + 1] = 0x11                 # EF_ACTIVE | EF_PLAYER_PROJ, last
    pb.memory[e] = 1                        # ENT_PROJECTILE
    return e


def splash_armour():
    """#1522: splash respects the shut stone like a direct hit. Blasts on
    the shut stone take nothing; the same blasts on the open core take HP,
    so the shut check is not vacuous (the blast really reaches the body)."""
    pb, boss = enter_boss(0, keep_open=True, authored_hp=220)
    for _ in range(10):
        hold_safe(pb)
        pb.tick()

    def blasts(window, count=16):
        lost = 0
        for _ in range(count):
            hold_safe(pb)
            clear_hostile_shots(pb)
            if pb.memory[boss + 10] > CRACK_TICKS:
                (breathe_next if window else guard_next)(pb)
            pb.memory[HK_WINDOW] = window
            if pb.memory[boss + 14] < 40:         # keep the open core alive
                pb.memory[boss + 14] = 100
            e = plant_splash(pb, boss)
            for _ in range(8):
                hold_safe(pb)
                pb.memory[HK_WINDOW] = window
                hp = pb.memory[boss + 14]
                pb.tick()
                pb.memory[HK_WINDOW] = window
                lost += max(0, hp - pb.memory[boss + 14])
            if pb.memory[e] == 1 and pb.memory[e + 23] == PROJ_AUX_SPLASH:
                pb.memory[e] = pb.memory[e + 1] = 0
        return lost

    shut = blasts(0)
    opened = blasts(PUNISH)
    pb.stop(save=False)
    assert shut == 0, f"16 splash blasts took {shut} HP off the shut stone"
    assert opened > 0, (
        "16 splash blasts on the open core took no HP; the shut-stone check "
        "proves nothing if the blast never reaches the body")
    print(f"[harkstone] PASS splash on the shut stone takes nothing: "
          f"16 blasts shut 0 HP, open {opened} HP")


if __name__ == "__main__":
    splash_armour()
    spell_armour()
    main()
    hearing()
    acts()
    resonance()
