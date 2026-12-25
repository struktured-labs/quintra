#!/usr/bin/env python3
"""Headless contracts for the hidden Hexa Dragmar colossus."""
import io
import re
from pathlib import Path

from pyboy import PyBoy
from quintra_sram import META_BANK, sram_byte, sram_read, sram_u16

from test_boss_identity import EN, PL, RS, enter_boss

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom/working/quintra.gbc"
NOI = ROM.with_suffix(".noi").read_text()
ART = Path("/opt/cursor/artifacts")
SCREEN_ROOM = 5
SCREEN_VICTORY = 12
ENTITY = 28
BOSSES_TO_WIN = 9
RUN_REAPER = 1 << 2
RUN_HEXA = 1 << 4
COMPANION_DISCOVERED = 0x80
IDLE, TELEGRAPH, ACTIVE, RECOVERY = 0, 1, 2, 3
ENT_FX = 4
WOLF = (36, 36)   # the Wolfkin head's centre (HEXA31_LIMB_X/Y, limb 0)


def _pose_xy():
    """Every cell any head's pose rewrites (render/hexa_sanctum_art.c)."""
    art = (ROOT / "src/render/hexa_sanctum_art.c").read_text()
    body = re.search(r"\bhexa31_pose_cells\[\d+\] = \{([^}]*)\}", art).group(1)
    cells = [int(v, 0) for v in body.replace("\n", " ").split(",") if v.strip()]
    return {(cells[i], cells[i + 1]) for i in range(0, len(cells), 4)}


POSE_XY = _pose_xy()


def addr(name):
    match = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)
    if not match:
        raise RuntimeError(name)
    return int(match.group(1), 16)


SCREEN = addr("_loop_current_screen")
BEAT = addr("_victory_ending_beat")
ENDING_FRAME = addr("_reach_queue") + 266  # scratch, spawn_reach.h
CLOCK = addr("_entity_anim_counter")
HEXA_ON = addr("_hexa_boss_active")
HEXA_CORE = addr("_hexa_core_entity")
SPOT = addr("_hexa_spotlight_limb")
SPOT_T = addr("_hexa_spotlight_timer")
PHASE = addr("_hexa_phase")
LIMB_STATE = addr("_hexa_limb_state")
LIMB_TIMER = addr("_hexa_limb_timer")
CH1 = addr("_hexa_audio_ch1_claims")
CH4 = addr("_hexa_audio_ch4_claims")
WORLD_W = addr("_room_world_width")
WORLD_H = addr("_room_world_height")
CAM_X = addr("_room_camera_x")
CAM_Y = addr("_room_camera_y")
# #1300 step 4: the fight rules (enemy_hexa.c, hexa_boss.h).
HEART = addr("_hexa_heart_open")
OWED = addr("_hexa_brood_owed")
UNSPAWNED = addr("_hexa_brood_unspawned")
BROOD_SLOT = addr("_hexa_brood_slot")
FIGHT_MAX = addr("_hexa_fight_max")
_HB = (ROOT / "src/game/hexa_boss.h").read_text()
_EH = (ROOT / "src/game/enemy_hexa.c").read_text()


def _define(name):
    return int(re.search(rf"#define {name}\s+(\d+)", _HB).group(1))


def _table(name):
    body = re.search(rf"\b{name}\[5\] = \{{([^}}]*)\}}", _EH).group(1)
    return [v.strip() for v in body.split(",")]


QUOTA = [_define(f"HEXA_QUOTA_{i}") for i in range(3)]
UNIT = _define("HEXA_BROOD_UNIT")
HEART_HP = _define("HEXA_HEART_HP")
CAP = _define("HEXA_BROOD_CAP")
_ENH = (ROOT / "src/generated/enemies.h").read_text()
BROOD_EID = [int(re.search(rf"#define {n}\s+(\d+)", _ENH).group(1))
             for n in _table("hexa_brood_eid")]
_STATUS = re.search(r"enum \{(.*?)\}", (ROOT / "src/game/status.h").read_text(), re.S).group(1)
QSTATUS_MUTE = [n.split("=")[0].strip() for n in _STATUS.split(",")].index("QSTATUS_MUTE")
STATUS_KIND = addr("_enemy_status_kind")
STATUS_TICKS = addr("_enemy_status_ticks")
BROOD_XY = list(zip(map(int, _table("hexa_brood_x")), map(int, _table("hexa_brood_y"))))


def press(pb, button, held=4, released=6):
    pb.button_press(button)
    pb.tick(held)
    pb.button_release(button)
    pb.tick(released)


def boot_room():
    pb = PyBoy(str(ROM), window="null", cgb=True)
    pb.tick(240)
    press(pb, "start")
    pb.tick(20)
    press(pb, "a")
    for _ in range(180):
        pb.tick()
        if pb.memory[SCREEN] == SCREEN_ROOM:
            pb.tick(20)
            return pb
    raise AssertionError("boot did not reach a room")


def read_wins(pb):
    wins = sram_u16(pb, META_BANK, 0xA007)
    flags = sram_byte(pb, META_BANK, 0xA00B)
    return wins, flags


def offer_victory(pb, reaper=False, companion=False, bosses=9):
    pb.memory[RS + 10] = 1
    pb.memory[RS + 11] = bosses
    pb.memory[RS + 12] = 1
    if reaper:
        pb.memory[RS + 27] = pb.memory[RS + 27] | RUN_REAPER
    if companion:
        pb.memory[RS + 51] = pb.memory[RS + 51] | COMPANION_DISCOVERED
    # A seeded foyer can still be playing its stage-entry card when this
    # fixture pokes the victory flags; 40 ticks was too short.
    for _ in range(180):
        pb.tick()
        if pb.memory[SCREEN] == SCREEN_VICTORY:
            pb.tick(12)
            return
    raise AssertionError(
        f"victory screen did not open (screen={pb.memory[SCREEN]})"
    )


def stale_attr(value, ending):
    if not ending:
        return value != 0
    return bool(value & 0x08) or (value & 0x07) > 5


def assert_clean_victory_attrs(pb, label, ending=False):
    """Every visible cell must use bank-0 glyphs and the victory palette.

    While the animated ending (#326) plays it owns the attribute map (sky,
    hills and ground palettes 0..5), so there only the VRAM-bank bit and the
    Hexa carapace palettes 6/7 must be gone.

    The Hexa sanctum stamps bank-1 attribute bytes (VRAM bank bit 3 plus the
    carapace palettes 5/6) over most of the arena. Console text rewrites only
    tile ids, so stale attributes painted the old body over the results and
    hid the label glyphs (issue seen on rivalmage after a Hexa kill).
    """
    # victory_enter runs with the LCD off; inspect only the committed screen.
    for _ in range(60):
        if pb.memory[0xFF40] & 0x80:
            break
        pb.tick()
    assert pb.memory[0xFF40] & 0x80, f"{label}: LCD never came back on"
    pb.tick(2)
    base = 0x9C00 if pb.memory[0xFF40] & 0x08 else 0x9800
    stale = [
        (x, y, pb.memory[1, base + y * 32 + x])
        for y in range(18) for x in range(20)
        if stale_attr(pb.memory[1, base + y * 32 + x], ending)
    ]
    assert not stale, (
        f"{label}: {len(stale)} stale CGB attribute cells, first {stale[:6]}"
    )


