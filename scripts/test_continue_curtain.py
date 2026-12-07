#!/usr/bin/env python3
"""CONTINUE generates behind a black screen, not a white LCD-off one (#511).

room_enter used to hold the LCD off while a resumed run's room regenerated:
up to 1.6 s of white screen on real hardware. On CONTINUE the generator now
runs with the LCD on, every BG attribute on palette 0, slot 0 black, and
the window and sprites off (src/game/continue_curtain.c).

From a stage-1 foyer suspend record written by a real New Game:
  * CONTINUE with the curtain: the screen is black (no lit pixel) on every
    curtain frame after the LCD's first, blank, frame; the white (LCD-off)
    time is well under the old window;
  * CONTINUE with the curtain disabled (a hook skips it): the old all-white
    window, for scale;
  * both runs end room_enter with identical WRAM room state (tilemap,
    entity table, player, run state), identical VRAM in both banks, and the
    run clock and audio catch-up untouched by the curtain's VBlanks.
"""
import io
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pyboy import PyBoy  # noqa: E402
from make_stage_states import new_emulator  # noqa: E402
from quintra_vignettes import mute_after_class_select  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ROM = Path(os.environ.get("QUINTRA_TEST_ROM", ROOT / "rom/working/quintra.gbc")).resolve()
TITLE, ROOM = 1, 5
LCDC = 0xFF40
LCD_ON, OBJ_ON = 0x80, 0x02
ROOM_W, ROOM_H, ENTITY_SIZE = 20, 17, 28
RUN_STATE_SIZE, PLAYER_STATE_SIZE = 36, 42
# PyBoy shows the tick that turns the LCD on and the next one blank (white);
# real hardware skips the first frame. Count both as white time.
BLANK_AFTER_ENABLE = 2
FAIL = []


def check(ok, msg):
    print(("ok   " if ok else "FAIL ") + msg, flush=True)
    if not ok:
        FAIL.append(msg)


def symbols():
    out = {}
    for line in ROM.with_suffix(".noi").read_text().splitlines():
        m = re.match(r"DEF (_\w+) 0x([0-9A-Fa-f]+)", line)
        if m:
            out[m.group(1)] = int(m.group(2), 16)
    return out


def until(pb, pred, limit):
    for _ in range(limit):
        if pred():
            return True
        pb.tick()
    return pred()


def battery(pb):
    m = pb.memory
    m[0x0000] = 0x0A
    m[0x4000] = 0
    data = bytes(m[0xA000:0xC000])
    m[0x0000] = 0
    return data


def foyer_save(s):
    pb, _ = new_emulator(ROM)
    try:
        pb.tick(240)
        pb.button("start")
        pb.tick(30)
        pb.button_press("a")
        pb.tick(6)
        pb.button_release("a")
        mute_after_class_select(pb, ROM, settle=0)
        until(pb, lambda: pb.memory[s["_loop_current_screen"]] == ROOM, 900)
        until(pb, lambda: battery(pb)[:2] == b"QS", 300)
        return battery(pb)
    finally:
        pb.stop(save=False)


def code_hook(pb, s, name, fn):
    v = s[name]
    bank, addr = v >> 16, v & 0xFFFF
    pb.hook_register(0 if addr < 0x4000 else bank, addr, fn, None)


def snapshot(pb, s):
    m = pb.memory
    keep = m[0xFF4F]
    vram = []
    for bank in (0, 1):
        m[0xFF4F] = bank
        vram.append(bytes(m[0x8000:0xA000]))
    m[0xFF4F] = keep
    return {
        "tilemap": bytes(m[s["_room_tilemap"]:s["_room_tilemap"] + ROOM_W * ROOM_H]),
        "entities": bytes(m[s["_entities"]:s["_entities"] + 32 * ENTITY_SIZE]),
        "player": bytes(m[s["_player"]:s["_player"] + PLAYER_STATE_SIZE]),
        "run_state": bytes(m[s["_run_state"]:s["_run_state"] + RUN_STATE_SIZE]),
        "vram0": vram[0],
        "vram1": vram[1],
        "vbl_ticks": m[s["_g_vbl_ticks"]],
        "audio_lag": (m[s["_g_vbl_epoch"]] - m[s["_audio_vbl_epoch"]]) & 0xFF,
    }


