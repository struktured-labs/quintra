#!/usr/bin/env python3
"""Loop-locked replay: does a ROM change leave gameplay identical? (#925)

A performance change must not change what happens, only how fast. Frame
lag differs between two such ROMs, so a frame-driven harness (presses on
frame N, memory pokes between frames) hands them different inputs. This
one drives everything by loop index instead: right after loop_run's
input_poll() returns it hashes the game state (the 32-slot entity table,
the player and the RNG state), then applies that loop's pokes and joypad
state (written straight into input_keys/prev/pressed/released, which the
screen tick is about to read). Two ROMs that play identically produce
identical per-loop hashes. The hook site is loop_run + the offset after
`call _input_poll` in this tree's obj/src/game/loop.lst, so loop.c must
be the same in both builds.

    PYTHONPATH=scripts/quintra_sitecustomize uv run --with pyboy \\
        python scripts/perf_replay_compare.py OLD.gbc NEW.gbc [--loops N]

Each ROM runs in its own process (the test modules read QUINTRA_TEST_ROM
at import). WRAM addresses come from each ROM's own .noi, so variables
that moved between the builds are still compared by meaning.
"""
import argparse
import hashlib
import json
import math
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

J_RIGHT, J_A = 0x01, 0x10
SCENARIOS = ["maxwill-wolfkin", "claw-wolfkin", "claw-sauran",
             "boss4-wolfkin", "boss7-wolfkin", "boss8-wolfkin",
             "crawlers16", "foldstar6", "boss3-idle", "boss7-idle"]


def symbols(rom):
    out = {}
    for line in Path(rom).with_suffix(".noi").read_text().splitlines():
        m = re.match(r"DEF (\S+) 0x([0-9A-Fa-f]+)$", line)
        if m:
            out[m.group(1)] = int(m.group(2), 16)
    return out


def after_input_poll(sym):
    lst = Path(HERE).parent / "obj/src/game/loop.lst"
    base = call = None
    for line in lst.read_text().splitlines():
        parts = line.split()
        if base is None and "_loop_run::" in line:
            base = int(parts[0], 16)
        elif base is not None and "call" in parts and "_input_poll" in parts:
            call = int(parts[0], 16)
            break
    if base is None or call is None:
        raise SystemExit("cannot find loop_run's input_poll call in loop.lst")
    return sym["_loop_run"] + call + 3 - base


