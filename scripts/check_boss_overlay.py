#!/usr/bin/env python3
"""Link gate for the per-fight boss state overlay (#1499 part 3).

boss_overlay (boss_overlay.c) is one WRAM block shared by four Colossus
fights' tables: the SERPENT host (the serpent Colossus and Briar Crown) and
guests (MIRE, CINDER, HARK, FLOOR, SUN, ROOTS) at separate offsets inside it. Each name is
an assembler alias into the block, so the fight code is unchanged. This
checks the build just linked, so a change that breaks an assumption fails
the link instead of corrupting a fight:

  1. The block is BOV_SIZE bytes, every alias sits at boss_overlay + its
     BOV_* offset (boss_overlay.h), each member fits the block, the host's
     members do not overlap each other, and the guests overlap neither each
     other nor anything but the host.
  2. Nothing defines an aliased name a second time (no `.ds` for it in any
     listing), so no module kept a private copy.
  3. Only an owner's modules reference its names, and nothing but
     boss_overlay.c references the block itself. A new reader must be added
     to OWNERS here after its lifetime is checked against the rules in
     boss_overlay.h.
  4. The state that must outlive a fight, or that guards the tables, is not
     in the block: the boss-is-dead flags, the owners' live flags, Briar's
     wreck cells and the statue record in the flood queue's tail.
  5. room_apply_world_arena calls mire_roots_forget, so a root cast that
     outlived its arena cannot make a later mire_roots_clear read another
     fight's bytes.

usage: check_boss_overlay.py OBJDIR NOI [SRCDIR]
"""
import os
import re
import sys

