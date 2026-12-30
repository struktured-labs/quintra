#!/usr/bin/env python3
"""Emulator-free contracts for balance_arena's slice caps (#1473).

* The Colossus cap clears the slowest measured boss kill (stage 3's long
  tail, #1477) with room to spare: at 3 minutes CI's stage-3 smoke cut off
  a fight 8 HP from the kill and its win rate counted it as a loss.
* With no --boss-frames, each kind gets its own cap, and Hexa's clears the
  step-7 kill time (#1458) with room to spare: under the old shared
  3-minute cap every surviving Hexa slice ended as a timeout, and 0/12 wins
  read as a balance verdict.
* An explicit --boss-frames still caps every non-entry kind (the sweeps that
  pass one keep their exact behaviour); entry rooms keep --room-frames.
* A timeout is never silent: balance_arena's outcome summary names it per
  kind with a WARNING, and balance_report shows it as its own column and
  warns on stderr. A run with no timeout prints no warning.
"""
from __future__ import annotations

import csv
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from balance_arena import (BOSS_FRAMES_DEFAULT, BOSS_KILL_FRAMES_MAX, FIELDS,  # noqa: E402
                           HEXA_STEP7_KILL_FRAMES_MAX, MINIBOSS_FRAMES_DEFAULT,
                           KIND_FRAMES_DEFAULT, KINDS, build_parser, outcome_summary,
                           slice_cap, input_mode, A_A, A_B, A_LEFT, A_UP)
from quintra_tmp import tmp_root  # noqa: E402
from test_balance_harness import synthetic  # noqa: E402

FPS = 60
# #1473: a step-7 Hexa kill takes 4.0-4.6 minutes in the issue's sweeps.
HEXA_KILL_MIN_REPORTED = int(4.6 * 60 * FPS)


def test_input_stats_are_opt_in():
    assert not build_parser().parse_args([]).input_stats
    assert build_parser().parse_args(["--kinds", "hexa", "--input-stats"]).input_stats
    assert "input_stats" not in FIELDS
    for extra in (0, A_B):
        assert input_mode(extra) == "still"
        assert input_mode(extra | A_A) == "fire"
        for pad in (A_UP, A_LEFT | A_UP):
            assert input_mode(extra | pad) == "walk"
            assert input_mode(extra | pad | A_A) == "tap"


def test_hexa_cap_clears_the_step7_kill():
    cap = KIND_FRAMES_DEFAULT["hexa"]
    # The recorded slowest kill must itself cover the issue's 4.6 minutes,
    # or the margin below would be measured against too short a fight.
    assert HEXA_STEP7_KILL_FRAMES_MAX >= HEXA_KILL_MIN_REPORTED, HEXA_STEP7_KILL_FRAMES_MAX
    assert cap >= 2 * HEXA_STEP7_KILL_FRAMES_MAX, (
        f"hexa default cap {cap} frames is under twice the slowest step-7 kill "
        f"({HEXA_STEP7_KILL_FRAMES_MAX}): long kills would end as timeouts")
    assert cap > BOSS_FRAMES_DEFAULT


def test_boss_cap_clears_the_slowest_colossus_kill():
    assert BOSS_KILL_FRAMES_MAX > MINIBOSS_FRAMES_DEFAULT, (
        "the measured slow kill should be the one the old 3-minute cap cut off")
    assert BOSS_FRAMES_DEFAULT >= 2 * BOSS_KILL_FRAMES_MAX, (
        f"boss default cap {BOSS_FRAMES_DEFAULT} frames is under twice the slowest "
        f"Colossus kill ({BOSS_KILL_FRAMES_MAX}): long stage-3 fights would end as timeouts")
    assert KIND_FRAMES_DEFAULT["boss"] == BOSS_FRAMES_DEFAULT


def test_default_is_per_kind():
    args = build_parser().parse_args([])
    assert args.boss_frames is None, "--boss-frames must default to unset (per-kind caps)"
    for kind in KINDS:
        want = args.room_frames if kind == "entry" else KIND_FRAMES_DEFAULT[kind]
        assert slice_cap(kind, args.boss_frames, args.room_frames) == want, kind
    assert set(KIND_FRAMES_DEFAULT) == set(KINDS) - {"entry"}, "every non-entry kind needs a cap"


