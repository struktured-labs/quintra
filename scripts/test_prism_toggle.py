#!/usr/bin/env python3
"""Live-ROM contract for the Prism Toggle crystal-switch chamber.

For a Trial or Waystone that the seeded puzzle pool turns into a Prism
Toggle (Stages 1, 2, 4 and 7 here, one for each template tier):

* the cart's chamber and its wiring match the Rust reference
  (`prism-dump`), tile by tile;
* a raised gate is solid pillars, a lowered one tinted floor, and either way
  its two posts carry the colours of the switches that move it;
* a strike starts the stage's clock: 24 s on Stage 1, 20 s on Stages 2-3,
  22 s later (#2071);
* a melee strike on a switch flips exactly that switch's gates, and so does
  Wolfkin's standing spin (once per swing); the switch never shatters;
* the gates a strike flipped, and the switch, pulse and settle back in their
  own colours, while every gate it left alone holds still;
* played switch by switch from the reference solution, every next switch is
  within reach on the live tiles and the seal only after the last strike;
* a shot at a switch that would raise a gate under the hero is refused, and
  the same shot counts once the hero has stepped off;
* standing on the gold seal unlocks the room, persists the slot bit, and
  lowers every barrier so the way back out is open;
* the open ring has a restored, slightly denser guard pack, and exactly one
  grounded inmate stays inside the goal pocket until the seal opens. The
  inmate cannot damage through closed walls, and the seal still solves.

Writes before/after PNGs and a GIF (native and 4x) to $PRISM_PREVIEW_DIR
(default tmp/). Run:

    uv run --with pyboy --with pillow python scripts/test_prism_toggle.py
"""
import os
import subprocess
from pathlib import Path

from quintra_topology import (
    PUZZLE_PRISM_TOGGLE, STAGE_START, dungeon_size, mission_graph,
    puzzle_slot_kind, room_seed,
)
from test_stage_archetypes import generated_room, addr, ROM

ROOT = Path(__file__).resolve().parent.parent
DUMP = ROOT / "target/release/prism-dump"
OUT = Path(os.environ.get("PRISM_PREVIEW_DIR", ROOT / "tmp"))
RS, PL, TM, EN = addr("_run_state"), addr("_player"), addr("_room_tilemap"), addr("_entities")
KIND, LOCKED = addr("_room_puzzle_kind"), addr("_room_puzzle_locked")
RAISED = addr("_prism_raised")
INMATE = addr("_prism_inmate_idx")
CLASS = addr("_prism_class")   # PRISM_H x PRISM_W: pal << 5 | index << 2 | kind
FLIPS = addr("_prism_flips")
SPAWNER = addr("_puzzle_spawner_state")
KIND_GATE, KIND_ORB, KIND_GOAL = 1, 2, 3
SPAWN_LIVE = 124
WALL, FLOOR, FLOOR2, FLOOR3, PILLAR, CRYSTAL = 2, 1, 19, 20, 21, 22
BGPAL_FLOOR, BGPAL_CRYSTAL, BGPAL_DOOR, BGPAL_CRACK = 0, 2, 3, 4
ENT_ENEMY, EF_ACTIVE = 2, 0x01
# Normal difficulty: 5 ring guards in Stages 1-3, 6 from Stage 4, plus inmate.
def ring_target(stage):
    return 5 + (1 if stage >= 3 else 0)


def put16(pb, address, value):
    pb.memory[address] = value & 0xFF
    pb.memory[address + 1] = (value >> 8) & 0xFF


def find_case(stage):
    for n in range(4000):
        seed = (0x7A11C0DE + n * 2654435761) & 0xFFFFFFFF
        for slot, role in ((0, "trial"), (1, "waystone")):
            if puzzle_slot_kind(seed, stage, slot) == PUZZLE_PRISM_TOGGLE:
                cell = mission_graph(dungeon_size(stage), seed, stage)[role]
                return seed, role, cell
    raise AssertionError(f"no Prism Toggle seed for stage {stage + 1}")