# name: (offset macro, bytes, owner)
MEMBERS = {
    "serpent_body_cells":   ("BOV_SERPENT_CELLS", 68, "SERPENT"),
    "serpent_body_next":    ("BOV_SERPENT_NEXT", 68, "SERPENT"),
    "serpent_body_changed": ("BOV_SERPENT_CHANGED", 68, "SERPENT"),
    "serpent_body_live":    ("BOV_SERPENT_LIVE", 68, "SERPENT"),
    "serpent_body_touch":   ("BOV_SERPENT_TOUCH", 68, "SERPENT"),
    "serpent_body_rose":    ("BOV_SERPENT_ROSE", 68, "SERPENT"),
    "serpent_body_pollen":  ("BOV_SERPENT_POLLEN", 68, "SERPENT"),
    "serpent_tail_x":       ("BOV_SERPENT_TAIL_X", 49, "SERPENT"),
    "serpent_tail_y":       ("BOV_SERPENT_TAIL_Y", 49, "SERPENT"),
    "mire_cell_tx":         ("BOV_MIRE_TX", 24, "MIRE"),
    "mire_cell_ty":         ("BOV_MIRE_TY", 24, "MIRE"),
    "mire_cell_kind":       ("BOV_MIRE_KIND", 24, "MIRE"),
    "mire_cell_step":       ("BOV_MIRE_STEP", 24, "MIRE"),
    "cinder_fire_tx":       ("BOV_CINDER_TX", 8, "CINDER"),
    "cinder_fire_ty":       ("BOV_CINDER_TY", 8, "CINDER"),
    "cinder_fire_size":     ("BOV_CINDER_SIZE", 8, "CINDER"),
    "cinder_fire_delay":    ("BOV_CINDER_DELAY", 8, "CINDER"),
    "cinder_fire_ttl":      ("BOV_CINDER_TTL", 8, "CINDER"),
    "cinder_fire_painted":  ("BOV_CINDER_PAINTED", 8, "CINDER"),
    "hk_bright":            ("BOV_HARK_BRIGHT", 24, "HARK"),
    "bf_tx":                ("BOV_FLOOR_TX", 4, "FLOOR"),
    "bf_ty":                ("BOV_FLOOR_TY", 4, "FLOOR"),
    "bf_w":                 ("BOV_FLOOR_W", 4, "FLOOR"),
    "bf_h":                 ("BOV_FLOOR_H", 4, "FLOOR"),
    "bf_kind":              ("BOV_FLOOR_KIND", 4, "FLOOR"),
    "bf_warn":              ("BOV_FLOOR_WARN", 4, "FLOOR"),
    "bf_live":              ("BOV_FLOOR_LIVE", 4, "FLOOR"),
    "bf_painted":           ("BOV_FLOOR_PAINTED", 4, "FLOOR"),
    "sun_state":            ("BOV_SUN", 72, "SUN"),
    "web_x":                ("BOV_ROOTS_X", 128, "ROOTS"),
    "web_yk":               ("BOV_ROOTS_YK", 128, "ROOTS"),
    "br_pal":               ("BOV_ROOTS_PAL", 8, "ROOTS"),
    "br_stay":              ("BOV_ROOTS_STAY", 1, "ROOTS"),
    "bog_web_px":           ("BOV_ROOTS_PX", 1, "ROOTS"),
    "bog_web_py":           ("BOV_ROOTS_PY", 1, "ROOTS"),
    "bog_flood_left":       ("BOV_ROOTS_FLOOD", 1, "ROOTS"),
    "bog_floor_run":        ("BOV_ROOTS_RUN", 1, "ROOTS"),
    "bog_roots_due":        ("BOV_ROOTS_DUE", 1, "ROOTS"),
    "bog_crack_pal":        ("BOV_ROOTS_CRACK", 8, "ROOTS"),
    "bog_pulse":            ("BOV_ROOTS_PULSE", 4, "ROOTS"),
    "bog_bl_t":             ("BOV_ROOTS_BLT", 4, "ROOTS"),
    "bog_sp_x":             ("BOV_ROOTS_SPX", 3, "ROOTS"),
    "bog_sp_y":             ("BOV_ROOTS_SPY", 3, "ROOTS"),
    "bog_sp_t":             ("BOV_ROOTS_SPT", 3, "ROOTS"),
    "bog_hurts":            ("BOV_ROOTS_HURTS", 6, "ROOTS"),
    "hy_fury_t":            ("BOV_HY_FURY_T", 2, "HYDRA"),
    "hy_att":               ("BOV_HY_ATT", 1, "HYDRA"),
    "hy_t":                 ("BOV_HY_T", 1, "HYDRA"),
    "hy_wants":             ("BOV_HY_WANTS", 1, "HYDRA"),
    "hy_reel":              ("BOV_HY_REEL", 1, "HYDRA"),
    "hy_fury":              ("BOV_HY_FURY", 1, "HYDRA"),
    "hy_answer":            ("BOV_HY_ANSWER", 1, "HYDRA"),
    "hy_guard":             ("BOV_HY_GUARD", 1, "HYDRA"),
    "hy_took":              ("BOV_HY_TOOK", 1, "HYDRA"),
    "hy_streak":            ("BOV_HY_STREAK", 1, "HYDRA"),
    "hy_hp":                ("BOV_HY_HP", 1, "HYDRA"),
    "hy_hero":              ("BOV_HY_HERO", 1, "HYDRA"),
    "hy_orb_i":             ("BOV_HY_ORB_I", 1, "HYDRA"),
    "hy_orb_x":             ("BOV_HY_ORB_X", 1, "HYDRA"),
    "hy_orb_y":             ("BOV_HY_ORB_Y", 1, "HYDRA"),
    "hy_orb_a":             ("BOV_HY_ORB_A", 1, "HYDRA"),
    "hy_orb_t":             ("BOV_HY_ORB_T", 1, "HYDRA"),
    "hy_ring_t":            ("BOV_HY_RING_T", 1, "HYDRA"),
    "hy_left":              ("BOV_HY_LEFT", 1, "HYDRA"),
    "hy_more":              ("BOV_HY_MORE", 1, "HYDRA"),
    "hy_ang":               ("BOV_HY_ANG", 1, "HYDRA"),
    "hy_again":             ("BOV_HY_AGAIN", 1, "HYDRA"),
    "hy_wave":              ("BOV_HY_WAVE", 1, "HYDRA"),
    "hy_wave_a":            ("BOV_HY_WAVE_A", 1, "HYDRA"),
    "hy_next":              ("BOV_HY_NEXT", 1, "HYDRA"),
    "hy_rest":              ("BOV_HY_REST", 3, "HYDRA"),
    "prism_class":          ("BOV_PRISM_CLASS", 132, "PRISM"),
    "sl_beam_h":            ("BOV_LATTICE_H", 43, "LATTICE"),
    "sl_beam_v":            ("BOV_LATTICE_V", 43, "LATTICE"),
    "brood_hp_seen":        ("BOV_BROOD_HP", 32, "BROOD"),
    "brood_hurt_left":      ("BOV_BROOD_HURT", 32, "BROOD"),
    "duel_bub_x":           ("BOV_DUEL_BUB_X", 3, "DUEL"),
    "duel_bub_y":           ("BOV_DUEL_BUB_Y", 3, "DUEL"),
    "duel_bub_t":           ("BOV_DUEL_BUB_T", 3, "DUEL"),
    "duel_bub_dx":          ("BOV_DUEL_BUB_DX", 3, "DUEL"),
    "duel_bub_dy":          ("BOV_DUEL_BUB_DY", 3, "DUEL"),
}
HOST = "SERPENT"
# Guests that may overlap, and why they are never live together. Every other
# pair must be disjoint.
SHARES = {
    frozenset(("ROOTS", "PRISM")): "Bogheart's arena is no puzzle room; a dead heart's redraw reads none of it",
    frozenset(("ROOTS", "LATTICE")): "the same",
    frozenset(("ROOTS", "BROOD")): "Bogheart and Hexa Dragmar have an arena each",
    frozenset(("ROOTS", "DUEL")): "Solmar's duel is an arena of its own, entered from the title; no Bogheart in it",
    frozenset(("ROOTS", "HYDRA")): "Bogheart and the Blood Hydra have an arena each",
    frozenset(("PRISM", "HYDRA")): "the Hydra's arena is no puzzle room, and his spawn sets every byte",
}

