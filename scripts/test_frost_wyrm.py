#!/usr/bin/env python3
"""Live-ROM contract for the Frost Wyrm, the stage-4 BG-tile Colossus (#1505).

Spec: docs/superpowers/specs/2026-12-17-frost-wyrm-overhaul.md
  - the body is drawn from bank-1 BG tiles at (wy_tx, wy_ty), its head on
    palette 6, the coil on palette 5, and it is a wall to the hero;
  - shots on the shut wyrm do nothing; damage lands only while the head is
    open;
  - a shot into the open throat during the inhale chokes it: no damage, the
    breath never comes, and the head opens;
  - the acts change at 75 / 50 / 25%: Act III's whiteout takes the body under
    the ice (the floor comes back, the eyes show, the room goes white) and it
    surfaces, cracked, with its head open;
  - the kill leaves the ice-block wreck (its own tiles, not the floor), which
    survives a redraw and lets the hero through;
  - Easy keeps WYRM_EASY_HP_PCT of the HP.
"""
import re
from pathlib import Path

from test_boss_identity import EN, PL, addr, enter_boss, put16
from quintra_vram import vram

ROOT = Path(__file__).resolve().parent.parent
GEN = (ROOT / "src/game/frost_wyrm_tiles_gen.h").read_text()
HDR = (ROOT / "src/game/frost_wyrm.h").read_text()
SHOTS = ROOT / "tmp"
W, H = 10, 6
PLAYER_HP = PL + 2
EYE_TILE = 40 + 14


def array(name):
    body = re.search(rf"{name}\[\d+\] = \{{(.*?)\}};", GEN, re.S).group(1)
    return [int(v, 0) for v in re.findall(r"0x[0-9A-F]{2}|\d+", body)]


def const(name):
    return int(re.search(rf"#define {name} +(\d+)", HDR).group(1))


BODY_MAP, CRACK_MAP, WRECK_MAP = array("wyrm_map"), array("wcrack_map"), array("wwreck_map")
THROAT_CELLS, THROAT = array("wyrm_throat_cells"), array("wyrm_throat")
HEAD = set(array("wyrm_head_cells"))
WRECK_TILES = bytes(array("wwreck_tiles"))
WM = {k: const(k) for k in ("WM_IDLE", "WM_REAR", "WM_STUCK", "WM_INHALE", "WM_CHOKE",
                            "WM_BREATH", "WM_GLIDE", "WM_CRACK", "WM_RETRACT")}
WY = {n: addr(f"_wy_{n}") for n in ("mode", "open", "dead", "tx", "ty", "sunk", "set",
                                     "eye_x", "eye_y", "eye_hits")}
WY_T = addr("_wy_t") if "_wy_t " in (ROOT / "rom/working/quintra.noi").read_text() else None
BOSS_ACT = addr("_boss_act")


def ent16(pb, e, off):
    v = pb.memory[e + off] | pb.memory[e + off + 1] << 8
    return v - 0x10000 if v & 0x8000 else v


def bg(pb, bank, x, y):
    return vram(pb, bank, 0x9800 + y * 32 + x)


def hold_safe(pb):
    pb.memory[PL + 15] = 255                 # i-frames: the probe must not die
    pb.memory[PLAYER_HP] = max(pb.memory[PLAYER_HP], 8)


def clear_hostile_shots(pb):
    for i in range(32):
        e = EN + i * 28
        if pb.memory[e] == 1 and not pb.memory[e + 1] & 0x10:
            pb.memory[e] = pb.memory[e + 1] = 0


def body_at(pb, cmap=BODY_MAP, wreck=False):
    """Mismatched cells between the BG map at the body and the set's map."""
    bad = []
    tx, ty = pb.memory[WY["tx"]], pb.memory[WY["ty"]]
    for r in range(H):
        for c in range(W):
            i = r * W + c
            if cmap[i] == 0xFF:
                continue
            want_attr = 0x08 if wreck else (0x0E if i in HEAD else 0x0D)
            if bg(pb, 0, tx + c, ty + r) != cmap[i] or bg(pb, 1, tx + c, ty + r) != want_attr:
                bad.append((tx + c, ty + r))
    return bad


