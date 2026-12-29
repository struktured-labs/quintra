"""Into the Solmar duel (#1915) on the live cart, for its tests and pictures."""
from test_duel_entry import hold, title
from test_title_stage_warp import CLASS_SELECT, ROOM, SCREEN, symbol, ticks
from test_boss_identity import PL, put16

D = {n: symbol(f"duel_{n}") for n in ("on", "state", "t", "face", "x", "y", "hits", "act", "kit", "mp", "ward", "marks", "mark_x", "mark_y", "gap")}
BOW, WALK, DASH, RAISE, SWING, REST, CLASH, FALL, SWAP, CAST, WARD, GLOW, BURN = range(13)
HP, IFRAMES = PL + 2, PL + 15


def enter(hero=0, solmar=False, easy=False, attack=0, wait=0):
    """Title, DOWN and B, class select, his arena; the bow still to come."""
    pb = title()
    hold(pb, ("down", "b"), 2, 124)
    pb.button_release("down")
    pb.button_release("b")
    ticks(pb, 60)
    assert pb.memory[SCREEN] == CLASS_SELECT, pb.memory[SCREEN]
    if easy:
        pb.button("select")
        ticks(pb, 10)
    cursor = symbol("class_select_cursor")
    want = 5 if solmar else hero
    for _ in range(12):
        if pb.memory[cursor] == want:
            break
        pb.button("down")
        ticks(pb, 12)
    assert pb.memory[cursor] == want, f"cursor {pb.memory[cursor]}"
    if solmar and attack:                    # A opens his kit, RIGHT picks the attack
        pb.button("a")
        ticks(pb, 20)
        for _ in range(attack):
            pb.button("right")
            ticks(pb, 12)
    ticks(pb, wait)                          # the gear is dealt by the clock
    for _ in range(80):
        if pb.memory[SCREEN] == ROOM:
            break
        pb.button("a")
        ticks(pb, 20)
    assert pb.memory[SCREEN] == ROOM and pb.memory[D["on"]], (pb.memory[SCREEN], pb.memory[D["on"]])
    for _ in range(200):
        if not pb.memory[symbol("palette_veil")]:
            break
        pb.tick()
    return pb


def hero(pb, x, y):
    put16(pb, PL + 9, x)
    put16(pb, PL + 11, y)