# The modules each owner's names may be referenced from. Every one runs its
# access behind that owner's live flag (boss_overlay.h rule 4; #1499 audit).
OWNERS = {
    "SERPENT": ("render/serpent_body", "game/enemy_serpent_tail", "game/briar_snake", "game/briar_wreath", "game/briar_coil", "game/briar_fx",
                "game/briar_crown", "game/briar_bar", "game/serpent_shield", "game/room_world"),
    "MIRE": ("game/mire_roots",),
    # The Kiln King reaches the fire tables only through cinder_big's
    # functions, inside cinder_boss_tick (cinder_pack_active).
    "CINDER": ("game/cinder_big", "game/cinder_heal", "game/kiln_bar"),
    "HARK": ("game/harkstone",),
    # Every caller reaches the patches through boss_floor's functions,
    # which return at once unless boss_floor_live and a boss room.
    "FLOOR": ("game/boss_floor",),
    # #1583: only while sg_live. #1742: the third and fourth fists and the
    # fusion, reached from the Golem's own draw, tick and contact.
    "SUN": ("game/sun_golem", "game/golem_huge", "game/golem_fists", "game/golem_fuse",
            "game/golem_charge", "game/golem_fuse_draw", "game/golem_poise",
            "game/golem_volley", "game/golem_bears"),
    # #1905: Bogheart's root web, only while br_stage is set, and the bytes his
    # own fight keeps beside it.
    "ROOTS": ("game/bog_roots", "game/bogheart"),
    # #1909: the Hydra's heads, reached only from his own tick, draw, volley and
    # shot tests (skin 7).
    "HYDRA": ("game/hydra_heads", "game/hydra_huge", "game/hydra_volley", "game/hydra_bar"),
    # Puzzle rooms, never an arena. check_puzzle_overlay.py proves that each of
    # these reads prism_class behind room_puzzle_kind.
    "PRISM": ("game/prism_toggle", "game/prism_layout", "game/prism_flavor", "game/prism_spawner",
              "game/sun_lattice_gen", "game/sun_lattice", "game/sun_lattice_art",
              "game/fold_bloom", "game/fold_laser", "game/room_render", "render/tiles_area",
              "game/room_breakables", "game/sword_touch_tiles",
              "game/strike_guard"),
    "LATTICE": ("game/sun_lattice_gen", "game/sun_lattice", "game/sun_lattice_art"),
    "BROOD": ("game/hexa_brood_art",),
    # #1915: duel_tick and duel_draw, only for his core, while duel_on.
    "DUEL": ("game/duel",),
}
BLOCK = "boss_overlay"
BLOCK_MODULE = "game/boss_overlay"

