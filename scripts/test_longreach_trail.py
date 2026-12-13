#!/usr/bin/env python3
"""ROM contract (#1048): Longreach's shot trail keeps one spark per shot.

powerup_helpers_tick drops a four-frame impact spark (SPR_FX_IMPACT, palette
5) behind each player shot while Longreach is up. Its "every other frame"
test read trail_p, which only Wingmates advances, so it held on every
Longreach frame and each shot dropped a four-frame spark every frame. In the
stage 4-5 QA sweep that put 25 sparks on one scanline (34 OBJs) and filled
31 of the 32 entity slots. Now a two-frame spark is spawned every fourth
frame.

Wolfkin collects a Longreach Capsule and swings for 240 frames; every frame
the live trail sparks are counted:
  * sparks appear at all (the trail is kept);
  * at most MAX_SPARKS are alive at once (26 before the fix; 12 with a
    four-frame spark every fourth frame, which still filled a third of the
    entity table).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_powerups import (ENT_FX, ENT_PROJECTILE, HP, HP_MAX, addr,  # noqa: E402
                           boot_class, clear_entities, drop_capsule)

LONGREACH = 6
SPR_FX_IMPACT, TRAIL_PALETTE = 33, 5
EF_ACTIVE, EF_PLAYER_PROJ = 0x01, 0x10
MAX_SPARKS = 8


def main():
    player, entities, screen = map(addr, ("_player", "_entities", "_loop_current_screen"))
    pu_id = addr("_powerup_id")
    pb = boot_class(0, screen, player)              # Wolfkin
    clear_entities(pb, entities)
    cap = drop_capsule(pb, player, entities, LONGREACH)
    for _ in range(3):
        pb.tick()
    assert pb.memory[cap] == 0 and pb.memory[pu_id] == LONGREACH, (
        "Longreach Capsule was not collected")
    mem = pb.memory
    most_sparks = most_over = total = 0
    for f in range(240):
        mem[player + HP] = mem[player + HP_MAX]
        if f % 10 == 0:
            pb.button_press("a")
        elif f % 10 == 4:
            pb.button_release("a")
        pb.tick()
        sparks = shots = 0
        for i in range(32):
            e = entities + i * 28
            if not mem[e + 1] & EF_ACTIVE:
                continue
            if mem[e] == ENT_FX and mem[e + 12] == SPR_FX_IMPACT and mem[e + 13] == TRAIL_PALETTE:
                sparks += 1
            elif mem[e] == ENT_PROJECTILE and mem[e + 1] & EF_PLAYER_PROJ:
                shots += 1
        total += sparks
        most_sparks = max(most_sparks, sparks)
        most_over = max(most_over, sparks - shots)
    pb.stop(save=False)
    print(f"[longreach-trail] most sparks alive {most_sparks}, most sparks over shots"
          f" {most_over}, spark-frames {total}")
    assert total > 0, "Longreach left no trail at all"
    assert most_sparks <= MAX_SPARKS, (
        f"{most_sparks} trail sparks alive at once (want <= {MAX_SPARKS})")
    print("[longreach-trail] PASS")


if __name__ == "__main__":
    main()
