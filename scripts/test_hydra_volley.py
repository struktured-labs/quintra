#!/usr/bin/env python3
"""The Blood Hydra's curtains (#1766, hydra_volley.c), on the cart.

In each of the four acts, on Normal and Easy, with the hero untouchable:
- the act shows its own mix of bullet-kit styles, and each beat in turn;
- a hero-sized box can walk through every curtain from where the hero stood,
  2 px clear on Normal and 4 on Easy (test_bullet_kit's walk);
- at most 18 hostile shots (12 on Easy), 6 entity slots left by every bullet,
  at most 10 OBJs a line and 40 in all, and most of the bullets are drawn;
- a loop pass stays under 1.10 frames;
- no head spits point-blank;
- Bloodtide's omen has no bullets, and none come out of it early;
- every bullet deals 1, and stands off the arena floor by 25 CIELAB.

  uv run --with pyboy python scripts/test_hydra_volley.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_boss_identity as tbi  # noqa: E402
from test_boss_identity import EN, PL, addr, enter_boss  # noqa: E402
from test_bullet_kit import STYLES, hold, kit, put, walkable  # noqa: E402

ENT = 28
LFC, ACT = addr("_loop_frame_counter"), addr("_boss_act")
FORCE, DOOM = addr("_hb_force"), addr("_reach_queue") + 614
HEADS = addr("_reach_queue") + 646           # spawn_reach.h SCRATCH_GOLEM
OBJ_PAL = addr("_palette_obj_shadow")
WANT = [{1, 2, 5}, {1, 2, 4}, {2, 5, 6}, {3, 5, 7}]     # styles the act fires
FLOOR = ((3, 4, 7), (6, 7, 10), (12, 13, 16))           # boss_arena_floor_palette
FAILS = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what, flush=True)
    if not ok:
        FAILS.append(what)


CAMERA = addr("_room_camera_x")


def lab(c):
    v = [((u + 0.055) / 1.055) ** 2.4 if u > 0.04045 else u / 12.92 for u in (k / 31 for k in c)]
    x = (0.4124 * v[0] + 0.3576 * v[1] + 0.1805 * v[2]) / 0.95047
    y = 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]
    z = (0.0193 * v[0] + 0.1192 * v[1] + 0.9505 * v[2]) / 1.08883
    f = lambda t: t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116
    return 116 * f(y) - 16, 500 * (f(x) - f(y)), 200 * (f(y) - f(z))


def stands_off(m, pal):
    """The bullet palette's brightest colour against every floor tone."""
    c = [m[OBJ_PAL + pal * 8 + k] for k in range(8)]
    cols = [c[k] | c[k + 1] << 8 for k in (2, 4, 6)]
    cols = [(v & 31, v >> 5 & 31, v >> 10 & 31) for v in cols]
    far = lambda a, b: sum((p - q) ** 2 for p, q in zip(lab(a), lab(b))) ** 0.5
    return max(min(far(k, f) for f in FLOOR) for k in cols)


