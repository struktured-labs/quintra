#!/usr/bin/env python3
"""#1028: no scanline through the Colossus body carries more than 10 OBJs.

The hardware draws the first 10 OBJs on a line and drops the rest. In the
stage-4 spider fight the 6-wide body rows plus the hero, shots and boss
bolts reached 14 OBJs on a line, so the same high OAM slots vanished every
frame. oam_cap.c (bank 40) now hides the lowest-priority OBJs on a crowded
line, rotating each frame, with the hero's OAM 0..3 and the body never
hidden. Since #1145 the every-line pass does this for the body rows too
(#1028's own row walk is gone), so the control turns that pass off.

#1505: the Spider became the BG-tile Frost Wyrm (no OBJ body), so the fight
was stage 5's Mire Heart, the last OBJ-bodied large Colossus; #1575 made
that the BG-tile Bogheart too. The fight is now stage 6's Duskharrow (its
own 4x5 bank-1 OBJ body, not large_boss.c's grid, so the body-row count
reads 0): uncapped worst line 14, capped 10, 1444 vs 1394 loop frames.

The fight is played twice from the same save, with the same inputs:

  capped    the ROM as built;
  uncapped  the same run with _oam_cap_lines_off = 1 (the pass off). This
            is the control: it must show body lines over 10, or the fight
            never crowded and the capped pass proves nothing.

Asserts on the capped run, reading hardware OAM (0xFE00) every frame:
  * no line crossing the body's rows holds more than 10 OBJs;
  * the cap engaged (_oam_cap_hidden > 0 on some frames);
  * the hero's slots 0..3 are never hidden;
  * nothing starves: no OAM slot stays hidden for more than MAX_STARVE
    builds in a row, counted at each finished build (oam_guard_end);
  * no meaningful lag: game-loop frames are within LAG_TOLERANCE of the
    uncapped run.

#1165: that sharing check used to count emulator frames, sampled once a
frame. A loop pass takes ~1.4 frames, so the count measured loop speed and
phase, not rotation: #1075's faster loop moved it from 14-17 to 19-27 with
the sharing unchanged (59 vs 58 builds), and no rotation mutant turned it
red, because the bullets and the hero move and change the crowded line
every few builds anyway. The arena check now counts builds and only guards
against starvation. Rotation itself is asserted on a STATIC line
(static_line): the hero parked mid-screen on the stage-1 first room with
ten pinned 8x8 crawlers on its row, 12 OBJs on one band on every build.
Per crawler, the longest run of builds with its OBJ hidden must stay within
STATIC_MAX_RUN. Measured (600 builds): this ROM 3; the cap's walk cursor
frozen (oam_cap.c walk() never advances *first) 52; that plus the draw
rotation frozen (edr_rot = 0) 151. The draw rotation frozen alone stays at
3: on a static line the cap's own round robin does the sharing.

#1883: the cap used to count 8-line bands two at a time, so it hid sprites on
lines that had room. Every finished build of the arena and of the static line
is now held to the real rule: over 10 on no line, and nothing hidden that fits.
A build about to miss VBlank skips the second look and says so (oam_cap_late).

    PYTHONPATH=scripts/quintra_sitecustomize \\
        uv run --with "pyboy==2.7.0" --with pillow python scripts/test_oam_line_cap.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_boss_identity import enter_boss, PL, addr  # noqa: E402

FRAMES = 1500
MAX_STARVE = 120       # builds an OAM slot may stay hidden in a row in the arena (2 s);
                        # measured 59 (main and #1075's faster loop: 59, 58), a coarse
                        # starvation guard that does not move with loop speed
STATIC_BUILDS = 600
STATIC_MAX_RUN = 6      # builds a pinned crawler may stay hidden in a row; this ROM 3,
                        # the walk-cursor mutant 52 (see the docstring)
STATIC_XS = (8, 20, 32, 44, 56, 96, 108, 120, 132, 144)   # world x, the hero at 72
# Capped loop frames >= 92% of uncapped. The control has had no cap at all
# since #1145 (before, it still ran the any-line pass when a build fit).
# Measured on this fight: main's cap (row walk + budget-gated line pass)
# 1039 / 1085 = -4.2%; #1145's every-build line pass 1021 / 1082 = -5.6%,
# 1.7% below main's capped run. grokbot accepted ~5% in the most crowded
# fights (#1145); 8% leaves room for the run-to-run spread.
LAG_TOLERANCE = 0.08
PATTERN = ["left", "up", "right", "down"]


def hidden_that_fit(mem, shadow, hid):
    """1 if a sprite the cap hid has eight lines with room on them (#1883), on a
    build that had the time to look (oam_cap_late)."""
    if mem[addr("_oam_cap_late")]:
        return 0
    lines, ys = [0] * 176, []
    for i in range(40):
        y = mem[shadow + i * 4]
        if 0 < y < 160:
            for ly in range(y, y + 8):
                lines[ly] += 1
        if mem[hid + i]:
            ys.append(mem[hid + i])
    return int(any(max(lines[y:y + 8]) < 10 for y in ys))


def fight(capped):
    pb, _boss = enter_boss(5, keep_open=True)
    mem = pb.memory
    base_a, y_a, rows_a = (addr(n) for n in (
        "_large_boss_oam_base", "_large_boss_oam_y", "_large_boss_oam_rows"))
    hidden_a, hid_y_a = addr("_oam_cap_hidden"), addr("_oam_cap_hid_y")
    loop_a, shadow_a = addr("_loop_frame_counter"), addr("_shadow_OAM")
    if not capped:
        mem[addr("_oam_cap_lines_off")] = 1
    start = mem[loop_a] | mem[loop_a + 1] << 8
    res = {"body_over": 0, "worst_body": 0, "worst_any": 0, "engaged": 0,
           "hero_hidden": 0, "max_run": 0, "builds": 0, "frames": FRAMES, "fit": 0}
    run = [0] * 40
    end = addr("_oam_guard_end")

    def built(_ctx):
        # Counted per finished build, not per sampled frame (#1165).
        res["builds"] += 1
        res["fit"] += hidden_that_fit(mem, shadow_a, hid_y_a)
        for i in range(40):
            if mem[hid_y_a + i]:
                run[i] += 1
                res["max_run"] = max(res["max_run"], run[i])
            else:
                run[i] = 0

    if capped:
        pb.hook_register(end >> 16, end & 0xFFFF, built, None)
    for f in range(FRAMES):
        mem[PL + 15] = 60                    # i-frames: the hero stays alive
        mem[PL + 2] = mem[PL + 1]
        if f % 90 == 0:
            for b in PATTERN:
                pb.button_release(b)
            pb.button_press(PATTERN[(f // 90) % 4])
        if f % 12 == 0:
            pb.button_press("a")
        elif f % 12 == 4:
            pb.button_release("a")
        pb.tick()

        tall = 16 if mem[0xFF40] & 0x04 else 8
        count = [0] * 144
        for i in range(40):
            y = mem[0xFE00 + i * 4]
            if y == 0 or y >= 160:
                continue
            for ly in range(max(0, y - 16), min(144, y - 16 + tall)):
                count[ly] += 1
        res["worst_any"] = max(res["worst_any"], max(count))
        top = mem[y_a] - 16
        body = range(max(0, top), min(144, top + 8 * mem[rows_a]))
        if len(body):
            m = max(count[ly] for ly in body)
            res["worst_body"] = max(res["worst_body"], m)
            if m > 10:
                res["body_over"] += 1
        if capped:
            if mem[hidden_a]:
                res["engaged"] += 1
            res["hero_hidden"] += sum(1 for i in range(4) if mem[hid_y_a + i])
    res["loops"] = ((mem[loop_a] | mem[loop_a + 1] << 8) - start) & 0xFFFF
    res["base"] = mem[base_a]
    pb.stop(save=False)
    return res


def static_line():
    """Ten pinned 8x8 crawlers and the parked hero on one band (#1165).

    Returns the per-crawler longest hidden run in builds, read at every
    oam_guard_end, plus how often the cap engaged and the worst line left.
    """
    import bench_crowded_baseline as bcb
    sym = bcb.load_noi(bcb.NOI)
    pb = bcb.boot_room()
    mem = pb.memory
    cx, cy = mem[sym["_room_camera_x"]], mem[sym["_room_camera_y"]]
    bcb.fill_floor(pb, sym)
    bcb.clear_entities(pb, sym)
    row_y = cy + 56
    xs = [cx + x for x in STATIC_XS]
    for i, x in enumerate(xs):
        bcb.write_entity(pb, sym["_entities"], i, bcb.ENT_ENEMY,
                         bcb.EF_ACTIVE | bcb.EF_ALIVE | bcb.EF_ON_SCREEN,
                         x, row_y, bcb.SPR_CRAWLER, 200, 0, 0x77,
                         ai0=bcb.ENEMY_CRAWLER)
    mem[sym["_entity_enemy_count"]] = len(xs)
    saved = bcb.snapshot_entities(pb, sym)
    hero, pl = (cx + 72, row_y), sym["_player"]

    def pin():
        bcb.pin_coordinates(pb, sym, saved)
        bcb.sustain_player(pb, sym)
        mem[pl + 15] = 0                    # no i-frame blink: the hero is always drawn
        for off, v in ((9, hero[0]), (11, hero[1])):
            mem[pl + off], mem[pl + off + 1] = v & 0xFF, v >> 8

    shadow, hid = sym["_shadow_OAM"], sym["_oam_cap_hid_y"]
    res = {"builds": 0, "engaged": 0, "worst": 0, "run": [0] * len(xs),
           "max_run": [0] * len(xs), "shown": [0] * len(xs), "moved": 0,
           "crowded": 0, "wrong": 0, "fit": 0, "late": 0}

    def built(_ctx):
        if mem[sym["_room_camera_x"]] != cx or mem[sym["_room_camera_y"]] != cy:
            res["moved"] += 1
        res["builds"] += 1
        res["engaged"] += mem[sym["_oam_cap_hidden"]] > 0
        rows, hidden, shown = [0] * 144, set(), set()
        full = [0] * 144                    # the lines as drawn, before the cap
        for i in range(40):
            y, x = mem[shadow + i * 4], mem[shadow + i * 4 + 1]
            k = next((j for j, ex in enumerate(xs) if ex <= x - 8 + cx < ex + 8), None)
            if 0 < y < 160 and 0 < x < 168:
                for ly in range(max(0, y - 16), min(144, y - 8)):
                    rows[ly] += 1
                if k is not None and i >= 4:
                    shown.add(k)
            if mem[hid + i] and k is not None and i >= 4:
                hidden.add(k)
            drawn = mem[hid + i] or y
            if 0 < drawn < 160:
                for ly in range(max(0, drawn - 16), min(144, drawn - 8)):
                    full[ly] += 1
        res["worst"] = max(res["worst"], max(rows))
        res["crowded"] += max(full) > 10
        res["fit"] += hidden_that_fit(mem, shadow, hid)
        late = mem[sym["_oam_cap_late"]]
        res["late"] += late
        res["wrong"] += (max(full) > 10) != (mem[sym["_oam_cap_hidden"]] > 0) and not late
        for k in range(len(xs)):
            res["shown"][k] += k in shown
            res["run"][k] = res["run"][k] + 1 if k in hidden else 0
            res["max_run"][k] = max(res["max_run"][k], res["run"][k])

    for _ in range(30):
        pin()
        pb.tick()
    end = sym["_oam_guard_end"]
    pb.hook_register(end >> 16, end & 0xFFFF, built, None)
    for _ in range(STATIC_BUILDS * 3):
        if res["builds"] >= STATIC_BUILDS:
            break
        pin()
        pb.tick()
    pb.stop(save=False)
    return res


def main():
    off = fight(capped=False)
    on = fight(capped=True)
    line = static_line()
    for name, r in (("uncapped", off), ("capped", on)):
        print(f"[oam-cap] {name}: body lines over 10 on {r['body_over']}/"
              f"{r['frames']} frames, worst body line {r['worst_body']}, worst "
              f"any line {r['worst_any']}, loop frames {r['loops']}")
    print(f"[oam-cap] capped: engaged {on['engaged']} frames, longest hide "
          f"{on['max_run']} builds of {on['builds']}, hero hidden {on['hero_hidden']}")
    print(f"[oam-cap] static line: {line['builds']} builds, over 10 as drawn {line['crowded']}, "
          f"engaged {line['engaged']}, no time {line['late']}, "
          f"worst line {line['worst']}, longest hide per crawler {line['max_run']}, "
          f"shown per crawler {line['shown']}")
    fails = []
    # #1575: Duskharrow is not large_boss.c's grid, so the body-row count
    # reads 0; the fight's crowding is judged on any line (14 uncapped).
    if off["worst_any"] <= 10:
        fails.append("CONTROL: the uncapped fight never put more than 10 OBJs "
                     "on a line; the scenario no longer crowds")
    if on["worst_any"] > 10:
        fails.append(f"a capped line held {on['worst_any']} OBJs")
    if on["body_over"]:
        fails.append(f"{on['body_over']} frames had a body line over 10 "
                     f"(worst {on['worst_body']})")
    if on["engaged"] == 0:
        fails.append("the cap never hid an OBJ")
    if on["hero_hidden"]:
        fails.append(f"hero OAM 0..3 hidden on {on['hero_hidden']} frames")
    if on["max_run"] > MAX_STARVE:
        fails.append(f"a slot stayed hidden {on['max_run']} builds in a row "
                     f"(limit {MAX_STARVE}): something starves")
    if line["builds"] < STATIC_BUILDS or line["moved"]:
        fails.append(f"static line: {line['builds']} builds, camera moved on "
                     f"{line['moved']}; the fixture is not static")
    if line["crowded"] < line["builds"] * 0.9:
        fails.append(f"CONTROL: the static line crowded only {line['crowded']} of "
                     f"{line['builds']} builds")
    # #1883: the crawlers bob, so on some builds no real line is over 10. The
    # cap hides something on exactly the builds where one is.
    if line["late"] > line["builds"] * 0.4:
        fails.append(f"static line: {line['late']} of {line['builds']} builds had no time to "
                     f"count the real lines")
    if line["wrong"]:
        fails.append(f"static line: on {line['wrong']} builds the cap hid with every "
                     f"line at 10 or under, or let one go over")
    for name, res in (("the fight", on), ("the static line", line)):
        if res["fit"]:
            fails.append(f"{name}: {res['fit']} of {res['builds']} builds hid a sprite whose "
                         f"lines all had room")
    if line["worst"] > 10:
        fails.append(f"static line: a build left {line['worst']} OBJs on a line")
    if max(line["max_run"]) > STATIC_MAX_RUN:
        fails.append(f"static line: a crawler stayed hidden {max(line['max_run'])} "
                     f"builds in a row (limit {STATIC_MAX_RUN}): the cap's rotation "
                     f"is not sharing")
    if on["loops"] < off["loops"] * (1 - LAG_TOLERANCE):
        fails.append(f"lag: {on['loops']} loop frames capped vs "
                     f"{off['loops']} uncapped")
    for f in fails:
        print("FAIL:", f)
    if fails:
        sys.exit(1)
    print("PASS: test_oam_line_cap")


if __name__ == "__main__":
    main()
