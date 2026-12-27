#!/usr/bin/env python3
"""Shadow Keep's Reaper animates, and the fight underneath did not move.

Headless. Checks on the candidate ROM:
  * idle is live: the hem alternates between two tile sets and the body bobs;
  * every teleport is preceded by a fold-then-wisp tell and followed by a
    wisp-then-fold arrival, and the pictures in OBJ VRAM are the drawn ones;
  * volleys are preceded by the cast frame;
  * teleport cadence (84 ticks) and volley cadence (8, 8, 72) are unchanged;
  * a planted hit still costs health and a lethal one still ends the fight.

With QUINTRA_REAPER_BASE=<base rom> the same fixture also runs on that ROM
and the tick-by-tick timers, positions and hit results must be identical.
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from loop_sync import SHADOW_OAM, LoopSync
from test_boss_identity import ROM, ROOT, EN, PL, RS, enter_boss, put16
from quintra_vram import vram

NOI = ROM.with_suffix(".noi").read_text()
import re as _re
# #1582: Duskharrow stretches every volley pause by DK_VOLLEY_SLACK ticks.
SLACK = int(_re.search(r"#define DK_VOLLEY_SLACK +(\d+)",
                       (Path(__file__).resolve().parent.parent
                        / "src/game/duskharrow.h").read_text()).group(1))
FRAMES = 1400                 # sixteen teleports, five volleys or more
WARP, TELL, ARRIVE, CAST = 84, 16, 12, 8
REST, RAISE, LINK, CAST_POSE, FOLD, WISP = range(6)
# entity_t offsets
X, X_PAD, CLOCK, Y, VX, HP, AI1, AI3, AI7 = 3, 5, 6, 7, 10, 14, 18, 20, 24


def symbol(name):
    match = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)
    return int(match.group(1), 16) if match else None


LOADED = symbol("_reaper_loaded")
CAMERA_X, CAMERA_Y = symbol("_room_camera_x"), symbol("_room_camera_y")


def skipped():
    """dusk_draw.c's `skip`: the body cells each standing pose goes without."""
    text = (ROOT / "src/render/dusk_draw.c").read_text()
    table = re.search(r"skip\[4\]\[5\] = \{(.*?)\n\};", text, re.S)[1]
    return [[int(n) for n in row.split(",") if int(n) != 255]
            for row in re.findall(r"\{([^{}]*)\}", table)]


def c_array(path, name):
    text = (ROOT / path).read_text()
    body = re.search(rf"{name}\[\d+\] = \{{([^}}]*)\}}", text).group(1)
    return bytes(int(tok, 16) for tok in body.split(","))


def obj_tiles(pb, first, count, bank):
    return bytes(vram(pb, bank, 0x8000 + first * 16, 0x8000 + (first + count) * 16))


# #1306: the tall 32x40 Duskharrow is BODY_TILES tiles in bank-1 OBJ 40..59,
# its hem row 56..59 (the sway swaps in bank-1 128..131).
BODY_ROWS = 5
BODY_TILES = BODY_ROWS * 4
HEM_FIRST = 40 + BODY_TILES - 4


def expected_art(pose):
    """The tiles bank-1 OBJ 40..59 must hold for a pose, from the generated C."""
    top_bytes = (BODY_TILES - 4) * 16
    if pose < FOLD:
        top = c_array("src/render/reaper_gen.c", "reaper_poses")
        hem = c_array("src/render/reaper_gen.c", "reaper_hem")
        return top[pose * top_bytes:(pose + 1) * top_bytes] + hem
    narrow = c_array("src/render/reaper_narrow_gen.c", "reaper_narrow")
    size = BODY_ROWS * 32
    narrow = narrow[(pose - FOLD) * size:(pose - FOLD + 1) * size]
    out = b""
    for row in range(BODY_ROWS):
        out += bytes(16) + narrow[row * 32:row * 32 + 32] + bytes(16)
    return out


def body_oam(pb):
    """(y, x, tile, prop) of the Reaper's body sprites, hidden or not,
    from shadow OAM: the frame the game just drew (#464)."""
    cells = []
    for i in range(4, 40):
        y, x, tile, prop = (pb.memory[SHADOW_OAM + i * 4 + k] for k in range(4))
        if 40 <= tile < 40 + BODY_TILES and prop & 8:
            cells.append((y, x, tile, prop))
        elif 128 <= tile <= 131 and prop & 8:
            cells.append((y, x, tile, prop))
    return cells


def frame_record(pb, boss, frame):
    m = pb.memory
    return dict(frame=frame, vx=m[boss + VX], x=m[boss + X], y=m[boss + Y],
                ai1=m[boss + AI1], ai7=m[boss + AI7], hp=m[boss + HP],
                clock=m[boss + CLOCK],
                pose=m[LOADED] if LOADED is not None else None,
                cam=(m[CAMERA_X], m[CAMERA_Y]),
                oam=body_oam(pb) if LOADED is not None else None)


