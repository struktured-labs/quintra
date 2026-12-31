#!/usr/bin/env python3
"""Every boss attack that leaves only part of the floor safe has a wind-up
sound with its warning and a strike sound when it lands (#1903).

  * ten fights, all their acts, on the cartridge. The attacks are read from the
    boss's own state (a patch, an omen, a crack, a lane, a pool), and each one
    must call the wind-up on the frame its warning shows and the strike on the
    frame it lands, the wind-up must have sounded by then, and nothing else may
    call them;
  * the sounds: low (little energy above 2 kHz), the wind-up quieter than the
    strike;
  * they step aside: a wind-up waits for the "it is open" ping, and a boss's
    shout does not cover the strike it comes with;
  * a wind-up ends when the omen is called off, when the hero falls and when
    the room is no longer a boss's.

  uv run --with pyboy --with numpy python scripts/test_floor_cues.py [stage ...]
"""
import re
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_hexa_dragmar as hexa  # noqa: E402
import test_kiln_king as kiln  # noqa: E402
import test_sun_golem as golem  # noqa: E402
from test_boss_identity import EN, PL, addr, enter_boss, put16  # noqa: E402
from test_enemy_shot_shapes import Caller  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
FRAMES = 7200
CALLS = ("wind", "strike", "wind_big", "strike_big", "stop")
NAMES = ["Harkstone", "Briar Crown", "Kiln King", "Frost Wyrm", "Bogheart", "Duskharrow",
         "Sun Golem", "Blood Hydra", "The Unnamer", "Hexa Dragmar"]
# The attacks each fight must have shown, so a fight that stalls cannot pass.
MUST = {
    0: ("landing", "ripple", "lance", "doom", "patch", "circle"), 1: ("creep",),
    2: ("stoke", "pool", "doom", "patch"), 3: ("icicle", "surface", "doom", "patch"),
    4: ("patch", "pool", "doom", "web"), 5: ("doom", "void"), 6: ("grid", "doom", "patch", "signature"),
    7: ("patch", "doom"), 8: ("collapse", "patch", "doom", "circle", "lance"), 9: ("area",)}
DOOM = addr("_reach_queue") + 614
SS_GRID = int(re.search(r"#define SS_GRID +(\d+)",
                        (ROOT / "src/game/sun_golem.c").read_text()).group(1))
WM_CRACK = int(re.search(r"#define WM_CRACK +(\d+)",
                         (ROOT / "src/game/frost_wyrm.h").read_text()).group(1))
WY_CRACK = int(re.search(r"#define WY_CRACK_TICKS +(\d+)",
                         (ROOT / "src/game/frost_wyrm.h").read_text()).group(1))
RIP_WARN = int(re.search(r"#define RIP_WARN +(\d+)",
                         (ROOT / "src/game/harkstone.c").read_text()).group(1))
SMALL = int(re.search(r"#define FLOOR_SMALL_FRAMES +(\d+)",
                      (ROOT / "src/audio/floor_sfx.h").read_text()).group(1))
CRACK = int(re.search(r"#define HK_CRACK_TICKS +(\d+)",
                      (ROOT / "src/game/harkstone.h").read_text()).group(1))


