#!/usr/bin/env python3
"""Rimeweaver's ice curtains (#1766, wyrm_volley.c), on the cart.

In all four acts, on Normal and on Easy, with the hero untouchable:
- every act throws them, two wings a wave and two waves a cycle, in its own
  styles, and only two acts add a needle;
- they start only while the wyrm idles or its eyes glide: never in the lunge's
  tell or bite, an inhale, the breath, the surfacing bite or Absolute Zero;
- each unfurls, a pair a pass (a frame can hold two passes, and a needle):
  ten at once froze the fight;
- each opens on the hero: no wing bullet leaves within the gap, which is
  wider on Easy;
- a hero-sized box walks through everything from where the hero stood, 2 px
  clear on Normal and 4 on Easy;
- none are thrown at a hero right under the mouth, except under the ice;
- every bullet deals 1; they wear the icicles' frost, except on the white ice;
- budgets: 18 hostile shots (12 on Easy), six entity slots left by every
  bullet, 10 OBJs a line and 40 in all, and a loop pass stays under 1.10 frames.

  uv run --with pyboy python scripts/test_wyrm_volley.py
"""
import math
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_boss_identity as tbi  # noqa: E402
import test_bullet_kit as tbk  # noqa: E402
from test_boss_identity import EN, PL, addr, enter_boss  # noqa: E402
from test_bullet_kit import ACT, ENT, FAILS, LFC, STYLES, check, hold, kit, walkable  # noqa: E402

MODE = addr("_wy_mode")
IDLE, GLIDE = 0, 10
NAMES = {2: "rear", 3: "bite", 6: "inhale", 8: "breath", 11: "crack", 12: "doom"}
SHOTS = os.environ.get("QUINTRA_SHOT_DIR")
WANT = [{"shard", "star", "needle"}, {"shard", "blade"}, {"star"},
        {"blade", "needle", "shard", "star"}]


def off_line(bullet, hero):
    """Degrees between a newborn bullet's heading and the line to the hero."""
    x, y, ang = bullet
    want = math.degrees(math.atan2(hero[0] - x, y - hero[1])) % 360
    return abs((ang * 11.25 - want + 180) % 360 - 180)