def wyrm_cells_shown(pb):
    """Body cells (by tile id, bank 1) still on the map at the body's box."""
    tx, ty = pb.memory[WY["tx"]], pb.memory[WY["ty"]]
    ids = set(BODY_MAP) - {0xFF}
    return [(tx + c, ty + r) for r in range(H) for c in range(W)
            if bg(pb, 1, tx + c, ty + r) & 0x08 and bg(pb, 0, tx + c, ty + r) in ids
            and BODY_MAP[r * W + c] != 0xFF]


def freeze(pb, mode, t=1):
    """Hold the wyrm in `mode` this frame (its tick count pinned)."""
    pb.memory[WY["mode"]] = mode
    if WY_T is not None:
        pb.memory[WY_T] = t


def aim_at_head(pb):
    """Stand just under the head, facing north."""
    tx, ty = pb.memory[WY["tx"]], pb.memory[WY["ty"]]
    put16(pb, PL + 9, tx * 8 + 32)
    put16(pb, PL + 11, (ty + H) * 8 + 1)


def fire(pb, frames, each=None):
    """Fire north for `frames` frame pairs; `each` runs before every tick."""
    for f in range(frames):
        for press in (True, False):
            hold_safe(pb)
            clear_hostile_shots(pb)
            aim_at_head(pb)
            if each:
                each(pb)
            if press:
                pb.button_press("up")
                pb.button_press("a")
            else:
                pb.button_release("a")
                pb.button_release("up")
            pb.tick()


def palette_word(pb, slot, colour):
    a = addr("_palette_bg_shadow") + (slot * 4 + colour) * 2
    return pb.memory[a] | pb.memory[a + 1] << 8


def oam_tiles(pb):
    return {pb.memory[0xFE00 + i * 4 + 2] for i in range(40)
            if 0 < pb.memory[0xFE00 + i * 4] < 160}


def head_rect():
    """frost_wyrm.c draws the head and its throat by row and column."""
    src = (ROOT / "src/game/frost_wyrm.c").read_text()
    x, y, w, h = (int(re.search(rf"#define HEAD_{k} (\d+)", src).group(1)) for k in "XYWH")
    cells = [r * W + c for r in range(y, y + h) for c in range(x, x + w)]
    assert list(array("wyrm_head_cells")) == cells, "the head moved in the art"
    for name in ("wyrm_throat_cells", "wcrack_throat_cells"):
        assert list(array(name)) == cells[-w:], f"{name}: the throat is not the head's lowest row"