# Kept out of the block: read after a kill, on CONTINUE's room rebuild, or
# the guards that say whose fight is live.
OUTSIDE = ("br_dead", "hk_dead", "kiln_dead", "wy_dead", "dead_room",
           "serpent_tail_active", "serpent_tail_visible", "serpent_tail_count",
           "mire_root_active", "mire_root_u", "cinder_pack_active", "kiln_on",
           "hk_dark", "boss_floor_live", "reach_queue", "sg_live", "duel_on")

REF = re.compile(r"_(\w+)\b")
INSN = re.compile(r"^\s+[0-9A-F]{8}\s+(?:[0-9A-F]{2}\s+)*\[\s*\d+\]\s+\d+\s+([^;]*)"
                  r"|^\s+[0-9A-F]{8}\s+[0-9A-F ]+\s+\d+\s+([^;]*)")
DS = re.compile(r"^\s*[0-9A-F]+\s+\d+\s+(?:_(\w+)::?)?\s*$")

failures = []
OFFSETS = {}


def fail(msg):
    failures.append(msg)


def noi_symbols(path):
    syms = {}
    for line in open(path, errors="replace"):
        m = re.match(r"DEF\s+_(\w+)\s+0x([0-9A-Fa-f]+)", line)
        if m:
            syms[m.group(1)] = int(m.group(2), 16)
    return syms


def offsets(header):
    text = open(header).read()
    return {m.group(1): int(m.group(2))
            for m in re.finditer(r"#define\s+(BOV_\w+)\s+(\d+)", text)}


def listings(objdir):
    for dirpath, _, files in os.walk(objdir):
        for f in files:
            if f.endswith(".lst"):
                path = os.path.join(dirpath, f)
                yield os.path.relpath(path, objdir)[:-4].replace("src/", "", 1), path


