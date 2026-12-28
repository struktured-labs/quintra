#!/usr/bin/env python3
"""#1738: a hit that costs a Colossus HP is unmistakable on its own body.

Carmelo, Boss Rush, beta129: "It's just not obvious enough when you're doing
damage to these bosses ... I have to look at the health meter to tell half
the time."

On all ten bosses, a real hero shot goes through the live shot pipeline and:

  1. the body flashes white: two frames on, two off, twice (boss_flash.c),
     in the palettes that body is drawn with, and it shows on the screen;
  2. the impact plays (sfx_play_boss_hit) and a gold burst flies off the blow;
  3. the real colours are back within ten frames and equal the shadows, and
     the shadows never held the white (#1720);
  4. a shot that costs nothing (the boss shut, or a hit cut to 0) starts no
     flash and no impact.

Then, once each: the Pack opened on a white frame, and closed, shows the real
colours; the hero's fall mid-flash does too; and rapid
fire still shows the body's own colours between whites. And no palette byte of the flash is written in STAT
mode 3, where a real CGB would drop it (#1713).

QUINTRA_FLASH_SHOTS=dir saves before/white pictures of every boss.
usage: PYTHONPATH=scripts/quintra_sitecustomize \\
       uv run --with pyboy --with pillow python scripts/test_boss_hit_flash.py
"""
import os
from pathlib import Path

import quintra_harkstone as qh
import test_hexa_dragmar as th
import test_kiln_king as kiln
from test_boss_identity import EN, PL, addr, enter_boss, put16

FLASH, TRACK = addr("_boss_flash_t"), addr("_room_sweep_boss_i")
BG_SH, OBJ_SH = addr("_palette_bg_shadow"), addr("_palette_obj_shadow")
BLOOM = addr("_br_bloom")
KILN_MODE, KILN_T, KILN_DOOR = addr("_kiln_mode"), addr("_kiln_t"), addr("_kiln_door")
PASSES = addr("_loop_frame_counter")
CAMX, CAMY = addr("_room_camera_x"), addr("_room_camera_y")
SCREEN, DEATH = addr("_loop_current_screen"), addr("_death_timer")
KM_BACKDRAFT = 2
WHITE, FRAMES = 0x7FFF, 8
IMPACT_TILE = 33
SHOTS = os.environ.get("QUINTRA_FLASH_SHOTS")
# name, stage, the BG palettes the body is drawn with ("" for sprites alone)
BOSSES = (("Harkstone", 0, (5, 6)), ("Briar Crown", 1, (6,)), ("Kiln King", 2, (5, 6)),
          ("Rimeweaver", 3, (5, 6)), ("Bogheart", 4, (5, 6)), ("Duskharrow", 5, ()),
          ("Sun Golem", 6, (5, 6)), ("Blood Hydra", 7, (5, 6)), ("The Unnamer", 8, ()),
          ("Hexa Dragmar", 9, (6,)))


def hw(pb, obj, slot):
    """Colours 1..3 of a palette, as the hardware holds them."""
    index, data = (0xFF6A, 0xFF6B) if obj else (0xFF68, 0xFF69)
    out = []
    for i in range(2, 8, 2):
        pb.memory[index] = slot * 8 + i
        lo = pb.memory[data]
        pb.memory[index] = slot * 8 + i + 1
        out.append(lo | pb.memory[data] << 8)
    return out


def shadow(pb, obj, slot):
    a = (OBJ_SH if obj else BG_SH) + slot * 8
    return [pb.memory[a + i] | pb.memory[a + i + 1] << 8 for i in (2, 4, 6)]


