#!/usr/bin/env python3
"""#1744: random power-ups can be read, ring out, and come in many kinds.

- A roulette capsule holds each face 24 frames (Normal), so an icon can be
  read; it was 8. Every face still passes at least once before it fades.
- Any grab (Capsule or Surge Spark) plays the power-up chime at full envelope
  volume on CH1, even over the room-clear figure that used to swallow it.
  The chime never writes the music's CH2/CH3/CH4, a hit cannot cut its run,
  and the music gets CH1 back.
- The grab throws sparks, holds the icon over the hero and blinks the hero
  white, then the hero's own colours return, by the CGB palette-write rule
  too. OAM stays inside 40 OBJs and ten a scanline.
- Monster drops: Surge (Haste) is under a quarter of the power-up band, and
  the same Capsule never drops twice running.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cgb_palette_model import PaletteModel  # noqa: E402
from test_magic import RUN, arena  # noqa: E402
from test_stage_perks_slice3 import (ENTITIES, RNG, ROLL_DROP, plant,  # noqa: E402
                                     put_fix8, seed_for_byte)
from test_will_max import NOI, PLAYER, addr, boot  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
FX, PICKUP = 4, 3
SURGE, WILDCARD, POWERUP, ROULETTE = 14, 24, 27, 28
AEGIS, REACH = 1, 6
CHIME = [1923, 1949, 1964, 1985, 1964, 1985]
FACE_FRAMES = 24
SPR_IMPACT = 33
RUN_TIMER = RUN + 7                # run_state.run_timer (u16 seconds)
SFX_CLEAR = 8


def bank_at(name):
    a = addr(name)
    return a >> 16, a & 0xFFFF


def bands():
    text = (ROOT / "src/game/stat_curve.h").read_text()
    return {k: int(v) for k, v in
            re.findall(r"#define (\w+_DROP_(?:NORMAL|EASY))\s+(\d+)", text)}


def kinds(pb):
    out = []
    for i in range(32):
        e = ENTITIES + i * 28
        if pb.memory[e] == PICKUP and pb.memory[e + 1] & 1:
            out.append((pb.memory[e + 17], pb.memory[e + 18]))
    return out


def scanline_peak(pb):
    rows = [0] * 160
    shown = 0
    for i in range(40):
        y, x = pb.memory[0xFE00 + i * 4], pb.memory[0xFE01 + i * 4]
        if not y or y >= 160:
            continue
        shown += 1
        for r in range(max(0, y - 16), min(144, y - 8)):   # 8x8 OBJs
            rows[r] += 1
    return max(rows), shown


def check_cycle(pb):
    arena(pb)
    pb.memory[addr("_powerup_world_live")] = 1
    pb.memory[addr("_powerup_test_cmd")] = 1
    pb.tick(4)
    slot = next(ENTITIES + i * 28 for i in range(32)
                if pb.memory[ENTITIES + i * 28 + 17] == ROULETTE
                and pb.memory[ENTITIES + i * 28] == PICKUP)
    # Count room passes, not hardware frames: the state counter is the clock.
    faces, last, held, runs = [], pb.memory[slot + 18], 0, []
    for _ in range(400):
        pb.tick()
        if pb.memory[slot] != PICKUP:
            break
        face = pb.memory[slot + 18]
        if face == last:
            held += 1
        else:
            faces.append(last)
            runs.append(held + 1)
            last, held = face, 0
    assert len(runs) >= 6, f"roulette showed only {len(runs)} faces"
    assert min(runs[1:]) >= FACE_FRAMES, f"a face flew by: {runs}"
    assert max(runs[1:]) <= FACE_FRAMES + 4, f"a face hung: {runs}"
    first_loop = faces.index(faces[0], 1)
    assert first_loop >= 4, faces
    return runs[1:]


def grab(pb, kind, ai1, fire=False):
    """Plant a pickup on the hero and trace CH1 and the show for 80 frames.
    fire: the hero shoots all the while, as in a fight."""
    tile, pal = (35, 5) if kind == POWERUP else (126, 6)
    e = plant(pb, 0, PICKUP, 3, tile, kind, ai1,
              hitbox=0x88 if kind == POWERUP else 0x66)
    pb.memory[e + 13] = pal
    trace = {"env": [], "sparks": 0, "icon": 0, "line": 0,
             "oam": 0, "obj1": set(), "last_obj1": None}
    shadow = addr("_palette_obj_shadow") + 8
    for f in range(80):
        if fire and f % 8 == 2:
            pb.button("a", 3)
        pb.tick()
        trace["env"].append(pb.memory[0xFF12])
        fx = [ENTITIES + i * 28 for i in range(32)
              if pb.memory[ENTITIES + i * 28] == FX]
        trace["sparks"] = max(trace["sparks"], sum(
            pb.memory[a + 12] == SPR_IMPACT for a in fx))
        trace["icon"] += any(pb.memory[a + 12] != SPR_IMPACT for a in fx)
        line, shown = scanline_peak(pb)
        trace["line"], trace["oam"] = max(trace["line"], line), max(trace["oam"], shown)
        pal1 = tuple(pb.memory[shadow + i] for i in range(8))
        trace["obj1"].add(pal1)
        trace["last_obj1"] = pal1
    assert pb.memory[e] != PICKUP, f"pickup {kind} was not collected"
    return trace


def chime_writes(pb, log):
    """Hook the chime's NR13 stores (NR13 cannot be read back)."""
    bank, lo = bank_at("_sfx_play_powerup")
    hi = bank_at("_powerup_ceremony")[1]
    sites = [a for a in range(lo - 0x60, hi)
             if pb.memory[bank, a] == 0xE0 and pb.memory[bank, a + 1] == 0x13]
    assert len(sites) == 1, f"the chime's NR13 store moved: {sites}"
    pb.hook_register(bank, sites[0],
                     lambda _c: log.append(pb.register_file.A), None)
    return bank, sites[0]


