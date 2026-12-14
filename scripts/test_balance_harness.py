#!/usr/bin/env python3
"""Emulator-free contracts for the human-skill balance harness.

* The Lua (mGBA whole-run) and Python (PyBoy slice) skill tiers stay equal.
* The Lua per-stage CSV header matches the number of fields it writes.
* The report generator computes the stage-3 boss and status-death gates
  correctly on a synthetic sweep, and --check fails when they are breached.
* The room report computes status-death lift against fight time and the
  plain-hit control, ignores a proc on the killing blow, and gates on lift.
* The room pilot never walks out through a door.
* The balance bot's rune controller reads the cartridge's note-plate tiles
  and plate layouts, not a stale tile id (#601), and its phase-switch
  policy reads rune_row.c's plates and echo flash (#608).
"""
from __future__ import annotations

import csv
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from balance_arena import FIELDS, PROFILES  # noqa: E402

LUA = (ROOT / "scripts/quintra_human_model.lua").read_text()


def lua_profiles() -> dict:
    start = LUA.index("QH_PROFILES = {") + len("QH_PROFILES = {")
    block = LUA[start:LUA.index("\n}\n", start)]
    out = {}
    marks = list(re.finditer(r"(\w+) =\s*\{", block))
    for i, mk in enumerate(marks):
        name = mk.group(1)
        body = block[mk.end():marks[i + 1].start() if i + 1 < len(marks) else len(block)]
        vals = {}
        for key, val in re.findall(r"(\w+)=(\{[^}]*\}|[0-9.]+)", body):
            vals[key] = (tuple(int(x) for x in re.findall(r"\d+", val))
                         if val.startswith("{") else float(val))
        out[name] = vals
    return out


def test_profiles_match():
    lua = lua_profiles()
    assert set(lua) == set(PROFILES), (set(lua), set(PROFILES))
    for tier, prof in PROFILES.items():
        for key, val in prof.items():
            got = lua[tier][key]
            want = tuple(val) if isinstance(val, tuple) else float(val)
            assert got == want, f"{tier}.{key}: lua {got} != python {want}"


def test_stage_header_matches_row():
    header = re.search(r'QH_STAGE_HEADER = "([^"]+)"', LUA).group(1).split(",")
    fmt = LUA[LUA.index("local function csv_row"):]
    fmt = re.search(r'string\.format\(\s*"([^"]+)"', fmt).group(1)
    assert len(fmt.split(",")) == len(header), (len(fmt.split(",")), len(header))


def synthetic(path: Path, s3_wins: int, status_deaths: int):
    rows = []
    for tier in ("average", "nonexpert"):
        for stage in range(1, 10):
            for seed in range(4):
                won = stage != 3 or seed < s3_wins
                died = not won
                rows.append(dict(
                    skill=tier, seed=seed, hero="corvin", **{"class": 2}, stage=stage,
                    kind="boss", difficulty="normal",
                    outcome="cleared" if won else "died", frames=3000 + stage * 100,
                    dmg_taken=8, dmg_dealt=60, hits=4, hp_start=14, hp_end=0 if died else 6,
                    hp_min=0 if died else 6, hp_max=14, boss_hp_start=60,
                    boss_hp_end=0 if won else 20, burst_max_2s=6, burst_spikes=1,
                    status_lands=1, status_harmful=1, status_in_boss=1, status_low_hp=0,
                    status_kinds="bleed:1",
                    death_status_kind="bleed" if died and seed < status_deaths else "",
                    death_status_age=60 if died and seed < status_deaths else -1,
                    death_status_active="", death_burst_2s=6 if died else 0,
                    missed_dodges=3, lapses=2))
                rows.append(dict(rows[-1], kind="entry", outcome="cleared", frames=1800,
                                 death_status_kind="", death_status_age=-1))
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)


def run_report(tmp: Path, csv_path: Path, th: dict) -> tuple[int, dict]:
    th_path = tmp / "th.json"
    th_path.write_text(json.dumps(th))
    out = tmp / "report"
    res = subprocess.run([sys.executable, str(ROOT / "scripts/balance_report.py"), str(csv_path),
                          "--out", str(out), "--trials", "200", "--check", str(th_path)],
                         capture_output=True, text=True)
    assert (out / "report.md").exists(), res.stdout + res.stderr
    return res.returncode, json.loads((out / "metrics.json").read_text())


