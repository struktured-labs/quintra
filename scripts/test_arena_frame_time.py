#!/usr/bin/env python3
"""#1075: the stage-4 Colossus arena's loop pass, in frames, does not regress.

Since #1505 the stage-4 Colossus is the Frost Wyrm (pins re-measured on it,
see HEROES); from KILL_PASS its head is held open so every hero's 1-HP kill
lands.

The arena loop takes more than one frame a pass, so #1050's line cap is
skipped there (test_oam_post_defeat carves those passes out). This pins
how long a pass takes, so a change that slows the arena fails here.

Inputs are keyed to loop passes, not frames (quintra_pass_input), and the
hero's i-frames are held per pass. A faster or slower ROM therefore plays
exactly the same game, pass for pass, and frames per pass is a pure cost
measure. Phases, from test_boss_identity.enter_boss(3):

  fight  FIGHT_PASSES passes with the Colossus up;
  post   at pass KILL_PASS the Colossus drops to 1 HP, so the next hit
         kills it; POST_PASSES passes after it falls.

Measured on main 183768f4: fight 1.71, post 1.21 frames a pass. #1075's
cuts (boss shots past column 19 stay in the SM83 edge scan, the wide-floor
tile lookup without a far call, the spiral row pointer) give 1.44 / 1.18.
#1158's every-build line cap takes main to 1.48 / 1.20; the SM83 spiral
step and room_tick's hostile sweep in bank 38 (#1159) give 1.35 / 1.18,
and room_tile_at_px in SM83 1.32 / 1.16. #1075 closed there: the rest is a
long tail of already-tuned code. Those numbers are Wolfkin's, the hero the
default class-select cursor picks.

#1166 measures every hero: class select's cursor is set to the hero at the
confirming A, which adds no frames, so each run starts on the same clock.
Its exact cuts (#1199, #1200, #1203, #1208, #1209) leave Wolfkin at 1.29 /
1.15 and the others at 1.04-1.08 / 1.08-1.09. The second round (spiral
shots placed only when their age moves them, the player shot's move and
inert-tile test, the step check's shared cells, the blade's inert probes,
the Colossus box without a far call, and the Law Lock maze no longer solved
by an A press after the kill) takes them to 1.20 / 1.03 and 1.01-1.03 /
1.00-1.01, every loop pass state-identical to main.

#1257 measures each hero at start phases 0/2/3/4 (PHASES, 20 runs on a
pool of QUINTRA_ARENA_JOBS, default 4) and pins the worst: one phase was
luck, and a PR with no per-pass cost could flip it. Lower a hero's pins as
cuts land, from the worst phase the test prints. When a fight pass fits one frame, tighten test_oam_post_defeat's
carve-out.

    PYTHONPATH=scripts/quintra_sitecustomize \\
        uv run --with "pyboy==2.7.0" --with pillow python scripts/test_arena_frame_time.py
"""
import os
import sys
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_boss_identity as tbi  # noqa: E402
from test_boss_identity import ROM, PL, addr  # noqa: E402
from quintra_pass_input import PassInput, default_keys, J_LEFT, J_RIGHT, J_UP, J_A  # noqa: E402

