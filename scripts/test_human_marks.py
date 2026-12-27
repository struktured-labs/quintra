#!/usr/bin/env python3
"""The arena's simulated person sees a marked attack late, as they see a shot.

HumanFilter hid a new bullet for the tier's reaction time, but a fist, a bite
or a burning patch reached the pilot on its first frame, so it dodged marks
faster than anyone can. Pure Python, no ROM:

  - a mark is hidden for exactly PROFILES[tier]["reaction"] frames;
  - a mark that moves or grows stays the same one; one that blinks is
    remembered; one that comes back later, or a second one elsewhere, starts
    its own wait;
  - bodies and room fixtures are never hidden, and the bot tier sees all;
  - floor patches and the Solar Grid wait too, and so do the tells and floor
    marks Rimeweaver and Bogheart hand over outside the hazard list;
  - so do the doom omens and a Colossus's charged signature, which the person
    then dodges where it was aimed, not where they stand by then;
  - every hazard kind the env can report is sorted into one of the two sets.

usage: PYTHONPATH=scripts uv run --with pyboy python scripts/test_human_marks.py
"""
import re
from pathlib import Path

import run_pyboy_checkpoints
from balance_arena import IN_VIEW, MARK_MEMORY, MARKED_ATTACKS, PROFILES, HumanFilter


def mark(kind="fist", x=50, y=60, w=20, h=17):
    return {"kind": kind, "x0": x, "y0": y, "x1": x + w, "y1": y + h, "delay": 9}


def seen(human, frame, *hazards, **rest):
    return human.sight({"hazards": list(hazards), **rest}, frame)["hazards"]


def first_seen(human, box_at, start=100, limit=80):
    """Frames from a mark's first until the pilot sees it."""
    return next((n for n in range(limit) if seen(human, start + n, box_at(n))), None)