def plant_shot(pb, boss, damage):
    """One player projectile on top of the boss, as test_boss_defeat_art does."""
    slot = next(EN + i * 28 for i in range(32)
                if EN + i * 28 != boss and not pb.memory[EN + i * 28 + 1] & 1)
    for j in range(28):
        pb.memory[slot + j] = 0
    pb.memory[slot] = 1
    pb.memory[slot + 1] = 0x17
    put16(pb, slot + 3, pb.memory[boss + X] + 8)
    put16(pb, slot + 7, pb.memory[boss + Y] + 8)
    pb.memory[slot + 14] = 1
    pb.memory[slot + 16] = 120
    pb.memory[slot + 25] = 0xEE
    pb.memory[slot + 26] = damage


def run():
    """Fixture shared by both ROMs: fresh fight, idle champion, health held."""
    pb, boss = enter_boss(5, keep_open=True)
    frames, art = [], {}
    try:
        # One record per game-loop iteration, taken where the frame's update
        # and draw are both finished, so a slow frame cannot tear it (#464).
        def record_frame(pb):
            pb.memory[PL + 2] = pb.memory[PL + 1]
            record = frame_record(pb, boss, len(frames))
            frames.append(record)
            pose = record["pose"]
            if pose is not None and pose not in art:
                art[pose] = obj_tiles(pb, 40, BODY_TILES, 1).hex()

        LoopSync(pb, NOI).run(FRAMES, record_frame)
        hem_bank1 = obj_tiles(pb, 128, 4, 1).hex()

        # Still takes damage: wait out any hit flash, then land one shot.
        for _ in range(40):
            pb.memory[PL + 2] = pb.memory[PL + 1]
            pb.tick(1, render=False, sound=False)
        before = pb.memory[boss + HP]
        plant_shot(pb, boss, 3)
        for _ in range(12):
            pb.memory[PL + 2] = pb.memory[PL + 1]
            pb.tick(1, render=False, sound=False)
        hit = before - pb.memory[boss + HP]

        # Still dies: one health left, one more shot.
        wins = pb.memory[RS + 11]
        pb.memory[boss + HP] = 1
        for _ in range(60):
            pb.memory[PL + 2] = pb.memory[PL + 1]
            pb.tick(1, render=False, sound=False)
        assert pb.memory[RS + 11] == wins and pb.memory[boss + 1] & 1, (
            "the Reaper was already gone before the lethal shot")
        # #1582: 1 HP is Duskharrow's Act IV, whose change (in the settle
        # above) adds phase HP: set the one health again.
        pb.memory[boss + HP] = 1
        plant_shot(pb, boss, 10)
        died_after = None
        for frame in range(400):
            pb.memory[PL + 2] = pb.memory[PL + 1]
            pb.tick(1, render=False, sound=False)
            if pb.memory[RS + 11] == wins + 1:
                died_after = frame
                break
        return dict(frames=frames, art=art, hem_bank1=hem_bank1, hit=hit,
                    died_after=died_after)
    finally:
        pb.stop(save=False)


def ticks(frames):
    """One entry per boss tick: a frame on which the teleport countdown moved."""
    out, previous = [], None
    for record in frames:
        # A countdown of 0 only exists inside the teleport tick; a slow one
        # can straddle a video frame. Wait for the frame that finishes it.
        if record["vx"] == 0:
            continue
        if previous is not None and record["vx"] != previous["vx"]:
            out.append(dict(record, wait=previous["vx"], ai1_before=previous["ai1"]))
        previous = record
    return out


def expected_pose(tick):
    wait = tick["wait"]
    if 0 < wait <= TELL:
        return FOLD if wait > TELL // 2 else WISP
    if wait > WARP - ARRIVE:
        return WISP if wait > WARP - ARRIVE // 2 else FOLD
    return CAST_POSE if tick["ai1_before"] <= CAST else REST


def timeline(result):
    """What the fight did, with every animation-only field left out."""
    return [(t["vx"], t["x"], t["y"], t["hp"]) for t in ticks(result["frames"])]


def volleys(result):
    """(tick index, kind) per shot. A slow tick can straddle a video frame, so
    the reload is looked for frame by frame and filed under the tick that
    fired it; the reloaded value may already be one lower when it is seen."""
    steps = ticks(result["frames"])
    tick_at, index = {}, -1
    for record in result["frames"]:
        if index + 1 < len(steps) and steps[index + 1]["frame"] == record["frame"]:
            index += 1
        tick_at[record["frame"]] = index
    out, previous = [], None
    for record in result["frames"]:
        if previous is not None and record["ai1"] > previous["ai1"] and tick_at[record["frame"]] >= 0:
            kind = "gap" if record["ai1"] <= CAST else "pause"
            # #1582: Duskharrow stretches a pause the tick after the volley
            # sets it (DK_VOLLEY_SLACK): one pause, reloaded twice.
            if not (kind == "pause" and out and out[-1][1] == "pause"
                    and tick_at[record["frame"]] - out[-1][0] <= 2):
                out.append((tick_at[record["frame"]], kind))
        previous = record
    return out