LBI = addr("_large_boss_index")
# #1505: the stage-4 Colossus is the Frost Wyrm, whose head is shut but for
# its punish windows; from KILL_PASS on it is held open so the 1-HP kill
# lands for every hero (the fight phase is measured as played).
WY_OPEN = addr("_wy_open")
WY_TX = addr("_wy_tx")
CURSOR = addr("_class_select_cursor")
FIGHT_PASSES = 600
KILL_PASS = 700
POST_PASSES = 300
# #1257: each pin is checked at several start phases, idle frames between
# reaching the arena and the run. Inputs are keyed to passes, but where a
# pass ends against VBlank is not, so one phase is luck: on main f96ab60f the
# same ROM read Wolfkin post 1.153 / 1.153 / 1.180 / 1.200 at 0-3 idle
# frames, and a PR that added one far call at room entry (no per-pass cost)
# moved phase 0 from 1.15 to 1.18. One idle frame changes nothing (the first
# tick is absorbed), so the phases are 0, 2, 3 and 4. Further out the fight
# itself changes (Vespine at 6 kills on pass 1086, not 769), which is no
# longer the same run. A pin holds the worst of these phases.
PHASES = (0, 2, 3, 4)
JOBS = int(os.environ.get("QUINTRA_ARENA_JOBS", "4"))
# Per hero (#1166), (fight max, post max) in frames a pass: the WORST of
# PHASES (#1257), rounded up to two decimals, plus 0.01.
# Measured (fight / post) on main 5e13b1f0: Wolfkin 1.292 / 1.153, Sauran
# 1.078 / 1.087, Corvin 1.082 / 1.090, Picsean 1.042 / 1.093, Vespine
# 1.070 / 1.080, at phase 0 only. #1166's second round of exact cuts (#1252)
# took phase 0 to Wolfkin 1.203 / 1.030, Sauran 1.028 / 0.997, Corvin
# 1.013 / 1.007, Picsean 1.018 / 1.007, Vespine 1.022 / 0.997. Worst of
# phases 0/2/3/4 on main 016238a0: Wolfkin 1.207 / 1.070 (post 1.030,
# 1.050, 1.070, 1.070), Sauran 1.030 / 0.997, Corvin 1.020 / 1.007,
# Picsean 1.018 / 1.007, Vespine 1.027 / 0.997. Only Wolfkin's post pin
# moves (1.04 -> 1.08): phase 0 was its luckiest.
# #1166 round 3, exact cuts (oam_cap_restore, the boss bar, the pickup slot
# scan, the roulette bezel and projectile_spawn_player), worst of phases on
# main 804a530f -> this tree: Wolfkin 1.218 -> 1.192 / 1.060 -> 1.060,
# Sauran 1.040 -> 1.027 / 0.997, Corvin 1.027 -> 1.012 / 1.007, Picsean
# 1.030 -> 1.010 / 1.007, Vespine 1.032 -> 1.013 / 0.997.
# Wolfkin fight 1.22 -> 1.24 (#1110), by the rule above on #1110's own worst
# phase: 1.228 / 1.213 / 1.205 / 1.220 (main 420803a3 reads 1.217 / 1.208 /
# 1.218 / 1.215, already 1.23 by the rule). The per-stage terrain adds no work
# to an arena pass: none of its code runs in the arena loop. An earlier room's
# tile writes land one frame later, which starts the arena two passes later.
# From the same game state (one run on each ROM reached identical entities and
# player at the same countdown) the fight costs 1.207 on #1110 and 1.208 on
# main.
# The long stab as one collider (#1166 round 3): one update places the
# blade, one sweep tests its covering box, one pass of tile probes; worst
# of phases Wolfkin 1.192 -> 1.123 / 1.060 -> 1.033, others unchanged.
# #1166 round 4, exact cuts (a stab segment skips a body its swing already
# hit; the hero's step check probes tile cells): worst of phases Wolfkin
# 1.127 -> 1.113 / 1.037 -> 1.033, Corvin 1.015 -> 1.012, Vespine 1.015 ->
# 1.013, Sauran and Picsean unchanged.
# #1505: the stage-4 Colossus is now the Frost Wyrm, a different fight in
# the same arena, so the pins are re-measured on it (worst of PHASES, by the
# rule above). Spider -> Wyrm, fight / post: Wolfkin 1.113 -> 1.318 / 1.033,
# Sauran 1.027 -> 1.067 / 1.003, Corvin 1.012 -> 1.072 / 1.007, Picsean
# 1.010 -> 1.073 / 1.007, Vespine 1.013 -> 1.208 / 0.997 -> 1.020. The
# wyrm's own tick is ~4% of a frame (profile_calls boss 3; ~6% before its
# per-frame `core - entities` division and `% 3` went); the rest of the
# jump is the hero's blade and shots meeting an 80x48 armoured body far
# more often than the blinking Spider's core (Wolfkin, Vespine most).
# The #1505 balance pass (icicle rows, a busier fight) took Sauran's worst
# 1.067 -> 1.082 (phase 4) on main f36e72857; Wolfkin 1.220, Corvin 1.062,
# Picsean 1.067, Vespine 1.183 stay under their pins.
# #1766's ice curtains, up to 14 bullets at once: worst of phases Wolfkin 1.257 ->
# 1.307, Sauran 1.057 -> 1.088, Corvin 1.058 -> 1.100, Picsean 1.035 -> 1.083,
# Vespine 1.118 -> 1.147 (main a49635a3d -> on 6bc1ffb2f). Only Corvin's pin moves,
# 1.09 -> 1.11 by the rule above.
# Exact cuts (the hero's step and position checks ask the walk table first, the
# wyrm's hit test and its body redraw), worst of phases on main ad668a84a ->
# this tree: Wolfkin 1.307 -> 1.248, Sauran 1.088 -> 1.053, Corvin 1.093 ->
# 1.053, Picsean 1.078 -> 1.045, Vespine 1.143 -> 1.117. The pins stay: the
# room is for the next change to this fight.
HEROES = [
    ("Wolfkin", 1.33, 1.05),
    ("Sauran", 1.09, 1.01),
    ("Corvin", 1.11, 1.02),
    ("Picsean", 1.09, 1.02),
    ("Vespine", 1.22, 1.03),
]