def state(m, stage, core):
    """What the arena shows, one entry an attack."""
    if stage == 9:
        return {"doom": m[DOOM], "area": m[addr("_hexa_coil_phase")]}
    s = {"doom": m[DOOM], "clock": m[addr("_boss_phase_clock")], "act": m[addr("_boss_act")]}
    for i in range(4):
        live = m[addr("_boss_floor_live")] and m[addr("_bf_kind") + i]
        # Its last ticks blink the live look: a warning while bf_warn runs.
        s[f"patch{i}"] = 0 if not live else 1 if m[addr("_bf_warn") + i] else m[addr("_bf_painted") + i]
    s["signature"] = m[core + 20] >> 6 & 1
    s["circle"] = m[addr("_boss_area_armed")]
    if stage == 0:
        s["well"] = m[addr("_hk_well")]
        s["lance"] = int(m[addr("_hk_lance_t")] > 0)
    elif stage == 1:
        s.update({f"creep{k}": m[addr("_bb_phase") + k] for k in range(2)})
    elif stage in (2, 4):
        for i in range(8):
            d, t = m[addr("_cinder_fire_delay") + i], m[addr("_cinder_fire_ttl") + i]
            s[f"pool{i}"] = 1 if t and d else 2 if t else 0
        if stage == 4:                    # #1905: the root web, then its roots
            s["web"] = (0, 1, 1, 2, 0, 0)[m[addr("_br_stage")]]
        if stage == 2:
            mode = m[addr("_kiln_mode")]
            s["stoke"] = 0 if mode != 1 else 2 if m[addr("_kiln_door")] else 1
    elif stage == 3:
        s.update({f"icicle{k}": int(m[addr("_wy_ic_t") + k] > 0) for k in range(3)})
        s["surface"] = int(m[addr("_wy_mode")] == WM_CRACK)
        s["cracking"] = m[addr("_wy_t")] if s["surface"] else 0
    elif stage == 5:                      # dusk_voids.c: cracks, then a black hole
        for i in range(6):
            on = m[addr("_dv_spot") + i] < 12
            s[f"void{i}"] = m[addr("_dv_look") + i] if on else 0
    elif stage == 6:
        s["grid"] = m[addr("_sun_state") + SS_GRID]
    elif stage == 8:
        s["collapse"] = int(m[core + 21] == 1)
        s["lance"] = int(m[core + 21] > 15)      # the rifts it marked
    return s


def edges(f, stage, was, now):
    """(frame, attack, call) for what changed. A strike read as 1 -> 2, or as
    1 -> 0 for an attack that keeps only its countdown."""
    out = []
    for k, v in now.items():
        old, name = was[k], k.rstrip("0123456789")
        if v == old or name in ("clock", "well", "act", "cracking"):
            continue
        big = name in ("doom", "grid", "collapse", "web") or (name == "signature" and stage == 8)
        one_shot = name in ("lance", "icicle", "surface", "signature", "collapse", "circle")
        if name == "stoke" and old == 2:
            continue                      # the furnace door shuts
        if name == "surface" and old == 1 and (was["cracking"] < WY_CRACK - 2 or now["clock"] < 4):
            continue                      # called off: he rises without a bite,
                                          # or a new act brought him up (frost_wyrm.c)
        if name == "circle" and old == 1 and now["clock"] != 96:
            continue                      # called off
        if name == "lance" and stage == 8 and now["act"] != was["act"]:
            continue                      # called off by his Refusal (#1910)
        if v == 1:
            out.append((f, name, "wind_big" if big else "wind"))
        elif old == 1 and (v == 2 or one_shot):
            out.append((f, name, "strike_big" if big else "strike"))
    if stage != 9 and now["act"] != was["act"]:
        out.append((f, "act", "wind"))    # placed and cleared by the act change
        if stage == 0:                    # it stops a jump whose cracks showed
            out += [(g, "act", "wind") for g in range(f - CRACK - 8, f)]
    if stage == 0 and now["well"] != was["well"] and was["well"] != 0xFF:
        out.append((f - CRACK, "landing", "wind"))
        out.append((f, "landing", "strike"))
        if now["act"] in (1, 3):
            out.append((f, "ripple", "wind"))
            out.append((f + RIP_WARN, "ripple", "strike"))
    return out