def start_clear(pb):
    """Run the room-clear figure: the next sfx_play call plays SFX_CLEAR."""
    bank, at = bank_at("_sfx_play")
    done = []

    def swap(_ctx):
        if not done:
            pb.register_file.A = SFX_CLEAR
            done.append(1)
    pb.hook_register(bank, at, swap, None)
    try:
        e = plant(pb, 5, PICKUP, 3, 7, 1, hitbox=0x66)     # a coin
        for _ in range(8):
            pb.tick()
            if pb.memory[addr("_melody_lock_priority")] == 1:
                break
    finally:
        pb.hook_deregister(bank, at)
    assert pb.memory[addr("_melody_lock_priority")] == 1, "no clear figure"
    assert pb.memory[e] != PICKUP


def check_grab(pb, model, kind, ai1, clear_first=False, fire=False):
    arena(pb)
    pb.tick(120)                     # any earlier figure ends
    shadow = addr("_palette_obj_shadow") + 8
    own = tuple(pb.memory[shadow + i] for i in range(8))
    order, notes = [], []
    site = chime_writes(pb, notes)
    bank, at = bank_at("_sfx_play_powerup")
    pb.hook_register(bank, at, lambda _c: order.append("chime"), None)
    if clear_first:
        start_clear(pb)
    try:
        t = grab(pb, kind, ai1, fire)
    finally:
        pb.hook_deregister(bank, at)
        pb.hook_deregister(*site)
    assert order == ["chime"], f"pickup {kind}: chime calls {order}"
    # The whole run, in order: no shot, hit or older figure cut it short.
    assert notes == [f & 0xFF for f in CHIME], f"pickup {kind}: CH1 got {notes}"
    assert 0xF2 in t["env"] and 0xF4 in t["env"], sorted(set(t["env"]))
    assert t["sparks"] >= 5, f"pickup {kind}: {t['sparks']} sparks"
    assert t["icon"] >= 40, f"pickup {kind}: icon held {t['icon']} frames"
    assert len(t["obj1"]) >= 2, f"pickup {kind}: the hero never flashed"
    assert t["last_obj1"] == own, f"pickup {kind}: hero colours not restored"
    assert not model.lost([], [1]), f"pickup {kind}: a CGB drops OBJ 1 bytes"
    assert t["line"] <= 10 and t["oam"] <= 40, (t["line"], t["oam"])
    return t


def check_music_returns(pb):
    """After the claim runs out the music writes CH1 again (harmony)."""
    arena(pb)
    pb.tick(120)
    grab(pb, POWERUP, AEGIS)
    seen = set()
    for _ in range(600):
        pb.tick()
        seen.add(pb.memory[0xFF12])
    assert seen - {0xF4}, "music never took CH1 back after the chime"
    assert pb.memory[0xFF26] & 0x80, "the APU was switched off"


