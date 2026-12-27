#!/usr/bin/env python3
"""The Sun Golem's rays and sun shards (#1766, golem_volley.c), on the cart.

In each of the four acts, on Normal and Easy, with the hero untouchable:
- the act shows its own mix of bullet-kit styles, and each beat in turn;
- a hero-sized box can walk through every curtain from where the hero stood,
  2 px clear on Normal and 4 on Easy (test_bullet_kit's walk);
- at most 18 hostile shots (12 on Easy), at most 10 OBJs a line and 40 in all
  beside the fists, and most of the bullets are drawn;
- a beat starts only while at most one fist is off its rest, and the fists go
  on attacking;
- a loop pass stays under 1.10 frames, and every bullet deals 1.
No beat starts while a Solar Judgment or the giant fist is called for or on,
and a hose already running stops.

Prints a table. Saves tmp/golem-volley-*.png.
Run: PYTHONPATH=scripts/quintra_sitecustomize \\
     uv run --with pyboy --with pillow python scripts/test_golem_volley.py
"""
import re
from pathlib import Path

import test_boss_identity as tbi
import test_bullet_kit as K
import test_sun_golem as T
from test_boss_identity import EN, PL, addr, enter_boss, put16

ROOT = Path(__file__).resolve().parent.parent
SRC = (ROOT / "src/game/golem_volley.c").read_text()
FUSE = (ROOT / "src/game/golem_fuse.h").read_text()
SS = {k: int(v) for k, v in re.findall(r"#define SS_(\w+)\s+(\d+)", FUSE)}
KIT = K.STYLES
BEATS = [r.split(",") for r in re.findall(r"\{ (KIT_[^}]*) \}", SRC)]
STYLE = [KIT.index(re.match(r"KIT_(\w+)", b[0]).group(1).lower()) for b in BEATS]
FISTS = addr("_reach_queue") + 646
LFC, FUSE_ON, STREAM = addr("_loop_frame_counter"), addr("_sg_fuse"), addr("_kit_stream")
SPOTS = ((104, 104), (40, 88), (66, 26))        # the last beside the statue
FAILS = []


def check(ok, what):
    if not ok:
        FAILS.append(what)
        print("FAIL", what, flush=True)


def states(m):
    """Each fist's: 0 at rest, 2 dropping, 5 sweeping (golem_huge.h)."""
    n = m[T.SUN + SS["FISTS"]]
    return [m[(FISTS if k < 2 else T.SUN + SS["FIST2"]) + (k & 1) * 5 + 3] & 0x7F for k in range(n)]


def moving(m):
    return sum(s != 0 for s in states(m))


def quiet(pb):
    """Fists and bullets only: no Judgment, no fusion, no grid or meteor."""
    T.calm(pb)
    put16(pb, T.SUN + SS["FUSE_CD"], 600)