def fight(easy):
    pb, core = enter_boss(3, keep_open=True, clock=777, easy=easy)
    m = pb.memory
    tag = "Easy" if easy else "Normal"
    world = m[tbi.WORLD_W], m[tbi.WORLD_H]
    top = m[core + 23]
    cap, margin, open_deg = (12, 4, 35) if easy else (18, 2, 25)
    peak = line = shown = 0
    spare, held = 32, set()
    for act in range(4):
        m[core + 14] = max(1, top * (100, 70, 45, 20)[act] // 100)
        for _ in range(500):
            hold(m)
            pb.tick()
            if m[ACT] == act:
                break
        check(m[ACT] == act, f"{tag}: act {act + 1}")
        styles, born_in, rings, tight, dealt, pals = set(), {}, 0, [], set(), set()
        track, start, walks, stuck = [], None, 0, []
        wave, most = [-99, 0, None], 0        # last birth, bullets, hero
        # A curtain can be in the air already: its bullets are not born now.
        passes, frames, prev = m[LFC] | m[LFC + 1] << 8, 0, kit(m)
        for _ in range(2600):
            # Keep the act: the fight must not end or move on.
            m[core + 14] = max(1, top * (100, 70, 45, 20)[act] // 100)
            hold(m)
            before = m[LFC]
            pb.tick()
            frames += 1
            if m[LFC] == before:
                continue
            now = kit(m)
            # A slot can empty and fill again within one tick: far from where
            # its bullet was, it is a new one, perhaps not yet coloured.
            fresh = [i for i in now if i not in prev
                     or max(abs(now[i][k] - prev[i][k]) for k in (0, 1)) > 12]
            hero = m[PL + 9] + 8, m[PL + 11] + 12
            if fresh:
                mode = m[MODE]
                born_in[mode] = born_in.get(mode, 0) + len(fresh)
                wings = [i for i in fresh if STYLES[now[i][2]] != "needle"]
                # A curtain leaves a pair a pass, on one aim: judge every
                # pair by where the hero stood for the first.
                if frames - wave[0] > 8:
                    wave = [frames, 0, hero]
                wave[0], wave[1] = frames, wave[1] + len(wings)
                rings += wave[1] >= 6 and wave[1] - len(wings) < 6
                most = max(most, len(fresh))
                if len(wings) == 2:
                    cx = sum(now[i][0] for i in wings) / 2 + 3
                    cy = sum(now[i][1] for i in wings) / 2 + 3
                    tight.append(min(off_line((cx, cy, m[EN + i * ENT + 17]), wave[2])
                                     for i in wings))
                if SHOTS and len(now) >= 11:
                    os.makedirs(SHOTS, exist_ok=True)
                    pb.screen.image.resize((480, 432), 0).save(f"{SHOTS}/wyrm-{tag}-{act + 1}.png")
            for i, v in now.items():
                if i in fresh:
                    continue             # a tick can end while it is made
                styles.add(STYLES[v[2]])
                dealt.add(m[EN + i * ENT + 26])
                pals.add(v[4] & 7)
            hostile = sum(m[EN + i * ENT] == 1 and m[EN + i * ENT + 1] & 0x11 == 1
                          for i in range(32))
            peak = max(peak, hostile)
            used = {i for i in range(32) if m[EN + i * ENT + 1] & 1}
            if fresh:
                spare = min(spare, 32 - len(used) + len(used - held - set(now)))
            held, prev = used, now
            rows, n = [0] * 144, 0
            for i in range(40):
                y, x = m[0xFE00 + i * 4], m[0xFE01 + i * 4]
                if 0 < y < 160 and 0 < x < 168:
                    n += 1
                    for r in range(max(0, y - 16), min(144, y - 8)):
                        rows[r] += 1
            line, shown = max(line, max(rows)), max(shown, n)
            if now:
                start = start or (m[PL + 9] & ~1, m[PL + 11] & ~1)
                track.append([(v[0], v[1], v[5] >> 4, v[5] & 15) for v in now.values()])
            elif track:
                if len(track) > 20:
                    walks += 1
                    at = walkable(track, start, world, margin)
                    if at is not None:
                        stuck.append((len(track), at))
                track, start = [], None
        what = f"{tag} act {act + 1}"
        check(styles == WANT[act] and rings >= 3,
              f"{what}: {rings} pairs of wings, {sorted(styles)}")
        bad = {NAMES.get(k, k): v for k, v in born_in.items() if k not in (IDLE, GLIDE)}
        check(not bad, f"{what}: none start in a tell or an omen {bad}")
        check(tight and min(tight) >= open_deg,
              f"{what}: every pair opens {min(tight or [0]):.0f} degrees or more each side of the hero")
        check(most <= 5, f"{what}: at most {most} bullets start in a frame")
        check(walks >= 3 and not stuck, f"{what}: a hero walks through all {walks} curtains, "
              f"{margin} px clear {stuck}")
        check(dealt == {1}, f"{what}: every bullet deals 1 {dealt}")
        check((2 in pals) == (act != 2) and (act == 2 or pals == {2}),
              f"{what}: {'its own colours on the white ice' if act == 2 else 'frost'} {pals}")
        rate = frames / ((m[LFC] | m[LFC + 1] << 8) - passes & 0xFFFF)
        # Main reads 1.01 to 1.02 without the curtains.
        check(rate < 1.10, f"{what}: {rate:.3f} frames a pass")
    check(10 <= peak <= cap, f"{tag}: at most {peak} hostile shots at once (cap {cap})")
    check(spare >= 6, f"{tag}: every bullet leaves {spare} entity slots free")
    check(line <= 10 and shown <= 40, f"{tag}: {line} OBJs a line, {shown} in all")
    pb.stop(save=False)


def under_the_jaws():
    """A hero held by the mouth gets no curtain, one held away from it does."""
    pb, core = enter_boss(3, keep_open=True, clock=777)
    m = pb.memory
    tx, ty = addr("_wy_tx"), addr("_wy_ty")
    for where, dx, want in (("under the jaws", 0, False), ("out on the ice", 1, True)):
        # A curtain is aimed at its start and thrown over 20 passes: let one
        # aimed before the hero stood here finish first.
        born, prev = 0, set(kit(m))
        for f in range(960):
            m[core + 14] = m[core + 23]
            hold(m)
            if m[MODE] == IDLE:
                x, y = m[tx] * 8 + 32, m[ty] * 8 + 60
                if dx:
                    x, y = (24 if x > 104 else 184), 104
                tbk.put(m, PL + 9, x)
                tbk.put(m, PL + 11, y)
            pb.tick()
            now = set(kit(m))
            born += len(now - prev) if f >= 60 else 0
            prev = now
        check(bool(born) == want, f"a hero {where}: {born} bullets")
    pb.stop(save=False)


def main():
    under_the_jaws()
    fight(False)
    fight(True)
    if FAILS:
        sys.exit(f"[wyrm-volley] FAIL {len(FAILS)}: {FAILS}")
    print("[wyrm-volley] PASS ice curtains every cycle, open on the hero, "
          "none in a tell, inside the budgets")


if __name__ == "__main__":
    main()