class Fight:
    def __init__(self, stage):
        self.stage = stage
        if stage == 9:
            self.pb = th.qualified_sanctum()
            self.boss = EN + self.pb.memory[addr("_hexa_core_entity")] * 28
        else:
            self.pb, self.boss = enter_boss(stage, keep_open=True)
        self.seen = {"hit": 0, "armour": 0}
        for name, key in (("_sfx_play_boss_hit", "hit"), ("_sfx_play_armour", "armour")):
            a = addr(name)
            self.pb.hook_register(a >> 16, a & 0xFFFF, self.bump, key)
        if stage == 2:                      # the pack fuses into the King
            kiln.fuse(self.pb, self.boss, (16, 112))
        self.obj = self.pb.memory[self.boss + 13] & 7

    def bump(self, key):
        self.seen[key] += 1

    def hp(self):
        return self.pb.memory[self.boss + 14]

    def tick(self, n=1, open_=True, safe=True):
        m = self.pb.memory
        for _ in range(n):
            if safe:
                m[PL + 15] = 255
                m[PL + 2] = max(m[PL + 2], 8)
            if open_:
                if self.stage in (0, 3, 4):
                    qh.hold_open(self.pb, self.stage)
                elif self.stage == 7:
                    for k in range(3):
                        h = qh.HYDRA_HEADS + k * 4
                        if m[h + 2] != qh.HH_DEAD:
                            m[h + 2], m[h + 3] = qh.HH_AIM, qh.HYDRA_TELL
                elif self.stage == 1:
                    m[BLOOM] = 60
                elif self.stage == 2:
                    m[KILN_MODE], m[KILN_T], m[KILN_DOOR] = KM_BACKDRAFT, 4, 1
                elif self.stage == 9:
                    m[th.PHASE], m[th.HEART] = 2, 1
                    put16(self.pb, PL + 9, 128)     # the heart in view
                    put16(self.pb, PL + 11, 170)
            self.pb.tick()

    def plant(self, x, y, damage=2):
        m = self.pb.memory
        for slot in range(31, 7, -1):
            e = EN + slot * 28
            if m[e] == 0 and not m[e + 1]:
                break
        else:
            return None
        for k in range(28):
            m[e + k] = 0
        put16(self.pb, e + 3, x)
        put16(self.pb, e + 7, y)
        m[e + 11] = 0xFF                    # vy -1: a shot from the front
        m[e + 14], m[e + 16] = 1, 6
        m[e + 25], m[e + 26] = 0x66, damage
        m[e + 1], m[e] = 0x17, 1            # active, alive, on screen, hero's
        return e

    def strike(self, open_=True, tries=40):
        """Hero shots over the view until one costs HP; the frame it does."""
        cx, cy = self.pb.memory[CAMX], self.pb.memory[CAMY]
        spots = [(cx + x, cy + y) for y in range(20, 124, 12) for x in range(12, 152, 12)]
        if self.stage == 9:
            spots = [(self.pb.memory[self.boss + 3] + 4, self.pb.memory[self.boss + 7] + 4)]
        k = 0
        for _ in range(tries):
            hp = self.hp()
            for _ in range(8):
                self.plant(*spots[(k * 7) % len(spots)])
                k += 1
            for _ in range(4):
                self.tick(1, open_)
                if self.hp() < hp:
                    return True
                hp = self.hp()
        return False

    def clear_shots(self):
        m = self.pb.memory
        for i in range(32):
            e = EN + i * 28
            if m[e] == 1:
                m[e] = m[e + 1] = 0

    def quiet(self):
        self.clear_shots()
        for _ in range(40):
            self.tick(1)
            self.clear_shots()
            if not self.pb.memory[FLASH]:
                break
        self.tick(4)

    def picture(self):
        return self.pb.screen.image.convert("RGB").crop((0, 0, 160, 128))


def whites(img):
    return sum(n for n, c in img.getcolors(160 * 128) if min(c) >= 246)


