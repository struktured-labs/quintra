#!/usr/bin/env python3
"""Dungeon mini-bosses vary their attacks (#2100).

For the Warden of every stage 1-9 (the 16x16 Sentinel on 1-5, the 32x32
late Warden on 6-9), walked into from the stage's own entry checkpoint
(balance_arena.enter_miniboss, the real door):

  * variety: over 15 s with an untouchable hero it throws at least two
    different moves, and never the same move three times running; over
    30 s its moves do not come round in one fixed order (the late Wardens'
    old loop). At 12+ moves a random order does so by chance about once in
    8000;
  * a dent, not a wipe: its heavy move (a Sentinel's Crushing Bolt, a late
    Warden's dash) taken standing, from full HP, costs 1.5-3 hearts and
    never kills. Only that move is measured: the hero is untouchable until
    it winds up (see fight()).

Moves are read from RAM: a Sentinel's ai_data[4] bits 3-5 hold the move it
just threw (set each volley), a late Warden's ai_data[4] bits 2+ its pattern
row (read as each wind-up starts).

Honours QUINTRA_TEST_ROM and QUINTRA_STATE_DIR.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
ROM = Path(os.environ.get("QUINTRA_TEST_ROM", ROOT / "rom/working/quintra.gbc")).resolve()
STATES = Path(os.environ.get("QUINTRA_STATE_DIR", ROOT / "tmp/stage-states"))
os.environ["QUINTRA_TEST_ROM"] = str(ROM)

import balance_arena as ba  # noqa: E402
from quintra_pyboy_env import QuintraPyBoyEnv  # noqa: E402

HERO = "wolfkin"
ENEMY_STONE_SENTINEL = 1
LATE_MB_TAG = 0x10
VARIETY_FRAMES = 900          # 15 s
ORDER_FRAMES = 1800           # 30 s, for the fixed-rotation check


def s16(m, a):
    v = m[a] | m[a + 1] << 8
    return v - 0x10000 if v & 0x8000 else v


def warden(env):
    m, ents = env.pb.memory, env.addrs["_entities"]
    for i in range(32):
        e = ents + i * 28
        if m[e] == 2 and m[e + 1] & 1 and m[e + 17] == ENEMY_STONE_SENTINEL and not m[e + 20] & 1:
            return e
    return None


class Moves:
    """Each move as it starts: a Sentinel's thrown volley, a Reaver's wind-up."""

    def __init__(self, m, e):
        self.m, self.e = m, e
        self.late = bool(m[e + 19] & LATE_MB_TAG)
        self.prev_timer = m[e + 18]
        self.prev_phase = m[e + 21] & 3
        self.seen, self.frames = [], []
        self.t = 0

    def tick(self):
        m, e = self.m, self.e
        self.t += 1
        n = len(self.seen)
        self._tick(m, e)
        if len(self.seen) > n:
            self.frames.append(self.t)

    def _tick(self, m, e):
        if self.late:
            phase = m[e + 21] & 3
            if phase == 1 and self.prev_phase == 0:
                self.seen.append(m[e + 21] >> 2)
            self.prev_phase = phase
        else:
            timer, st = m[e + 18], m[e + 21]
            # A volley resets ai_data[1] upward; a bolt's wind-up sets bit 7
            # and is not a move of its own (its bolts are, when thrown).
            # Without the picker (before #2100) a volley still counts, as "?".
            if timer > self.prev_timer + 1 and not st & 0x80:
                self.seen.append((st >> 3) & 7 if st & 0x40 else "?")
            self.prev_timer = timer


OFFSET = 40                   # px between the hero and the Warden


def spot(m, e, off, late):
    """OFFSET px straight above or below the Warden, where its moves land:
    x = body + 8 is a Sentinel's aim line (its aimed bolt is then straight
    and crosses the hero's hurtbox, x+5..x+10); x = body + 2 puts that
    hurtbox inside a late Warden's 15x15 hit core (the body's top-left),
    which a dash on the hero's lane brings along. A hero level with the body
    is not used: an aimed shot passes a pixel over its feet-high hurtbox."""
    ey = s16(m, e + 7)
    off = -off if ey >= 16 + off else off      # above it, unless that is the wall
    return (s16(m, e + 3) + (2 if late else 8), ey + 8 + off)


def hold(env, e, off, invulnerable, pin=None, late=False):
    """The hero keeps to spot(): in view (off-screen bodies sleep), never
    touched (contact is not the pattern), every volley its. With `pin`, it
    stands there instead."""
    m, pl = env.pb.memory, env.addrs["_player"]
    hero = pin or spot(m, e, off, late)
    m[pl + 9], m[pl + 10] = hero[0] & 0xFF, (hero[0] >> 8) & 0xFF
    m[pl + 11], m[pl + 12] = hero[1] & 0xFF, (hero[1] >> 8) & 0xFF
    if invulnerable:
        m[pl + 15] = 60
        m[pl + 2] = m[pl + 1]
    m[e + 14] = max(m[e + 14], 40)        # it never dies in the test
    env.pb.tick()


def clear_shots(env):
    m, ents = env.pb.memory, env.addrs["_entities"]
    for i in range(32):
        q = ents + i * 28
        if m[q] == 1:
            m[q + 1] &= 0xFE


# The late Warden's dash row in its table (late_miniboss.c), by stage.
DASH_ROW = {6: 0, 7: 1, 8: 0, 9: 2}


def heavy_starts(m, e, late, stage):
    """A Sentinel's bolt wind-up; a late Warden's dash, as it sets off."""
    if late:
        return (m[e + 21] & 3) == 2 and (m[e + 21] >> 2) == DASH_ROW[stage]
    return bool(m[e + 21] & 0x80)


def core_spot(m, e):
    """Where the hero's hurtbox (x+5..x+10, y+9..y+14) sits inside a late
    Warden's 15x15 hit core, the body's top-left."""
    return (s16(m, e + 3) + 2, s16(m, e + 7))


def fight(stage, frames, heavy=False):
    """Moves over `frames` with an untouchable hero. With `heavy`, only the
    heavy move is measured, the hero mortal from its start: a Sentinel's
    bolts thrown at a hero standing in their line, the Sentinel held still
    and its next volley held back; a late Warden's dash with the hero on its
    hit core until the dash ends. Where a dash runs, and whether it finds the
    hero, is the Warden's own lane choice, which #2100 leaves alone."""
    env = QuintraPyBoyEnv(ROM)
    try:
        env.load_state(STATES / f"quintra-stage-{stage:02d}-entry-{HERO}.pyboy")
        ba.enter_miniboss(env, stage, "warden")
        m, pl = env.pb.memory, env.addrs["_player"]
        for _ in range(30):
            env.pb.tick()
        e = warden(env)
        assert e is not None, f"stage {stage}: no Warden"
        moves = Moves(m, e)
        off = OFFSET
        hp_max = m[pl + 1]
        late = moves.late
        pin, end, body = None, frames, None
        for f in range(frames):
            if heavy and pin is None and heavy_starts(m, e, moves.late, stage):
                pin = core_spot(m, e) if late else spot(m, e, off, late)
                m[pl + 2], m[pl + 15] = hp_max, 0
                end = f + 180
                body = bytes(m[e + 3:e + 11])
                clear_shots(env)              # only this move's own count
            if body is not None and not moves.late:
                for i, b in enumerate(body):
                    m[e + 3 + i] = b
                if not m[e + 21] & 0x80:          # the bolts are out
                    m[e + 18] = max(m[e + 18], 2)
            if pin is not None and late:
                pin = core_spot(m, e)             # on the body for the whole dash
            hold(env, e, off, pin is None, pin, late)
            moves.tick()
            if pin is not None and late and m[e + 21] & 3 == 0:
                break                             # the dash is over
            if f >= end or m[pl + 2] == 0:
                break
        return dict(moves=moves.seen, frames=moves.frames, late=moves.late, hp=m[pl + 2],
                    hp_max=hp_max, thrown=pin is not None)
    finally:
        env.close()


