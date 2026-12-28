#!/usr/bin/env python3
"""Live-ROM contract for the nine telegraphed Colossus signatures."""
import hashlib
import json
from pathlib import Path
from loop_sync import LoopSync
from test_boss_identity import EN, NOI, PL, ROM, addr, enter_boss


ENTITY_SIZE = 28
EXPECTED = (3, 8, 13, 5, 8, 5, 8, 5, 8)
NAMES = (
    "Prism Lance", "(Briar Crown: acts)", "Smoke Ring",
    "Frost Breath", "Miasma Bloom", "Death Sweep",
    "Sunfall", "Threefold Deluge", "Event Horizon",
)


def clear_disposable(pb):
    for slot in range(32):
        entity = EN + slot * ENTITY_SIZE
        if pb.memory[entity] in (1, 4):
            pb.memory[entity] = pb.memory[entity + 1] = 0


class Snap:
    """The entity table (and a few named bytes) as of one finished game
    frame. Taken inside LoopSync's hook, so a shot is never seen between
    its spawn and its boss flag (#760: a PyBoy tick can end mid-update)."""

    def __init__(self, pb, extra=()):
        self.ent = bytes(pb.memory[EN:EN + 32 * ENTITY_SIZE])
        self.extra = {a: pb.memory[a] for a in extra}
        self.memory = self

    def __getitem__(self, a):
        if EN <= a < EN + 32 * ENTITY_SIZE:
            return self.ent[a - EN]
        return self.extra[a]


def hostile_projectiles(pb, style=None):
    result = []
    for slot in range(32):
        entity = EN + slot * ENTITY_SIZE
        if (pb.memory[entity] == 1
                and pb.memory[entity + 1] & 1
                and not pb.memory[entity + 1] & 0x10
                and style in (None, pb.memory[entity + 15])):
            assert pb.memory[entity+1]&0x80, 'signature bypassed shared boss projectile rules'
            result.append((pb.memory[entity+17], pb.memory[entity+18]))
    return result