def skip_to_results(pb):
    # The animated ending ignores START for its first 20 frames.
    for _ in range(120):
        if pb.memory[ENDING_FRAME] >= 24:
            break
        pb.tick()
    press(pb, "start")
    # #1277: START skips the ending into the credits roll; START again,
    # after the roll's own guard (it restarts ending_frame), reaches results.
    for _ in range(60):
        if pb.memory[BEAT] == 5 and pb.memory[ENDING_FRAME] >= 24:
            break
        pb.tick()
    assert pb.memory[BEAT] == 5, f"START did not reach the credits ({pb.memory[BEAT]})"
    press(pb, "start")
    for _ in range(30):
        if pb.memory[BEAT] == 3:
            break
        pb.tick()
    assert pb.memory[SCREEN] == SCREEN_VICTORY
    assert pb.memory[BEAT] == 3, f"START did not reach results ({pb.memory[BEAT]})"


def enter_sanctum(pb):
    # #1300 step 4: the 31x31 sanctum is painted under the veil, so wait
    # for the room to be shown (palette_veil 0) as well as Hexa's flag.
    veil = addr("_palette_veil")
    press(pb, "a")
    for _ in range(180):
        pb.tick()
        if (pb.memory[HEXA_ON] == 1 and pb.memory[SCREEN] == SCREEN_ROOM
                and pb.memory[veil] == 0):
            pb.tick(8)
            return
    raise AssertionError(
        f"A did not enter Hexa Dragmar "
        f"(screen={pb.memory[SCREEN]} active={pb.memory[HEXA_ON]} "
        f"puzzles={pb.memory[RS + 27]:02x})"
    )


def hold_safe(pb):
    pb.memory[PL + 2] = pb.memory[PL + 1] or 8
    # Bit 2 of iframes hides the hero. 11, 10, 9 and 8 all have it clear, so
    # the player slots stay measurable through three combat decrements. The
    # old 2 lasted one: a frame that ran two left 0, a real hit landed and the
    # hero blinked (#1703).
    pb.memory[PL + 15] = 11


def limb_states(pb):
    return [pb.memory[LIMB_STATE + i] for i in range(5)]


def limb_timers(pb):
    return [pb.memory[LIMB_TIMER + i] for i in range(5)]


def oam_sprites(pb):
    raw = [pb.memory[0xFE00 + i] for i in range(160)]
    sprites = []
    for i in range(40):
        y, x, tile, prop = raw[i * 4:i * 4 + 4]
        sprites.append((y, x, tile, prop))
    return sprites


def test_unlock_kill():
    pb, boss = enter_boss(8, keep_open=True)
    try:
        pb.memory[RS + 27] = pb.memory[RS + 27] | RUN_REAPER
        pb.memory[RS + 51] = COMPANION_DISCOVERED
        assert pb.memory[RS + 11] == 8
        # A player shot sitting on the Void Lord body.
        slot = None
        for i in range(32):
            base = EN + i * ENTITY
            if not (pb.memory[base + 1] & 1):
                slot = base
                break
        assert slot is not None
        for off in range(ENTITY):
            pb.memory[slot + off] = 0
        pb.memory[slot] = 1
        pb.memory[slot + 1] = 0x13
        pb.memory[slot + 3] = pb.memory[boss + 3]
        pb.memory[slot + 4] = pb.memory[boss + 4]
        pb.memory[slot + 7] = pb.memory[boss + 7]
        pb.memory[slot + 8] = pb.memory[boss + 8]
        pb.memory[slot + 14] = 1
        pb.memory[slot + 16] = 90
        pb.memory[slot + 25] = 0xFF
        pb.memory[slot + 26] = 255
        pb.memory[boss + 14] = 1
        for _ in range(90):
            pb.tick()
            if pb.memory[SCREEN] == SCREEN_VICTORY:
                pb.tick(12)
                break
        assert pb.memory[SCREEN] == SCREEN_VICTORY, "Void Lord kill did not open victory"
        assert pb.memory[RS + 11] == BOSSES_TO_WIN
        assert pb.memory[BEAT] == 0, "canonical epilogue did not start"
        wins, flags = read_wins(pb)
        assert wins == 1, f"canonical win count is {wins}"
        assert flags & 1, f"Void Lord meta flag missing ({flags:#x})"
        assert_clean_victory_attrs(pb, "Void Lord epilogue", ending=True)
        skip_to_results(pb)
        assert_clean_victory_attrs(pb, "Void Lord results")
        enter_sanctum(pb)
        # #1571: the room a real run reaches the sanctum in; qualified_sanctum pins the same.
        assert pb.memory[RS + 1] == SANCTUM_ROOM, f"run room counter {pb.memory[RS + 1]}"
        assert is_boss_room(pb), "a run's sanctum is not a boss room"
        core = EN + pb.memory[HEXA_CORE] * ENTITY
        assert pb.memory[core + 19] == 9, "sanctum boss is not stage 9"
        assert pb.memory[core + 20] & 1, "sanctum boss lost the giant flag"
        assert pb.memory[RS + 27] & RUN_HEXA, "sanctum bit was not set"
        # #1300 step 4: the 31x31-cell sanctum, the camera on the hero.
        assert pb.memory[WORLD_W] == 248 and pb.memory[WORLD_H] == 248
        assert pb.memory[CAM_X] <= 248 - 160 and pb.memory[CAM_Y] <= 248 - 136
        print("[hexa] PASS unlock from a real Void Lord kill, wins stay canonical")
    finally:
        pb.stop(save=False)


def test_descend_without_qualification():
    pb = boot_room()
    try:
        offer_victory(pb)
        assert pb.memory[BEAT] == 0
        skip_to_results(pb)
        press(pb, "a")
        for _ in range(80):
            pb.tick()
            if pb.memory[SCREEN] == SCREEN_ROOM:
                break
        assert pb.memory[HEXA_ON] == 0, "unqualified clear entered Hexa Dragmar"
        assert pb.memory[RS + 17] == 1, "A did not resume endless descent"
        print("[hexa] PASS unqualified results still descend")
    finally:
        pb.stop(save=False)


def _stage_boss_rooms():
    src = (ROOT / "src/game/run_state.c").read_text()
    body = re.search(r"stage_boss_room\[BOSSES_TO_WIN\]\s*=\s*\{([^}]*)\}", src).group(1)
    return [int(v) for v in body.replace("\n", " ").split(",") if v.strip()]


STAGE_BOSS_ROOM = _stage_boss_rooms()
# #1571: a real run reaches the sanctum from the Void Lord's room, so its
# room counter is the last stage's boss room and run_state_is_boss_room()
# holds there (fight_body_share returns early: every hero pays whole hits).
SANCTUM_ROOM = STAGE_BOSS_ROOM[BOSSES_TO_WIN - 1]


def is_boss_room(pb):
    """run_state_is_boss_room() for a dungeon room (run_state.c)."""
    stage = min(pb.memory[RS + 11], BOSSES_TO_WIN - 1)
    return pb.memory[RS + 1] == STAGE_BOSS_ROOM[stage]


