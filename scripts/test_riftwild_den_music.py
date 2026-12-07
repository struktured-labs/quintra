#!/usr/bin/env python3
"""Riftwild hidden dens play their own theme (#279).

Live ROM, all three den kinds of region 0:
  * CAIRN (Waking, Glove), DROWNED (Waking, Raft), SCAR (Hollow, Hook):
    the den stair switches music_track_id from the region track (22 Waking,
    23 Hollow) to MUSIC_RIFTWILD_DEN (24), on the den's glass-bell wave, and
    the theme is audible;
  * walking room to room inside a den, and a Compass round trip, keep the
    theme running (no restart from row 0);
  * a power cycle inside a den resumes into the den theme;
  * leaving by the entry stair restores the region track and its wave
    (Waking road, or the Hollow road in a Hollow region).
"""
import io
import re
import sys

import numpy as np
from pyboy import PyBoy

import test_riftwild_dens as d

TRACK = d.addr("_music_track_id")
FORM = d.addr("_music_form_step")
ROW = d.addr("_music_pattern_row")
RIFTWILD, HOLLOW_TRACK, DEN_TRACK = 22, 23, 24
RIFT_WAVE, DEN_WAVE = 4, 3   # hollow organ (both roads), glass bell
CHECKS = []


try:
    WAVE = d.addr("_music_wave_shape")   # added with the walk-in ditty (#435)
except RuntimeError:
    WAVE = None


def wave(pb, want):
    """Wave instrument the ROM last asked for. Wave RAM itself is not
    readable while CH3 plays, so older ROMs without the telemetry skip."""
    return want if WAVE is None else pb.memory[WAVE]


def check(cond, msg):
    CHECKS.append(msg)
    if not cond:
        print(f"FAIL {msg}")
        sys.exit(1)


def pos(pb):
    """Absolute sequencer position (section * 16 + row)."""
    return pb.memory[FORM] * 16 + pb.memory[ROW]


def loudness(pb, frames=150):
    peak = 0
    for _ in range(frames):
        pb.tick()
        buf = pb.sound.ndarray
        if buf.size:
            peak = max(peak, int(np.abs(buf.astype(np.int16)).max()))
    return peak


def in_den(pb, tag, screen):
    d.assert_den_room(pb, screen)
    check(pb.memory[TRACK] == DEN_TRACK,
          f"{tag}: den screen {screen} plays track {pb.memory[TRACK]}, "
          f"not the den theme {DEN_TRACK}")
    check(wave(pb, DEN_WAVE) == DEN_WAVE,
          f"{tag}: den wave shape {wave(pb, None)} is not the bell {DEN_WAVE}")


def outside(pb, tag, field, track, want_wave):
    check(d.ws(pb) == field, f"{tag}: back on field {field} (ws={d.ws(pb)})")
    check(pb.memory[TRACK] == track,
          f"{tag}: outside plays track {pb.memory[TRACK]}, not {track}")
    check(wave(pb, want_wave) == want_wave,
          f"{tag}: outside wave {wave(pb, None)} is not the road's {want_wave}")


def keeps_playing(pb, tag, action):
    """`action` must not restart the den theme: the sequencer keeps moving
    forward from where it was."""
    d.tick(pb, 200)   # past the first section, so a restart is visible
    before = pos(pb)
    check(before >= 16, f"{tag}: den theme never advanced ({before})")
    action()
    after = pos(pb)
    check(pb.memory[TRACK] == DEN_TRACK, f"{tag}: den theme lost")
    check(after > before or after < 8 and before > 500,
          f"{tag}: den theme restarted ({before} -> {after})")


def walk_west(pb):
    """Through the west door (tiles 0,8-9) back to the previous den room."""
    d.calm(pb)
    d.feet_on(pb, 1, 9)
    pb.button_press("left")
    for _ in range(90):
        pb.tick()
        if d.ws(pb) != d.DEN_BASE + 1:
            break
    pb.button_release("left")
    d.tick(pb, 150)


