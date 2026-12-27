#!/usr/bin/env python3
"""ROM regression: early stage bosses must differ in body movement, not bullets."""
from test_boss_identity import EN, PL, addr, enter_boss, put16


def pos(pb, boss):
    return pb.memory[boss + 3], pb.memory[boss + 7]


def wait_boss_live(pb, boss, frames=240):
    """Tick until the boss's first update latches its max HP (ai_data[6]).

    Some arenas (Bloodmoon) go live after enter_boss's fixed settle, and a
    volley timer poked before that first tick is simply never read.
    """
    for _ in range(frames):
        if pb.memory[boss + 23] > 1:
            return
        pb.tick()
    raise AssertionError("boss never went live (max HP not latched)")


def main():
    # Stage 2's Serpent now plays Snake: it reaches a cardinal corner, turns
    # east, and never cuts diagonally across its tightening spiral.
    pb, serpent = enter_boss(1, keep_open=True)
    put16(pb, serpent + 3, 64)
    put16(pb, serpent + 7, 48)
    pb.memory[serpent + 15] = 0
    pb.memory[serpent + 16] = 0
    pb.memory[serpent + 21] = 0
    serpent_before = pos(pb, serpent)
    samples = []
    # The diagonal check reads one sample per game frame, taken as room_draw
    # starts (after every entity's update). A per-tick sample can pair one
    # frame's east step with the next frame's south step when a tick
    # boundary falls between the frame counter and the Serpent's update
    # (#1317: the same cardinal path, one tick of phase apart).
    room_draw = addr("_room_draw")
    frames = []
    pb.hook_register(room_draw >> 16, room_draw & 0xFFFF,
                     lambda out: out.append(pos(pb, serpent)), frames)
    for _ in range(240):
        pb.memory[PL + 15] = 255
        samples.append(pos(pb, serpent))
        pb.tick()
    pb.hook_deregister(room_draw >> 16, room_draw & 0xFFFF)
    sx, sy = pos(pb, serpent)
    serpent_after = (sx, sy)
    assert len(frames) >= 180, f"room_draw ran {len(frames)} times in 240 ticks"
    deltas = [(abs(b[0] - a[0]), abs(b[1] - a[1]))
              for a, b in zip(frames, frames[1:])]
    assert all(not (dx and dy) for dx, dy in deltas), (
        "Serpent cut diagonally instead of following cardinal spiral legs")
    assert sum(1 for dx, dy in deltas if dx or dy) >= 60, (
        "Serpent barely moved; the diagonal check judged nothing")
    assert min(y for _, y in samples) <= 17, (
        f"Serpent never reached its first north corner: {serpent_before}->{serpent_after}")
    assert max(x for x, _ in samples) >= 90, (
        f"Serpent never turned east after its first corner: {serpent_after}")
    assert len({x for x, _ in samples}) >= 8 and len({y for _, y in samples}) >= 8, (
        "Serpent spiral lost one of its axes")
    pb.stop(save=False)

    # A bounce probe: the core is displaced and set moving NE.
    def bounce_steps(stage):
        pb, boss = enter_boss(stage, keep_open=True)
        put16(pb, boss + 3, 64)
        put16(pb, boss + 7, 48)
        pb.memory[boss + 15] = 1  # NE
        pb.memory[boss + 16] = 0
        samples = []
        for _ in range(60):
            samples.append(pos(pb, boss))
            pb.tick()
        pb.stop(save=False)
        return sum(a != b for a, b in zip(samples, samples[1:]))

    # #1306: the huge Hydra's core is pinned in its coil (its heads strike
    # instead, test_huge_hydra), so even a displaced core does not weave.
    hydra_steps = bounce_steps(7)
    assert hydra_steps <= 1, f"Hydra core weaves ({hydra_steps} moves)"

    # Stage 3 is now five independent Kilnbacks. A fake wheel must resolve
    # into multi-axis positions before the next patterns replace it with a
    # descending press and an irregular Brandwalk; testing the logical pack
    # prevents the old generic one-body lunge from quietly returning.
    pb, kilnback = enter_boss(2, keep_open=True, authored_hp=240)
    cinder_x = addr("_cinder_pack_x")
    cinder_y = addr("_cinder_pack_y")
    cinder_pattern = addr("_cinder_pattern")
    cinder_timer = addr("_cinder_timer")
    before = [(pb.memory[cinder_x + i], pb.memory[cinder_y + i])
              for i in range(5)]
    for _ in range(80):
        pb.memory[PL + 15] = 255
        pb.tick()
    wheel = [(pb.memory[cinder_x + i], pb.memory[cinder_y + i])
             for i in range(5)]
    assert wheel != before and len(set(wheel)) == 5, (
        f"Kilnback Wheel lost its five moving bodies: {before}->{wheel}")

    pb.memory[cinder_pattern] = 1
    pb.memory[cinder_timer] = 0

    # The Press first regroups the pack along the top, then descends. Step
    # on the cart's own timer: in this wide arena the loop spans several
    # emulated frames, so a fixed frame count undershoots the descent, and
    # the wheel positions it starts from already sit low on the screen.
    def run_press_until(timer):
        for _ in range(240):
            if pb.memory[cinder_timer] >= timer:
                break
            pb.memory[PL + 15] = 255
            pb.tick()
        assert pb.memory[cinder_pattern] == 1 and pb.memory[cinder_timer] >= timer, (
            f"Kiln Press timer stalled at {pb.memory[cinder_timer]} "
            f"(pattern {pb.memory[cinder_pattern]})")
        return sum(pb.memory[cinder_y + i] for i in range(5))

    press_start = run_press_until(32)   # formed along the top
    press_end = run_press_until(92)
    assert press_end > press_start + 60, (
        f"Kiln Press stopped advancing top to bottom: {press_start}->{press_end}")
    pb.stop(save=False)

    # Stage 4's Frost Wyrm (#1505) replaced the blinking Spider: its BG body
    # sways between three posts toward the hero's column, and the core (the
    # entity, pinned at the head) moves with it. The Spider's blink and web
    # timers are held so neither ever fires.
    pb, wyrm = enter_boss(3, keep_open=True)
    wait_boss_live(pb, wyrm)
    wy_tx, wy_mode, wy_t = addr("_wy_tx"), addr("_wy_mode"), addr("_wy_t")
    put16(pb, PL + 9, 21 * 8)          # under the east post's head (16 + 5)
    put16(pb, PL + 11, 104)
    before = pos(pb, wyrm)
    start_tx = pb.memory[wy_tx]
    pb.memory[wy_mode] = 0             # idle, its wait spent: the next beat
    pb.memory[wy_t] = 200
    for _ in range(300):
        pb.memory[PL + 15] = 255
        pb.memory[PL + 2] = pb.memory[PL + 1]
        pb.tick()
        if pb.memory[wy_tx] == 16:
            break
    pb.tick(4)
    after = pos(pb, wyrm)
    leap = abs(after[0] - before[0])
    assert start_tx != 16 and pb.memory[wy_tx] == 16, (
        f"Frost Wyrm did not sway to the hero's post: {start_tx}->{pb.memory[wy_tx]}")
    assert leap >= 40, f"Frost Wyrm core did not ride the sway: {before} -> {after}"
    # Re-held at 90 / 200 each tick; the shared motion and volley code may
    # step them once after (89 / 199), never down to a blink or a volley.
    assert pb.memory[wyrm + 10] >= 88 and pb.memory[wyrm + 18] >= 198, (
        "the Spider's blink/volley timers run under the wyrm: "
        f"{pb.memory[wyrm + 10]} / {pb.memory[wyrm + 18]}")
    flank = pb.memory[wy_tx]
    pb.stop(save=False)

    # Stage 5's Bogheart (#1575) replaced the Mire's pulse and six-lane
    # scatter: it is rooted (the core pinned at its valve never moves) and
    # the shared volley stays off; its beat, spores and flood are
    # test_bogheart's, its curtains (kit bullets, #1766)
    # test_bogheart_curtain's.
    pb, mire = enter_boss(4, keep_open=True)
    wait_boss_live(pb, mire)
    rooted = pos(pb, mire)
    volleys, bare = 0, set()
    for _ in range(300):
        pb.memory[PL + 15] = 255
        pb.memory[PL + 2] = pb.memory[PL + 1]
        pb.tick()
        assert pos(pb, mire) == rooted, f"Bogheart moved: {rooted} -> {pos(pb, mire)}"
        # A frame can end while a kit bullet is being made, its marker not yet
        # written: a shared shot is one still bare on the next frame.
        was, bare = bare, {i for i in range(32)
                           if pb.memory[EN + i * 28] == 1 and pb.memory[EN + i * 28 + 1] & 1
                           and not pb.memory[EN + i * 28 + 1] & 0x10
                           and pb.memory[EN + i * 28 + 23] != 0xD1}
        volleys += len(was & bare)
    assert volleys == 0, f"the shared volley fired under Bogheart ({volleys} shot-frames)"
    pb.stop(save=False)

    # The Hydra's Act I beats (#1766, hydra_volley.c) leave over a second
    # each: the three heads take most of the OBJ budget.
    pb, hydra = enter_boss(7, keep_open=True)
    wait_boss_live(pb, hydra)
    pb.memory[hydra + 18] = 0
    for _ in range(4):
        pb.tick()
        if pb.memory[hydra + 18]:
            break
    assert 70 <= pb.memory[hydra + 18] <= 96, (
        f"Hydra Act I lost its beat: {pb.memory[hydra + 18]}")
    pb.stop(save=False)

    print(f"[boss-motion] PASS Serpent cardinal spiral "
          f"{serpent_before}->{serpent_after}; "
          f"Hydra core pinned ({hydra_steps} re-pins); five-body Wheel + descending Kiln Press; "
          f"Frost Wyrm sway {leap}px to post {flank}; "
          f"Bogheart rooted, no volley; Hydra recovery 30")


if __name__ == "__main__":
    main()
