#!/usr/bin/env python3
"""The Kiln King's curtains (#1766, kiln.c), on the cart.

Acts II to IV on Normal and Easy, with the hero untouchable and standing at
two places:
- the act fires its own bullet-kit styles (Act IV had no bullets at all);
- a hero-sized box can walk from where the hero stood through every curtain
  and round the kiln, 2 px clear on Normal and 4 on Easy (test_bullet_kit's
  walk; the kiln's own burning box counts as a bullet);
- at most 18 hostile shots (12 on Easy), at most 10 OBJs a line and 40 in
  all, most of the bullets drawn, a loop pass under 1.10 frames;
- every bullet deals 1.
Then: choking the chimney cuts its double helix, and the Eruption's omen
cuts a running stream and brings no new bullet. And the arena pilot walks
under the kiln, where only its own brick burns.

  uv run --with pyboy python scripts/test_kiln_curtain.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_boss_identity as tbi  # noqa: E402
from test_boss_identity import EN, PL, addr, enter_boss  # noqa: E402
import run_pyboy_checkpoints as rpc  # noqa: E402
from test_bullet_kit import STYLES, hold, kit, put, walkable  # noqa: E402

ENT = 28
LFC, ACT, STREAM = addr("_loop_frame_counter"), addr("_boss_act"), addr("_kit_stream")
ON, TX, TY = addr("_kiln_on"), addr("_kiln_tx"), addr("_kiln_ty")
MODE, CHIM, FORCE = addr("_kiln_mode"), addr("_kiln_chim"), addr("_kb_force")
CAM = addr("_room_camera_x")
KM_DOOM, KC_SMOKE, KC_CHOKED = 6, 2, 3
WANT = {1: {2, 5}, 2: {3, 4}, 3: {2, 6}}          # styles the act fires
SPOTS = ((60, 104), (184, 96))
FAILS = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what, flush=True)
    if not ok:
        FAILS.append(what)


def kiln(easy):
    """The kiln standing in Act II, no Eruption, bricks or Cinderlings."""
    pb, boss = enter_boss(2, keep_open=True, clock=777, easy=easy)
    m = pb.memory
    top = m[boss + 23] or m[boss + 14]
    m[boss + 14] = top * 70 // 100
    for _ in range(900):
        hold(m)
        m[FORCE] = 0xFF
        pb.tick()
        if m[ON]:
            return pb, boss, top
    raise AssertionError("the pack never fused")


def fight(easy):
    pb, boss, top = kiln(easy)
    m = pb.memory
    tag, cap, margin = ("Easy", 12, 4) if easy else ("Normal", 18, 2)
    world = m[tbi.WORLD_W], m[tbi.WORLD_H]
    for act in (1, 2, 3):
        m[boss + 14] = max(1, top * (100, 70, 45, 20)[act] // 100)
        for _ in range(60):
            hold(m)
            m[FORCE] = 0xFF
            pb.tick()
        stuck, walks, seen, hurts, dealt = [], 0, set(), set(), {}
        peak = line = shown = drawn = live_n = frames = born = 0
        first = m[LFC] | m[LFC + 1] << 8
        held = set(kit(m))
        for spot in SPOTS:
            track, begun = [], None
            for _ in range(1500):
                hold(m)
                m[FORCE] = 0xFF
                put(m, PL + 9, spot[0])
                put(m, PL + 11, spot[1])
                before = m[LFC]
                pb.tick()
                frames += 1
                if m[LFC] == before:
                    continue
                now = kit(m)
                fresh, held = set(now) - held, set(now)
                born += len(fresh)
                seen |= {v[2] for i, v in now.items() if i not in fresh}
                # Two passes alike: a frame can end inside a spawn, before the
                # new bullet has its damage.
                deals = {i: m[EN + i * ENT + 26] for i in now}
                hurts |= {d for i, d in deals.items() if dealt.get(i) == d}
                dealt = deals
                peak = max(peak, sum(m[EN + i * ENT] == 1 and m[EN + i * ENT + 1] & 0x11 == 1
                                     for i in range(32)))
                rows, n, tiles = [0] * 144, 0, 0
                for i in range(40):
                    y, x, t, p = (m[0xFE00 + i * 4 + k] for k in range(4))
                    if 0 < y < 160 and 0 < x < 168:
                        n += 1
                        tiles += (p & 8 and (23 <= t <= 25 or 30 <= t <= 39)) > 0 \
                            or (not p & 8 and 210 <= t <= 213) * 0.25
                        for r in range(max(0, y - 16), min(144, y - 8)):
                            rows[r] += 1
                line, shown = max(line, max(rows)), max(shown, n)
                on = sum(-4 < v[0] - m[CAM] < 156 and v[1] < 140 for v in now.values())
                live_n += on
                drawn += min(tiles, on)
                if now:
                    begun = begun or spot
                    body = (m[TX] * 8 + 4, m[TY] * 8 + 12, 56, 34)
                    track.append([body] + [(v[0], v[1], v[5] >> 4, v[5] & 15) for v in now.values()])
                if track and (not now or len(track) > 260):
                    if len(track) > 30:
                        walks += 1
                        at = walkable(track, begun, world, margin)
                        if at is not None:
                            stuck.append((spot, len(track), at))
                    track, begun = [], None
        rate = frames / ((m[LFC] | m[LFC + 1] << 8) - first & 0xFFFF)
        name = f"{tag} act {act + 1}"
        check(m[ACT] == act, f"{name}: the act is on")
        check(WANT[act] <= seen, f"{name}: fires {[STYLES[k] for k in sorted(seen)]}, {born} bullets")
        check(walks >= 4 and not stuck, f"{name}: a hero walks through all {walks} curtains with "
              f"{margin} px to spare (stuck: {stuck})")
        check(6 <= peak <= cap, f"{name}: {peak} hostile shots at most")
        check(line <= 10 and shown <= 40, f"{name}: {line} OBJs a line, {shown} in all")
        check(drawn >= 0.85 * live_n, f"{name}: {100 * drawn / max(1, live_n):.0f}% of the bullets drawn")
        check(rate < 1.10, f"{name}: {rate:.3f} frames a pass")
        check(hurts == {1}, f"{name}: every bullet deals 1 ({sorted(hurts)})")
    pb.stop(save=False)


def cuts():
    """A choke, then the omen, each against a running double helix."""
    pb, boss, top = kiln(False)
    m = pb.memory

    def running():
        for _ in range(3000):
            hold(m)
            m[FORCE] = 0xFF
            pb.tick()
            if m[ACT] == 2 and 2 < m[STREAM] < 11 and KC_SMOKE in [m[CHIM + k] for k in range(3)]:
                return m[STREAM]
        raise AssertionError("Act III never ran its helix")

    m[boss + 14] = top * 45 // 100
    left = running()
    for k in range(3):
        if m[CHIM + k] == KC_SMOKE:
            m[CHIM + k] = KC_CHOKED
    for _ in range(3):
        hold(m)
        pb.tick()
    check(m[STREAM] == 0, f"a choked chimney cuts its helix ({left} still to come)")
    for k in range(3):
        m[CHIM + k] = 0
    running()
    m[FORCE] = 1
    new = omen = 0
    held = None
    for _ in range(1200):
        hold(m)
        pb.tick()
        if m[MODE] == KM_DOOM:
            omen += 1
            now = set(kit(m))
            if omen > 2 and held is not None:
                new += len(now - held)
            held = now
        elif omen:
            break
    check(omen > 100 and new == 0, f"the Eruption's omen: {new} new bullets in {omen} frames")
    pb.stop(save=False)


def pilot():
    """The arena pilot walks the open floor under the kiln: its anchor's
    generic contact box once closed the 8 px below the brick, and a hero
    beside the east wall stood still there for minutes."""
    from quintra_pyboy_env import QuintraPyBoyEnv
    env = QuintraPyBoyEnv(tbi.ROM)
    try:
        env.load_state(tbi.ROOT / "tmp/stage-states/quintra-stage-03-boss-vespine.pyboy")
        obs = env.observe()
    finally:
        env.close()
    kx, ky = 18 * 8, 4 * 8
    obs.update(hazards=[{"kind": "kiln", "x0": kx + 4, "y0": ky + 12, "x1": kx + 60,
                         "y1": ky + 46, "delay": 0}],
               hostiles=[{"giant": True, "x": kx + 24, "y": ky + 24, "pattern": 2,
                          "kiln_target": (kx + 40, ky + 1, 0xEA)}])
    under, brick = rpc.hazard_score(obs, 189, 73), rpc.hazard_score(obs, 189, 60)
    check(not under and brick, f"the pilot: the floor under the kiln scores {under}, its brick {brick}")


def main():
    fight(False)
    fight(True)
    cuts()
    pilot()
    if FAILS:
        print(f"[kiln-curtain] FAIL {len(FAILS)}")
        return 1
    print("[kiln-curtain] PASS three acts, walkable, inside every budget; choke and omen cut the stream")
    return 0


if __name__ == "__main__":
    sys.exit(main())