def acts(easy):
    pb, boss = enter_boss(6, keep_open=True, clock=777, easy=easy)
    m = pb.memory
    tag, cap, margin = ("Easy", 12, 4) if easy else ("Normal", 18, 2)
    W, H = m[tbi.WORLD_W], m[tbi.WORLD_H]
    T.run(pb, 20, quiet)
    for act in range(4):
        if act:
            T.to_act(pb, boss, act)
        T.run(pb, 200, quiet)
        name = f"{tag} act {act + 1}"
        seen, starts, stuck, walks = set(), [], [], 0
        peak = line = shown = drawn = due = frames = 0
        first, held, beat, pic = m[LFC] | m[LFC + 1] << 8, set(K.kit(m)), m[boss + 22], 0
        deals, hurts, blows, fists = set(), {}, 0, states(m)
        for spot in SPOTS:
            track = []
            for _ in range(1100 if spot[1] > 60 else 500):
                quiet(pb)
                put16(pb, PL + 9, spot[0])
                put16(pb, PL + 11, spot[1])
                before, busy = m[LFC], moving(m)
                pb.tick()
                frames += 1
                if m[LFC] == before:
                    continue
                now = K.kit(m)
                if m[boss + 22] != beat:
                    beat = m[boss + 22]
                    starts.append(min(busy, moving(m)))
                fists, was = states(m), fists
                blows += sum(s in (2, 5) and s != p for s, p in zip(fists, was))
                seen |= {v[2] for i, v in now.items() if i in held}
                # Read twice alike: a slot freed and filled in one pass can be
                # seen before the new bullet's damage is written.
                was_hurts, hurts = hurts, {i: m[EN + i * 28 + 26] for i in now}
                deals |= {d for i, d in hurts.items() if was_hurts.get(i) == d}
                held = set(now)
                hostile = sum(m[EN + i * 28] == 1 and m[EN + i * 28 + 1] & 0x11 == 1 for i in range(32))
                peak = max(peak, hostile)
                rows, n, tiles = [0] * 144, 0, 0
                for i in range(40):
                    y, x, t, p = (m[0xFE00 + i * 4 + k] for k in range(4))
                    if 0 < y < 160 and 0 < x < 168:
                        n += 1
                        tiles += 1 if p & 8 and (23 <= t <= 25 or 30 <= t <= 39) else \
                            0.25 if not p & 8 and 210 <= t <= 213 else 0
                        for r in range(max(0, y - 16), min(144, y - 8)):
                            rows[r] += 1
                line, shown = max(line, max(rows)), max(shown, n)
                cx, cy = m[addr("_room_camera_x")], m[addr("_room_camera_y")]
                on = sum(-4 < v[0] - cx < 156 and -4 < v[1] - cy < 132 for v in now.values())
                due, drawn = due + on, drawn + min(tiles, on)
                if len(now) > pic and not easy:
                    pic = len(now)
                    pb.screen.image.save(ROOT / "tmp" / f"golem-volley-{act + 1}.png")
                if now:
                    track.append([(v[0], v[1], v[5] >> 4, v[5] & 15) for v in now.values()])
                if track and (not now or len(track) > 260):
                    if len(track) > 30:
                        walks += 1
                        at = K.walkable(track, spot, (W, H), margin)
                        if at is not None:
                            stuck.append((spot, len(track), at))
                    track = []
        rate = frames / ((m[LFC] | m[LFC + 1] << 8) - first & 0xFFFF)
        want = set(STYLE[act * 4:act * 4 + 4])
        print(f"  {name}: {[KIT[k] for k in sorted(seen)]}, {len(starts)} beats, {walks} curtains, {blows} blows, "
              f"{peak} shots, line {line}, OBJ {shown}, drawn {100 * drawn / max(1, due):.0f}%, "
              f"{rate:.3f} frames a pass", flush=True)
        check(want <= seen, f"{name}: never fired {[KIT[k] for k in want - seen]}")
        check(len(starts) >= 8, f"{name}: only {len(starts)} beats in 2700 frames")
        check(max(starts, default=0) <= 1, f"{name}: a beat with {max(starts, default=0)} fists moving")
        check(walks >= 3 and not stuck, f"{name}: {walks} curtains, no way through {stuck}")
        check(blows >= 5, f"{name}: only {blows} blows in 2700 frames")
        check(peak <= cap, f"{name}: {peak} hostile shots")
        check(line <= 10 and shown <= 40, f"{name}: {line} OBJs a line, {shown} in all")
        check(drawn >= 0.85 * due, f"{name}: {100 * drawn / max(1, due):.0f}% of the bullets drawn")
        check(rate < 1.10, f"{name}: {rate:.3f} frames a pass")
        check(deals == {1}, f"{name}: bullets deal {deals}")
    pb.stop(save=False)