def as_run(pb):
    """#1571: put a fixture's sanctum in the room a real run is in."""
    pb.memory[RS + 1] = SANCTUM_ROOM
    return pb


def qualified_sanctum():
    pb = boot_room()
    offer_victory(pb, reaper=True, companion=True)
    skip_to_results(pb)
    enter_sanctum(pb)
    return as_run(pb)


def test_fixture_is_the_runs_room():
    """#1571: the fixture's damage rules are a run's (the sanctum is a boss room)."""
    pb = qualified_sanctum()
    try:
        assert SANCTUM_ROOM == 220, STAGE_BOSS_ROOM
        assert pb.memory[RS + 1] == SANCTUM_ROOM, f"room counter {pb.memory[RS + 1]}"
        assert is_boss_room(pb), "the fixture's sanctum is not a boss room, a run's is"
        print(f"[hexa] PASS the fixture sanctum is the run's room ({SANCTUM_ROOM}, a boss room)")
    finally:
        pb.stop(save=False)


def test_limbs_spotlight_and_shunt():
    pb = qualified_sanctum()
    try:
        pb.memory[addr("_hexa_curtain_force")] = 0xFF   # the heads alone (#1765)
        visits = [{IDLE: 1, TELEGRAPH: 0, ACTIVE: 0, RECOVERY: 0} for _ in range(5)]
        prev = limb_states(pb)
        both_active = 0
        spot_edges = 0
        clean_edge = False
        prev_spot = pb.memory[SPOT]
        prev_timers = limb_timers(pb)
        # The boss tick can straddle a PyBoy frame: the countdowns step on
        # one frame and the spotlight lands on the next. Compare an edge
        # with no countdown change against the snapshot before that step.
        base, base_timers = prev, prev_timers
        for _ in range(600):
            hold_safe(pb)
            pb.tick()
            states = limb_states(pb)
            timers = limb_timers(pb)
            spot = pb.memory[SPOT]
            if all(s == ACTIVE for s in states):
                both_active += 1
            for i in range(5):
                if states[i] != prev[i] and states[i] in visits[i]:
                    visits[i][states[i]] += 1
            if timers != prev_timers:
                base, base_timers = prev, prev_timers
            if prev_spot == 0xFF and spot != 0xFF:
                spot_edges += 1
                ok = True
                ref, ref_timers = ((base, base_timers) if timers == prev_timers
                                   else (prev, prev_timers))
                for i in range(5):
                    if i == spot:
                        continue
                    if states[i] != ref[i] or ref_timers[i] == 0:
                        continue
                    fell = timers[i] == ((ref_timers[i] - 1) & 0xFF)
                    # The fairness shunt may lengthen a telegraph on the
                    # same frame. A broken limb counts down every other tick.
                    shunted = (states[i] == TELEGRAPH and timers[i] > ref_timers[i]
                               and (timers[i] - ref_timers[i]) % 10 == 0)
                    broken = states[i] == 4
                    if not (fell or shunted or broken):
                        ok = False
                clean_edge = clean_edge or ok
            prev, prev_timers, prev_spot = states, timers, spot
        for i, counts in enumerate(visits):
            assert counts[ACTIVE] >= 4 and counts[RECOVERY] >= 4, (
                f"limb {i} did not finish four cycles: {counts}"
            )
        assert both_active == 0, f"all five limbs were ACTIVE together {both_active} times"
        assert spot_edges >= 1, "spotlight never armed"
        assert clean_edge, "spotlight edge rewrote another limb's countdown"
        # Forced shunt: three or more telegraphs at the same timer. Poke at
        # hexa_boss_tick's entry and read at its next entry, so the check sees
        # exactly one whole update. A bare pb.tick() can return partway
        # through the limb loop (main-loop work spans the frame edge), and
        # then the poke lands mid-update (#1029: [10, 10, 10, 9, 9]).
        tick_fn = addr("_hexa_boss_tick")
        seen = []

        def at_tick(_):
            if not seen:
                for i in range(5):
                    pb.memory[LIMB_STATE + i] = TELEGRAPH
                    pb.memory[LIMB_TIMER + i] = 10
            seen.append((limb_states(pb), limb_timers(pb)))

        pb.hook_register(tick_fn >> 16, tick_fn & 0xFFFF, at_tick, None)
        for _ in range(12):
            hold_safe(pb)
            pb.tick()
            if len(seen) >= 2:
                break
        pb.hook_deregister(tick_fn >> 16, tick_fn & 0xFFFF)
        assert len(seen) >= 2, f"hexa_boss_tick ran {len(seen)}x in 12 frames"
        states, timers = seen[1]
        assert states[2] == TELEGRAPH and timers[2] >= 19, (
            f"third telegraph was not shunted: states={states} timers={timers}"
        )
        assert timers[0] < timers[2] and timers[1] < timers[2]
        print("[hexa] PASS five limbs, spotlight independence, fairness shunt "
              f"(spotlight edges={spot_edges})")
    finally:
        pb.stop(save=False)


def boss_bbox(pb):
    """The beast's footprint in the 31x31 sanctum map (#1300 step 4): its
    span in cells and its share of the 961 cells. The floor is the commonest
    (tile, attr) pair."""
    cells = {}
    for y in range(31):
        for x in range(31):
            at = 0x9800 + y * 32 + x
            cells[(x, y)] = (pb.memory[0, at], pb.memory[1, at])
    counts = {}
    for c in cells.values():
        counts[c] = counts.get(c, 0) + 1
    floor = max(counts, key=counts.get)
    body = [xy for xy, c in cells.items() if c != floor]
    xs = [x for x, _ in body]
    ys = [y for _, y in body]
    return max(xs) - min(xs) + 1, max(ys) - min(ys) + 1, len(body) / 961