def main():
    head_rect()
    SHOTS.mkdir(exist_ok=True)
    pb, boss = enter_boss(3, keep_open=True)
    for _ in range(10):
        hold_safe(pb)
        pb.tick()
    assert pb.memory[boss + 19] == 3, "not the stage-4 Colossus"
    max_hp = pb.memory[boss + 23]
    assert max_hp == 255, f"Normal HP drifted: {max_hp}"   # WYRM_HP (#1505 balance)

    # 1. The body stands at (wy_tx, wy_ty), tile for tile.
    assert not body_at(pb), f"body cells wrong: {body_at(pb)[:4]}"
    pb.screen.image.save(SHOTS / "frost-wyrm-body.png")

    # 2. The body is a wall: walking north from under the head stops at it.
    tx, ty = pb.memory[WY["tx"]], pb.memory[WY["ty"]]
    put16(pb, PL + 9, tx * 8 + 32)
    put16(pb, PL + 11, (ty + H) * 8 + 12)
    pb.button_press("up")
    for _ in range(40):
        hold_safe(pb)
        clear_hostile_shots(pb)
        freeze(pb, WM["WM_IDLE"])
        pb.memory[WY["open"]] = 0
        pb.tick()
    pb.button_release("up")
    y = ent16(pb, PL, 11)
    assert y + 8 >= (ty + H) * 8, f"hero walked into the wyrm (y={y})"

    # 3. Armour: the shut wyrm takes nothing.
    hp0 = pb.memory[boss + 14]

    def shut(pb):
        freeze(pb, WM["WM_IDLE"])
        pb.memory[WY["open"]] = 0
    fire(pb, 60, shut)
    assert pb.memory[boss + 14] == hp0, f"the shut wyrm lost HP: {hp0} -> {pb.memory[boss + 14]}"

    # 4. The open head takes hits.
    def open_(pb):
        freeze(pb, WM["WM_STUCK"])
        pb.memory[WY["open"]] = 60
    fire(pb, 30, open_)
    hp1 = pb.memory[boss + 14]
    assert hp1 < hp0, "no shot hurt the open head"

    # 5. The throat: an inhale opens it (its tiles change), a shot into it
    # chokes the wyrm (no damage, no breath) and the head opens.
    for _ in range(4):
        freeze(pb, WM["WM_INHALE"], 0)
        pb.memory[WY["open"]] = 0
        hold_safe(pb)
        pb.tick()
    tx, ty = pb.memory[WY["tx"]], pb.memory[WY["ty"]]
    shown = [bg(pb, 0, tx + c % W, ty + c // W) for c in THROAT_CELLS]
    assert shown == THROAT, f"the throat did not open: {shown} != {THROAT}"
    choked = [False]
    at_choke = []                 # (boss HP, open) on the choke's first frame

    def inhale(pb):
        if pb.memory[WY["mode"]] == WM["WM_CHOKE"]:
            if not choked[0]:
                at_choke.append((pb.memory[boss + 14], pb.memory[WY["open"]]))
            choked[0] = True
        if not choked[0]:
            freeze(pb, WM["WM_INHALE"], 2)
            pb.memory[WY["open"]] = 0
    fire(pb, 40, inhale)
    assert choked[0], f"a throat shot did not choke it (mode {pb.memory[WY['mode']]})"
    # The interrupt opens the head. Follow-up shots should now connect.
    assert at_choke[0][0] == hp1, f"the choking shot did damage: {hp1} -> {at_choke[0][0]}"
    assert at_choke[0][1] >= 90, "choke without time for a follow-up"
    assert pb.memory[boss + 14] < hp1, "follow-up missed the choked head"
    shown = [bg(pb, 0, tx + c % W, ty + c // W) for c in THROAT_CELLS]
    assert shown == [BODY_MAP[c] for c in THROAT_CELLS], "the throat stayed open after the choke"

    # 5b. The south wall is no refuge (review): a hero against it, under the
    # jaws, is bitten (hurt() sets i-frames even when the soak rounds the
    # bite to 0). The jaws must pull back before the counter window.
    IC_T = addr("_wy_ic_t")
    tx = pb.memory[WY["tx"]]
    pb.memory[WY["open"]] = 0
    freeze(pb, WM["WM_REAR"], 0)
    put16(pb, PL + 9, tx * 8 + 32)
    put16(pb, PL + 11, 112)                     # feet on row 15, the last
    pb.memory[PL + 15] = 0
    bitten = stuck = False
    for _ in range(160):
        clear_hostile_shots(pb)
        for k in range(3):
            pb.memory[IC_T + k] = 0             # no icicle confounds it
        pb.memory[PLAYER_HP] = max(pb.memory[PLAYER_HP], 8)
        if not bitten:
            put16(pb, PL + 9, tx * 8 + 32)
            put16(pb, PL + 11, 112)
        pb.tick()
        stuck |= pb.memory[WY["mode"]] == WM["WM_STUCK"] and not bitten
        if pb.memory[PL + 15]:
            bitten = True
            break
    assert bitten, "a hero against the south wall, under the jaws, was never bitten"
    assert not stuck, "the fangs stuck in the ice above a hero against the south wall"
    for _ in range(90):                          # allow the recovery
        hold_safe(pb)
        clear_hostile_shots(pb)
        pb.tick()

    # 6. The acts: 75% -> Act II, 50% -> Act III (the whiteout), 25% -> IV.
    floor_before = palette_word(pb, 0, 1)
    pb.memory[WY["open"]] = 0
    pb.memory[boss + 14] = max_hp * 3 // 4 - 1
    for _ in range(60):
        hold_safe(pb)
        clear_hostile_shots(pb)
        pb.tick()
    assert pb.memory[BOSS_ACT] == 1, f"no Act II at 75% (act {pb.memory[BOSS_ACT]})"
    # Phase HP: the vault refreezes it at each new act (Normal only).
    want = min(255, max_hp * 3 // 4 - 1 + const("WY_PHASE_HP"))   # a u8
    assert pb.memory[boss + 14] == want, (
        f"no refreeze at Act II: HP {pb.memory[boss + 14]}, want {want}")
    # #1823: to a full bar, at this act and the next two: the fight's length.
    assert want == max_hp, f"Act II starts at {want} of {max_hp}"
    pb.memory[boss + 14] = max_hp // 2 - 1
    sunk = False
    for _ in range(120):
        hold_safe(pb)
        clear_hostile_shots(pb)
        pb.tick()
        if pb.memory[WY["sunk"]]:
            sunk = True
            break
    assert pb.memory[BOSS_ACT] == 2, f"no Act III at 50% (act {pb.memory[BOSS_ACT]})"
    assert sunk, "the wyrm never went under the ice"
    assert pb.memory[boss + 14] == max_hp, f"Act III starts at {pb.memory[boss + 14]} of {max_hp}"
    for _ in range(10):
        hold_safe(pb)
        clear_hostile_shots(pb)
        freeze(pb, WM["WM_GLIDE"], 2)
        pb.tick()
    assert not wyrm_cells_shown(pb), f"body cells still shown under the ice: {wyrm_cells_shown(pb)[:4]}"
    assert palette_word(pb, 0, 1) != floor_before, "the room did not go white"
    pb.screen.image.save(SHOTS / "frost-wyrm-whiteout.png")
    # The eyes glide: put them over the hero and shoot them three times.
    hx, hy = ent16(pb, PL, 9), ent16(pb, PL, 11)

    def eyes(pb):
        if not pb.memory[WY["sunk"]]:
            return
        freeze(pb, WM["WM_GLIDE"], 2)
        px, py = ent16(pb, PL, 9), ent16(pb, PL, 11)
        pb.memory[WY["eye_x"]] = max(0, px - 3)
        pb.memory[WY["eye_y"]] = max(36, py - 10)
    for _ in range(4):
        eyes(pb)
        pb.tick()
    assert EYE_TILE in oam_tiles(pb), "the eyes are not drawn in the whiteout"
    for f in range(60):
        hold_safe(pb)
        clear_hostile_shots(pb)
        eyes(pb)
        if f & 1:
            pb.button_press("a")
        else:
            pb.button_release("a")
        pb.tick()
        if not pb.memory[WY["sunk"]]:
            break
    pb.button_release("a")
    for _ in range(2):                       # the surfacing settles a frame on
        hold_safe(pb)
        pb.tick()
    assert not pb.memory[WY["sunk"]], (
        f"three eye hits did not bring it up (hits {pb.memory[WY['eye_hits']]})")
    assert pb.memory[WY["mode"]] == WM["WM_STUCK"] and pb.memory[WY["open"]], (
        f"it surfaced without its head open: mode {pb.memory[WY['mode']]} open {pb.memory[WY['open']]} act {pb.memory[BOSS_ACT]} hp {pb.memory[boss + 14]}")
    assert not body_at(pb, CRACK_MAP), f"surfaced body cells wrong: {body_at(pb, CRACK_MAP)[:4]}"
    # A surfacing never leaves the hero inside the body.
    px, py = ent16(pb, PL, 9), ent16(pb, PL, 11)
    tx, ty = pb.memory[WY["tx"]], pb.memory[WY["ty"]]
    assert not (px + 13 >= tx * 8 and px + 2 < (tx + W) * 8
                and py + 15 >= ty * 8 and py + 8 < (ty + H) * 8), "hero left inside the body"
    pb.memory[boss + 14] = max_hp // 4 - 1
    for _ in range(90):
        hold_safe(pb)
        clear_hostile_shots(pb)
        pb.tick()
    assert pb.memory[BOSS_ACT] == 3, f"no Act IV at 25% (act {pb.memory[BOSS_ACT]})"
    # From 62 of 255, so one point short: not a pixel of the bar.
    assert pb.memory[boss + 14] >= max_hp - 1, f"Act IV starts at {pb.memory[boss + 14]} of {max_hp}"
    assert pb.memory[WY["set"]] == 1 and not pb.memory[WY["sunk"]], "Act IV did not rise cracked"
    assert palette_word(pb, 0, 1) == floor_before, "the whiteout did not thaw"
    # Compare outside the inhale/breath, whose open throat swaps four cells.
    for _ in range(400):
        hold_safe(pb)
        clear_hostile_shots(pb)
        pb.tick()
        if pb.memory[WY["mode"]] not in (WM["WM_INHALE"], WM["WM_BREATH"]):
            break
    for _ in range(3):                       # a redraw can straddle a frame
        hold_safe(pb)
        pb.tick()
    assert not body_at(pb, CRACK_MAP), f"cracked cells wrong: {body_at(pb, CRACK_MAP)[:4]} mode {pb.memory[WY['mode']]} t {pb.memory[WY_T]} open {pb.memory[WY['open']]}"
    pb.screen.image.save(SHOTS / "frost-wyrm-cracked.png")

    # 7. The kill: the wreck stands where the body was, from its own tiles.
    pb.memory[boss + 14] = 1

    def kill(pb):
        if not pb.memory[WY["dead"]]:
            freeze(pb, WM["WM_STUCK"])
            pb.memory[WY["open"]] = 60
    for _ in range(60):
        fire(pb, 1, kill)
        if pb.memory[WY["dead"]]:
            break
    assert pb.memory[WY["dead"]], "the wyrm never fell"
    for _ in range(30):
        hold_safe(pb)
        pb.tick()
    assert not body_at(pb, WRECK_MAP, wreck=True), f"wreck cells wrong: {body_at(pb, WRECK_MAP, True)[:4]}"
    assert set(WRECK_MAP) - {0xFF}, "the wreck has no tiles"
    lcdc = pb.memory[0xFF40]
    pb.memory[0xFF40] = lcdc & 0x7F
    base = 0x8000 if lcdc & 0x10 else 0x9000
    loaded = bytes(vram(pb, 1, base + 72 * 16, base + 72 * 16 + len(WRECK_TILES)))
    pb.memory[0xFF40] = lcdc
    assert loaded == WRECK_TILES, "wreck tiles not loaded at ids 72.."
    pb.screen.image.save(SHOTS / "frost-wyrm-wreck.png")
    tx, ty = pb.memory[WY["tx"]], pb.memory[WY["ty"]]
    put16(pb, PL + 9, tx * 8 + 32)
    put16(pb, PL + 11, (ty + H) * 8 + 4)
    pb.button_press("up")
    # A breath may have left the hero SLOW: walk until past the wreck's
    # bottom row rather than for a fixed time.
    for _ in range(160):
        hold_safe(pb)
        pb.tick()
        if ent16(pb, PL, 11) + 8 < (ty + H) * 8:
            break
    pb.button_release("up")
    y = ent16(pb, PL, 11)
    assert y + 8 < (ty + H) * 8, f"the wreck still blocks the hero (y={y})"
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
    assert not body_at(pb, WRECK_MAP, wreck=True), "the wreck did not survive the redraw"
    pb.stop(save=False)

    # 8. Easy keeps WYRM_EASY_HP_PCT of the HP.
    pb, boss = enter_boss(3, keep_open=True, easy=True)
    for _ in range(4):
        pb.tick()
    easy = pb.memory[boss + 14]
    share = int(re.search(r"#define WYRM_EASY_HP_PCT +(\d+)u",
                          (ROOT / "src/game/frost_wyrm.h").read_text()).group(1))
    assert easy == max_hp * share // 100, f"Easy HP {easy}, want {max_hp * share // 100}"
    assert pb.memory[boss + 23] == easy, "Easy max HP latch drifted"
    pb.stop(save=False)
    print(f"[frost-wyrm] PASS body, wall, armour, {hp0 - hp1} open-head damage, throat choke, "
          f"acts II-IV (refreeze, whiteout, eye hits, surfacing, cracked), wreck, Easy {easy} HP")


if __name__ == "__main__":
    main()