def test_report_gates():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        csv_path = tmp / "arena.csv"
        synthetic(csv_path, s3_wins=3, status_deaths=0)
        th = {"stage3_tier": "average", "stage3_boss_win_rate_min": 0.5,
              "status_death_share_max": 0.5, "status_min_deaths": 1}
        code, m = run_report(tmp, csv_path, th)
        assert code == 0, m
        assert abs(m["stage3_boss"]["average"]["win_rate"] - 0.75) < 1e-9
        synthetic(csv_path, s3_wins=1, status_deaths=4)
        code, m = run_report(tmp, csv_path, th)
        assert code == 1
        assert m["status_pooled"]["share"] == 1.0
        assert any(s["stage"] == 3 for s in m["spikes"])


def synthetic_rooms(path: Path, killing_blow_proc: bool):
    """Ten stage-3 average fights; five die 2 s after a Burn lands."""
    from balance_rooms import EVENT_FIELDS, FIGHT_FIELDS
    rows, events = [], []
    for seed in range(10):
        died = seed < 5
        frames = 6000
        base = dict(skill="average", seed=seed, hero="corvin", stage=3, difficulty="normal",
                    room_id=40, fixture=f"room-s03-corvin-normal-{seed:02d}.pyboy")
        rows.append(dict(base, **{"class": 2}, enemy_kinds="14 25", cinder=1,
                         outcome="died" if died else "cleared", frames=frames, hits=3,
                         dmg_taken=14 if died else 4, dot_dmg=0, hp_start=14, hp_end=0 if died else 10,
                         hp_min=0 if died else 10, hp_max=14, lands=1, harmful=1, unreachable=0,
                         exposed5=300, exposed10=600, death_kind="burn" if died else "",
                         death_age=120 if died else -1, death_chain=""))
        blank = {k: "" for k in EVENT_FIELDS}

        def ev(frame, event, **kw):
            events.append(dict(blank, **base, frame=frame, event=event, hp=kw.pop("hp", 8),
                               hp_max=14, **kw))
        ev(1000, "hit", carrier="", procced=0)
        land = frames - 120 if died else 1000
        ev(land - 1, "hit", carrier="burn", procced=1)
        ev(land, "status", kind="burn", hp=6, crowd=1, hazard_near=0)
        if died:
            ev(frames, "hit", carrier="", procced=0, hp=0)
            if killing_blow_proc and seed == 0:
                ev(frames, "status", kind="stop", hp=0, crowd=1, hazard_near=0)
            ev(frames, "death", kind="burn")
    for p_, fields, data in ((path, FIGHT_FIELDS, rows),
                             (path.with_suffix(".events.csv"), EVENT_FIELDS, events)):
        with p_.open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            w.writerows(data)


def test_room_report():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        csv_path = tmp / "rooms-normal.csv"
        synthetic_rooms(csv_path, killing_blow_proc=True)
        th = {"rooms": {"tier": "average", "min_deaths": 4, "lift10_max_normal": 100.0}}
        (tmp / "th.json").write_text(json.dumps(th))
        cmd = [sys.executable, str(ROOT / "scripts/balance_rooms_report.py"), str(csv_path),
               "--out", str(tmp / "rep"), "--check", str(tmp / "th.json")]
        res = subprocess.run(cmd, capture_output=True, text=True)
        assert res.returncode == 0, res.stdout + res.stderr
        m = json.loads((tmp / "rep/rooms-metrics.json").read_text())["normal"]
        l10 = m["stages_1_3_tier"]["average"]["lift10"]
        # 5/5 deaths sit 2 s after a Burn (the Stop on the killing blow is
        # ignored). 10 s windows: five full (597 frames) plus five cut to
        # 120 frames by the death, over 60000 fight frames.
        exposure = (5 * 597 + 5 * 120) / 60000
        assert l10["near"] == 5 and l10["deaths"] == 5, l10
        assert abs(l10["exposure"] - exposure) < 1e-9, l10
        assert abs(l10["lift"] - 1 / exposure) < 1e-6, l10
        burn = m["all"]["status"]["burn"]
        assert burn["proc"] == 1.0 and burn["lands"] == 10 and burn["hp_med"] == 3.0, burn
        assert m["cinder"]["outcome"]["fights"] == 10
        th["rooms"]["lift10_max_normal"] = 10.0
        (tmp / "th.json").write_text(json.dumps(th))
        assert subprocess.run(cmd, capture_output=True, text=True).returncode == 1