def enter_as(cid):
    """enter_boss(3) with class-select's cursor on cid at the confirming A.
    Setting the cursor adds no frames, so every hero's run starts on the
    same clock (and seed) as the default Wolfkin run."""
    real = tbi.PyBoy

    class Picker(real):
        armed = True

        def button(self, b, *a, **k):
            if b == "a" and Picker.armed:
                Picker.armed = False
                self.memory[CURSOR] = cid
            return super().button(b, *a, **k)

    tbi.PyBoy = Picker
    try:
        return tbi.enter_boss(3, keep_open=True)
    finally:
        tbi.PyBoy = real


def measure(cid, phase=0):
    """(fight, post, down) frames a pass for hero cid, after `phase` idle
    frames in the arena before the run, or a failure string."""
    pb, boss = enter_as(cid)
    for _ in range(phase):
        pb.tick()
    mem = pb.memory
    if mem[PL] != cid:
        pb.stop(save=False)
        return f"class select gave class {mem[PL]}, not {cid}"
    st = {"frame": 0, "frame_at": {}, "down": None}

    def on_pass(n):
        mem[PL + 15] = 60                      # i-frames, per pass
        if st["down"] is None and n > KILL_PASS and mem[LBI] == 255:
            st["down"] = n
        # The square walk may reach the north door, open since the kill: the
        # next room's passes are not the arena's (#1904).
        if st["down"] is not None and mem[PL + 11] < 8 and not mem[PL + 12]:
            mem[PL + 11] = 8
        if n >= KILL_PASS and mem[LBI] != 255 and mem[boss + 14] > 1:
            mem[boss + 14] = 1                 # the next hit kills it
        if n >= KILL_PASS and mem[LBI] != 255:
            mem[WY_OPEN] = 60                  # the wyrm's head held open
        st["frame_at"][n] = st["frame"]

    def keys(n):
        # Holding the head open freezes its position. A square walk can
        # now miss forever. Aim only during the unmeasured kill setup.
        if n < KILL_PASS or mem[LBI] == 255:
            return default_keys(n)
        dx = mem[PL + 9] - (mem[WY_TX] * 8 + 32)
        if abs(dx) > 3:
            return J_LEFT if dx > 0 else J_RIGHT
        return J_UP | J_A

    drive = PassInput(pb, ROM, on_pass, keys)
    limit = (KILL_PASS + 900 + POST_PASSES) * 4
    while st["frame"] < limit:
        if st["down"] is not None and drive.n > st["down"] + POST_PASSES:
            break
        pb.tick()
        st["frame"] += 1
    pb.stop(save=False)

    fa = st["frame_at"]
    if st["down"] is None or drive.n <= st["down"] + POST_PASSES:
        return (f"the 1-HP Colossus did not fall and leave {POST_PASSES} passes "
                f"(down at pass {st['down']}, {drive.n} passes)")
    fight = (fa[FIGHT_PASSES] - fa[0]) / FIGHT_PASSES
    post = (fa[st["down"] + POST_PASSES] - fa[st["down"]]) / POST_PASSES
    return fight, post, st["down"]


def _measure_job(job):
    cid, phase = job
    return cid, phase, measure(cid, phase)


def main():
    jobs = [(cid, phase) for cid in range(len(HEROES)) for phase in PHASES]
    # One PyBoy per job, JOBS at a time (each ~150 MB).
    with ProcessPoolExecutor(max_workers=JOBS) as pool:
        results = list(pool.map(_measure_job, jobs))
    fails = []
    for cid, (name, fight_max, post_max) in enumerate(HEROES):
        runs = [(phase, r) for c, phase, r in results if c == cid]
        bad = [f"{name} phase {phase}: {r}" for phase, r in runs if isinstance(r, str)]
        if bad:
            fails += bad
            continue
        for phase, (fight, post, down) in runs:
            print(f"[arena-frame-time] {name} phase {phase}: fight {fight:.3f}, "
                  f"post {post:.3f} (fall at pass {down})")
        fight, f_phase = max((r[0], phase) for phase, r in runs)
        post, p_phase = max((r[1], phase) for phase, r in runs)
        print(f"[arena-frame-time] {name}: worst fight {fight:.3f} frames a pass "
              f"(phase {f_phase}, {FIGHT_PASSES} passes, max {fight_max}), worst post "
              f"{post:.3f} (phase {p_phase}, {POST_PASSES} passes after the fall, "
              f"max {post_max})")
        if fight > fight_max:
            fails.append(f"{name}: fight passes take {fight:.3f} frames at phase "
                         f"{f_phase} (max {fight_max})")
        if post > post_max:
            fails.append(f"{name}: post-defeat passes take {post:.3f} frames at phase "
                         f"{p_phase} (max {post_max})")
    for f in fails:
        print("FAIL:", f)
    if fails:
        sys.exit(1)
    print(f"PASS: test_arena_frame_time ({len(HEROES)} heroes x phases {PHASES})")


if __name__ == "__main__":
    main()