def reference(seed, stage):
    out = subprocess.run([str(DUMP), str(seed), str(stage)], check=True,
                         capture_output=True, text=True).stdout.split("\n")
    head = list(map(int, out[0].split()))
    return dict(tpl=head[0], mirror=head[1], swap=head[2], strikes=head[3],
                returns=head[4], raised=head[5], flips=head[6:9],
                solution=[int(c) - 1 for c in str(head[9])], rows=out[1:32],
                burrows=[tuple(map(int, l.split())) for l in out[32:] if l])


def switch_pal(ref, n):
    """Red, blue, gold; the seed may trade the first two."""
    return BGPAL_DOOR if n == 2 else (BGPAL_CRACK, BGPAL_CRYSTAL)[n ^ ref["swap"]]


def switches_of(ref, gate):
    return [n for n in range(3) if ref["flips"][n] >> gate & 1]


def cells(ref, chars):
    """{letter: its 2x2 cells' top left tiles, in reading order}."""
    out = {}
    for y in range(4, 26, 2):
        for x in range(3, 27, 2):
            ch = ref["rows"][y][x]
            if ch in chars:
                out.setdefault(ch, []).append((x, y))
    return out


def tile(pb, x, y):
    if y >= 17:
        return pb.memory[addr("_room_world_bottom") + (y - 17)*31 + x]
    if x >= 20:
        return pb.memory[addr("_room_world_extension") + y*11 + x - 20]
    return pb.memory[TM + y*20 + x]


def strike(pb, x, y, changed, hold=True):
    # Aim at the middle of a two-tile face, including beyond both seams.
    for button, tx in (("right", x-2), ("left", x+2)):
        if not all(tile(pb, tx+i, y+j) == FLOOR for i in range(2) for j in range(2)):
            continue
        put16(pb, PL+9, tx*8)
        put16(pb, PL+11, y*8)
        pb.button_press(button)
        pb.tick(4)
        if not hold:
            pb.button_release(button)
        pb.button_press("a")
        pb.tick(4)
        pb.button_release("a")
        pb.button_release(button)
        pb.tick(30)
        if changed():
            return button


def attr(pb, x, y):
    # Live BG attribute plane (VRAM bank 1) at the room's map origin.
    ox = pb.memory[addr("_room_bg_origin_x")]
    oy = pb.memory[addr("_room_bg_origin_y")]
    mx, my = (ox + x) & 31, (oy + y) & 31
    return pb.memory[1, 0x9800 + my * 32 + mx] & 7


def check_barriers(pb, ref, raised, solved=False):
    for ch, posts in cells(ref, "abcde").items():
        gate = ord(ch) - 97
        wired = switches_of(ref, gate)
        want = PILLAR if raised >> gate & 1 and not solved else FLOOR2
        for post, (cx, cy) in enumerate(posts):
            pal = switch_pal(ref, wired[-1] if post else wired[0])
            for x, y in ((cx, cy), (cx+1, cy), (cx, cy+1), (cx+1, cy+1)):
                got = tile(pb, x, y)
                assert got == want, (
                    f"gate {ch} at {x},{y}: tile {got}, want {want} "
                    f"(raised {raised:#07b}, solved {solved})")
                assert attr(pb, x, y) == pal, (
                    f"gate {ch} at {x},{y} lost its colour: palette "
                    f"{attr(pb, x, y)}, want {pal}")


def body_open(pb, x, y):
    """Can the hero stand with the collision box on tiles x..x+1, y?"""
    return all(tile(pb, x + i, y + j) in (FLOOR, FLOOR2, FLOOR3)
               for i in range(2) for j in range(2))


def reach(pb, start):
    """Every 2x2 stand the hero can walk to on the live tiles."""
    seen, stack = {start}, [start]
    while stack:
        x, y = stack.pop()
        for nb in ((x-1, y), (x+1, y), (x, y-1), (x, y+1)):
            if nb not in seen and 1 <= nb[0] <= 28 and 1 <= nb[1] <= 28 \
                    and body_open(pb, *nb):
                seen.add(nb)
                stack.append(nb)
    return seen


FACES = (("right", -2, 0), ("left", 2, 0), ("down", 0, -2), ("up", 0, 2))


