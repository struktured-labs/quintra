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

    # Stage 4's Spider gets a forced imminent blink; it must relocate a
    # meaningful distance and not blink into collision geometry.
    pb, spider = enter_boss(3, keep_open=True)
    put16(pb, PL + 9, 80)
    put16(pb, PL + 11, 72)
    before = pos(pb, spider)
    pb.memory[spider + 10] = 1  # private blink countdown (vx)
    # The gameplay loop advances its entity table on alternating displayed
    # frames in this harness; allow the countdown and resolved move through.
    for _ in range(4):
        pb.tick()
    after = pos(pb, spider)
    leap = abs(after[0] - before[0]) + abs(after[1] - before[1])
    assert leap >= 20, f"Spider blink did not relocate: {before} -> {after}"
    assert 8 <= after[0] <= 129 and 8 <= after[1] <= 105, (
        f"Spider blink escaped room bounds: {after}")
    flank = max(abs((after[0] + 12) - 80), abs((after[1] + 12) - 72))
    assert flank >= 40, f"Spider blink landed inside its fair flank band: {flank}px"
    assert pb.memory[spider + 18] >= 14, (
        f"Spider fired through its post-blink re-engagement beat: {pb.memory[spider + 18]}")

    # Frost's danger is an alternating normal-speed web plus the blink, not
    # a hidden fast aimed bolt that fills its own lane gap. Boss shots keep
    # direction in the 32-step angle and speed in state. The vx/vy bytes are
    # the subpixel step and stay 0 on the spawn frame.
    for i in range(32):
        ep = EN + i * 28
        if pb.memory[ep] == 1:
            pb.memory[ep] = pb.memory[ep + 1] = 0
    pb.memory[spider + 18] = 0  # volley cadence, ai_data[1]
    pb.memory[spider + 22] = 0  # even phase: cardinal lanes
    web = []
    for _ in range(20):
        pb.tick()
        web = []
        for i in range(32):
            ep = EN + i * 28
            if (pb.memory[ep] == 1 and pb.memory[ep + 1] & 1
                    and not (pb.memory[ep + 1] & 0x10)):
                web.append((pb.memory[ep + 17] & 31, pb.memory[ep + 15]))
        if len(web) >= 4:
            break
    assert len(web) == 4, f"Spider web lost its four lanes: {web}"
    assert {angle for angle, _speed in web} == {0, 8, 16, 24}, (
        f"Spider web left the cardinal lanes: {web}")
    assert all(speed == 2 for _angle, speed in web), (
        f"Spider web left normal speed: {web}")
    pb.stop(save=False)

    # Stage 5's Toxic Mire keeps its six mixed-speed scatter bolts, but must
    # leave a readable 34-frame lane-recovery beat after every spray.
    pb, mire = enter_boss(4, keep_open=True)
    wait_boss_live(pb, mire)
    pb.memory[mire + 18] = 0  # boss volley timer
    for _ in range(4):
        pb.tick()
        if pb.memory[mire + 18]:
            break
    assert 30 <= pb.memory[mire + 18] <= 34, (
        f"Mire scatter lost its readable recovery: {pb.memory[mire + 18]}")
    pb.stop(save=False)

    # Hydra retains all five staggered-speed streams, but must not refill the
    # lane faster than its authored 30-frame read-and-cross beat.
    pb, hydra = enter_boss(7, keep_open=True)
    wait_boss_live(pb, hydra)
    pb.memory[hydra + 18] = 0
    for _ in range(4):
        pb.tick()
        if pb.memory[hydra + 18]:
            break
    assert 26 <= pb.memory[hydra + 18] <= 30, (
        f"Hydra stream recovery lost its lane beat: {pb.memory[hydra + 18]}")
    pb.stop(save=False)

    print(f"[boss-motion] PASS Serpent cardinal spiral "
          f"{serpent_before}->{serpent_after}; "
          f"Hydra core pinned ({hydra_steps} re-pins); five-body Wheel + descending Kiln Press; "
          f"Spider blink {leap}px/{flank}px flank + four-lane web; "
          f"Mire recovery 34; Hydra recovery 30")


if __name__ == "__main__":
    main()