def dump(rom, scenario, loops):
    os.environ["QUINTRA_TEST_ROM"] = os.path.abspath(rom)
    import perf_survey as ps
    from test_will_max import boot, clear_arena
    sym = symbols(rom)
    ent, ply = sym["_entities"], sym["_player"]
    run_state, rng = sym["_run_state"], sym["_rng_state"]
    keys = [sym["_input_" + n] for n in ("keys", "prev", "pressed", "released")]
    site = after_input_poll(sym)
    pokes = []          # per-loop memory pokes: fn(pb, loop)

    def press(mask_for):
        state = {"prev": 0}

        def poke(pb, n):
            k = mask_for(n)
            prev = state["prev"]
            for a, v in zip(keys, (k, prev, k & ~prev & 0xFF, prev & ~k & 0xFF)):
                pb.memory[a] = v
            state["prev"] = k
        return poke

    if scenario == "maxwill-wolfkin":
        from test_will_max_v2 import arm
        pb = boot(0, clock=ps.BOOT_CLOCK)
        clear_arena(pb)
        ps.crowd(pb, 8, x0=40, y0=24)
        pb.tick(10)
        arm(pb)
        pokes.append(lambda pb, n: ps.keep_alive(pb))
        pokes.append(press(lambda n: (J_RIGHT | J_A) if n < 24 else 0))
    elif scenario.startswith("claw-"):
        from test_wolfkin_longsword import spawn_foe
        cid = {"wolfkin": 0, "sauran": 1}[scenario[5:]]
        pb = boot(cid)
        clear_arena(pb)
        cx, cy = 88, 80
        foes = [spawn_foe(pb, cx + round(24 * math.cos(k * math.pi / 5)) - 4,
                          cy + round(24 * math.sin(k * math.pi / 5)) - 4, hp=250)
                for k in range(10)]
        hold = sym["_room_continue_hold"]

        def ring(pb, n):
            pb.memory[hold] = 200
            pb.memory[ps.PLAYER + 15] = 120
            for e in foes:
                pb.memory[e] = 2
                pb.memory[e + 1] |= 0x07
                pb.memory[e + 14] = 250
        pokes.append(ring)
        pokes.append(press(lambda n: J_A if n % 4 < 2 else 0))
    elif scenario in ("crawlers16", "foldstar6"):
        # perf_survey's "16 crawlers fixed" / "Fold Star x6": no input.
        n, eid, tile = (16, 0, 20) if scenario == "crawlers16" else (6, 11, 72)
        pb = boot(0, clock=ps.BOOT_CLOCK)
        clear_arena(pb)
        ps.crowd(pb, n, eid, tile)
        pokes.append(lambda pb, n: ps.keep_alive(pb))
    elif scenario.endswith("-idle"):
        # perf_survey's boss scenarios: phase 2, the hero standing still.
        from test_boss_identity import enter_boss
        stage = int(scenario[4]) - 1
        pb, boss = enter_boss(stage, keep_open=True, clock=ps.BOSS_CLOCK)
        ps.put16(pb, ps.PLAYER + 9, 72)
        ps.put16(pb, ps.PLAYER + 11, 104)
        pb.memory[boss + 14] = pb.memory[boss + 23] >> 1
        pokes.append(lambda pb, n: ps.keep_alive(pb))
    elif scenario.startswith("boss"):
        from test_boss_identity import enter_boss
        stage = int(scenario[4]) - 1
        pb, boss = enter_boss(stage, keep_open=True, clock=ps.BOSS_CLOCK)
        ps.put16(pb, ps.PLAYER + 9, 72)
        ps.put16(pb, ps.PLAYER + 11, 104)

        def guard(pb, n):
            ps.keep_alive(pb)
            pb.memory[ps.PLAYER + 15] = 120
        pokes.append(guard)
        pokes.append(press(lambda n: J_A if n % 4 < 2 else 0))
    else:
        raise SystemExit(f"unknown scenario {scenario}")

    hashes = []
    shots = [0]         # player-shot slot-loops seen: proof the scenario swings
    mem = pb.memory

    def on_tick(_):
        n = len(hashes)
        if n >= loops:
            return
        blob = bytes(mem[a] for a in range(ent, ent + 32 * 28))
        blob += bytes(mem[a] for a in range(ply, run_state))
        blob += bytes(mem[a] for a in range(rng, rng + 4))
        hashes.append(hashlib.sha1(blob).hexdigest()[:16])
        shots[0] += sum(1 for k in range(32)
                        if blob[k * 28 + 1] & 0x11 == 0x11 and blob[k * 28] == 1)
        for f in pokes:
            f(pb, n)

    pb.hook_register(site >> 16, site & 0xFFFF, on_tick, None)
    frames = 0
    while len(hashes) < loops and frames < loops * 8:
        pb.tick()
        frames += 1
    pb.stop(save=False)
    return {"loops": len(hashes), "frames": frames, "hashes": hashes,
            "shots": shots[0]}


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("roms", nargs="*")
    ap.add_argument("--loops", type=int, default=400)
    ap.add_argument("--scenario", action="append")
    ap.add_argument("--dump", action="store_true", help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    scenarios = a.scenario or SCENARIOS
    if a.dump:
        print(json.dumps(dump(a.roms[0], scenarios[0], a.loops)))
        return 0
    if len(a.roms) != 2:
        ap.error("give OLD.gbc NEW.gbc")
    bad = 0
    for sc in scenarios:
        res = []
        for rom in a.roms:
            out = subprocess.run([sys.executable, __file__, "--dump", "--loops",
                                  str(a.loops), "--scenario", sc, rom],
                                 capture_output=True, text=True, check=True)
            res.append(json.loads(out.stdout.strip().splitlines()[-1]))
        old, new = res
        n = min(old["loops"], new["loops"])
        diff = next((k for k in range(n) if old["hashes"][k] != new["hashes"][k]), None)
        ok = diff is None and n == a.loops
        bad += not ok
        speed = (f"frames {old['frames']} -> {new['frames']}, "
                 f"player shots {old['shots']}")
        print(f"[replay] {sc:16s} {n} loops  {speed:40s} "
              + ("IDENTICAL" if ok else f"DIVERGES at loop {diff}"), flush=True)
    print(f"[replay] {'PASS' if not bad else 'FAIL'}: {len(scenarios) - bad}"
          f"/{len(scenarios)} scenarios identical loop for loop")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
