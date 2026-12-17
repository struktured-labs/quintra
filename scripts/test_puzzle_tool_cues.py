#!/usr/bin/env python3
"""ROM regression (#1265): a puzzle pocket's tool cues tell the truth.

A tool is cued as the way through only where the room needs it, and an
optional tool says it is optional.

Mire Ferry (Toxic Mire). Its cues (LURE then START on pickup, START again
past the Star door, the guide's "START A DROPS LURE") say the lure is how
the gate opens. gate_step also opens the gate while the hero stands on the
weight plate, so #1265 asked whether the room is solvable without the lure.
It is not, and this pins it:
  * with the Star door open and no lure, the hero on the weight plate opens
    the gate, but walking off, or dodge-dashing off right, down or
    diagonally, shuts it before the hero reaches the gate row (14),
  * no word card is shown while the lure stays on its stand,
  * the lure path still works and is cued LURE then START (never OPTION):
    dropped, it wakes the Stone Jagger, the flip ferries it onto the plate,
    and the hero walks through the open gate into the ante.
If a later change makes the plate alone enough, the lure cues become a
misleading prompt: change them in the same PR.

Turret Churn (Shadow Keep). The door also opens by timing the turret or by
shooting it out (test_churn_room.py proves both), so the Rime Pipes
pedestal is optional: its pickup shows PIPES then OPTION, on screen, and
no START prompt.
"""
import io
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_ferry_room as F  # noqa: E402
import test_churn_room as C  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
A = F.tsa.addr
DASH_CD = A("_room_dash_cd")
SHOW_WORD = A("_hud_show_word")
GATE_ROW = 14


def word_ids():
    src = (ROOT / "src/render/hud.h").read_text()
    body = src[src.index("NW_REVIVE"):src.index("NW_COUNT")]
    body = re.sub(r"//[^\n]*", "", body)
    names = [n.strip() for n in body.split(",") if n.strip()]
    assert all(re.fullmatch(r"NW_\w+", n) for n in names), names
    return {n: i for i, n in enumerate(names)}


NW = word_ids()


def glyphs(word):
    tiles = (ROOT / "src/render/tiles.h").read_text()

    def tile(ch):
        name = "HUD_STATUS_S" if ch == "S" else f"BGT_AREA_{ch}"
        return int(re.search(rf"#define {name}\s+(\d+)", tiles).group(1))
    return bytes(tile(c) for c in word)


def record_words(pb):
    words = []
    # A BANKED u8 argument rides on the stack: hud_show_word reads it with
    # ldhl sp,#6 at its first instruction (past the far-call frame).
    pb.hook_register(SHOW_WORD >> 16, SHOW_WORD & 0xFFFF,
                     lambda _ctx: words.append(
                         pb.memory[(pb.register_file.SP + 6) & 0xFFFF]), None)
    return words


def names(words):
    inv = {i: n for n, i in NW.items()}
    return [inv.get(w, w) for w in words]


def on_screen(r, word, frames):
    """True once the word's glyphs appear in a row of either BG map."""
    want = glyphs(word)
    for _ in range(frames):
        r.tick()
        vram = bytes(r.pb.memory[a] for a in range(0x9800, 0xA000))
        if want in vram:
            return True
    return False


# ---------------------------------------------------------------- ferry

def to_ped(r, lx):
    r.walk(lx, 3, axis_first="y")
    r.walk(lx, 3)
    r.walk(lx, 2, axis_first="y")


def deepest_row(r, frames):
    best = -1
    for _ in range(frames):
        r.tick()
        best = max(best, r.cell()[1])
    return best


def dash_off(r, dirs):
    """Double-tap (the dodge-dash), hold the dash direction, then down
    toward the gate. Returns the deepest row the feet reached."""
    for b in dirs:
        r.pb.button_press(b)
    r.tick(2)
    for b in dirs:
        r.pb.button_release(b)
    r.tick(3)
    for b in dirs:
        r.pb.button_press(b)
    r.tick()
    assert r.m(DASH_CD), f"no dodge-dash fired for {dirs}"
    best = deepest_row(r, 30)
    for b in dirs:
        r.pb.button_release(b)
    r.pb.button_press("down")
    best = max(best, deepest_row(r, 40))
    r.pb.button_release("down")
    return best


