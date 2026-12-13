#!/usr/bin/env python3
"""Bank-1 OBJ 188-207 keeps its item FX in pocket and Basilisk rooms (#1003).

Bank-1 OBJ 188-191 (bomb blast), 192-199 (roulette capsule) and 204-207
(weapon-orb glyphs A) are loaded once per room entry. Two other owners used
to overwrite them for the rest of the room:

  * puzzle pockets (Rime, Crucible, Mire Ferry, Turret Churn, Frost Ford,
    Kite Kennel): their art ran
    176..194. Now the Jagger and Pipes stay at 176..187, pip/glyph/key sit at
    23..25 (Basilisk-only slots; pocket rooms cull Basilisks) and the reset
    and flip plates are BG BGT_SWITCH tiles.
  * a Basilisk: its 32x32 poses fill 176..207 while one lives. Once the
    room's last Basilisk is gone, tiles_reload_item_fx_bank1 restores them.

Checks, against the tiles an ordinary room on the same floor holds:
  1. Rime, Crucible, Ferry, Churn and Frost Ford rooms: 188-207 untouched, before and after a
     Pack open/close, and the pocket art is resident at 176..187 and 23..25.
  2. A Basilisk room: 188-207 are overwritten while it lives (the accepted
     cost), then 188-199 and 204-207 are back within a few frames of it going.
     200-203 is the Will max FX, which its own pass uploads on every use.

  uv run --with pyboy --with pillow python scripts/test_bank1_obj_owners.py
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import test_stage_archetypes as tsa  # noqa: E402

FX = list(range(188, 200)) + list(range(204, 208))   # restored by the fix
ALL = list(range(188, 208))


def bank1(pb, tiles):
    m = pb.memory
    return {t: tuple(m[1, 0x8000 + t * 16 + k] for k in range(16)) for t in tiles}


def c_bytes(name):
    src = (ROOT / "src/render/rime_art.c").read_text()
    body = re.search(name + r"\[\d+\] = \{(.*?)\};", src, re.S).group(1)
    data = [int(b, 16) for b in re.findall(r"0x([0-9A-Fa-f]{2})", body)]
    return [tuple(data[i:i + 16]) for i in range(0, len(data), 16)]


def baseline(stage, seed, live_addr):
    """Bank-1 188-207 in an ordinary (no-pocket, no-Basilisk) room."""
    pb = tsa.generated_room(stage, seed, local_room=0, keep_running=True)
    for _ in range(6):
        pb.tick()
    live = pb.memory[live_addr]
    assert live == 0, f"stage {stage} cell 0 is a pocket room"
    want = bank1(pb, ALL)
    pb.stop(save=False)
    assert any(any(v) for v in want.values()), "baseline item FX tiles are blank"
    return want


def pack_round_trip(pb):
    for btn in ("start", "start"):
        pb.button_press(btn)
        for _ in range(4):
            pb.tick()
        pb.button_release(btn)
        for _ in range(40):
            pb.tick()


def check_pocket(name, module, opener, tiles=ALL, tile176=None):
    """tile176: what the pocket keeps in the Jagger's tile instead (the Kite
    Kennel flies the Cinder Kite there; #995)."""
    big, small = c_bytes("rime_tiles"), c_bytes("rime_small")
    if tile176 is not None:
        big = [tuple(tile176)] + big[1:]
    r = opener()
    pb = r.pb
    for _ in range(6):
        pb.tick()
    want = baseline(module.STAGE, module.SEED, module.LIVE)
    for label in ("entry", "after Pack"):
        got = bank1(pb, ALL + list(range(176, 188)) + [23, 24, 25])
        bad = [t for t in tiles if got[t] != want[t]]
        assert not bad, f"{name} ({label}): bank-1 item FX overwritten at {bad}"
        assert [got[t] for t in range(176, 188)] == big, (
            f"{name} ({label}): pocket art not at 176..187")
        assert [got[t] for t in (23, 24, 25)] == small, (
            f"{name} ({label}): pip/glyph/key not at 23..25")
        if label == "entry":
            pack_round_trip(pb)
    pb.stop(save=False)
    span = "188-207" if tiles is ALL else "188-199, 204-207"
    print(f"  {name}: {span} intact (entry and after the Pack); "
          "pocket art at 176..187 and 23..25")


def check_basilisk():
    import capture_basilisk_sheet as cb
    from quintra_new_monsters import OFF_FLAGS
    name, eid, cool = cb.TIERS[0]
    pb = cb.boot(0)
    cb.spawn_arena(pb)
    for _ in range(10):
        pb.tick()
    before = bank1(pb, ALL)
    e = cb.poke_enemy(pb, eid, 48, 64, hp=60, timer=cool - 30)
    pb.memory[e + 12] = cb.SPR_ENEMY_LEYBEAM_CORE
    pb.memory[e + 25] = 0xFF
    for _ in range(60):
        cb.put16(pb, cb.PLAYER + 9, 128)
        cb.put16(pb, cb.PLAYER + 11, 64)
        pb.memory[cb.PLAYER + 15] = 120
        pb.tick()
    during = bank1(pb, ALL)
    clobbered = [t for t in FX if during[t] != before[t]]
    assert clobbered, "the Basilisk no longer shares 188-207 (update this test)"
    pb.memory[e + OFF_FLAGS] = 0        # the Basilisk is gone (entity_kill)
    back = None
    for f in range(30):
        pb.tick()
        now = bank1(pb, FX)
        if all(now[t] == before[t] for t in FX):
            back = f + 1
            break
    pb.stop(save=False)
    still = [t for t in FX if now[t] != before[t]]
    assert back is not None, f"{name} Basilisk gone, item FX still wrong at {still}"
    print(f"  {name} Basilisk: {len(clobbered)} item FX tiles overwritten while "
          f"it lives, all restored {back} frame(s) after it goes")


def main():
    import test_rime_room as rime
    import test_crux_room as crux
    import test_ferry_room as ferry
    import test_churn_room as churn
    import test_ford_room as ford
    import test_tone_room as tone
    check_pocket("Rime", rime, lambda: rime.open_room()[0])
    check_pocket("Crucible", crux, lambda: crux.open_room(crux.SEED)[0])
    check_pocket("Mire Ferry", ferry, lambda: ferry.open_room(ferry.SEED)[0])
    check_pocket("Turret Churn", churn, lambda: churn.open_room(churn.SEED)[0])
    check_pocket("Frost Ford", ford,
                 lambda: ford.Run(ford.open_room(ford.SEED)[0]))
    # Golden Temple's pack can bring a Basilisk whose poses fill 176..207
    # before the pocket sweeps it; the retire hook restores the item FX, and
    # 200..203 are Will max FX's own, loaded by will_maxfx_begin on each use.
    check_pocket("Tone Path", tone, lambda: tone.open_room(tone.SEED)[0],
                 tiles=FX)
    import test_kite_room as kite
    from test_enemy_identity import generated_sprite
    check_pocket("Kite Kennel", kite,
                 lambda: kite.Run(kite.open_room(kite.SEED)[0]),
                 tile176=generated_sprite("sprite_enemy_cinder_kite"))
    check_basilisk()
    print("[bank1-obj] PASS")


if __name__ == "__main__":
    main()
