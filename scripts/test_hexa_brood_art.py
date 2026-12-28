#!/usr/bin/env python3
"""#1300: Hexa Dragmar's broods wear their own hatchling art.

- Each limb's brood shows its own idle tile (game/hexa_brood_art.c), and the
  VRAM behind every brood slot holds the generated art.
- A hit shows the hurt tile while the hit flash runs, then the idle again.
- Through a fight with shots, spells and oaths, for every hero, nothing but a
  live brood of the slot's limb draws a brood slot, and the ten slots still
  hold the art at the end (nothing else uploads over them).
- Leaving the sanctum reloads the enemy atlas over the brood slots.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_hexa_dragmar as H  # noqa: E402
from pyboy import PyBoy  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SRC = (ROOT / "src/game/hexa_brood_art.c").read_text()
GEN = (ROOT / "src/render/hexa_brood_art_gen.h").read_text()
CURSOR = H.addr("_class_select_cursor")
TICKS = H.addr("_loop_frame_counter")
LOOKS = 5
FIGHT = 1500     # frames per hero for the exclusivity sweep


def table(name):
    body = re.search(rf"\b{name}\[HEXA_BROOD_LOOKS\] = \{{([^}}]*)\}}", SRC).group(1)
    return [int(v, 0) for v in body.split(",")]


IDLE = table("hexa_brood_tile_idle")
HURT = table("hexa_brood_tile_hurt")
ART = [[int(v, 16) for v in re.findall(r"0x([0-9A-F]{2})", row)]
       for row in re.findall(r"\{ (0x[^}]*) \}", GEN)]
assert len(ART) == 2 * LOOKS and all(len(t) == 16 for t in ART), "hexa_brood_art_gen.h shape"
SLOTS = set(IDLE) | set(HURT)
assert len(SLOTS) == 2 * LOOKS, "every brood tile has its own slot"


def _brood_eids():
    hexa = (ROOT / "src/game/hexa_heads.c").read_text()
    names = re.search(r"const u8 hexa_brood_eid\[5\] = \{([^}]*)\}", hexa).group(1).split(",")
    ids = (ROOT / "src/generated/enemies.h").read_text()
    return [int(re.search(rf"#define {n.strip()}\s+(\d+)", ids).group(1)) for n in names]


EIDS = _brood_eids()      # const in a banked section: read the source, not WRAM
HURT_FRAMES = int(re.search(r"#define HEXA_BROOD_HURT_FRAMES (\d+)",
                            (ROOT / "src/game/hexa_brood_art.h").read_text()).group(1))


def vram_tile(pb, t):
    return [pb.memory[0, 0x8000 + t * 16 + i] for i in range(16)]


def boot(cls):
    pb = PyBoy(str(H.ROM), window="null", cgb=True)
    pb.tick(240)
    H.press(pb, "start")
    pb.tick(20)
    pb.memory[CURSOR] = cls
    H.press(pb, "a")
    for _ in range(180):
        pb.tick()
        if pb.memory[H.SCREEN] == H.SCREEN_ROOM:
            pb.tick(20)
            H.offer_victory(pb, reaper=True, companion=True)
            H.skip_to_results(pb)
            H.enter_sanctum(pb)
            return H.as_run(pb)
    raise AssertionError("boot did not reach a room")


def broods(pb):
    """[(entity base, limb)] for every live brood."""
    eids = EIDS
    out = []
    for k in range(H.CAP):
        s = pb.memory[H.BROOD_SLOT + k]
        if s == 0xFF:
            continue
        b = H.EN + s * H.ENTITY
        if pb.memory[b] != 2 or not pb.memory[b + 1] & 1:
            continue
        eid = pb.memory[b + 17]
        if eid in eids:
            out.append((b, eids.index(eid)))
    return out


def check_vram(pb, label, limbs=range(LOOKS)):
    for limb in limbs:
        for pose, slot in ((0, IDLE[limb]), (1, HURT[limb])):
            got = vram_tile(pb, slot)
            want = ART[limb * 2 + pose]
            assert got == want, (f"{label}: limb {limb} {'hurt' if pose else 'idle'} "
                                 f"slot {slot} holds {got}, not the art {want}")


def test_looks_and_hurt():
    pb = boot(0)
    try:
        seen, hurt_seen, blink_idle = set(), set(), set()
        last_hp = {}
        raised = {}                               # body: the frame its health was raised
        hit_at = {}
        shown_at = {}
        for f in range(16000):
            H.hold_safe(pb)
            for b, limb in broods(pb):
                if limb not in seen:
                    seen.add(limb)
                    pb.memory[b + 14] = 60        # tough enough to be hit and live
                    last_hp[b] = 60               # a hit this frame is a drop from it
                    raised[b] = f
                # The game looks at its health every fourth tick. A hit before it
                # has seen the 60 is no loss to it, and so no hurt face.
                if f % 60 == 0 and f - raised.get(b, -99) > 20:
                    x = pb.memory[b + 3] | pb.memory[b + 4] << 8
                    y = pb.memory[b + 7] | pb.memory[b + 8] << 8
                    # nick it until its hurt face is seen, then clear it so
                    # the cap frees a slot for the next limb's brood
                    H.plant_shot(pb, x, y, dmg=255 if limb in hurt_seen else 1)
            pb.tick()
            oam = H.oam_sprites(pb)
            live = broods(pb)
            for gone in set(last_hp) - {b for b, _ in live}:   # a reused body starts fresh
                last_hp.pop(gone, None); hit_at.pop(gone, None); shown_at.pop(gone, None)
            for b, limb in live:
                tile, hp = pb.memory[b + 12], pb.memory[b + 14]
                assert tile in (IDLE[limb], HURT[limb]), (
                    f"limb {limb} brood shows tile {tile}, not its art {IDLE[limb]}/{HURT[limb]}")
                if b in last_hp and hp < last_hp[b] and f - raised.get(b, -99) > 20:
                    hit_at[b] = f
                last_hp[b] = hp
                since = f - hit_at.get(b, -999)
                # The face counts boss ticks, and a tick can trail the hit or
                # skip frames under load (measured: starts 1-2 frames late,
                # 16 ticks = 18 frames), and a hatchling's face is looked at every
                # fourth tick (#1818), so: it must appear within 10 frames
                # of a hit, and be gone by twice its tick count.
                if since <= 10 and tile == HURT[limb]:
                    shown_at.setdefault(b, {})[hit_at[b]] = f
                    if any(o[2] == HURT[limb] and not (o[3] >> 3) & 1 for o in oam):
                        hurt_seen.add(limb)
                if since == 11 and b in hit_at:
                    assert hit_at[b] in shown_at.get(b, {}), (
                        f"limb {limb}: no hurt face within 10 frames of the hit at frame {hit_at[b]}")
                if since > 2 * HURT_FRAMES:
                    assert tile == IDLE[limb], f"limb {limb}: {since} frames after a hit, tile {tile} not idle"
                    if pb.memory[b + 24]:
                        blink_idle.add(limb)     # its own blink, no hit: stays idle
            if len(hurt_seen) == LOOKS and f > 3000:
                break
        assert seen == set(range(LOOKS)), f"only limbs {sorted(seen)} summoned in {f + 1} frames"
        assert hurt_seen == set(range(LOOKS)), f"hurt face drawn only for limbs {sorted(hurt_seen)}"
        check_vram(pb, "fight")
        print(f"[hexa-brood-art] PASS every limb's brood wears its own art; a hit shows its hurt face for "
              f"{HURT_FRAMES} frames, then idle (limbs that blinked unhurt and stayed idle: {sorted(blink_idle)}; "
              f"slots idle {IDLE} hurt {HURT})")
    finally:
        pb.stop(save=False)


def test_slots_exclusive():
    for cls in range(5):
        pb = boot(cls)
        summoned = set()
        last, allowed, clock, ticked = {}, {}, None, True
        try:
            for f in range(FIGHT):
                H.hold_safe(pb)
                if f % 16 == 0: pb.button_press("a")
                if f % 16 == 4: pb.button_release("a")
                if f % 300 == 150: pb.button_press("b")
                if f % 300 == 154: pb.button_release("b")
                if f % 500 == 250:
                    pb.button_press("a"); pb.button_press("b")
                if f % 500 == 256:
                    pb.button_release("a"); pb.button_release("b")
                for b, limb in broods(pb):
                    if f % 40 == limb:
                        x = pb.memory[b + 3] | pb.memory[b + 4] << 8
                        y = pb.memory[b + 7] | pb.memory[b + 8] << 8
                        H.plant_shot(pb, x, y, dmg=1)
                pb.tick()
                live = broods(pb)
                summoned |= {limb for _, limb in live}
                now = {}
                for _, limb in live:
                    now[limb] = now.get(limb, 0) + 1
                # OAM is the shadow copied at the next VBlank: a brood that
                # died this frame still shows for one, so allow last frame's
                # too. Only a finished game tick can redraw the shadow, so a
                # frame with no tick (the arena drops about one in four) keeps
                # the allowance, and so does the one after it: the long tick's
                # own shadow is copied at the VBlank behind it (#1914). A sprite
                # left behind outlives that.
                before, ticked = ticked, pb.memory[TICKS] != clock
                clock = pb.memory[TICKS]
                base = last if ticked and before else allowed
                allowed = {k: max(now.get(k, 0), base.get(k, 0))
                           for k in set(now) | set(base)}
                mine, last = allowed, now
                users = {}
                for (y, x, t, p) in H.oam_sprites(pb):
                    if not (0 < y < 160 and 0 < x < 168) or (p >> 3) & 1 or t not in SLOTS:
                        continue
                    limb = IDLE.index(t) if t in IDLE else HURT.index(t)
                    users[limb] = users.get(limb, 0) + 1
                for limb, n in users.items():
                    assert n <= mine.get(limb, 0), (
                        f"hero {cls} frame {f}: {n} sprites draw limb {limb}'s brood tiles "
                        f"with {mine.get(limb, 0)} of its broods alive")
                if pb.memory[H.SCREEN] != H.SCREEN_ROOM:
                    break
            check_vram(pb, f"hero {cls}", summoned)
        finally:
            pb.stop(save=False)
    print(f"[hexa-brood-art] PASS no other sprite draws a brood slot, five heroes x {FIGHT} frames; "
          "the art survives the fight")


def test_atlas_restored():
    """Leaving the sanctum restores the slots: each is one enemy's tile that
    tiles_load_all_enemy_sprites writes, which room_enter calls on every
    room entry before hexa_sanctum_enter."""
    tiles_h = (ROOT / "src/render/tiles.h").read_text()
    tiles_c = (ROOT / "src/render/tiles.c").read_text()
    loader = re.search(r"void tiles_load_all_enemy_sprites\(void\) BANKED \{(.*?)\n\}",
                       tiles_c, re.S).group(1)
    loaded = set()
    for name in re.findall(r"set_sprite_data\((SPR_ENEMY_\w+),\s*1,", loader):
        m = re.search(rf"#define {name}\s+(\d+)", tiles_h)
        if m:
            loaded.add(int(m.group(1)))
    missing = sorted(SLOTS - loaded)
    assert not missing, f"brood slots {missing} are not reloaded by tiles_load_all_enemy_sprites"
    room = (ROOT / "src/game/room.c").read_text()
    reload_at = room.index("tiles_load_all_enemy_sprites();")
    assert reload_at < room.index("hexa_sanctum_enter();"), "the atlas reload must precede the sanctum"
    print("[hexa-brood-art] PASS every brood slot is an enemy tile room_enter reloads")


if __name__ == "__main__":
    test_atlas_restored()
    test_looks_and_hurt()
    test_slots_exclusive()
