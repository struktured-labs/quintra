#!/usr/bin/env python3
"""The way back (#1926).

In every dungeon of the seeds that has one:

- its dial looks like the other, and its hand goes the other way round;
- it opens the same way; its prompt says "A RIFT", as the way ahead's does
  (RIFT_SAYS_WHERE), and two A presses lead to an earlier dungeon's entrance;
- the hero keeps all he had, to the byte: hearts, stats, coins, Pack, Waygear,
  arts (after a Continue too). The keys from there on are gone, so the dungeon
  is the one a Riftwild gate leads to, not one half done;
- a Colossus beaten before gives hearts and coins again and no second relic; one
  never met gives its relic; a rift ahead over stages already paid gives nothing;
- a win by a way ahead counts and sets no best time; a way back costs none;
- it works once; the Road Echo keeps away from it, and from it alone;
- the witness at a woken arch and the storyteller say which hand leads onward,
  and the plan agrees; nobody speaks of it with rifts off.

    uv run --with pyboy python scripts/test_warp_back.py
"""
import io
import os
import re
import subprocess

from make_stage_states import advance_to_boss, advance_to_riftwild, advance_to_sanctuary, boot_to_stage, select_rom_topology, symbol_addresses
import run_pyboy_checkpoints as pilot
from quintra_pyboy_env import QuintraPyBoyEnv
from quintra_sram import META_BANK, SUSPEND_BANK, sram_bank, sram_battery, sram_u16, suspend_complete
from quintra_topology import VILLAGE_ROOM
from quintra_vram import vram
from test_dialogue import SCREEN_DIALOG, put16
from test_stage_archetypes import addr as addrs_all
from test_stage_archetypes import EN, PL, ROM, RS, STAGE_START, dungeon_entry_cell, dungeon_size
from test_will_max import boot
from test_warp_after import go, quiet, shape, through_gate
from test_warp_rift import MUTE, OPEN, ON, RIFT, ROOM, ROOT, SCREEN, VEIL, ZONE, dial_at, enter, hand, page, phase, run, shot, tap, walk_to
from test_warp_save import resume
from test_warp_words import page as words

SEEDS = os.environ.get("QUINTRA_RIFT_SEEDS", "CAFE1234,00C0FFEE,1A2B3C4D,73CF256D,51A70031").split(",")
BACK, USED_BACK, WARP = 16, 16, 98
SAYS_WHERE = int(re.search(r"#define RIFT_SAYS_WHERE +(\d)", (ROOT / "src/game/exit_confirm.c").read_text())[1])
PAID = WARP + 23
ITEM, COIN_5, WAYFARER, LOREKEEPER, COMPANION = 3, 1, 21, 17, 23


def plans(seed):
    """{dungeon: (ahead, target, back, back target, clockwise)}"""
    out = subprocess.run(["cargo", "run", "-q", "--release", "-p", "quintra-procgen", "--bin", "warp-dump", "--", seed],
                         cwd=ROOT / "tools", check=True, capture_output=True, text=True).stdout
    rows = [w.split() for w in out.strip().split("|")[1:] if w != "-"]
    return {int(w[0]): (int(w[1]), *map(int, w[3:7])) for w in rows}


def turning(pb):
    from gen_warp_dial import frame, tiles
    art, seen = [bytes(tiles(frame(n))) for n in range(8)], []
    for _ in range(300):
        h = art.index(hand(pb))
        if not seen or seen[-1] != h:
            seen.append(h)
        run(pb, 1)
    steps = {(b - a) % 8 for a, b in zip(seen, seen[1:])}
    assert len(steps) == 1 and len(seen) > 4, f"turned {seen}"
    return steps == {1}


def kinds(m):
    return [m[EN + i * 28 + 17] for i in range(32) if m[EN + i * 28] == 3 and m[EN + i * 28 + 1] & 1]