def main():
    for tier, p in PROFILES.items():
        wait = p["reaction"]
        assert first_seen(HumanFilter(tier, 1), lambda n: mark()) == wait, tier
        # A sweep: the box slides 3 px a frame and shrinks. A lunge: it grows.
        assert first_seen(HumanFilter(tier, 1), lambda n: mark(x=8 + 3 * n, w=200 - 3 * n)) == wait
        assert first_seen(HumanFilter(tier, 1), lambda n: mark("hydra_head", h=17 + n)) == wait
    wait = PROFILES["average"]["reaction"]

    human = HumanFilter("average", 1)
    for n in range(wait + 5):
        seen(human, n, mark())
    assert seen(human, wait + 5, mark()), "a mark seen once stays seen"
    # A second fist elsewhere waits by itself; so does another kind on the spot.
    both = seen(human, wait + 6, mark(), mark(x=150), mark("floor"))
    assert [h["x0"] for h in both] == [50] and both[0]["kind"] == "fist", both
    # A blink is the same mark (Harkstone's drops out for a frame at a time);
    # one that comes back later is a new one.
    for n in range(wait + 7, wait + 7 + MARK_MEMORY - 1):
        seen(human, n)
    assert seen(human, wait + 6 + MARK_MEMORY, mark()), "a mark that blinks was forgotten"
    for n in range(wait + 7 + MARK_MEMORY, wait + 7 + 2 * MARK_MEMORY):
        seen(human, n)
    assert not seen(human, wait + 7 + 2 * MARK_MEMORY, mark()), "a new mark is not remembered"
    # Blinking every other frame never keeps it hidden.
    blink = HumanFilter("average", 1)
    assert next(n for n in range(80) if n % 2 == 0 and seen(blink, n, mark())
                or n % 2 and seen(blink, n)) <= wait + 1

    human = HumanFilter("average", 1)
    for kind in sorted(IN_VIEW):
        assert seen(human, 0, mark(kind)), f"{kind} is always in view"
    assert seen(HumanFilter("bot", 1), 0, mark()), "the bot tier sees all"

    human = HumanFilter("average", 1)
    pool, late = (10, 6, 3, 2, 1), (4, 4, 2, 2, 1)
    for n in range(wait + 1):
        got = human.sight({"hazards": [], "floor_patches": [pool] + [late] * (n > 3),
                           "sun_grid": {"state": 1, "par": 0}}, n)
        assert got["floor_patches"] == ([pool] if n >= wait else []), (n, got)
        assert (got["sun_grid"] is not None) == (n >= wait), (n, got)

    human = HumanFilter("average", 1)
    modes = []
    for n in range(2 * wait + 12):
        # Idle for 5 frames, then the rear-up, then the lunge that follows it.
        mode = 0 if n < 5 else 2 if n < 5 + wait + 4 else 3
        ice = [{"kind": "icicle", "x0": 32, "y0": 52, "x1": 49, "y1": 69, "delay": 30}]
        wyrm = {"wyrm_target": {"x": 0, "y": 8, "mode": mode, "open": False, "eyes": None,
                                "icicles": [(40, 60)], "icicle_ticks": [(40, 60, 31)]}}
        got = human.sight({"hazards": ice, "hostiles": [wyrm, {"kind": 1}]}, n)
        t = got["hostiles"][0]["wyrm_target"]
        modes.append(t["mode"])
        assert bool(t["icicles"]) == bool(t["icicle_ticks"]) == (n >= wait), (n, t)
        assert got["hostiles"][1] == {"kind": 1} and wyrm["wyrm_target"]["icicles"], "obs was changed"
    assert modes[:5 + wait] == [0] * (5 + wait) and modes[5 + wait] == 2 and modes[-1] == 3, modes

    # The doom omens and a Colossus's charge.
    human = HumanFilter("average", 1)
    for n in range(wait + 3):
        got = human.sight({"hazards": [], "x": 40 + n, "y": 90, "hostiles": [
            {"giant": True, "pattern": 8, "x": 100, "y": 30, "charging": True, "collapse": 1},
            {"kind": 4, "collapse": 1}],
            "doom": {"left": 180 - n, "length": 180, "rects": [(1, 1, 3, 3)]},
            "dusk": {"mode": 2, "link": True, "rects": [(4, 4, 3, 3)]}}, n)
        boss, other = got["hostiles"]
        late = n >= wait
        assert (got["doom"] is not None) == late and other["collapse"] == 1, (n, got)
        assert got["dusk"]["link"] and (got["dusk"]["mode"] == 2) == bool(got["dusk"]["rects"]) == late
        assert boss["charging"] == late and (boss["collapse"] == 1) == late, (n, boss)
        # Noticed late, but aimed where the hero stood on the first frame.
        assert boss.get("aimed") == ((112, 42, 48, 102) if late else None), (n, boss)
    run_pyboy_checkpoints._signature["armed"] = False
    run_pyboy_checkpoints.track_signature(got)
    assert run_pyboy_checkpoints._signature["x"] == 48, "the strike is dodged where it was not aimed"
    run_pyboy_checkpoints._signature["armed"] = False

    # Harkstone blinks from HK_CLOSE_WARN on: the pilot is told on that tick,
    # not later, or the reaction time would count from the wrong moment.
    root = Path(__file__).resolve().parents[1]
    warn = int(re.search(r"#define HK_CLOSE_WARN\s+(\d+)", (root / "src/game/harkstone.h").read_text()).group(1))
    env_text = (root / "scripts/quintra_pyboy_env.py").read_text()
    assert f'mem[a["_hk_window"]] >= {warn}:' in env_text, "Harkstone's blink and the pilot's mark differ"
    warn = int(re.search(r"#define HK_CRACK_TICKS\s+(\d+)", (root / "src/game/harkstone.h").read_text()).group(1))
    assert f"if k != well and delay > {warn}:" in env_text, "Harkstone's cracks and the pilot's mark differ"
    for head, names in (("frost_wyrm.h", {"WM_REAR": 2, "WM_BITE": 3, "WM_BREATH": 8, "WM_CRACK": 11}),
                        ("bogheart.h", {"BM_SWELL": 1})):
        text = (root / "src/game" / head).read_text()
        for name, value in names.items():
            assert re.search(rf"#define {name}\s+{value}\b", text), f"{name} moved in {head}"

    env = (Path(__file__).resolve().parent / "quintra_pyboy_env.py").read_text()
    kinds = set(re.findall(r'"kind": "([a-z_]+)"', env))
    assert len(kinds) > 20 and not MARKED_ATTACKS & IN_VIEW
    assert kinds == MARKED_ATTACKS | IN_VIEW, f"unsorted kinds: {kinds ^ (MARKED_ATTACKS | IN_VIEW)}"
    print("[human-marks] PASS a mark waits " + ", ".join(
        f"{p['reaction']} ({t})" for t, p in PROFILES.items())
        + f" frames; {len(MARKED_ATTACKS)} kinds wait, {len(IN_VIEW)} are always in view")


if __name__ == "__main__":
    main()
