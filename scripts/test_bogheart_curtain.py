#!/usr/bin/env python3
"""Bogheart's curtains (#1766, bullet_curtain.c), in the campaign fight.

- The heart pumps a curtain on every thump of an act on Normal (#1823) but
  those of a root web (#1905), on every other one on Easy, in Boss Rush and on the descent, and only as its
  valve shuts, so a hero under the open valve is never shot in the face.
- Two kinds take turns. Act I: diamonds, bolts at the hero. Act II: blades, a
  spore that splits. Act III: diamonds, a double helix of stars. Act IV:
  blades, two sweeping arms of bolts.
- Each spell of bullets is recorded with the hero untouchable, and a
  hero-sized box can then walk through it, 2 px clear on Normal, 4 on Easy.
- Never over 18 hostile shots (12 on Easy), at most 10 OBJs a line, a pass
  under 1.10 frames, and nothing fired in Swallow's omen.

  uv run --with pyboy python scripts/test_bogheart_curtain.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_boss_identity as tbi  # noqa: E402
from test_boss_identity import EN, PL, addr, enter_boss  # noqa: E402
from test_bullet_kit import ENT, STYLES, kit, walkable  # noqa: E402

DOOM, ACT, LFC = addr("_reach_queue") + 614, addr("_boss_act"), addr("_loop_frame_counter")
CURTAIN, OPEN = addr("_kit_curtain"), addr("_bog_open")
ROOTS, ROOTS_DUE = addr("_br_stage"), addr("_bog_roots_due")
MODE, BM_SWELL, BM_SLACK, BM_REST = addr("_bog_mode"), 1, 2, 0
HEART = (112, 64)
BODY = (72, 16, 152, 72)          # bogheart.h: 10x7 tiles at (9, 2)
ODD = [{"diamond", "bolt"}, {"blade", "orb"}, {"diamond", "star"}, {"blade", "bolt"}]
FAILS = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what, flush=True)
    if not ok:
        FAILS.append(what)


def act_run(act, easy, frames=2400):
    tag = f"{'Easy' if easy else 'Normal'} act {act + 1}"
    pb, core = enter_boss(4, keep_open=True, clock=777, easy=easy)
    m = pb.memory
    top = m[core + 23]
    hp = max(1, top * (100, 70, 45, 20)[act] // 100)
    lfc = lambda: m[LFC] | m[LFC + 1] << 8
    fired = []                                     # (act, valve open) of each
    pb.hook_register(CURTAIN >> 16, CURTAIN & 0xFFFF,
                     lambda _c: fired.append((m[ACT], m[OPEN])), None)
    margin, cap = (4, 12) if easy else (2, 18)
    peak = line = walks = omen = 0
    kinds, near, fresh = set(), 0, []
    born, seen, stuck, track, start = [], set(), [], [], None
    t0 = f0 = beats = webbed = 0
    mode = m[MODE]
    for f in range(frames):
        m[PL + 15], m[PL + 2], m[core + 14] = 120, m[PL + 1], hp
        before, due_was = m[LFC], m[ROOTS_DUE]
        pb.tick()
        beats += mode == BM_SWELL and m[MODE] == BM_SLACK
        # The valve shuts while the web is on the floor: no curtain.
        webbed += mode == BM_SLACK and m[MODE] == BM_REST and (
            1 <= m[ROOTS] <= 4 or m[ROOTS_DUE] or due_was)
        mode = m[MODE]
        if m[ACT] != act:
            webbed = 0
            beats, seen, fresh = 0, set(kit(m)), []
            continue
        if m[LFC] == before:
            continue
        if not f0:
            t0, f0 = lfc(), f
        now = kit(m)
        # A frame can end while a bullet is being made, its style not yet
        # written (0, a needle): read the style one pass later.
        kinds.update(STYLES[now[i][2]] for i in fresh if i in now)
        fresh = []
        for i, v in now.items():
            if i in seen:
                continue
            half = 8 if v[2] >= 6 else 3
            off = max(abs(v[0] + half - HEART[0]), abs(v[1] + half - HEART[1]))
            if off < 14:
                born.append(off)
                fresh.append(i)
                near += m[OPEN] > 0
                omen += m[DOOM] == 1
        seen = set(now)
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
        if track and (not now or len(track) > 700):
            if len(track) > 30:
                walks += 1
                at = walkable(track, start, (m[tbi.WORLD_W], m[tbi.WORLD_H]), margin, BODY)
                if at is not None:
                    stuck.append((len(track), at))
            track, start = [], None
    rate = (f - f0) / ((lfc() - t0) & 0xFFFF)
    check(beats >= 6, f"{tag}: {beats} thumps")
    check(len(born) >= 20, f"{tag}: {len(born)} bullets left the heart")
    mine = [f for f in fired if f[0] == act]
    check(kinds == ODD[act], f"{tag}: pumps {sorted(kinds)}")
    due = beats // 2 if easy else beats - webbed
    check(webbed >= 1, f"{tag}: the roots take the place of {webbed}")
    check(due - (3 if easy else 1) <= len(mine) <= due + 2,
          f"{tag}: {len(mine)} curtains, {'every other' if easy else 'every'} thump")
    check(not any(f[1] for f in mine) and not near,
          f"{tag}: none while the valve is open ({near} bullets)")
    check(walks >= 2 and not stuck, f"{tag}: a hero walks through all {walks} spells (stuck: {stuck})")
    check(peak <= cap, f"{tag}: at most {peak} hostile shots (cap {cap})")
    check(line <= 10, f"{tag}: {line} OBJs a line")
    check(rate < 1.10, f"{tag}: {rate:.3f} frames a pass")
    check(not omen, f"{tag}: nothing is pumped in the omen ({omen})")
    pb.stop(save=False)


def slow_run(name, rush=0, beaten=4):
    """Act I on Normal outside the campaign: every other thump, as on Easy."""
    pb, core = enter_boss(4, keep_open=True, clock=777)
    m = pb.memory
    m[addr("_rush_state")], m[tbi.RS + 11] = rush, beaten
    hp, fired, beats, webbed, mode = m[core + 14], [], 0, 0, m[MODE]
    pb.hook_register(CURTAIN >> 16, CURTAIN & 0xFFFF, fired.append, None)
    for _ in range(1500):
        m[PL + 15], m[PL + 2], m[core + 14] = 120, m[PL + 1], hp
        due_was = m[ROOTS_DUE]
        pb.tick()
        beats += mode == BM_SWELL and m[MODE] == BM_SLACK
        webbed += mode == BM_SLACK and m[MODE] == BM_REST and (
            1 <= m[ROOTS] <= 4 or m[ROOTS_DUE] or due_was)
        mode = m[MODE]
    pb.stop(save=False)
    check(beats >= 6 and webbed <= 2 and beats // 2 - 1 - webbed <= len(fired) <= beats // 2 + 2,
          f"{name}: {len(fired)} curtains on {beats} thumps, every other one")


def main():
    slow_run("Boss Rush", rush=1)
    slow_run("Descent", beaten=13)
    for easy in (False, True):
        for act in range(4):
            act_run(act, easy)
    if FAILS:
        print(f"[bogheart-curtain] FAIL {len(FAILS)}")
        return 1
    print("[bogheart-curtain] PASS the heart pumps walkable curtains, never in Swallow")
    return 0


if __name__ == "__main__":
    sys.exit(main())
