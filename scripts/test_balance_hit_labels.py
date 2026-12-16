#!/usr/bin/env python3
"""#1453: balance_rooms names every HP loss, across a tick and off the combat loop.

The #710 hook only saw the combat loop (body/shot) and the spike/fall
stumble, and the fight loop cleared it before every frame. So a hit whose
status_hostile_damage_taken ran at the end of one PyBoy tick, with its HP
write in the next, came out ``other``, and so did every hazard and special
outside the combat loop (Fold Bloom, caster bolts, fault lines, pits, the
Stage Reaper's mortal hit, rune-puzzle penalties, ...).

This replays recorded QA-sweep deaths (lane3's sweep, re-attributed on
#1371) with the real pilot (qa_sweep.run_task, unchanged) and
hook_hit_sources(..., hp_addr=...), attributes every HP loss with
HitSources.attribute, and checks:
  * every hooked HP write site is real code: the listing's bytes at each
    computed address match the ROM;
  * each pinned (frame, label[, enemy]) below, among them contacts whose
    write lands a tick after the hook ran and a fatal spike written by
    room_tick after combat_resolve returned;
  * no HP loss in these runs is ``other``.

The pins follow the pilot's trajectory on today's ROM. A gameplay change
that moves them is not a hook bug: rerun with --record and re-pin.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import qa_sweep  # noqa: E402
from balance_arena import noi_symbols  # noqa: E402
from balance_rooms import hook_hit_sources  # noqa: E402
from quintra_pyboy_env import DEFAULT_ROM, QuintraPyBoyEnv  # noqa: E402

STATES = ROOT / "tmp/stage-states"

# (task, frames to run, [(frame, label, enemy name or "")]).
CASES = [
    ("normal-wolfkin-s6-court-seed1234abcd", 6270,
     [(2208, "fold_bloom", ""), (2466, "fault", ""), (6267, "fault", "")]),
    ("normal-sauran-s7-court-seed5eed0001", 5625, [(5623, "pit", "")]),
    ("normal-wolfkin-s4-entry-seed5eed0001", 5345,
     # f5295's write lands a tick after its contact hook; f5340 is a spike
     # at 1 HP, written by room_tick after combat_resolve returned.
     [(5213, "reaper_mortal", ""), (5295, "body", "STAGE_REAPER"), (5340, "spikes", "")]),
    ("normal-wolfkin-s8-entry-seed5eed0001", 3785,
     [(2737, "fold_bloom", ""), (2886, "caster_bolt", ""), (3780, "rune_penalty", "")]),
    ("normal-wolfkin-s3-court-seed5eed0001", 3800,
     [(1608, "dot", ""), (3797, "body", "CINDER_MAW")]),
]


def enemy_ids():
    import re
    text = (ROOT / "src/generated/enemies.h").read_text()
    return {m.group(1): m.group(2) for m in re.finditer(r"#define ENEMY_(\w+)\s+(\d+)", text)}


_orig_load = QuintraPyBoyEnv.load_state
RUN: dict = {}


def _load_state(self, *a, **k):
    """qa_sweep.run_task loads its state on a fresh emulator: hook it, and
    attribute every HP loss frame by frame."""
    r = _orig_load(self, *a, **k)
    pb, mem = self.pb, self.pb.memory
    hp = self.addrs["_player"] + 2
    src = hook_hit_sources(pb, noi_symbols(Path(DEFAULT_ROM)), self.addrs["_entities"],
                           hp_addr=hp)
    tick, frame = pb.tick, [0]
    losses = RUN["losses"] = []

    def one():
        before = mem[hp]
        src.clear()
        out = tick()
        frame[0] += 1
        if mem[hp] < before:
            # This tick's #710 records: empty for a hit whose record (or
            # whole write) came a tick earlier.
            legacy = src[-1] if len(src) else ("", "")
            losses.append((frame[0], before, mem[hp]) + src.attribute(before) + legacy)
        return out

    def ticks(count=1, *_a, **_k):
        out = True
        for _ in range(count):
            out = one()
        return out

    pb.tick = ticks
    return r


def run_case(name, frames):
    args = argparse.Namespace(
        rom=Path(DEFAULT_ROM), state_dir=STATES, heroes=["wolfkin", "sauran"],
        difficulty=["normal"], stages="2-8", kinds=["entry", "court"], frames=frames,
        boss_frames=frames, seeds=[0x1234ABCD, 0x2, 0x5EED0001], shot_every=100000,
        out=ROOT / "builds/balance-hit-labels")
    task = next(t for t in qa_sweep.state_tasks(args) if t["name"] == name)
    QuintraPyBoyEnv.load_state = _load_state
    try:
        qa_sweep.run_task(task)
    finally:
        QuintraPyBoyEnv.load_state = _orig_load
    return RUN["losses"]


def rom_reader(data: bytes):
    return lambda a: data[(a & 0xFFFF) if a >> 16 == 0 else (a >> 16) * 0x4000 + (a & 0xFFFF) - 0x4000]


def check_sites() -> None:
    """damage_sites places every write on the code its listing shows, and
    refuses a ROM its obj/ did not build."""
    from balance_rooms import damage_sites
    syms = noi_symbols(Path(DEFAULT_ROM))
    rom = Path(DEFAULT_ROM).read_bytes()
    sites = damage_sites(syms, rom_reader(rom))      # raises on any opcode mismatch
    labels = set(sites.values())
    for lab in ("contact", "spikes", "pit", "fault", "fold_bloom", "caster_bolt",
                "reaper_mortal", "rune_penalty", "dot", "floor_hazard"):
        assert lab in labels, f"no HP write site labelled {lab}"
    first = min(sites)
    bank, lo = first >> 16, first & 0xFFFF
    off = lo if bank == 0 else bank * 0x4000 + lo - 0x4000
    wrong = bytearray(rom)
    wrong[off] ^= 0xFF
    try:
        damage_sites(syms, rom_reader(bytes(wrong)))
    except RuntimeError as e:
        assert "do not match the loaded ROM" in str(e), e
    else:
        raise AssertionError("damage_sites accepted a ROM its obj/ did not build")
    print(f"[hit-labels] ok   {len(sites)} HP write sites, each on its listing's opcode; "
          "a foreign ROM is refused", flush=True)


def check_attribute() -> None:
    """HitSources.attribute on hand-made logs (the review cases of #1453)."""
    from balance_rooms import HitSources
    mem = {0: 0}

    def run(hp_before, steps, hp_now, carry=None):
        src = HitSources(mem, 0, None)
        src.log = list(carry or [])
        for label, kind, hp in steps:
            mem[0] = hp
            src.enter(label, kind)
        mem[0] = hp_now
        return src.attribute(hp_before), src

    cases = [
        ("heal then hit", (5, [("regen", "", 5), ("body", "7", 6), ("contact", "", 6)], 4), ("body", "7")),
        ("dot then fatal contact", (3, [("dot", "", 3), ("shot", "14", 2), ("contact", "", 2)], 0), ("shot", "14")),
        ("record then write", (6, [("body", "11", 6), ("contact", "", 6)], 4), ("body", "11")),
        ("hazard", (6, [("fault", "", 6)], 4), ("fault", "")),
        ("no site", (6, [], 4), ("other", "")),
        ("stale carry", (3, [], 1, [("pit", "", 5)]), ("other", "")),
        ("pending carry", (3, [], 1, [("pit", "", 3)]), ("pit", "")),
    ]
    for name, (hb, steps, now, *carry), want in cases:
        got, _ = run(hb, steps, now, carry[0] if carry else None)
        assert got == want, f"{name}: want {want} got {got}"
    # A tick that ends between the record and the combat loop's store keeps
    # the record, so the next tick names the body, not the internal label.
    _, src = run(6, [("body", "11", 6), ("spikes", "", 6), ("contact", "", 6)], 6)
    src.clear()
    mem[0] = 4
    got = src.attribute(6)
    assert got == ("body", "11"), f"contact across a tick: got {got}"
    print(f"[hit-labels] ok   attribute: {len(cases) + 1} hand-made logs", flush=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--record", action="store_true", help="print every loss; check nothing")
    a = ap.parse_args()
    ids = enemy_ids()
    check_sites()
    check_attribute()
    failed, cross_tick = [], []
    for name, frames, pins in CASES:
        losses = run_case(name, frames)
        got = {f: (lab, kind) for f, _b, _h, lab, kind, _ol, _ok in losses}
        assert len(got) == len(losses)
        old = {f: (ol, ok) for f, _b, _h, _l, _k, ol, ok in losses}
        if a.record:
            for f, b, h, lab, kind, ol, ok in losses:
                print(f"[hit-labels] {name} f{f} {b}->{h} {lab} {kind} (tick record: {ol} {ok})", flush=True)
            continue
        bad = []
        for f, lab, enemy in pins:
            want = (lab, ids[enemy] if enemy else "")
            have = got.get(f)
            if have is None or have[0] != want[0] or (enemy and have[1] != want[1]):
                bad.append(f"f{f} want {want} got {have}")
            o = old.get(f)
            if have == want or (have and not enemy and have[0] == want[0]):
                if want[0] in ("body", "shot") and o is not None and o[0] == "":
                    cross_tick.append(f"{name} f{f}")
        other = [(f, lab) for f, (lab, _k) in got.items() if lab.startswith("other")]
        if other:
            bad.append(f"unattributed losses at {other}")
        print(f"[hit-labels] {'ok  ' if not bad else 'FAIL'} {name}: "
              f"{len(losses)} losses, labels {sorted({v[0] for v in got.values()})}"
              + (f" <- {bad}" if bad else ""), flush=True)
        if bad:
            failed.append(name)
    if a.record:
        return 0
    # The carry is only guarded if some pinned contact really lands a tick
    # after its record (this tick saw no #710 record at all).
    print(f"[hit-labels] cross-tick contacts pinned: {cross_tick}", flush=True)
    if len(cross_tick) < 2:
        failed.append("fewer than 2 pinned contacts cross a tick; re-pin")
    if failed:
        print(f"[hit-labels] FAIL {failed}", flush=True)
        return 1
    print(f"[hit-labels] PASS {len(CASES)} recorded QA deaths: every HP loss named, "
          "cross-tick contacts and hazards included", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