def fight(easy, stage=7, force=FORCE, want=WANT, spots=((104, 104), (48, 96)), skip=(), deals=1,
          pace=1.10, drawn_min=0.85):
    """The four acts of a kit boss (test_unnamer_volley and test_briar_volley use it too): `want`
    the styles of each act, `spots` where the hero stands, `skip` the styles
    Easy's lower cap may leave out, `pace` the frames a pass may take (one, or
    one an act), `drawn_min` the share of bullets drawn."""
    pb, core = enter_boss(stage, keep_open=True, clock=777, easy=easy)
    m = pb.memory
    m[force] = 0xFF                          # the volleys alone, no Doom
    tag, cap, margin = ("Easy", 12, 4) if easy else ("Normal", 18, 2)
    top = m[core + 23]
    W, H = m[tbi.WORLD_W], m[tbi.WORLD_H]
    for act in range(4):
        m[core + 14] = max(1, top * (100, 70, 45, 20)[act] // 100)
        for _ in range(90):
            hold(m)
            pb.tick()
        # Two places a hero really stands: under the heart and out to a side.
        stuck, walks, seen, born = [], 0, set(), []
        peak = line = shown = drawn = live_n = frames = 0
        spare, first = 32, m[LFC] | m[LFC + 1] << 8
        held, fresh, had = set(kit(m)), set(), set(range(32))
        for spot in spots:
            track, begun = [], None
            for _ in range(1100):
                hold(m)
                put(m, PL + 9, spot[0])
                put(m, PL + 11, spot[1])
                before = m[LFC]
                pb.tick()
                frames += 1
                if m[LFC] == before:
                    continue
                ram = m[EN:EN + 32 * ENT]
                now = kit(m, ram)
                # A pass late: a frame can end in the middle of a spawn.
                for i in fresh & set(now):
                    born.append((now[i][2], now[i][0], now[i][1], ram[i * ENT + 26], now[i][4] & 7))
                hostile = sum(ram[i * ENT] == 1 and ram[i * ENT + 1] & 0x11 == 1
                              for i in range(32))
                peak = max(peak, hostile)
                # Sparks and other shots may use the six slots a bullet leaves,
                # so one that came in the same frame counts as free.
                used = {i for i in range(32) if ram[i * ENT + 1] & 1}
                if set(now) - held:
                    spare = min(spare, 32 - len(used) + len(used - had - set(now)))
                had = used
                fresh, held = set(now) - held, set(now)
                seen |= {v[2] for i, v in now.items() if i not in fresh}
                ends, n, tiles = [0] * 151, 0, 0
                oam = m[0xFE00:0xFEA0]
                for i in range(40):
                    y, x, t, p = oam[i * 4:i * 4 + 4]
                    if 0 < y < 160 and 0 < x < 168:
                        n += 1
                        tiles += (p & 8 and (23 <= t <= 25 or 30 <= t <= 39)) > 0 \
                            or (not p & 8 and 210 <= t <= 213) * 0.25
                        if y > 8:
                            ends[y - 9] += 1       # its last line
                # A line holds what ends on it or within the seven below.
                line = max(line, max(sum(ends[r:r + 8]) for r in range(144)))
                shown = max(shown, n)
                cam = m[CAMERA]
                on = sum(-4 < v[0] - cam < 156 and v[1] < 140 for v in now.values())
                live_n += on
                drawn += min(tiles, on)
                if now:
                    if begun is None:
                        begun = spot
                    track.append([(v[0], v[1], v[5] >> 4, v[5] & 15) for v in now.values()])
                if track and (not now or len(track) > 260):
                    if len(track) > 30:
                        walks += 1
                        at = walkable(track, begun, (W, H), margin)
                        if at is not None:
                            stuck.append((spot, len(track), at))
                    track, begun = [], None
        rate = frames / ((m[LFC] | m[LFC + 1] << 8) - first & 0xFFFF)
        name = f"{tag} act {act + 1}"
        check(m[ACT] == act, f"{name}: the act is on")
        check(want[act] <= seen | (set(skip) if easy else set()),
              f"{name}: fires {[STYLES[k] for k in sorted(seen)]}, {len(born)} bullets")
        check(walks >= 4 and not stuck, f"{name}: a hero walks through all {walks} curtains with "
              f"{margin} px to spare (stuck: {stuck})")
        check(8 <= peak <= cap and spare >= 6, f"{name}: {peak} hostile shots at most, "
              f"{spare} slots left by a bullet")
        check(line <= 10 and shown <= 40, f"{name}: {line} OBJs a line, {shown} in all")
        check(drawn >= drawn_min * live_n, f"{name}: {100 * drawn / max(1, live_n):.0f}% of the bullets drawn")
        check(rate < (pace[act] if isinstance(pace, tuple) else pace), f"{name}: {rate:.3f} frames a pass")
        check(all(b[3] == deals for b in born), f"{name}: every bullet deals {deals}")
        worst = min((stands_off(m, p), p) for p in {b[4] for b in born})
        check(worst[0] >= 25, f"{name}: the dimmest bullet stands {worst[0]:.0f} CIELAB off the floor")
    pb.stop(save=False)


def point_blank():
    pb, core = enter_boss(7, keep_open=True, clock=777)
    m = pb.memory
    m[FORCE] = 0xFF
    near, spat, held = [], 0, set()
    for _ in range(3000):
        hold(m)
        # Always by the middle head.
        put(m, PL + 9, m[HEADS + 4] - 16)
        put(m, PL + 11, min(112, m[HEADS + 5] + 18))
        pb.tick()
        now = kit(m)
        for i in set(now) - held:
            if now[i][2] == 1:                    # a bolt
                spat += 1
                dx = now[i][0] + 3 - m[PL + 9] - 8
                dy = now[i][1] + 3 - m[PL + 11] - 12
                near.append(max(abs(dx), abs(dy)))
        held = set(now)
    check(spat >= 4 and min(near) >= 30, f"{spat} bolts, none born nearer than {min(near, default=0):.0f} px")
    pb.stop(save=False)


def bloodtide():
    pb, core = enter_boss(7, keep_open=True, clock=777)
    m = pb.memory
    m[core + 14] = m[core + 23] * 45 // 100
    for _ in range(400):                          # until the hose is running
        hold(m)
        pb.tick()
        if m[addr("_kit_stream")] > 4 and len(kit(m)) > 3:
            break
    running = m[addr("_kit_stream")]
    m[FORCE] = 1
    omen = most = 0
    for _ in range(420):
        hold(m)
        pb.tick()
        if m[DOOM] == 1:
            omen += 1
            if omen > 2:
                most = max(most, len(kit(m)))
        elif omen:
            break
    check(running and omen > 100 and most == 0,
          f"Bloodtide cuts a running hose ({running} left): {most} bullets in {omen} frames of omen")
    pb.stop(save=False)


def main():
    fight(False)
    fight(True, skip=(0, 5))
    point_blank()
    bloodtide()
    if FAILS:
        print(f"[hydra-volley] FAIL {len(FAILS)}")
        return 1
    print("[hydra-volley] PASS four acts, walkable, inside every budget; no bullets in the omen")
    return 0


if __name__ == "__main__":
    sys.exit(main())