def one_boss(name, stage, slots):
    f = Fight(stage)
    m = f.pb.memory
    try:
        f.quiet()
        before = f.picture()
        base = whites(before)
        f.seen.update(hit=0, armour=0)
        assert f.strike(), f"{name}: no planted shot cost HP"
        f.clear_shots()

        def burst():
            return sum(m[EN + i * 28] == 4 and m[EN + i * 28 + 12] == IMPACT_TILE
                       and m[EN + i * 28 + 13] & 7 == 5 for i in range(32))
        # PyBoy's frame can end inside fx_spawn, its slot taken and its tile
        # not yet written: the next frame's look counts too (below).
        sparks = burst()
        lit, best, shadows_ok = [], 0, True
        obj = f.obj
        for n in range(14):
            bg = [hw(f.pb, 0, s) == [WHITE] * 3 for s in slots]
            ob = hw(f.pb, 1, obj) == [WHITE] * 3
            lit.append(all(bg) and ob)
            shadows_ok &= all(shadow(f.pb, 0, s) != [WHITE] * 3 for s in slots)
            shadows_ok &= shadow(f.pb, 1, obj) != [WHITE] * 3
            img = f.picture()
            if whites(img) > best:
                best, white_img = whites(img), img
            f.tick(1)
            if n == 0:
                sparks = sparks or burst()
            f.clear_shots()
        runs = "".join("W" if v else "." for v in lit)
        assert f.seen["hit"] >= 1, f"{name}: no impact sound"
        assert sparks >= 1, f"{name}: no gold burst"
        assert lit.count(True) >= 4 and runs.count(".W") >= 1, f"{name}: flash {runs}"
        assert "WWWWW" not in runs, f"{name}: the flash held: {runs}"
        assert best >= base + 60, f"{name}: {base} -> {best} white pixels"
        assert shadows_ok, f"{name}: the white reached the palette shadows"
        assert not m[FLASH], f"{name}: the flash never ended"
        for s in slots:
            assert hw(f.pb, 0, s) != [WHITE] * 3, f"{name}: BG {s} stuck white"
        assert hw(f.pb, 1, obj) == shadow(f.pb, 1, obj), f"{name}: OBJ {obj} not restored"
        if SHOTS:
            Path(SHOTS).mkdir(parents=True, exist_ok=True)
            from PIL import Image
            both = Image.new("RGB", (326, 128), (90, 0, 90))
            both.paste(before, (0, 0))
            both.paste(white_img, (166, 0))
            both.save(Path(SHOTS) / f"{stage}-{name.replace(' ', '')}.png")
        print(f"PASS {name:13s} {runs}  white px {base} -> {best}  sparks {sparks}")
    finally:
        f.pb.stop(save=False)


def shut():
    """Harkstone shut: no flash, no impact, however many shots land on it."""
    f = Fight(0)
    try:
        f.tick(30, open_=False)
        for _ in range(12):
            f.pb.memory[qh.HK_WINDOW] = 0
            hp = f.hp()
            f.seen.update(hit=0, armour=0)
            f.strike(open_=False, tries=1)
            if f.hp() == hp and f.seen["armour"]:
                assert not f.pb.memory[FLASH], "an armoured shot flashed the stone"
                assert not f.seen["hit"], "an armoured shot played the impact"
                print("PASS shut stone: ricochet, no flash")
                return
        raise AssertionError("no shot ever met the shut stone")
    finally:
        f.pb.stop(save=False)


def flash_now(f):
    """Leave the boss on its first white frame."""
    f.quiet()
    f.pb.memory[f.boss + 14] -= 1           # any HP lost: the frame poll sees it
    for _ in range(4):
        f.tick(1)
        if hw(f.pb, 0, 5) == [WHITE] * 3:
            return
    raise AssertionError("an HP drop did not flash the body")


