"""Python mirror of src/game/hero_dir.c: which OBJ slot draws each hero view.

Every hero has a native view (front for Wolfkin, Picsean, Vespine; right
profile for Sauran, Corvin) plus two extra views. Ranked 0 (native), 1, 2,
the rank-r view of class c sits in class slot (c + r) % 5 of the idle,
stride and Convergence bands while c is the active hero in a room.
"""
FACE_S, FACE_E, FACE_N, FACE_W = 0, 1, 2, 3
PROFILE = {1, 2}
# Extra views per class, rank 1 then rank 2 (hero_dirs.rs HERO_EXTRA_VIEWS).
EXTRA_VIEWS = {0: ("side", "up"), 1: ("down", "up"), 2: ("down", "up"),
               3: ("side", "up"), 4: ("side", "up")}
NATIVE = {c: ("side" if c in PROFILE else "down") for c in range(5)}


def view_for(facing):
    return {FACE_N: "up", FACE_S: "down"}.get(facing, "side")


def rank(class_id, view):
    if view == NATIVE[class_id]:
        return 0
    return 1 + EXTRA_VIEWS[class_id].index(view)


def slot(class_id, facing):
    """Slot of the directional bands (idle, both strides, Convergence)."""
    return (class_id + rank(class_id, view_for(facing))) % 5


def all_slots(class_id):
    return {(class_id + r) % 5 for r in range(3)}


def side_art():
    """Classes whose side view is real art (mirrored west), parsed from
    HERO_SIDE_ART_MASK in src/game/hero_dir.h so the two cannot drift."""
    import re
    from pathlib import Path
    text = (Path(__file__).resolve().parent.parent
            / "src/game/hero_dir.h").read_text()
    mask = int(re.search(r"#define HERO_SIDE_ART_MASK\s+(0x[0-9A-Fa-f]+|\d+)",
                         text).group(1), 0)
    return {c for c in range(5) if mask & (1 << c)}
