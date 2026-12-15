#!/usr/bin/env python3
"""Live-ROM regression (#1290): a Fold Star killed mid-bloom leaves nothing.

Carmelo's Dec 14 playtest: a Folding Star killed while its fractal arms were
out left the tendril cells on screen. entity_kill ended a Fold Star's laser
but not its bloom, and the bloom paints BG cells in VRAM only, so nothing
repainted them.

For each fractal level (N=3 on stage 9, N=2 on stage 3) the star is killed
at three points of its expanded phase, found by a dry run of the same
bloom: the first growth frame, the first frame with every cell out (the
peak), and the first frame after it with fewer. The kill goes
through the ordinary shot-defeat path (combat_defeat_enemy -> entity_kill).
The expanded phase turns every shot away, so the test drops the phase byte
to contracted at that frame, and leaves the bloom flag and every painted
cell exactly as they were. 120 frames later:

  * every cell an arm can reach shows the tile it had before the bloom;
  * no enemy and no FX is left (the echoes and growth sparks are FX);
  * no more OAM sprites are visible than in the same room with no star.

Re-entering the room (#1290's question): stamp() writes VRAM only and never
the room tilemap, so the full room redraw on entry repaints these cells from
the tilemap. Measured on the unfixed ROM, see the issue.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_fold_star_bloom as B  # noqa: E402
import test_fold_star_depth as D  # noqa: E402
from test_boss_identity import EN, PL  # noqa: E402
from test_boss_rewards import setup_projectile  # noqa: E402
from quintra_tmp import tmp_path  # noqa: E402  never /tmp (#1073)

ENT_ENEMY, ENT_FX = 2, 4
BLOOMING = 0x40
SETTLE = 120
failures = []


def check(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        failures.append(msg)


def visible_oam(pb):
    n = 0
    for k in range(40):
        y, x = pb.memory[0xFE00 + 4 * k], pb.memory[0xFE00 + 4 * k + 1]
        if 0 < y < 160 and 0 < x < 168:
            n += 1
    return n


def live(pb, kind):
    out = []
    for i in range(D.MAX_ENTITIES):
        a = EN + i * D.ENTITY_SIZE
        if pb.memory[a] == kind and pb.memory[a + 1] & 1:
            out.append(a)
    return out


def drop_pickups(pb):
    """Loot is meant to stay; take it out so the OAM count is the star's."""
    for i in range(D.MAX_ENTITIES):
        a = EN + i * D.ENTITY_SIZE
        if pb.memory[a] == 3:
            pb.memory[a] = 0
            pb.memory[a + 1] = 0


def tendrils(pb, cx, cy):
    return {c for c in B.CELLS if B.bg_tile(pb, cx + c[0], cy + c[1]) in B.TENDRIL}


def kill_now(pb):
    a = EN
    pb.memory[a + 14] = 1          # hp
    pb.memory[a + 15] = 0          # contracted: shots land (flags unchanged)
    x = pb.memory[a + 3] | (pb.memory[a + 4] << 8)
    y = pb.memory[a + 7] | (pb.memory[a + 8] << 8)
    shot = EN + 5 * D.ENTITY_SIZE
    setup_projectile(pb, shot, x & 0xFF, y & 0xFF, player_owned=True)


def start_bloom(pb, stage):
    """Plant a star that opens its bloom on the next update; return the
    parking spot, the cells' pre-bloom tiles and the core cell."""
    hx, hy = B.plant(pb, stage, D.NORMAL)
    park = (hx + 56, hy + 48)
    sx, sy = B.star_xy(pb)
    cx0, cy0 = (sx + 4) >> 3, (sy + 4) >> 3
    pre = {c: B.bg_tile(pb, cx0 + c[0], cy0 + c[1]) for c in B.CELLS}
    D.tick(pb, 2)                  # depth assigned, bloom begun
    return park, pre, pb.memory[EN + D.AI + 2], pb.memory[EN + D.AI + 3]


def hold_hero(pb, park):
    B.put_hero(pb, *park)
    pb.memory[PL + 2] = pb.memory[PL + 1]


def profile(pb, stage):
    """Cell count per frame over one whole expanded phase (a dry run)."""
    park, _pre, cx, cy = start_bloom(pb, stage)
    counts = []
    while pb.memory[EN + 15] == 1 and len(counts) < 400:
        hold_hero(pb, park)
        counts.append(len(tendrils(pb, cx, cy)))
        D.tick(pb, 1)
    peak = max(counts)
    first_peak = counts.index(peak)
    return {
        "grow": next(i for i, c in enumerate(counts) if c > 0),
        "peak": first_peak,
        "retract": next(i for i in range(first_peak, len(counts))
                        if 0 < counts[i] < peak),
    }, peak


def kill_case(pb, stage, n, when, frame_at, baseline_oam):
    park, pre, cx, cy = start_bloom(pb, stage)
    a = EN
    check(pb.memory[a + D.AI + 5] & BLOOMING,
          f"N={n} {when}: the star is blooming")
    for _ in range(frame_at):
        hold_hero(pb, park)
        D.tick(pb, 1)
    cells = len(tendrils(pb, cx, cy))
    check(cells > 0, f"N={n} {when}: {cells} cells out at frame {frame_at}")
    kill_now(pb)
    for _ in range(SETTLE):
        hold_hero(pb, park)
        D.tick(pb, 1)
    check(not live(pb, ENT_ENEMY), f"N={n} {when}: the star died")
    stale = sorted(c for c in B.CELLS
                   if B.bg_tile(pb, cx + c[0], cy + c[1]) != pre[c])
    check(not stale, f"N={n} {when}: every cell shows its room tile again "
          f"(stale {stale})")
    check(not live(pb, ENT_FX), f"N={n} {when}: no echo or spark FX left")
    drop_pickups(pb)
    D.tick(pb, 4)
    oam = visible_oam(pb)
    check(oam <= baseline_oam,
          f"N={n} {when}: no stray OAM ({oam} visible, room alone {baseline_oam})")
    return cells


def baseline(pb):
    D.clear_entities(pb)
    if not B.HOME:
        B.HOME.append(D.hero_xy(pb))
    B.put_hero(pb, B.HOME[0][0] + 56, B.HOME[0][1] + 48)
    D.tick(pb, 30)
    return visible_oam(pb)


def main():
    pb = D.start_run()
    try:
        base = baseline(pb)
        print(f"  room alone: {base} visible OAM sprites")
        for stage, n in ((8, 3), (2, 2)):
            at, peak = profile(pb, stage)
            print(f"  N={n}: {peak} cells at the peak; kill frames {at}")
            for when in ("grow", "peak", "retract"):
                cells = kill_case(pb, stage, n, when, at[when], base)
                if when == "peak":
                    check(cells == peak, f"N={n}: the peak kill had every "
                          f"cell out ({cells} of {peak})")
        pb.screen.image.save(str(tmp_path("fold_kill_bloom_last.png")))
    finally:
        pb.stop(save=False)
    if failures:
        print(f"FAIL: {len(failures)} check(s)")
        return 1
    print("PASS: a Fold Star killed mid-bloom leaves no cell, FX or OAM")
    return 0


if __name__ == "__main__":
    sys.exit(main())
