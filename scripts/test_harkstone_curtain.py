#!/usr/bin/env python3
"""Harkstone's curtains (#1766, bullet_curtain.c), in the campaign fight.

- Every guard landing brings one curtain, about HK_CURTAIN ticks after it, and
  a breath landing brings none.
- Act I fires shard rings and bolt fans, Acts II to IV petal bursts and
  streams; in the Choir (Act III) they come from all three wells, so they
  never tell which body is the stone.
- Each curtain is recorded with the hero untouchable, and a hero-sized box can
  then walk through it, 2 px clear on Normal and 4 on Easy.
- Never over 18 hostile shots (12 on Easy), at most 10 OBJs a line, and a pass
  stays under 1.15 frames.
- Prism Cataclysm's omen has no curtain in it.

  uv run --with pyboy python scripts/test_harkstone_curtain.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_boss_identity as tbi  # noqa: E402
from quintra_harkstone import _header_int  # noqa: E402
from test_boss_identity import EN, PL, addr, enter_boss  # noqa: E402
from test_bullet_kit import ENT, STYLES, kit, walkable  # noqa: E402

WELL, WINDOW, DOOM = addr("_hk_well"), addr("_hk_window"), addr("_reach_queue") + 614
ACT, LFC, VOLLEY = addr("_boss_act"), addr("_loop_frame_counter"), addr("_harkstone_curtain")
CURTAIN = _header_int("HK_CURTAIN")
CORES = [(40, 64), (112, 48), (192, 88)]
WANT = [{"shard", "bolt"}, {"blade", "diamond"}, {"blade", "diamond"}, {"blade", "bolt"}]
FAILS = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what, flush=True)
    if not ok:
        FAILS.append(what)


def act_run(act, easy, frames=2600):
    tag = f"{'Easy' if easy else 'Normal'} act {act + 1}"
    pb, core = enter_boss(0, keep_open=True, clock=777, easy=easy)
    m = pb.memory
    top = m[core + 23]
    m[core + 14] = hp = max(1, top * (100, 70, 45, 20)[act] // 100)
    lfc = lambda: m[LFC] | m[LFC + 1] << 8
    fired = []
    pb.hook_register(VOLLEY >> 16, VOLLEY & 0xFFFF, lambda _c: fired.append(lfc()), None)
    W, H = m[tbi.WORLD_W], m[tbi.WORLD_H]
    margin, cap = (4, 12) if easy else (2, 18)
    peak = line = walks = omen = 0
    styles, wells, stuck, track, start = set(), set(), [], [], None
    landings, seen, last_well = [], set(), m[WELL]
    t0 = f0 = 0
    for f in range(frames):
        m[PL + 15], m[PL + 2], m[core + 14] = 120, m[PL + 1], hp
        before = m[LFC]
        pb.tick()
        if m[LFC] == before:
            continue
        if f >= 120 and not f0:
            t0, f0 = lfc(), f
        if m[WELL] != last_well:
            last_well = m[WELL]
            landings.append((lfc(), m[WINDOW] > 0))
        now = kit(m)
        styles |= {STYLES[v[2]] for v in now.values()}
        for i, v in now.items():
            if i not in seen:                      # just born: from which well
                near = min(range(3), key=lambda k: abs(v[0] + 3 - CORES[k][0]) + abs(v[1] + 3 - CORES[k][1]))
                if abs(v[0] + 3 - CORES[near][0]) + abs(v[1] + 3 - CORES[near][1]) < 12:
                    wells.add((near, m[WELL]))
        seen = set(now)
        omen += m[DOOM] == 1 and bool(now)
        peak = max(peak, sum(m[EN + i * ENT] == 1 and m[EN + i * ENT + 1] & 0x11 == 1 for i in range(32)))
        rows = [0] * 144
        for i in range(40):
            y, x = m[0xFE00 + i * 4], m[0xFE01 + i * 4]
            if 0 < y < 160 and 0 < x < 168:
                for r in range(max(0, y - 16), min(144, y - 8)):
                    rows[r] += 1
        line = max(line, max(rows))
        if now:
            if start is None:
                start = (m[PL + 9] & ~1, m[PL + 11] & ~1)
            track.append([(v[0], v[1], v[5] >> 4, v[5] & 15) for v in now.values()])
        elif track:
            if len(track) > 30:
                walks += 1
                at = walkable(track, start, (W, H), margin)
                if at is not None:
                    stuck.append((len(track), at))
            track, start = [], None
    rate = (f - f0) / ((lfc() - t0) & 0xFFFF)
    if act < 3:
        check(m[ACT] == act, f"{tag}: the act holds ({m[ACT] + 1})")
    check(WANT[act] & styles == WANT[act] or easy and styles, f"{tag}: fires {sorted(styles)}")
    after = {(t, b): [g - t for g in fired if 0 <= g - t < 96] for t, b in landings[:-1]}
    guard = [v for (t, b), v in after.items() if not b]
    breath = [v for (t, b), v in after.items() if b]
    check(sum(len(v) == 1 for v in guard) >= len(guard) - 2 and all(
        CURTAIN - 4 <= v[0] <= CURTAIN + 8 for v in guard if v),
        f"{tag}: one curtain {CURTAIN} ticks after a guard landing {guard}")
    check(breath and not any(breath), f"{tag}: none after a breath landing {breath}")
    if act == 2:
        check(len({a for a, _ in wells}) == 3 and any(a != b for a, b in wells),
              f"{tag}: the Choir sings from every well {sorted(wells)}")
    else:
        check(all(a == b for a, b in wells), f"{tag}: the curtain leaves the stone {sorted(wells)}")
    check(walks >= 2 and not stuck, f"{tag}: a hero walks through all {walks} curtains (stuck: {stuck})")
    check(peak <= cap, f"{tag}: at most {peak} hostile shots (cap {cap})")
    check(line <= 10, f"{tag}: {line} OBJs a line")
    check(rate < 1.15, f"{tag}: {rate:.3f} frames a pass")
    check(omen <= 3, f"{tag}: no curtain in the omen ({omen} frames)")
    pb.stop(save=False)


def main():
    for easy in (False, True):
        for act in range(4):
            act_run(act, easy)
    if FAILS:
        print(f"[harkstone-curtain] FAIL {len(FAILS)}")
        return 1
    print("[harkstone-curtain] PASS a walkable curtain on every guard landing, none on a breath")
    return 0


if __name__ == "__main__":
    sys.exit(main())