def ferry():
    r, cell = F.open_room(F.SEED)
    words = record_words(r.pb)
    r.clear_enemies()
    F.enter(r)
    to_ped(r, 6)
    assert r.m(F.HELD) & F.STAR, f"Star key not taken: held={r.m(F.HELD)}"
    r.walk(6, 3, axis_first="y")
    r.walk(5, 3)
    r.walk(5, 7, axis_first="y")
    r.press("down", 12, 4)
    assert r.m(F.OPEN) & F.DOOR_STAR, "the Star door did not open"
    r.walk(5, 10, axis_first="y")
    r.walk(1, 10)
    for _ in range(3):
        r.walk(1, 11, axis_first="y")
        if r.m(F.GATE):
            break
    assert r.m(F.GATE) == 1 and r.m(F.WPRESS) == 1, (
        f"the hero on the weight plate did not open the gate: cell "
        f"{r.cell()} gate {r.m(F.GATE)}")
    assert r.m(F.LURE) == 0 and r.m(F.HINTS) == 0 and not words, (
        f"no lure taken yet, but lure={r.m(F.LURE)} START cues="
        f"{r.m(F.HINTS)} words={names(words)}")
    snap = io.BytesIO()
    r.pb.save_state(snap)

    tries = {}
    r.walk(5, 13)
    r.walk(5, 15, axis_first="y")
    tries["walk"] = (r.cell()[1], r.m(F.GATE))
    for dirs in (["right"], ["down"], ["right", "down"]):
        snap.seek(0)
        r.pb.load_state(snap)
        best = dash_off(r, dirs)
        tries["dash " + "+".join(dirs)] = (best, r.m(F.GATE))
    for name, (row, gate) in tries.items():
        assert row < GATE_ROW and gate == 0, (
            f"{name}: without the lure the hero reached row {row} "
            f"(gate {gate}); the lure cues would now be a misleading prompt")
    assert r.m(F.HINTS) == 0 and not words, (
        f"cued with no lure: START {r.m(F.HINTS)}, words {names(words)}")
    print(f"[tool-cues] ferry, plate only (row, gate): {tries}")

    # The lure path: take it, drop it, flip, and walk through the gate.
    snap.seek(0)
    r.pb.load_state(snap)
    r.walk(1, 10, axis_first="y")
    r.walk(5, 10)
    r.walk(5, 3, axis_first="y")
    to_ped(r, 9)
    assert r.m(F.LURE) == 1, "lure not carried"
    assert names(words) == ["NW_LURE", "NW_START"], (
        f"lure pickup words {names(words)}, want LURE then START")
    r.walk(9, 3, axis_first="y")
    r.walk(5, 3)
    r.walk(5, 9, axis_first="y")
    r.walk(2, 9)
    r.pack(F.TOOL_LURE)
    assert r.m(F.LURE) == 2 and r.m(F.JST) == F.J_SEEK, (
        f"lure drop: lure={r.m(F.LURE)} jagger={r.m(F.JST)}")
    r.walk(6, 9)
    assert r.m(F.DIR) == 1, "the flip plate did not turn the belt"
    for _ in range(240):
        if r.m(F.JST) == F.J_SETTLED and r.m(F.GATE):
            break
        r.tick()
    assert r.m(F.JST) == F.J_SETTLED and r.m(F.GATE) == 1, (
        f"Jagger st={r.m(F.JST)} gate={r.m(F.GATE)}")
    r.tick(6)
    for _ in range(3):
        r.walk(5, 13)
        if r.cell() == (5, 13):
            break
    r.walk(5, 15, axis_first="y")
    assert r.cell()[1] >= 15 and r.m(F.GATE) == 1, (
        f"with the lure the hero did not reach the ante: {r.cell()}")
    assert "NW_OPTION" not in names(words), (
        f"the required lure was cued as optional: {names(words)}")
    r.pb.stop(save=False)
    print(f"[tool-cues] ferry seed {F.SEED:#x} cell {cell}: the plate alone "
          f"never passes the gate; the lure does, cued {names(words)}")


# ---------------------------------------------------------------- churn

def churn():
    r, cell = C.open_room(C.SEED)
    words = record_words(r.pb)
    r.shielded()
    r.set_pos(*C.at(6, 9))
    r.tick(2)
    del words[:]
    r.walk(11, 9)
    assert C.wait_for(r, lambda: r.m(C.CHARGE) == 1, 30), "no Pipes charge"
    r.tick(2)
    assert names(words) == ["NW_PIPES", "NW_OPTION"], (
        f"Pipes pickup words {names(words)}, want PIPES then OPTION")
    assert on_screen(r, "PIPES", 120), "PIPES never drawn"
    assert on_screen(r, "OPTION", 240), "OPTION never drawn"
    r.pb.stop(save=False)
    print(f"[tool-cues] churn seed {C.SEED:#x} cell {cell}: Pipes pickup "
          f"shows {names(words)} on screen")


def main():
    for word in ("PIPES", "OPTION"):
        assert f"NW_{word}" in NW, f"no NW_{word} card"
    ferry()
    churn()
    print("[tool-cues] PASS")


if __name__ == "__main__":
    main()
