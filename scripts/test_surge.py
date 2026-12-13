#!/usr/bin/env python3
"""ROM contract: Surge Spark is visible, temporary, and class-shaped."""
import re
from pathlib import Path

from pyboy import PyBoy
from room_reveal import wait_room_shown  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom/working/quintra.gbc"
NOI = ROM.with_suffix(".noi").read_text()


def addr(name):
    match = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)
    if not match:
        raise RuntimeError(f"missing symbol {name}")
    return int(match.group(1), 16)


def put_fix8(pb, address, pixels):
    raw = pixels << 8
    for i in range(4):
        pb.memory[address + i] = (raw >> (i * 8)) & 0xFF


def first_player_shot(pb, entities):
    for i in range(32):
        e = entities + i * 28
        if pb.memory[e] == 1 and (pb.memory[e + 1] & 0x10):
            return e
    raise AssertionError("no player projectile")


def player_shots(pb, entities):
    return [entities + i * 28 for i in range(32)
            if pb.memory[entities + i * 28] == 1
            and pb.memory[entities + i * 28 + 1] & 0x10]


def clear_entities(pb, entities):
    for i in range(32 * 28):
        pb.memory[entities + i] = 0
    pb.tick()
    for i in range(32 * 28):
        pb.memory[entities + i] = 0


def boot_class(class_id, screen, player):
    pb = PyBoy(str(ROM), window="null", cgb=True)
    for _ in range(240): pb.tick()
    pb.button("start")
    for _ in range(30): pb.tick()
    for _ in range(class_id):
        pb.button("down")
        for _ in range(16): pb.tick()
    pb.button("a")
    wait_room_shown(pb, after=8)   # the old 80 ticks: 8 after the reveal
    assert pb.memory[screen] == 5 and pb.memory[player] == class_id, (
        f"could not enter live class-{class_id} room")
    return pb


PROJ_AUX_SWORD_BEAM = 0xEE  # src/game/projectile.h


def collect_surge(pb, player, entities, surge_ticks):
    clear_entities(pb, entities)
    px = pb.memory[player + 9] | (pb.memory[player + 10] << 8)
    py = pb.memory[player + 11] | (pb.memory[player + 12] << 8)
    surge = entities
    pb.memory[surge] = 3
    pb.memory[surge + 1] = 3
    put_fix8(pb, surge + 2, px + 4)
    put_fix8(pb, surge + 6, py + 8)
    pb.memory[surge + 12] = 126
    pb.memory[surge + 13] = 6
    pb.memory[surge + 16] = 255
    pb.memory[surge + 17] = 14
    pb.memory[surge + 25] = 0x66
    # Usually collected within three frames; a class whose first room is
    # still settling may hold the main loop a little longer.
    for _ in range(30):
        pb.tick()
        if pb.memory[surge] == 0:
            break
    assert pb.memory[surge] == 0, "Surge Spark was not collected"
    assert pb.memory[surge_ticks] > 100, "Surge Spark did not start its temporary timer"
    assert any(pb.memory[0x8000 + 126 * 16 + i] for i in range(16)), \
        "Surge Spark OBJ art was not loaded"


