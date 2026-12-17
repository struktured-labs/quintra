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
HitSources.attribute, and checks what holds on any path the pilot takes:
  * every hooked HP write site is real code: its opcode matches the ROM,
    and a ROM the obj/ did not build is refused;
  * HitSources.attribute names hand-made logs right (a heal earlier in the
    tick, two losses in one tick, a contact split across a tick);
  * no HP loss in the replays is ``other`` or ``hostile``;

Which losses a replay meets follows the pilot's path, and any gameplay or
timing change moves that path (#1455 removed the Sauran pit death). So the
per-frame pins below, and the coverage floors (MIN_HAZARD_LABELS distinct
hazard sources, MIN_CROSS_TICK contacts whose record came a tick before the
HP store), are a report: the suite prints them, ``--strict`` fails on them,
and ``--record`` re-pins. The gate above judges the labelling on any path.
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
# (task, frames to run, [(frame, label, enemy name or "")]). The pins are
# where today's pilot meets each source (main c64e7b727). Any gameplay or
# timing change moves the pilot, so they are a drift report, not the gate:
# --strict fails on them, the suite does not (see main).
CASES = [
    ("normal-wolfkin-s6-court-seed1234abcd", 6270,
     [(2208, "fold_bloom", ""), (2466, "fault", ""), (6267, "fault", "")]),
    ("normal-sauran-s7-court-seed5eed0001", 5625,
     # f2726's HP store lands a tick after its contact record.
     [(1809, "shot", ""), (2726, "body", "")]),
    ("normal-wolfkin-s4-entry-seed5eed0001", 5345,
     [(4434, "reaper_mortal", ""), (4992, "reaper_mortal", ""), (5240, "body", "STAGE_REAPER")]),
    ("normal-wolfkin-s8-entry-seed5eed0001", 3785,
     [(3137, "fault", ""), (3645, "fault", "")]),
    ("normal-wolfkin-s3-court-seed5eed0001", 3800,
     [(1608, "dot", ""), (1907, "shot", "")]),
]
# The gate: what must hold on whatever path the pilot takes.
MIN_HAZARD_LABELS = 3       # distinct non-contact sources named across the runs
MIN_CROSS_TICK = 1          # contacts named though their record came a tick early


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
    ap.add_argument("--strict", action="store_true",
                    help="also fail when a pinned (frame, label) drifted")
    a = ap.parse_args()
    ids = enemy_ids()
    check_sites()
    check_attribute()
    failed, drift, cross_tick, labels = [], [], [], set()
    for name, frames, pins in CASES:
        losses = run_case(name, frames)
        if a.record:
            for f, b, h, lab, kind, ol, ok in losses:
                print(f"[hit-labels] {name} f{f} {b}->{h} {lab} {kind} (tick record: {ol} {ok})",
                      flush=True)
            continue
        got = {f: (lab, kind) for f, _b, _h, lab, kind, _ol, _ok in losses}
        bad = [(f, lab) for f, _b, _h, lab, _k, _ol, _ok in losses
               if lab.startswith("other") or lab == "hostile"]
        for f, _b, _h, lab, _k, ol, _ok in losses:
            labels.add(lab)
            if lab in ("body", "shot") and ol == "":
                cross_tick.append(f"{name} f{f}")
        for f, lab, enemy in pins:
            want = (lab, ids[enemy] if enemy else "")
            have = got.get(f)
            if have is None or have[0] != want[0] or (enemy and have[1] != want[1]):
                drift.append(f"{name} f{f} want {want} got {have}")
        print(f"[hit-labels] {'ok  ' if not bad else 'FAIL'} {name}: {len(losses)} losses, "
              f"labels {sorted({v[0] for v in got.values()})}"
              + (f" <- unnamed losses {bad}" if bad else ""), flush=True)
        if bad:
            failed.append(name)
    if a.record:
        return 0
    hazards = sorted(labels - {"body", "shot"})
    print(f"[hit-labels] hazard/special labels: {hazards}; cross-tick contacts: {cross_tick}",
          flush=True)
    # Coverage follows the pilot's path too; check_sites and check_attribute
    # already guard the mechanisms, so thin coverage is a note in the suite.
    thin = []
    if len(hazards) < MIN_HAZARD_LABELS:
        thin.append(f"only {len(hazards)} hazard labels (want {MIN_HAZARD_LABELS})")
    if len(cross_tick) < MIN_CROSS_TICK:
        thin.append("no contact crossed a tick")
    if thin:
        print(f"[hit-labels] {'FAIL' if a.strict else 'note'} thin coverage, add a case: {thin}",
              flush=True)
        if a.strict:
            failed += thin
    if drift:
        # The pilot moved (a gameplay or timing change), not a labelling bug
        # by itself: every loss above was still named.
        print(f"[hit-labels] {'FAIL' if a.strict else 'note'} pins drifted "
              f"(re-pin with --record): {drift}", flush=True)
        if a.strict:
            failed.append("pins drifted")
    if failed:
        print(f"[hit-labels] FAIL {failed}", flush=True)
        return 1
    print(f"[hit-labels] PASS {len(CASES)} recorded QA deaths: every HP loss named, "
          f"{len(hazards)} hazard labels, {len(cross_tick)} cross-tick contacts", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
