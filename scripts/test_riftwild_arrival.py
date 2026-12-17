#!/usr/bin/env python3
"""The Riftwild after a Colossus is survivable for a hero who takes its loot (#1494).

Lane 5's soak of main 973686898 found 15 of 30 runs that beat Briar Crown
(stage 2) died in the next Riftwild, while the canned riftwild-after-stage-02
state died 0 times in 15. Three things hid or caused it:

- the pilot walked out of every Colossus arena past its relic and hearts, and
  never drank a Riftwell (it routed only to Sigils);
- the region's one Riftwell sat on screen 1 and was spent for the whole
  region, so a hero who drank after stage 1 met the stage-2 crossing, which
  lands on screen 8, with nothing;
- make_stage_states granted the region's vault Iron Heart on arrival, so the
  canned hero held 10/10 where a real one holds 8.

This contract checks, on stage-states checkpoints:

1. placement: the second and third crossings of a region land beside a lit
   Riftwell on the field's east/west trail; the first crossing lands on
   screen 0, where region 0's discovery set-piece has its authored well;
2. arrival: the stage-2 Riftwild hero holds Briar Crown's relic but not the
   region's Iron Heart (max HP is the class base, not base + 2);
3. survival: the pilot crosses that Riftwild from the arrival field, five
   heroes on three run seeds, and at most MAX_DEATHS of the 15 runs die.

  PYTHONPATH=scripts/quintra_sitecustomize uv run --with pyboy==2.7.0 \\
      --with pillow python scripts/test_riftwild_arrival.py
"""
from __future__ import annotations

import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from quintra_tmp import tmp_path  # noqa: E402

ROM = Path(os.environ.get("QUINTRA_TEST_ROM", ROOT / "rom/working/quintra.gbc"))
STATES = ROOT / "tmp/stage-states"
HEROES = ("wolfkin", "sauran", "corvin", "picsean", "vespine")
BASE_HP_MAX = {"wolfkin": 8, "sauran": 10, "corvin": 6, "picsean": 8, "vespine": 8}
SEEDS = (0x1, 0x2, 0x3)
FRAMES = 7200
MAX_DEATHS = 3
PICKUP_RIFTWELL, PICKUP_ITEM = 16, 3
SWIFT_FANG, IRON_HEART = 27, 20
# after_stage -> the arrival field (regional_return_screen[(after_stage - 1) % 3])
# when its crossing brings a well of its own; None for a region's first
# crossing, which lands on screen 0 beside the authored discovery well.
ARRIVAL_WELL = {1: None, 2: 8, 3: 21, 5: 8, 6: 21, 8: 8}
DISCOVERY_WELL = (40, 48)   # riftwild_discovery.c, region 0's screen 0


def state(after_stage: int, hero: str) -> Path:
    return STATES / f"quintra-riftwild-after-stage-{after_stage:02d}-{hero}.pyboy"


def check(label: str, ok: bool) -> bool:
    print(f"{'PASS' if ok else 'FAIL'} {label}", flush=True)
    return ok


def arrival_facts(after_stage: int, hero: str) -> dict:
    from quintra_pyboy_env import QuintraPyBoyEnv
    env = QuintraPyBoyEnv(ROM)
    try:
        env.load_state(state(after_stage, hero))
        obs = env.observe()
        player = env.addrs["_player"]
        pack = list(env.pb.memory[player + 24:player + 32])
        return dict(screen=obs["world_screen"], world=obs["world_mode"],
                    hp=obs["hp"], hp_max=obs["hp_max"], pack=pack,
                    wells=[(p["x"], p["y"]) for p in obs["pickups"]
                           if p["kind"] == PICKUP_RIFTWELL])
    finally:
        env.pb.stop(save=False)


def cross(job: tuple[str, int]) -> dict:
    """Pilot one post-Briar crossing until a death or the stage-3 door."""
    hero, seed = job
    import qa_sweep
    out = tmp_path("riftwild-arrival")
    task = dict(rom=str(ROM), state=str(state(2, hero)), kind="riftwild",
                name=f"{hero}-{seed:08x}", frames=FRAMES, shot_every=10 ** 9,
                out=str(out), run_seed=seed,
                stop=lambda e: e["kind"] == "death" or (
                    e["kind"] == "room" and e["detail"].endswith("False)")))
    r = qa_sweep.run_task(task)
    kinds = [e["kind"] for e in r["events"]]
    left = any(e["kind"] == "room" and e["detail"].endswith("False)")
               for e in r["events"])
    return dict(hero=hero, seed=seed, died="death" in kinds, left=left)


def main() -> int:
    missing = [p.name for p in (state(a, h) for a in ARRIVAL_WELL for h in HEROES)
               if not p.exists()]
    if missing:
        print(f"FAIL stage states missing (run make): {missing[:3]}")
        return 1
    results = []
    for after_stage, screen in ARRIVAL_WELL.items():
        f = arrival_facts(after_stage, "wolfkin")
        if screen is None:
            results.append(check(f"after stage {after_stage}: lands on screen 0 with only the "
                                 f"authored discovery well (wells {f['wells']})",
                                 f["world"] and f["screen"] == 0
                                 and f["wells"] == [DISCOVERY_WELL]))
        else:
            on_trail = [w for w in f["wells"] if w[1] == 64]
            results.append(check(f"after stage {after_stage}: a lit Riftwell waits on arrival "
                                 f"field {screen}'s trail (screen {f['screen']}, wells "
                                 f"{f['wells']})",
                                 f["world"] and f["screen"] == screen and len(on_trail) == 1))
    for hero in HEROES:
        f = arrival_facts(2, hero)
        results.append(check(f"{hero}: the stage-2 Riftwild hero holds Briar's relic, not the "
                             f"vault heart (hp {f['hp']}/{f['hp_max']}, pack {f['pack'][:4]})",
                             f["hp_max"] == BASE_HP_MAX[hero] and SWIFT_FANG in f["pack"]
                             and IRON_HEART not in f["pack"]))
    jobs = [(h, s) for h in HEROES for s in SEEDS]
    with ProcessPoolExecutor(int(os.environ.get("QUINTRA_JOBS", "4"))) as pool:
        runs = list(pool.map(cross, jobs))
    for r in runs:
        print(f"  {r['hero']:8s} seed {r['seed']:#x}: "
              f"{'DIED' if r['died'] else 'crossed' if r['left'] else 'alive at cap'}")
    deaths = sum(r["died"] for r in runs)
    results.append(check(f"post-Briar Riftwild: {deaths} of {len(runs)} runs die "
                         f"(at most {MAX_DEATHS})", deaths <= MAX_DEATHS))
    print(f"[riftwild-arrival] {sum(results)}/{len(results)} passed")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
