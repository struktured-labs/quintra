#!/usr/bin/env python3
"""The helper hero looks like a hero of today, and never like you (#1927).

The Road Echo a run can dig up wore a hooded stranger, and the Hero Clones face
of the random pickup showed a quarter of it. On the cartridge, for each of the
six heroes in play:

  * the run's seed picks a helper among the others, every one of them over the
    seeds, and never the hero in play;
  * the helper's tiles are that hero's own front view, as the room draws it when
    that hero is played, standing and in both steps;
  * it stays the same helper all run, also when Solmar swaps his attack;
  * walking, it steps, in the colour nearest that hero's;
  * the Hero Clones face, on the reel and over the head, is the small icon of
    the hero in play, in their colours.

Saves tmp/hero-helpers.png: a row for each hero in play, then their helpers.
  uv run --with pyboy --with pillow python scripts/test_hero_helper.py
"""
import sys
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gen_map_hero_icons as icons  # noqa: E402
from test_enemy_shot_shapes import Caller  # noqa: E402
from test_hero_claim_pose import HEROES, OBJ_PAL, PL_SOLMAR, PROFILE, grid, tiles  # noqa: E402
from test_will_max import PLAYER, addr, boot  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
EN, SIZE = addr("_entities"), 28
SEED = addr("_run_state") + 2
COOLDOWN = addr("_run_state") + 51
HELPER, ICON, CLONES = 224, 228, 9
WHO, LOAD, STEP, SPAWN = (addr(f"_{n}") for n in (
    "hero_helper_who", "tiles_load_companion_sprite", "hero_helper_step", "companion_spawn_current"))
PALETTE = {0: 5, 1: 7, 2: 3, 3: 3, 4: 5}
SEEDS = [(b, 0, c, 0) for b in range(0, 256, 23) for c in (0, 77)]
fails = []


def check(ok, what):
    if not ok:
        fails.append(what)
        print("FAIL", what)


def draw(img, data, x, y, rgb):
    for r, row in enumerate(grid(data)):
        for c, v in enumerate(row):
            if v:
                img.putpixel((x + c, y + r), tuple((rgb[v] >> s & 31) * 8 for s in (0, 5, 10)))


def colours(m, slot):
    return [m[OBJ_PAL + slot * 8 + 2 * i] | m[OBJ_PAL + slot * 8 + 2 * i + 1] << 8 for i in range(4)]


def main():
    runs, own = [], {}
    for hero in range(6):
        pb = boot(hero if hero < 5 else 0)
        call = Caller(pb)
        if hero == 5:
            pb.memory[PLAYER + PL_SOLMAR] = 0x80
            call.call(addr("_solmar_art_load"))
        else:
            front = (hero + (hero in PROFILE)) % 5 * 4
            own[hero] = [tiles(pb, front), tiles(pb, front + 82), tiles(pb, front + 160)]
        runs.append((pb, call))
    sheet = Image.new("RGB", (6 * 20 + 8, 6 * 20), (118, 112, 160))
    for hero, (pb, call) in enumerate(runs):
        m, met = pb.memory, {}
        for seed in SEEDS:
            for i, b in enumerate(seed):
                m[SEED + i] = b
            who = call.call(WHO) & 0xFF
            check(who < 5 and who != hero, f"{HEROES[hero]} met {who} (seed {seed})")
            met.setdefault(who, seed)
        want = {h for h in range(5) if h != hero} if hero < 5 else {0, 1, 2, 3}
        check(set(met) == want, f"{HEROES[hero]} can meet {sorted(met)}, not {sorted(want)}")
        me = own[hero][0] if hero < 5 else tiles(pb, 0)
        draw(sheet, me, 2, hero * 20 + 2, colours(m, 1))
        for k, (who, seed) in enumerate(sorted(met.items())):
            name = f"{HEROES[hero]} with {HEROES[who]}"
            for i, b in enumerate(seed):
                m[SEED + i] = b
            call.call(LOAD)
            check(tiles(pb, HELPER) == own[who][0], f"{name}: not {HEROES[who]} as played")
            for beat in (1, 2):
                call.call(STEP, (beat, 1))
                check(tiles(pb, HELPER) == own[who][beat], f"{name}: step {beat}")
            call.call(STEP, (0, 1))
            check(tiles(pb, HELPER) == own[who][0], f"{name}: does not stand again")
            draw(sheet, tiles(pb, HELPER), 28 + k * 20, hero * 20 + 2, colours(m, PALETTE[who]))
            if hero == 5:
                for attack in range(5):
                    m[PLAYER] = attack
                    check(call.call(WHO) & 0xFF == who, f"{name}: another helper with attack {attack}")
                m[PLAYER] = 0
        mini = icons.encode(icons.mini((icons.CLASSES + ("solmar",))[hero]))
        check(tiles(pb, ICON, 1) == bytes(mini), f"{HEROES[hero]}: the clones' icon")

        # Dug up: one in the room, in its colour, and it steps as it follows.
        for i in range(32):
            m[EN + i * SIZE] = m[EN + i * SIZE + 1] = 0
        m[COOLDOWN] = 0x80
        call.call(SPAWN)
        found = [EN + i * SIZE for i in range(32)
                 if m[EN + i * SIZE] == 3 and m[EN + i * SIZE + 1] & 1 and m[EN + i * SIZE + 17] == 23]
        check(len(found) == 1, f"{HEROES[hero]}: {len(found)} helpers in the room")
        if found:
            e, who, seen, tints = found[0], call.call(WHO) & 0xFF, set(), set()
            for f in range(300):
                if f % 60 == 0:
                    for b in ("left", "right"):
                        pb.button_release(b)
                    pb.button_press("left" if f % 120 else "right")
                m[PLAYER + 15], m[PLAYER + 2] = 60, m[PLAYER + 1]
                pb.tick()
                if m[e] != 3:
                    break
                tints.add(m[e + 13] & 7)
                now = tiles(pb, HELPER)
                seen |= {k for k in range(3) if now == own[who][k]}
                if hero in (0, 3) and f == 80:
                    pb.screen.image.convert("RGB").resize((480, 432), 0).save(
                        ROOT / f"tmp/hero-helper-room-{hero}.png")
            check(seen == {0, 1, 2}, f"{HEROES[hero]}: the helper shows only {sorted(seen)} of its steps")
            check(tints <= {0, PALETTE[who]} and PALETTE[who] in tints, f"{HEROES[hero]}: helper tints {tints}")
        # The reel's face for Hero Clones.
        call.call(addr("_powerup_ceremony"), (ICON, 1), (1, 1))
        shown = [(m[EN + i * SIZE + 12], m[EN + i * SIZE + 13]) for i in range(32)
                 if m[EN + i * SIZE + 1] & 1 and m[EN + i * SIZE + 12] == ICON]
        check(shown and shown[0][1] & 0xF == 1, f"{HEROES[hero]}: the icon over the head {shown}")
        pb.stop(save=False)
    for name in ("src/game/powerup.c", "src/game/powerup_roulette_art.c"):
        text = (ROOT / name).read_text()
        check("SPR_HERO_CLONES_ICON" in text and "SPR_COMPANION_WALK_A }" not in text, f"{name}: the clones' face")
    sheet.resize((sheet.width * 5, sheet.height * 5), 0).save(ROOT / "tmp/hero-helpers.png")
    assert not fails, f"{len(fails)} failures"
    print("PASS: every helper is another hero as they are today")


if __name__ == "__main__":
    main()