def quiet(pb):
    """Mute the burrows and drop the bodies: this test drives the switches."""
    pb.memory[SPAWNER] = 0
    for _i, ep, _x, _y in list(iter_enemies(pb)):
        if _i != pb.memory[INMATE]:
            pb.memory[ep] = pb.memory[ep + 1] = 0


def face_strike(pb, x, y, key, dx, dy):
    put16(pb, PL+9, (x+dx)*8)
    put16(pb, PL+11, (y+dy)*8)
    pb.memory[PL+2] = 14
    pb.button_press(key)
    pb.tick(4)
    pb.button_press("a")
    pb.tick(5)
    pb.button_release("a")
    pb.button_release(key)


def between_passes(pb, act):
    """Run act() at the end of a loop pass: audio_tick comes after all of the
    pass's own work, so nothing half done can write over what it changes."""
    left = [act]
    at = addr("_audio_tick")
    pb.hook_register(at >> 16, at & 0xFFFF, lambda _: left and left.pop()(), None)
    for _ in range(10):
        if not left:
            break
        pb.tick()
    pb.hook_deregister(at >> 16, at & 0xFFFF)
    assert not left, "no loop pass ended in 10 frames"


def settle(pb, frames=80):
    pb.tick(frames)


def check_pulse(pb, ref, struck):
    """From the strike's first frames on: the flipped gates and the switch
    blink bare stone and back, no other gate changes colour."""
    watched = {(kind, n, c): set()
               for kind, chars in (("gate", "abcde"), ("switch", "123"))
               for ch, cs in cells(ref, chars).items()
               for c in cs for n in [ord(ch) - (97 if kind == "gate" else 49)]}
    for _ in range(50):
        pb.tick()
        for key in watched:
            watched[key].add(attr(pb, *key[2]))
    for (kind, n, c), seen in watched.items():
        lit = (ref["flips"][struck] >> n & 1) if kind == "gate" else n == struck
        if lit:
            assert BGPAL_FLOOR in seen and len(seen) == 2, (
                f"{kind} {n} at {c} did not pulse after switch {struck + 1}: {seen}")
        else:
            assert len(seen) == 1 and BGPAL_FLOOR not in seen, (
                f"{kind} {n} at {c} pulsed after switch {struck + 1}: {seen}")
    settle(pb, 40)


def plant_shot(pb, x, y):
    """One of the hero's own shots, a few pixels off switch tile (x, y)."""
    dx = 1 if tile(pb, x - 1, y) in (FLOOR, FLOOR2) else -1
    px, ep = (x * 8 - 12 if dx > 0 else x * 8 + 20), None
    for i in range(31, -1, -1):
        if not pb.memory[EN + i * 28 + 1] & EF_ACTIVE:
            ep = EN + i * 28
            break
    for i in range(1, 28):
        pb.memory[ep + i] = 0
    put16(pb, ep + 3, px)
    put16(pb, ep + 7, y * 8 + 4)
    pb.memory[ep + 10] = 2 * dx & 0xFF
    pb.memory[ep + 14] = 1          # hp: no pierce
    pb.memory[ep + 16] = 60         # life
    pb.memory[ep + 25] = 0x77       # hitbox
    pb.memory[ep + 26] = 1
    pb.memory[ep] = 1               # ENT_PROJECTILE
    pb.memory[ep + 1] = 0x13        # ACTIVE | ALIVE | PLAYER_PROJ


def check_refusal(pb, ref, orb):
    """Switch 1 will not raise a gate under the hero."""
    mask = pb.memory[RAISED]
    gate = next(g for g in range(5) if (ref["flips"][0] & ~mask) >> g & 1)
    gx, gy = cells(ref, "abcde")[chr(97 + gate)][0]
    for stand, want in (((gx, gy), mask), ((1, 1), mask ^ ref["flips"][0])):
        plant_shot(pb, *orb)
        for _ in range(40):
            put16(pb, PL+9, stand[0] * 8)
            put16(pb, PL+11, stand[1] * 8)
            pb.memory[PL+2] = 14
            pb.tick()
        assert pb.memory[RAISED] == want, (
            f"hero at {stand}, gate {gate} at {gx, gy}: gates "
            f"{pb.memory[RAISED]:#07b}, want {want:#07b}")


