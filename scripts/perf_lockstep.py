#!/usr/bin/env python3
"""Lockstep proof that a performance change alters nothing but time (#1843).

A Colossus fight is started on OLD. At one pass of the game loop its whole
memory (WRAM, HRAM, OAM, both VRAM banks) is copied into NEW at the same place
in the code, and both then play the same inputs, given by pass, not by frame.
After every pass all of WRAM, the sprites (shadow OAM) and the background maps
are compared byte by byte. Bytes that differ are listed by their symbol: only
what runs on the frame clock (the music, the frame counters) may.

Needs two builds with the same WRAM layout and the same loop.c, and this tree's
obj/ to find the place. usage:

    PYTHONPATH=scripts/quintra_sitecustomize uv run --with pyboy \\
        python scripts/perf_lockstep.py OLD.gbc NEW.gbc --stage 1 --loops 1500
"""
import argparse
import json
import os
import random
import subprocess
import sys
import zlib
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from perf_replay_compare import after_input_poll, symbols  # noqa: E402
from quintra_vram import vram, vram_write  # noqa: E402

HEROES = ("Wolfkin", "Sauran", "Corvin", "Picsean", "Vespine")
DPAD, A, B = (0, 1, 2, 4, 8, 5, 6, 9, 10), 0x10, 0x20
# What real time drives, and so a faster build moves against the passes. Each was
# read in the code; anything else that differs fails.
CLOCKED = ("_music", "_audio", "_sfx", "_song", "_sys_time", "_loop_frame",
           "_loop_pass_ly", "_loop_pass_vbl",           # when this pass began
           "_g_vbl_ticks", "_g_vbl_epoch", "_room_run_clock_fraction")
CLOCKED_AT = {"_pend_kind", "_pend_kind+1", "_pend_kind+2",   # sfx.c: a sound's second
              "_pend_kind+3", "_pend_kind+4",           # note, how long a channel is busy
              "_title_hold+8", "_title_hold+9", "_title_hold+10",     # sfx_will.c
              "_run_state+7", "_run_state+8",           # run_timer, seconds
              "_br_shut_at",                            # run_timer when Briar Crown last shut
              "_bark_state",                            # sys_time when a bark began
              "_fight_soak_quiet+1",                    # fight_relief.c block_sfx_at
              "_corvin_prop+4", "_corvin_prop+5",       # sfx_impact.c ting_at, thump_at
              "_powerup_drop_cool+1",                   # powerup.c: run_timer at the last drop
              "_melody_lock_priority",                  # sfx.c: freed when the lock's frames run out
              "_will_charge_fraction+7", "_will_charge_fraction+8",     # sfx_powerup.c, its note
              "_trap_holes+21", "_trap_holes+22"}       # music_fx.c, the instruments' taps


def regions(pb):
    return (bytes(pb.memory[0xC000:0xE000]), bytes(vram(pb, 0, 0x9800, 0xA000)),
            bytes(vram(pb, 1, 0x9800, 0xA000)))


def prism_room(stage, hero):
    """The Prism Toggle chamber test_prism_toggle.py plays in this stage."""
    from test_prism_toggle import PL, find_case
    from test_stage_archetypes import generated_room
    seed, _role, cell = find_case(stage)
    pb = generated_room(stage, seed, local_room=cell, keep_running=True)
    pb.memory[PL] = hero                 # after the class screen: the weapon, not the art
    return pb, None