def test_pilot_keeps_inside():
    from balance_rooms import keep_inside
    obs = dict(x=4, y=60, world_width=248, world_height=248)
    assert keep_inside(obs, 0x08 | 0x10) == 0x10        # no LEFT out the west door
    assert keep_inside(dict(obs, x=230), 0x02) == 0       # no RIGHT out the east door
    assert keep_inside(dict(obs, x=120, y=230), 0x04 | 0x02) == 0x02
    assert keep_inside(dict(obs, x=120, y=120), 0x0F) == 0x0F


def test_status_involved_and_trim_gates():
    """Burn within the 10 s window counts as status-involved; trim gates fire."""
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        csv_path = tmp / "rooms-normal.csv"
        synthetic_rooms(csv_path, killing_blow_proc=False)
        th = {"rooms": {
            "tier": "average", "min_deaths": 4, "lift10_max_normal": 100.0,
            "cinder_death_rate_max_normal": 0.95, "cinder_min_finished": 4,
            "run_estimate": {
                "path_rooms_excluding_boss": {"3": 10.0},
                "ember_cinder_natural_share": 0.10,
                "frozen_stage_status_involved_rate": {},
            },
        }}
        (tmp / "th.json").write_text(json.dumps(th))
        cmd = [sys.executable, str(ROOT / "scripts/balance_rooms_report.py"), str(csv_path),
               "--out", str(tmp / "rep"), "--check", str(tmp / "th.json")]
        res = subprocess.run(cmd, capture_output=True, text=True)
        assert res.returncode == 0, res.stdout + res.stderr
        m = json.loads((tmp / "rep/rooms-metrics.json").read_text())["normal"]
        o = m["all"]["outcome"]
        assert o["status_involved"] == 5 and o["died"] == 5, o
        assert o["status_involved_rate"] == 0.5
        # All ten fights are Cinder rooms, so the estimate uses the Cinder
        # rate (0.5) for stage 3: 10 * 0.5 = 5.
        est = m["_run_estimate"]
        assert abs(est["per_run"] - 5.0) < 1e-9, est

        # Cap fails when Maw/Kite finished death rate is above it (5/10 = 0.5).
        th["rooms"]["cinder_death_rate_max_normal"] = 0.4
        (tmp / "th.json").write_text(json.dumps(th))
        res = subprocess.run(cmd, capture_output=True, text=True)
        assert res.returncode == 1 and "Maw/Kite room death rate" in res.stdout, res.stdout
        th["rooms"]["cinder_death_rate_max_normal"] = 0.95

        # Floor fails when the estimate is below the required per-run count.
        th["rooms"]["status_involved_per_run_min_normal"] = 6.0
        (tmp / "th.json").write_text(json.dumps(th))
        res = subprocess.run(cmd, capture_output=True, text=True)
        assert res.returncode == 1 and "status-involved deaths per average run" in res.stdout, res.stdout
        th["rooms"]["status_involved_per_run_min_normal"] = 1.0
        (tmp / "th.json").write_text(json.dumps(th))
        res = subprocess.run(cmd, capture_output=True, text=True)
        assert res.returncode == 0, res.stdout + res.stderr