def play_solution(pb, ref, frames, stage):
    """Strike the reference solution, each switch from a stand the hero can
    walk to on the live tiles. Returns the masks seen."""
    orbs = {int(ch) - 1: c[0] for ch, c in cells(ref, "123").items()}
    goals = set(cells(ref, "G")["G"])
    here, mask, masks = (1, 1), pb.memory[RAISED], []
    for step, n in enumerate(ref["solution"]):
        zone = reach(pb, here)
        assert not zone & goals, (
            f"the seal is open after {step} of {len(ref['solution'])} strikes")
        x, y = orbs[n]
        face = next(((k, dx, dy) for k, dx, dy in FACES
                     if (x+dx, y+dy) in zone), None)
        assert face, f"switch {n + 1} (strike {step + 1}) is out of reach"
        face_strike(pb, x, y, *face)
        for _ in range(30):
            if pb.memory[RAISED] != mask:
                break
            pb.tick()
        mask ^= ref["flips"][n]
        assert pb.memory[RAISED] == mask, (
            f"strike {step + 1} on switch {n + 1}: gates "
            f"{pb.memory[RAISED]:#07b}, want {mask:#07b}")
        pb.tick(2)
        if step == 0:
            save_scaled(pb.screen.image, f"prism-stage{stage + 1}-pulse.png")
        check_pulse(pb, ref, n)
        check_barriers(pb, ref, mask)
        here = (x+face[1], y+face[2])
        masks.append(mask)
        frames.append(pb.screen.image.copy())
        save_scaled(pb.screen.image, f"prism-stage{stage + 1}-strike{step + 1}.png")
    assert reach(pb, here) & goals, "the solved chamber's seal is out of reach"
    return masks


def iter_enemies(pb):
    for i in range(32):
        ep = EN + i * 28
        if pb.memory[ep] != ENT_ENEMY or not (pb.memory[ep + 1] & EF_ACTIVE):
            continue
        x = pb.memory[ep + 3] | ((pb.memory[ep + 4] & 0x7F) << 8)
        if pb.memory[ep + 4] & 0x80:
            x -= 0x8000
        y = pb.memory[ep + 7] | ((pb.memory[ep + 8] & 0x7F) << 8)
        if pb.memory[ep + 8] & 0x80:
            y -= 0x8000
        yield i, ep, x, y


def goal_pocket(rows):
    """Room-tile set of the sealed goal cell (floor + gold, not barriers)."""
    h, w = len(rows), len(rows[0])
    seeds = [(x, y) for y, row in enumerate(rows)
             for x, ch in enumerate(row) if ch == "G"]
    pocket = set(seeds)
    stack = list(seeds)
    while stack:
        x, y = stack.pop()
        for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
            if not (0 <= nx < w and 0 <= ny < h):
                continue
            if (nx, ny) in pocket:
                continue
            if rows[ny][nx] not in ".G":
                continue
            pocket.add((nx, ny))
            stack.append((nx, ny))
    return pocket


def save_scaled(img, name):
    img.save(OUT / name)
    big = img.convert("RGB").resize((640, 576), 0)
    stem, ext = name.rsplit(".", 1)
    big.save(OUT / f"{stem}-4x.{ext}")
    return big