def interrupted():
    f = Fight(6)                            # the Sun Golem: BG 5, 6 and OBJ
    m = f.pb.memory
    try:
        real = None
        for button in ("start", "select"):
            f.quiet()
            real = [shadow(f.pb, 0, s)[1] for s in (5, 6)]
            flash_now(f)
            f.pb.button(button, 3)
            left = False
            for _ in range(60):
                f.pb.tick()
                if m[SCREEN] != 5:
                    left = True
                    assert hw(f.pb, 0, 5) != [WHITE] * 3, f"{button}: a menu opened on white"
            assert left, f"{button} did not leave the room"
            assert not m[FLASH], f"{button}: the flash outlived the room"
            f.pb.button("start" if button == "start" else "select", 3)
            for _ in range(120):
                f.pb.tick()
            assert m[SCREEN] == 5, f"{button}: never came back"
            f.tick(12)
            assert [hw(f.pb, 0, s)[1] for s in (5, 6)] == real, f"{button}: colours after the menu"
            print(f"PASS {button}: the menu and the room after it keep the real colours")
        flash_now(f)
        for _ in range(4):
            m[PL + 15] = 0
            m[PL + 2] = 0
            f.pb.tick()
        assert m[DEATH] or m[SCREEN] != 5, "the hero did not fall"
        assert hw(f.pb, 0, 5) != [WHITE] * 3 and not m[FLASH], "the fall froze the flash"
        print("PASS the hero's fall ends the flash")
    finally:
        f.pb.stop(save=False)


def real_cgb():
    """Count the flash's palette bytes a CGB would drop: written in STAT
    mode 3. PyBoy keeps them, so the hardware colours above cannot show it."""
    f = Fight(3)
    m = f.pb.memory
    # Every `ldh (c), a` of boss_flash.c's burst: E2, after the wait on STAT.
    bank, end = addr("_boss_flash_start") >> 16, addr("_boss_flash_start") & 0xFFFF
    code = [m[bank, a] for a in range(end - 0x280, end)]
    at = [end - 0x280 + i for i in range(len(code) - 1) if code[i:i + 2] == [0x2A, 0xE2]]
    assert len(at) == 3, f"the burst's three writes were not found: {at}"
    seen = {"ok": 0, "lost": 0}

    def write(_):
        seen["lost" if m[0xFF41] & 3 == 3 and m[0xFF40] & 0x80 else "ok"] += 1
    for a in at:
        f.pb.hook_register(bank, a + 1, write, None)
    try:
        for _ in range(12):
            f.quiet()
            m[f.boss + 14] -= 1
            f.tick(14)
        assert seen["ok"] >= 12 * 4 * 12, f"too few writes seen: {seen}"
        assert not seen["lost"], f"a CGB would drop {seen['lost']} palette bytes: {seen}"
        print(f"PASS real CGB: {seen['ok']} palette bytes, none in mode 3")
    finally:
        f.pb.stop(save=False)


def rapid():
    """One HP lost every other pass: pulses, neither held white nor a strobe."""
    f = Fight(3)
    try:
        f.quiet()
        out = []
        for n in range(60):
            if n % 2 == 0 and f.hp() > 4:
                f.pb.memory[f.boss + 14] -= 1
            # A loop pass, not a frame: the flash counts passes, and one that
            # takes two frames (Rimeweaver's curtains) is not a lost pulse.
            # test_arena_frame_time and test_perf_survey hold the speed.
            last = f.pb.memory[PASSES]
            for _ in range(6):
                f.tick(1)
                if f.pb.memory[PASSES] != last:
                    break
            out.append(hw(f.pb, 0, 5) == [WHITE] * 3)
        runs = "".join("W" if v else "." for v in out)
        pulses = runs.count(".W") + (runs[0] == "W")
        assert "WWWW" not in runs, f"rapid fire held the body white: {runs}"
        assert "." * 12 not in runs, f"rapid fire hid the hits: {runs}"
        assert 5 <= pulses <= 8, f"{pulses} whites a second: {runs}"
        print("PASS rapid fire", runs)
    finally:
        f.pb.stop(save=False)


def main():
    only = os.environ.get("QUINTRA_FLASH_BOSS")
    for boss in BOSSES:
        if not only or str(boss[1]) in only.split(","):
            one_boss(*boss)
    if not only:
        shut()
        interrupted()
        real_cgb()
        rapid()
    print("PASS test_boss_hit_flash")


if __name__ == "__main__":
    main()
