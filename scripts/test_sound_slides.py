#!/usr/bin/env python3
"""No sound switches its own channel off as it starts.

Channel 1 can slide its pitch (NR10). As a note starts, the chip works out the
first step of an upward slide, and if that passes 2047 it switches the channel
off at once: no sound at all. Picking up magic was silent that way since
v0.20.0, and Rimeweaver's and the Sun Golem's shouts had lost their tone.

  1. In the source: every note that slides, by that rule. The helpers that take
     nr10 and freq are found by themselves; notes from tables are named in
     TABLES. A slide written any other way fails here until it is added.
  2. On the cart: every sound of the shared tables is called as the game calls
     it, and the chip's own bit for channel 1 (NR52) is read right after.

    PYTHONPATH=scripts/quintra_sitecustomize \\
        uv run --with pyboy python scripts/test_sound_slides.py
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom/working/quintra.gbc"
SRC = ROOT / "src"
fails = 0


def check(ok, what):
    global fails
    if not ok:
        print("FAIL " + what)
    fails += not ok


def dies(nr10, freq):
    step = nr10 & 7
    return bool(step) and not nr10 & 8 and freq + (freq >> step) > 2047


def number(text):
    text = re.sub(r"\(u8\)|\(u16\)|\s", "", text)
    m = re.fullmatch(r"(0x[0-9A-Fa-f]+|\d+)u?", text)
    return int(m[1], 0) if m else None


def row(text, name):
    """The numbers of `name[...] = { ... }`."""
    m = re.search(name + r"\[[^\]]*\]\s*=\s*\{(.*?)\}", text, re.S)
    assert m, f"no table {name}"
    return [number(x) for x in re.sub(r"//[^\n]*", "", m[1]).split(",") if x.strip()]


def shouts(text):
    """boss_voice.c: a death is 180 lower."""
    return [(s, p - drop) for s, p in zip(row(text, "sweep"), row(text, "pitch")) for drop in (0, 180)]


def briar(text):
    rows = re.findall(r"\{ (0x\w\w), 0x\w\w, (0x\w\w), NOTE\((\d+)u\)", text)
    assert len(rows) >= 12, rows
    return [(int(s, 0), int(f)) for s, env, f in rows if int(env, 0)]


def limbs(text):
    tables = re.findall(r"pitch\[[^\]]*\] = \{([^}]*)\}", text)
    sweeps = re.findall(r"NR10_REG = (0x\w\w)", text)
    assert len(tables) == len(sweeps) == 2, (tables, sweeps)
    return [(int(s, 0), int(f)) for s, t in zip(sweeps, tables) for f in t.split(",")]


# Notes whose slide or pitch comes from a table, or from lines of their own.
TABLES = {
    "audio/boss_voice.c": shouts,
    "audio/sfx_will.c": lambda t: list(zip(row(t, "will_sweep"), row(t, "will_freq"))),
    "audio/guardian_sfx.c": lambda t: [(int(a, 0), int(b)) for a, b in re.findall(
        r"\{ GUARD_\w+,\s*\d+, (0x\w\w), 0x\w\w, 0x\w\w, (\d+) \}", t)],
    "game/briar_fx.c": briar,
    "game/enemy_hexa.c": limbs,
    "game/hue_mimic.c": lambda t: [(int(re.search(r"NR10_REG = (0x\w\w)", t)[1], 0),
                                    int(re.search(r"NR13_REG = \(u8\)\((\d+)u", t)[1]))],
}


def source():
    slides = 0
    for path in sorted(SRC.rglob("*.c")):
        text = path.read_text()
        if "NR10_REG" not in text:
            continue
        name = str(path.relative_to(SRC))
        code = re.sub(r"//[^\n]*|/\*.*?\*/", lambda m: re.sub(r"[^\n]", " ", m[0]), text, flags=re.S)
        if name in TABLES:
            for nr10, freq in TABLES[name](code):
                slides += bool(nr10 & 7)
                check(not dies(nr10, freq), f"{name}: slide {nr10:#04x} at {freq} passes the top on its first step")
        helpers = {}
        for m in re.finditer(r"void (\w+)\(([^)]*\bnr10\b[^)]*\bfreq\b[^)]*)\)\s*\{", code):
            args = [a.split()[-1] for a in m[2].split(",")]
            helpers[m[1]] = args.index("nr10"), args.index("freq"), len(args)
        for fn, (at, pitch, n) in helpers.items():
            for m in re.finditer(rf"(?<!void )\b{fn}\(((?:[^()]|\([^()]*\))*)\)", code):
                args = [a for a in re.split(r",(?![^(]*\))", m[1])]
                line = code.count("\n", 0, m.start()) + 1
                if len(args) != n:
                    continue
                nr10, freq = number(args[at]), number(args[pitch])
                if nr10 is not None and (nr10 & 8 or not nr10 & 7):
                    continue                    # no slide, or down: any pitch will do
                slides += 1
                check(nr10 is not None and freq is not None, f"{name}:{line}: this test cannot read the slide {m[0]}")
                if nr10 is not None and freq is not None:
                    check(not dies(nr10, freq), f"{name}:{line}: slide {nr10:#04x} at {freq} passes the top on its first step")
        for m in re.finditer(r"NR10_REG = ([^;]+);", code):
            values = [int(x, 0) for x in re.findall(r"\b(?:0x[0-9A-Fa-f]+|\d+)\b", m[1])]
            line = code.count("\n", 0, m.start()) + 1
            safe = values and all(v & 8 or not v & 7 for v in values)
            check(safe or name in TABLES or (m[1] == "nr10" and helpers),
                  f"{name}:{line}: a slide this test does not know: NR10_REG = {m[1]}")
    print(f"ok   {slides} upward or tabled slides in the source, by the chip's rule")
    check(slides >= 20, "the source scan has gone blind")


# ------------------------------------------------------------ on the cart

class Cart:
    def __init__(self):
        from pyboy import PyBoy
        noi = ROM.with_suffix(".noi").read_text()
        self.sym = {m[1]: int(m[2], 16) for m in re.finditer(r"DEF (\S+) 0x([0-9A-Fa-f]+)", noi)}
        self.pb = PyBoy(str(ROM), window="null", cgb=True)
        self.m = self.pb.memory
        for _ in range(600):
            self.pb.tick()
            if self.m[self.sym["_loop_current_screen"]] == 1:
                break
        self.pb.tick(60)
        self.at = self.sym["s__HEAP"] + 48           # between the variables and the stack

    def call(self, name, *args):
        """Call a sound between two frames: (channel 1 is on, frames it claimed)."""
        full, m, r = self.sym["_" + name], self.m, self.pb.register_file
        out, busy = self.at + 72, self.sym["_sfx_ch1_busy"]
        m[busy] = 0
        code = [0, 0, 0xF5, 0xC5, 0xD5, 0xE5, 0x08, out & 255, out >> 8]        # save; ld (out),sp
        if full > 0xFFFF:
            for a in reversed(args):
                code += [0x3E, a, 0xF5, 0x33]
            tramp = self.sym["___sdcc_bcall_ehl"]
            code += [0x1E, full >> 16, 0x21, full & 255, full >> 8 & 255, 0xCD, tramp & 255, tramp >> 8]
        else:
            assert len(args) <= 1, name
            code += ([0x3E, args[0]] if args else []) + [0xCD, full & 255, full >> 8]
        code += [0xF0, 0x26, 0xEA, (out + 2) & 255, (out + 2) >> 8,             # NR52
                 0xFA, out & 255, out >> 8, 0x6F, 0xFA, (out + 1) & 255, (out + 1) >> 8, 0x67, 0xF9,
                 0xE1, 0xD1, 0xC1, 0xF1, 0xC9]
        assert len(code) < 72
        for i, b in enumerate(code):
            m[self.at + i] = b
        m[out + 2] = 0
        back, sp = r.PC, r.SP - 2
        m[sp], m[sp + 1] = back & 255, back >> 8
        r.SP, r.PC = sp, self.at
        self.pb.tick()
        assert m[out + 2] & 0x80, f"{name}{args} did not come back"
        return m[out + 2] & 1, m[busy]


def cart():
    c = Cart()
    from test_pickup_sfx import CUE, REWARD, SFX
    names = [(f"sfx_play({n})", "sfx_play", (v,)) for n, v in SFX.items()]
    names += [(f"sfx_play_reward({n})", "sfx_play_reward", (v,)) for n, v in REWARD.items()]
    names += [(f"sfx_play_cue({n})", "sfx_play_cue", (v,)) for n, v in CUE.items()]
    names += [(f"sfx_play_weapon({k})", "sfx_play_weapon", (k,)) for k in range(16)]
    names += [(f"boss_voice({b}, {v})", "boss_voice", (b, v)) for b in range(9) for v in range(6)]
    names += [(n, n, ()) for n in ("sfx_play_powerup", "sfx_play_armour", "sfx_play_boss_hit", "sfx_play_equip",
                                   "sfx_play_gear", "sfx_play_tone_miss", "sfx_play_buzz", "sfx_play_will")]
    names += [(f"guard_sfx(0, {cue}, {t})", "guard_sfx", (0, cue, t)) for cue, at in enumerate(
        ((0, 4), (0, 8, 16, 24), range(0, 14, 2), (0,))) for t in at]
    heard = 0
    for label, fn, args in names:
        c.m[c.sym["_entity_anim_counter"]] = (c.m[c.sym["_entity_anim_counter"]] + 100) & 255   # boss_voice's pause
        on, claimed = c.call(fn, *args)
        if claimed:                         # it took channel 1: then it must sound there
            heard += 1
            check(on, f"{label}: channel 1 is off right after it starts")
        c.pb.tick(150 if "SIGIL" in label or "PUZZLE" in label or "PORTAL" in label else 70)
    print(f"ok   {len(names)} sounds called on the cart, {heard} of them on channel 1")
    check(heard >= 60, "the cart check has gone blind")
    # The magic pickup's second note, five frames after the first.
    c.call("sfx_play_reward", REWARD["SFX_REWARD_MAGIC"])
    notes = []
    for _ in range(12):
        c.pb.tick()
        notes.append(c.m[0xFF12] if c.m[0xFF26] & 1 else 0)
    check(0xB2 in notes[:3] and notes[-1] == 0xD3, f"magic is two notes, A4 then a ringing E5: {[hex(n) for n in notes]}")
    c.pb.stop(save=False)


def main():
    source()
    cart()
    print(f"[sound-slides] {'PASS' if not fails else f'FAIL ({fails})'}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