def check_encounters(pb, ref, stage, frames):
    pb.memory[SPAWNER] = 0      # test_prism_burrows.py covers the spawns
    pocket = goal_pocket(ref["rows"])
    assert pocket, "Rust reference has no goal pocket"
    inmate_i = pb.memory[INMATE]
    assert inmate_i != 0xFF, "no Prism Toggle center inmate was placed"
    enemies = list(iter_enemies(pb))
    by_idx = {i: (x, y) for i, _ep, x, y in enemies}
    assert inmate_i in by_idx, f"inmate slot {inmate_i} is not a live enemy"
    ix, iy = by_idx[inmate_i]
    stx, sty = ix >> 3, iy >> 3
    ctx, cty = (ix + 8) >> 3, (iy + 8) >> 3
    assert (ctx, cty) in pocket and (stx, sty) in pocket, (
        f"inmate at tile {(ctx, cty)} is not inside the goal pocket {sorted(pocket)[:8]}...")
    # The stand / center must stay off the gold plate so the hero can still
    # step on a seal cell. Tight tier-2 pockets only have an 8px apron, so
    # a 16px sprite may visually graze a neighboring gold tile.
    goals = {(x, y) for y, row in enumerate(ref["rows"])
             for x, ch in enumerate(row) if ch == "G"}
    assert (stx, sty) not in goals, (
        f"inmate stand {(stx, sty)} is on the seal {goals}")

    ring = []
    inside = []
    for i, _ep, x, y in enemies:
        if i == inmate_i:
            continue
        cx, cy = (x + 8) >> 3, (y + 8) >> 3
        if 3 <= cx < 27 and 4 <= cy < 26:
            inside.append(i)
            continue
        ring.append(i)
    assert inside, "no mobile enemies inside the chamber"
    want = ring_target(stage)
    assert len(ring) >= want, (
        f"stage {stage + 1} ring pack too thin: {len(ring)} < {want} "
        f"(plus inmate, total {len(enemies)})")

    # Containment: the inmate stays in the pocket while the seal is locked.
    for _ in range(180):
        pb.tick()
    enemies = list(iter_enemies(pb))
    by_idx = {i: (x, y) for i, _ep, x, y in enemies}
    assert inmate_i in by_idx, "inmate died or despawned while still locked in"
    ix, iy = by_idx[inmate_i]
    ctx, cty = (ix + 8) >> 3, (iy + 8) >> 3
    assert (ctx, cty) in pocket, (
        f"inmate walked out of the goal pocket to {(ctx, cty)} before the seal opened")
    assert pb.memory[LOCKED] == 1, "chamber unlocked itself during the pen test"

    # Damage-through-walls: park on the outside of a pocket wall, after
    # silencing the ring pack so only the inmate could be the source.
    for i, ep, _x, _y in iter_enemies(pb):
        if i == inmate_i:
            continue
        pb.memory[ep] = 0
        pb.memory[ep + 1] = 0
    wall_side = None
    for (tx, ty) in pocket:
        for nx, ny, px, py in (
            (tx - 1, ty, (tx - 2) * 8, ty * 8 - 8),
            (tx + 1, ty, (tx + 1) * 8, ty * 8 - 8),
            (tx, ty - 1, tx * 8 - 8, (ty - 2) * 8),
            (tx, ty + 1, tx * 8 - 8, (ty + 1) * 8),
        ):
            if not (0 <= nx < 31 and 0 <= ny < 31):
                continue
            if (nx, ny) in pocket:
                continue
            obstacle = tile(pb, nx, ny)
            if obstacle not in (WALL, PILLAR):
                continue
            if not (0 <= px <= 232 and 0 <= py <= 232):
                continue
            wall_side = (px, py, nx, ny)
            break
        if wall_side:
            break
    assert wall_side, "no outside floor next to a pocket wall"
    px, py, wx, wy = wall_side
    put16(pb, PL + 9, px)
    put16(pb, PL + 11, py)
    pb.memory[PL + 15] = 0  # iframes
    if pb.memory[PL + 2] < 8:
        pb.memory[PL + 2] = 12
    hp = pb.memory[PL + 2]
    for _ in range(90):
        pb.tick()
        # Keep the hero parked; movement would wander into a door or gate.
        put16(pb, PL + 9, px)
        put16(pb, PL + 11, py)
        pb.memory[PL + 15] = 0
    assert pb.memory[PL + 2] == hp, (
        f"inmate damaged the hero through wall/pillar at {(wx, wy)} "
        f"({hp} -> {pb.memory[PL + 2]})")
    frames.append(pb.screen.image.copy())
    save_scaled(pb.screen.image, f"prism-stage{stage + 1}-inmate.png")
    return dict(ring=len(ring), inmate=(ctx, cty), pocket=len(pocket))