def test_explicit_cap_overrides_every_kind():
    args = build_parser().parse_args(["--boss-frames", "43200", "--room-frames", "900"])
    for kind in KINDS:
        want = 900 if kind == "entry" else 43200
        assert slice_cap(kind, args.boss_frames, args.room_frames) == want, kind
    args = build_parser().parse_args(["--boss-frames", "5000"])
    assert slice_cap("hexa", args.boss_frames, args.room_frames) == 5000


def rows_with(outcomes):
    return [dict(kind=k, outcome=o) for k, o in outcomes]


def test_summary_warns_on_a_timeout():
    caps = {"hexa": 43200, "boss": 10800}
    lines, warnings = outcome_summary(
        rows_with([("hexa", "cleared"), ("hexa", "died"), ("hexa", "timeout"),
                   ("boss", "cleared")]), caps)
    assert any("hexa" in l and "timeout 1" in l for l in lines), lines
    assert len(warnings) == 1 and "WARNING" in warnings[0], warnings
    w = warnings[0]
    assert "1 of 3 hexa" in w and "43200" in w and "NOT a loss" in w, w
    lines, warnings = outcome_summary(rows_with([("hexa", "cleared"), ("hexa", "died")]), caps)
    assert not warnings, warnings
    assert any("timeout 0" in l for l in lines), lines


def test_report_shows_timeouts():
    with tempfile.TemporaryDirectory(dir=tmp_root()) as d:
        tmp = Path(d)
        path = tmp / "arena.csv"
        synthetic(path, s3_wins=2, status_deaths=0)
        rows = list(csv.DictReader(path.open()))
        # One stage-3 average boss fight cut off by its cap instead of won.
        for r in rows:
            if r["skill"] == "average" and r["stage"] == "3" and r["kind"] == "boss" \
                    and r["outcome"] == "cleared":
                r["outcome"] = "timeout"
                break
        with path.open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=FIELDS)
            w.writeheader()
            w.writerows(rows)
        path.with_suffix(".json").write_text(json.dumps({"frames_cap": {"boss": 10800}}))
        out = tmp / "report"
        res = subprocess.run([sys.executable, str(ROOT / "scripts/balance_report.py"), str(path),
                              "--out", str(out), "--trials", "200"],
                             capture_output=True, text=True)
        assert res.returncode == 0, res.stdout + res.stderr
        assert "WARNING" in res.stderr and "10800-frame cap" in res.stderr, res.stderr
        md = (out / "report.md").read_text()
        assert "timeouts (cut off, not losses)" in md
        # The stage-3 table's average row: fights | win rate | deaths | timeouts.
        s3 = md.split("## Stage 3 Colossus", 1)[1].split("\n## ", 1)[0]
        header = next(l for l in s3.splitlines() if l.startswith("| tier |"))
        avg = next(l for l in s3.splitlines() if l.startswith("| average |"))
        col = [c.strip() for c in header.split("|")].index("timeouts (cut off, not losses)")
        assert [c.strip() for c in avg.split("|")][col] == "1", avg
        assert "(1 timed out)" in md, "the stage curve must name the cut-off fight"
        assert "**" in md and "NOT a loss" in md
        m = json.loads((out / "metrics.json").read_text())
        assert m["stage3_boss"]["average"]["timeouts"] == 1, m["stage3_boss"]["average"]
        # And no warning when nothing timed out.
        synthetic(path, s3_wins=2, status_deaths=0)
        res = subprocess.run([sys.executable, str(ROOT / "scripts/balance_report.py"), str(path),
                              "--out", str(out), "--trials", "200"],
                             capture_output=True, text=True)
        assert res.returncode == 0 and "WARNING" not in res.stderr, res.stderr


def main() -> int:
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for t in tests:
        t()
        print(f"[arena-caps] {t.__name__}: ok")
    print(f"[arena-caps] PASS {len(tests)} checks")
    return 0


if __name__ == "__main__":
    sys.exit(main())
