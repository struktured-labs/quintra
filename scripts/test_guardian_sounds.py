#!/usr/bin/env python3
"""The stone guardians' own sounds (#1977, #1978), on the live cart.

Glarestone and Cragmortar used the general tick, shot and hit sounds. Now, in a
seeded room of each kind, with the hero standing in its reach:

  Glarestone  its lock plays the lock chirp (a rising sweep on CH1), and the
              moment it fires the zap: 7-bit noise on CH4 under a falling
              sweep on CH1;
  Cragmortar  its lob plays the falling bell (a slow downward sweep on CH1)
              while the ball flies, and its landing the boom (low 15-bit noise
              on CH4), LOBBER_FLY_FRAMES after the lob;

each once an attack, at the frame its phase changes, and no other guardian
sound. A while after, both channels' claims are over, so the music has them
again. The registers are read on the cart, after the frame the sound began.

They give way (#1985 review): with the hurt sound on CH1 the zap and the bell
leave CH1 alone, and play their CH4 half; a lob while a bell still rings does
not restart it; with the low-health heartbeat playing, the zap and the boom
claim no CH4 frame, so the music skips no beat.

usage: PYTHONPATH=scripts/quintra_sitecustomize:scripts \\
       uv run --with pyboy --with pillow python scripts/test_guardian_sounds.py
"""
import re
import sys
from pathlib import Path

from test_stage_archetypes import generated_room
from test_stage_events import PL, addr
from test_trap_guardians import LASER, LOBBER, num
from test_trap_sentry import S, hero, quiet, sentry, stand_spot

ROOT = Path(__file__).resolve().parent.parent
NOI = (ROOT / "rom/working/quintra.noi").read_text()
SWEEP, LOCK, REST, FIRE = 0, 1, 2, 3
VOICES = ("lock", "zap", "lob", "boom")
NR10, NR11, NR12, NR42, NR43 = 0xFF10, 0xFF11, 0xFF12, 0xFF21, 0xFF22
fails, report = [], []


def ok(cond, what):
    if not cond:
        fails.append(what)


def where(name):
    v = int(re.search(rf"DEF _{name} 0x([0-9A-Fa-f]+)", NOI)[1], 16)
    return v >> 16, v & 0xFFFF


def listen(lob):
    kind = "Cragmortar" if lob else "Glarestone"

    def probe(pb, _tiles):
        m = pb.memory
        heard = []
        for v in VOICES:
            bank, at = where(f"sfx_guardian_{v}")
            pb.hook_register(bank, at, lambda name: heard.append([name, None]), v)
        s = sentry(pb)
        ok(s["count"] >= 1 and bool(s["x"] & 2) == lob, f"{kind}: not in its room ({s})")
        m[addr("_trap_sentry_count")] = 1
        mx, my = s["x"] * 8 + 8, s["y"] * 8 + 8
        quiet(pb)
        spot = stand_spot(pb, mx, my, 44)
        changes, phase, frame, regs = [], sentry(pb)["phase"], 0, {}
        rests = 0
        while frame < 1500 and rests < 2:
            hero(pb, *spot)
            m[PL + 15] = 200                  # no knock-back: the same spot every attack
            before = len(heard)
            pb.tick()
            quiet(pb)
            frame += 1
            now = sentry(pb)["phase"]
            if now != phase:
                changes.append((frame, phase, now))
                rests += now == REST
                phase = now
            for h in heard[before:]:
                h[1] = frame
                regs[h[0]] = {r: m[r] for r in (NR10, NR11, NR12, NR42, NR43)}
        for _ in range(60):                    # the claims run out
            pb.tick()
        names = [h[0] for h in heard]
        lock_at = [f for f, a, b in changes if b == LOCK]
        fire_at = [f for f, a, b in changes if b == FIRE]
        land_at = [f for f, a, b in changes if a == FIRE and b == REST]
        if lob:
            ok(names == ["lob", "boom"] * 2, f"{kind}: heard {names}")
            ok([h[1] for h in heard if h[0] == "lob"] == fire_at, f"{kind}: the bell at {heard}, fire at {fire_at}")
            ok([h[1] for h in heard if h[0] == "boom"] == land_at, f"{kind}: the boom at {heard}, landed at {land_at}")
            ok(all(b - a == num("LOBBER_FLY_FRAMES") for a, b in zip(fire_at, land_at)),
               f"{kind}: flight {fire_at} -> {land_at}")
            bell, boom = regs.get("lob", {}), regs.get("boom", {})
            ok(bell.get(NR10, 0) & 0x08 and bell.get(NR10, 0) >> 4 >= 4,
               f"{kind}: the bell does not fall slowly, NR10 {bell.get(NR10, 0):#x}")
            ok(not boom.get(NR43, 8) & 0x08 and boom.get(NR43, 0) >> 4 >= 6,
               f"{kind}: the boom is no low 15-bit noise, NR43 {boom.get(NR43, 0):#x}")
        else:
            ok(names == ["lock", "zap"] * 2, f"{kind}: heard {names}")
            ok([h[1] for h in heard if h[0] == "lock"] == lock_at, f"{kind}: the chirp at {heard}, lock at {lock_at}")
            ok([h[1] for h in heard if h[0] == "zap"] == fire_at, f"{kind}: the zap at {heard}, fire at {fire_at}")
            lock, zap = regs.get("lock", {}), regs.get("zap", {})
            ok(lock.get(NR10, 0) & 0x70 and not lock.get(NR10, 8) & 0x08,
               f"{kind}: the chirp does not rise, NR10 {lock.get(NR10, 0):#x}")
            ok(zap.get(NR43, 0) & 0x08 and zap.get(NR10, 0) & 0x08,
               f"{kind}: the zap is no 7-bit buzz over a falling sweep: {zap}")
        ok(m[addr("_sfx_ch1_busy")] == 0, f"{kind}: CH1 still claimed for {m[addr('_sfx_ch1_busy')]}")
        report.append(f"{kind}: {', '.join(f'{n} at {f}' for n, f in heard)}")
    return probe