def test_budget_and_stalls():
    pb = qualified_sanctum()
    ART.mkdir(parents=True, exist_ok=True)
    try:
        # The first presented frame after the sanctum's palette upload can
        # still be the blank LCD. Step until the dragon is actually on screen.
        for _ in range(8):
            colors = pb.screen.image.getcolors(8)
            if colors is None or len(colors) > 1:
                break
            hold_safe(pb)
            pb.tick()
        pb.screen.image.save(ART / "hexa-sanctum-open.png")
        width, height, share = boss_bbox(pb)
        assert width >= 28 and height >= 28, (
            f"the beast spans {width}x{height} cells, wanted at least 28x28 of 31"
        )
        assert share >= 0.60, f"the beast fills {share:.0%} of the sanctum, wanted 60%"
        peak_shots = 0
        worst_scan = 0
        shot = False
        presented = 0
        STAMP = addr("_hexa_draw_stamp")
        clock = pb.memory[STAMP]
        stall = streak = 0
        for frame in range(600):
            hold_safe(pb)
            pb.tick()
            now = pb.memory[STAMP]
            advanced = (now - clock) & 255
            clock = now
            if not advanced:
                streak += 1
                stall = max(stall, streak)
                continue
            streak = 0
            presented += 1
            sprites = oam_sprites(pb)
            live = [s for s in sprites if s[0] not in (0, 0) and 0 < s[0] < 160]
            assert len(live) <= 40, f"frame {frame} used {len(live)} sprites"
            for i in range(4):
                assert sprites[i][0] not in (0,), f"player sprite {i} hidden"
            # The limbs are BG art (#1300 step 4): OAM 4..9 holds only the
            # cue arrows (tile 255) or parked cells.
            stray = [s for s in sprites[4:10] if s[0] and s[2] != 255]
            assert not stray, f"limb-like OBJ cells on frame {frame}: {stray[:3]}"
            tops = [s[0] - 16 for s in sprites if s[0]]
            for scan in range(144):
                n = sum(1 for top in tops if top <= scan < top + 8)
                worst_scan = max(worst_scan, n)
            shots = 0
            for i in range(32):
                base = EN + i * ENTITY
                if (pb.memory[base + 1] & 1) and pb.memory[base] == 1 and not (pb.memory[base + 1] & 0x10):
                    shots += 1
            peak_shots = max(peak_shots, shots)
            # First presented frame from 180 on: a busy frame can span two
            # ticks, so tick 180 itself may be a stalled one.
            if frame >= 180 and not shot:
                pb.screen.image.save(ART / "hexa-limbs-live.png")
                shot = True
        assert presented >= 520, f"only {presented} frames finished a draw"
        assert stall <= 4, f"phase 0 stalled for {stall} frames"
        assert shot and peak_shots >= 1, "limbs never produced a hostile shot"
        # Densest phase: phase 3 (hexa_phase 2), reached the real way, by
        # clearing phase 2's broods (written: none owed), then left to run
        # so the spotlight summons up to the cap of live broods.
        clear_to_phase(pb, 2)
        peak_broods = 0
        previous = pb.memory[CLOCK]
        updates = longest = streak = 0
        phase_shots = 0
        for _ in range(600):
            hold_safe(pb)
            pb.tick()
            current = pb.memory[CLOCK]
            advanced = (current - previous) & 255
            previous = current
            updates += 1 if advanced else 0
            streak = 0 if advanced else streak + 1
            longest = max(longest, streak)
            shots = 0
            for i in range(32):
                base = EN + i * ENTITY
                if (pb.memory[base + 1] & 1) and pb.memory[base] == 1 and not (pb.memory[base + 1] & 0x10):
                    shots += 1
            phase_shots = max(phase_shots, shots)
            peak_broods = max(peak_broods, live_broods(pb))
        # Three summons need three spotlight turns, about as long as that
        # window: give the last one time (#1765 moved the phase of it).
        for _ in range(500):
            if peak_broods == CAP:
                break
            hold_safe(pb)
            pb.tick()
            peak_broods = max(peak_broods, live_broods(pb))
        pb.screen.image.save(ART / "hexa-phase2.png")
        assert pb.memory[PHASE] == 2, f"clearing phase 2 did not reach phase 3 ({pb.memory[PHASE]})"
        assert peak_broods == CAP, f"phase 3 peaked at {peak_broods} live broods, wanted {CAP}"
        assert updates >= 480, f"phase 2 updated only {updates}/600 frames"
        assert longest <= 8, f"phase 2 stalled for {longest} frames"
        print(
            "[hexa] PASS footprint "
            f"{width}x{height} cells ({share:.0%}) busiest scanline {worst_scan} "
            f"phase0-peak-shots {peak_shots} phase0-stall {stall} "
            f"phase2-peak-shots {phase_shots} broods {peak_broods} longest-stall {longest} "
            f"updates {updates}/600"
        )
        return peak_shots, phase_shots, longest, updates
    finally:
        pb.stop(save=False)


def live_broods(pb):
    return sum(1 for k in range(CAP) if pb.memory[BROOD_SLOT + k] != 0xFF)


def live_enemies(pb):
    """Every live enemy but the core: in the sanctum, those are the broods."""
    core = pb.memory[HEXA_CORE]
    return sum(1 for i in range(32) if i != core
               and (pb.memory[EN + i * ENTITY + 1] & 1)
               and pb.memory[EN + i * ENTITY] == 2)


def plant_shot(pb, x, y, dmg=255):
    """A player shot (8x8, one pierce) at world (x, y); its slot or None."""
    for i in range(32):
        base = EN + i * ENTITY
        if pb.memory[base + 1] & 1:
            continue
        for off in range(ENTITY):
            pb.memory[base + off] = 0
        pb.memory[base] = 1
        pb.memory[base + 1] = 0x13
        pb.memory[base + 3] = x & 0xFF
        pb.memory[base + 4] = (x >> 8) & 0xFF
        pb.memory[base + 7] = y & 0xFF
        pb.memory[base + 8] = (y >> 8) & 0xFF
        pb.memory[base + 14] = 1
        pb.memory[base + 16] = 30
        pb.memory[base + 25] = 0xFF
        pb.memory[base + 26] = dmg
        return i
    return None


def clear_to_phase(pb, phase):
    """Reach hexa_phase `phase` (1, 2) the real way: the phase before owes
    no more broods, so the next boss tick recoils into it. 3 opens the heart."""
    pb.memory[PHASE] = phase - 1
    pb.memory[UNSPAWNED] = 0
    pb.memory[OWED] = 0
    # The broods still alive leave with their phase (so a later prune can't
    # cut the new phase's count). Their slots go back to the table.
    for k in range(CAP):
        slot = pb.memory[BROOD_SLOT + k]
        if slot != 0xFF:
            pb.memory[EN + slot * ENTITY + 1] = 0
            pb.memory[BROOD_SLOT + k] = 0xFF


def bar_expected(pb):
    later = sum(QUOTA[pb.memory[PHASE] + 1:])
    return HEART_HP + (pb.memory[OWED] + later) * UNIT


