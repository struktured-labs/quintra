#!/usr/bin/env python3
"""CONTINUE rebuilds behind a black LCD-on veil, not a white LCD-off screen.

#511 put CONTINUE's room generation behind a black curtain; #1029 replaced
that curtain with render/lcd_veil.c, which covers every room_enter: the LCD
stays on, all eight BG palettes are black and sprites are off while the room
is generated and drawn, and palette loads are shadowed until the veil comes
down.

From a stage-1 foyer suspend record written by a real New Game:
  * CONTINUE with the veil: the LCD never goes off once the room screen is
    up, and every frame before the room shows is black (no lit pixel);
  * CONTINUE with the veil forced to the old LCD-off rebuild (a hook turns
    the LCD off and marks the veil already up): the old all-white window,
    for scale;
  * both runs end room_enter with identical WRAM room state (tilemap,
    entity table, player, run state) and identical VRAM in both banks, so
    the LCD-on writes lost nothing;
  * the room's OBJ and BG palettes in palette RAM equal the colours the
    game asked for, and the veil's VBlanks reach neither the run clock nor
    the audio catch-up.
"""
import io
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pyboy import PyBoy  # noqa: E402
from make_stage_states import new_emulator  # noqa: E402
from quintra_sram import sram_bank, suspend_complete  # noqa: E402
from quintra_vignettes import mute_after_class_select  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ROM = Path(os.environ.get("QUINTRA_TEST_ROM", ROOT / "rom/working/quintra.gbc")).resolve()
TITLE, ROOM = 1, 5
LCDC = 0xFF40
LCD_ON, OBJ_ON = 0x80, 0x02
ROOM_W, ROOM_H, ENTITY_SIZE = 20, 17, 28
# PyBoy shows the tick that turns the LCD on and the next one blank (white);
# real hardware skips the first frame. Title leaves the LCD off, so the veil
# turning it on pays this once.
BLANK_AFTER_ENABLE = 2
RUN_STATE_SIZE, PLAYER_STATE_SIZE = 36, 42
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
    return sram_bank(pb, 0)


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
        until(pb, lambda: suspend_complete(battery(pb)), 300)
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


def palette_ram(pb, port):
    out = []
    for i in range(64):
        pb.memory[port] = i
        out.append(pb.memory[port + 1])
    return bytes(out)


def resume(save, s, veil):
    scr = s["_loop_current_screen"]
    pb = PyBoy(str(ROM), window="null", sound_emulated=False, cgb=True,
               ram_file=io.BytesIO(save + bytes(len(save) * 3)))
    snap = {}
    try:
        if not veil:
            # The old rebuild: LCD off, and the veil marked up so
            # lcd_veil_up returns at once. lcd_veil_down still commits the
            # shadowed palettes and turns the LCD on.
            def old_rebuild(_):
                pb.memory[LCDC] = pb.memory[LCDC] & 0x7F
                pb.memory[s["_palette_veil"]] = 1
            code_hook(pb, s, "_lcd_veil_up", old_rebuild)
        code_hook(pb, s, "_status_player_refresh_visual",
                  lambda _: snap.setdefault("end", snapshot(pb, s)))

        def first_room_tick(_):
            if "end" in snap and "tick" not in snap:
                m = pb.memory
                snap["tick"] = {
                    "vbl_ticks": m[s["_g_vbl_ticks"]],
                    "audio_lag": (m[s["_g_vbl_epoch"]] - m[s["_audio_vbl_epoch"]]) & 0xFF,
                }
        code_hook(pb, s, "_room_tick", first_room_tick)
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
            veiled = pb.memory[s["_palette_veil"]]
            if lcdc & LCD_ON and in_room and not veiled and lcdc & OBJ_ON:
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
                since_on += 1
                blank_on += 1
                continue
            black += 1
            brightest = max(brightest, int(pb.screen.ndarray[:, :, :3].max()))
        pb.tick(4)
        pal = {"bg": palette_ram(pb, 0xFF68), "obj": palette_ram(pb, 0xFF6A),
               "bg_shadow": bytes(pb.memory[s["_palette_bg_shadow"] + i] for i in range(64)),
               "obj_shadow": bytes(pb.memory[s["_palette_obj_shadow"] + i] for i in range(64))}
        return {"white": white, "longest_white": longest_white, "black": black,
                "blank_on": blank_on,
                "brightest": brightest, "frame": f, "end": snap.get("end"),
                "tick": snap.get("tick"), "pal": pal}
    finally:
        pb.stop(save=False)