LOCK_N = num("SENTRY_LOCK_FRAMES")
HURT, MARK = 7, 0x77                 # SFX_HURT; an NR10 no guardian sound writes


def give_way(lob):
    """Just before it fires: the hurt sound on CH1, then the heartbeat, then (for
    Cragmortar) a second lob while its bell still rings. Each time NR10 holds a
    mark no guardian sound writes: CH1 must keep it. (NR10's top bit reads 1.)"""
    kind = "Cragmortar" if lob else "Glarestone"

    def probe(pb, _tiles):
        m = pb.memory
        busy, cue, layers = addr("_sfx_ch1_busy"), addr("_sfx_ch1_cue"), addr("_music_layers")
        s = sentry(pb)
        m[addr("_trap_sentry_count")] = 1
        spot = stand_spot(pb, s["x"] * 8 + 8, s["y"] * 8 + 8, 44)

        def to_fire_eve(heart):
            for _ in range(900):
                hero(pb, *spot)
                m[PL + 15] = 200
                if heart:
                    m[layers] |= 0x80
                pb.tick()
                quiet(pb)
                st = sentry(pb)
                if st["phase"] == LOCK and st["timer"] == LOCK_N - 1:
                    return True
            return False

        def settle():
            for _ in range(150):
                hero(pb, *spot)
                m[PL + 15] = 200
                pb.tick()
                quiet(pb)
                if sentry(pb)["phase"] == REST:
                    return

        ok(to_fire_eve(False), f"{kind}: no attack")
        m[busy], m[cue], m[NR10] = 8, HURT, MARK
        pb.tick()
        ok(sentry(pb)["phase"] == FIRE, f"{kind}: did not fire on cue")
        ok(m[NR10] & 0x7F == MARK, f"{kind}: CH1 rewritten over the hurt sound (NR10 {m[NR10]:#x})")
        settle()

        ok(to_fire_eve(True), f"{kind}: no attack under the heartbeat")
        pb.tick()
        ok(m[addr("_sfx_ch4_busy")] == 0, f"{kind}: CH4 claimed for {m[addr('_sfx_ch4_busy')]} under the heartbeat")
        m[layers] &= 0x7F
        settle()

        if lob:
            ok(to_fire_eve(False), f"{kind}: no third attack")
            pb.tick()
            ok(m[NR10] & 0x7F == 0x6F, f"{kind}: no bell (NR10 {m[NR10]:#x})")
            for _ in range(8):
                pb.tick()
            m[S + 6], m[S + 8], m[NR10] = LOCK, LOCK_N - 1, MARK      # a lob while it rings
            pb.tick()
            ok(sentry(pb)["phase"] == FIRE, f"{kind}: the second lob did not come")
            ok(m[NR10] & 0x7F == MARK, f"{kind}: a second lob restarted the bell (NR10 {m[NR10]:#x})")
        report.append(f"{kind}: gives way to the hurt sound, the heartbeat" + (" and its own bell" if lob else ""))
    return probe


def main():
    for lob, room in ((False, LASER), (True, LOBBER)):
        generated_room(room[0], seed=room[1], local_room=room[2], probe=listen(lob))
        generated_room(room[0], seed=room[1], local_room=room[2], probe=give_way(lob))
    for line in report:
        print(" ", line)
    for f in fails:
        print("  FAIL", f)
    print(f"[guardian-sounds] {'FAIL' if fails else 'PASS'}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