def test_fight_rules():
    """#1300 step 4: limbs are no targets, each limb summons its brood at
    its point, at most CAP live, a phase's clear advances it, phase 3's
    opens the heart, and the bar is the fight's remaining foreground."""
    pb = qualified_sanctum()
    try:
        core = EN + pb.memory[HEXA_CORE] * ENTITY
        total = HEART_HP + sum(QUOTA) * UNIT
        assert pb.memory[FIGHT_MAX] == total and pb.memory[core + 23] == total, (
            f"bar max {pb.memory[FIGHT_MAX]}/{pb.memory[core + 23]} != {total}")
        assert pb.memory[core + 14] == total, f"core HP {pb.memory[core + 14]} != {total}"
        assert pb.memory[HEART] == 0 and pb.memory[OWED] == QUOTA[0]
        # A killing shot on every limb's centre passes over it: the shot
        # is not spent and the core does not move.
        planted = []
        for i in range(5):
            cx, cy = art_xy(i)
            slot = plant_shot(pb, cx - 4, cy - 4)
            assert slot is not None
            planted.append(slot)
        for _ in range(3):
            hold_safe(pb)
            pb.tick()
        spent = [i for i, slot in enumerate(planted)
                 if not (pb.memory[EN + slot * ENTITY + 1] & 1)]
        assert not spent, f"limbs {spent} took a shot"
        for _ in range(17):
            hold_safe(pb)
            pb.tick()
        assert pb.memory[core + 14] == total, (
            f"a limb hit moved the core to {pb.memory[core + 14]}")
        assert pb.memory[SCREEN] == SCREEN_ROOM
        # Play the broods out: each live brood takes a killing shot. Check
        # every frame: the cap, each brood's type and summoning point, the
        # bar, and the phase advancing only on a clear.
        seen_limbs = set()
        known = {}
        phases = [0]
        kills = 0
        spawns = 0
        core_slot = pb.memory[HEXA_CORE]
        HOLD = 1500
        # About 310 frames a brood once the shooting starts (9000 frames for
        # 24 broods before #1300 step 7); the quotas set the length.
        for frame in range(HOLD + 320 * sum(QUOTA)):
            hold_safe(pb)
            # A Hex ring can Mute the closed core; the limbs still summon.
            pb.memory[STATUS_KIND + core_slot] = QSTATUS_MUTE
            pb.memory[STATUS_TICKS + core_slot] = 12
            pb.tick()
            n = live_enemies(pb)
            assert n <= CAP and live_broods(pb) <= CAP, f"frame {frame}: {n} live broods"
            if pb.memory[HEART]:
                break
            # A PyBoy frame can end inside the boss tick, between the count
            # and the bar: they agree again within the pass.
            for _ in range(3):
                if pb.memory[HEART] or pb.memory[core + 14] == bar_expected(pb):
                    break
                hold_safe(pb)
                pb.tick()
            if pb.memory[HEART]:
                break
            assert pb.memory[core + 14] == bar_expected(pb), (
                f"frame {frame}: bar {pb.memory[core + 14]} != {bar_expected(pb)} "
                f"(phase {pb.memory[PHASE]} owed {pb.memory[OWED]})")
            if pb.memory[PHASE] != phases[-1]:
                # The new phase's first summon may land on the same tick.
                assert n <= 1, f"phase {pb.memory[PHASE]} began with {n} broods alive"
                phases.append(pb.memory[PHASE])
                assert pb.memory[OWED] == QUOTA[pb.memory[PHASE]], "new phase owes the wrong count"
            for k in range(CAP):
                slot = pb.memory[BROOD_SLOT + k]
                if slot == 0xFF:
                    continue
                b = EN + slot * ENTITY
                if pb.memory[b] != 2 or not (pb.memory[b + 1] & 1):
                    # The brood died and its entity slot already holds a drop
                    # or a shot; the boss tick's prune (which checks the type
                    # and the enemy id) has not run yet on a lag frame.
                    continue
                if slot not in known:
                    eid = pb.memory[b + 17]
                    assert eid in BROOD_EID, f"brood slot {slot} is enemy {eid}"
                    limb = BROOD_EID.index(eid)
                    known[slot] = limb
                    spawns += 1
                    seen_limbs.add(limb)
                    assert pb.memory[SPOT] == limb, (
                        f"limb {limb}'s brood arrived on limb {pb.memory[SPOT]}'s turn")
                    x = pb.memory[b + 3] | (pb.memory[b + 4] << 8)
                    y = pb.memory[b + 7] | (pb.memory[b + 8] << 8)
                    # It may already have taken its first step this frame.
                    bx, by = BROOD_XY[limb]
                    assert abs(x - bx) <= 3 and abs(y - by) <= 3, (
                        f"limb {limb}'s brood at {(x, y)}, wanted {BROOD_XY[limb]}")
                # Hold fire for the first HOLD frames: enough spotlight turns
                # (one about every 240 frames) to try a summon past the cap.
                if frame >= HOLD and frame % 6 == 0:
                    x = pb.memory[b + 3] | (pb.memory[b + 4] << 8)
                    y = pb.memory[b + 7] | (pb.memory[b + 8] << 8)
                    plant_shot(pb, x + 4, y + 4)
            if frame == HOLD:
                assert n == CAP, f"after {HOLD} frames unshot, {n} broods live, wanted {CAP}"
            for slot in list(known):
                e = EN + slot * ENTITY
                if not (pb.memory[e + 1] & 1) or pb.memory[e] != 2:
                    del known[slot]
                    kills += 1
        assert live_enemies(pb) == 0, "the heart opened with broods alive"
        pb.memory[STATUS_KIND + core_slot] = 0
        pb.memory[STATUS_TICKS + core_slot] = 0
        assert pb.memory[HEART] == 1, (
            f"heart never opened (phase {pb.memory[PHASE]} owed {pb.memory[OWED]})")
        assert phases == [0, 1, 2], f"phases ran {phases}"
        assert spawns == sum(QUOTA), f"{spawns} broods summoned, the phases owe {sum(QUOTA)}"
        assert seen_limbs == set(range(5)), f"only limbs {sorted(seen_limbs)} summoned"
        assert pb.memory[core + 14] == HEART_HP, f"open heart HP {pb.memory[core + 14]}"
        # The open heart is the target: a hit is capped at 3.
        for _ in range(4):
            hold_safe(pb)
            pb.tick()
        before = pb.memory[core + 14]
        cx = pb.memory[core + 3] | (pb.memory[core + 4] << 8)
        cy = pb.memory[core + 7] | (pb.memory[core + 8] << 8)
        assert plant_shot(pb, cx + 4, cy + 4) is not None
        for _ in range(6):
            hold_safe(pb)
            pb.tick()
        took = before - pb.memory[core + 14]
        assert took in (1, 3), f"the open heart took {took} from a 255 shot"
        print(f"[hexa] PASS fight rules: limbs no target, {kills}+ brood kills over "
              f"phases {phases}, all five broods, cap {CAP}, bar = foreground, "
              f"heart opens at {HEART_HP} and takes {took}")
    finally:
        pb.stop(save=False)


def art_xy(i):
    art = (ROOT / "src/render/hexa_sanctum_art.h").read_text()
    xs = [int(v) for v in re.search(r"HEXA31_LIMB_X\s+\{([^}]*)\}", art).group(1).split(",")]
    ys = [int(v) for v in re.search(r"HEXA31_LIMB_Y\s+\{([^}]*)\}", art).group(1).split(",")]
    return xs[i], ys[i]


def test_brood_points_open_floor():
    """Every summoning point is an open 2x2 floor patch in the sanctum map."""
    art = (ROOT / "src/render/hexa_sanctum_art.c").read_text()
    body = re.search(r"hexa31_map\[961\] = \{(.*?)\};", art, re.S).group(1)
    cells = [int(v, 16) for v in re.findall(r"0x[0-9A-Fa-f]+", body)]
    floor = max(set(cells), key=cells.count)
    for limb, (x, y) in enumerate(BROOD_XY):
        assert x % 8 == 0 and y % 8 == 0, f"limb {limb}'s point {(x, y)} is off grid"
        cx, cy = x // 8, y // 8
        patch = [cells[(cy + dy) * 31 + cx + dx] for dy in (0, 1) for dx in (0, 1)]
        assert all(c == floor for c in patch), f"limb {limb}'s point {(x, y)} is on the body"
    print("[hexa] PASS brood points are open floor")


AREA_PHASE = addr("_hexa_coil_phase")
AREA_KIND = addr("_hexa_area_kind")
AREA_BOX = addr("_hexa_area_box")
MIN_WARN = int(re.search(r"#define ARENA_CUE_MIN_WARN\s+(\d+)",
                         (ROOT / "src/game/boss_arena.h").read_text()).group(1))
