#!/usr/bin/env python3
"""Control statuses, Tired and the hero's status badge (#1293).

Live ROM, Wolfkin in the opening room:

  * Seal (new) blocks A, B and A+B for ~2.5 s; movement still works.
  * Stun (STOP) blocks movement and A; Mute blocks B and keeps A.
  * Slow lasts ~3.7 s and halves travel; Slow and Haste cancel to normal.
  * Stop, Disarm and Seal share one control-immunity window after they end.
  * Tired lingers beside the slot condition: slower travel (SPD - 1), MP
    and Will refill at half rate, it counts down into a rest window during
    which it cannot land again, and a Riftwell (any cure) ends it.
  * The Bane Brute's touch tires the hero (through the ordinary contact
    proc) and never fills the condition slot.
  * Every live condition, and Tired, wears its icon as one badge FX over the
    hero's head that follows it; Tired and a slot condition alternate.
  * VRAM bank 1 holds the 16 icons from render/status_effects.c.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_disarm import (  # noqa: E402
    PLAYER, PLAYER_STATUS, PLAYER_STATUS_TICKS, STATUS_REQ, RUN_STATE, DIFFICULTY_OFF,
    DIFFICULTY_NORMAL, addr, apply_status, boot_room, clear_arena, player_shots, put16,
    reset_position, travel_right,
)

ROOT = Path(__file__).resolve().parent.parent
STOP, MUTE, SLOW, HASTE, DISARM, SEAL = 4, 7, 3, 12, 14, 15
TIRED_STEPS, TIRED_IMMUNE = 105, 56
TIRED = addr("_player_tired")
CONTROL_IMMUNE = addr("_disarm_immune")
WILL_FRAC = addr("_will_charge_fraction")
ENTITIES = addr("_entities")
ES = 28
ENT_ENEMY, ENT_PICKUP, ENT_FX = 2, 3, 4
BADGE = 0xE3
PICKUP_RIFTWELL = 16
ENEMY_BANE_BRUTE = 38
FAIL: list[str] = []


def check(ok, msg):
    print(("ok   " if ok else "FAIL ") + msg, flush=True)
    if not ok:
        FAIL.append(msg)


def poke_status(pb, kind, ticks):
    pb.memory[PLAYER_STATUS] = kind
    pb.memory[PLAYER_STATUS_TICKS] = ticks


def request(pb, kind, frames=8):
    pb.memory[STATUS_REQ] = kind
    pb.tick(frames)


def full_mp(pb):
    pb.memory[PLAYER + 4] = pb.memory[PLAYER + 3]


def press_buttons(pb, buttons, frames=5):
    for b in buttons:
        pb.button_press(b)
    pb.tick(frames)
    for b in buttons:
        pb.button_release(b)
    pb.tick(3)


def inputs(pb, kind, ticks=60):
    """(moved px, A shots, B spent MP, A+B spent MP) under a held condition."""
    out = []
    clear_arena(pb)
    reset_position(pb)
    poke_status(pb, kind, ticks)
    out.append(travel_right(pb))
    for buttons in (["a"], ["b"], ["a", "b"]):
        clear_arena(pb)
        poke_status(pb, kind, ticks)
        full_mp(pb)
        mp = pb.memory[PLAYER + 4]
        pb.memory[PLAYER + 20] = 0
        press_buttons(pb, buttons)
        out.append(len(player_shots(pb)) if buttons == ["a"] else mp - pb.memory[PLAYER + 4])
    poke_status(pb, 0, 0)
    return out


def badges(pb):
    return [ENTITIES + i * ES for i in range(32)
            if pb.memory[ENTITIES + i * ES] == ENT_FX
            and (pb.memory[ENTITIES + i * ES + 1] & 1)
            and pb.memory[ENTITIES + i * ES + 23] == BADGE]


def icon_table():
    src = (ROOT / "src/render/status_effects.c").read_text()
    body = src.split("status_icons[STATUS_ICON_COUNT][16] = {", 1)[1].split("};", 1)[0]
    rows = re.findall(r"\{\s*((?:0x[0-9A-F]{2},?)+)\s*\}", body)
    return [[int(v, 16) for v in r.split(",") if v] for r in rows]


def main() -> int:
    pb = boot_room(0)
    try:
        pb.memory[RUN_STATE + DIFFICULTY_OFF] = DIFFICULTY_NORMAL

        # --- icons in VRAM bank 1 ---------------------------------------
        table = icon_table()
        tiles = [(1, 223 + k) for k in range(1, 15)] + [(1, 255), (0, 255)]
        got = [[pb.memory[b, 0x8000 + t * 16 + i] for i in range(16)] for b, t in tiles]
        check(len(table) == 16 and got == table,
              "OBJ VRAM holds the 16 status icons (bank 1 224..237 + Seal 255, Tired bank 0 255)")

        # --- inputs per control condition ---------------------------------
        base = inputs(pb, 0)
        check(base[0] >= 8 and base[1] > 0 and base[2] > 0 and base[3] > 0,
              f"control: no condition moves {base[0]} px, A fires {base[1]}, B spends {base[2]} MP, "
              f"A+B spends {base[3]} MP")
        seal = inputs(pb, SEAL)
        check(seal[0] >= 8 and seal[1] == 0 and seal[2] == 0 and seal[3] == 0,
              f"Seal: moves {seal[0]} px, A shots {seal[1]}, B MP {seal[2]}, A+B MP {seal[3]}")
        stun = inputs(pb, STOP)
        check(stun[0] == 0 and stun[1] == 0 and stun[2] == 0,
              f"Stun: moves {stun[0]} px, A shots {stun[1]}, B MP {stun[2]}")
        mute = inputs(pb, MUTE)
        check(mute[0] >= 8 and mute[1] > 0 and mute[2] == 0,
              f"Mute (no B): moves {mute[0]} px, A shots {mute[1]}, B MP {mute[2]}")
        disarm = inputs(pb, DISARM)
        check(disarm[0] >= 8 and disarm[1] == 0 and disarm[2] > 0,
              f"Disarm (no A): moves {disarm[0]} px, A shots {disarm[1]}, B MP {disarm[2]}")

        # --- durations ------------------------------------------------------
        pb.memory[CONTROL_IMMUNE] = 0
        kind, ticks = apply_status(pb, SEAL)
        check(kind == SEAL and 17 <= ticks <= 19, f"Seal lands for ~2.5 s ({kind}, {ticks} beats)")
        kind, ticks = apply_status(pb, SLOW)
        check(kind == SLOW and 26 <= ticks <= 28, f"Slow lasts ~3.7 s ({kind}, {ticks} beats)")
        poke_status(pb, 0, 0)

        # --- Slow halves travel; Slow and Haste cancel -----------------------
        reset_position(pb)
        normal = travel_right(pb, 32)
        reset_position(pb)
        poke_status(pb, SLOW, 60)
        slowed = travel_right(pb, 32)
        check(0 < slowed <= normal * 0.6, f"Slow travel {slowed} px vs normal {normal} px")
        poke_status(pb, HASTE, 60)
        request(pb, SLOW)
        k1 = pb.memory[PLAYER_STATUS]
        poke_status(pb, SLOW, 60)
        request(pb, HASTE)
        k2 = pb.memory[PLAYER_STATUS]
        check(k1 == 0 and k2 == 0, f"Slow on Haste and Haste on Slow cancel to normal ({k1}, {k2})")

        # --- shared control immunity -----------------------------------------
        pb.memory[CONTROL_IMMUNE] = 0
        poke_status(pb, SEAL, 1)
        for _ in range(24):
            pb.tick()
            if pb.memory[PLAYER_STATUS] == 0:
                break
        imm = pb.memory[CONTROL_IMMUNE]
        request(pb, STOP)
        after_stop = pb.memory[PLAYER_STATUS]
        request(pb, DISARM)
        after_disarm = pb.memory[PLAYER_STATUS]
        check(imm >= 100 and after_stop == 0 and after_disarm == 0,
              f"a Seal's end grants control immunity ({imm} frames); Stun/Disarm refused "
              f"({after_stop}, {after_disarm})")
        pb.memory[CONTROL_IMMUNE] = 0
        request(pb, STOP)
        check(pb.memory[PLAYER_STATUS] == STOP, "once immunity ends, Stun lands again")
        poke_status(pb, DISARM, 60)
        request(pb, SEAL)
        k1 = pb.memory[PLAYER_STATUS]
        poke_status(pb, SEAL, 60)
        request(pb, STOP)
        k2 = pb.memory[PLAYER_STATUS]
        check(k1 == DISARM and k2 == SEAL,
              f"a live control condition is never replaced by another ({k1}, {k2})")
        poke_status(pb, 0, 0)

        # --- Tired: speed, regen, Will ---------------------------------------
        pb.memory[TIRED] = TIRED_STEPS + TIRED_IMMUNE
        reset_position(pb)
        tired_px = travel_right(pb, 32)
        check(0 < tired_px < normal, f"Tired travel {tired_px} px vs normal {normal} px (SPD - 1)")

        def mp_frames(tired):
            pb.memory[TIRED] = (TIRED_STEPS + TIRED_IMMUNE) if tired else 0
            pb.memory[PLAYER + 4] = 0
            start = None
            for f in range(1400):
                if tired:
                    pb.memory[TIRED] = TIRED_STEPS + TIRED_IMMUNE
                pb.tick()
                mp = pb.memory[PLAYER + 4]
                if mp == 1 and start is None:
                    start = f
                if mp == 2:
                    return f - start
            return None
        n_mp, t_mp = mp_frames(False), mp_frames(True)
        check(n_mp and t_mp and 1.8 <= t_mp / n_mp <= 2.2,
              f"MP: one point every {n_mp} frames, Tired every {t_mp}")

        def will_gain(tired):
            # Count increments frame by frame: a full gauge banks a pip and
            # resets will_charge, so a before/after read can show 0.
            pb.memory[PLAYER + 42] = 0
            pb.memory[WILL_FRAC] = 0
            gained, last = 0, 0
            for _ in range(240):
                pb.memory[TIRED] = (TIRED_STEPS + TIRED_IMMUNE) if tired else 0
                pb.memory[PLAYER + 48] = 0           # will_level below the cap
                pb.tick()
                now = pb.memory[PLAYER + 42]
                gained += now - last if now > last else (1 if now < last else 0)
                last = now
            return gained
        n_w, t_w = will_gain(False), will_gain(True)
        check(n_w and 0.4 <= t_w / n_w <= 0.65, f"Will over 240 frames: {n_w} vs Tired {t_w}")

        # --- Tired: countdown into the rest window ---------------------------
        pb.memory[TIRED] = TIRED_IMMUNE + 2
        for _ in range(48):
            pb.tick()
        v = pb.memory[TIRED]
        check(0 < v <= TIRED_IMMUNE, f"Tired runs out into the rest window (byte {v})")

        # --- Tired: the Bane Brute's touch, and no re-tire while resting ----
        def brute_contacts(n):
            hits = 0
            for _ in range(n):
                clear_arena(pb)
                hx = pb.memory[PLAYER + 9] | (pb.memory[PLAYER + 10] << 8)
                hy = pb.memory[PLAYER + 11] | (pb.memory[PLAYER + 12] << 8)
                a = ENTITIES
                pb.memory[a] = ENT_ENEMY
                pb.memory[a + 1] = 1 | 0x04          # active, on screen
                put16(pb, a + 3, hx)
                put16(pb, a + 7, hy)
                pb.memory[a + 14] = 40
                pb.memory[a + 17] = ENEMY_BANE_BRUTE
                pb.memory[a + 25] = 0xDD             # 13x13 hitbox
                pb.memory[a + 26] = 1
                pb.memory[PLAYER + 2] = pb.memory[PLAYER + 1]
                pb.memory[PLAYER + 15] = 0           # no i-frames
                poke_status(pb, 0, 0)
                hp = pb.memory[PLAYER + 2]
                pb.tick(2)
                if pb.memory[PLAYER + 2] < hp:
                    hits += 1
                if pb.memory[TIRED] > TIRED_IMMUNE or pb.memory[PLAYER_STATUS]:
                    break
            clear_arena(pb)
            return hits
        pb.memory[TIRED] = 10                         # resting
        hits = brute_contacts(30)
        check(hits >= 10 and pb.memory[TIRED] <= 10,
              f"while resting, {hits} Brute hits never re-tire (byte {pb.memory[TIRED]})")
        pb.memory[TIRED] = 0
        hits = brute_contacts(60)
        check(pb.memory[TIRED] > TIRED_IMMUNE and pb.memory[PLAYER_STATUS] == 0,
              f"a Bane Brute's touch tires the hero after {hits} hits, slot untouched "
              f"(byte {pb.memory[TIRED]}, slot {pb.memory[PLAYER_STATUS]})")

        # --- Tired: a Riftwell (any cure) ends it ---------------------------
        pb.memory[TIRED] = TIRED_STEPS + TIRED_IMMUNE
        clear_arena(pb)
        pb.memory[PLAYER + 2] = 1
        hx = pb.memory[PLAYER + 9] | (pb.memory[PLAYER + 10] << 8)
        hy = pb.memory[PLAYER + 11] | (pb.memory[PLAYER + 12] << 8)
        a = ENTITIES
        pb.memory[a] = ENT_PICKUP
        pb.memory[a + 1] = 1 | 0x04
        put16(pb, a + 3, hx)
        put16(pb, a + 7, hy)
        pb.memory[a + 17] = PICKUP_RIFTWELL
        pb.memory[a + 25] = 0x88
        pb.tick(6)
        v = pb.memory[TIRED]
        check(0 < v <= TIRED_IMMUNE, f"a Riftwell cure ends Tired into the rest window (byte {v})")
        clear_arena(pb)

        # --- badge -------------------------------------------------------------
        pb.memory[TIRED] = 0
        pb.memory[CONTROL_IMMUNE] = 0
        poke_status(pb, SEAL, 120)
        pb.tick(16)
        b = badges(pb)
        hy = pb.memory[PLAYER + 11] | (pb.memory[PLAYER + 12] << 8)
        ok = len(b) == 1 and pb.memory[b[0] + 12] == 255 and (pb.memory[b[0] + 13] & 8)
        by = (pb.memory[b[0] + 7] | (pb.memory[b[0] + 8] << 8)) if b else 0
        check(ok and by < hy, f"a Sealed hero wears one padlock badge above the head "
              f"({len(b)} badges, y {by} vs hero {hy})")
        reset_position(pb)
        poke_status(pb, SEAL, 120)
        travel_right(pb, 16)
        b = badges(pb)
        hx = pb.memory[PLAYER + 9] | (pb.memory[PLAYER + 10] << 8)
        bx = (pb.memory[b[0] + 3] | (pb.memory[b[0] + 4] << 8)) if b else -99
        check(len(b) == 1 and bx == hx + 4, f"the badge follows the hero (x {bx} vs hero {hx})")
        poke_status(pb, 0, 0)
        pb.memory[TIRED] = TIRED_STEPS + TIRED_IMMUNE
        pb.tick(16)
        b = badges(pb)
        check(len(b) == 1 and pb.memory[b[0] + 12] == 255 and not (pb.memory[b[0] + 13] & 8),
              "Tired alone wears the Zz badge (bank 0 tile 255)")
        poke_status(pb, SLOW, 200)
        seen = set()
        for _ in range(160):
            pb.memory[TIRED] = TIRED_STEPS + TIRED_IMMUNE
            pb.tick()
            seen |= {pb.memory[x + 12] for x in badges(pb)}
        check({255, 223 + SLOW} <= seen, f"Tired and Slow alternate on the badge (tiles {sorted(seen)})")
        poke_status(pb, 0, 0)
        pb.memory[TIRED] = 0
        for _ in range(40):
            pb.tick()
        check(not badges(pb), "with nothing left the badge is gone")
    finally:
        pb.stop(save=False)
    if FAIL:
        print(f"[status-controls] FAIL {len(FAIL)} check(s)")
        return 1
    print("[status-controls] PASS Seal/Stun/Mute/Disarm/Slow inputs, Slow-Haste cancel, "
          "control immunity, Tired, badges and icons")
    return 0


if __name__ == "__main__":
    sys.exit(main())