def main():
    player, entities, screen = map(addr, ("_player", "_entities", "_loop_current_screen"))
    surge_ticks = addr("_room_weapon_surge_ticks")
    will_offset = 42
    # Item-authored base A damages for Wolfkin, Sauran, Corvin, Picsean,
    # Vespine.  Every one receives the shared +1 damage, then its own
    # geometry expression below.  Permanent ATK must never change.
    base_weapon_damage = (1, 4, 3, 2, 2)   # Featherbarb 3 (#214)
    for class_id in range(5):
        if class_id == 0:
            # Wolfkin's A is the sword (wolfkin_sword.c): a multi-segment
            # swing whose damage adds a slash/stab bonus, plus a flat-damage
            # beam at full HP. Measure an unsurged swing to compare against.
            plain = boot_class(0, screen, player)
            clear_entities(plain, entities)
            plain.memory[player + 22] = 0
            plain.button("a")
            for _ in range(3): plain.tick()
            plain_shots = [shot for shot in player_shots(plain, entities)
                           if plain.memory[shot + 23] != PROJ_AUX_SWORD_BEAM]
            plain_blade = sorted(plain.memory[shot + 26] for shot in plain_shots)
            plain_pierce = sorted(plain.memory[shot + 14] for shot in plain_shots)
            plain.stop(save=False)
            assert plain_blade, "Wolfkin did not swing its sword"
        pb = boot_class(class_id, screen, player)
        collect_surge(pb, player, entities, surge_ticks)
        base_atk = pb.memory[player + 5]
        pb.memory[player + 22] = 0
        pb.button("a")
        for _ in range(3): pb.tick()
        shots = player_shots(pb, entities)
        assert shots, f"class-{class_id} did not fire a surged A attack"
        if class_id == 0:
            # Ruling #448.1 (wolfkin-longsword spec 4b): the full-HP sword
            # beam deals a fixed 3 (wolfkin_beam_spawn). ATK and Surge do not
            # raise it, so it sits outside the shared Surge contract.
            beams = [shot for shot in shots
                     if pb.memory[shot + 23] == PROJ_AUX_SWORD_BEAM]
            assert beams and all(pb.memory[b + 26] == 3 for b in beams), (
                "ruling #448.1: surged full-HP sword beam must deal exactly 3: "
                f"{[pb.memory[b + 26] for b in beams]}")
            shots = [shot for shot in shots
                     if pb.memory[shot + 23] != PROJ_AUX_SWORD_BEAM]
            blade = sorted(pb.memory[shot + 26] for shot in shots)
            assert blade == [damage + 1 for damage in plain_blade], (
                f"class-0 lacked shared Surge damage: {blade} vs {plain_blade}")
        else:
            full = base_atk + base_weapon_damage[class_id] + 1
            dmg = sorted(pb.memory[shot + 26] for shot in shots)
            if class_id == 1:
                # #214: Sauran's Tail Spike fans; the two diagonal spikes
                # carry half the surged blow, rounded up.
                expect = sorted([full] + [(full + 1) // 2] * (len(dmg) - 1))
                assert len(dmg) == 3 and dmg == expect, (
                    f"class-1 surged fan damage {dmg}, want {expect}")
            elif class_id == 2:
                # #214 gap 7: at full HP Corvin's main feather carries +1
                # (projectile_tail_fan); Gale Surge's second lane does not.
                at_full = pb.memory[player + 2] == pb.memory[player + 1]
                expect = sorted([full + at_full] + [full] * (len(dmg) - 1))
                assert len(dmg) == 2 and dmg == expect, (
                    f"class-2 surged feathers {dmg}, want {expect}")
            else:
                assert all(d == full for d in dmg), \
                    f"class-{class_id} lacked shared Surge damage"
        assert pb.memory[player + 5] == base_atk, "Surge Spark mutated permanent ATK"
        if class_id == 0:
            # Ruling #448.3 (wolfkin-longsword spec 4b): Razor Surge has no
            # sword form. The segments already pierce, and the projectile-era
            # "cleaves one more body" branch (room.c) never runs for the
            # sword, so Surge's shared +1 is all Wolfkin gets: same pierce.
            pierce = sorted(pb.memory[shot + 14] for shot in shots)
            assert pierce == plain_pierce, (
                f"ruling #448.3: Surge changed sword pierce {pierce} vs {plain_pierce}")
        elif class_id == 1:
            # PyBoy may expose the queued A edge on the first or second tick.
            # Either sampling phase leaves 13/14 of the surged 16-frame life;
            # an ordinary 12-frame spike cannot satisfy this contract.
            # #214: the reach goes on the centre blow (the full-damage spike).
            # #811: facing a cardinal, both half-damage fan spikes fly a
            # diagonal, so their 12-frame life is cut to 8 (12 * 181/256,
            # rounded) and they stop on the centre's 48 px arc. Sampled in the
            # same tick as the surged 16-frame centre: exactly 8 below it.
            centre = max(shots, key=lambda s: pb.memory[s + 26])
            assert len(shots) == 3 and pb.memory[centre + 16] in (13, 14), \
                "Sauran Longtail Surge lost its extra reach"
            sides = sorted(pb.memory[s + 16] for s in shots if s != centre)
            assert sides == [pb.memory[centre + 16] - 8] * 2, \
                f"#811: diagonal fan spikes outreach the centre: life {sides}"
        elif class_id == 2:
            assert len(shots) == 2, "Corvin Gale Surge did not open a feather lane"
            velocities = {(pb.memory[shot + 10], pb.memory[shot + 11]) for shot in shots}
            assert len(velocities) == 2, "Corvin Surge feathers overlap instead of widening"
        elif class_id == 3:
            assert len(shots) == 1 and pb.memory[shots[0] + 14] == 3 \
                and pb.memory[shots[0] + 25] == 0x99, \
                "Picsean Tide Surge lost its broad piercing bubble"
        else:
            assert len(shots) == 1 and pb.memory[shots[0] + 14] == 2, \
                "Vespine Thorn Surge did not pierce a second target"

        # One class also proves the boon really expires in live gameplay.
        # Sauran's A is the generic projectile path; Wolfkin's sword swing
        # changes shape with its own combo state, so it is a poor probe.
        if class_id == 1:
            for _ in range(1200): pb.tick()
            assert pb.memory[surge_ticks] == 0, "Surge Spark timer did not expire"
            clear_entities(pb, entities)
            pb.memory[player + 22] = 0
            # The expiry wait legitimately fills the restraint-based Will
            # meter. This assertion isolates Surge, so prevent the next A
            # edge from becoming Wolfkin's separate full-Will MAX strike.
            pb.memory[player + will_offset] = 0
            pb.button("a")
            for _ in range(3): pb.tick()
            # #214: Sauran fans three spikes; the centre blow is the strongest.
            shot = max(player_shots(pb, entities), key=lambda s: pb.memory[s + 26])
            assert pb.memory[shot + 26] == base_atk + base_weapon_damage[1], \
                "expired Surge Spark still boosted damage"
        pb.stop(save=False)
    print("[surge] PASS shared temporary damage + five class-shaped A boons + expiry")


if __name__ == "__main__":
    main()