def run_stage(stage, frames, refused):
    seed, role, cell = find_case(stage)
    report = {}

    def probe(pb, _tiles):
        for _ in range(60):
            pb.tick()
        assert pb.memory[KIND] == PUZZLE_PRISM_TOGGLE, (
            f"stage {stage + 1} {role} is kind {pb.memory[KIND]}")
        assert pb.memory[LOCKED] == 1
        rseed = room_seed(seed, pb.memory[RS], pb.memory[RS + 1])
        r = reference(rseed, stage)
        for y in range(1, 30):
            for x in range(1, 30):
                ch = r["rows"][y][x]
                t = tile(pb, x, y)
                want = {"#": {WALL}, "G": {FLOOR}}.get(
                    ch, {CRYSTAL} if ch in "123" else {FLOOR})
                if ch in "abcde":
                    want = {PILLAR, FLOOR2}
                elif (x, y) in r["burrows"]:
                    want = {FLOOR, SPAWN_LIVE}
                assert t in want, f"ROM {t} at {x},{y} != Rust {ch!r}"
        # Class storage is shared with Sun Lattice, and holds the template's
        # letters while the room is built: every byte must be a class now.
        for i in range(11 * 12):
            ch = r["rows"][4 + i // 12 * 2][3 + i % 12 * 2]
            want = (KIND_GATE | (ord(ch) - 97) << 2 if ch in "abcde" else
                    KIND_ORB | int(ch) - 1 << 2 if ch in "123" else
                    KIND_GOAL if ch == "G" else 0)
            got = pb.memory[CLASS + i]
            assert (got & 0x1F) == want and bool(got) == bool(want), (
                f"prism_class[{i}] is {got:#04x} for {ch!r}")
        raised = pb.memory[RAISED]
        assert raised == r["raised"], "start gates differ from Rust"
        assert [pb.memory[FLIPS + i] for i in range(3)] == r["flips"], "wiring differs"
        check_barriers(pb, r, raised)
        orbs = {int(ch) - 1: c[0] for ch, c in cells(r, "123").items()}
        goal = next((x, y) for y, row in enumerate(r["rows"])
                    for x, ch in enumerate(row) if ch == "G")
        for n, (ox, oy) in orbs.items():
            assert attr(pb, ox, oy) == switch_pal(r, n), f"switch {n + 1}'s colour"
        frames.append(pb.screen.image.copy())
        save_scaled(pb.screen.image, f"prism-stage{stage + 1}-arrival.png")
        enc = check_encounters(pb, r, stage, frames)
        # Melee strike flips switch 1's gates and the orb survives.
        ox, oy = orbs[0]
        assert ox in (3, 25), "switch 1 is not in the border"
        flipped = raised ^ r["flips"][0]
        side = strike(pb, ox, oy,
                          lambda: pb.memory[RAISED] != raised)
        assert side, f"melee strike at orb {ox},{oy} did not flip"
        settle(pb)
        assert tile(pb, ox, oy) == CRYSTAL, "orb shattered"
        assert pb.memory[RAISED] == flipped
        check_barriers(pb, r, flipped)
        frames.append(pb.screen.image.copy())
        save_scaled(pb.screen.image, f"prism-stage{stage + 1}-flipped.png")
        clock = addr("_prism_seconds")
        # #2071: the clock a strike starts, in seconds, on Normal: Stage 1
        # gets the most slack (prism_toggle.h; the Rust mirror sizes them).
        # The strike and settle above take about two seconds of it.
        want = 24 if stage == 0 else 20 if stage < 3 else 22
        assert want - 2 <= pb.memory[clock] <= want, (
            f"stage {stage + 1} clock {pb.memory[clock]} s, want {want}")
        assert pb.memory[0, 0x9C0F] == 9 + pb.memory[clock] % 10, "clock hidden"
        for _ in range(3000):
            if not pb.memory[clock]:
                break
            pb.tick()
        pb.tick(35)
        assert not pb.memory[clock] and pb.memory[LOCKED] and pb.memory[RAISED] == raised
        assert pb.memory[PL+9] == (8 if ox == 3 else 216)
        check_barriers(pb, r, raised)
        assert strike(pb, ox, oy, lambda: pb.memory[RAISED] != raised)
        # Wolfkin's standing attack is the parented blade (a spin), not a
        # travelling stab; it must strike the orb too, exactly once per
        # swing: the 21-frame spin outlasts the old orb cooldown.
        side = strike(pb, ox, oy,
                          lambda: pb.memory[RAISED] == raised,
                          hold=False)
        assert side, f"standing strike at orb {ox},{oy} did not flip back"
        settle(pb)
        assert tile(pb, ox, oy) == CRYSTAL, "orb shattered"
        check_barriers(pb, r, raised)
        # Every open face of every switch, with actual directed strikes.
        quiet(pb)
        for n, (x, y) in orbs.items():
            for key, dx, dy in FACES:
                if not all(r["rows"][y+dy+j][x+dx+i] == "."
                           for i in range(2) for j in range(2)):
                    continue
                before = pb.memory[RAISED]
                face_strike(pb, x, y, key, dx, dy)
                pb.tick(38)
                assert pb.memory[RAISED] == before ^ r["flips"][n], (
                    stage, x, y, key)
        # Let the clock set the chamber back, then play it as designed.
        for _ in range(3000):
            if not pb.memory[clock]:
                break
            pb.tick()
        settle(pb)
        assert pb.memory[RAISED] == raised
        if r["flips"][0] & ~raised:
            check_refusal(pb, r, orbs[0])
            for _ in range(3000):
                if not pb.memory[clock]:
                    break
                pb.tick()
            settle(pb)
            refused.append(stage)
        play_solution(pb, r, frames, stage)
        # The seal: feet on the gold plate. The inmate must not block this.
        # Put there between two passes, with the shots in flight gone: a hit
        # under way when the hero is moved writes the knocked-back place over
        # the new one, and they never stand on the seal at all.
        gx, gy = goal

        def step_on():
            for i in range(32):
                ep = EN + i * 28
                if pb.memory[ep] == 1:           # ENT_PROJECTILE
                    pb.memory[ep] = pb.memory[ep + 1] = 0
            put16(pb, PL + 9, gx * 8 - 8 + 8)
            put16(pb, PL + 11, gy * 8 - 12 + 8)
        between_passes(pb, step_on)
        for _ in range(30):
            pb.tick()
            if pb.memory[LOCKED] == 0:
                break
        assert not pb.memory[clock]
        assert pb.memory[LOCKED] == 0, "seal did not open the room"
        bit = 1 if role == "trial" else 0x80
        assert pb.memory[RS + 27] & bit, "solve did not persist its slot bit"
        for _ in range(60):
            pb.tick()
        check_barriers(pb, r, pb.memory[RAISED], solved=True)
        frames.append(pb.screen.image.copy())
        save_scaled(pb.screen.image, f"prism-stage{stage + 1}-solved.png")
        report.update(seed=seed, role=role, tpl=r["tpl"],
                      sequence="-".join(str(n + 1) for n in r["solution"]),
                      ring=enc["ring"], inmate=enc["inmate"])

    generated_room(stage, seed, local_room=cell, probe=probe)
    print(f"  stage {stage + 1} {role} cell {cell}: template {report['tpl']}, "
          f"sequence {report['sequence']}, ring {report['ring']}, "
          f"inmate {report['inmate']}, ROM == Rust, flips + pulse + seal OK")


def main():
    # Always let cargo decide (fast when fresh); an existence check reused
    # a binary built from another branch (#475).
    subprocess.run(["cargo", "build", "--release", "-q", "-p",
                    "quintra-procgen", "--bin", "prism-dump"],
                   cwd=ROOT, check=True)
    OUT.mkdir(parents=True, exist_ok=True)
    frames = []
    scaled = []
    refused = []
    for stage in (0, 1, 3, 6):
        before = len(frames)
        run_stage(stage, frames, refused)
        scaled.extend(f.convert("RGB").resize((640, 576), 0)
                      for f in frames[before:])
    assert len(refused) >= 2, f"refused strikes checked on stages {refused} only"
    frames[0].save(OUT / "prism-toggle.gif", save_all=True,
                   append_images=frames[1:], duration=900, loop=0)
    scaled[0].save(OUT / "prism-toggle-4x.gif", save_all=True,
                   append_images=scaled[1:], duration=900, loop=0)
    print("[prism] PASS chamber and wiring parity, colour clarity, melee flip, "
          "pulse on the flipped gates only, the band's sequence played out, "
          "unbreakable orb, seal unlock + persistence, ring pack + "
          "contained center inmate, Stages 1/2/4/7")


if __name__ == "__main__":
    main()