SLAM_HALF = _define("HEXA_SLAM_HALF")
TAIL_HALF = _define("HEXA_TAIL_HALF")
TAIL_LANE = _define("HEXA_TAIL_LANE")
AREA_NAMES = {_define(f"HEXA_AREA_{n}"): n for n in ("COIL", "SLAM", "TAIL", "SHOCK")}
_ROT = re.search(r"area_rot\[3\]\[5\] = \{(.*?)\};", _EH, re.S).group(1)
AREA_ROT = [[_define(t) if t.startswith("HEXA_") else None
             for t in re.findall(r"HEXA_AREA_\w+|0xFF", row)]
            for row in re.findall(r"\{([^{}]*)\}", _ROT)]
HERO_PARK = (84, 152)       # HERO_START: the open pocket south-west of the heart


def set_hero(pb, x, y):
    for off, v in ((9, x), (11, y)):
        pb.memory[PL + off] = v & 0xFF
        pb.memory[PL + off + 1] = (v >> 8) & 0xFF


def feet_cell(pb):
    x = pb.memory[PL + 9] | pb.memory[PL + 10] << 8
    y = pb.memory[PL + 11] | pb.memory[PL + 12] << 8
    return ((x + 8) & 0xFF) >> 3, ((y + 12) & 0xFF) >> 3


def bg_attr(pb, cx, cy):
    """The attribute byte VRAM shows for sanctum cell (cx, cy) (origin 0)."""
    return pb.memory[1, 0x9800 + cy * 32 + cx]


HELD_HEAD = []    # a head held in its wind-up pose (test_area_attacks)


def quiet(pb):
    """No shot and no brood can touch the hero: only the floor can."""
    for i in HELD_HEAD:
        pb.memory[LIMB_STATE + i] = 1
        pb.memory[LIMB_TIMER + i] = 200
    for i in range(32):
        base = EN + i * ENTITY
        if not (pb.memory[base + 1] & 1) or i == pb.memory[HEXA_CORE]:
            continue
        if pb.memory[base] in (1, 2):
            pb.memory[base + 1] = 0
    for k in range(CAP):
        pb.memory[BROOD_SLOT + k] = 0xFF


def mark_cells(box):
    x0, y0, x1, y1, g0, g1 = box
    return [(x, y) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)
            if not (g0 <= x <= g1)]