def cairn(pb):
    d.teleport_field(pb, d.CAIRN_FIELD)
    outside(pb, "cairn field", d.CAIRN_FIELD, RIFTWILD, RIFT_WAVE)
    pb.memory[d.PL + d.PL_WAYGEAR] |= d.GLOVE
    d.calm(pb)
    d.feet_on(pb, 23, 22)
    d.tick(pb, 30)
    pb.button_press("right")
    for _ in range(180):
        pb.tick()
        if d.wide_tile(pb, 24, 22) == d.PORTAL:
            break
    pb.button_release("right")
    d.tick(pb, 8)
    check(d.wide_tile(pb, 24, 22) == d.PORTAL, "Glove did not open the cairn")
    d.feet_on(pb, 24, 22)
    d.tick(pb, 150)
    in_den(pb, "cairn entry", d.DEN_BASE)
    # Every track's first two sections are softened by the director, and the
    # den theme is a quiet secret by design (~27 vs the road's ~37).
    peak = loudness(pb, 450)
    check(peak >= 20, f"cairn: den theme is silent (peak {peak})")

    def next_room():
        d.at(pb, 144, 60)
        d.tick(pb, 150)
        d.assert_den_room(pb, d.DEN_BASE + 1)
    keeps_playing(pb, "cairn room 1 -> 2", next_room)
    in_den(pb, "cairn room 2", d.DEN_BASE + 1)

    def compass():
        d.press_until(pb, "select", 8)
        d.tick(pb, 60)
        d.press_until(pb, "b", 5)
        d.tick(pb, 30)
    keeps_playing(pb, "cairn Compass round trip", compass)
    in_den(pb, "cairn after Compass", d.DEN_BASE + 1)


def resume(pb):
    # Suspend inside the den, cold boot through battery SRAM, Continue.
    ram = io.BytesIO(bytes(0x8000))
    d.tick(pb, 4)
    pb.stop(save=True, ram_file=ram)
    ram.seek(0)
    second = PyBoy(str(d.ROM), window="null", cgb=True, ram_file=ram)
    d.tick(second, 240)
    second.button("a")
    d.tick(second, 90)
    check(second.memory[d.SCREEN] == 5, "cold boot did not resume the room")
    d.tick(second, 240)   # past any walk-in ditty
    in_den(second, "power-cycle Continue", d.DEN_BASE + 1)
    peak = loudness(second, 450)
    check(peak >= 20, f"Continue: den theme is silent (peak {peak})")
    return second


def leave_cairn(pb):
    walk_west(pb)
    in_den(pb, "cairn back to room 1", d.DEN_BASE)
    d.feet_on(pb, 4, 4)
    d.tick(pb, 150)
    outside(pb, "cairn exit", d.CAIRN_FIELD, RIFTWILD, RIFT_WAVE)


def drowned(pb):
    d.teleport_field(pb, d.DROWNED_FIELD)
    pb.memory[d.PL + d.PL_WAYGEAR] |= d.RAFT
    d.feet_on(pb, 24, 22)
    d.tick(pb, 150)
    in_den(pb, "drowned entry", d.DEN_BASE + 4)
    d.feet_on(pb, 4, 4)
    d.tick(pb, 150)
    outside(pb, "drowned exit", d.DROWNED_FIELD, RIFTWILD, RIFT_WAVE)


def scar(pb):
    pb.memory[d.RS + d.RS_SHADOW] |= d.HOLLOW
    d.teleport_field(pb, d.SCAR_FIELD)
    hollow_wave = RIFT_WAVE
    outside(pb, "scar field (Hollow)", d.SCAR_FIELD, HOLLOW_TRACK, hollow_wave)
    check(d.wide_tile(pb, 24, 22) == d.PORTAL, "Hollow did not reveal SCAR")
    pb.memory[d.PL + d.PL_WAYGEAR] |= d.HOOK
    d.feet_on(pb, 24, 22)
    d.tick(pb, 150)
    in_den(pb, "scar entry", d.DEN_BASE + 8)
    d.feet_on(pb, 4, 4)
    d.tick(pb, 150)
    outside(pb, "scar exit (Hollow)", d.SCAR_FIELD, HOLLOW_TRACK, hollow_wave)


def no_port_reads():
    src = (d.ROOT / "src/audio/music_den_score.c").read_text()
    reads = re.findall(r"=\s*\w*(BCPD|OCPD|NR\d\d)_REG", src)
    check(not reads, f"den score reads a write-only port: {reads}")


def main():
    no_port_reads()
    pb = PyBoy(str(d.ROM), window="null", cgb=True)
    d.enter_riftwild(pb)
    check(pb.memory[TRACK] == RIFTWILD, "Riftwild did not start on its road")
    cairn(pb)
    pb = resume(pb)
    leave_cairn(pb)
    drowned(pb)
    scar(pb)
    pb.stop(save=False)
    print(f"[den-music] PASS {len(CHECKS)} checks: den theme on entry for "
          "CAIRN/DROWNED/SCAR, kept across rooms, Compass and Continue, "
          "region road restored on exit (Waking and Hollow)")


if __name__ == "__main__":
    main()