def resume(save, s, curtain):
    scr = s["_loop_current_screen"]
    pb = PyBoy(str(ROM), window="null", sound_emulated=False, cgb=True,
               ram_file=io.BytesIO(save + bytes(len(save) * 3)))
    snap = {}
    try:
        if not curtain:
            # Skip the curtain: room_continue_curtain_up only acts on the
            # exact Continue hold value. Restored before the room runs.
            hold = s["_room_continue_hold"]

            def skip(_):
                pb.memory[hold] = (pb.memory[hold] - 1) & 0xFF

            def restore(_):
                pb.memory[hold] = (pb.memory[hold] + 1) & 0xFF
            code_hook(pb, s, "_room_continue_curtain_up", skip)
            code_hook(pb, s, "_room_continue_curtain_down", restore)
        else:
            # OBJ palette loads race HBlank with the LCD on (palette.c), so
            # each slot loaded under the curtain must be loaded again after
            # curtain_down, LCD off. palette_obj_load(slot, ...) has slot in A.
            def phase_to(name):
                return lambda _: snap.__setitem__("phase", name)

            def obj_load(_):
                if "phase" in snap and "end" not in snap:
                    lcd_off = not pb.memory[LCDC] & LCD_ON
                    snap.setdefault(snap["phase"], set()).add(
                        (pb.register_file.A, lcd_off))
            code_hook(pb, s, "_room_continue_curtain_up", phase_to("span"))
            code_hook(pb, s, "_room_continue_curtain_down", phase_to("after"))
            code_hook(pb, s, "_palette_obj_load", obj_load)
        code_hook(pb, s, "_status_player_refresh_visual",
                  lambda _: snap.setdefault("end", snapshot(pb, s)))
        until(pb, lambda: pb.memory[scr] == TITLE, 2400)
        pb.tick(90)
        pb.button_press("a")
        pb.tick(1)
        white = black = blank_on = 0
        brightest = 0
        longest_white = run = 0
        since_on = 0
        for f in range(600):
            pb.tick()
            if f == 3:
                pb.button_release("a")
            lcdc = pb.memory[LCDC]
            in_room = pb.memory[scr] == ROOM
            if lcdc & LCD_ON and in_room and lcdc & OBJ_ON:
                break
            if not lcdc & LCD_ON:
                if in_room:
                    white += 1
                    run += 1
                    longest_white = max(longest_white, run)
                since_on = 0
                continue
            run = 0
            if not in_room:
                continue
            if since_on < BLANK_AFTER_ENABLE:
                # The frames around an LCD enable are not drawn (blank).
                since_on += 1
                blank_on += 1
                continue
            black += 1
            brightest = max(brightest, int(pb.screen.ndarray[:, :, :3].max()))
        return {"white": white, "longest_white": longest_white, "black": black,
                "blank_on": blank_on, "brightest": brightest, "frame": f,
                "end": snap.get("end"),
                "obj_span": {slot for slot, _ in snap.get("span", set())},
                "obj_after": {slot for slot, off in snap.get("after", set()) if off}}
    finally:
        pb.stop(save=False)


def main():
    s = symbols()
    for need in ("_room_continue_curtain_up", "_room_continue_curtain_down",
                 "_status_player_refresh_visual", "_room_continue_hold",
                 "_audio_vbl_epoch", "_g_vbl_epoch", "_g_vbl_ticks"):
        if need not in s:
            sys.exit(f"missing ROM symbol {need}")
    save = foyer_save(s)
    check(save[:2] == b"QS", "New Game's foyer wrote a suspend record")

    old = resume(save, s, curtain=False)
    new = resume(save, s, curtain=True)
    print(f"     without curtain: {old['white']} white frames, room at +{old['frame']}")
    print(f"     with curtain:    {new['white']} white (longest {new['longest_white']}), "
          f"{new['blank_on']} blank LCD-on, {new['black']} black, room at +{new['frame']}")

    check(old["black"] == 0 and old["white"] >= 45,
          f"control: the old CONTINUE is one white LCD-off window ({old['white']} frames)")
    check(new["black"] >= 20,
          f"the curtain shows {new['black']} black frames while the room generates")
    check(new["brightest"] <= 16,
          f"every curtain frame is black (brightest channel {new['brightest']})")
    check(new["blank_on"] <= BLANK_AFTER_ENABLE,
          f"the LCD comes on once for the curtain ({new['blank_on']} blank frames)")
    check(new["white"] + new["blank_on"] <= old["white"] - 20,
          f"white time drops from {old['white']} to {new['white'] + new['blank_on']} frames")
    check(new["frame"] <= old["frame"] + 12,
          f"the room appears at most 12 frames later (+{new['frame']} vs +{old['frame']})")

    span, after = new["obj_span"], new["obj_after"]
    check(bool(span) and span <= after,
          f"every OBJ palette loaded under the curtain {sorted(span)} is reloaded "
          f"LCD-off after it (reloaded {sorted(after)})")

    a, b = old["end"], new["end"]
    check(a is not None and b is not None, "both runs finished room_enter")
    if a and b:
        for key in ("tilemap", "entities", "player", "run_state", "vram0", "vram1"):
            diff = [i for i in range(len(a[key])) if a[key][i] != b[key][i]]
            check(not diff, f"{key} matches the uncurtained CONTINUE"
                            + (f" ({len(diff)} bytes differ from +{diff[0]:#x})" if diff else ""))
        # Without the curtain the LCD is off, so no VBlank counts (bar the
        # one or two around room_enter's own DISPLAY_OFF). The curtain's
        # ~30-70 VBlanks must not reach the run clock or the audio catch-up.
        check(b["vbl_ticks"] <= a["vbl_ticks"] <= 2,
              f"the run clock skips the curtain's VBlanks ({b['vbl_ticks']} vs {a['vbl_ticks']})")
        check(b["audio_lag"] <= a["audio_lag"] <= 2,
              f"audio does not replay the curtain's VBlanks (lag {b['audio_lag']} vs {a['audio_lag']})")

    if FAIL:
        print(f"[continue-curtain] FAIL {len(FAIL)}")
        sys.exit(1)
    print("[continue-curtain] PASS")


main()