def spoils(battery_state, addrs, stage, paid):
    """The pilot lands the last blow on `stage`'s Colossus: the relics it leaves."""
    env = QuintraPyBoyEnv(ROM)
    battery_state.seek(0)
    env.pb.load_state(battery_state)
    pb, m = env.pb, env.pb.memory
    m[RS + PAID] = paid
    advance_to_sanctuary(pb, addrs, stage)
    advance_to_boss(pb, addrs, stage)
    boss = next(EN + i * 28 for i in range(32) if m[EN + i * 28] == 2 and m[EN + i * 28 + 20] & 1)
    pilot.reset_pilot()
    obs = env.observe()
    for f in range(0, 24000, 4):
        m[PL + 2], m[PL + 15] = m[PL + 1], 60
        if m[RS + 11] == stage:
            m[boss + 14] = 1
        obs, *_ = env.step(pilot.controller_action(obs, f), 4)
        if m[RS + 11] == stage + 1:
            break
    else:
        raise AssertionError(f"the Colossus of stage {stage + 1} did not fall")
    relics = drops = 0
    for _ in range(90):                          # nothing is picked up in between
        m[PL + 15] = 60
        put16(pb, PL + 9, 16)
        put16(pb, PL + 11, 100)
        pb.tick()
        found = kinds(m)
        relics, drops = max(relics, found.count(ITEM)), max(drops, len(found))
    env.close()
    return relics, drops


def echo(seed, bb, cell):
    """How far the Road Echo stays from the dial with the hero on it, in pixels."""
    pb = enter(bb, int(seed, 16), cell, poke=((RS + 51, 0x80),))
    m = pb.memory
    run(pb, 30)
    here = ((m[RIFT] - 1) * 8, m[RIFT + 1] * 8)
    me = [EN + i * 28 for i in range(32) if m[EN + i * 28] == 3 and m[EN + i * 28 + 17] == COMPANION]
    assert len(me) == 1, f"{seed}: {len(me)} Echoes"
    run(pb, 240, held=here)
    at = [m[me[0] + k] | m[me[0] + k + 1] << 8 for k in (3, 7)]
    pb.stop(save=False)
    return max(abs(at[0] - here[0]), abs(at[1] - here[1]))


def rumor(addrs, seed, bb, kind, topic, on=1, solved=0):
    """What a speaker in the Riftwild before dungeon `bb` says on the second page."""
    os.environ["QUINTRA_KEEP_EXIT_CONFIRM"] = "0"
    pb, _r, _e = boot_to_stage(ROM, addrs, bb, "normal", 0)
    advance_to_riftwild(pb, addrs, bb)
    m = pb.memory
    for i, v in enumerate(int(seed, 16).to_bytes(4, "little")):
        m[RS + 2 + i] = v
    m[RS + WARP], m[ON] = solved, on
    for i in range(32):
        m[EN + i * 28] = m[EN + i * 28 + 1] = 0
    m[EN], m[EN + 1], m[EN + 17], m[EN + 18] = 3, 7, kind, topic
    put16(pb, EN + 3, m[PL + 9] | m[PL + 10] << 8)
    put16(pb, EN + 7, (m[PL + 11] | m[PL + 12] << 8) + 14)
    m[addrs_all("_room_has_speakers")] = 1

    def hold(n):
        for _ in range(n):
            m[ON], m[PL + 15] = on, 60
            pb.tick()
    hold(30)
    for _ in range(2):
        pb.button_press("a")
        hold(6)
        pb.button_release("a")
        hold(40)
    assert m[SCREEN] == SCREEN_DIALOG, f"kind {kind} did not talk"
    text = words(pb)
    pb.stop(save=False)
    return text


LETTERS = dict(zip("RIFTWLDVAGEMKOPNHSC", (*range(76, 95),))) | {"B": 64, "U": 65, "X": 66}
NAMES = ("CRYSTAL CAVERNS", "VERDANT HOLLOW", "EMBER DEPTHS", "FROST VAULT", "TOXIC MIRE", "SHADOW KEEP",
         "GOLDEN TEMPLE", "BLOODMOON", "VOID SANCTUM")


