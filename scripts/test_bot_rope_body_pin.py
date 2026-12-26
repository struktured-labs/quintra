#!/usr/bin/env python3
"""#1551: the balance bot's body-pin dash fires against a Rope on Easy.

The bot arms its body dash on a repeated contact hit from the same body
(Wolfkin on the first). "Repeated" was a flat 90 frames. The cart grants
30 i-frames per contact hit, so on Normal a re-contact lands 30-90 frames
on; Easy multiplies that by EASY_IFRAME_MULTIPLIER (4) to 120, so no
second hit could ever land inside 90 frames and the dash was dead on every
Easy hold for Vespine and Sauran. The window now runs to the hit's own
i-frames + 60: still exactly 90 on Normal, 180 on Easy.

This runs the whole bot (quintra_balance_bot.lua, its real main loop) under
lupa against the cart in PyBoy: emu:read8 reads WRAM, setKeys drives the
joypad, runFrame ticks. The scene is planted: an Easy Vespine pressed
against the west wall of a walled court, a live Rope (kind 9, 250 HP so it
outlives the fight) charging along her row. The bot fights it; the Rope
pins her to a wall. Her Will is held empty, so a MAX art cannot knock the Rope
off its charge. Whether the repeated hit lands on the wall still depends on
frame phase, so the Easy scene starts from up to PHASES offsets and is judged
on the first one that pins her where the plain "away" step points into the
wall; one must.

  Easy:   two Rope hits with the cart's 120 i-frames; a BOTBODYDASH against
          the Rope fires on the repeated hit while she is on the wall, and
          she leaves: 8+ px from the pin within 45 frames, and no Rope hit
          for the next 120 frames.
  Normal: the control. The same scene's Rope hits land 130+ frames apart
          with 30 i-frames, so no dash is armed: the window there is still
          90, not widened for everyone.

  #1561: the Easy dash from the north wall must not point UP into it.

Run: uv run --with "pyboy==2.7.0" --with pillow --with numpy --with lupa \
         python scripts/test_bot_rope_body_pin.py
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

from lupa import LuaRuntime

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import test_will_max as w  # noqa: E402
from quintra_tmp import tmp_path  # noqa: E402

BOT = ROOT / "scripts" / "quintra_balance_bot.lua"
SH = (ROOT / "scripts" / "run_balance_bot.sh").read_text()
VESPINE, ROPE = 4, 9
PHASES = 8
RS_DIFFICULTY = 26
BUTTONS = {1: "a", 2: "b", 4: "select", 8: "start",
           16: "right", 32: "left", 64: "up", 128: "down"}
HIT = re.compile(r"BOTHIT f=(\d+) room=\d+ world=\S+ hp=\d+->\d+ src=(\d+) "
                 r"pos=(\d+),(\d+) ifr=(\d+)")
DASH = re.compile(r"BOTBODYDASH f=(\d+) room=\d+ pos=(\d+),(\d+) "
                  r"target=(\d+)@(\d+),(\d+) dir=([0-9A-F]+)")

failures: list[str] = []


def check(ok: bool, label: str) -> None:
    print(("PASS " if ok else "FAIL ") + label)
    if not ok:
        failures.append(label)


def sym(name: str) -> str:
    m = re.search(rf"^DEF {re.escape(name)} 0x([0-9A-Fa-f]+)", w.NOI, re.M)
    return str(int(m.group(1), 16)) if m else "0"


def bot_env(out: Path, easy: bool, frames: int) -> dict[str, str]:
    """The addresses run_balance_bot.sh hands the bot, from the same .noi."""
    var = dict(re.findall(
        r"^(\w+)=\$\(awk '/DEF (_\w+) / \{print \$3\}' \"\$NOI\"\)", SH, re.M))
    env = {key: sym(var[v]) if v in var else "0"
           for key, v in re.findall(r"(QUINTRA_\w+_ADDR)=\"\$(\w+)\"", SH)}
    loop = re.search(r"for sym in (.*?); do", SH, re.S)
    for s in loop.group(1).replace("\\\n", " ").split():
        env[f"QUINTRA_{s.upper()}_ADDR"] = sym("_" + s)
    assert env["QUINTRA_PL_ADDR"] != "0" and env["QUINTRA_EN_ADDR"] != "0"
    env.update({
        "QUINTRA_BOT_DEBUG": "1",
        "QUINTRA_BOT_DEBUG_OUT": str(out / "bot.log"),
        "QUINTRA_BOT_OUT": str(out / "bot.csv"),
        "QUINTRA_BOT_FRAMES": str(frames),
        "QUINTRA_BOT_CLASS": str(VESPINE), "QUINTRA_BOT_RUN": "1",
        # Start in the planted room: no title boot, no class select.
        "QUINTRA_BOT_RESUME_STATE": "1",
        "QUINTRA_BOT_EASY": "1" if easy else "0",
        "TMPDIR": str(out),
    })
    return env


def plant(easy: bool, phase: int = 0):
    pb = w.boot(VESPINE)
    w.clear_arena(pb)
    for y in range(17):
        for x in range(20):
            wall = x in (0, 19) or y in (0, 16)
            pb.memory[w.TILEMAP + y * 20 + x] = 2 if wall else 1
    pb.memory[int(sym("_run_state")) + RS_DIFFICULTY] = 1 if easy else 0
    pb.memory[w.PLAYER + 2] = pb.memory[w.PLAYER + 1]
    w.put16(pb, w.PLAYER + 9, 8)          # against the west wall
    w.put16(pb, w.PLAYER + 11, 64)
    e = w.ENTITIES
    pb.memory[e] = 2                      # ENT_ENEMY
    pb.memory[e + 1] = 0x07               # active, alive, on-screen
    w.put16(pb, e + 3, 72)                # in her row, 64 px east
    w.put16(pb, e + 7, 64)
    pb.memory[e + 14] = 250
    pb.memory[e + 17] = ROPE
    pb.memory[e + 25] = 0x88
    pb.memory[e + 26] = 1
    pb.tick(1 + phase)
    return pb


def run_bot(easy: bool, frames: int, phase: int = 0):
    """Returns (bot debug log text, per-frame (frame, px, py))."""
    out = tmp_path(f"bot-rope-body-pin-{'easy' if easy else 'normal'}")
    out.mkdir(parents=True, exist_ok=True)
    for f in out.glob("bot.*"):
        f.unlink()
    pb = plant(easy, phase)
    env = bot_env(out, easy, frames)
    lua = LuaRuntime(unpack_returned_tuples=True)
    g = lua.globals()
    held = [0]
    track: list[tuple[int, int, int]] = []

    def set_keys(k):
        k = int(k)
        for bit, name in BUTTONS.items():
            if k & bit and not held[0] & bit:
                pb.button_press(name)
            elif not k & bit and held[0] & bit:
                pb.button_release(name)
        held[0] = k

    def run_frame():
        pb.memory[w.PLAYER + w.WILL_OFFSET] = 0
        pb.memory[w.PLAYER + w.LEVEL_OFFSET] = 0
        pb.tick(1)
        px = pb.memory[w.PLAYER + 9] | pb.memory[w.PLAYER + 10] << 8
        py = pb.memory[w.PLAYER + 11] | pb.memory[w.PLAYER + 12] << 8
        track.append((len(track) + 1, px, py))

    g.py_read8 = lambda a: pb.memory[int(a) & 0xFFFF]
    g.py_getenv = lambda k: env.get(k)
    g.py_set_keys = set_keys
    g.py_run_frame = run_frame
    g.py_frame = lambda: len(track)
    lua.execute("""
        emu = {}
        function emu:read8(a) return py_read8(a) end
        function emu:setKeys(k) py_set_keys(k) end
        function emu:runFrame() py_run_frame() end
        function emu:currentFrame() return py_frame() end
        function emu:screenshot() end
        function emu:saveStateBuffer() return "" end
        console = {log = function() end}
        os.getenv = function(k) return py_getenv(k) end
    """)
    lua.execute(BOT.read_text())
    pb.stop(save=False)
    return (out / "bot.log").read_text(errors="replace"), track


def wall_pin(log: str) -> bool:
    """The first Rope dash fired on a wall the plain away step points into.

    Being on a wall is not enough: with the Rope more beside the hero than
    below, "away" already runs along the wall, and #1561's bug cannot show.
    """
    dash = next((m.groups() for m in DASH.finditer(log) if int(m[4]) == ROPE), None)
    if dash is None:
        return False
    px, py, tx, ty = (int(dash[i]) for i in (1, 2, 4, 5))
    if abs(px - tx) >= abs(py - ty):
        return px >= 160 - 24 if px >= tx else px <= 7
    return py >= 136 - 16 if py >= ty else py <= 7


def main() -> int:
    # Easy: the dash fires on the pin and the hero leaves.
    for phase in range(PHASES):
        log, track = run_bot(easy=True, frames=1100, phase=phase)
        if wall_pin(log):
            break
    print(f"Easy scene: start phase {phase}")
    check(wall_pin(log), "Easy: a start phase pins her where the plain away "
          "step points into the wall")
    hits = [tuple(map(int, m.groups())) for m in HIT.finditer(log)]
    rope_hits = [h for h in hits if h[1] == ROPE]
    check(sum(h[4] >= 120 for h in rope_hits) >= 2,
          f"Easy: the Rope lands repeated hits with the cart's 120 i-frames "
          f"({[(h[0], h[4]) for h in rope_hits]})")
    dashes = [m.groups() for m in DASH.finditer(log)]
    rope_dash = [d for d in dashes if int(d[3]) == ROPE]
    check(bool(rope_dash),
          f"Easy: a BOTBODYDASH fires against the Rope ({len(rope_dash)} dash(es))")
    if rope_dash:
        f0, px, py = map(int, rope_dash[0][:3])
        on_wall = py <= 7 or px <= 7 or px >= 160 - 24 or py >= 136 - 16
        check(on_wall and any(h[0] == f0 for h in rope_hits),
              f"Easy: it fires on a repeated Rope hit while she is on the wall "
              f"(f{f0} at {px},{py})")
        # #1561: the dash is an 8-px double tap; from the wall strip it
        # must not point into that wall (UP from y=3 went nowhere).
        # The bot's own edge rule (quintra_giant_body_dash_dir).
        into = {0x40: py <= 7, 0x80: py >= 136 - 16,
                0x20: px <= 7, 0x10: px >= 160 - 24}
        d = int(rope_dash[0][6], 16)
        tx, ty = map(int, rope_dash[0][4:6])
        sx, sy = {0x40: (0, -8), 0x80: (0, 8), 0x20: (-8, 0),
                  0x10: (8, 0)}.get(d, (0, 0))
        opens = (abs(px + sx - tx) + abs(py + sy - ty)
                 > abs(px - tx) + abs(py - ty))
        check(not into.get(d, False) and opens,
              f"Easy: the dash leaves along the wall, not into it, and opens "
              f"the gap to the Rope (dir={d:02X} at {px},{py}, Rope {tx},{ty})")
        away = [f for f, x, y in track[f0:f0 + 45]
                if max(abs(x - px), abs(y - py)) >= 8]
        later = [h[0] for h in rope_hits if f0 < h[0] <= f0 + 120]
        check(bool(away) and not later,
              f"Easy: she leaves the pin (8+ px by f{away[0] if away else '-'}; "
              f"Rope hits in the next 120 frames: {later})")
    # Normal: the window is still 90; this scene's hits are further apart.
    # Whether the Rope lands two such hits depends on frame phase too, so take
    # the first start that shows them; a dash there is still a failure.
    for phase in range(PHASES):
        log, _ = run_bot(easy=False, frames=900, phase=phase)
        hits = [tuple(map(int, m.groups())) for m in HIT.finditer(log)]
        gaps = [b[0] - a[0] for a, b in zip(hits, hits[1:])
                if a[1] == b[1] == ROPE]
        if gaps and min(gaps) > 90:
            break
    print(f"Normal scene: start phase {phase}")
    dashes = [m.groups() for m in DASH.finditer(log)]
    check(len(hits) >= 2 and min(gaps or [0]) > 90 and not dashes,
          f"Normal: hits {min(gaps or [0])}+ frames apart arm no dash "
          f"(gaps {gaps}, {len(dashes)} dash(es))")
    print(f"[bot-rope-body-pin] {'FAIL' if failures else 'PASS'} "
          f"{7 - len(failures)}/7")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