def main():
    s = symbols()
    for need in ("_lcd_veil_up", "_palette_veil", "_palette_bg_shadow",
                 "_palette_obj_shadow", "_status_player_refresh_visual",
                 "_room_tick", "_audio_vbl_epoch", "_g_vbl_epoch", "_g_vbl_ticks"):
        if need not in s:
            sys.exit(f"missing ROM symbol {need}")
    save = foyer_save(s)
    check(save[:2] == b"QS", "New Game's foyer wrote a suspend record")

    old = resume(save, s, veil=False)
    new = resume(save, s, veil=True)
    print(f"     LCD-off rebuild: {old['white']} white frames, room at +{old['frame']}")
    print(f"     veiled rebuild:  {new['white']} white, {new['black']} black, "
          f"room at +{new['frame']}")

    # 30, not 45: the faster wide paint (#1071) shortened the old rebuild.
    check(old["black"] == 0 and old["white"] >= 30,
          f"control: the old CONTINUE is one white LCD-off window ({old['white']} frames)")
    check(new["white"] == 0, f"the veil keeps the LCD on ({new['white']} white frames)")
    check(new["blank_on"] <= BLANK_AFTER_ENABLE,
          f"the LCD comes on once, for the veil ({new['blank_on']} blank frames)")
    check(new["black"] >= 20,
          f"the veil shows {new['black']} black frames while the room generates")
    check(new["brightest"] <= 16,
          f"every veiled frame is black (brightest channel {new['brightest']})")
    check(new["frame"] <= old["frame"] + 24,
          f"the room appears at most 24 frames later (+{new['frame']} vs +{old['frame']})")

    a, b = old["end"], new["end"]
    check(a is not None and b is not None, "both runs finished room_enter")
    if a and b:
        for key in ("tilemap", "entities", "player", "run_state", "vram0", "vram1"):
            diff = [i for i in range(len(a[key])) if a[key][i] != b[key][i]]
            check(not diff, f"{key} matches the LCD-off CONTINUE"
                            + (f" ({len(diff)} bytes differ from +{diff[0]:#x})" if diff else ""))
    pal = new["pal"]
    check(pal["bg"] == pal["bg_shadow"],
          "all 8 BG palettes in palette RAM are the requested colours")
    diff = sorted({i // 8 for i in range(64) if pal["obj"][i] != old["pal"]["obj"][i]})
    check(not diff, f"OBJ palette RAM matches the LCD-off CONTINUE (slots differing {diff})")
    ta, tb = old["tick"], new["tick"]
    check(ta is not None and tb is not None, "both runs reached room_tick")
    if ta and tb:
        # LCD off, no VBlank counts. The veil's ~30-70 VBlanks must not
        # reach the run clock or the audio catch-up either.
        check(tb["vbl_ticks"] <= ta["vbl_ticks"] + 2,
              f"the run clock skips the veil's VBlanks ({tb['vbl_ticks']} vs {ta['vbl_ticks']})")
        check(tb["audio_lag"] <= ta["audio_lag"] + 2,
              f"audio does not replay the veil's VBlanks (lag {tb['audio_lag']} vs {ta['audio_lag']})")

    if FAIL:
        print(f"[continue-curtain] FAIL {len(FAIL)}")
        sys.exit(1)
    print("[continue-curtain] PASS")


main()