def on_screen(pb, text):
    """`text` stands whole in the 160 by 128 pixels above the HUD."""
    m = pb.memory
    sx, sy = m[0xFF43], m[0xFF42]
    want = [None if c == " " else (50, 1) if c == "Y" else (LETTERS[c], 0) for c in text]
    for row in range((sy + 7) // 8, (sy + 128) // 8):
        for col in range((sx + 7) // 8, (sx + 160) // 8 - len(text) + 1):
            for i, w in enumerate(want):
                at = 0x9800 + (row & 31) * 32 + (col + i & 31)
                if w and (vram(pb, 0, at) != w[0] or (vram(pb, 1, at) >> 3 & 1) != w[1]):
                    break
            else:
                return True
    return False


def go_back(seed, bb, plan):
    """Through the way back; (emulator, state before, state after)."""
    ahead, target, back, to, clockwise = plan
    what = f"{seed}, stage {bb + 1} back to {to + 1}"
    pb = enter(bb, int(seed, 16), back)
    m = pb.memory
    assert len(dial_at(m)) == 4 and m[RIFT + 2] & BACK, f"{what}: no dial"
    assert walk_to(m, m[RIFT] - 1, m[RIFT + 1]), f"{what}: no way to the dial"
    here = ((m[RIFT] - 1) * 8, m[RIFT + 1] * 8)
    run(pb, 40)
    assert turning(pb) == (not clockwise), f"{what}: it turns like the way ahead"
    m[RS + 23] |= 1 << bb & 255                  # this dungeon's key, already found
    m[PL + 43] = min(bb, 8)                      # the newest art
    run(pb, 90, held=here)                       # the camera follows him there
    page(pb, "select", held=here)
    assert m[RIFT + 2] & OPEN, f"{what}: the Compass did not open it"
    run(pb, 6, held=here)
    shot(pb, f"back-{seed}-{bb}")
    assert on_screen(pb, NAMES[to] if SAYS_WHERE else "A RIFT") and on_screen(pb, "A TWICE"), f"{what}: the prompt is not all on the screen"
    assert SAYS_WHERE or not on_screen(pb, NAMES[to]), f"{what}: the prompt gives it away"
    before = bytes(m[PL + i] for i in range(53))
    tap(pb, "a", 10)
    assert phase(pb) == 2 and m[RS + 11] == bb
    shot(pb, f"back-sure-{seed}-{bb}")
    assert on_screen(pb, "YOU KEEP YOUR GEAR" if SAYS_WHERE else "A RIFT") and on_screen(pb, "A AGAIN"), f"{what}: the second line"
    pb.button_press("a")
    run(pb, 5)
    pb.button_release("a")
    os.environ["QUINTRA_KEEP_EXIT_CONFIRM"] = "0"
    black = 0
    for _ in range(300):
        go(pb)
        black += m[VEIL] != 0
    quiet(pb)
    assert m[RS + 11] == to, f"{what}: at stage {m[RS + 11] + 1}"
    return pb, before, bytes(m[PL + i] for i in range(53)), black, what


def win(solved):
    """Win with these marks and a clock of 1,234 s: (wins, best time) kept."""
    pb = boot(0)
    m = pb.memory
    m[RS + 7], m[RS + 8], m[RS + WARP] = 1234 & 255, 1234 >> 8, solved
    m[RS + 11], m[RS + 10] = 9, 1
    for _ in range(300):
        pb.tick()
        if m[SCREEN] == 12:
            break
    for _ in range(60):
        pb.tick()
    out = sram_u16(pb, META_BANK, 0xA007), sram_u16(pb, META_BANK, 0xA009)
    pb.stop(save=False)
    return out


def main():
    os.environ["QUINTRA_KEEP_EXIT_CONFIRM"] = "0"
    marks = {solved: win(solved) for solved in (0, USED_BACK, 4, 8)}
    for solved, (wins, best) in marks.items():
        fair = not solved & 12
        assert wins == 1 and (1234 <= best <= 1240) == fair and (best == 0xFFFF) != fair, (
            f"a win with marks {solved:#x}: {wins} wins, best time {best}")
    select_rom_topology(ROM)
    addrs = symbol_addresses(ROM)
    done, most, first = 0, 0, None
    for seed in SEEDS:
        for bb, plan in sorted(plans(seed).items()):
            if plan[2] == 255:
                continue
            to = plan[3]
            pb, p0, p1, black, what = go_back(seed, bb, plan)
            m = pb.memory
            n = int(seed, 16)
            assert m[RS + 1] == STAGE_START[to] + dungeon_entry_cell(dungeon_size(to), n, to), f"{what}: room {m[RS + 1]}"
            # hp_max, stats, coins, weapon, Pack, score, art, Waygear, Will levels, hero
            same = [0, 1, 3, 5, 6, 7, 8, 16, 17, 21, *range(24, 42), 43, 44, 45, *range(49, 53)]
            assert not [i for i in same if p0[i] != p1[i]], f"{what}: {[(i, p0[i], p1[i]) for i in same if p0[i] != p1[i]]}"
            assert (m[RS + 23] | m[RS + 24] << 8) & 511 == (1 << to) - 1, f"{what}: keys {m[RS + 23]:08b}"
            assert m[RS + PAID] == bb and m[RS + WARP] & USED_BACK, f"{what}: paid {m[RS + PAID]}"
            most = max(most, black)
            got = shape(m)
            for _ in range(400):
                if suspend_complete(sram_bank(pb, SUSPEND_BANK)):
                    break
                go(pb)
            battery = sram_battery(pb)
            if not first:
                state = io.BytesIO()
                pb.save_state(state)
                first = seed, bb, plan, state
            assert battery[5 + 122 + 43] == p0[43], f"{what}: the save lost the art"
            _, _, there = resume(battery, 1)
            assert there[:2] == (m[RS + 1], to), f"{what}: Continue: {there}"
            if to and to not in VILLAGE_ROOM:
                from make_stage_states import STAGE_BOSS_ROOM
                o_pb, _r, _e = boot_to_stage(ROM, addrs, to - 1, "normal", 0)
                o = o_pb.memory
                for i in range(4):
                    o[RS + 2 + i] = n >> 8 * i & 255
                o[RS + 1], o[RS + 11], o[RS + 17] = STAGE_BOSS_ROOM[to - 1], to, 1
                through_gate(o_pb, to)
                quiet(o_pb)
                want = shape(o)
                o_pb.stop(save=False)
                assert got == want, f"{what}: not the dungeon behind the gate"
            pb.stop(save=False)
            used = enter(bb, n, plan[2], used=USED_BACK)
            assert not dial_at(used.memory), f"{what}: still there"
            used.stop(save=False)
            done += 1
    assert done
    seed, bb, plan, state = first
    to = plan[3]
    again, new = spoils(state, addrs, to, bb), spoils(state, addrs, to, 0)
    assert again[0] == 0 and again[1] and new[0] == 1, f"stage {to + 1}'s relics: beaten before {again}, new {new}"

    # A rift ahead when the stages it skips have paid: nothing new, straight on.
    for seed2 in SEEDS:
        for bb2, plan2 in plans(seed2).items():
            if bb2 < 4:
                pb = enter(bb2, int(seed2, 16), plan2[0])
                m = pb.memory
                m[RS + PAID] = plan2[1]
                here = ((m[RIFT] - 1) * 8, m[RIFT + 1] * 8)
                run(pb, 40)
                run(pb, 90, held=here)           # the camera follows him there
                page(pb, "select", held=here)
                run(pb, 6, held=here)
                if not SAYS_WHERE:
                    assert on_screen(pb, "A RIFT") and not on_screen(pb, NAMES[plan2[1]]), f"{seed2}: the way ahead's prompt differs"
                before = bytes(m[PL + i] for i in range(53))
                tap(pb, "a", 10)
                tap(pb, "a", 4)
                os.environ["QUINTRA_KEEP_EXIT_CONFIRM"] = "0"
                quiet(pb)
                after = bytes(m[PL + i] for i in range(53))
                bad = [i for i in (0, 1, 5, 6, 7, 8, 16, 17, *range(24, 40), 44) if before[i] != after[i]]
                assert m[RS + 11] == plan2[1] and not bad, f"{seed2}: paid stages gave again: {bad}"
                pb.stop(save=False)
                break

    near, far = echo(seed, bb, plan[0]), echo(seed, bb, plan[2])
    assert near <= 32 < 40 <= far, f"the Echo: {near} px from the way ahead, {far} from the way back"

    told = 0
    for s in SEEDS:
        for b, p in plans(s).items():
            want = ["IF A FLOOR TURNS", ("" if p[4] else "AGAINST ") + ("WITH " if p[4] else "") + "THE CLOCK", "IT LEADS ONWARD"]
            for kind, topic in ((WAYFARER, 9), (LOREKEEPER, 0)):
                got = rumor(addrs, s, b, kind, topic)
                assert got == want, f"{s}, before stage {b + 1}, kind {kind}: {got}, the plan {want}"
                told += 1
    for on, solved in ((0, 0), (1, 1 | 4 | 2 | 8)):
        got = rumor(addrs, s, b, WAYFARER, 9, on, solved)
        assert "TURNS" not in " ".join(got), f"rifts {on}, used {solved}: {got}"
    print(f"[warp-back] PASS {done} ways back: the other turn, everything kept, the gate's own dungeon, once; "
          f"at most {most} black frames; a second relic {again[0]}, a first {new[0]}; the Echo {far} px off; {told} rumours true")


if __name__ == "__main__":
    main()