def main():
    report = []
    captures = []
    for stage, (name, expected) in enumerate(zip(NAMES, EXPECTED)):
        pb, boss = enter_boss(stage, keep_open=True)
        sync = LoopSync(pb, NOI)
        record = dict(stage=stage, name=name, trace=[])
        captures.append(record)
        try:
            clear_disposable(pb)
            # Some arenas (Bloodmoon) spend longer than enter_boss's fixed
            # settle before the boss's first tick latches its max HP.
            for _ in range(240):
                if pb.memory[boss + 23] > 1:
                    break
                pb.tick()
            clear_disposable(pb)
            maximum = pb.memory[boss + 23]
            assert maximum > 1, f"stage {stage + 1} never captured max HP"
            if stage == 1:
                # Briar Crown (#1467) replaced Coil Tempest with its four
                # acts: at half HP it changes act and never arms a signature.
                act = addr("_boss_act")
                pb.memory[boss + 14] = maximum // 2 - 1
                armed = 0
                for _ in range(240):
                    pb.memory[PL + 15] = 255
                    pb.memory[PL + 2] = 16
                    pb.tick()
                    armed |= pb.memory[boss + 20] & 0xC0
                assert not armed, f"Briar Crown armed a signature: {armed:#x}"
                assert pb.memory[act] == 2, f"Briar Crown at half HP is in act {pb.memory[act]}"
                report.append("2:Briar Crown acts, no signature")
                continue
            if stage == 2:
                # Ember is not on the shared one-shot signature dispatcher:
                # the Kilnback pack fuses into the Kiln King (#1480), and its
                # signature is the smoke ring. Fuse it, light the middle
                # chimney, and prove a ring of thirteen stars unrolls from it,
                # each on its own angle (#1766, kiln_curtain.c; a bullet-kit
                # shot reads as a spiral, 3).
                kiln_on, chim = addr("_kiln_on"), addr("_kiln_chim")
                chim_t, mode = addr("_kiln_chim_t"), addr("_kiln_mode")
                pb.memory[boss + 14] = maximum - (maximum >> 2)
                for _ in range(600):
                    pb.memory[PL + 15] = 255
                    pb.memory[PL + 2] = 16
                    pb.tick()
                    if pb.memory[kiln_on]:
                        break
                assert pb.memory[kiln_on], "the Kilnback pack never fused"
                pb.tick(4)
                clear_disposable(pb)
                pb.memory[mode] = 5          # KM_CRACKED: no Stoke, no lurch
                for k in range(3):
                    pb.memory[chim + k] = 0
                    pb.memory[chim_t + k] = 0
                pb.memory[chim + 1] = 2      # KC_SMOKE
                # The first stars meet a wall before the last leave: gather
                # them as they come, up to the fan (tick 49).
                angles = set()
                for _ in range(60):
                    pb.memory[PL + 15] = 255
                    snap = sync.read(lambda p: Snap(p, (chim + 1,)))
                    # The pack's last aimed shots may still be out (lane, 6).
                    current = [s for s in hostile_projectiles(snap) if s[1] == 3]
                    record['trace'].append([snap.memory[chim + 1], current])
                    if pb.memory[chim_t + 1] >= 46:
                        break
                    angles |= {a for a, _ in current}
                assert len(angles) == expected, (
                    f"Smoke Ring sent stars along {sorted(angles)}, expected {expected} ways")
                report.append(f"3:Kiln King Smoke Ring={len(angles)}")
                continue
            if stage == 0:
                # Harkstone (#1445) casts its own Prism Lance, on every other
                # landing from Act II (harkstone.c lance_*), in place of the
                # shared half/quarter cast: a 48-tick tell, then three bolts.
                lance = addr("_hk_lance_t")
                pb.memory[boss + 14] = maximum * 3 // 4 - 2
                initial_timer, shots = 0, []
                for _ in range(600):
                    pb.memory[PL + 15] = 255
                    pb.memory[PL + 2] = 16
                    if pb.memory[lance] > 1:
                        initial_timer = max(initial_timer, pb.memory[lance])
                    if initial_timer:
                        clear_disposable(pb)   # the volley's shots are not the Lance
                    pb.tick()
                    if initial_timer and not pb.memory[lance]:
                        snap = sync.read(Snap)
                        shots = hostile_projectiles(snap)
                        break
                assert initial_timer >= 40, (
                    f"stage 1 {name} lost its long warning: {initial_timer}")
                assert len(shots) >= expected and len(set(shots)) == 1, (
                    f"stage 1 {name} lost its unified fat lane: {shots}")
                report.append(f"1:{name}={len(shots)}")
                continue
            if stage == 3:
                # The Frost Wyrm (#1505) replaced the Spider's Web Crucifix:
                # the shared signature is spent at spawn (its acts are its
                # crises), and its own Frost Breath (Acts II and IV) is a
                # 72-tick inhale with the throat open, then a five-shot SLOW
                # cone due south. Act II starts at 3/4 HP.
                assert pb.memory[boss + 20] & 0xA0 == 0xA0, (
                    f"Frost Wyrm left the shared signature armed: {pb.memory[boss + 20]:#x}")
                mode, wy_t, inhale = addr("_wy_mode"), addr("_wy_t"), 6
                pb.memory[boss + 14] = maximum * 3 // 4 - 2
                inhaled, shots = 0, []
                for _ in range(2400):
                    pb.memory[PL + 15] = 255
                    pb.memory[PL + 2] = 16
                    if pb.memory[mode] == inhale:
                        # Its own tick count: sync.read below spans frames.
                        inhaled = max(inhaled, pb.memory[wy_t])
                        clear_disposable(pb)   # icicle shadows are not the breath
                    pb.tick()
                    armed = pb.memory[boss + 20] & 0x40
                    assert not armed, "Frost Wyrm armed the shared signature"
                    if inhaled:
                        snap = sync.read(Snap)
                        shots = hostile_projectiles(snap)
                        if len(shots) >= expected:
                            break
                assert inhaled >= 40, f"stage 4 {name} lost its long warning: {inhaled}"
                assert len(shots) == expected and {p for _, p in shots} == {1}, (
                    f"stage 4 {name} is not a {expected}-shot wave cone: {shots}")
                assert sorted(a for a, _ in shots) == list(range(14, 19)), (
                    f"stage 4 {name} lost its southward fan: {shots}")
                slow = [snap.memory[EN + i * ENTITY_SIZE + 22] for i in range(32)
                        if snap.memory[EN + i * ENTITY_SIZE] == 1
                        and snap.memory[EN + i * ENTITY_SIZE + 1] & 1]
                assert all(v & 0x80 for v in slow), f"stage 4 {name} carries no status: {slow}"
                report.append(f"4:{name}={len(shots)}")
                continue
            if stage == 4:
                # Bogheart (#1575) replaced the Mire Heart's Miasma Bloom: the
                # shared signature is spent at spawn (its acts are its crises:
                # the gasp, the flood, the torn roots; test_bogheart.py).
                assert pb.memory[boss + 20] & 0xA0 == 0xA0, (
                    f"Bogheart left the shared signature armed: {pb.memory[boss + 20]:#x}")
                pb.memory[boss + 14] = maximum // 2
                for _ in range(480):
                    pb.memory[PL + 15] = 255
                    pb.memory[PL + 2] = 16
                    pb.tick()
                    assert not pb.memory[boss + 20] & 0x40, "Bogheart armed the shared signature"
                report.append("5:Bogheart (no shared signature)")
                continue
            if stage in (5, 6, 7, 8):
                # #1582: half health is Duskharrow's Act III, whose change
                # adds phase HP back over the sweep's half-health line. Let
                # the act settle, then set the half again. The Sun Golem's
                # Sunfall (#1583) and the Blood Hydra (#1659) refill at their
                # acts the same way, and so does The Unnamer (#1872).
                pb.memory[boss + 14] = maximum // 2
                for _ in range(60):
                    pb.memory[PL + 15] = 255
                    pb.memory[PL + 2] = 16
                    pb.tick()
                    if stage == 8:      # and his Refusal's ring comes first (#1910)
                        pb.memory[addr("_rf_state")] = 0
            pb.memory[boss + 14] = maximum // 2

            saw_warning = False
            initial_timer = 0
            shots = []
            for _ in range(320):
                pb.memory[PL + 15] = 255
                pb.memory[PL + 2] = 16
                snap = sync.read(Snap)
                flags = snap.memory[boss + 20]
                if flags & 0x40:
                    saw_warning = True
                    initial_timer = max(initial_timer, snap.memory[boss + 18])
                # Needles left of his last volley, which his Refusal's ring would
                # have cleared, are not the Horizon's: its eight are style 3.
                current = hostile_projectiles(snap, 3 if stage == 8 else None)
                record['trace'].append([flags,snap.memory[boss+18],current])
                if (saw_warning and not (flags & 0x40)
                        and snap.memory[boss + 18] >= 30
                        and len(current) >= expected):
                    shots = current
                    break

            assert saw_warning and initial_timer >= 40, (
                f"stage {stage + 1} {name} lost its long warning: {initial_timer}")
            assert snap.memory[boss + 20] & 0x80, (
                f"stage {stage + 1} {name} did not latch as spent")
            assert snap.memory[boss + 18] >= 30, (
                f"stage {stage + 1} {name} lost its recovery window")
            assert len(shots) == expected, (
                f"stage {stage + 1} {name} emitted {len(shots)}, expected {expected}")

            if stage in (0, 2, 7):
                assert len(set(shots)) == 1, f"{name} lost its unified fat lane"
            elif stage == 5:
                assert all(angle in (8,24) and pattern == 5 for angle, pattern in shots), (
                    "Death Sweep no longer crosses one horizontal row")
            elif stage in (1, 6, 8):
                assert len(set(shots)) == 8, f"{name} lost its complete radial bloom"
            report.append(f"{stage + 1}:{name}={len(shots)}")
        finally:
            pb.stop(save=False)
            sha=hashlib.sha256(ROM.read_bytes()).hexdigest()
            out=Path('tmp')/f'boss-signatures-{sha}.json'
            out.parent.mkdir(exist_ok=True)
            out.write_text(json.dumps(dict(rom_sha256=sha,records=captures)))

    print("[colossus-signatures] PASS " + "; ".join(report))


if __name__ == "__main__":
    main()
