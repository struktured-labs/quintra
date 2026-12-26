#!/usr/bin/env python3
"""ROM contract (#1645): a Colossus hit soaked to 0 plays as a block.

fight_colossus_soak() (fight_relief.c) keeps a share of every Colossus hit
and carries the remainder, so most hits at a low share cost 0: about 5 in 6
at the stage-1 Harkstone (share 17). Every hurt path used to play those as
full hits: the hurt snap, the HP redraw, the shake, the contact hitstop and
the flicker, while the hearts stayed put ("lost like half heart but took
tons of damage", #1642).

Now fight_hurt_feedback() plays a 0 as a block: SFX_BLOCK, no SFX_HURT, no
HP redraw, no shake, no flicker. It keeps the i-frames and the contact
hitstop a hit grants, so the hit cadence, balance and the fight's timeline
are unchanged. A hit that costs HP plays exactly
as before.

Live, from the stage-1 Colossus state (Wolfkin, Normal, share 17), a
hostile 1-damage shot through the real combat_resolve() contact path:
  * carry 0:  17/100 -> 0 damage: a block;
  * carry 99: 116/100 -> 1 damage: a hit.
Source: every fight_colossus_soak() caller gives its feedback through
fight_hurt_feedback() (or, for the post-win reflect, which grants no
i-frames, SFX_BLOCK), so no soak caller can play SFX_HURT for a 0.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from quintra_pyboy_env import DEFAULT_ROM, QuintraPyBoyEnv

ROOT = Path(__file__).resolve().parent.parent
STATES = ROOT / "tmp/stage-states"
STATE = "quintra-stage-01-boss-wolfkin.pyboy"
SHADOW_OAM = 0xC000             # GBDK shadow_OAM: slot 0 is the hero
ARRIVAL_GRACE = 70              # > room.c's arrival_sprite_grace (60)
failures: list[str] = []


def check(ok: bool, msg: str) -> None:
    print(f"  {'ok  ' if ok else 'FAIL'} {msg}")
    if not ok:
        failures.append(msg)


def sfx_ids() -> dict[str, int]:
    body = (ROOT / "src/audio/sfx.h").read_text().split("enum {", 1)[1]
    body = body.split("};", 1)[0]
    names = re.findall(r"^\s*(SFX_[A-Z_0-9]+)", body, re.M)
    return {n: i for i, n in enumerate(names)}


def symbol(noi: str, name: str) -> int:
    m = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", noi)
    assert m, f"missing symbol {name}"
    return int(m.group(1), 16)


def put_fix8(mem, address, pixels):
    raw = pixels << 8
    for i in range(4):
        mem[address + i] = (raw >> (i * 8)) & 0xFF


def source_contract() -> None:
    game = ROOT / "src/game"
    callers = 0
    for path in sorted(game.glob("*.c")):
        if path.name == "fight_relief.c":
            continue
        text = path.read_text()
        for m in re.finditer(r"fight_colossus_soak\(", text):
            callers += 1
            end = text.find("\n}\n", m.end())
            assert end > 0, f"{path.name}: no function end after a soak call"
            span = text[m.end():end]
            fed = span.find("fight_hurt_feedback(")
            blocked = span.find("fight_block_sfx(")
            hurt = span.find("sfx_play(SFX_HURT)")
            where = f"{path.name}:{text.count(chr(10), 0, m.start()) + 1}"
            ok = (fed >= 0 or blocked >= 0) and (
                hurt < 0 or hurt > max(fed, blocked))
            check(ok, f"{where}: a soaked 0 gets block feedback, never SFX_HURT")
    # 13: the Briar hedge's lash left in #1751 (it always costs its half-heart),
    # the Golem's fists joined in #1774; the Kiln King's body and the fused fist
    # left in #1828 (boss_touch.c: a boss's body is never soaked).
    check(callers == 13, f"found every soak caller ({callers})")
    sfx = (ROOT / "src/audio/sfx.c").read_text()
    check("case SFX_BLOCK:" in sfx, "sfx.c voices SFX_BLOCK")
    room = (ROOT / "src/game/room.c").read_text()
    check("player.iframes > fight_soak_quiet" in room,
          "the hero's flicker skips a block's own i-frames")


def one_hit(env, noi, ids, carry_value):
    env.load_state(STATES / STATE)
    pb, mem, a = env.pb, env.pb.memory, env.addrs
    pl, en = a["_player"], a["_entities"]
    carry = symbol(noi, "_colossus_soak_carry")
    quiet = symbol(noi, "_fight_soak_quiet")
    hitstop = symbol(noi, "_g_hitstop")
    shake = symbol(noi, "_shake_timer")
    entry = symbol(noi, "_sfx_play")
    seen: list[int] = []
    pb.hook_register(entry >> 16, entry & 0xFFFF,
                     lambda _ctx: seen.append(pb.register_file.A), None)
    try:
        # The state is the arena arrival: its 60-frame arrival_sprite_grace
        # (room.c, static) hides any flicker. Wait it out, invulnerable and
        # alone, so the boss cannot land a hit first.
        for _ in range(ARRIVAL_GRACE):
            for i in range(32 * 28):
                mem[en + i] = 0
            mem[pl + 15] = 200
            pb.tick()
        for i in range(32 * 28):
            mem[en + i] = 0
        seen.clear()
        mem[carry] = carry_value
        mem[pl + 1] = mem[pl + 2] = 16
        mem[pl + 15] = 0                      # no i-frames
        mem[shake] = 0
        hp = mem[pl + 2]
        px = mem[pl + 9] | (mem[pl + 10] << 8)
        py = mem[pl + 11] | (mem[pl + 12] << 8)
        mem[en] = 1                           # ENT_PROJECTILE, hostile
        mem[en + 1] = 3
        put_fix8(mem, en + 2, px + 5)
        put_fix8(mem, en + 6, py + 9)
        mem[en + 14] = 1
        mem[en + 16] = 20
        mem[en + 25] = 0x77
        mem[en + 26] = 1                      # one half-heart, under any DEF
        for _ in range(12):
            pb.tick()
            if mem[pl + 15]:
                break
        result = {
            "landed": mem[pl + 15] > 0,
            "lost": hp - mem[pl + 2],
            "iframes": mem[pl + 15],
            "quiet": mem[quiet],
            "hitstop": mem[hitstop],
            "shake": mem[shake],
            "hurt_sfx": ids["SFX_HURT"] in seen,
            "block_sfx": ids["SFX_BLOCK"] in seen,
        }
        hidden = 0
        frames = 0
        while mem[pl + 15] and frames < 200:
            pb.tick()
            frames += 1
            hidden += mem[SHADOW_OAM] == 0
        result["hidden_frames"] = hidden
        result["window"] = frames
        result["quiet_after"] = mem[quiet]
    finally:
        pb.hook_deregister(entry >> 16, entry & 0xFFFF)
    return result


def main() -> int:
    source_contract()
    if not (STATES / STATE).exists():
        print(f"[soak-block] FAIL missing {STATE} (make stage-states)")
        return 1
    noi = Path(DEFAULT_ROM).with_suffix(".noi").read_text()
    ids = sfx_ids()
    env = QuintraPyBoyEnv(DEFAULT_ROM)
    try:
        block = one_hit(env, noi, ids, 0)
        hit = one_hit(env, noi, ids, 99)
    finally:
        env.close()
    print(f"[soak-block] block {block}")
    print(f"[soak-block] hit   {hit}")
    check(block["landed"] and hit["landed"], "both shots landed (i-frames set)")
    check(block["lost"] == 0, f"a soaked shot costs no HP ({block['lost']})")
    check(block["block_sfx"] and not block["hurt_sfx"],
          "a block plays SFX_BLOCK, not SFX_HURT")
    check(block["shake"] == 0 and block["hitstop"] == hit["hitstop"],
          f"a block does not shake, and keeps the hit's hitstop, so the "
          f"fight's timeline is unchanged "
          f"(shake {block['shake']}, hitstop {block['hitstop']})")
    check(block["quiet"] == block["iframes"] and block["hidden_frames"] == 0,
          f"a block does not flicker the hero "
          f"({block['hidden_frames']} hidden of {block['window']})")
    check(block["iframes"] == hit["iframes"],
          f"a block keeps a hit's i-frames, so the cadence is unchanged "
          f"({block['iframes']} vs {hit['iframes']})")
    check(block["quiet_after"] == 0, "the quiet flag ends with the i-frames")
    check(hit["lost"] == 1, f"a full-carry shot costs 1 HP ({hit['lost']})")
    check(hit["hurt_sfx"] and not hit["block_sfx"],
          "a real hit plays SFX_HURT, not SFX_BLOCK")
    check(hit["shake"] > 0 and hit["hitstop"] > 0,
          f"a real hit still shakes and stops time "
          f"(shake {hit['shake']}, hitstop {hit['hitstop']})")
    check(hit["quiet"] == 0 and hit["hidden_frames"] > 0,
          f"a real hit still flickers ({hit['hidden_frames']} hidden "
          f"of {hit['window']})")
    if failures:
        print(f"[soak-block] FAIL {len(failures)}: {failures}")
        return 1
    print("[soak-block] PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