def code_lines(path):
    """The source text of each listing line, without comments, .globl
    declarations or labels."""
    for line in open(path, errors="replace"):
        body = line[32:] if len(line) > 32 else ""
        body = body.split(";", 1)[0].strip()
        if not body or body.startswith(".globl") or body.endswith(":") or body.endswith("::"):
            continue
        yield body


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    objdir, noi = sys.argv[1], sys.argv[2]
    srcdir = sys.argv[3] if len(sys.argv) > 3 else "src"
    off = offsets(os.path.join(srcdir, "game/boss_overlay.h"))
    size = off.get("BOV_SIZE")
    OFFSETS.update(off)
    syms = noi_symbols(noi)
    if BLOCK not in syms:
        fail("_boss_overlay is not in the symbol map")
        return report()
    base = syms[BLOCK]

    # 1. Layout.
    ds_size = None
    block_lst = os.path.join(objdir, "src", BLOCK_MODULE + ".lst")
    lines = open(block_lst, errors="replace").read().splitlines()
    for i, line in enumerate(lines):
        if re.search(r"\b_boss_overlay::", line):
            for nxt in lines[i + 1:i + 3]:
                m = re.search(r"\.ds\s+(\d+)", nxt)
                if m:
                    ds_size = int(m.group(1))
                    break
            break
    if ds_size != size:
        fail(f"boss_overlay reserves {ds_size} bytes, boss_overlay.h says BOV_SIZE {size}")
    spans = {}
    for name, (macro, nbytes, owner) in MEMBERS.items():
        if macro not in off:
            fail(f"{macro} ({name}) is not defined in boss_overlay.h")
            continue
        want = base + off[macro]
        got = syms.get(name)
        if got != want:
            fail(f"_{name} is at {got and hex(got)}, not boss_overlay + {macro} ({hex(want)})")
        if off[macro] + nbytes > size:
            fail(f"{name} ({off[macro]}+{nbytes}) runs past the {size}-byte block")
        spans[name] = (off[macro], off[macro] + nbytes, owner)
    names, met = sorted(spans, key=lambda n: spans[n][0]), set()
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            a0, a1, ao = spans[a]
            b0, b1, bo = spans[b]
            if not (a0 < b1 and b0 < a1):
                continue
            if frozenset((ao, bo)) in SHARES:
                met.add(frozenset((ao, bo)))
            elif HOST not in (ao, bo) or ao == bo:
                fail(f"{a} ({ao} {a0}..{a1 - 1}) overlaps {b} ({bo} {b0}..{b1 - 1})")
    for pair in set(SHARES) - met:
        fail(f"{' and '.join(sorted(pair))} no longer overlap: drop the pair from SHARES")
    host_bytes = sum(e - s for s, e, o in spans.values() if o == HOST)
    if host_bytes != size:
        fail(f"the host's members cover {host_bytes} bytes, not the whole {size}-byte block")

    # 2 and 3. Definitions and references.
    refs = {}
    for module, path in listings(objdir):
        text = open(path, errors="replace").read()
        for name in list(MEMBERS) + [BLOCK]:
            if re.search(rf"^\s*[0-9A-F]+\s+\d+\s+_{name}::?\s*$", text, re.M) \
                    and module != BLOCK_MODULE:
                fail(f"{module} defines _{name}: it must use the boss_overlay alias")
        if module == BLOCK_MODULE:
            continue    # the block and its aliases are defined there
        for body in code_lines(path):
            for m in REF.finditer(body):
                if m.group(1) in MEMBERS or m.group(1) == BLOCK:
                    refs.setdefault(m.group(1), set()).add(module)
    for name, mods in sorted(refs.items()):
        if name == BLOCK:
            bad = mods - {BLOCK_MODULE}
            if bad:
                fail(f"{', '.join(sorted(bad))} reference(s) boss_overlay directly")
            continue
        owner = MEMBERS[name][2]
        bad = mods - set(OWNERS[owner])
        if bad:
            fail(f"_{name} ({owner}) is referenced from {', '.join(sorted(bad))}, "
                 f"outside its owner's modules")
    for name in MEMBERS:
        if name not in refs:
            fail(f"_{name} is referenced nowhere: drop it from the overlay or fix this gate")

    # 4. What stays out. Only an alias defined in boss_overlay.c can sit in
    # the block (any other variable gets its own linker space), so a static
    # (dead_room, Mire's cell_count) is outside by construction; a global is
    # checked by address.
    aliases = set()
    for line in open(block_lst, errors="replace"):
        m = re.search(r"\b_(\w+)\s*==\s*_boss_overlay\b", line)
        if m:
            aliases.add(m.group(1))
    if aliases != set(MEMBERS):
        fail(f"boss_overlay.c aliases {sorted(aliases ^ set(MEMBERS))} differ from MEMBERS")
    for name in OUTSIDE:
        addr = syms.get(name)
        if name in aliases or (addr is not None and base <= addr < base + size):
            fail(f"_{name} is inside boss_overlay; it must outlive or guard a fight")

    # 5. The stale-cast guard.
    world = open(os.path.join(srcdir, "game/room_world.c")).read()
    m = re.search(r"u8 room_apply_world_arena\(void\) BANKED \{(.*?)\n\}", world, re.S)
    body = m.group(1) if m else ""
    call = body.find("mire_roots_forget();")
    ret = re.search(r"\breturn\b", body)
    if call < 0:
        fail("room_apply_world_arena no longer calls mire_roots_forget()")
    elif ret and ret.start() < call:
        fail("room_apply_world_arena can return before mire_roots_forget(); call it first")
    return report(size, base)


def report(size=None, base=None):
    if failures:
        for f in failures:
            print(f"[boss-overlay] FAIL {f}")
        return 1
    print(f"[boss-overlay] OK: {len(MEMBERS)} names in the {size}-byte block at "
          f"0x{base:04X}, guests disjoint but for {len(SHARES)} named pairs, flags outside")
    span = {}
    for name, (macro, nbytes, owner) in MEMBERS.items():
        lo, hi = span.get(owner, (size, 0))
        span[owner] = min(lo, OFFSETS[macro]), max(hi, OFFSETS[macro] + nbytes)
    for owner, (lo, hi) in sorted(span.items(), key=lambda s: (s[1], s[0])):
        print(f"[boss-overlay]   {lo:3}..{hi - 1:3}  {owner}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
