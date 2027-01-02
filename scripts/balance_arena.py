#!/usr/bin/env python3
"""Human-skill boss and room slices on progression-matched PyBoy checkpoints.

For every (skill tier, hero, stage, seed) this loads a `make stage-states`
checkpoint and lets the maintained PyBoy pilot (run_pyboy_checkpoints.
controller_action) play through a human filter:

  * reaction delay: a new hostile shot is invisible to the pilot until it has
    been on screen for `reaction` frames, and so is a marked attack (a fist, a
    bite, a burning patch: MARKED_ATTACKS),
  * imperfect dodging: a share of shots is never noticed at all,
  * lapses (stale input), D-pad slips, aim error on attack presses and
    dropped attack inputs, plus an orientation pause on arrival.

The same tiers and numbers drive the mGBA whole-run model in
scripts/quintra_human_model.lua (test_balance_harness.py keeps them equal).

Checkpoint kinds:
  boss  live Colossus arena; ends on the kill, death, or --boss-frames.

  Caps (#1473): --boss-frames, when given, caps every non-entry kind. When
  not, each kind has its own default (KIND_FRAMES_DEFAULT): 32400 frames for
  boss (stage-3 kills run past 4 minutes, #1477), 10800 for the mini-bosses,
  43200 for hexa, whose kills run 4-5 minutes. A
  slice cut off by its cap is outcome=timeout; the run ends with a per-kind
  outcome table and a WARNING on stderr for any kind that timed out.
  entry first room of the stage; ends when its hostiles are gone (room
        clear), on death, or --room-frames.
  warden, deep_warden
        the stage's two mini-boss rooms (mission roles "warden" and
        "deep_warden"). The stage's entry checkpoint is loaded, so the hero
        is the same progression-matched one, and walks through the real door
        into that run's mini-boss cell (test_stage_archetypes.enter_cell).
        Ends like entry: room clear, death, or --boss-frames.
  hexa  Hexa Dragmar (#1300 baseline). The stage-9 boss checkpoint's hero
        (that hero's real end-of-run build) goes through the victory page
        into the sanctum as a qualified run does. Ends on the kill, death,
        or --boss-frames. Use --stages 9.

Start jitter (#967): before the pilot's first decision each slice idles a
number of frames drawn from --jitter-span by a hash of (seed, hero, stage,
kind). A code-layout change shifts lag-frame timing, and the old `seed % 7`
start gave every seed one of only seven start phases, shared by every hero
and stage, so a layout change moved whole phase classes together and a
single hero's rate by about 20 points at 48 seeds. `--start legacy` keeps the
old `seed % 7` start, so earlier seed numbers and CSVs reproduce exactly.

Output: one CSV row per slice in --out (default tmp/balance/arena.csv) with
time, damage taken vs dealt, burst damage, HP, status-effect landings (all,
during a boss, at low HP) and the status that preceded a death.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import random
import re
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

CHAMPIONS = ("wolfkin", "sauran", "corvin", "picsean", "vespine")
# Keep in step with QH_PROFILES in scripts/quintra_human_model.lua.
PROFILES = {
    "skilled": dict(reaction=15, miss=0.10, lapse=0.0015, lapse_len=(6, 12),
                    slip=0.04, slip_len=(2, 5), aim=0.06, drop=0.03, drop_len=(3, 6),
                    think=(180, 600), pause=(6, 18)),
    "average": dict(reaction=21, miss=0.25, lapse=0.0035, lapse_len=(10, 20),
                    slip=0.10, slip_len=(3, 8), aim=0.14, drop=0.08, drop_len=(4, 10),
                    think=(600, 1800), pause=(18, 45)),
    "nonexpert": dict(reaction=27, miss=0.40, lapse=0.0060, lapse_len=(15, 30),
                      slip=0.20, slip_len=(4, 12), aim=0.22, drop=0.15, drop_len=(6, 14),
                      think=(1200, 4500), pause=(30, 90)),
}
SKILLS = ("bot",) + tuple(PROFILES)
# status.h's QSTATUS_* order; test_balance_status_names.py pins it. A kind
# missing here crashed every balance_rooms fight it landed in (DISARM, the
# Bubble's A-lock, in stage 6).
STATUS_NAMES = ("", "poison", "burn", "slow", "stop", "blind", "confusion", "mute",
                "brittle", "bleed", "curse", "regen", "haste", "inversion", "disarm",
                "seal")
HARMFUL = set(range(1, 11)) | {14, 15}
PL_WAYGEAR = 44              # player.waygear_owned (test_claw_forms.py)
BURST_WINDOW = 120
BURST_SPIKE_FRACTION = 0.4
LOW_HP_FRACTION = 1 / 3
FIELDS = ("skill,seed,hero,class,stage,kind,difficulty,outcome,frames,dmg_taken,"
          "dmg_dealt,hits,hp_start,hp_end,hp_min,hp_max,boss_hp_start,boss_hp_end,"
          "burst_max_2s,burst_spikes,status_lands,status_harmful,status_in_boss,"
          "status_low_hp,status_kinds,death_status_kind,death_status_age,"
          "death_status_active,death_burst_2s,missed_dodges,lapses,"
          "status_exposed_frames,start_idle").split(",")
# Exposure window after a harmful status lands (frames), for death lift.
STATUS_WINDOW = 300

# PyBoy env action bits.
A_UP, A_RIGHT, A_DOWN, A_LEFT, A_A, A_B = 0x01, 0x02, 0x04, 0x08, 0x10, 0x20
DIRMASK = A_UP | A_RIGHT | A_DOWN | A_LEFT
DIRS = (A_RIGHT, A_RIGHT | A_DOWN, A_DOWN, A_DOWN | A_LEFT,
        A_LEFT, A_LEFT | A_UP, A_UP, A_UP | A_RIGHT)


# The env's hazard kinds that appear as an attack: seen late, like a shot. The
# rest is always in view (a boss's body, its limbs and tail, the Kiln's brick,
# a room's pendulum, wheel and sink) and is never hidden. Every kind is in one
# of the two; test_human_marks.py reads them from the env.
MARKED_ATTACKS = frozenset({
    "hydra_head", "fist", "floor", "kiln_charge", "brand", "harkstone", "icicle",
    "spore", "root", "mark", "thorn", "thorn_bloom", "fault", "fold", "leybeam", "guardian",
    "duel"})
IN_VIEW = frozenset({
    "solid", "body", "kiln", "kilnback", "tail", "coil", "limb",
    "pendulum", "wheel", "sink"})

VOID_PATTERN = 8            # The Unnamer's skin: collapse 1 is World Collapse's charge
MARK_MEMORY = 8             # frames a person remembers a mark that dropped out

# Two bosses hand the pilot their moves outside the hazard list: the target's
# key, the modes that are a tell or its blow (frost_wyrm.h WM_REAR and WM_BITE,
# WM_BREATH, WM_CRACK; bogheart.h BM_SWELL), and its floor marks' lists with
# the hazard kind that carries each mark's box and how far the box reaches
# from the mark. Until the person has reacted, the move before is what they see.
BOSS_TELLS = {
    "wyrm_target": (({2, 3}, {8}, {11}), ("icicles", "icicle_ticks"), "icicle", 8),
    "bog_target": (({1},), ("spores", "spore_ticks"), "spore", 9)}


class HumanFilter:
    """Degrade one pilot's per-frame decision like a person's hands."""

    def __init__(self, skill: str, seed: int, cls: int = 0):
        self.p = PROFILES.get(skill)
        self.rng = random.Random(f"{skill}:{seed}:{cls}")
        self.proj: dict[int, tuple[int, bool]] = {}
        self.marks: list[tuple[str, tuple[int, int, int, int], int, int]] = []
        self.patches: dict[tuple, int] = {}
        self.grid = None
        self.moves: dict[str, tuple[int, int, int]] = {}
        self.omens: dict[str, list] = {}
        self.lapse = self.slip = self.aim = self.drop = 0
        self.lapse_keys = self.slip_dir = self.aim_dir = self.last = self.last_in = 0
        self.think = self.between(self.p["pause"]) if self.p else 0
        self.missed = self.lapses = 0

    def between(self, rng: tuple[int, int]) -> int:
        return self.rng.randint(rng[0], rng[1])

    def scan(self, mem, entities: int, frame: int) -> set[tuple[int, int]]:
        """Track shot slots; return positions of shots the human cannot see yet."""
        hidden = set()
        live = set()
        for slot in range(32):
            base = entities + slot * 28
            flags = mem[base + 1]
            if mem[base] == 1 and (flags & 1) and not (flags & 0x10):
                live.add(slot)
                if slot not in self.proj:
                    missed = bool(self.p) and self.rng.random() < self.p["miss"]
                    self.missed += missed
                    self.proj[slot] = (frame, missed)
                born, missed = self.proj[slot]
                if self.p and (missed or frame - born < self.p["reaction"]):
                    x = mem[base + 3] | (mem[base + 4] << 8)
                    y = mem[base + 7] | (mem[base + 8] << 8)
                    hidden.add((x - 0x10000 if x & 0x8000 else x,
                                y - 0x10000 if y & 0x8000 else y))
        for slot in list(self.proj):
            if slot not in live:
                del self.proj[slot]
        return hidden

    def sight(self, obs: dict, frame: int) -> dict:
        """`obs` without the marked attacks this person has not reacted to yet:
        each stays hidden for `reaction` frames, as a shot does. A mark that
        moves or changes shape is the same one while it overlaps itself from
        frame to frame, and through a gap of MARK_MEMORY frames: many blink, or
        drop out for a frame or two between two states. No share is missed for good, as with shots: a mark is
        large, and most are drawn on the hero."""
        if not self.p:
            return obs
        wait = self.p["reaction"]
        marks, hazards = [], []
        for h in obs.get("hazards", ()):
            if h["kind"] not in MARKED_ATTACKS:
                hazards.append(h)
                continue
            x0, y0, x1, y1 = box = (h["x0"], h["y0"], h["x1"], h["y1"])
            # An attack with an `id` is itself only: the next one is news again.
            name = (h["kind"], h["id"]) if "id" in h else h["kind"]
            born = min((b for kind, (a0, b0, a1, b1), b, _last in self.marks
                        if kind == name and a0 < x1 and x0 < a1 and b0 < y1 and y0 < b1),
                       default=frame)
            marks.append((name, box, born, frame))
            if frame - born >= wait:
                hazards.append(h)
        fresh = {(kind, box) for kind, box, _born, _last in marks}
        self.marks = marks + [m for m in self.marks if m[:2] not in fresh
                              and frame - m[3] < MARK_MEMORY]
        patches = obs.get("floor_patches") or ()
        self.patches = {p: self.patches.get(p, frame) for p in patches}
        grid = obs.get("sun_grid")
        self.grid = None if grid is None else frame if self.grid is None else self.grid
        hostiles = [self._charge_sight(self._boss_sight(g, hazards, frame), obs, frame)
                    for g in obs.get("hostiles", ())]
        doom, dusk = obs.get("doom"), obs.get("dusk")
        if not self._noticed("doom", doom is not None, frame):
            doom = None
        harvest = bool(dusk and dusk.get("mode") == 2)
        if not self._noticed("harvest", harvest, frame) and harvest:
            dusk = {**dusk, "mode": 0, "rects": []}
        return {**obs, "hazards": hazards, "hostiles": hostiles, "doom": doom, "dusk": dusk,
                "floor_patches": [p for p in patches if frame - self.patches[p] >= wait],
                "sun_grid": grid if grid is not None and frame - self.grid >= wait else None}

    def _noticed(self, name: str, there: bool, frame: int, note=None):
        """Has this person reacted to the omen `name`? Its first frame counts,
        through a gap of MARK_MEMORY. Returns what was noted on that frame."""
        omen = self.omens.get(name)
        if not there:
            if omen and frame - omen[1] >= MARK_MEMORY:
                del self.omens[name]
            return None
        if omen is None:
            omen = self.omens[name] = [frame, frame, note or True]
        omen[1] = frame
        return omen[2] if frame - omen[0] >= self.p["reaction"] else None

    def _charge_sight(self, enemy: dict, obs: dict, frame: int) -> dict:
        """A Colossus winding up its signature (World Collapse is The
        Unnamer's) looks calm until the person reacts; then they know where it
        was aimed on its first frame."""
        if not enemy.get("giant"):
            return enemy
        collapse = enemy.get("pattern") == VOID_PATTERN and enemy.get("collapse") == 1
        aimed = self._noticed("charge", bool(enemy.get("charging") or collapse), frame,
                              (enemy.get("x", 0) + 12, enemy.get("y", 0) + 12,
                               obs.get("x", 0) + 8, obs.get("y", 0) + 12))
        if not (enemy.get("charging") or collapse):
            return enemy
        if aimed:
            return {**enemy, "aimed": aimed}
        return {**enemy, "charging": False, **({"collapse": 0} if collapse else {})}

    def _boss_sight(self, enemy: dict, hazards: list[dict], frame: int) -> dict:
        """A boss whose tell (BOSS_TELLS) this person has not reacted to yet
        still shows the move before it, and no mark `hazards` leaves out."""
        for key, (tells, lists, kind, reach) in BOSS_TELLS.items():
            if not enemy.get(key):
                continue
            t = dict(enemy[key])
            group = next((i for i, modes in enumerate(tells) if t["mode"] in modes), -1)
            was, born, before = self.moves.get(key, (-1, frame, t["mode"]))
            if group != was:
                born = frame
            if group < 0:
                before = t["mode"]
            elif frame - born < self.p["reaction"]:
                t["mode"] = before
            self.moves[key] = (group, born, before)
            shown = {(h["x0"] + reach, h["y0"] + reach) for h in hazards if h["kind"] == kind}
            for name in lists:
                t[name] = [m for m in t[name] if (m[0], m[1]) in shown]
            return {**enemy, key: t}
        return enemy

    def apply(self, keys: int, threatened: bool) -> int:
        p = self.p
        if not p:
            return keys
        if self.think > 0:
            self.think -= 1
            if not threatened:
                self.last = 0
                return 0
            self.think = 0
        out = keys
        if self.lapse > 0:
            self.lapse -= 1
            out = self.lapse_keys
        elif self.rng.random() < p["lapse"]:
            self.lapse, self.lapse_keys = self.between(p["lapse_len"]), self.last
            self.lapses += 1
            out = self.lapse_keys
        a_edge = bool(out & A_A) and not (self.last & A_A)
        if a_edge:
            self.aim = 0
            d = out & DIRMASK
            if d in DIRS and self.rng.random() < p["aim"]:
                i = DIRS.index(d)
                self.aim, self.aim_dir = 10, DIRS[(i + self.rng.choice((-1, 1))) % 8]
        if self.aim > 0 and (out & A_A) and (out & DIRMASK):
            self.aim -= 1
            out = (out & ~DIRMASK) | self.aim_dir
        elif not out & A_A:
            self.aim = 0
        if self.slip > 0:
            self.slip -= 1
            out = (out & ~DIRMASK) | self.slip_dir
        elif ((out & DIRMASK) and (keys & DIRMASK) != (self.last_in & DIRMASK)
              and self.rng.random() < p["slip"]):
            # Slips happen when the hand changes direction, not mid-hold.
            self.slip = self.between(p["slip_len"]) - 1
            self.slip_dir = 0 if self.rng.random() < 0.3 else self.rng.choice(DIRS)
            out = (out & ~DIRMASK) | self.slip_dir
        if self.drop > 0:
            self.drop -= 1
            out &= ~A_A
        elif a_edge and self.rng.random() < p["drop"]:
            self.drop = self.between(p["drop_len"]) - 1
            out &= ~A_A
        self.last_in = keys
        self.last = out
        return out


DEFAULT_JITTER_SPAN = 120   # two seconds of start phases (#967)


def start_idle(seed: int, cls: int, stage: int, kind: str, start: str = "jitter",
               span: int = DEFAULT_JITTER_SPAN) -> int:
    """Idle frames before a slice's first decision.

    legacy: `seed % 7`, the pre-#967 start (seven phases for every cell).
    jitter: uniform over 0..span-1, keyed by the whole cell, so seeds spread
    over many lag phases and two cells do not share their phase sequence.
    The same (seed, cell) gets the same start on every build, so A/B sweeps
    stay paired.
    """
    if start == "legacy":
        return seed % 7
    if start != "jitter":
        raise ValueError(f"unknown start mode {start!r}")
    if span < 1:
        raise ValueError("jitter span must be at least 1")
    return random.Random(f"start:{seed}:{cls}:{stage}:{kind}").randrange(span)


def noi_symbols(rom: Path) -> dict[str, int]:
    out = {}
    for m in re.finditer(r"DEF (\S+) 0x([0-9A-Fa-f]+)", rom.with_suffix(".noi").read_text()):
        out[m.group(1)] = int(m.group(2), 16)
    return out


MINIBOSS_KINDS = ("warden", "deep_warden")
# The trap hunt (#2070): a return court, not a mission-graph cell, but a room
# that is clear only once its mini-boss is down, like a Warden's.
FIGHT_ROOM_KINDS = MINIBOSS_KINDS + ("hunt",)
KINDS = ("boss", "entry") + FIGHT_ROOM_KINDS + ("hexa", "duel")

# Per-kind slice caps when --boss-frames is not given (#1473). A slice that
# reaches its cap ends as "timeout", which says nothing about the fight, so
# each cap must clear that kind's real kill time with room to spare. Since
# #1458 (#1300 step 7) a Hexa kill takes 4-5.3 minutes (the slowest recorded
# kill is HEXA_STEP7_KILL_FRAMES_MAX), past the 3-minute boss cap.
# #1477: Colossus kills also outrun 3 minutes. The slowest measured (stage 3,
# Vespine, average tier) is BOSS_KILL_FRAMES_MAX; every other stage's slowest
# was under 7200. Uncapped sweeps, 2026-12-17: 120 stage-3 slices over three
# tiers and 180 slices over stages 1-9, average tier; all ended (0 timeouts).
MINIBOSS_FRAMES_DEFAULT = 10800       # 3 minutes
BOSS_FRAMES_DEFAULT = 32400           # 9 minutes, over 2x BOSS_KILL_FRAMES_MAX
BOSS_KILL_FRAMES_MAX = 15322          # quintra-artifacts/stage3-timeout (#1477)
HEXA_STEP7_KILL_FRAMES_MAX = 19142    # quintra-artifacts/hexa-tuning, sweep H3
KIND_FRAMES_DEFAULT = {"boss": BOSS_FRAMES_DEFAULT, "warden": MINIBOSS_FRAMES_DEFAULT,
                       "deep_warden": MINIBOSS_FRAMES_DEFAULT, "hunt": MINIBOSS_FRAMES_DEFAULT,
                       "hexa": 43200, "duel": 28800}


def slice_cap(kind: str, boss_frames, room_frames: int) -> int:
    """Frames a slice of `kind` may run: --room-frames for entry rooms; an
    explicit --boss-frames for every other kind; else that kind's default."""
    if kind == "entry":
        return room_frames
    if boss_frames is not None:
        return boss_frames
    return KIND_FRAMES_DEFAULT[kind]


def outcome_summary(rows, caps) -> tuple[list[str], list[str]]:
    """Per-kind outcome lines (cleared / died / timeout / other) and the
    warnings for kinds whose slices ended at their cap. A timeout is neither
    a win nor a loss: the fight was cut off, so it must never be read as one."""
    by: dict[str, dict[str, int]] = {}
    for r in rows:
        oc = by.setdefault(r["kind"], {})
        oc[r["outcome"]] = oc.get(r["outcome"], 0) + 1
    lines, warnings = [], []
    for kind in sorted(by):
        oc = by[kind]
        n = sum(oc.values())
        other = n - oc.get("cleared", 0) - oc.get("died", 0) - oc.get("timeout", 0)
        lines.append(f"[arena] {kind:<11} {n:4d} slices: cleared {oc.get('cleared', 0)}, "
                     f"died {oc.get('died', 0)}, timeout {oc.get('timeout', 0)}"
                     + (f", other {other}" if other else ""))
        if oc.get("timeout"):
            warnings.append(
                f"[arena] WARNING: {oc['timeout']} of {n} {kind} slices ended at the "
                f"{caps.get(kind, '?')}-frame cap (outcome=timeout). A timeout is NOT a loss "
                f"or a win: the fight was cut off. Raise --boss-frames (or --room-frames) "
                f"and rerun before reading {kind} rates.")
    return lines, warnings


def enter_hexa(env) -> dict:
    """#1300 baseline: take the stage-9 Void Lord checkpoint's hero (the real
    end-of-run build for that hero) through the victory page into Hexa
    Dragmar's sanctum, as a qualified run does (Reaper Cache opened, the
    companion found). Ends with the core live and the pilot in control."""
    import test_hexa_dragmar as th
    assert Path(env.rom).resolve() == th.ROM.resolve(), "hexa slices read rom/working symbols"
    pb = env.pb
    pb.button_release("a")
    th.offer_victory(pb, reaper=True, companion=True)
    th.skip_to_results(pb)
    th.enter_sanctum(pb)
    env._held = 0
    return env.observe()


def enter_duel(env, task: dict) -> dict:
    """The Solmar duel (#1915) by its own door: the title's DOWN and B, class
    select, his arena. The gear is the one the duel hands out, dealt by when the hero is chosen, so the seed waits there."""
    import duel_harness as dh
    env.pb.stop(save=False)
    env.pb = dh.enter(task["cls"], easy=bool(task.get("easy")), wait=1 + task["seed"] * 7 % 240)
    env._held = 0
    return env.observe()


def hexa_core_hp(env) -> int:
    """Hexa's core HP, or 0 once the sanctum's fight is over."""
    a, mem = env.addrs, env.pb.memory
    if not mem[a["_hexa_boss_active"]]:
        return 0
    slot = mem[a["_hexa_core_entity"]]
    return mem[a["_entities"] + slot * 28 + 14] if slot < 32 else 0


def enter_miniboss(env, stage: int, kind: str) -> dict:
    """Walk the checkpoint's hero into its own run's mini-boss cell."""
    os.environ["QUINTRA_TEST_ROM"] = str(env.rom)
    import test_stage_archetypes as tsa
    from quintra_topology import dungeon_size, mission_graph
    rs = env.addrs["_run_state"]
    mem = env.pb.memory
    seed = int.from_bytes(bytes(mem[rs + 2 + i] for i in range(4)), "little")
    cell = mission_graph(dungeon_size(stage - 1), seed, stage - 1)[kind]
    env.pb.button_release("a")
    tsa.enter_cell(env.pb, tsa.symbol_addresses(env.rom), stage - 1, seed, cell)
    env._held = 0
    assert mem[rs + 1] == tsa.STAGE_START[stage - 1] + cell, f"not in {kind} cell {cell}"
    return env.observe()


def enter_hunt(env, stage: int, state) -> dict:
    """Walk the checkpoint's hero into an ordinary court the trap hunt claims
    (#2070): the stage Sigil and the cell's visit bit make the return leg
    spring the hunt (dungeon_director_choose_return), so the Stage Reaper
    body runs its stage's variant (bosses_beaten % 3) with its escorts.

    The hunt also needs a large court that is no puzzle room, which the seed
    decides, so each candidate cell is tried from a fresh load of the
    checkpoint until one springs it."""
    os.environ["QUINTRA_TEST_ROM"] = str(env.rom)
    import test_stage_archetypes as tsa
    from quintra_topology import dungeon_entry_cell, dungeon_size, mission_graph
    from test_return_miniboss import WAYPOINTS
    rs = env.addrs["_run_state"]
    mem = env.pb.memory
    seed = int.from_bytes(bytes(mem[rs + 2 + i] for i in range(4)), "little")
    size = dungeon_size(stage - 1)
    roles = set(mission_graph(size, seed, stage - 1)["sequence"])
    entry = dungeon_entry_cell(size, seed, stage - 1)
    cells = [c for c in (4, 7, 2, 6, 3, 1, 5, 0)
             if c not in roles and c != entry and c not in WAYPOINTS]
    for n, cell in enumerate(cells):
        if n:
            env.load_state(state)

        def spring(pb, _addrs, cell=cell):
            sigils = (pb.memory[rs + 23] | pb.memory[rs + 24] << 8) | (1 << (stage - 1))
            pb.memory[rs + 23], pb.memory[rs + 24] = sigils & 0xFF, sigils >> 8
            pb.memory[rs + 53] |= 1 << cell      # dungeon_visited: a return leg

        env.pb.button_release("a")
        tsa.enter_cell(env.pb, tsa.symbol_addresses(env.rom), stage - 1, seed, cell,
                       pre_cross=spring)
        env._held = 0
        assert mem[rs + 1] == tsa.STAGE_START[stage - 1] + cell, f"not in hunt cell {cell}"
        # A live hunt: the room chose it (echo kind 5) and its target slot
        # holds an active Stage Reaper. A stale slot can keep the id 34.
        target = mem[tsa.addr("_room_encounter_target")]
        body = env.addrs["_entities"] + target * 28
        if (mem[tsa.addr("_room_return_echo_kind")] == 5 and target < 32
                and mem[body] == 2 and mem[body + 1] & 1 and mem[body + 17] == 34):
            return env.observe()
    raise AssertionError(f"stage {stage}: no cell of {cells} springs the trap hunt")


def input_mode(action: int) -> str:
    """Pad and A on the observed frame (#1437). B is independent of both."""
    if action & DIRMASK:
        return "tap" if action & A_A else "walk"
    return "fire" if action & A_A else "still"


def run_slice(task: dict) -> dict:
    from quintra_pyboy_env import QuintraPyBoyEnv
    from run_pyboy_checkpoints import (controller_action, door_lip_sidestep,
                                       steps_out_door)

    rom = Path(task["rom"])
    syms = noi_symbols(rom)
    status_addr, ticks_addr = syms["_player_status_kind"], syms["_player_status_ticks"]
    env = QuintraPyBoyEnv(rom)
    try:
        # The duel has a door of its own, on the title: no checkpoint.
        obs = None if task["kind"] == "duel" else env.load_state(task["state"])
        mem = env.pb.memory
        if task["kind"] == "hunt":
            obs = enter_hunt(env, task["stage"], task["state"])
        elif task["kind"] in MINIBOSS_KINDS:
            obs = enter_miniboss(env, task["stage"], task["kind"])
        if task["kind"] == "hexa":
            obs = enter_hexa(env)
        if task["kind"] == "duel":
            obs = enter_duel(env, task)
            mem = env.pb.memory
        if task.get("will_cap"):
            # #210: force WILL_LEVEL_CAP (1 + Waygear bits 0-2 owned), and
            # with it Wolfkin's Claw Sword form (CLAW_FORM = cap - 1). Other
            # Waygear bits are kept. The hooks read the cap live; the form's
            # palette and pop tile load on the next room entry only.
            wg = env.addrs["_player"] + PL_WAYGEAR
            mem[wg] = (mem[wg] & ~0x07) | ((1 << (task["will_cap"] - 1)) - 1)
            obs = env.observe()
        entities = env.addrs["_entities"]
        # Optional damage hooks need the obj listings matching this ROM.
        # Delay the import: balance_rooms itself imports the arena model.
        sources = None
        if task.get("input_stats"):
            from balance_rooms import hook_hit_sources
            sources = hook_hit_sources(env.pb, syms, entities, hp_addr=env.addrs["_player"] + 2)
            inputs = {mode: {"frames": 0, "hits": {}}
                      for mode in ("tap", "walk", "fire", "still")}
        human = HumanFilter(task["skill"], task["seed"], task["cls"])
        # Seed the cartridge-independent variety: idle frames before the
        # first decision desynchronise enemy and lag phase (#967).
        idle = start_idle(task["seed"], task["cls"], task["stage"], task["kind"],
                          task.get("start", "legacy"), task.get("jitter_span", DEFAULT_JITTER_SPAN))
        for _ in range(idle):
            obs, _, _, _ = env.step(0, 1)
        kind, cap = task["kind"], task["frames"]
        giants = [e for e in obs["hostiles"] if e["giant"]]
        boss_start = giants[0]["hp"] if giants else 0
        if kind == "hexa":
            boss_start = hexa_core_hp(env)
        boss_last = boss_start
        before_bosses = obs["bosses"]
        hp_start = last_hp = hp_min = obs["hp"]
        row = dict(skill=task["skill"], seed=task["seed"], hero=CHAMPIONS[task["cls"]],
                   cls=task["cls"], stage=task["stage"], kind=kind,
                   difficulty=obs["difficulty"])
        dmg = dealt = hits = spikes = burst_max = 0
        lands = harmful = in_boss = low_hp = exposed = 0
        kinds: dict[str, int] = {}
        hit_log: list[tuple[int, int]] = []
        in_spike = False
        last_status = last_ticks = 0
        last_harm = (0, -1)
        enemy_hp: dict[int, tuple[int, int]] = {}
        seen_hostile = False
        clear_frames = 0
        outcome = "timeout"
        frame = 0
        burst = 0
        while frame < cap:
            hidden = human.scan(mem, entities, frame)
            view = obs
            blind = human.p and mem[status_addr] == 5
            if hidden or blind:
                # Blind darkens the screen for a person; a RAM-reading pilot
                # would not notice, so blinded humans only see shots nearby.
                view = dict(obs)
                view["projectiles"] = [s for s in obs["projectiles"]
                                       if (s["x"], s["y"]) not in hidden and not (
                                           blind and max(abs(s["x"] - obs["x"]),
                                                         abs(s["y"] - obs["y"])) > 32)]
            threatened = bool(view["projectiles"]) or any(
                max(abs(e["x"] - obs["x"]), abs(e["y"] - obs["y"])) <= 40
                for e in obs["hostiles"])
            action = human.apply(controller_action(human.sight(view, frame), frame), threatened)
            if (kind in FIGHT_ROOM_KINDS and obs["hostiles"]
                    and steps_out_door(obs, action & 0x0F)):
                # The pilot's own door guard keeps it in a live room, but a
                # lapse or a slipped aim replays a stale step past it. A
                # Warden slice measures the Warden room: walking out handed
                # the fight to the next cell (stage 3, cell 10 into a
                # Prism Toggle whose penned inmate never clears).
                action = (action & ~0x0F) | door_lip_sidestep(obs, action & 0x0F)
            if sources is not None:
                sources.clear()
                bucket = inputs[input_mode(action)]
                bucket["frames"] += 1
            obs, _, terminal, _ = env.step(action, 1)
            frame += 1
            hp, hp_max = obs["hp"], obs["hp_max"]
            boss_alive = any(e["giant"] for e in obs["hostiles"])
            if boss_alive:
                boss_last = next(e["hp"] for e in obs["hostiles"] if e["giant"])
            if kind == "hexa":
                core_hp = hexa_core_hp(env)
                boss_alive = core_hp > 0
                if boss_alive:
                    boss_last = core_hp
            if hp < last_hp:
                if sources is not None:
                    source, _ = sources.attribute(last_hp)
                    by_source = bucket["hits"]
                    by_source[source] = by_source.get(source, 0) + 1
                taken = last_hp - hp
                dmg += taken
                hits += 1
                hit_log.append((frame, taken))
            last_hp = hp
            hp_min = min(hp_min, hp)
            hit_log = [h for h in hit_log if frame - h[0] < BURST_WINDOW]
            burst = sum(h[1] for h in hit_log)
            burst_max = max(burst_max, burst)
            spike = hp_max > 0 and burst >= hp_max * BURST_SPIKE_FRACTION
            if spike and not in_spike:
                spikes += 1
            in_spike = spike
            st, ticks = mem[status_addr], mem[ticks_addr]
            if 0 < st < len(STATUS_NAMES) and (st != last_status or ticks > last_ticks):
                lands += 1
                name = STATUS_NAMES[st]
                kinds[name] = kinds.get(name, 0) + 1
                if st in HARMFUL:
                    harmful += 1
                    in_boss += boss_alive
                    low_hp += hp_max > 0 and hp <= hp_max * LOW_HP_FRACTION
                    last_harm = (st, frame)
            last_status, last_ticks = st, ticks
            if st in HARMFUL or (last_harm[1] >= 0 and frame - last_harm[1] < STATUS_WINDOW):
                exposed += 1
            for slot in range(32):
                base = entities + slot * 28
                if mem[base] == 2 and (mem[base + 1] & 1):
                    kind_id, ehp = mem[base + 17], mem[base + 14]
                    prev = enemy_hp.get(slot)
                    if prev and prev[0] == kind_id and ehp < prev[1]:
                        dealt += prev[1] - ehp
                    enemy_hp[slot] = (kind_id, ehp)
                elif slot in enemy_hp:
                    if enemy_hp[slot][1] <= 2:
                        dealt += enemy_hp[slot][1]
                    del enemy_hp[slot]
            if kind == "boss" and obs["bosses"] > before_bosses:
                outcome = "cleared"
                break
            if kind == "duel" and mem[syms["_duel_state"]] == 7:      # DU_FALL
                outcome = "cleared"
                break
            if kind == "hexa" and hp > 0 and not boss_alive:
                outcome = "cleared"
                break
            if hp == 0 or terminal:
                # A Hexa kill opens the victory page: that is the clear.
                outcome = "won" if obs["victory"] else "died"
                if kind == "hexa" and outcome == "won":
                    outcome = "cleared"
                break
            if kind == "entry" or kind in FIGHT_ROOM_KINDS:
                # A mini-boss room is clear only once its Warden is down too.
                live = [e for e in obs["hostiles"]
                        if kind in FIGHT_ROOM_KINDS or not e["giant"]]
                seen_hostile |= bool(live)
                clear_frames = clear_frames + 1 if (seen_hostile and not live) else 0
                if clear_frames >= 30:
                    outcome = "cleared"
                    frame -= 30
                    break
                if not seen_hostile and frame >= 600:
                    outcome = "empty"
                    break
        died = outcome == "died"
        row.update(outcome=outcome, frames=frame, dmg_taken=dmg, dmg_dealt=dealt,
                   hits=hits, hp_start=hp_start, hp_end=obs["hp"], hp_min=hp_min,
                   hp_max=obs["hp_max"], boss_hp_start=boss_start,
                   boss_hp_end=0 if outcome == "cleared" and kind in ("boss", "hexa") else boss_last,
                   burst_max_2s=burst_max, burst_spikes=spikes, status_lands=lands,
                   status_harmful=harmful, status_in_boss=in_boss, status_low_hp=low_hp,
                   status_kinds=";".join(f"{k}:{v}" for k, v in sorted(kinds.items())),
                   death_status_kind=STATUS_NAMES[last_harm[0]] if died and last_harm[1] >= 0 else "",
                   death_status_age=frame - last_harm[1] if died and last_harm[1] >= 0 else -1,
                   death_status_active=STATUS_NAMES[last_status] if died and last_status in HARMFUL else "",
                   death_burst_2s=burst if died else 0,
                   missed_dodges=human.missed, lapses=human.lapses,
                   status_exposed_frames=exposed, start_idle=idle)
        if sources is not None:
            row["input_stats"] = json.dumps(inputs, sort_keys=True)
        row["class"] = row.pop("cls")
        return row
    finally:
        env.close()


def parse_stages(spec: str) -> list[int]:
    out: list[int] = []
    for part in spec.split(","):
        if "-" in part:
            a, b = part.split("-")
            out.extend(range(int(a), int(b) + 1))
        elif part:
            out.append(int(part))
    return out


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rom", type=Path, default=ROOT / "rom/working/quintra.gbc")
    ap.add_argument("--state-dir", type=Path, default=ROOT / "tmp/stage-states")
    ap.add_argument("--skills", nargs="+", default=["nonexpert", "average", "skilled"],
                    choices=SKILLS)
    ap.add_argument("--heroes", nargs="+", default=list(CHAMPIONS), choices=CHAMPIONS)
    ap.add_argument("--stages", default="1-9")
    ap.add_argument("--kinds", nargs="+", default=["boss", "entry"], choices=KINDS)
    ap.add_argument("--seeds", type=int, default=4)
    ap.add_argument("--seed-base", type=int, default=1)
    ap.add_argument("--difficulty", choices=("normal", "easy"), default="normal")
    ap.add_argument("--boss-frames", type=int, default=None,
                    help="cap for every non-entry slice; default per kind: "
                         + ", ".join(f"{k} {v}" for k, v in KIND_FRAMES_DEFAULT.items())
                         + " (#1473)")
    ap.add_argument("--room-frames", type=int, default=3600)
    ap.add_argument("--will-cap", type=int, choices=(1, 2, 3, 4), default=None,
                    help="force WILL_LEVEL_CAP (Waygear bits 0-2) on every slice; for "
                         "Wolfkin this picks the Claw Sword form (#210)")
    ap.add_argument("--start", choices=("jitter", "legacy"), default="jitter",
                    help="jitter (default): idle frames hashed from the seed and cell over "
                         "--jitter-span (#967); legacy: the pre-#967 seed %% 7 start, which "
                         "reproduces older sweeps seed for seed")
    ap.add_argument("--jitter-span", type=int, default=DEFAULT_JITTER_SPAN,
                    help="start phases a jittered seed draws from (default %(default)s frames)")
    ap.add_argument("--input-stats", action="store_true",
                    help="boss, hexa or duel: add JSON counts of frames and HP losses by "
                         "pad/A input and damage source (requires matching obj listings)")
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument("--out", type=Path, default=ROOT / "tmp/balance/arena.csv")
    return ap


def main() -> int:
    ap = build_parser()
    args = ap.parse_args()
    if args.input_stats and any(k in FIGHT_ROOM_KINDS or k == "entry" for k in args.kinds):
        ap.error("--input-stats requires --kinds boss, hexa or duel")
    if args.jitter_span < 1:
        ap.error("--jitter-span must be at least 1")
    suffix = "-easy" if args.difficulty == "easy" else ""
    tasks = []
    for skill in args.skills:
        for hero in args.heroes:
            for stage in parse_stages(args.stages):
                for kind in args.kinds:
                    src = ("entry" if kind in FIGHT_ROOM_KINDS
                           else "boss" if kind == "hexa" else kind)
                    if kind == "hexa" and stage != 9:
                        continue  # Hexa follows the Void Lord: stage-9 heroes only
                    state = args.state_dir / f"quintra-stage-{stage:02d}-{src}-{hero}{suffix}.pyboy"
                    if not state.exists():
                        raise SystemExit(f"missing {state}; run make_stage_states.py first")
                    for i in range(args.seeds):
                        tasks.append(dict(rom=str(args.rom), state=str(state), skill=skill,
                                          cls=CHAMPIONS.index(hero), stage=stage, kind=kind,
                                          seed=args.seed_base + i,
                                          frames=slice_cap(kind, args.boss_frames, args.room_frames),
                                          will_cap=args.will_cap, start=args.start,
                                          jitter_span=args.jitter_span, input_stats=args.input_stats))
    started = time.time()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    # Rows stream to the CSV as slices finish, so a long sweep can be read
    # (or reported on) before it ends.
    with args.out.open("w", newline="") as f, ProcessPoolExecutor(max_workers=args.jobs) as pool:
        fields = FIELDS + ["input_stats"] if args.input_stats else FIELDS
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        futures = [pool.submit(run_slice, t) for t in tasks]
        for n, fut in enumerate(as_completed(futures), 1):
            r = fut.result()
            rows.append(r)
            w.writerow({k: r[k] for k in fields})
            f.flush()
            if n % 50 == 0 or n == len(tasks):
                print(f"[arena] {n}/{len(tasks)} slices, {round(time.time() - started)}s", flush=True)
    meta = {"rom_sha256": json.loads((args.state_dir / "manifest.json").read_text()).get("rom_sha256"),
            "slices": len(rows), "seconds": round(time.time() - started),
            "skills": args.skills, "heroes": args.heroes, "stages": parse_stages(args.stages),
            "kinds": args.kinds, "seeds": args.seeds, "difficulty": args.difficulty,
            "will_cap": args.will_cap, "start": args.start,
            "jitter_span": args.jitter_span if args.start == "jitter" else None}
    caps = {k: slice_cap(k, args.boss_frames, args.room_frames) for k in args.kinds}
    lines, warnings = outcome_summary(rows, caps)
    meta["frames_cap"] = caps
    meta["timeouts"] = {k: sum(r["kind"] == k and r["outcome"] == "timeout" for r in rows)
                        for k in args.kinds}
    args.out.with_suffix(".json").write_text(json.dumps(meta, indent=2))
    print(f"[arena] {len(rows)} slices in {meta['seconds']}s -> {args.out}")
    for line in lines:
        print(line)
    for line in warnings:
        print(line, file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