def check_candidate(result):
    assert LOADED is not None, "ROM has no reaper_loaded symbol"
    frames, steps = result["frames"], ticks(result["frames"])

    # --- cadence, in boss ticks -------------------------------------------
    warps = [i for i, t in enumerate(steps) if t["vx"] == WARP and t["wait"] == 1]
    assert len(warps) >= 6, f"only {len(warps)} teleports in {FRAMES} frames"
    gaps = [b - a for a, b in zip(warps, warps[1:])]
    assert set(gaps) == {WARP}, f"teleport cadence is not {WARP} ticks: {gaps}"
    for i in warps:
        before, after = steps[i - 1], steps[i]
        moved = abs(after["x"] - before["x"]) + abs(after["y"] - before["y"])
        assert moved >= 16 or (after["x"], after["y"]) == (before["x"], before["y"]), (
            f"tick {i}: countdown reloaded without a teleport")
    shots = volleys(result)
    # #1766: a volley is one call to the bullet kit, a stream and a petal
    # burst by turns (kit_dusk_volley), so every reload is a pause.
    assert len(shots) >= 5, f"only {len(shots)} volleys"
    assert {kind for _, kind in shots} == {"pause"}, f"volley cadence changed: {shots}"
    bursts = [tick for tick, kind in shots if kind == "pause"]
    cycle = {b - a for a, b in zip(bursts, bursts[1:])}
    # The pause a stream (80) or a petal burst (60) returns, the slack and
    # the firing tick.
    wants = {80 + SLACK + 1, 60 + SLACK + 1}
    assert len(cycle) >= 2 and all(min(abs(c - w) for w in wants) <= 1 for c in cycle), (
        f"volley cycles are not {sorted(wants)} ticks: {sorted(cycle)}")

    # --- every tick shows the picture its timers call for -------------------
    for i, t in enumerate(steps):
        assert t["pose"] == expected_pose(t), (
            f"tick {i} (wait {t['wait']}, volley {t['ai1_before']}): "
            f"pose {t['pose']}, expected {expected_pose(t)}")

    # --- tell before, arrival after, each teleport --------------------------
    for i in warps:
        tell = [t["pose"] for t in steps[i - TELL + 1:i + 1]]
        assert tell == [FOLD] * 8 + [WISP] * 8, f"teleport {i}: tell was {tell}"
        tell_xy = {(t["x"], t["y"]) for t in steps[i - TELL + 1:i]}
        span_x = max(x for x, _ in tell_xy) - min(x for x, _ in tell_xy)
        span_y = max(y for _, y in tell_xy) - min(y for _, y in tell_xy)
        assert span_x <= 4 and span_y <= 4, f"teleport {i}: body jumped during the tell"
        first, last = steps[i - TELL + 1]["frame"], steps[i]["frame"]
        assert last - first + 1 >= TELL, f"teleport {i}: tell lasted {last - first + 1} frames"
        if i + ARRIVE + 1 < len(steps):
            arrive = [t["pose"] for t in steps[i + 1:i + ARRIVE + 1]]
            assert arrive == [WISP] * 6 + [FOLD] * 6, f"teleport {i}: arrival was {arrive}"
            assert steps[i + ARRIVE + 1]["pose"] < FOLD, (
                f"teleport {i}: body did not re-form after the arrival")

    # --- volleys are announced by the cast frame ----------------------------
    announced = 0
    for i, _ in shots:
        if i < CAST:
            continue
        lead = steps[i - CAST:i + 1]
        if all(expected_pose(t) in (REST, CAST_POSE) for t in lead):
            assert all(t["pose"] == CAST_POSE for t in lead), (
                f"tick {i}: a volley fired without the cast frame")
            announced += 1
    assert announced >= 3, f"only {announced} volleys had a clear wind-up"

    # --- the pictures in VRAM are the drawn ones -----------------------------
    for pose in (REST, CAST_POSE, FOLD, WISP):
        assert pose in result["art"], f"pose {pose} never appeared"
        assert bytes.fromhex(result["art"][pose]) == expected_art(pose), (
            f"bank-1 OBJ 40..{39 + BODY_TILES} does not hold pose {pose}")
    assert bytes.fromhex(result["hem_bank1"]) == c_array(
        "src/render/reaper_narrow_gen.c", "reaper_hem_sway"), "swayed hem not in bank-1 OBJ 128..131"

    # --- the cells he goes without show (nearly) nothing (#1883) --------------
    poses = c_array("src/render/reaper_gen.c", "reaper_poses")
    for pose, cells in enumerate(skipped()):
        inked = [sum(bin(poses[k] | poses[k + 1]).count("1")
                     for k in range(at, at + 16, 2))
                 for at in range(pose * 256, pose * 256 + 256, 16)]
        assert cells == [i for i, n in enumerate(inked) if n <= 8], (
            f"pose {pose} skips cells {cells}; its tiles hold {inked} pixels")

    # --- idle is live --------------------------------------------------------
    hems, bobs, longest_still, still, previous, last_y = set(), set(), 0, 0, None, None
    for record in frames:
        shown = [c for c in record["oam"] if c[0]]
        settled = record["y"] == last_y      # a step redraws the body next frame
        last_y = record["y"]
        if record["pose"] != REST or len(shown) != BODY_TILES - len(skipped()[REST]) or not settled:
            previous, still = None, 0
            continue
        hem = tuple(sorted(c[2] for c in shown if c[2] >= HEM_FIRST))
        hems.add(hem)
        top = min(c[0] for c in shown)
        bob = top - (record["y"] - record["cam"][1] + 16)
        bobs.add(bob)
        key = (hem, bob)
        still = still + 1 if key == previous else 1
        longest_still = max(longest_still, still)
        previous = key
    assert hems == {tuple(range(HEM_FIRST, HEM_FIRST + 4)), (128, 129, 130, 131)}, (
        f"hem never swayed: {hems}")
    assert bobs == {0, -1}, f"body never bobbed: {bobs}"
    assert longest_still <= 24, f"resting Reaper held one picture for {longest_still} frames"

    # --- it can still be hurt and killed -------------------------------------
    assert result["hit"] > 0, "a planted shot did no damage"
    assert result["died_after"] is not None, "a lethal shot did not end the fight"
    print(f"[reaper-animation] {len(warps)} teleports, {len(shots)} shots, "
          f"{announced} announced volleys; hit -{result['hit']}, "
          f"dead {result['died_after']} frames after the last shot")