def test_stage3_room_death_gate():
    """#1103: past the cap a large sample fails, a small one is flagged."""
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        csv_path = tmp / "rooms-normal.csv"
        synthetic_rooms(csv_path, killing_blow_proc=False)    # 5 of 10 die
        th = {"rooms": {"tier": "average", "min_deaths": 4, "lift10_max_normal": 100.0,
                        "stage3_room_death_rate_baseline_normal": 0.13,
                        "stage3_room_death_rate_max_normal": 0.6,
                        "stage3_room_death_rate_fail_normal": 0.9,
                        "stage3_room_strict_fights": 10,
                        "stage3_room_min_fights": 10}}
        cmd = [sys.executable, str(ROOT / "scripts/balance_rooms_report.py"), str(csv_path),
               "--out", str(tmp / "rep"), "--check", str(tmp / "th.json")]

        def check(**kw):
            th["rooms"].update(kw)
            (tmp / "th.json").write_text(json.dumps(th))
            env = dict(os.environ, GITHUB_ACTIONS="true")
            return subprocess.run(cmd, capture_output=True, text=True, env=env)

        res = check()
        assert res.returncode == 0, res.stdout + res.stderr
        assert "stage-3 Normal room death rate 50% (5/10 average fights), baseline 13%, gate 60%: ok" \
            in res.stdout, res.stdout
        # Past the cap with a strict-size sample: fails.
        res = check(stage3_room_death_rate_max_normal=0.25)
        assert res.returncode == 1 and "> the 25% regression gate (#1103)" in res.stdout, res.stdout
        # Exactly at the cap is not a regression.
        assert check(stage3_room_death_rate_max_normal=0.5).returncode == 0
        # Past the cap, sample below the strict size: flagged, not failed.
        res = check(stage3_room_death_rate_max_normal=0.25, stage3_room_strict_fights=11)
        assert res.returncode == 0 and "[rooms-check] FLAG" in res.stdout, res.stdout
        assert "::warning title=Stage-3 room deaths (#1103)::" in res.stdout, res.stdout
        # ...unless it is past the hard cap too.
        res = check(stage3_room_death_rate_fail_normal=0.4)
        assert res.returncode == 1 and "> the 40% regression gate (#1103)" in res.stdout, res.stdout
        # Too few fights to judge at all: skipped, and says so.
        res = check(stage3_room_min_fights=11)
        assert res.returncode == 0 and "gate skipped: 10 fights < 11" in res.stdout, res.stdout


def test_bot_rune_tiles_match_cart():
    """#601: rune plates are pitch-coloured note tiles, not BGT_SWITCH (33).

    The bot once treated any tile but 33 as a lit note, so in every Waystone
    it believed the phrase was already played and parked on a step-off goal
    for the rest of the run. Keep its tile ids and plate layouts tied to the
    cartridge sources.
    """
    bot = (ROOT / "scripts/quintra_balance_bot.lua").read_text()
    tiles = (ROOT / "src/render/tiles.h").read_text()
    layout_c = (ROOT / "src/game/puzzle_layout.c").read_text()

    def define(name):
        m = re.search(rf"#define\s+{name}\s+(\d+)", tiles)
        assert m, name
        return int(m.group(1))

    m = re.search(r"local RUNE_NOTE_IDLE_LO, RUNE_NOTE_LIT_LO, RUNE_NOTE_LIT_HI, "
                  r"RUNE_NOTE_FLASH =\s*(\d+),\s*(\d+),\s*(\d+),\s*(\d+)", bot)
    assert m, "rune note tile constants missing from the balance bot"
    want = (define("BGT_NOTE_0"), define("BGT_NOTE_LIT_0"),
            define("BGT_NOTE_LIT_4"), define("BGT_NOTE_FLASH"))
    assert tuple(map(int, m.groups())) == want, (m.groups(), want)

    start = bot.index("function puzzle_controller_step(")
    rune = bot[bot.index("elseif kind == 2", start):bot.index("elseif kind == 3", start)]
    assert not re.search(r"[~=]=\s*33\b", rune), "rune controller compares against BGT_SWITCH"

    # Plate layouts: puzzle_layout.c's seq_court_place (prepare_sequence's
    # court, moved out of puzzle.c's full bank) assigns xs[i]/ys[i] for the
    # three-note court, then the four/five-note court, before its mirror.
    seq = layout_c[layout_c.index("void seq_court_place("):]
    seq = seq[:seq.index("\n}\n")]
    pairs = re.findall(r"xs\[(\d)\]\s*=\s*(\d+);\s*ys\[\1\]\s*=\s*(\d+);", seq)
    three = [(int(x), int(y)) for i, x, y in pairs[:3]]
    five = [(int(x), int(y)) for i, x, y in pairs[3:]]
    assert len(three) == 3 and len(five) == 5, pairs

    layout = bot[bot.index("function puzzle_rune_layout("):]
    layout = layout[:layout.index("\nend\n")]
    lua = [([int(v) for v in xs.split(",")], [int(v) for v in ys.split(",")])
           for xs, ys in re.findall(r"return \d, \{([\d, ]+)\}, \{([\d, ]+)\}", layout)]
    got = {len(xs): list(zip(xs, ys)) for xs, ys in lua}
    assert got.get(5) == five, (got, five)
    assert got.get(4) == five[:4], (got, five)
    assert got.get(3) == three, (got, three)
    # Rune courts are mirrored per seed, so the bot reads the live plates
    # from WRAM when the launcher passes these addresses.
    for name in ("QUINTRA_RUNE_N_ADDR", "QUINTRA_RUNE_X_ADDR", "QUINTRA_RUNE_Y_ADDR"):
        assert name in bot, f"bot does not read {name}"