def pinned_kill(pb, byte):
    """What falls for this drop byte? A planted kill that never reached the
    roll (the poke landed mid-pass) says nothing, so it is planted again."""
    for _ in range(4):
        rolled, got = one_kill(pb, byte)
        if rolled:
            return got
    raise AssertionError("planted kills never rolled a drop")


def one_kill(pb, byte):
    rolled = []
    arena(pb)
    # Ten seconds of run time pass, so the drop cooldown is over.
    now = pb.memory[RUN_TIMER] | pb.memory[RUN_TIMER + 1] << 8
    now += 11
    pb.memory[RUN_TIMER], pb.memory[RUN_TIMER + 1] = now & 0xFF, now >> 8
    seed = seed_for_byte(byte, byte + 1)
    bank, at = ROLL_DROP >> 16, ROLL_DROP & 0xFFFF

    def pin(_ctx):
        rolled.append(1)
        for i in range(4):
            pb.memory[RNG + i] = (seed >> (8 * i)) & 0xFF
    for i in range(1, 32):
        pb.memory[ENTITIES + i * 28] = 0
    pb.hook_register(bank, at, pin, None)
    try:
        enemy = plant(pb, 1, 2, 7, 40, 0, hitbox=0x88)
        pb.memory[enemy + 14] = 1
        shot = plant(pb, 2, 1, 0x13, 33, 0, hitbox=0x77, dmg=20)
        pb.memory[shot + 14], pb.memory[shot + 16] = 1, 30
        # Out of the hero's reach, or the drop is grabbed as it lands.
        x = pb.memory[PLAYER + 9]
        for e in (enemy, shot):
            put_fix8(pb, e + 2, x + 44)
        for _ in range(12):
            pb.tick()
            got = kinds(pb)
            if got:
                break
    finally:
        pb.hook_deregister(bank, at)
    return rolled, got


def check_channels():
    """The chime stays off the lead, the bass and the CH4 drum kit."""
    src = (ROOT / "src/game/powerup_juice.c").read_text()
    assert not re.search(r"NR[234]\d_REG|NR5\d_REG", src)
    assert "sfx_claim_channels(CHIME_CLAIM, 0);" in src


def check_drops(pb):
    b = bands()
    for mode in ("NORMAL", "EASY"):
        surge, caps, roul = (b[f"{k}_DROP_{mode}"]
                             for k in ("SURGE", "CAPSULE", "ROULETTE"))
        assert surge * 4 < surge + caps + roul, f"{mode}: Haste rules the drops again"
    surge_at = b["HEART_DROP_NORMAL"] + b["COIN_DROP_NORMAL"] + b["STAT_ORB_DROP_NORMAL"]
    caps_at = surge_at + b["SURGE_DROP_NORMAL"] + b["WILDCARD_DROP_NORMAL"]
    roul_at = caps_at + b["CAPSULE_DROP_NORMAL"]
    end = roul_at + b["ROULETTE_DROP_NORMAL"]
    assert end <= 187, "the power-up band runs into Red Tithe's slice"
    assert pinned_kill(pb, surge_at)[0][0] == SURGE
    assert pinned_kill(pb, roul_at)[0][0] == ROULETTE
    assert pinned_kill(pb, end - 1)[0][0] == ROULETTE
    faces = []
    for byte in list(range(caps_at, roul_at)) * 2:
        got = pinned_kill(pb, byte)
        assert got and got[0][0] == POWERUP, (byte, got)
        faces.append(got[0][1])
    assert all(a != c for a, c in zip(faces, faces[1:])), f"a Capsule repeated: {faces}"
    assert len(set(faces)) >= 5, f"Capsules showed only {sorted(set(faces))}"
    return faces


def main():
    check_channels()
    pb = boot(1)
    model = PaletteModel(pb, NOI)      # hooks once: a hook hides its opcode
    try:
        runs = check_cycle(pb)
        cap = check_grab(pb, model, POWERUP, REACH)
        check_grab(pb, model, POWERUP, AEGIS, clear_first=True)
        check_grab(pb, model, SURGE, 0, fire=True)
        check_music_returns(pb)
        faces = check_drops(pb)
    finally:
        pb.stop(save=False)
    print(f"[powerup-ceremony] PASS faces held {min(runs)}+ frames; chime, "
          f"{cap['sparks']} sparks, flash and restore; peak {cap['line']} "
          f"OBJ/line; capsule faces {sorted(set(faces))}")


if __name__ == "__main__":
    main()