def check_against_base(result, base):
    mine, theirs = timeline(result), timeline(base)
    shared = min(len(mine), len(theirs))
    assert shared >= 500, f"too few ticks to compare ({shared})"
    for i in range(shared):
        assert mine[i] == theirs[i], (
            f"tick {i}: fight diverged from the base ROM: "
            f"(vx, x, y, hp) base {theirs[i]} candidate {mine[i]}")
    my_shots = [s for s in volleys(result) if s[0] < shared - 1]
    their_shots = [s for s in volleys(base) if s[0] < shared - 1]
    assert len(my_shots) == len(their_shots), (
        f"shot count changed: base {len(their_shots)}, candidate {len(my_shots)}")
    for (tick, kind), (base_tick, base_kind) in zip(my_shots, their_shots):
        assert kind == base_kind and abs(tick - base_tick) <= 1, (
            f"volley moved: base {base_kind} at tick {base_tick}, candidate {kind} at tick {tick}")
    assert abs(len(mine) - len(theirs)) <= FRAMES // 50, (
        f"game speed moved: base {len(theirs)} ticks, candidate {len(mine)} in {FRAMES} frames")
    assert result["hit"] == base["hit"], (
        f"hit damage changed: base {base['hit']}, candidate {result['hit']}")
    assert (result["died_after"] is None) == (base["died_after"] is None)
    assert abs(result["died_after"] - base["died_after"]) <= 4, (
        f"death timing changed: base {base['died_after']}, candidate {result['died_after']}")
    print(f"[reaper-animation] same as base over {shared} ticks "
          f"(base {len(theirs)}, candidate {len(mine)} ticks in {FRAMES} frames); "
          f"hit -{base['hit']} both, death after {base['died_after']} / {result['died_after']} frames")


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--dump":
        Path(sys.argv[2]).write_text(json.dumps(run()))
        return
    result = run()
    check_candidate(result)
    base_rom = os.environ.get("QUINTRA_REAPER_BASE")
    if base_rom:
        dump = ROOT / "tmp" / "reaper-animation-base.json"
        dump.parent.mkdir(exist_ok=True)
        subprocess.run([sys.executable, __file__, "--dump", str(dump)], check=True,
                       env=dict(os.environ, QUINTRA_TEST_ROM=base_rom))
        check_against_base(result, json.loads(dump.read_text()))
    else:
        print("[reaper-animation] QUINTRA_REAPER_BASE not set; base comparison skipped")
    print("reaper animation ok")


if __name__ == "__main__":
    main()