def test_bot_phase_switch_matches_cart():
    """#608: the phase switch is rune_row.c's call-and-response row.

    The bot used to solve a retired XOR panel lattice on row 8 and read any
    tile but BGT_SWITCH as lit. Keep its plates and flash tile tied to the
    cartridge, and keep the old solver out.
    """
    bot = (ROOT / "scripts/quintra_balance_bot.lua").read_text()
    row = (ROOT / "src/game/rune_row.c").read_text()
    layout = (ROOT / "src/game/puzzle_layout.c").read_text()
    tiles = (ROOT / "src/render/tiles.h").read_text()

    def c_array(name):
        m = re.search(rf"static const u8 {name}\[4\] = \{{([^}}]*)\}};", layout)
        assert m, name
        return [int(v) for v in m.group(1).split(",")]

    m = re.search(r"PHASE_PLATE_X, PHASE_PLATE_Y = \{([\d, ]+)\}, \{([\d, ]+)\}", bot)
    assert m, "phase plate layout missing from the balance bot"
    assert [int(v) for v in m.group(1).split(",")] == c_array("row_x")
    assert [int(v) for v in m.group(2).split(",")] == c_array("row_y")

    flash = int(re.search(r"#define\s+BGT_NOTE_FLASH\s+(\d+)", tiles).group(1))
    m = re.search(r"local PHASE_FLASH_TILE = (\d+)", bot)
    assert m and int(m.group(1)) == flash, (m and m.group(1), flash)
    # Echo notes are 24 frames apart; the bot's phrase gap must exceed that
    # and stay under the 40-frame rest before a replay.
    assert re.search(r"echo_timer = 24;", row)
    gap = int(re.search(r"local PHASE_NOTE_GAP = (\d+)", bot).group(1))
    assert 24 < gap < 40, gap

    body = bot[bot.index("function phase_switch_step("):]
    body = body[:body.index("\nend\n")]
    assert not re.search(r"[~=]=\s*33\b", body), "phase solver compares against BGT_SWITCH"
    assert "{3, 7, 14, 12}" not in bot, "retired XOR lattice masks are back"


def test_arena_start_modes():
    """#967: legacy keeps the pre-#967 seed % 7 start; jitter spreads seeds."""
    from balance_arena import DEFAULT_JITTER_SPAN, start_idle
    assert [start_idle(s, 2, 2, "boss", "legacy") for s in range(1, 9)] == \
        [1, 2, 3, 4, 5, 6, 0, 1]
    cell = [start_idle(s, 2, 2, "boss") for s in range(1, 49)]
    assert cell == [start_idle(s, 2, 2, "boss") for s in range(1, 49)], "not reproducible"
    assert all(0 <= v < DEFAULT_JITTER_SPAN for v in cell), cell
    assert len(set(cell)) >= 30, f"48 seeds share only {len(set(cell))} starts"
    # Cells do not share one phase sequence, so heroes and stages decorrelate.
    assert cell != [start_idle(s, 3, 2, "boss") for s in range(1, 49)]
    assert cell != [start_idle(s, 2, 3, "boss") for s in range(1, 49)]
    assert all(start_idle(s, 0, 1, "entry", span=1) == 0 for s in range(20))
    for bad in (dict(start="soon"), dict(span=0)):
        try:
            start_idle(1, 0, 1, "boss", **bad)
        except ValueError:
            continue
        raise AssertionError(f"start_idle accepted {bad}")


if __name__ == "__main__":
    test_profiles_match()
    test_stage_header_matches_row()
    test_report_gates()
    test_room_report()
    test_pilot_keeps_inside()
    test_status_involved_and_trim_gates()
    test_stage3_room_death_gate()
    test_bot_rune_tiles_match_cart()
    test_bot_phase_switch_matches_cart()
    test_arena_start_modes()
    print("[balance-harness] contracts OK")