def fight(stage):
    if stage == 9:
        pb = hexa.qualified_sanctum()
        core, top, frames = None, None, 2400
    else:
        pb, core = enter_boss(stage, keep_open=True)
        if stage == 2:
            kiln.fuse(pb, core, (16, 112))
        top, frames = pb.memory[core + 23], FRAMES
    left = addr("_sfx_floor_left")
    m, now, calls, want = pb.memory, [0], [], []
    for n in CALLS:
        a = addr(f"_sfx_floor_{n}")
        pb.hook_register(a >> 16, a & 0xFFFF, lambda _c, n=n: calls.append((now[0], n, m[left])), None)
    was = None
    for f in range(frames):
        now[0] = f
        if core:                          # a quarter of the fight an act
            act = f * 4 // frames
            floor = max(1, top * (4 - act) // 4 - (1 if act else 0))
            # Again halfway: a new act may have given it health back.
            m[core + 14] = floor if f % (frames // 8) == 0 else max(m[core + 14], floor)
        m[PL + 15] = 60
        m[PL + 2] = m[PL + 1] = 20
        if stage == 2 and f % 600 == 0:   # the bricks want open floor by the hero
            x = 16 if m[addr("_kiln_tx")] >= 10 else 184
            put16(pb, PL + 9, x)
            put16(pb, PL + 11, 64)
        elif stage == 5 and f % 300 == 0: # and the black holes a hero who moves
            put16(pb, PL + 9, 24 if f % 600 else 184)
            put16(pb, PL + 11, 100)
        pb.tick()
        s = state(m, stage, core)
        if was:
            want += edges(f, stage, was, s)
        was = s
    pb.stop(save=False)

    # Hit-stop and the hold of a landing move the predicted halves of a pair.
    late = {("landing", "wind"): 30, ("ripple", "strike"): 10, ("ripple", "wind"): 3}

    def called(f, n, slack=2):
        return any(abs(g - f) <= slack and c == n for g, c, _ in calls)

    fails, seen, mute = [], Counter(), Counter()
    dooms = [f for f, name, call in want if name == "doom"]
    choir = 0
    for f, name, call in want:
        if f + 60 > frames or f < 0:
            continue
        # A Doom takes the floor from every other attack on its first frame,
        # and strikes in the Collapse's place.
        if name != "doom" and any(-3 <= f - d <= 200 for d in dooms):
            continue
        # The Choir's wells show no cracks: they would tell the real stone.
        if name == "act":
            continue
        if name == "landing" and not called(f, call, late.get((name, call), 2)):
            choir += 1
            continue
        if name == "doom" and call == "strike_big" and called(f, "stop"):
            continue
        if name == "pool" and not called(f, call):
            continue                      # a relit pool, a tongue: checked below
        if name in ("doom", "grid"):
            twice = sum(abs(g - f) <= 20 and c == call for g, c, _ in calls)
            if twice > 1:
                fails.append(f"{NAMES[stage]}: frame {f}, {name} plays its {call} {twice} times")
        if called(f, call, late.get((name, call), 2)):
            seen[name] += call.startswith("strike")
            # A pulse still owed holds the wind-up at its full length: struck
            # then, nobody heard it, unless it was another attack's, begun
            # since. (The ripple comes 12 ticks behind the landing's boom.)
            if call == "strike" and name != "ripple":
                own = max((g for g, k, c in want if k == name and c == "wind" and g <= f), default=f)
                if any(abs(g - f) <= 2 and c == "strike" and t == SMALL for g, c, t in calls) and not any(
                        own + 2 < g <= f and c == "wind" for g, c, _ in calls):
                    mute[name] += 1
        else:
            fails.append(f"{NAMES[stage]}: frame {f}, {name} without its {call}")
    lands = sum(1 for _, n, c in want if n == "landing" and c == "strike")
    if stage == 0 and choir > lands:
        fails.append(f"Harkstone: {choir} of {2 * lands} landing cues are missing")
    for f, n, _ in calls:
        # A landing's wind-up is explained by a landing CRACK frames on (give
        # or take its 30 of hold), which may fall past the last frame read.
        if f + CRACK + 32 > frames:
            continue
        # A patch whose warning ends on the tick a Doom begins lands (and
        # sounds) before the Doom clears the floor in that same tick, so the
        # once-a-frame read sees it go from warning to nothing (#1910).
        if n == "strike" and any(0 <= d - f <= 1 for d in dooms):
            continue
        if n != "stop" and not any(abs(g - f) <= late.get((k, c), 2) and c == n for g, k, c in want):
            fails.append(f"{NAMES[stage]}: frame {f}, a {n} nothing explains")
    for name in seen:
        # One, or one in ten; never all of them.
        if mute[name] > max(1, seen[name] // 10) or mute[name] and mute[name] == seen[name]:
            fails.append(f"{NAMES[stage]}: {mute[name]} of {seen[name]} {name} strikes had a silent wind-up")
    for name in MUST[stage]:
        if not seen[name]:
            fails.append(f"{NAMES[stage]}: the fight never showed a {name} strike")
    return NAMES[stage], dict(seen), len(calls), fails


def broken_off(how):
    """The Sun Golem's Doom Strike lands, and a moment later he changes act or
    dies (#1902 ends the strike's flash there): one strike, no wind-up left."""
    pb, core = enter_boss(6, keep_open=True)
    m, calls = pb.memory, []
    for n in CALLS:
        a = addr(f"_sfx_floor_{n}")
        pb.hook_register(a >> 16, a & 0xFFFF, lambda _c, n=n: calls.append(n), None)
    top, hit, was, gone, over = m[core + 23], None, 0, None, 0
    for f in range(4000):
        if hit is None:                   # Act II, where his first omen comes
            m[core + 14] = max(m[core + 14], top * 5 // 8) if f % 900 else top * 5 // 8
        m[PL + 15] = 60
        m[PL + 2] = m[PL + 1] = 20
        pb.tick()
        now = m[DOOM]
        if gone is None and (m[core] != 2 or not m[core + 1] & 1):
            gone = f
        if gone is not None and f > gone + 2:
            over += m[addr("_sfx_floor_left")] > 0
        if hit is None and was == 1 and now == 2:
            hit = f
        elif hit is not None and f == hit + 3:
            at = len(calls)
            if how != "dies":
                m[core + 14] = top * 3 // 8
        elif hit is not None and f == hit + 90:
            break
        if hit is not None and f > hit + 2 and how == "dies" and m[core] == 2:
            m[core + 14] = 1              # one shot into the open heart
            golem.plant(pb, m[core + 3] | m[core + 4] << 8, m[core + 7] | m[core + 8] << 8, 200)
        was = now
    pb.stop(save=False)
    assert hit is not None, "the Sun Golem never struck"
    assert how != "dies" or gone is not None, "the Sun Golem did not die"
    last = calls[:at][-1], calls[at:].count("strike_big")
    ok = last == ("strike_big", 0) and calls[:at].count("strike_big") == calls[:at].count("wind_big")
    ok = ok and not over                  # nothing winds up over his fall
    print("ok  " if ok else "FAIL", f"the Sun Golem {how} in his strike: it sounds once {calls}, fell at {gone and gone - hit}, wind-up after it {over}", flush=True)
    return [] if ok else [f"the Sun Golem {how} in mid-strike: {calls}"]


# ------------------------------------------------------------ the sounds


def bands(a):
    x = a - a.mean()
    p = np.abs(np.fft.rfft(x * np.hanning(len(x)))) ** 2
    f = np.fft.rfftfreq(len(x), 1 / 48000)
    return p[f > 2000].sum() / p[f > 40].sum()


class Room:
    """A quiet boss arena: no music, no boss, one call at a time."""

    def __init__(self):
        self.pb, core = enter_boss(4, keep_open=True)
        self.core, self.call = core, Caller(self.pb)
        self.rec(60)

    def tick(self):
        m = self.pb.memory
        for i in range(32):
            m[EN + i * 28] = m[EN + i * 28 + 1] = 0
        m[addr("_music_playing")] = 0
        m[0xFF25] = 0x99                  # the effect channels only
        m[PL + 15] = 60
        if self.call.job is None:         # the boss's update, which is gone
            self.call.job = (addr("_sfx_floor_tick"), ())
        self.pb.tick()

    def rec(self, n):
        out = []
        for _ in range(n):
            self.tick()
            # 800 samples a frame; a 801st can be a stale one, a click in silence.
            out.append(self.pb.sound.ndarray[:800].copy())
        return np.concatenate(out).astype(float).mean(axis=1)

    def do(self, name, *args):
        self.call.job = (addr(name), args)


def sounds():
    fails = []
    r = Room()
    m = r.pb.memory
    left, hold, busy = (addr(n) for n in ("_sfx_floor_left", "_sfx_floor_hold", "_sfx_ch1_busy"))

    def check(ok, what):
        print("ok  " if ok else "FAIL", what, flush=True)
        if not ok:
            fails.append(what)

    r.rec(120)
    r.do("_sfx_floor_wind")
    small = r.rec(30)
    r.do("_sfx_floor_strike")
    small_hit = r.rec(40)
    r.do("_sfx_floor_wind_big", (120, 1))
    big = r.rec(122)
    r.do("_sfx_floor_strike_big")
    big_hit = r.rec(60)
    for name, a in (("small wind-up", small), ("small strike", small_hit),
                    ("big wind-up", big), ("big strike", big_hit)):
        hi = bands(a)
        check(np.ptp(a) > 4 and hi < 0.15, f"{name}: {100 * hi:.0f}% of it is above 2 kHz")
    for size, w, s in (("small", small, small_hit), ("big", big, big_hit)):
        check(np.ptp(s) > 1.2 * np.ptp(w), f"the {size} strike is louder than its wind-up")
    # The wind-up pulses: it falls away between its notes, to the very end.
    e = np.array([big[i:i + 480].std() for i in range(48000 * 3 // 2, 48000 * 2, 480)])
    check(e.min() < 0.7 * e.max(), f"its last pulses stay apart ({e.min():.1f} to {e.max():.1f})")

    # It waits for the ping that says a boss is open.
    r.rec(60)
    m[left] = 0
    r.do("_sfx_floor_wind")
    while not m[left]:
        r.tick()
    m[busy] = 30
    held = []
    for _ in range(26):
        r.tick()
        held.append(m[left])
    check(min(held) >= 10, "the wind-up waits while another cue holds the channel")
    r.rec(60)
    check(m[left] == 0, "and then ends by itself")

    r.do("_sfx_floor_strike_big")
    while not m[hold]:
        r.tick()
    noise = m[0xFF22]
    r.do("_boss_voice", (4, 1), (2, 1))
    r.rec(3)
    check(m[0xFF22] == noise, "a boss's shout does not cover the strike")
    r.rec(60)

    def big_wind():
        r.do("_sfx_floor_wind_big", (200, 1))
        while not m[left]:
            r.tick()
        r.rec(10)
        assert m[left] > 150

    big_wind()
    r.do("_sfx_floor_stop")
    r.rec(4)
    check(m[left] == 0, "a called-off attack ends its wind-up")
    big_wind()
    room = addr("_magic_room_serial")
    keep, m[room] = m[room], m[room] ^ 1
    r.rec(3)
    check(m[left] == 0, "leaving the arena ends it")
    m[room] = keep
    big_wind()
    hp, m[PL + 2] = m[PL + 2], 0
    r.call.job = (addr("_sfx_floor_tick"), ())
    r.pb.tick()
    r.pb.tick()
    r.pb.tick()
    check(m[left] == 0, "the hero's fall ends it")
    m[PL + 2] = hp
    r.pb.stop(save=False)
    return fails


def crack_called_off():
    """A new act lifts Rimeweaver out while the ice only begins to crack: no
    strike comes, so its wind-up must not play on (#1950)."""
    pb, core = enter_boss(3, keep_open=True)
    m, calls = pb.memory, []
    for n in CALLS:
        a = addr(f"_sfx_floor_{n}")
        pb.hook_register(a >> 16, a & 0xFFFF, lambda _c, n=n: calls.append(n), None)
    top, act, left = m[core + 23], addr("_boss_act"), addr("_sfx_floor_left")
    for f in range(4000):
        m[PL + 15] = 60
        m[PL + 2] = m[PL + 1] = 20
        m[core + 14] = max(1, top * 45 // 100)
        for k in range(3):                # an icicle would share the sound
            m[addr("_wy_ic_t") + k] = 0
        pb.tick()
        if m[act] == 2 and m[addr("_wy_mode")] == WM_CRACK and m[addr("_wy_t")] == 6:
            break
    else:
        return ["Frost Wyrm: he never cracked the ice"]
    before = m[left]
    m[core + 14] = max(1, top * 20 // 100)
    at = len(calls)
    for _ in range(4):
        pb.tick()
    sunk = m[addr("_wy_sunk")]
    pb.stop(save=False)
    if sunk or not before or "stop" not in calls[at:] or "strike" in calls[at:] or m[left]:
        return [f"Frost Wyrm: called off in the crack, sunk {sunk}, wind-up {before} -> {m[left]}, "
                f"calls {calls[at:]}"]
    return []


def main():
    stages = [int(a) for a in sys.argv[1:]] or list(range(10))
    fails = []
    if len(stages) == 10:
        fails += sounds() + broken_off("changes act") + broken_off("dies")
    if 3 in stages:
        bad = crack_called_off()
        print("ok  " if not bad else "FAIL", "Frost Wyrm: a crack called off falls silent", *bad)
        fails += bad
    with ProcessPoolExecutor(3) as pool:
        for name, seen, n, bad in pool.map(fight, stages):
            print("ok  " if not bad else "FAIL", f"{name}: {n} calls, strikes seen {seen}", flush=True)
            for b in bad[:12]:
                print("    ", b)
            fails += bad
    assert not fails, f"{len(fails)} failures"
    print("PASS: every floor attack winds up and strikes, on its own tick")


if __name__ == "__main__":
    main()