def play(rom, stage, hero, act, seed, loops, start, out, prism):
    os.environ["QUINTRA_TEST_ROM"] = os.path.abspath(rom)
    from test_boss_identity import EN, PL, enter_boss
    sym = symbols(rom)
    site = after_input_poll(sym)
    keys = [sym["_input_" + n] for n in ("keys", "prev", "pressed", "released")]
    pb, boss = prism_room(stage, hero) if prism else enter_boss(stage, keep_open=True, hero=hero)
    m = pb.memory
    for _ in range(90):
        pb.tick()
    rnd = random.Random(seed)
    trail, st = [], {"n": -1, "prev": 0, "pad": 0, "a": 0, "b": 0}

    def on_pass(_):
        n = st["n"] = st["n"] + 1
        if n > loops:
            return
        if n == 0:
            if start.exists():
                raw = zlib.decompress(start.read_bytes())
                m[0xC000:0xE000] = list(raw[:0x2000])
                for b in (0, 1):
                    vram_write(pb, b, 0x8000, list(raw[0x2000 + b * 0x2000:0x4000 + b * 0x2000]))
                m[0xFE00:0xFEA0] = list(raw[0x6000:0x60A0])
                for k in range(0x7F):            # HRAM, the bank byte included
                    m[0xFF80 + k] = raw[0x60A0 + k]
            else:
                start.write_bytes(zlib.compress(
                    bytes(m[0xC000:0xE000]) + bytes(vram(pb, 0, 0x8000, 0xA000))
                    + bytes(vram(pb, 1, 0x8000, 0xA000))
                    + bytes(m[0xFE00:0xFEA0]) + bytes(m[0xFF80 + k] for k in range(0x7F))))
            if boss:
                m[boss + 14] = max(1, m[boss + 23] * (100, 70, 45, 20)[act] // 100)
        else:
            trail.append(regions(pb))
        if n % 12 == 0:
            st["pad"] = rnd.choice(DPAD)
            st["a"], st["b"] = rnd.random() < .7, rnd.random() < .12
        k = st["pad"] | (A if st["a"] and n % 6 < 3 else 0) | (B if st["b"] else 0)
        for at, v in zip(keys, (k, st["prev"], k & ~st["prev"] & 0xFF, st["prev"] & ~k & 0xFF)):
            m[at] = v
        st["prev"] = k
        if prism:
            # The burrows count real time (sys_time) and roll dice, so a faster
            # build moves them against the passes: off, each pass, for a room
            # entered again sets them up again.
            m[sym["_puzzle_spawner_state"]] = 0
        m[PL + 2] = m[PL + 1]                    # hits land; nobody dies

    pb.hook_register(site >> 16, site & 0xFFFF, on_pass, None)
    frames = 0
    while st["n"] <= loops and frames < loops * 6:
        pb.tick()
        frames += 1
    pb.stop(save=False)
    out.write_bytes(zlib.compress(b"".join(b"".join(t) for t in trail), 1))
    print(json.dumps({"passes": len(trail), "frames": frames}))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("roms", nargs=2)
    ap.add_argument("--stage", type=int, default=1, help="0-based")
    ap.add_argument("--prism", action="store_true",
                    help="the stage's Prism Toggle room, not its Colossus; --acts are only more inputs")
    ap.add_argument("--loops", type=int, default=1500)
    ap.add_argument("--seeds", type=int, default=1)
    ap.add_argument("--heroes", type=int, nargs="+", default=list(range(5)))
    ap.add_argument("--acts", type=int, nargs="+", default=[0, 1, 2, 3])
    ap.add_argument("--one", nargs=5)
    a = ap.parse_args()
    if a.one:
        hero, act, seed, start, out = a.one
        play(a.roms[0], a.stage, int(hero), int(act), int(seed), a.loops, Path(start), Path(out), a.prism)
        return 0
    old, new = (symbols(r) for r in a.roms)
    ram = {n: v for n, v in old.items() if 0xC000 <= v < 0xE000 and not n.startswith("l_")}
    moved = [n for n, v in ram.items() if new.get(n) != v]
    assert not moved, f"WRAM moved between the builds: {moved[:6]}"
    names = sorted((v, n) for n, v in ram.items())
    stack = max(v for v, _ in names)         # s__HEAP_END: no variable lies above it
    tmp = Path(os.environ.get("TMPDIR", Path(HERE).parent / "tmp"))
    bad, total, before, after = {}, 0, 0, 0
    for seed in range(a.seeds):
        for hero in a.heroes:
            for act in a.acts:
                start = tmp / f"lock-{os.getpid()}.start"
                start.unlink(missing_ok=True)
                got = []
                for k, rom in enumerate(a.roms):
                    out = tmp / f"lock-{os.getpid()}.{k}"
                    r = subprocess.run([sys.executable, __file__, rom, rom, "--stage", str(a.stage), "--loops",
                                        str(a.loops), *["--prism"][:a.prism], "--one", str(hero), str(act),
                                        str(seed * 100 + hero * 10 + act),
                                        str(start), str(out)], capture_output=True, text=True)
                    assert r.returncode == 0, r.stderr[-1500:]
                    got.append((json.loads(r.stdout.strip().splitlines()[-1]), zlib.decompress(out.read_bytes())))
                    out.unlink()
                start.unlink()
                (ia, da), (ib, db) = got
                n, size = min(ia["passes"], ib["passes"]), 0x3000
                first = None
                for p in range(n):
                    x, y = da[p * size:(p + 1) * size], db[p * size:(p + 1) * size]
                    if x == y:
                        continue
                    for i in range(size):
                        if x[i] == y[i]:
                            continue
                        if i >= 0x2000:
                            name = f"MAP bank {(i - 0x2000) // 0x800}"
                        else:
                            at = 0xC000 + i
                            if at >= stack:
                                continue         # below: the stack, dead bytes
                            base, name = [(v, s) for v, s in names if v <= at][-1]
                            name += f"+{at - base}" if at > base else ""
                        if name.startswith(CLOCKED) or name in CLOCKED_AT:
                            continue
                        first = first or (p, name)
                        bad[name] = bad.get(name, 0) + 1
                total, before, after = total + n, before + ia["frames"], after + ib["frames"]
                print(f"[lockstep] {HEROES[hero]:8s} act {act + 1} seed {seed}: {n} passes, frames "
                      f"{ia['frames']} -> {ib['frames']}, " + (f"DIFFERS at {first}" if first else "identical"), flush=True)
    print(f"[lockstep] {total} passes, frames {before} -> {after}; differing symbols: {bad or 'none'}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