def main() -> int:
    bad = []
    for stage in range(1, 10):
        v = fight(stage, ORDER_FRAMES)
        seq, frames = v["moves"], v["frames"]
        rotation = len(seq) >= 12 and all(
            seq[i] == seq[i + len(set(seq))] for i in range(len(seq) - len(set(seq))))
        if rotation:
            bad.append(f"stage {stage}: the moves come in one fixed order {seq}")
        seq = [mv for mv, f in zip(seq, frames) if f < VARIETY_FRAMES]
        triple = any(seq[i] == seq[i + 1] == seq[i + 2] for i in range(len(seq) - 2))
        if len(set(seq)) < 2:
            bad.append(f"stage {stage}: one move in 15 s {seq}")
        if triple:
            bad.append(f"stage {stage}: the same move three times running {seq}")
        h = fight(stage, 2400, heavy=True)
        lost = (h["hp_max"] - h["hp"]) / 2
        if not h["thrown"]:
            bad.append(f"stage {stage}: no heavy move in 40 s")
        elif h["hp"] == 0:
            bad.append(f"stage {stage}: the heavy move killed a hero from full {h}")
        elif not 1.5 <= lost <= 3:
            bad.append(f"stage {stage}: the heavy move dealt {lost:g} hearts, not 1.5-3")
        print(f"[miniboss-variety] stage {stage} {'late' if v['late'] else 'sentinel'}: "
              f"moves {seq}; heavy move from full {h['hp_max']} -> {h['hp']} ({lost:g} hearts)",
              flush=True)
    if bad:
        print(f"[miniboss-variety] FAIL {bad}")
        return 1
    print("[miniboss-variety] PASS stages 1-9: every Warden varies its moves without a "
          "triple or a fixed order, and its heavy move dents a hero from full by 1.5-3 hearts")
    return 0


if __name__ == "__main__":
    sys.exit(main())