def test_area_attacks():
    import test_hexa_carapace as carapace
    """#1300 step 5: area attacks run one at a time in each phase's
    rotation. A slam marks a square on the hero's feet, the tail a band with
    a safe lane, a shockwave lands with a ring of waves; each warns at least
    ARENA_CUE_MIN_WARN updates on palette 4, burns only inside its mark and
    only while hot, and leaves the floor as it found it."""
    pb = qualified_sanctum()
    try:
        seen = {0: [], 1: [], 2: []}
        hurt_checks = {"in": 0, "lane": 0, "out": 0, "warn": 0}
        drawn_warn = []
        cleanup = []
        for phase in (0, 1, 2):
            if phase:
                clear_to_phase(pb, phase)
                for _ in range(4):
                    quiet(pb)
                    hold_safe(pb)
                    pb.tick()
                assert pb.memory[PHASE] == phase, f"phase {pb.memory[PHASE]} != {phase}"
            # Let any attack in flight finish, then watch a full rotation.
            want = len([k for k in AREA_ROT[phase] if k is not None]) + 1
            state = pb.memory[AREA_PHASE]
            for _ in range(6000):
                if len(seen[phase]) >= want:
                    break
                quiet(pb)
                hold_safe(pb)
                if state == 0:
                    set_hero(pb, *HERO_PARK)
                pb.tick()
                new = pb.memory[AREA_PHASE]
                if not (state == 0 and new == 1):
                    state = new
                    continue
                # A new area attack has started warning.
                state = new
                kind = pb.memory[AREA_KIND]
                box = [pb.memory[AREA_BOX + k] for k in range(6)]
                fx, fy = feet_cell(pb)
                name = AREA_NAMES[kind]
                cells = mark_cells(box) if kind else []
                # The tail's band crosses head 1's pose cells (rows 14-22):
                # hold that head wound up through the sweep and its clear,
                # so the clear must draw a posed head back, not wait for
                # the head's next pose change.
                HELD_HEAD[:] = [1] if kind == 2 else []
                before = {c: None for c in cells}
                if kind in (1, 3):
                    assert box[2] - box[0] == 2 * SLAM_HALF and box[3] - box[1] == 2 * SLAM_HALF, f"{name} box {box}"
                    assert (box[0] + box[2]) // 2 == fx and (box[1] + box[3]) // 2 == fy, (
                        f"{name} box {box} not centred on the feet cell {(fx, fy)}")
                elif kind == 2:
                    assert box[0] == 0 and box[2] == 30, f"tail band {box} not across the sanctum"
                    assert box[1] <= fy <= box[3] and box[3] - box[1] == 2 * TAIL_HALF, f"tail band {box}, feet row {fy}"
                    assert box[5] - box[4] == TAIL_LANE - 1, f"tail lane {box[4:]}"
                    cam = pb.memory[CAM_X] >> 3
                    assert cam <= box[4] and box[5] < cam + 20, f"lane {box[4:]} out of view (cam cell {cam})"
                # The warning: count game updates until it burns.
                warn = 0
                clock = pb.memory[CLOCK]
                painted = False
                mid_warn = None
                while pb.memory[AREA_PHASE] == 1:
                    quiet(pb)
                    hold_safe(pb)
                    pb.tick()
                    now = pb.memory[CLOCK]
                    warn += (now - clock) & 255
                    clock = now
                    if kind and not painted and all(bg_attr(pb, *c) & 7 == 4 for c in cells):
                        painted = warn
                        # A marked cell keeps the tile it shows (a posed head
                        # too): its bank and flips match that tile's.
                        bad = carapace.map_faults(pb.memory)
                        assert not bad, f"{name} drew cells off the export: {bad[:4]}"
                        if kind == 2:
                            for x in range(box[4], box[5] + 1):
                                for y in range(box[1], box[3] + 1):
                                    assert bg_attr(pb, x, y) & 7 != 4, f"tail lane cell {(x, y)} is marked"
                    if kind and mid_warn is None and warn > 12:
                        # Standing in the mark while it only warns: no hurt.
                        mid_warn = True
                        hp = pb.memory[PL + 2]
                        set_hero(pb, cells[len(cells) // 2][0] * 8 - 8 + 4, cells[len(cells) // 2][1] * 8 - 12 + 4)
                        for _ in range(4):
                            quiet(pb)
                            pb.memory[PL + 15] = 0
                            pb.tick()
                        assert pb.memory[PL + 2] == hp, f"{name} hurt while only warning"
                        hurt_checks["warn"] += 1
                        hold_safe(pb)
                        set_hero(pb, *HERO_PARK)
                assert warn >= MIN_WARN, f"{name} warned only {warn} updates (< {MIN_WARN})"
                if kind:
                    # The warning as drawn: from the last cell turning.
                    assert painted is not False and warn - painted >= MIN_WARN, (
                        f"{name} was fully drawn only {warn - painted if painted is not False else 0} "
                        f"updates before it burned (< {MIN_WARN})")
                    drawn_warn.append(warn - painted)
                def waves():
                    return sum(1 for i in range(32)
                               if (pb.memory[EN + i * ENTITY + 1] & 1) and pb.memory[EN + i * ENTITY] == 1
                               and pb.memory[EN + i * ENTITY + 22] & 0x87 == 0x85)
                landed = waves()
                if kind == 3:
                    # The burn's spawn loop can straddle a PyBoy frame: a wave
                    # whose slot is claimed but not yet tagged lands on the
                    # next frame (ttl 80, so none has expired by then).
                    hold_safe(pb)
                    pb.tick()
                    landed = max(landed, waves())
                if kind == 3:
                    assert landed >= 6, f"the shockwave threw only {landed} waves"
                if kind:
                    # Burning: the mark hurts, the lane does not.
                    for _ in range(6):
                        hold_safe(pb)
                        pb.tick()
                    target = cells[len(cells) // 2]
                    tries = [("in", target)]
                    if kind in (1, 3):
                        # Just past the box's right edge (or left, at the wall).
                        ox = box[2] + 1 if box[2] < 30 else box[0] - 1
                        tries.append(("out", (ox, (box[1] + box[3]) // 2)))
                    if kind == 2:
                        tries.append(("lane", (box[4] + 1, box[1] + TAIL_HALF)))
                    for label, (cx, cy) in tries:
                        if pb.memory[AREA_PHASE] != 2:
                            break
                        pb.memory[PL + 2] = pb.memory[PL + 1]
                        hp = pb.memory[PL + 2]
                        set_hero(pb, cx * 8 - 8 + 4, cy * 8 - 12 + 4)
                        for _ in range(4):
                            quiet(pb)
                            pb.memory[PL + 15] = 0
                            set_hero(pb, cx * 8 - 8 + 4, cy * 8 - 12 + 4)
                            pb.tick()
                        dropped = pb.memory[PL + 2] < hp
                        assert dropped == (label == "in"), (
                            f"{name} at cell {(cx, cy)} ({label}): hp {hp} -> {pb.memory[PL + 2]}")
                        hurt_checks[label] += 1
                        hold_safe(pb)
                        set_hero(pb, *HERO_PARK)
                # The floor goes back as it was.
                for _ in range(400):
                    if pb.memory[AREA_PHASE] == 0:
                        break
                    quiet(pb)
                    hold_safe(pb)
                    pb.tick()
                left = cells
                for t in range(60):
                    left = [c for c in left if bg_attr(pb, *c) & 7 == 4]
                    if not left:
                        break
                    quiet(pb)
                    hold_safe(pb)
                    pb.tick()
                assert not left, f"{name} cells {left[:4]} still marked 60 frames after it ended"
                # Posed heads the clear wrote over are drawn again at once
                # (a head's own next pose change would hide a miss: ~100 frames).
                for t2 in range(24):
                    bad = carapace.map_faults(pb.memory)
                    if not bad:
                        break
                    quiet(pb)
                    hold_safe(pb)
                    pb.tick()
                assert not bad, f"{name} left cells off the export 24 frames after it ended: {bad[:4]}"
                if HELD_HEAD:
                    pb.memory[LIMB_TIMER + 1] = 1
                    HELD_HEAD[:] = []
                cleanup.append(t + t2)
                seen[phase].append(name)
                state = pb.memory[AREA_PHASE]
            rot = [AREA_NAMES[k] for k in AREA_ROT[phase] if k is not None]
            got = seen[phase]
            assert len(got) >= len(rot), f"phase {phase}: only {got}"
            # One full rotation appears in order, from wherever it started.
            joined = ",".join(got)
            assert any(",".join((rot * 3)[i:i + len(rot)]) in joined for i in range(len(rot))), (
                f"phase {phase}: {got} does not follow {rot}")
        assert (hurt_checks["in"] >= 4 and hurt_checks["lane"] >= 1 and hurt_checks["out"] >= 3
                and hurt_checks["warn"] >= 4), hurt_checks
        print(f"[hexa] PASS area attacks: {seen}, checks {hurt_checks}, drawn warnings {drawn_warn}, cleanup frames {cleanup}")
    finally:
        pb.stop(save=False)


BREATH = addr("_hexa_limb_breath")
BREATH_SHOTS = _define("HEXA_BREATH_SHOTS")


def hostile_shots(pb):
    out = []
    for i in range(32):
        base = EN + i * ENTITY
        if (pb.memory[base + 1] & 1) and pb.memory[base] == 1 and not (pb.memory[base + 1] & 0x10):
            out.append(i)
    return out


def busiest_line(pb):
    tops = [s[0] - 16 for s in oam_sprites(pb) if s[0]]
    return max((sum(1 for t in tops if t <= scan < t + 8) for scan in range(144)), default=0)


def shot_keys(pb, shots):
    return {(k, pb.memory[EN + k * ENTITY + 17], pb.memory[EN + k * ENTITY + 22]) for k in shots}


def test_breath_sweep():
    """#1300 step 5: no head breathes in phase 1; from phase 2 the spotlit
    head's strong attack is a breath, a stream of bolts sweeping across its
    aim one angle step at a time, and the hostile shots stay within the
    engine's cap and the 10-a-line sprite limit all the while."""
    pb = qualified_sanctum()
    try:
        pb.memory[addr("_hexa_curtain_force")] = 0xFF   # the heads' own shots (#1765)
        for _ in range(1500):
            hold_safe(pb)
            pb.tick()
            assert not any(pb.memory[BREATH + i] for i in range(5)), "a head breathed in phase 1"
        clear_to_phase(pb, 1)
        breaths = []
        peak_shots = peak_line = 0
        watching = None
        angles = []
        known = set()
        for _ in range(6000):
            hold_safe(pb)
            pb.tick()
            shots = hostile_shots(pb)
            peak_shots = max(peak_shots, len(shots))
            peak_line = max(peak_line, busiest_line(pb))
            if watching is None:
                for i in range(5):
                    if pb.memory[BREATH + i]:
                        assert i != 1, "Sauran's head breathed (its strong attack is a guard)"
                        assert pb.memory[SPOT] == i, f"head {i} breathed out of the spotlight"
                        watching, angles = i, []
                        known = shot_keys(pb, shots)
                        break
                continue
            # A shot is its slot, angle (ai_data[0]) and limb tag (ai_data[5]):
            # a slot freed and taken again in one tick by the next bolt holds
            # the next angle, or another head's tag if the angles happen to match.
            now = shot_keys(pb, shots)
            for key in now - known:
                base = EN + key[0] * ENTITY
                if pb.memory[base + 22] & 0x87 == 0x80 | watching:
                    angles.append(pb.memory[base + 17])
            known = now
            if not pb.memory[BREATH + watching]:
                breaths.append((watching, angles))
                watching = None
                if len(breaths) >= 3:
                    break
        assert len(breaths) >= 2, f"only {len(breaths)} breaths in phase 2"
        for head, got in breaths:
            assert len(got) == BREATH_SHOTS, f"head {head} breathed {len(got)} bolts, not {BREATH_SHOTS}: {got}"
            steps = [(b - a) & 31 for a, b in zip(got, got[1:])]
            assert all(st == 1 for st in steps), f"head {head}'s breath does not sweep one step a bolt: {got}"
        assert peak_shots <= 12, f"{peak_shots} hostile shots at once"
        assert peak_line <= 10, f"{peak_line} sprites on one line"
        print(f"[hexa] PASS breath sweep: {[(h, len(a)) for h, a in breaths]}, "
              f"peak shots {peak_shots}, busiest line {peak_line}")
    finally:
        pb.stop(save=False)


def test_palette_and_audio():
    pb = qualified_sanctum()
    try:
        # The spotlight (#1300 step 4): the limbs are BG art, so the spotlit
        # head glints (sparkle FX around it) and nothing is recoloured.
        bg = []
        for offset in range(56):
            pb.memory[0xFF68] = offset
            bg.append(pb.memory[0xFF69])
        attrs = bytes(pb.memory[1, 0x9800 + i] for i in range(32 * 31))
        pb.memory[SPOT] = 0
        pb.memory[SPOT_T] = 120
        near = 0
        for _ in range(48):
            hold_safe(pb)
            pb.tick()
            for i in range(32):
                base = EN + i * ENTITY
                if pb.memory[base] == ENT_FX and pb.memory[base + 1] & 1:
                    x, y = pb.memory[base + 3], pb.memory[base + 7]
                    if abs(x - WOLF[0]) <= 20 and abs(y - WOLF[1]) <= 20:
                        near += 1
        assert pb.memory[SPOT] == 0
        assert near, "the spotlit Wolfkin head never sparkled"
        after = []
        for offset in range(56):
            pb.memory[0xFF68] = offset
            after.append(pb.memory[0xFF69])
        # Slot 4 (bytes 32..39) is the coil palette, which a wave may flash.
        assert after[:32] == bg[:32] and after[40:] == bg[40:], \
            "the spotlight rewrote a BG palette"
        # Cells whose palette changed, other than coil cells (palette 4) and
        # the heads' pose cells (a pose swap brings its own palette).
        changed = sum(1 for i in range(32 * 31)
                      if (pb.memory[1, 0x9800 + i] ^ attrs[i]) & 0x07
                      and 4 not in (pb.memory[1, 0x9800 + i] & 7, attrs[i] & 7)
                      and (i % 32, i // 32) not in POSE_XY)
        assert changed == 0, f"the spotlight recoloured {changed} cells"
        for _ in range(300):
            hold_safe(pb)
            pb.tick()
        # CH2/CH3 belong to the music. The boss writes sound registers only
        # directly, so the source is the contract: no NR2x/NR3x write.
        hexa_src = (ROOT / "src/game/enemy_hexa.c").read_text()
        claimed = re.findall(r"\bNR[23][0-9]_REG\b", hexa_src)
        assert not claimed, f"boss SFX writes music channel registers: {claimed}"
        assert pb.memory[CH1] > 0 and pb.memory[CH4] > 0, (
            f"expected CH1/CH4 cues, got {pb.memory[CH1]}/{pb.memory[CH4]}"
        )
        print(f"[hexa] PASS spotlight sparkle ({near} FX near the head), no recolour, "
              "CH2/CH3 reservation")
    finally:
        pb.stop(save=False)


def test_hexa_kill_and_migration():
    pb = qualified_sanctum()
    try:
        wins_before, _ = read_wins(pb)
        core = EN + pb.memory[HEXA_CORE] * ENTITY
        # #1300 step 4: only the open heart is a target.
        pb.memory[PHASE] = 2
        pb.memory[HEART] = 1
        pb.memory[core + 14] = 1
        slot = EN + 4 * ENTITY
        for off in range(ENTITY):
            pb.memory[slot + off] = 0
        pb.memory[slot] = 1
        pb.memory[slot + 1] = 0x13
        pb.memory[slot + 3] = pb.memory[core + 3] + 4
        pb.memory[slot + 7] = pb.memory[core + 7] + 4
        pb.memory[slot + 14] = 1
        pb.memory[slot + 16] = 90
        pb.memory[slot + 25] = 0xFF
        pb.memory[slot + 26] = 255
        # An 8x8 shot on the open heart's 16x16 box. The death beat (the
        # heads breaking, hexa_fall.c) holds the card about 170 room ticks.
        for _ in range(600):
            pb.tick()
            if pb.memory[SCREEN] == SCREEN_VICTORY:
                pb.tick(8)
                break
        assert pb.memory[SCREEN] == SCREEN_VICTORY, "Hexa kill did not return to victory"
        assert pb.memory[BEAT] == 4, f"Hexa card missing ({pb.memory[BEAT]})"
        wins, flags = read_wins(pb)
        assert wins == wins_before, f"Hexa kill changed wins {wins_before} -> {wins}"
        assert flags & 2, f"HEXA_BEATEN missing ({flags:#x})"
        assert not (pb.memory[RS + 27] & RUN_HEXA), "sanctum bit survived the card"
        assert_clean_victory_attrs(pb, "Hexa card", ending=True)
        skip_to_results(pb)
        assert_clean_victory_attrs(pb, "Hexa results")
        if ART.is_dir():
            pb.screen.image.save(ART / "hexa_victory_results.png")
        print(f"[hexa] PASS kill badge without a win increment (wins={wins})")
    finally:
        pb.stop(save=False)

    payload = bytearray(8)
    payload[0] = 50
    payload[4] = 3  # wins = 3
    payload[6] = 0xFF
    payload[7] = 0xFF
    ram = bytearray(32 * 1024)
    # SRAM bank 1 is the second 8 KiB of the cartridge RAM file.
    base = 0x2000
    ram[base + 0] = ord("Q")
    ram[base + 1] = ord("M")
    ram[base + 2] = 2
    ram[base + 3:base + 11] = payload
    ram[base + 11] = sum(payload) & 0xFF
    pb = PyBoy(str(ROM), window="null", cgb=True, ram_file=io.BytesIO(ram))
    try:
        pb.tick(180)
        press(pb, "select")
        pb.tick(20)
        wins = sram_u16(pb, META_BANK, 0xA007)
        flags = sram_byte(pb, META_BANK, 0xA00B)
        checksum = sram_byte(pb, META_BANK, 0xA00C)
        total = sum(sram_read(pb, META_BANK, 0xA000, 12)) & 0xFF
        assert wins == 3, f"migration changed wins to {wins}"
        assert flags & 1, "legacy win did not become VOID_LORD_CLEARED"
        assert not (flags & 2), "migration invented a Hexa badge"
        assert checksum == total, f"migrated checksum {checksum:#x} != {total:#x}"
        print("[hexa] PASS legacy meta migrates in place")
    finally:
        pb.stop(save=False)


def main():
    test_unlock_kill()
    test_descend_without_qualification()
    test_fixture_is_the_runs_room()
    test_limbs_spotlight_and_shunt()
    test_budget_and_stalls()
    test_palette_and_audio()
    test_hexa_kill_and_migration()
    test_brood_points_open_floor()
    test_fight_rules()
    test_area_attacks()
    test_breath_sweep()
    print("[hexa] PASS all contracts")


if __name__ == "__main__":
    main()
