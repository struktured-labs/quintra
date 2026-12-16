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
    # Bit 2 of iframes hides the hero. Leave that bit clear after the
    # combat decrement so the occupied player slots stay measurable.
    pb.memory[PL + 15] = 2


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


def qualified_sanctum():
    pb = boot_room()
    offer_victory(pb, reaper=True, companion=True)
    skip_to_results(pb)
    enter_sanctum(pb)
    return pb


def test_limbs_spotlight_and_shunt():
    pb = qualified_sanctum()
    try:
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
            # The limbs are BG art (#1300 step 4): OAM 4..23 holds only the
            # cue arrows (tile 255) or parked cells.
            stray = [s for s in sprites[4:24] if s[0] and s[2] != 255]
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
        # Densest phase: quarter HP, every limb still running.
        core = EN + pb.memory[HEXA_CORE] * ENTITY
        pb.memory[core + 14] = 40
        pb.memory[core + 23] = 255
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
        pb.screen.image.save(ART / "hexa-phase2.png")
        assert pb.memory[PHASE] == 2, f"quarter HP did not reach phase 2 ({pb.memory[PHASE]})"
        assert updates >= 480, f"phase 2 updated only {updates}/600 frames"
        assert longest <= 8, f"phase 2 stalled for {longest} frames"
        print(
            "[hexa] PASS footprint "
            f"{width}x{height} cells ({share:.0%}) busiest scanline {worst_scan} "
            f"phase0-peak-shots {peak_shots} phase0-stall {stall} "
            f"phase2-peak-shots {phase_shots} longest-stall {longest} "
            f"updates {updates}/600"
        )
        return peak_shots, phase_shots, longest, updates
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
        pb.memory[core + 14] = 1
        slot = EN + 4 * ENTITY
        for off in range(ENTITY):
            pb.memory[slot + off] = 0
        pb.memory[slot] = 1
        pb.memory[slot + 1] = 0x13
        pb.memory[slot + 3] = WOLF[0] - 4
        pb.memory[slot + 7] = WOLF[1] - 4
        pb.memory[slot + 14] = 1
        pb.memory[slot + 16] = 90
        pb.memory[slot + 25] = 0xFF
        pb.memory[slot + 26] = 255
        # An 8x8 shot on the Wolfkin head's centre (its 24x24 box). Phase is
        # irrelevant for a limb hit; the shared HP pool still dies.
        pb.memory[LIMB_STATE] = ACTIVE
        for _ in range(120):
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
    test_limbs_spotlight_and_shunt()
    test_budget_and_stalls()
    test_palette_and_audio()
    test_hexa_kill_and_migration()
    print("[hexa] PASS all contracts")


if __name__ == "__main__":
    main()