def stands():
    """A hero who stands still is safe from every fan of the wide kind (step
    4), beside the statue as well as far off: kit_aim's error included."""
    pb, boss = enter_boss(6, keep_open=True, clock=777)
    m = pb.memory
    T.run(pb, 20, quiet)
    wide = [k for k, b in enumerate(BEATS) if int(b[2]) == 4 and int(b[1]) % 2 == 0]
    hit, fans = [], 0
    for act in range(4):
        if act:
            T.to_act(pb, boss, act)
        for x, y in ((66, 20), (146, 30), (104, 72), (178, 96)):
            bx = T.box_x(pb) * 8                     # it walks in Act IV
            if y < 72 and bx - 14 < x < bx + T.GH_W * 8 - 2:
                continue                             # inside the statue
            for k in (k for k in wide if k // 4 == act):
                for _ in range(700):                 # the last one is gone
                    quiet(pb)
                    m[boss + 18] = 60
                    pb.tick()
                    if not K.kit(m) and not moving(m):
                        break
                m[boss + 22] = k % 4
                touched = seen = 0
                for f in range(200):
                    quiet(pb)
                    put16(pb, PL + 9, x)
                    put16(pb, PL + 11, y)
                    m[T.SUN + T.SS["WALK_T"]] = 200     # or it walks over the spot
                    if f == 0:
                        m[boss + 18] = 1
                    elif m[boss + 18] > 20:      # it fired: no second one
                        m[boss + 18] = 60
                    pb.tick()
                    now = K.kit(m)
                    seen = max(seen, len(now))
                    touched += any(v[0] + 5 > x + 5 and v[0] < x + 11 and v[1] + 5 > y + 9 and v[1] < y + 15
                                   for v in now.values())
                fans += seen >= 3
                if touched:
                    hit.append((act + 1, k % 4, (x, y)))
    print(f"  standing still: {fans} wide fans, hit by {hit}")
    check(fans >= 14 and not hit, f"wide fans meet a hero who stands still: {hit} of {fans}")
    pb.stop(save=False)


def called():
    """A hose stops for a Judgment and for the fusion, and no beat starts."""
    for act, what in ((2, "Judgment"), (3, "fusion")):
        pb, boss = enter_boss(6, keep_open=True, clock=777)
        m = pb.memory
        T.run(pb, 20, quiet)
        T.to_act(pb, boss, act)
        T.run(pb, 120, quiet)
        # A hose is running.
        m[STREAM:STREAM + 7] = [14, 8, 4, 12, 2, 1, KIT.index("diamond")]
        T.run(pb, 30, quiet)
        check(m[STREAM] and K.kit(m), f"{what}: no hose to stop")
        on = (lambda: m[T.SG["mode"]] == 1) if act == 2 else (lambda: m[FUSE_ON] != 0)

        def call(pb):
            T.hold(pb)
            put16(pb, T.SUN + T.SS["MET_CD"], 600)
            put16(pb, T.SUN + T.SS["GRID_CD"], 600)
            if act == 2:
                put16(pb, T.SUN + T.SS["SINCE"], 1300)
            else:
                put16(pb, T.SUN + T.SS["SINCE"], 0)
                put16(pb, T.SUN + SS["FUSE_CD"], 0)
        check(T.until(pb, on, 900, call), f"the {what} never came")
        born, held, ticks = 0, set(K.kit(m)), 0
        while on() and ticks < 200:
            T.hold(pb)
            pb.tick()
            ticks += 1
            now = set(K.kit(m))
            born += len(now - held)
            held = now
        check(ticks > 60 and born == 0 and not m[STREAM],
              f"{what}: {born} bullets born in its {ticks} frames, hose {m[STREAM]}")
        print(f"  {what}: {born} bullets in {ticks} frames")
        pb.stop(save=False)


def main():
    (ROOT / "tmp").mkdir(exist_ok=True)
    assert len(BEATS) == 16, len(BEATS)
    acts(False)
    acts(True)
    stands()
    called()
    print(f"[golem-volley] {'FAIL ' + str(len(FAILS)) if FAILS else 'PASS'}")
    return 1 if FAILS else 0


if __name__ == "__main__":
    raise SystemExit(main())
